"""Каталог бесплатных моделей Vosk (офлайн-слух) и загрузчик «по кнопке».

Симметрично piper_voices.py: модель НЕ вкладывается в программу (~40–45 МБ
каждая), владелец скачивает только нужный язык: русский, испанский,
английский. Источник — официальный сайт Vosk (alphacephei.com), лицензии
моделей Apache 2.0.

Модель — это папка <id>/ с признаками модели Vosk (conf/model.conf или
папка am/). Скачивание атомарное: zip во временный .part, распаковка,
проверка, удаление архива.
"""

from __future__ import annotations

import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

VOSK_BASE_URL = "https://alphacephei.com/vosk/models"


@dataclass(frozen=True)
class VoskModelSpec:
    id: str        # vosk-model-small-ru-0.22
    title: str     # человекочитаемое имя
    lang: str      # русский | испанский | английский
    size_mb: int   # примерно — честно предупреждаем о размере


_CATALOG: tuple[VoskModelSpec, ...] = (
    VoskModelSpec("vosk-model-small-ru-0.22", "Русский (лёгкая)",
                  "русский", 45),
    VoskModelSpec("vosk-model-small-es-0.42", "Испанский (лёгкая)",
                  "испанский", 45),
    VoskModelSpec("vosk-model-small-en-us-0.15", "Английский, США (лёгкая)",
                  "английский", 40),
)

CATALOG: dict[str, VoskModelSpec] = {spec.id: spec for spec in _CATALOG}


def model_dir_ok(path: Path) -> bool:
    """Папка похожа на рабочую модель Vosk (есть conf или am)."""
    if not path.is_dir():
        return False
    return (path / "conf" / "model.conf").is_file() or (path / "am").is_dir()


def catalog_snapshot(base_dir: str | Path) -> list[dict]:
    """Каталог для UI: каждая модель + установлен ли она уже на диск."""
    base = Path(base_dir) if base_dir else Path()
    out = []
    for spec in _CATALOG:
        out.append({
            "id": spec.id, "title": spec.title, "lang": spec.lang,
            "size_mb": spec.size_mb,
            "installed": model_dir_ok(base / spec.id),
        })
    return out


def find_installed_model(base_dir: str | Path) -> str:
    """Первая установленная модель в папке (для автоподхвата пути)."""
    base = Path(base_dir) if base_dir else Path()
    if not base.is_dir():
        return ""
    for spec in _CATALOG:
        candidate = base / spec.id
        if model_dir_ok(candidate):
            return str(candidate)
    # Модель не из каталога — тоже подойдёт, если владелец указал свою.
    for child in sorted(base.iterdir()):
        if child.is_dir() and child.name.startswith("vosk-model") \
                and model_dir_ok(child):
            return str(child)
    return ""


def download_model(model_id: str, base_dir: str | Path,
                   progress=None) -> dict:
    """Скачать и распаковать модель. progress(percent: int) — опционально.

    Возвращает {ok, model_dir?} или {ok: False, error}.
    """
    spec = CATALOG.get(model_id)
    if spec is None:
        return {"ok": False, "error": f"Неизвестная модель: {model_id}"}
    base = Path(base_dir)
    target = base / model_id
    if model_dir_ok(target):
        return {"ok": True, "model_dir": str(target), "already": True}
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return {"ok": False, "error": f"Не создана папка моделей: {exc}"}

    url = f"{VOSK_BASE_URL}/{model_id}.zip"
    zip_path = base / f"{model_id}.zip"
    tmp = Path(str(zip_path) + ".part")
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
        if tmp.stat().st_size < 1024 * 1024:
            tmp.unlink(missing_ok=True)
            return {"ok": False,
                    "error": "Архив слишком маленький — похоже, скачался не тот ответ"}
        if progress:
            progress(100)
        with zipfile.ZipFile(tmp) as zf:
            zf.extractall(base)
        tmp.unlink(missing_ok=True)
        zip_path.unlink(missing_ok=True)
    except zipfile.BadZipFile:
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": "Архив повреждён — попробуйте скачать ещё раз"}
    except Exception as exc:  # noqa: BLE001 — честная ошибка владельцу
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": f"Не удалось скачать модель: {exc}"}

    if not model_dir_ok(target):
        return {"ok": False,
                "error": "Архив распакован, но модель не выглядит целой"}
    return {"ok": True, "model_dir": str(target)}