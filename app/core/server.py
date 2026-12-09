"""Bastet core server: serves the Studio/widget UI and the /core/stream
WebSocket (conversation states + brain replies), per architecture.md.

Vertical slice (F01+F02):
- GET  /            -> UI (app/ui/index.html)
- WS   /core/stream -> JSON events: {type: user|state|reply|error|providers, ...}
- POST /api/brain/select   {provider, config}  -> choose brain source
- POST /api/brain/probe    {}                  -> statuses of all providers
- POST /api/chat/clear     {}                  -> clear history

Run:  python -m core.server   (from app/ directory, venv activated)
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.http11 import Response
from websockets.datastructures import Headers  # noqa: F401  (re-exported for tests)

from core.brains import BYOK_PRESETS, ByokBrain, EchoBrain, LocalBrain, SubscriptionBrain
from core.state import State
from core.voice import build_voice_providers

APP_DIR = Path(__file__).resolve().parent.parent
UI_DIR = APP_DIR / "ui"
STATE_DIR = APP_DIR / "state"
DESIGN_DIR = APP_DIR.parent / "replica" / "design"
HOST, PORT = "127.0.0.1", 8765


class Core:
    def __init__(self) -> None:
        self.state = State(STATE_DIR)
        self.clients: set = set()
        self.brains = self._build_brains()
        self.active_id = self.state.get_setting("active_brain", "echo") or "echo"
        self._build_voice()

    def _build_voice(self) -> None:
        cfg = self.state.get_json_setting("voice_config", {})
        cfg["_active_ears"] = self.state.get_setting("active_ears", "browser") or "browser"
        cfg["_active_voice"] = self.state.get_setting("active_voice", "browser") or "browser"
        (self.ears, self.voices,
         self.active_ears_id, self.active_voice_id) = build_voice_providers(cfg)

    def _build_brains(self) -> dict:
        cfg = self.state.get_json_setting("brain_config", {})
        return {
            "echo": EchoBrain(),
            "subscription": SubscriptionBrain(
                base_url=cfg.get("subscription_url", ""),
                api_key=cfg.get("subscription_key", "")),
            "byok": ByokBrain(
                base_url=cfg.get("byok_url", ""),
                api_key=cfg.get("byok_key", ""),
                model=cfg.get("byok_model", ""),
                preset=cfg.get("byok_preset", "custom")),
            "local": LocalBrain(base_url=cfg.get("local_url", "http://127.0.0.1:11434")),
        }

    def provider_statuses(self) -> list[dict]:
        out = []
        for pid, brain in self.brains.items():
            st = brain.status()
            out.append({
                "id": st.id, "kind": st.kind, "state": st.state,
                "detail": st.detail, "models": st.models,
                "active": pid == self.active_id,
                "preset": st.preset, "preset_label": st.preset_label,
                "key_set": st.key_set,
                "url": getattr(brain, "base_url", ""),
            })
        return out

    def voice_statuses(self) -> dict:
        def pack(providers: dict, active_id: str) -> list[dict]:
            out = []
            for pid, prov in providers.items():
                st = prov.status()
                out.append({
                    "id": st.id, "kind": st.kind, "state": st.state,
                    "detail": st.detail, "models": st.models,
                    "active": pid == active_id,
                })
            return out

        return {
            "ears": pack(self.ears, self.active_ears_id),
            "voices": pack(self.voices, self.active_voice_id),
            "active_ears": self.active_ears_id,
            "active_voice": self.active_voice_id,
        }

    def select_voice(self, kind: str, provider_id: str, config: dict) -> dict:
        """kind: 'ears' | 'voice'. Returns {'ok': bool, ...}."""
        pool = self.ears if kind == "ears" else self.voices
        if kind not in ("ears", "voice") or provider_id not in pool:
            return {"ok": False, "error": f"Неизвестный голосовой источник: {kind}/{provider_id}"}
        cfg = self.state.get_json_setting("voice_config", {})
        for k, v in (config or {}).items():
            if v:
                cfg[k] = v
        self.state.set_json_setting("voice_config", cfg)
        self.state.set_setting("active_" + ("ears" if kind == "ears" else "voice"), provider_id)
        self._build_voice()
        return {"ok": True, "voice": self.voice_statuses()}

    def select_brain(self, provider_id: str, config: dict) -> dict:
        if provider_id not in self.brains:
            return {"ok": False, "error": f"Неизвестный источник мозга: {provider_id}"}
        cfg = self.state.get_json_setting("brain_config", {})
        config = dict(config or {})
        if provider_id == "byok":
            preset_id = config.get("byok_preset", "")
            preset = BYOK_PRESETS.get(preset_id) if preset_id else None
            if preset is not None:
                cfg["byok_preset"] = preset_id
                if not config.get("byok_url"):
                    cfg["byok_url"] = preset["base_url"]
                if not config.get("byok_model") and preset["model"]:
                    cfg["byok_model"] = preset["model"]
        for k, v in config.items():
            if v:
                cfg[k] = v
        self.state.set_json_setting("brain_config", cfg)
        self.brains = self._build_brains()
        self.active_id = provider_id
        self.state.set_setting("active_brain", provider_id)
        return {"ok": True, "providers": self.provider_statuses()}

    async def broadcast(self, payload: dict) -> None:
        if not self.clients:
            return
        msg = json.dumps(payload, ensure_ascii=False)
        dead = set()
        for ws in list(self.clients):
            try:
                await ws.send(msg)
            except Exception:
                dead.add(ws)
        self.clients -= dead

    async def handle_user_text(self, text: str, source: str = "text") -> None:
        text = (text or "").strip()
        msg = self.state.add_message("user", text, None)
        await self.broadcast({"type": "user", "message": msg, "source": source})
        await self.broadcast({"type": "state", "state": "thinking"})
        brain = self.brains.get(self.active_id, self.brains["echo"])
        history = [{"role": m["role"], "content": m["text"]}
                   for m in self.state.history(10) if m["id"] != msg["id"]
                   and m["role"] in ("user", "assistant")]
        reply = await asyncio.to_thread(brain.reply, text, history)
        if reply.error:
            await self.broadcast({"type": "error", "text": reply.error, "provider": reply.provider})
            await self.broadcast({"type": "state", "state": "idle"})
            return
        saved = self.state.add_message("assistant", reply.text, reply.provider)
        await self.broadcast({"type": "state", "state": "speaking"})
        await self.broadcast({"type": "reply", "message": saved,
                              "model": reply.model, "provider": reply.provider,
                              "voice": self.active_voice_id,
                              "speak": self.active_voice_id != "none"})
        await self.broadcast({"type": "state", "state": "idle"})

    async def handle_ws(self, ws) -> None:
        self.clients.add(ws)
        try:
            await ws.send(json.dumps({
                "type": "hello",
                "history": self.state.history(50),
                "providers": self.provider_statuses(),
                "brain_presets": BYOK_PRESETS,
                "voice": self.voice_statuses(),
                "active_brain": self.active_id,
                "state": "idle",
            }, ensure_ascii=False))
            async for raw in ws:
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                kind = data.get("type")
                if kind == "heard":
                    asyncio.create_task(self.handle_user_text(
                        data.get("text", ""), source="voice"))
                elif kind == "say":
                    asyncio.create_task(self.handle_user_text(data.get("text", "")))
                elif kind == "interrupted":
                    await self.broadcast({"type": "interrupted"})
                elif kind == "voice-select":
                    res = self.select_voice(data.get("kind", "voice"),
                                            data.get("provider", ""),
                                            data.get("config") or {})
                    await ws.send(json.dumps({"type": "voice",
                                               "voice": res.get("voice", self.voice_statuses()),
                                               "error": res.get("error")}, ensure_ascii=False))
                elif kind == "probe-voice":
                    await ws.send(json.dumps({"type": "voice",
                                               "voice": self.voice_statuses()}, ensure_ascii=False))
                elif kind == "probe-byok":
                    # Real GET /models against the operator with the typed key;
                    # nothing is saved here. Offloaded: sync HTTP in loop deadlocks.
                    cfg_in = data.get("config") or {}
                    preset_id = cfg_in.get("byok_preset", "") or ""
                    preset = BYOK_PRESETS.get(preset_id, {})
                    saved = self.state.get_json_setting("brain_config", {})
                    probe = ByokBrain(
                        base_url=cfg_in.get("byok_url") or preset.get("base_url", "") or saved.get("byok_url", ""),
                        api_key=cfg_in.get("byok_key") or saved.get("byok_key", ""),
                        model=cfg_in.get("byok_model") or preset.get("model", "") or saved.get("byok_model", ""),
                        preset=preset_id or "custom")
                    res = await asyncio.to_thread(probe.check)
                    await ws.send(json.dumps({"type": "byok-probe", **res},
                                             ensure_ascii=False))
                elif kind == "probe":
                    await ws.send(json.dumps({"type": "providers",
                                               "providers": self.provider_statuses()},
                                              ensure_ascii=False))
                elif kind == "select":
                    res = self.select_brain(data.get("provider", ""), data.get("config") or {})
                    await ws.send(json.dumps({"type": "providers",
                                               "providers": res.get("providers", []),
                                               "active_brain": self.active_id,
                                               "error": res.get("error")}, ensure_ascii=False))
                elif kind == "clear":
                    self.state.clear_history()
                    await ws.send(json.dumps({"type": "cleared"}, ensure_ascii=False))
        except Exception:
            pass
        finally:
            self.clients.discard(ws)


def _static_response(core: Core, path: str) -> Response:
    """Serve UI files: app/ui + design tokens from replica/design."""
    rel = path.lstrip("/")
    if rel in ("", "index.html"):
        rel = "index.html"
    candidates = []
    if rel.startswith("design/"):
        candidates.append(DESIGN_DIR / rel[len("design/"):])
    candidates.append(UI_DIR / rel)
    p = next((c for c in candidates if c.is_file()), None)
    if p is None:
        return Response(404, "Not Found", Headers([("Content-Type", "text/plain; charset=utf-8")]),
                        ("Файл не найден: " + path).encode("utf-8"))
    body = p.read_bytes()
    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
        ctype += "; charset=utf-8"
    return Response(200, "OK", Headers([("Content-Type", ctype)]), body)


def _parse_query(path: str) -> tuple[str, str]:
    if "?" in path:
        base, qs = path.split("?", 1)
        return base, qs
    return path, ""


async def http_handler(core: Core, request) -> Response:
    path, _qs = _parse_query(request.path)
    if path.startswith("/ws") or path == "/core/stream":
        return None  # let websockets upgrade
    return _static_response(core, path)


async def main() -> None:
    core = Core()

    async def handler(ws):
        await core.handle_ws(ws)

    async def http_conn(connection, request):
        return await http_handler(core, request)

    async with serve(handler, HOST, PORT, process_request=http_conn) as server:
        print(f"Bastet core: http://{HOST}:{PORT}/  ws://{HOST}:{PORT}/core/stream")
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())

