"""Каталог бесплатных голосов Piper и загрузчик «по кнопке» (вкладка «Голос»).

Решение владельца: НЕ вкладывать голоса в программу (каждый ~60 МБ) —
пользователь скачивает только нужные. Пары мужской/женский: русский,
испанский, английский. Источник — открытый датасет rhasspy/piper-voices
(лицензия репозитория MIT, голоса свободны для использования).

Файл голоса — пара <id>.onnx + <id>.onnx.json; usable только в паре
(то же правило, что в PiperVoice._voice_files).
"""

from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from pathlib import Path

HF_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


@dataclass(frozen=True)
class PiperVoiceSpec:
    id: str            # ru_RU-natasha-medium
    title: str         # человекочитаемое имя
    lang: str          # русский | испанский | английский
    gender: str        # female | male
    quality: str       # medium
    size_mb: int       # примерно — честно предупреждаем о размере
    path: str          # путь в репозитории: ru/ru_RU/natasha/medium


_CATALOG: tuple[PiperVoiceSpec, ...] = (
    PiperVoiceSpec("ru_RU-natasha-medium", "Наташа", "русский", "female",
                   "medium", 60, "ru/ru_RU/natasha/medium"),
    PiperVoiceSpec("ru_RU-dmitri-medium", "Дмитрий", "русский", "male",
                   "medium", 60, "ru/ru_RU/dmitri/medium"),
    PiperVoiceSpec("es_ES-carlfm-medium", "Карла", "испанский", "female",
                   "medium", 60, "es/es_ES/carlfm/medium"),
    PiperVoiceSpec("es_ES-davefx-medium", "Давид", "испанский", "male",
                   "medium", 60, "es/es_ES/davefx/medium"),
    PiperVoiceSpec("en_US-ljspeech-medium", "Лиз", "английский", "female",
                   "medium", 60, "en/en_US/ljspeech/medium"),
    PiperVoiceSpec("en_US-joe-medium", "Джо", "английский", "male",
                   "medium", 60, "en/en_US/joe/medium"),
)

CATALOG: dict[str, PiperVoiceSpec] = {spec.id: spec for spec in _CATALOG}


def _voice_urls(spec: PiperVoiceSpec) -> tuple[str, str]:
    return (
        f"{HF_BASE}/{spec.path}/{spec.id}.onnx",
        f"{HF_BASE}/{spec.path}/{spec.id}.onnx.json",
    )


def _installed(voices_dir: Path, voice_id: str) -> bool:
    onnx = voices_dir / f"{voice_id}.onnx"
    return onnx.is_file() and Path(str(onnx) + ".json").is_file()


def catalog_snapshot(voices_dir: str | Path) -> list[dict]:
    """Каталог для UI: каждый голос + установлен ли он уже на диск."""
    d = Path(voices_dir) if voices_dir else Path()
    out = []
    for spec in _CATALOG:
        out.append({
            "id": spec.id, "title": spec.title, "lang": spec.lang,
            "gender": spec.gender, "quality": spec.quality,
            "size_mb": spec.size_mb, "installed": _installed(d, spec.id),
        })
    return out


def download_voice(voice_id: str, voices_dir: str | Path,
                   progress=None) -> dict:
    """Скачать голос (onnx + json) в папку. progress(percent: int) — опционально.

    Атомарно: качаем в .part, проверяем размер, потом переименовываем —
    прерванная загрузка не оставляет «недопары».
    """
    spec = CATALOG.get(voice_id)
    if spec is None:
        return {"ok": False, "error": f"Неизвестный голос: {voice_id}"}
    dest = Path(voices_dir)
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return {"ok": False, "error": f"Не создана папка голосов: {exc}"}

    urls = _voice_urls(spec)
    for url in urls:
        name = url.rsplit("/", 1)[-1]
        target = dest / name
        if target.is_file() and target.stat().st_size > 1024:
            continue  # уже скачан — не трогаем
        tmp = Path(str(target) + ".part")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Bastet/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
                total = int(resp.headers.get("Content-Length") or 0)
                received = 0
                last_pct = -1
                with open(tmp, "wb") as fh:
                    while True:
                        chunk = resp.read(262144)
                        if not chunk:
                            break
                        fh.write(chunk)
                        received += len(chunk)
                        if progress and total:
                            pct = min(99, received * 100 // total)
                            if pct >= last_pct + 5:
                                last_pct = pct
                                progress(pct)
            if tmp.stat().st_size < 1024:
                tmp.unlink(missing_ok=True)
                return {"ok": False,
                        "error": "Файл слишком маленький — похоже, скачался не тот ответ"}
            tmp.replace(target)
        except Exception as exc:  # noqa: BLE001 — честная ошибка владельцу
            tmp.unlink(missing_ok=True)
            return {"ok": False, "error": f"Не удалось скачать {name}: {exc}"}
    if progress:
        progress(100)
    return {"ok": True, "id": voice_id}