"""Сервер речи (STT/TTS) — отдельный процесс, порт 8095 по умолчанию.

STT и TTS вынесены из основного ядра в свой процесс, чтобы нейросети
распознавания/озвучки не соревновались за CPU с интерфейсом и диалогом.
Зависимости только те, что уже есть в проекте
(websockets, vosk, piper-tts, pyttsx3 — опциональные).

Запуск:  python -m core.speech_server   (из папки app/, venv активирован)
Переменные окружения:
  SPEECH_HOST      — адрес слушания (по умолчанию 127.0.0.1)
  SPEECH_PORT      — порт (по умолчанию 8095)
  SPEECH_VOSK_DIR  — папка с моделью Vosk (опционально)
  SPEECH_PIPER_DIR — папка с голосами Piper (опционально)

HTTP API:
  GET  /health                      -> {"status":"ok","ts":...}
  GET  /status                      -> доступные провайдеры ушей/голоса
  POST /stt                         -> raw PCM 16кГц int16 моно в теле,
                                      {"text":"...","final":true}
  POST /tts                         -> {"text":"...","voice":"","voices_dir":"..."},
                                      отдаёт WAV аудио (application/wav)

WebSocket:
  WS  /stt/stream                   -> бинарные PCM-кадра воin, JSON-события наружу:
                                      {"event":"ready","model":"..."}
                                      {"event":"partial","text":"..."}
                                      {"event":"command","text":"..."}
                                      {"event":"wake","text":"...","partial":true}
                                      {"event":"error","text":"..."}
                                      {"event":"stopped"}
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import queue
import shutil
import threading
import time
import wave
from pathlib import Path
from typing import Optional

from websockets.asyncio.server import serve
from websockets.http11 import Response
from websockets.datastructures import Headers

APP_DIR = Path(__file__).resolve().parent.parent
HOST = os.getenv("SPEECH_HOST", "127.0.0.1")
PORT = int(os.getenv("SPEECH_PORT", "8095"))
DEFAULT_VOSK_DIR = os.getenv("SPEECH_VOSK_DIR", "")
DEFAULT_PIPER_DIR = os.getenv("SPEECH_PIPER_DIR", "")

# ---------------------------------------------------------------------------
# Vosk (STT) — загружается один раз при старте, шарится между соединениями
# ---------------------------------------------------------------------------

_vosk_model = None
_vosk_model_path = ""
_vosk_lock = threading.Lock()


def _vosk_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("vosk") is not None


def _load_vosk_model(model_dir: str):
    from vosk import Model
    return Model(model_dir)


def _resolve_vosk_model() -> tuple[Optional[object], Optional[str], Optional[str]]:
    """Возвращает (модель, путь, ошибка). Модель кэшируется в памяти."""
    global _vosk_model, _vosk_model_path
    if not _vosk_available():
        return None, None, "Пакет vosk не установлен в серверном Python"
    with _vosk_lock:
        if _vosk_model is not None and _vosk_model_path:
            return _vosk_model, _vosk_model_path, None
        candidates = []
        if DEFAULT_VOSK_DIR:
            candidates.append(DEFAULT_VOSK_DIR)
        models_dir = APP_DIR.parent / "models" / "vosk"
        if models_dir.is_dir():
            for child in models_dir.iterdir():
                if child.is_dir():
                    candidates.append(str(child))
        for c in candidates:
            p = Path(c)
            if p.is_dir() and (p / "final.mdl").is_file():
                try:
                    m = _load_vosk_model(str(p))
                    _vosk_model = m
                    _vosk_model_path = str(p)
                    return m, str(p), None
                except Exception:
                    continue
        return None, None, "Модель Vosk не найдена (укажите папку в настройках «Слух»)"


# ---------------------------------------------------------------------------
# Piper (TTS) — статус и синтез
# ---------------------------------------------------------------------------

def _piper_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("piper") is not None or shutil.which("piper") is not None


def _piper_voices(piper_dir: str) -> list[str]:
    if not piper_dir:
        return []
    d = Path(piper_dir)
    if not d.is_dir():
        return []
    return sorted(f.stem for f in d.glob("*.onnx")
                  if Path(str(f) + ".json").is_file())


def _piper_synthesize(text: str, piper_dir: str, voice_name: str) -> bytes:
    if not text.strip():
        return b""
    d = Path(piper_dir)
    files = sorted(f for f in d.glob("*.onnx")
                   if Path(str(f) + ".json").is_file())
    target = None
    if voice_name:
        want = d / (voice_name + ".onnx")
        if want.is_file() and Path(str(want) + ".json").is_file():
            target = want
    if target is None and files:
        target = files[0]
    if target is None:
        return b""
    try:
        import importlib.util
        if importlib.util.find_spec("piper") is not None:
            from piper import PiperVoice as _PiperVoice
            voice = _PiperVoice.load(str(target), config_path=str(target) + ".json")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                voice.synthesize_wav(text, wf)
            return buf.getvalue()
    except Exception:
        pass
    exe = shutil.which("piper")
    if exe:
        import subprocess
        proc = subprocess.run(
            [exe, "--model", str(target), "--config", str(target) + ".json",
             "--output_file", "-"],
            input=text.encode("utf-8"), capture_output=True, timeout=120)
        if proc.returncode == 0:
            return proc.stdout
    return b""


def _pyttsx3_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("pyttsx3") is not None


# ---------------------------------------------------------------------------
# Константы и утилиты сессии стримингового STT
# ---------------------------------------------------------------------------

SILENCE_PEAK = 400
COMMAND_TIMEOUT_SEC = 10.0
DIALOG_TIMEOUT_SEC = 30.0
QUEUE_LIMIT = 200

import array  # noqa: E402
import re  # noqa: E402

WAKE_RE = re.compile(
    r"([кк][оа][рр][аа]|k[o0]r[ae])",
    re.IGNORECASE)
_SPEECH_WORD_RE = re.compile(r"[а-яa-zё0-9]{3,}")


def _speech_words(text: str) -> set:
    return set(_SPEECH_WORD_RE.findall((text or "").lower()))


def _chunk_peak(chunk: bytes) -> int:
    if len(chunk) < 2:
        return 0
    a = array.array("h")
    a.frombytes(chunk[: len(chunk) - (len(chunk) % 2)])
    peak = 0
    for v in a[::4]:
        av = -v if v < 0 else v
        if av > peak:
            peak = av
    return peak


def _wake_extract(text: str) -> tuple[bool, str]:
    m = WAKE_RE.search(text or "")
    if not m:
        return False, ""
    after = (text or "")[m.end():].strip(" ,!.:;—–-\t")
    return True, after


class SpeechEarsSession:
    """Одна WebSocket-сессия стримингового STT: PCM в → Vosk → JSON-события out."""

    def __init__(self, model, send, command_timeout: float = COMMAND_TIMEOUT_SEC,
                 dialog_timeout: float = DIALOG_TIMEOUT_SEC) -> None:
        self._model = model
        self._send = send
        self._command_timeout = float(command_timeout)
        self._dialog_timeout = float(dialog_timeout)
        self._queue: queue.Queue = queue.Queue()
        self._rec = None
        self._state = "idle"
        self._deadline = 0.0
        self._in_speech = False
        self._stopped = False
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def start(self) -> None:
        from vosk import KaldiRecognizer
        self._rec = KaldiRecognizer(self._model, 16000)
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="speech-stt")
        self._thread.start()

    def open_dialogue(self) -> None:
        if self._stopped:
            return
        self._state = "dialogue"
        self._deadline = time.time() + self._dialog_timeout
        self._send({"event": "dialog_open",
                    "seconds": int(self._dialog_timeout)})

    def feed(self, pcm: bytes) -> None:
        if not self._stopped and self._rec is not None:
            if self._queue.qsize() < QUEUE_LIMIT:
                self._queue.put(pcm)

    def stop(self) -> None:
        self._stopped = True
        self._queue.put(None)

    def _run(self) -> None:
        while True:
            try:
                item = self._queue.get(timeout=0.5)
            except queue.Empty:
                item = None
            if item is None:
                break
            self._process_audio(item)
            if (self._state in ("command", "dialogue")
                    and time.time() > self._deadline):
                was_dialogue = self._state == "dialogue"
                self._state = "idle"
                self._emit({"event": "dialog_timeout" if was_dialogue
                            else "timeout"})

    def _emit(self, payload: dict) -> None:
        if self._loop is not None:
            asyncio.run_coroutine_threadsafe(self._send(payload), self._loop)

    def _process_audio(self, chunk: bytes) -> None:
        if not self._in_speech:
            if _chunk_peak(chunk) < SILENCE_PEAK:
                return
            self._in_speech = True
        try:
            is_final = self._rec.AcceptWaveform(chunk)
        except Exception:
            return
        if is_final:
            self._in_speech = False
            text = ""
            try:
                text = json.loads(self._rec.Result() or "{}").get("text", "").strip()
            except ValueError:
                pass
            if text:
                self._handle_utterance(text)
            return
        try:
            partial = json.loads(self._rec.PartialResult() or "{}").get("partial", "")
        except ValueError:
            partial = ""
        if partial:
            if self._state == "idle":
                is_wake_p, _ = _wake_extract(partial)
                if is_wake_p:
                    self._state = "command"
                    self._deadline = time.time() + self._command_timeout
                    self._emit({"event": "wake", "text": partial, "partial": True})
                    return
            elif self._state == "command":
                self._deadline = time.time() + self._command_timeout
            elif self._state == "dialogue":
                self._deadline = time.time() + self._dialog_timeout
            self._emit({"event": "partial", "text": partial})

    def _handle_utterance(self, text: str) -> None:
        is_wake, after = _wake_extract(text)
        if self._state == "idle":
            if not is_wake:
                self._emit({"event": "ignored", "text": text})
                return
            self._emit({"event": "wake", "text": text})
            if len(after) >= 2:
                self._deliver(after)
            else:
                self._state = "command"
                self._deadline = time.time() + self._command_timeout
        elif self._state == "command":
            is_wake_c, after_c = _wake_extract(text)
            if is_wake_c and len(after_c) < 2:
                self._deadline = time.time() + self._command_timeout
                return
            if not is_wake_c and len(_speech_words(text)) < 2:
                self._deadline = time.time() + self._command_timeout
                return
            self._state = "idle"
            self._deliver(after_c if (is_wake_c and len(after_c) >= 2) else text)
        else:  # dialogue
            if is_wake and len(after) >= 2:
                self._deliver(after)
            else:
                self._deliver(text)
            self._state = "idle"

    def _deliver(self, text: str) -> None:
        self._emit({"event": "command", "text": text})


# ---------------------------------------------------------------------------
# HTTP / WebSocket сервер речи
# ---------------------------------------------------------------------------

class SpeechServer:
    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def status_payload(self) -> dict:
        vosk_model, vosk_path, err = _resolve_vosk_model()
        vosk_status = {
            "id": "vosk", "kind": "ears", "state": "connected" if vosk_model else "not-configured",
            "detail": f"Модель Vosk: {vosk_path}" if vosk_path else (err or "модель не задана"),
        }
        piper_dir = DEFAULT_PIPER_DIR
        piper_files = _piper_voices(piper_dir)
        piper_status = {
            "id": "piper", "kind": "voice", "state": "connected" if piper_files else "not-configured",
            "detail": f"Голосов: {len(piper_files)}" if piper_files else "Укажите папку с голосами Piper",
            "models": piper_files,
        }
        pyttsx3_status = {
            "id": "pyttsx3", "kind": "voice", "state": "connected" if _pyttsx3_available() else "not-configured",
            "detail": "Системные голоса Windows (SAPI/eSpeak)" if _pyttsx3_available() else "pyttsx3 не установлен",
        }
        return {
            "status": "ok",
            "ts": time.time(),
            "ears": [vosk_status],
            "voices": [piper_status, pyttsx3_status],
        }

    async def _http(self, connection, request):
        path = request.path
        if path == "/health" and request.method == "GET":
            body = json.dumps({"status": "ok", "ts": time.time()}, ensure_ascii=False).encode("utf-8")
            return Response(200, "OK",
                            Headers([("Content-Type", "application/json; charset=utf-8")]), body)
        if path == "/status" and request.method == "GET":
            body = json.dumps(self.status_payload(), ensure_ascii=False).encode("utf-8")
            return Response(200, "OK",
                            Headers([("Content-Type", "application/json; charset=utf-8")]), body)
        if path == "/stt" and request.method == "POST":
            body = await request.read()
            try:
                model, _, err = _resolve_vosk_model()
                if model is None:
                    resp = {"ok": False, "error": err or "Vosk недоступен"}
                else:
                    from vosk import KaldiRecognizer
                    rec = KaldiRecognizer(model, 16000)
                    is_final = rec.AcceptWaveform(body)
                    text = ""
                    if is_final:
                        text = json.loads(rec.Result() or "{}").get("text", "").strip()
                    else:
                        text = json.loads(rec.PartialResult() or "{}").get("partial", "").strip()
                    resp = {"ok": True, "text": text, "final": is_final}
            except Exception as exc:  # noqa: BLE001
                resp = {"ok": False, "error": str(exc)}
            data = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            return Response(200, "OK",
                            Headers([("Content-Type", "application/json; charset=utf-8")]), data)
        if path == "/tts" and request.method == "POST":
            raw = await request.read()
            try:
                payload = json.loads(raw.decode("utf-8"))
            except ValueError:
                payload = {}
            text = payload.get("text", "")
            voice = payload.get("voice", "")
            piper_dir = payload.get("voices_dir", DEFAULT_PIPER_DIR)
            wav = _piper_synthesize(text, piper_dir, voice)
            if not wav and _pyttsx3_available():
                try:
                    import pyttsx3
                    import tempfile
                    engine = pyttsx3.init()
                    tmp = Path(tempfile.mkdtemp()) / "tts.wav"
                    engine.save_to_file(text, str(tmp))
                    engine.runAndWait()
                    if tmp.exists():
                        wav = tmp.read_bytes()
                except Exception:
                    pass
            if not wav:
                resp = {"ok": False, "error": "Синтез недоступен (Piper или pyttsx3)"}
                data = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                return Response(400, "Bad Request",
                                Headers([("Content-Type", "application/json; charset=utf-8")]), data)
            return Response(200, "OK",
                            Headers([("Content-Type", "audio/wav")]), wav)
        if path == "/stt/stream":
            # WebSocket апгрейд — пусть serve() обработает в handler.
            return None
        return Response(404, "Not Found",
                        Headers([("Content-Type", "text/plain; charset=utf-8")]),
                        b"Not found")

    async def _ws_stt_stream(self, ws):
        """WebSocket потокового STT: клиент шлёт PCM, сервер шлёт события."""
        model, _, err = _resolve_vosk_model()
        if model is None:
            await ws.send(json.dumps({"event": "error", "text": err or "Vosk недоступен"},
                                     ensure_ascii=False))
            return
        session = SpeechEarsSession(model, lambda p: None)
        session._loop = asyncio.get_running_loop()

        async def send_out(payload: dict) -> None:
            await ws.send(json.dumps(payload, ensure_ascii=False))

        session._send = send_out
        session.start()
        await ws.send(json.dumps({"event": "ready", "model": "vosk"},
                                 ensure_ascii=False))
        try:
            async for raw in ws:
                if isinstance(raw, (bytes, bytearray, memoryview)):
                    session.feed(bytes(raw))
                else:
                    try:
                        data = json.loads(raw)
                    except ValueError:
                        continue
                    kind = data.get("type")
                    if kind == "stop":
                        session.stop()
                        await ws.send(json.dumps({"event": "stopped"}, ensure_ascii=False))
                        break
                    elif kind == "dialog-open":
                        session.open_dialogue()
        finally:
            session.stop()

    async def main(self) -> None:
        async def handler(ws):
            path = ws.request.path
            if path == "/stt/stream":
                await self._ws_stt_stream(ws)
            else:
                await ws.close()

        async def http_conn(connection, request):
            return await self._http(connection, request)

        async with serve(handler, HOST, PORT, process_request=http_conn) as server:
            print(f"Bastet speech server: http://{HOST}:{PORT}/  ws://{HOST}:{PORT}/stt/stream")
            await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(SpeechServer().main())