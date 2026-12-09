"""Ears (STT) and voice (TTS) providers behind one interface each.

Mirrors brains.py pattern: honest statuses, real implementations when the
runtime is present, no faking. Pipeline per architecture.md:
  BrowserEars  - Web Speech API in the UI (interim working loop today)
  VoskEars     - offline Vosk (needs official wheel + model files)
  PiperVoice   - offline Piper (needs package + .onnx voice)
  NoneVoice    - silent placeholder when TTS is unavailable
  BrowserVoice - Web Speech synthesis in the UI (interim)

Audio format contract for VoskEars: 16-bit mono PCM frames as bytes,
sample rate from model (typically 16000).
"""

from __future__ import annotations

import importlib.util
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class VoiceStatus:
    id: str
    kind: str  # ears | voice
    state: str  # connected | not-configured | error
    detail: str = ""
    models: list[str] = field(default_factory=list)


# --------------------------------------------------------------------- ears

class EarsProvider:
    """Interface every speech-recognition source implements."""

    id: str = "base"
    kind: str = "ears"

    def status(self) -> VoiceStatus:
        raise NotImplementedError

    def feed(self, pcm: bytes, sample_rate: int) -> list[str]:
        """Feed PCM frames; return finalized utterances heard so far."""
        return []


class BrowserEars(EarsProvider):
    """Recognition happens in the browser (Web Speech API). The core only
    reports the plan honestly - the actual listening is UI-side."""

    id = "browser"
    kind = "ears"

    def status(self) -> VoiceStatus:
        return VoiceStatus(id=self.id, kind=self.kind, state="connected",
                           detail="Распознавание в браузере (Web Speech): работает в Web UI; офлайн Vosk — серверный путь")


class VoskEars(EarsProvider):
    """Offline Vosk recognizer. vosk wheel is built per-Python by the
    project; on CPython 3.14 a wheel may simply not exist yet - status()
    then honestly says so instead of pretending."""

    id = "vosk"
    kind = "ears"

    def __init__(self, model_dir: str = "") -> None:
        self.model_dir = model_dir
        self._recognizer = None
        self._pending: list[str] = []

    def status(self) -> VoiceStatus:
        if importlib.util.find_spec("vosk") is None:
            return VoiceStatus(id=self.id, kind=self.kind, state="not-configured",
                               detail="Пакет vosk не установлен (для Python 3.14 колесо может отсутствовать; серверный путь — Python 3.11/3.12)")
        if not self.model_dir or not Path(self.model_dir).is_dir():
            return VoiceStatus(id=self.id, kind=self.kind, state="not-configured",
                               detail="Укажите папку с моделью Vosk (официальный пакет модели, напр. vosk-model-small-ru)")
        return VoiceStatus(id=self.id, kind=self.kind, state="connected",
                           detail=f"Модель Vosk: {self.model_dir}")

    def _ensure(self):
        if self._recognizer is None:
            from vosk import KaldiRecognizer, Model  # local import: optional dep

            self._recognizer = KaldiRecognizer(Model(self.model_dir), 16000)
        return self._recognizer

    def feed(self, pcm: bytes, sample_rate: int) -> list[str]:
        import json as _json

        rec = self._ensure()
        out: list[str] = []
        if rec.AcceptWaveform(pcm):
            text = _json.loads(rec.Result()).get("text", "").strip()
            if text:
                out.append(text)
        return out


# ------------------------------------------------------------------ voices

class VoiceProvider:
    """Interface every speech-synthesis source implements."""

    id: str = "base"
    kind: str = "voice"

    def status(self) -> VoiceStatus:
        raise NotImplementedError

    def synthesize(self, text: str) -> bytes:
        """Return WAV bytes for text, or b'' when speech is unavailable."""
        return b""


class NoneVoice(VoiceProvider):
    id = "none"
    kind = "voice"

    def status(self) -> VoiceStatus:
        return VoiceStatus(id=self.id, kind=self.kind, state="not-configured",
                           detail="Озвучка выключена / недоступна: ответ только текстом")


class BrowserVoice(VoiceProvider):
    """Synthesis happens in the browser (Web Speech). Core synthesizes
    nothing; the UI speaks replies when this provider is active."""

    id = "browser"
    kind = "voice"

    def status(self) -> VoiceStatus:
        return VoiceStatus(id=self.id, kind=self.kind, state="connected",
                           detail="Синтез речи в браузере (Web Speech): голоса системы; офлайн Piper — серверный путь")


class PiperVoice(VoiceProvider):
    """Offline Piper TTS. Needs the piper-tts package and a voice pair
    (<name>.onnx + <name>.onnx.json) in the configured directory."""

    id = "piper"
    kind = "voice"

    def __init__(self, voices_dir: str = "", voice_name: str = "") -> None:
        self.voices_dir = voices_dir
        self.voice_name = voice_name

    def _voice_files(self) -> list[Path]:
        if not self.voices_dir:
            return []
        d = Path(self.voices_dir)
        if not d.is_dir():
            return []
        return sorted(d.glob("*.onnx"))

    def _target(self) -> Path | None:
        files = self._voice_files()
        if self.voice_name:
            want = Path(self.voices_dir) / (self.voice_name + ".onnx")
            return want if want.is_file() else None
        return files[0] if files else None

    def status(self) -> VoiceStatus:
        if importlib.util.find_spec("piper") is None and shutil.which("piper") is None:
            return VoiceStatus(id=self.id, kind=self.kind, state="not-configured",
                               detail="Пайпер не установлен: pip install piper-tts или бинарь piper в PATH")
        files = self._voice_files()
        if not files:
            return VoiceStatus(id=self.id, kind=self.kind, state="not-configured",
                               detail="Укажите папку с голосами Piper (.onnx + .onnx.json)")
        names = [f.stem for f in files]
        target = self._target()
        detail = f"Голос: {target.stem}" if target else "Выберите голос Piper"
        return VoiceStatus(id=self.id, kind=self.kind, state="connected",
                           detail=detail, models=names)

    def synthesize(self, text: str) -> bytes:
        target = self._target()
        if target is None or not text.strip():
            return b""
        # piper-tts python API (PiperVoice + config json sidecar)
        try:
            from piper import PiperVoice as _PiperVoice  # local import: optional dep
            import io
            import wave

            voice = _PiperVoice.load(str(target), config_path=str(target) + ".json")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                voice.synthesize(text, wf)
            return buf.getvalue()
        except Exception:
            pass
        # binary fallback: piper.exe on PATH, JSON in -> WAV out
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


def build_voice_providers(cfg: dict) -> tuple[dict, dict, str, str]:
    """Build ears/voice provider dicts from settings; return
    (ears, voices, active_ears_id, active_voice_id). Defaults: browser
    ears + browser voice (the interim working loop in the Web UI)."""
    ears = {
        "browser": BrowserEars(),
        "vosk": VoskEars(model_dir=cfg.get("vosk_model_dir", "")),
    }
    voices = {
        "browser": BrowserVoice(),
        "piper": PiperVoice(voices_dir=cfg.get("piper_voices_dir", ""),
                            voice_name=cfg.get("piper_voice", "")),
        "none": NoneVoice(),
    }
    active_ears = cfg.get("_active_ears", "browser") or "browser"
    active_voice = cfg.get("_active_voice", "browser") or "browser"
    if active_ears not in ears:
        active_ears = "browser"
    if active_voice not in voices:
        active_voice = "browser"
    return ears, voices, active_ears, active_voice


