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
import sys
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
            detail = ("Укажите папку с моделью Vosk (официальный пакет модели, "
                      "напр. vosk-model-small-ru)")
            if self.model_dir:
                detail = (f"Папка модели не найдена: {self.model_dir} — "
                          "скачайте модель кнопкой «Скачать» в списке ниже или "
                          "укажите путь к установленной модели")
            return VoiceStatus(id=self.id, kind=self.kind,
                               state="not-configured", detail=detail)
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
                           detail="Синтез системными голосами браузера (Web Speech): работает в Web UI; офлайн pyttsx3/Piper — серверный путь")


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
        # A Piper voice is only usable with BOTH the model and its config
        # sidecar (<name>.onnx + <name>.onnx.json). Listing half-installed
        # voices makes the UI offer selections that fail at synthesis time,
        # so we only surface complete pairs here.
        return sorted(f for f in d.glob("*.onnx")
                      if Path(str(f) + ".json").is_file())

    def _target(self) -> Path | None:
        files = self._voice_files()
        if self.voice_name:
            want = Path(self.voices_dir) / (self.voice_name + ".onnx")
            if want.is_file() and Path(str(want) + ".json").is_file():
                return want
            # The configured voice is incomplete (missing .onnx.json) — fall
            # back to the first fully-installed voice so TTS keeps working
            # instead of going silent.
            return files[0] if files else None
        return files[0] if files else None

    def status(self) -> VoiceStatus:
        # Check for piper-tts Python package OR piper binary in PATH OR known local binary
        piper_exe = shutil.which("piper")
        if piper_exe is None:
            # Check known local installation
            local_piper = Path("C:/Bastet_comercia/models/bin/piper/piper.exe")
            if local_piper.exists():
                piper_exe = str(local_piper)
        if importlib.util.find_spec("piper") is None and piper_exe is None:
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
                # piper-tts 1.9+: synthesize_wav writes a valid WAV (sets
                # channels/rate via set_wav_format). synthesize() returns an
                # AudioChunk generator and does NOT accept a wave file.
                voice.synthesize_wav(text, wf)
            return buf.getvalue()
        except Exception:
            pass
        # binary fallback: piper.exe on PATH or known local binary, JSON in -> WAV out
        exe = shutil.which("piper")
        if exe is None:
            local_piper = Path("C:/Bastet_comercia/models/bin/piper/piper.exe")
            if local_piper.exists():
                exe = str(local_piper)
        if exe:
            import subprocess

            proc = subprocess.run(
                [exe, "--model", str(target), "--config", str(target) + ".json",
                 "--output_file", "-"],
                input=text.encode("utf-8"), capture_output=True, timeout=120)
            if proc.returncode == 0:
                return proc.stdout
        return b""


class Pyttsx3Voice(VoiceProvider):
    """Windows SAPI / eSpeak TTS via pyttsx3. Works out of the box on Windows."""

    id = "pyttsx3"
    kind = "voice"

    def __init__(self, voice_id: str = "", rate: int = 180, volume: float = 1.0) -> None:
        self.voice_id = voice_id
        self.rate = rate
        self.volume = volume
        self._engine = None

    def _get_engine(self):
        if self._engine is None:
            import pyttsx3
            self._engine = pyttsx3.init()
        return self._engine

    def _get_voices(self):
        try:
            engine = self._get_engine()
            return engine.getProperty("voices")
        except Exception:
            return []

    def status(self) -> VoiceStatus:
        if importlib.util.find_spec("pyttsx3") is None:
            return VoiceStatus(id=self.id, kind=self.kind, state="not-configured",
                               detail="Пакет pyttsx3 не установлен: pip install pyttsx3")
        voices = self._get_voices()
        if not voices:
            return VoiceStatus(id=self.id, kind=self.kind, state="connected",
                               detail="Голосов не найдено (проблема с SAPI/eSpeak)", models=[])
        names = []
        for v in voices:
            name = v.name or v.id
            lang = getattr(v, "languages", ["?"])[0] if getattr(v, "languages", None) else "?"
            gender = getattr(v, "gender", "?")
            names.append(f"{name} [{lang}] ({gender})")
        detail = f"Доступно системных голосов: {len(names)}"
        return VoiceStatus(id=self.id, kind=self.kind, state="connected",
                           detail=detail, models=names)

    def synthesize(self, text: str) -> bytes:
        if not text.strip():
            return b""
        try:
            import tempfile
            import os
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            engine.setProperty("volume", self.volume)

            if self.voice_id:
                engine.setProperty("voice", self.voice_id)

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            try:
                engine.save_to_file(text, tmp_path)
                engine.runAndWait()

                if os.path.exists(tmp_path):
                    with open(tmp_path, "rb") as f:
                        return f.read()
                return b""
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
        except Exception:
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
        "pyttsx3": Pyttsx3Voice(voice_id=cfg.get("pyttsx3_voice_id", ""),
                                 rate=cfg.get("pyttsx3_rate", 180),
                                 volume=cfg.get("pyttsx3_volume", 1.0)),
        "none": NoneVoice(),
    }
    active_ears = cfg.get("_active_ears", "browser") or "browser"
    active_voice = cfg.get("_active_voice", "browser") or "browser"
    if active_ears not in ears:
        active_ears = "browser"
    if active_voice not in voices:
        active_voice = "browser"
    return ears, voices, active_ears, active_voice


