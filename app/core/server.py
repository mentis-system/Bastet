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

from core.brains import ByokBrain, EchoBrain, LocalBrain, SubscriptionBrain
from core.state import State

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
                model=cfg.get("byok_model", "")),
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
            })
        return out

    def select_brain(self, provider_id: str, config: dict) -> dict:
        if provider_id not in self.brains:
            return {"ok": False, "error": f"Неизвестный источник мозга: {provider_id}"}
        cfg = self.state.get_json_setting("brain_config", {})
        for k, v in (config or {}).items():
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

    async def handle_user_text(self, text: str) -> None:
        text = (text or "").strip()
        msg = self.state.add_message("user", text, None)
        await self.broadcast({"type": "user", "message": msg})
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
                              "model": reply.model, "provider": reply.provider})
        await self.broadcast({"type": "state", "state": "idle"})

    async def handle_ws(self, ws) -> None:
        self.clients.add(ws)
        try:
            await ws.send(json.dumps({
                "type": "hello",
                "history": self.state.history(50),
                "providers": self.provider_statuses(),
                "active_brain": self.active_id,
                "state": "idle",
            }, ensure_ascii=False))
            async for raw in ws:
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                kind = data.get("type")
                if kind == "say":
                    asyncio.create_task(self.handle_user_text(data.get("text", "")))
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

