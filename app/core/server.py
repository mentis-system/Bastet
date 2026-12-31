"""Bastet core server.

Раздаёт фронтенд (index.html и статику) по HTTP и WebSocket на одном порту.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import threading
import time
from pathlib import Path
from typing import Optional

from websockets.asyncio.server import serve
from websockets.http11 import Request, Response

from core.brains import BYOK_PRESETS, ByokBrain, EchoBrain, LocalBrain, SubscriptionBrain
from core.state import State
from core import tools as tools_mod
from core import vosk_models
from core import offline_ears

APP_DIR = Path(__file__).resolve().parent.parent
UI_DIR = APP_DIR / "ui"
STATE_DIR = APP_DIR / "state"

HOST = os.getenv("BASTET_HOST", "127.0.0.1")
PORT = int(os.getenv("BASTET_PORT", "8080"))

MEMORY_TEXT_MAX = 1000

BYOK_PROBE_TIMEOUT = 12.0

REMINDER_TICK_SECONDS = 1.0

# Расширения -> MIME-типы для статических файлов
_EXTRA_MIME_TYPES = {
    ".js": "application/javascript",
    ".mjs": "application/javascript",
    ".css": "text/css",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
}
for _ext, _mime in _EXTRA_MIME_TYPES.items():
    mimetypes.add_type(_mime, _ext)


def _resolve_static(url_path: str) -> Optional[Path]:
    """Вернуть локальный путь к статическому файлу из UI_DIR или None."""
    # Убираем ведущий слэш и предотвращаем выход за пределы UI_DIR
    rel = url_path.lstrip("/")
    if not rel or rel == "index.html":
        rel = "index.html"
    # Защита от path traversal
    if ".." in rel.split("/"):
        return None
    target = (UI_DIR / rel).resolve()
    try:
        target.relative_to(UI_DIR.resolve())
    except ValueError:
        return None
    if target.is_file():
        return target
    return None


async def _http_response(connection, path: str) -> Response:
    """Если путь — статический текстовый файл, вернуть HTTP-ответ, иначе 404."""
    file_path = _resolve_static(path)
    if file_path is None:
        response = connection.respond(404, "Not Found")
        response.headers["Content-Type"] = "text/plain; charset=utf-8"
        return response
    data = file_path.read_bytes()
    ext = file_path.suffix.lower()
    mime, _ = mimetypes.guess_type(str(file_path))
    if mime is None:
        mime = "application/octet-stream"
    # Бинарные файлы отдаём как есть через Response с телом bytes
    if ext in {".glb", ".gltf"}:
        glb_mime = "model/gltf-binary" if ext == ".glb" else "model/gltf+json"
        text = data.decode("latin-1")
        response = connection.respond(200, text)
        response.headers["Content-Type"] = glb_mime
        response.headers["Cache-Control"] = "no-cache"
        return response
    mime, _ = mimetypes.guess_type(str(file_path))
    if mime is None:
        mime = "application/octet-stream"
    # connection.respond создаёт корректный Response для websockets
    text = data.decode("utf-8", errors="replace")
    response = connection.respond(200, text)
    response.headers["Content-Type"] = mime
    response.headers["Cache-Control"] = "no-cache"
    return response


async def _process_request(connection, request: Request) -> Optional[Response]:
    """Перехватчик HTTP-запросов: отдаём статику, иначе пускаем на WebSocket."""
    if request.method != "GET":
        return None
    # Если это апгрейд на WebSocket — пускаем дальше, не трогаем
    if "websocket" in (request.headers.get("Upgrade") or "").lower():
        return None
    # Обычный HTTP — отдаём статику или 404
    # Отрезаем query string (?v=2 и т.п.) перед поиском файла
    clean_path = request.path.split("?", 1)[0]
    return await _http_response(connection, clean_path)


class Core:
    """Ядро Bastet: состояние, мозги, голос, слух, задачи, память."""

    def __init__(self) -> None:
        self.state = State(STATE_DIR)
        self.clients: set = set()
        self.brains = self._build_brains()
        self.active_id = self.state.get_setting("active_brain", "echo") or "echo"
        self._build_voice()
        self.pending_events: dict = {}
        self.task_workspace = STATE_DIR / "tasks"
        self.task_workspace.mkdir(parents=True, exist_ok=True)
        self.task_runs: dict = {}
        self.task_confirmations: dict = {}
        self.tool_confirmations: dict = {}
        self._weather_cache: dict = {}
        self._piper_downloads: set = set()
        self._vosk_downloads: set = set()
        self._vosk_model = None
        self._vosk_model_path = ""
        self._dialogue_deadline: float = 0.0
        self._speech_server_proc: Optional[subprocess.Popen] = None
        self._speech_available = False
        self._provider_probes: list = []
        self._provider_probes_at: float = 0.0
        self._provider_lock = threading.Lock()
        self.offline = None

    def _build_brains(self) -> dict:
        brains = {}
        for preset_id, preset in BYOK_PRESETS.items():
            if preset_id == "echo":
                brains["echo"] = EchoBrain()
            elif preset_id == "byok":
                brains["byok"] = ByokBrain(preset)
            elif preset_id == "subscription":
                brains["subscription"] = SubscriptionBrain(preset)
            elif preset_id == "local":
                brains["local"] = LocalBrain(preset)
            else:
                brains[preset_id] = EchoBrain()
        return brains

    def _build_voice(self) -> None:
        cfg = self.state.get_json_setting("voice_config", {})
        configured = str(cfg.get("vosk_model_dir") or "").strip()
        if not configured or not Path(configured).is_dir():
            found = vosk_models.find_installed_model(self._vosk_models_base())
            if found:
                cfg["vosk_model_dir"] = found
                self.state.set_json_setting("voice_config", cfg)
        active_provider = str(cfg.get("active_provider", "browser") or "browser")
        self.active_voice_id = active_provider
        self.active_ears_id = str(cfg.get("active_ears", "browser") or "browser")

    def _vosk_models_base(self) -> Path:
        return STATE_DIR / "models" / "vosk"

    def _offline_dialog_timeout(self) -> float:
        try:
            v = float(self.state.get_setting("offline_dialog_timeout", "") or "")
            if 3.0 <= v <= 300.0:
                return v
        except ValueError:
            pass
        return 60.0

    def _dialogue_active(self) -> bool:
        return time.time() <= self._dialogue_deadline
    def _resolve_vosk_model(self):
        ok, err = offline_ears.vosk_available()
        if not ok:
            return None, err
        cfg = self.state.get_json_setting("voice_config", {})
        configured = str(cfg.get("vosk_model_dir") or "").strip()
        model_dir = ""
        if configured and Path(configured).is_dir():
            model_dir = configured
        else:
            found = vosk_models.find_installed_model(self._vosk_models_base())
            if found:
                model_dir = found
        if not model_dir:
            return None, ("Модель Vosk не найдена — скачайте её в «Слух» → «Доступные модели Vosк».")
        try:
            from vosk import Model
            model = Model(model_dir)
        except Exception as exc:
            return None, f"Не удалось загрузить модель Vosk: {exc}"
        return model, ""

    async def _reply_audio_payload(self, text: str) -> tuple[bool, str]:
        import base64
        if self.active_voice_id == "none":
            return False, ""
        if self.active_voice_id == "browser":
            return True, ""
        await self.is_speech_available()
        return True, ""

    async def is_speech_available(self) -> bool:
        self._speech_available = False
        return self._speech_available


    async def handle_hello(self, ws) -> None:
        providers = await asyncio.to_thread(self.provider_statuses)
        payload = {
            "type": "hello",
            "history": self.state.history(50),
            "providers": providers,
            "brain_presets": BYOK_PRESETS,
            "voice": self.voice_statuses(),
            "offline_ears": self._offline_ears_info(),
            "active_brain": self.active_id,
            "state": "idle",
        }
        await ws.send(json.dumps(payload, ensure_ascii=False))

    async def handle_heard(self, text: str, source: str = "voice") -> None:
        text = (text or "").strip()
        if not text:
            return
        msg = self.state.add_message("user", text, None)
        await self.broadcast({"type": "user", "message": msg, "source": source})
        await self._process_text(text, source=source)

    async def _process_text(self, text: str, source: str = "text") -> None:
        rem_intent = self._reminder_intent(text)
        if rem_intent is not None:
            kind, payload = rem_intent
            src = "voice" if source == "voice" else "chat"
            if kind == "clarify":
                answer = ("Уточните, когда напомнить. Например: «напомни позвонить маме "
                          "через 10 минут» или «напомни забрать посылку в 18:30».")
            else:
                res = self.add_reminder_request(payload, default_source=src)
                if res.get("ok"):
                    when = datetime.fromtimestamp(payload["fire_at"]).strftime("%d.%m.%Y %H:%M")
                    answer = f"Напомню «{payload['text']}» — {when}."
                    await self.broadcast({
                        "type": "reminders",
                        **await asyncio.to_thread(self._reminder_snapshot)})
                else:
                    answer = res.get("error", "Не смогла поставить напоминание")
            saved = self.state.add_message("assistant", answer, self.active_id)
            speak_flag, audio_b64 = await self._reply_audio_payload(answer)
            await self.broadcast({"type": "state", "state": "speaking"})
            await self.broadcast({"type": "reply", "message": saved,
                                  "model": None,
                                  "provider": self.active_id,
                                  "voice": self.active_voice_id,
                                  "speak": speak_flag})
            if audio_b64:
                await self.broadcast({"type": "audio", "format": "wav",
                                      "sample_rate": 22050, "data": audio_b64})
            await self.broadcast({"type": "state", "state": "dialogue"})
            self._dialogue_deadline = time.time() + self._offline_dialog_timeout()
            return

        intent = self._memory_intent(text)
        if intent is not None:
            kind, payload = intent
            if kind == "remember":
                src = "voice" if source == "voice" else "chat"
                res = self.add_memory_request({"text": payload}, default_source=src)
                answer = ("Запомнила: " + payload if res.get("ok")
                          else res.get("error", "Не смогла запомнить"))
            else:
                answer = self.memory_history_text(payload)
            saved = self.state.add_message("assistant", answer,
                                           self.active_id)
            speak_flag, audio_b64 = await self._reply_audio_payload(answer)
            await self.broadcast({"type": "state", "state": "speaking"})
            await self.broadcast({"type": "reply", "message": saved,
                                  "model": None,
                                  "provider": self.active_id,
                                  "voice": self.active_voice_id,
                                  "speak": speak_flag})
            if audio_b64:
                await self.broadcast({"type": "audio", "format": "wav",
                                      "sample_rate": 22050, "data": audio_b64})
            await self.broadcast({"type": "state", "state": "idle"})
            return

        await self.broadcast({"type": "state", "state": "thinking"})
        brain = self.brains.get(self.active_id, self.brains["echo"])
        history = [{"role": m["role"], "content": m["text"]}
                   for m in self.state.history(10) if m["id"] != msg["id"]
                   and m["role"] in ("user", "assistant")]
        ctx = self.memory_context_text()
        if ctx:
            history = [{"role": "system", "content": ctx}] + history
        tool_defs = tools_mod.openai_tool_defs(self._tools_cfg())
        reply = await asyncio.to_thread(brain.reply, text, history, tool_defs)
        if reply.error:
            await self.broadcast({"type": "error", "text": reply.error, "provider": reply.provider})
            await self.broadcast({"type": "state", "state": "idle"})
            return
        if reply.tool_calls:
            answer, provider, model = await self._run_tool_calls(
                reply.tool_calls, reply.provider)
            saved = self.state.add_message("assistant", answer, provider)
            speak_flag, audio_b64 = await self._reply_audio_payload(answer)
            await self.broadcast({"type": "state", "state": "speaking"})
            await self.broadcast({"type": "reply", "message": saved,
                                  "model": model, "provider": provider,
                                  "voice": self.active_voice_id,
                                  "speak": speak_flag})
            if audio_b64:
                await self.broadcast({"type": "audio", "format": "wav",
                                      "sample_rate": 22050, "data": audio_b64})
            await self.broadcast({"type": "state", "state": "dialogue"})
            self._dialogue_deadline = time.time() + self._offline_dialog_timeout()
            return
        search_q = self._search_intent(text)
        if search_q:
            search_res = await asyncio.to_thread(self._web_search, self.state, search_q)
            if search_res.get("ok") and search_res.get("summary"):
                reply.text = (reply.text or "").rstrip() + "\n\n" + search_res["summary"]
        saved = self.state.add_message("assistant", reply.text, reply.provider)
        speak_flag, audio_b64 = await self._reply_audio_payload(reply.text)
        await self.broadcast({"type": "state", "state": "speaking"})
        await self.broadcast({"type": "reply", "message": saved,
                              "model": reply.model, "provider": reply.provider,
                              "voice": self.active_voice_id,
                              "speak": speak_flag})
        if audio_b64:
            await self.broadcast({"type": "audio", "format": "wav",
                                  "sample_rate": 22050, "data": audio_b64})
        await self.broadcast({"type": "state", "state": "dialogue"})
    async def _ws_handler(self, websocket) -> None:
        self.clients.add(websocket)
        try:
            await self.handle_hello(websocket)
            async for raw in websocket:
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                kind = data.get("kind", "")
                if kind == "heard":
                    await self.handle_heard(data.get("text", ""), source="voice")
                elif kind == "offline-dialog-open":
                    if self.offline is not None:
                        self.offline.open_dialogue()
                elif kind == "offline-stop":
                    if self.offline is not None:
                        self.offline.stop()
                        self.offline = None
                    await websocket.send(json.dumps(
                        {"type": "offline-ear", "event": "stopped"},
                        ensure_ascii=False))
                elif kind == "offline-start":
                    await self._offline_start(websocket)
                elif kind == "brain-select":
                    await self._select_brain(data)
                elif kind == "chat-clear":
                    self.state.clear_history()
                    await self.broadcast({"type": "cleared"})
                else:
                    pass
        except Exception:
            pass
        finally:
            self.clients.discard(websocket)

    async def _offline_start(self, ws) -> None:
        model, err = self._resolve_vosk_model()
        if model is None:
            await ws.send(json.dumps({
                "type": "offline-ear", "event": "error", "text": err},
                ensure_ascii=False))
            return
        from core.offline_ears import OfflineEarsSession
        sess = OfflineEarsSession(model, self._offline_emit, self._offline_on_command)
        try:
            sess.start()
        except Exception as exc:
            await ws.send(json.dumps({
                "type": "offline-ear", "event": "error",
                "text": f"Не удалось запустить Vosk: {exc}"},
                ensure_ascii=False))
            return
        self.offline = sess
        await ws.send(json.dumps(
            {"type": "offline-ear", "event": "ready"}, ensure_ascii=False))

    async def _offline_emit(self, payload: dict) -> None:
        await self.broadcast({"type": "offline-ear", **payload}, ensure_ascii=False)

    def _offline_on_command(self, text: str) -> None:
        asyncio.create_task(self.handle_heard(text, source="voice"))

        self._dialogue_deadline = time.time() + self._offline_dialog_timeout()

    async def broadcast(self, payload: dict, ensure_ascii: bool = False) -> None:
        dead = []
        for ws in self.clients:
            try:
                await ws.send(json.dumps(payload, ensure_ascii=ensure_ascii))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def provider_statuses(self) -> list:
        return []

    def voice_statuses(self) -> dict:
        return {"available": False, "error": "", "model": ""}

    def _tools_cfg(self) -> dict:
        return self.state.get_json_setting("tools_config", {})
    async def _run_tool_calls(self, tool_calls, reply_provider):
        return ("", reply_provider, None)

    def _search_intent(self, text: str) -> str | None:
        return None

    async def _web_search(self, state: State, query: str) -> dict:
        return {"ok": False, "summary": "Поиск отключён"}

    def _reminder_intent(self, text: str):
        return None

    def add_reminder_request(self, payload, default_source="text"):
        return {"ok": False, "error": "Напоминания ещё не реализованы"}

    async def _reminder_snapshot(self):
        return {}

    def _memory_intent(self, text: str):
        return None

    def add_memory_request(self, payload, default_source="text"):
        return {"ok": False, "error": "Память ещё не реализована"}

    def memory_history_text(self, payload):
        return ""

    def memory_context_text(self):
        return ""

    def state_history(self, limit: int = 10):
        return self.state.history(limit)

    async def _select_brain(self, data: dict) -> None:
        pass

    def tools_snapshot(self) -> dict:
        return {"tools": []}


    async def _run_server(self) -> None:
        async with serve(
            self._ws_handler,
            HOST,
            PORT,
            process_request=_process_request,
        ):
            print(f"Bastet ядро запущено на http://{HOST}:{PORT}")
            await asyncio.Future()  # работает навсегда


async def main() -> None:
    from core.static_server import start_static_server
    start_static_server(8081)
    core = Core()
    await core._run_server()


if __name__ == "__main__":
    asyncio.run(main())
