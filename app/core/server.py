"""Bastet core server: serves the Studio/widget UI and the /core/stream
WebSocket (conversation states + brain replies), per architecture.md.

Vertical slice (F01+F02):
- GET  /            -> UI (app/ui/index.html)
- WS   /core/stream -> JSON events: {type: user|state|reply|error|providers, ...}
- POST /api/brain/select   {provider, config}  -> choose brain source
- POST /api/brain/probe    {}                  -> statuses of all providers
- POST /api/chat/clear     {}                  -> clear history
- WS (S10/F05)           -> memory/memory-add/memory-delete/memory-soul

Run:  python -m core.server   (from app/ directory, venv activated)
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Optional
from datetime import date, datetime, timedelta
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect as ws_connect
from websockets.http11 import Response
from websockets.datastructures import Headers  # noqa: F401  (re-exported for tests)

from core.brains import BYOK_PRESETS, ByokBrain, EchoBrain, LocalBrain, SubscriptionBrain
from core.state import State
from core.tasks import CONFIRM_TIMEOUT_SECONDS, TaskRunner
from core.voice import build_voice_providers
from core import lan
from core import tools as tools_mod
from core import piper_voices
from core import vosk_models
from core import offline_ears

import os

APP_DIR = Path(__file__).resolve().parent.parent
UI_DIR = APP_DIR / "ui"
STATE_DIR = APP_DIR / "state"
DESIGN_DIR = APP_DIR.parent / "replica" / "design"
# По умолчанию ядро слушает только сам компьютер: LAN-режим включается
# явно (BASTET_LAN=1) и всегда с токеном — см. core/lan.py.
HOST = os.getenv("BASTET_HOST", "127.0.0.1")
PORT = int(os.getenv("BASTET_PORT", "8080"))
# LAN-режим: отдельный слушатель для телефона (HTTPS + токен).
LAN_ENABLED = os.getenv("BASTET_LAN", "0") not in ("0", "", "false", "no")
LAN_HOST = os.getenv("BASTET_LAN_HOST", "0.0.0.0")
LAN_PORT = int(os.getenv("BASTET_LAN_PORT", str(PORT + 1)))
LAN_TLS = os.getenv("BASTET_LAN_TLS", "1") not in ("0", "", "false", "no")
# Речевой сервер (отдельный процесс, порты 8090 по умолчанию).
SPEECH_SERVER_HOST = os.getenv("SPEECH_SERVER_HOST", "127.0.0.1")
SPEECH_SERVER_PORT = int(os.getenv("SPEECH_SERVER_PORT", "8095"))
SPEECH_SERVER_URL = f"http://{SPEECH_SERVER_HOST}:{SPEECH_SERVER_PORT}"
SPEECH_SERVER_AUTO_START = os.getenv("SPEECH_SERVER_AUTO_START", "1") not in ("0", "", "false", "no")

# Multi-currency money (F04): amounts are stored per record in minor units
# of their own currency; different currencies are never summed together.
SUPPORTED_CURRENCIES = (
    "USD", "EUR", "GBP", "CHF", "PLN", "CZK", "HUF", "SEK", "NOK", "DKK",
    "AED", "TRY", "UAH", "KZT", "RUB",
)

# Memory (S10/F05): kinds mirror schema.sql memory_notes. Soul and
# constitution are free-text settings the owner edits on the screen;
# both ride along in the brain system context.
MEMORY_KINDS = ("fact", "preference", "context")
MEMORY_KIND_LABELS = {"fact": "Факт", "preference": "Предпочтение",
                      "context": "Контекст"}
MEMORY_SOURCE_LABELS = {"voice": "голосом", "chat": "из чата",
                        "manual": "вручную"}
SOUL_SETTING, CONSTITUTION_SETTING = "soul_text", "constitution_text"
MEMORY_TEXT_MAX = 1000

# Проверка ключа BYOK ходит к оператору по сети. Жёсткий предел нужен и для
# продукта: при «зависшем» операторе кнопка «Проверить ключ» не должна
# держать открытым диалог в студии — вернём честный ответ об ошибке.
BYOK_PROBE_TIMEOUT = 12.0

# Reminders (S09/F03): напоминание, будильник и таймер живут в одной
# таблице. repeat=none — один раз; daily/weekly — переносятся на следующее
# срабатывание после того, как сработали.
REMINDER_KINDS = ("reminder", "alarm", "timer")
REMINDER_REPEATS = ("none", "daily", "weekly")
REMINDER_KIND_LABELS = {"reminder": "Напоминание", "alarm": "Будильник",
                        "timer": "Таймер"}
REMINDER_REPEAT_LABELS = {"none": "один раз", "daily": "каждый день",
                          "weekly": "каждую неделю"}
REMINDER_TEXT_MAX = 500
REMINDER_TICK_SECONDS = 1.0
# Как часто обновляем кэш сетевых проб провайдеров (сек).
PROVIDER_STATUS_TTL = 30.0


# --- «Руки»: модульные хелперы умений (calc / погода / поиск) --------------

import ast
import operator as _op
import urllib.parse as _urlparse
import urllib.request as _urlreq


_ALLOWED_CALC_BINOPS = {
    ast.Add: _op.add, ast.Sub: _op.sub, ast.Mult: _op.mul,
    ast.Div: _op.truediv, ast.FloorDiv: _op.floordiv, ast.Mod: _op.mod,
    ast.Pow: _op.pow,
}


def _safe_calc(expression: str) -> tuple[float | None, str]:
    """Безопасный калькулятор: только числа, + - * / // % ** и скобки.

    Никаких имён, функций, вызовов — выражение разбирается деревом ast
    и вычисляется вручную, поэтому произвольный код не выполнится.
    """
    expr = (expression or "").strip()
    if not expr:
        return None, "пустое выражение"
    if len(expr) > 200:
        return None, "выражение слишком длинное"
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        return None, f"синтаксис ({exc.msg})"

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_CALC_BINOPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (
                    abs(right) > 64 or abs(left) > 1e6):
                raise ValueError("степень слишком велика")
            return _ALLOWED_CALC_BINOPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = ev(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        raise ValueError("допустимы только числа и + - * / // % **")

    try:
        value = ev(tree)
    except ZeroDivisionError:
        return None, "деление на ноль"
    except (ValueError, OverflowError, RecursionError) as exc:
        return None, str(exc)
    if isinstance(value, float) and abs(value) >= 1e15:
        return None, "число слишком большое"
    if isinstance(value, float) and value == int(value):
        value = int(value)
    return value, ""


def _wttr_fetch(location: str) -> dict:
    """Забирает wttr.in j1 (бесплатно, без ключа). Бросает при ошибке сети."""
    url = "https://wttr.in/" + _urlparse.quote(location) + "?format=j1"
    req = _urlreq.Request(url, headers={"User-Agent": "Bastet/1.0"})
    with _urlreq.urlopen(req, timeout=15) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def _wttr_desc(rows: list | None) -> str:
    """Описание из j1: приоритет русской строки lang_ru."""
    for row in rows or []:
        if isinstance(row, dict) and row.get("value"):
            return str(row["value"])
    return ""


def _weather_now(city: str) -> dict:
    """Погода сейчас через wttr.in (умение «Руки»). Сеть — в потоке."""
    city = (city or "").strip()
    if not city:
        return {"ok": False, "summary": "Город не назван — спросите владельца"}
    try:
        data = _wttr_fetch(city)
    except Exception as exc:  # noqa: BLE001 — честный ответ об ошибке сети
        return {"ok": False, "summary": f"Погода не отвечает: {exc}"}
    try:
        cur = data["current_condition"][0]
        temp = cur.get("temp_C", "?")
        feels = cur.get("FeelsLikeC", "?")
        humidity = cur.get("humidity", "?")
        wind = cur.get("windspeedKmph", "?")
        desc = _wttr_desc(cur.get("lang_ru")) or \
            _wttr_desc(cur.get("weatherDesc"))
    except (KeyError, IndexError, TypeError):
        return {"ok": False, "summary": "Не понял ответ погоды"}
    return {"ok": True,
            "summary": (f"Погода в городе {city}: {temp}°C"
                        + (f" (ощущается как {feels}°C)" if feels != "?" else "")
                        + (f", {desc}" if desc else "")
                        + f". Влажность {humidity}%, ветер {wind} км/ч.")}


def _weather_detail(location: str) -> dict:
    """Виджет погоды: сейчас + сегодня по часам + 3 дня (wttr.in j1).

    location — «город[, страна]» или «lat,lon» (геолокация). Возвращает
    {ok, city, current, today{date,max,min,hourly[]}, days[], summary}.
    """
    location = (location or "").strip()
    if not location:
        return {"ok": False, "city": "", "summary": "Место не указано"}
    try:
        data = _wttr_fetch(location)
    except Exception as exc:  # noqa: BLE001 — честный ответ об ошибке сети
        return {"ok": False, "city": location,
                "summary": f"Погода не отвечает: {exc}"}
    try:
        cur = data["current_condition"][0]
        current = {
            "temp": cur.get("temp_C"),
            "feels": cur.get("FeelsLikeC"),
            "humidity": cur.get("humidity"),
            "wind": cur.get("windspeedKmph"),
            "desc": _wttr_desc(cur.get("lang_ru"))
            or _wttr_desc(cur.get("weatherDesc")),
        }
        weather_days = data.get("weather") or []
        days = []
        for wd in weather_days[:3]:
            hourly = wd.get("hourly") or []
            desc = ""
            for h in hourly:
                desc = _wttr_desc(h.get("lang_ru")) or \
                    _wttr_desc(h.get("weatherDesc"))
                if desc:
                    break
            days.append({"date": wd.get("date"), "max": wd.get("maxtempC"),
                         "min": wd.get("mintempC"), "desc": desc})
        today = weather_days[0] if weather_days else {}
        hourly = []
        for h in (today.get("hourly") or []):
            t = str(h.get("time", "")).zfill(4)
            label = f"{t[:-2]}:{t[-2:]}" if len(t) == 4 else t
            hourly.append({"t": label, "temp": h.get("tempC"),
                           "desc": _wttr_desc(h.get("lang_ru"))
                           or _wttr_desc(h.get("weatherDesc"))})
        temp = current["temp"]
        summary = (f"Погода в городе {location}: {temp}°C"
                   if temp is not None else f"Погода: {location}")
        return {"ok": True, "city": location, "current": current,
                "today": {"date": today.get("date"),
                          "max": today.get("maxtempC"),
                          "min": today.get("mintempC"),
                          "hourly": hourly},
                "days": days, "summary": summary}
    except (KeyError, IndexError, TypeError):
        return {"ok": False, "city": location, "summary": "Не понял ответ погоды"}


def _web_search(state: State, query: str) -> dict:
    """Поиск: свой SearXNG (настройка searxng_url) или DuckDuckGo."""
    query = (query or "").strip()
    if not query:
        return {"ok": False, "summary": "Пустой запрос"}

    # 1. Собственный SearXNG, если задан.
    searxng = state.get_setting("searxng_url", "").strip().rstrip("/")
    if searxng:
        url = searxng + "/search?" + _urlparse.urlencode(
            {"q": query, "format": "json"})
        req = _urlreq.Request(url, headers={"User-Agent": "Bastet/1.0"})
        try:
            with _urlreq.urlopen(req, timeout=15) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
            items = data.get("results") or []
            lines = [f"- {r.get('title', '?')}: {r.get('url', '')}"
                     for r in items[:6]]
            if not lines:
                return {"ok": True, "summary": "Ничего не найдено"}
            return {"ok": True, "summary": "Результаты поиска:\n" + "\n".join(lines)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "summary": f"SearXNG не ответил: {exc}"}

    # 2. DuckDuckGo Instant Answer API (JSON — надёжнее HTML).
    try:
        url = ("https://api.duckduckgo.com/?" + _urlparse.urlencode({
            "q": query, "format": "json", "no_html": "1", "no_redirect": "1"}))
        req = _urlreq.Request(url, headers={
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36")})
        with _urlreq.urlopen(req, timeout=15) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        abstract = data.get("AbstractText", "").strip()
        related = data.get("RelatedTopics") or []
        lines = []
        if abstract:
            lines.append(abstract[:500])
        for item in related[:4]:
            if isinstance(item, dict):
                t = (item.get("Text") or "").strip()
                u = (item.get("FirstURL") or "").strip()
                if t and u:
                    lines.append(f"- {t[:200]}: {u}")
        if lines:
            return {"ok": True, "summary": "Результаты поиска:\n" + "\n".join(lines[:6])}
    except Exception:  # noqa: BLE001 — пробуем HTML fallback ниже
        pass

    # 3. DuckDuckGo HTML — запасной вариант (верстка меняется, парсим осторожно).
    try:
        url = "https://html.duckduckgo.com/html/?" + _urlparse.urlencode({"q": query})
        req = _urlreq.Request(url, headers={
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36")})
        with _urlreq.urlopen(req, timeout=15) as resp:  # noqa: S310
            html = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "summary": f"Поиск не ответил: {exc}"}
    import html as _html
    results = []
    # Актуальные селекторы DuckDuckGo: result__a, result__title, .web-result .result__a
    for m in re.finditer(
            r'class="(?:result__a|result__title)[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            html):
        href = _html.unescape(m.group(1))
        title = _html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        if not title:
            continue
        # Ссылки DDG — редиректы //duckduckgo.com/l/?uddg=<url>
        if "uddg=" in href:
            parsed = _urlparse.urlparse(
                "https:" + href if href.startswith("//") else href)
            href = (_urlparse.parse_qs(parsed.query).get("uddg") or [href])[0]
        if title and href:
            results.append(f"- {title}: {href}")
        if len(results) >= 6:
            break
    if results:
        return {"ok": True, "summary": "Результаты поиска:\n" + "\n".join(results)}
    # Если и HTML пуст — пробуем извлечь текст ответа из Abstract (если есть).
    abstract_match = re.search(
        r'<div class="result__snippet"[^>]*>(.*?)</div>', html, re.S)
    if abstract_match:
        snippet = _html.unescape(re.sub(r"<[^>]+>", " ", abstract_match.group(1))).strip()
        if snippet:
            return {"ok": True, "summary": snippet[:500]}
    return {"ok": True, "summary": "Ничего не найдено"}


def _clean_for_speech(text: str) -> str:
    """Чистит markdown и служебные знаки, чтобы голос не читал «звёздочки»,
    «косые черты» и решётки. Применяется ТОЛЬКО к синтезу — в чат уходит
    исходный текст."""
    t = str(text or "")
    t = re.sub(r"```.*?```", " … ", t, flags=re.S)        # блоки кода
    t = re.sub(r"`([^`]*)`", r"\1", t)                    # код в строке
    t = re.sub(r"\*\*([^*]*)\*\*", r"\1", t)              # жирный
    t = re.sub(r"\*([^*]*)\*", r"\1", t)                  # курсив/звёздочки
    t = re.sub(r"_{1,3}([^_]*)_{1,3}", r"\1", t)          # подчёркивания
    t = re.sub(r"^#{1,6}\s*", "", t, flags=re.M)          # заголовки
    t = re.sub(r"^\s*[-•]\s*", "", t, flags=re.M)         # маркеры списков
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)        # ссылки
    t = t.replace("|", " ")
    t = t.replace("/", " ")                               # косая черта
    t = re.sub(r"\s*—\s*", ", ", t)                       # тире → пауза
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


def _tool_answer_from_summaries(results: list[str]) -> str:
    """Готовый ответ для демо-мозга: человеческая сводка по результатам."""
    if not results:
        return "Ничего не удалось выполнить."
    lines = [r.split(" — ", 1)[-1].strip() or r for r in results]
    lines = [ln for ln in lines if ln]
    return " ".join(lines)[:600] or "Готово."


class Core:
    def __init__(self) -> None:
        self.state = State(STATE_DIR)
        self.clients: set = set()
        self.brains = self._build_brains()
        self.active_id = self.state.get_setting("active_brain", "echo") or "echo"
        self._build_voice()
        # S05: unconfirmed calendar events (voice/manual risky actions queue
        # here until the owner says yes; see F04 in recon).
        self.pending_events: dict[str, dict] = {}
        # F08: большие задачи работают в фоне. Рабочие папки — под state,
        # по одной на задачу; подтверждения ждут ответа владельца из UI.
        self.task_workspace = STATE_DIR / "tasks"
        self.task_runs: dict[str, asyncio.Task] = {}
        self.task_confirmations: dict[str, asyncio.Future] = {}
        # «Руки» (релиз 1, #14): подтверждения умений ждут ответа владельца.
        self.tool_confirmations: dict[str, asyncio.Future] = {}
        # Кэш погоды для карточки «Календаря»: {city, ts, result}.
        self._weather_cache: dict = {}
        # Идущие загрузки голосов Piper (защита от двойного клика).
        self._piper_downloads: set[str] = set()
        # Идущие загрузки моделей Vosk (защита от двойного клика).
        self._vosk_downloads: set[str] = set()
        # Модель Vosk грузится один раз на сервер и шарится между всеми
        # офлайн-сессиями слуха (KaldiRecognizer — на соединение).
        self._vosk_model = None
        self._vosk_model_path = ""
        # Диалоговое окно после ответа: можно задать следующий вопрос без имени.
        # storing deadline (epoch seconds). 0 = не в диалоге.
        self._dialogue_deadline: float = 0.0
        # Речевой сервер (отдельный процесс): subprocess + флаг доступности.
        self._speech_server_proc: Optional[subprocess.Popen] = None
        self._speech_available = False
        # Кэш сетевых проб провайдеров (локальный рантайм, BYOK): без него
        # каждое подключение к WebSocket ждало бы пробы и стопорило сервер.
        self._provider_probes: list[tuple[str, object]] = []
        self._provider_probes_at: float = 0.0
        self._provider_lock = threading.Lock()

    def _build_voice(self) -> None:
        cfg = self.state.get_json_setting("voice_config", {})
        # Путь к модели Vosk не задан ИЛИ указанной папки нет на диске
        # (частый случай: владелец вписал путь из примера-подсказки) —
        # подхватываем первую реально установленную модель из папки
        # загрузки (кнопка «Скачать» на «Слухе»).
        configured = str(cfg.get("vosk_model_dir") or "").strip()
        if not configured or not Path(configured).is_dir():
            found = vosk_models.find_installed_model(self._vosk_models_base())
            if found:
                cfg["vosk_model_dir"] = found
        cfg["_active_ears"] = self.state.get_setting("active_ears", "browser") or "browser"
        cfg["_active_voice"] = self.state.get_setting("active_voice", "browser") or "browser"
        (self.ears, self.voices,
         self.active_ears_id, self.active_voice_id) = build_voice_providers(cfg)

    # --- LAN-режим: доступ с телефона -------------------------------------
    def lan_token(self) -> str:
        """Код доступа для телефона. Создаётся один раз и живёт в state."""
        token = self.state.get_setting("lan_token", "")
        if not token:
            token = lan.new_token()
            self.state.set_setting("lan_token", token)
        return token

    def lan_ca_pem(self) -> str:
        """Сертификат локального CA — телефон должен ему довериться."""
        ca_cert, _, _ = lan.ensure_certs(STATE_DIR / "certs", lan.lan_ip())
        return ca_cert.read_text(encoding="utf-8")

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

    def provider_statuses(self, force: bool = False) -> list[dict]:
        """Статусы провайдеров.

        Проба локального рантайма и BYOK ходит по сети и занимает пару
        секунд. Клиент не должен ждать её: в кэше лежит последний результат
        (он обновляется фоновой задачей), а сама проба делается только если
        кэша ещё нет или его явно попросили обновить (force=True).
        """
        if not force and self._provider_probes:
            return self._provider_status_list()
        with self._provider_lock:
            if force or not self._provider_probes:
                probes = []
                for pid, brain in self.brains.items():
                    probes.append((pid, brain.status()))
                self._provider_probes = probes
                self._provider_probes_at = time.time()
        return self._provider_status_list()

    def _provider_status_list(self) -> list[dict]:
        out = []
        for pid, st in self._provider_probes:
            out.append({
                "id": st.id, "kind": st.kind, "state": st.state,
                "detail": st.detail, "models": st.models,
                "active": pid == self.active_id,
                "preset": st.preset, "preset_label": st.preset_label,
                "key_set": st.key_set,
                "url": getattr(self.brains.get(pid), "base_url", ""),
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

        cfg = self.state.get_json_setting("voice_config", {})
        return {
            "ears": pack(self.ears, self.active_ears_id),
            "voices": pack(self.voices, self.active_voice_id),
            "active_ears": self.active_ears_id,
            "active_voice": self.active_voice_id,
            "piper_config": {
                "voices_dir": cfg.get("piper_voices_dir", ""),
                "voice": cfg.get("piper_voice", ""),
            },
            "speech_server": {
                "url": SPEECH_SERVER_URL,
                "available": self._speech_available,
            },
        }

    # --- Речевой сервер (отдельный процесс) --------------------------------

    def start_speech_server(self) -> None:
        """Запускает speech_server.py как отдельный subprocess, если ещё не запущен."""
        if self._speech_server_proc is not None:
            return  # уже запущен
        if not SPEECH_SERVER_AUTO_START:
            return
        speech_server_path = APP_DIR / "core" / "speech_server.py"
        if not speech_server_path.is_file():
            return
        env = dict(os.environ)
        env["SPEECH_HOST"] = SPEECH_SERVER_HOST
        env["SPEECH_PORT"] = str(SPEECH_SERVER_PORT)
        env["SPEECH_VOSK_DIR"] = env.get("SPEECH_VOSK_DIR", "")
        env["SPEECH_PIPER_DIR"] = env.get("SPEECH_PIPER_DIR", "")
        self._speech_server_proc = subprocess.Popen(
            [sys.executable, str(speech_server_path)],
            env=env,
            cwd=str(APP_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"[core] речевой сервер запущен (PID {self._speech_server_proc.pid})",
              flush=True)

    def stop_speech_server(self) -> None:
        """Останавливает subprocess речевого сервера."""
        if self._speech_server_proc is not None:
            try:
                self._speech_server_proc.terminate()
                self._speech_server_proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                try:
                    self._speech_server_proc.kill()
                except Exception:  # noqa: BLE001
                    pass
            self._speech_server_proc = None
            print("[core] речевой сервер остановлен", flush=True)

    async def is_speech_available(self) -> bool:
        """Проверяет доступность речевого сервера через HTTP /health."""
        import urllib.request

        def _check() -> bool:
            try:
                req = urllib.request.Request(f"{SPEECH_SERVER_URL}/health")
                with urllib.request.urlopen(req, timeout=1.0) as resp:
                    return resp.status == 200
            except Exception:  # noqa: BLE001
                return False

        result = await asyncio.to_thread(_check)
        self._speech_available = result
        return result

    async def speech_stt(self, pcm: bytes) -> dict:
        """Отправляет PCM на речевой сервер /stt, возвращает {"ok", "text", "final"}."""
        import urllib.request
        import json as _json

        def _post() -> dict:
            try:
                req = urllib.request.Request(
                    f"{SPEECH_SERVER_URL}/stt",
                    data=pcm,
                    method="POST",
                    headers={"Content-Type": "application/octet-stream"},
                )
                with urllib.request.urlopen(req, timeout=10.0) as resp:
                    return _json.loads(resp.read().decode("utf-8"))
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "error": str(exc)}

        result = await asyncio.to_thread(_post)
        if not result.get("ok"):
            self._speech_available = False
        return result

    async def speech_tts(self, text: str, voice: str = "", voices_dir: str = "") -> bytes:
        """Отправляет текст на речевой сервер /tts, возвращает WAV байты."""
        import urllib.request
        import json as _json
        payload = _json.dumps({"text": text, "voice": voice, "voices_dir": voices_dir}).encode("utf-8")

        def _post() -> bytes:
            try:
                req = urllib.request.Request(
                    f"{SPEECH_SERVER_URL}/tts",
                    data=payload,
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=30.0) as resp:
                    return resp.read()
            except Exception as exc:  # noqa: BLE001
                return b""

        result = await asyncio.to_thread(_post)
        if not result:
            self._speech_available = False
        return result

    def speech_ws_url(self) -> str:
        """Возвращает WS URL для потокового STT."""
        ws_scheme = "ws" if SPEECH_SERVER_URL.startswith("http://") else "wss"
        return f"{ws_scheme}://{SPEECH_SERVER_HOST}:{SPEECH_SERVER_PORT}/stt/stream"

    async def _speech_reader(self, speech_ws, browser_ws) -> None:
        """Читает события из речевого сервера и шлёт их в браузерный WS.

        Запускается как фоновая задача при offline-start с речевым сервером.
        """
        import json as _json
        try:
            async for raw in speech_ws:
                try:
                    data = _json.loads(raw)
                except ValueError:
                    continue
                event = data.get("event", "")
                text = data.get("text", "")
                if event == "command":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear",
                             "event": "command", "text": text},
                            ensure_ascii=False))
                    await self.handle_user_text(text, source="voice")
                elif event == "wake":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear", "event": "wake",
                             "text": text,
                             "partial": data.get("partial", False)},
                            ensure_ascii=False))
                elif event == "partial":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear",
                             "event": "partial", "text": text},
                            ensure_ascii=False))
                elif event == "stopped":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear", "event": "stopped"},
                            ensure_ascii=False))
                    return
                elif event == "error":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear",
                             "event": "error", "text": text},
                            ensure_ascii=False))
                    return
                elif event == "dialog_open":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear",
                             "event": "dialog_open",
                             "seconds": data.get("seconds", 30)},
                            ensure_ascii=False))
                elif event in ("dialog_timeout", "timeout"):
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear", "event": event},
                            ensure_ascii=False))
                elif event == "ignored":
                    await browser_ws.send(
                        _json.dumps(
                            {"type": "offline-ear",
                             "event": "ignored", "text": text},
                            ensure_ascii=False))
        except Exception:  # noqa: BLE001
            pass

    async def _reply_audio_payload(self, text: str) -> tuple[bool, str]:
        """Prepare speech for a reply. Returns (speak_flag, audio_b64).

        speak_flag=True  → the browser should speak via Web Speech (browser
                           voice active, OR server-side synthesis unavailable
                           so we fall back — the owner is never left in silence).
        audio_b64        → base64 WAV the browser should play instead, or "".
        """
        import base64
        if self.active_voice_id == "none":
            return False, ""
        if self.active_voice_id == "browser":
            return True, ""
        # Если речевой сервер доступен — synthesizем через него (вынесенный
        # процесс, не конкурирует за CPU с ядром). Иначе — локальный Piper/pyttsx3.
        await self.is_speech_available()
        if self._speech_available:
            cfg = self.state.get_json_setting("voice_config", {})
            wav = await self.speech_tts(
                _clean_for_speech(text),
                voice=cfg.get("piper_voice", ""),
                voices_dir=cfg.get("piper_voices_dir", ""),
            )
            if wav:
                return False, base64.b64encode(wav).decode("ascii")
            # Речевой сервер не смог синтезировать — фолбэк на локальный.
        # Server-side voice (piper / pyttsx3): synthesize now. If it works we
        # send audio and tell the client NOT to use browser TTS; if synthesis
        # fails (missing package/model) we fall back to the browser voice.
        wav = b""
        provider = self.voices.get(self.active_voice_id)
        if provider and hasattr(provider, "synthesize"):
            # Синтезируем очищенный текст: голос не должен читать
            # «звёздочки» и «косые черты» из markdown.
            wav = await asyncio.to_thread(
                provider.synthesize, _clean_for_speech(text)) or b""
        if wav:
            return False, base64.b64encode(wav).decode("ascii")
        return True, ""

    def _preview_synth(self, provider_id: str, cfg_in: dict, text: str) -> dict:
        """Synthesize a preview phrase for the voice-settings «Прослушать»
        button. Uses the config from the form (merged over the saved config),
        so the owner hears the exact voice before saving. Returns a dict that
        is sent verbatim over the WS as {'type': 'voice-preview', ...}."""
        import base64
        from core.voice import PiperVoice, Pyttsx3Voice

        saved = self.state.get_json_setting("voice_config", {})
        merged = dict(saved)
        for k, v in (cfg_in or {}).items():
            if v:
                merged[k] = v

        if provider_id == "piper":
            prov = PiperVoice(voices_dir=merged.get("piper_voices_dir", ""),
                              voice_name=merged.get("piper_voice", ""))
        elif provider_id == "pyttsx3":
            prov = Pyttsx3Voice(
                voice_id=merged.get("pyttsx3_voice_id", ""),
                rate=int(merged.get("pyttsx3_rate", 180) or 180),
                volume=float(merged.get("pyttsx3_volume", 1.0) or 1.0))
        elif provider_id == "browser":
            return {"type": "voice-preview", "ok": False,
                    "error": "Браузерный голос синтезируется самим браузером — "
                             "эта кнопка нужна для серверных голосов (Piper / pyttsx3)."}
        else:
            return {"type": "voice-preview", "ok": False,
                    "error": f"Неизвестный голос: {provider_id or '(не выбран)'}"}

        st = prov.status()
        if st.state != "connected":
            return {"type": "voice-preview", "ok": False,
                    "error": st.detail or "Голос недоступен — проверьте настройки."}

        wav = prov.synthesize(text)
        if not wav:
            return {"type": "voice-preview", "ok": False,
                    "error": "Синтез вернул пустой результат. Убедитесь, что "
                             "установлен piper-tts (pip install piper-tts) и что "
                             "в папке лежат пары файлов .onnx + .onnx.json."}
        return {"type": "voice-preview", "ok": True, "format": "wav",
                "sample_rate": 22050,
                "data": base64.b64encode(wav).decode("ascii")}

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
        # Конфиг мозга изменился — статусы надо опросить заново.
        return {"ok": True, "providers": self.provider_statuses(force=True)}

    # --- S05 calendar + money ----------------------------------------------
    @staticmethod
    def _month_bounds(year: int, month: int) -> tuple[datetime, datetime, date, date]:
        first = datetime(year, month, 1)
        nxt = datetime(year + (month == 12), 1 if month == 12 else month + 1, 1)
        return first, nxt, first.date(), (nxt - timedelta(days=1)).date()

    @staticmethod
    def _parse_dt(value) -> float | None:
        """Accept ISO datetime, epoch seconds, or None; return epoch (local)."""
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).strip()
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None

    @staticmethod
    def _parse_day(value, fallback: date) -> date:
        if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            try:
                return date.fromisoformat(value)
            except ValueError:
                pass
        return fallback

    def planner_snapshot(self, year: int | None = None, month: int | None = None,
                         period: str = "month", currency: str | None = None) -> dict:
        today = date.today()
        year = year or today.year
        month = month or today.month
        if not (1 <= month <= 12):
            month = today.month
        if period == "day":
            d0 = d1 = today
            start_dt = datetime(today.year, today.month, today.day)
            end_dt = start_dt + timedelta(days=1)
        elif period == "week":
            d0 = today - timedelta(days=today.weekday())
            d1 = d0 + timedelta(days=6)
            start_dt = datetime(d0.year, d0.month, d0.day)
            end_dt = start_dt + timedelta(days=7)
        elif period == "year":
            d0, d1 = date(year, 1, 1), date(year, 12, 31)
            start_dt = datetime(year, 1, 1)
            end_dt = datetime(year + 1, 1, 1)
        else:  # month (default)
            start_dt, end_dt, d0, d1 = self._month_bounds(year, month)
        events = self.state.list_events(start_dt.timestamp(), end_dt.timestamp())
        # month grid always shows the calendar month of the requested year/month
        m_start, m_end, _md0, _md1 = self._month_bounds(year, month)
        month_events = self.state.list_events(m_start.timestamp(), m_end.timestamp())
        selected_currency = str(currency or "").strip().upper()
        if selected_currency in ("", "ALL") or selected_currency not in SUPPORTED_CURRENCIES:
            selected_currency = None
        records = self.state.list_money(d0.isoformat(), d1.isoformat(),
                                        currency=selected_currency)
        totals = self.state.money_totals(d0.isoformat(), d1.isoformat(),
                                         currency=selected_currency)
        return {
            "month": {"year": year, "month": month, "events": month_events},
            "period": period,
            "period_range": {"from": d0.isoformat(), "to": d1.isoformat()},
            "currency": selected_currency or "ALL",
            "currencies": self.state.list_currencies(d0.isoformat(), d1.isoformat()),
            "events": events,
            "money": {"records": records, "totals": totals},
            "pending": list(self.pending_events.values()),
            "today": today.isoformat(),
        }

    def add_event_request(self, data: dict) -> dict:
        """Validate an event; queue it instead of saving when it overlaps
        (or when explicitly unconfirmed). Returns {ok, pending|event, ...}."""
        title = str(data.get("title", "")).strip()
        if not title:
            return {"ok": False, "error": "Не указано название события"}
        start = self._parse_dt(data.get("start_at") or data.get("start"))
        if start is None:
            return {"ok": False, "error": "Не указана дата и время начала"}
        end = self._parse_dt(data.get("end_at") or data.get("end"))
        date_only = data.get("date_only") or None
        if date_only:
            date_only = self._parse_day(str(date_only), date.today()).isoformat()
        if end is not None and end <= start and not date_only:
            return {"ok": False, "error": "Конец события не позже начала"}
        try:
            reminder_min = int(data.get("reminder_min", 15))
        except (TypeError, ValueError):
            reminder_min = 15
        reminder_min = max(0, min(reminder_min, 7 * 24 * 60))
        source = data.get("source") if data.get("source") in ("manual", "voice") else "manual"
        ev = {"title": title, "start_at": start, "end_at": end,
              "date_only": date_only, "reminder_min": reminder_min, "source": source}
        conflicts = (self.state.overlapping_events(start, end)
                     if end is not None and not date_only else [])
        needs_confirm = bool(data.get("needs_confirm")) or bool(conflicts)
        if needs_confirm:
            pid = f"p{int(time.time() * 1000)}"
            pending = dict(ev, id=pid, conflicts=conflicts)
            self.pending_events[pid] = pending
            return {"ok": True, "pending": pending, "conflicts": conflicts}
        saved = self.state.add_event(**ev)
        return {"ok": True, "event": saved}

    def confirm_event(self, pending_id: str) -> dict:
        pending = self.pending_events.pop(pending_id, None)
        if pending is None:
            return {"ok": False, "error": "Заявка не найдена (уже подтверждена или отменена)"}
        ev = {k: pending[k] for k in
              ("title", "start_at", "end_at", "date_only", "reminder_min", "source")}
        saved = self.state.add_event(**ev)
        return {"ok": True, "event": saved}

    def cancel_pending_event(self, pending_id: str) -> bool:
        return self.pending_events.pop(pending_id, None) is not None

    MONEY_CATEGORIES = (
        "food", "transport", "housing", "health", "entertainment",
        "shopping", "income_other", "other",
    )

    def add_money_request(self, data: dict) -> dict:
        kind = data.get("kind")

        if kind not in ("income", "expense", "plan"):
            return {"ok": False, "error": "Вид записи — доход, расход или план"}
        text = str(data.get("amount", "")).replace("\u00a0", " ").replace("\u202f", " ").strip()
        text = text.replace(" ", "")
        if "," in text and "." in text:
            # European format: 1.234,56 (dot = thousands, comma = decimal)
            text = text.replace(".", "").replace(",", ".")
        elif "," in text:
            text = text.replace(",", ".")
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", text or "")
        if not m:
            raw_minor = data.get("amount_minor")
            if not isinstance(raw_minor, (int, float)) or float(raw_minor) <= 0:
                return {"ok": False, "error": "Укажите сумму, например 250 или 250.50"}
            amount_minor = int(raw_minor)
        else:
            amount_minor = int(round(float(m.group(1)) * 100))

        if amount_minor <= 0:
            return {"ok": False, "error": "Сумма должна быть больше нуля"}
        category = str(data.get("category") or "other").strip().lower()
        if category not in self.MONEY_CATEGORIES:
            category = "other"
        currency = str(data.get("currency") or "USD").strip().upper()
        if currency not in SUPPORTED_CURRENCIES:
            return {"ok": False,
                    "error": "Валюта — выберите доллар, евро или другую из списка"}
        occurred = self._parse_day(str(data.get("occurred_on") or ""), date.today())
        note = str(data.get("note") or "").strip() or None
        if note and len(note) > 200:
            note = note[:200]
        rec = self.state.add_money(kind, amount_minor, currency, category,
                                   note, occurred.isoformat())
        return {"ok": True, "record": rec}

    # --- S10 memory & soul (F05) ---------------------------------------------
    def _memory_snapshot(self, kind: str | None = None, search: str = "") -> dict:
        # Include superseded notes so client can render the supersede chain/history
        notes = self.state.list_memory(kind=kind, search=search, include_superseded=True)
        return {
            "notes": notes,
            "counts": self.state.memory_counts(),
            "soul": self.state.get_setting(SOUL_SETTING, ""),
            "constitution": self.state.get_setting(CONSTITUTION_SETTING, ""),
        }

    def add_memory_request(self, data: dict, default_source: str = "manual") -> dict:
        text = str(data.get("text", "")).strip()
        if not text:
            return {"ok": False, "error": "Пустая запись — напишите, что запомнить"}
        if len(text) > MEMORY_TEXT_MAX:
            return {"ok": False,
                    "error": f"Запись длиннее {MEMORY_TEXT_MAX} символов"}
        kind = str(data.get("kind") or "fact").strip().lower()
        if kind not in MEMORY_KINDS:
            kind = "fact"
        source = data.get("source") if data.get("source") in (
            "voice", "chat", "manual") else default_source
        supersedes_id = data.get("supersedes_id") or None
        note = self.state.add_memory(text, kind, source, supersedes_id)
        snap = self._memory_snapshot()
        return {"ok": True, "note": note, **snap}

    def delete_memory_request(self, note_id: str) -> dict:
        if not self.state.delete_memory(note_id or ""):
            return {"ok": False, "error": "Запись памяти не найдена"}
        return {"ok": True, **self._memory_snapshot()}

    def clear_memory_request(self) -> dict:
        """Test-only: clear all memory notes and soul/constitution."""
        with self.state._lock, self.state._connect() as conn:
            conn.execute("DELETE FROM memory_notes")
            conn.execute(
                "DELETE FROM settings WHERE key IN (?, ?)",
                (SOUL_SETTING, CONSTITUTION_SETTING),
            )
        return {"ok": True, **self._memory_snapshot()}

    # --- reminders (S09/F03) ------------------------------------------------
    def _reminder_snapshot(self) -> dict:
        items = self.state.list_reminders()
        upcoming = [r for r in items if r["active"]]
        fired = [r for r in items if not r["active"]]
        fired.sort(key=lambda r: r["fired_at"] or 0, reverse=True)
        return {
            "reminders": upcoming,
            "fired": fired[:20],
            "counts": {
                "upcoming": len(upcoming),
                "fired": len(fired),
                "total": len(items),
                "now": time.time(),
            },
        }

    def add_reminder_request(self, data: dict, default_source: str = "manual") -> dict:
        text = str(data.get("text", "")).strip()
        kind = str(data.get("kind") or "reminder").strip().lower()
        if kind not in REMINDER_KINDS:
            kind = "reminder"
        # The text is the substance of a reminder; for an alarm or a timer it
        # is an optional label, so an empty text gets a sensible default
        # instead of being rejected.
        if not text:
            if kind == "reminder":
                return {"ok": False,
                        "error": "Пустое напоминание — напишите, что напомнить"}
            text = {"alarm": "Будильник", "timer": "Таймер"}.get(kind, "Напоминание")
        if len(text) > REMINDER_TEXT_MAX:
            return {"ok": False,
                    "error": f"Текст длиннее {REMINDER_TEXT_MAX} символов"}
        repeat = str(data.get("repeat") or "none").strip().lower()
        if repeat not in REMINDER_REPEATS:
            repeat = "none"
        source = data.get("source") if data.get("source") in (
            "voice", "chat", "manual") else default_source
        try:
            fire_at = float(data.get("fire_at"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "Не понял время срабатывания"}
        if fire_at <= 0:
            return {"ok": False, "error": "Не понял время срабатывания"}
        reminder = self.state.add_reminder(text, kind, fire_at, repeat, source)
        return {"ok": True, "reminder": reminder, **self._reminder_snapshot()}

    def delete_reminder_request(self, reminder_id: str) -> dict:
        if not self.state.delete_reminder(reminder_id or ""):
            return {"ok": False, "error": "Напоминание не найдено"}
        return {"ok": True, **self._reminder_snapshot()}

    # --- tasks (F08) -------------------------------------------------------
    def _task_snapshot(self, task_id: str | None = None, status: str | None = None) -> dict:
        if task_id:
            task = self.state.get_task(task_id)
            if not task:
                return {"ok": False, "error": "Задача не найдена"}
            return {"ok": True, "task": task}
        tasks = self.state.list_tasks(status=status)
        return {"ok": True, "tasks": tasks, "counts": self.state.task_counts()}

    def add_task_request(self, data: dict, default_source: str = "manual") -> dict:
        goal = str(data.get("goal", "")).strip()
        if not goal:
            return {"ok": False, "error": "Пустая задача — напишите, что нужно сделать"}
        if len(goal) > 2000:
            return {"ok": False, "error": "Цель задачи длиннее 2000 символов"}
        settings = data.get("settings") or {}
        project_path = data.get("project_path") or None
        source = data.get("source") if data.get("source") in ("voice", "chat", "manual") else default_source
        task = self.state.add_task(goal, settings, project_path, source)
        full = self.state.get_task(task["id"]) or task
        return {"ok": True, "task": full, **self._task_snapshot()}

    def get_task_request(self, task_id: str) -> dict:
        return self._task_snapshot(task_id=task_id)

    def list_tasks_request(self, status: str | None = None) -> dict:
        return self._task_snapshot(status=status)

    def update_task_request(self, task_id: str, data: dict) -> dict:
        allowed = {"goal", "status", "plan", "current_step", "journal", "results", "settings", "project_path"}
        updates = {k: v for k, v in data.items() if k in allowed}
        if not updates:
            return {"ok": False, "error": "Нет полей для обновления"}
        ok = self.state.update_task(task_id, **updates)
        if not ok:
            return {"ok": False, "error": "Задача не найдена"}
        return {"ok": True, **self._task_snapshot(task_id=task_id)}

    def delete_task_request(self, task_id: str) -> dict:
        task_id = (task_id or "").strip()
        if not task_id:
            return {"ok": False, "error": "Задача не найдена"}
        # Идущую задачу сначала останавливаем, чтобы никто не писал
        # в папку, которую мы сейчас удаляем.
        self.stop_task(task_id)
        if not self.state.delete_task(task_id):
            return {"ok": False, "error": "Задача не найдена"}
        self._remove_task_workspace(task_id)
        return {"ok": True, **self._task_snapshot()}

    def _remove_task_workspace(self, task_id: str) -> None:
        """Удалить рабочую папку задачи (выход за пределы state/tasks запрещён)."""
        try:
            root = (self.task_workspace / task_id).resolve()
            root.relative_to(self.task_workspace.resolve())
        except (ValueError, OSError):
            return
        shutil.rmtree(root, ignore_errors=True)

    # --- F08: большая задача в фоне -----------------------------------------
    async def start_task(self, goal: str, project_path: str | None = None,
                         settings: dict | None = None,
                         source: str = "manual") -> dict:
        """Создать задачу и запустить её в фоне. Ответ — снимок задачи."""
        res = await asyncio.to_thread(
            self.add_task_request,
            {"goal": goal, "project_path": project_path,
             "settings": settings or {}, "source": source})
        if not res.get("ok"):
            return res
        task = res["task"]
        task_id = task["id"]
        run = asyncio.create_task(self.run_task(task_id))
        self.task_runs[task_id] = run
        return res

    async def run_task(self, task_id: str) -> None:
        """Фоновый ход задачи: план → шаги → журнал → файлы."""
        task = await asyncio.to_thread(self.state.get_task, task_id)
        if not task:
            return
        brain = self.brains.get(self.active_id) or self.brains["echo"]
        runner = TaskRunner(self.state, brain, self.task_workspace,
                            emit=self._task_emit, confirm=self._task_confirm)
        try:
            await runner.run(task)
        except asyncio.CancelledError:
            await asyncio.to_thread(self.state.update_task, task_id, status="stopped")
            await self._task_emit({
                "type": "task-stopped",
                "task": await asyncio.to_thread(self.state.get_task, task_id)})
            raise
        except Exception as exc:  # noqa: BLE001 — фоновая задача не роняет сервер
            await asyncio.to_thread(self.state.update_task, task_id, status="failed")
            await self._task_emit({
                "type": "task-error", "error": str(exc),
                "task": await asyncio.to_thread(self.state.get_task, task_id)})
        finally:
            self.task_runs.pop(task_id, None)

    async def _task_emit(self, payload: dict) -> None:
        """Событие от движка задач — всем клиентам, плюс свежий список."""
        await self.broadcast(payload)
        snap = await asyncio.to_thread(self._task_snapshot)
        await self.broadcast({"type": "tasks", **snap})

    async def _task_confirm(self, task_id: str, question: str) -> bool:
        """Ждёт ответа владельца из UI. True — продолжать, False — стоп."""
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self.task_confirmations[task_id] = future
        await self.broadcast({"type": "task-confirm", "id": task_id,
                              "question": question})
        try:
            return await asyncio.wait_for(future, timeout=CONFIRM_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            return False
        finally:
            self.task_confirmations.pop(task_id, None)

    def answer_task_confirmation(self, task_id: str, approved: bool) -> bool:
        """Ответ владельца на вопрос задачи. False — вопрос не тот."""
        future = self.task_confirmations.get(task_id)
        if future is None or future.done():
            return False
        future.set_result(bool(approved))
        return True

    def stop_task(self, task_id: str) -> bool:
        """Остановить идущую задачу."""
        run = self.task_runs.get(task_id)
        if run is None or run.done():
            return False
        run.cancel()
        return True

    def task_files(self, task_id: str) -> list[dict]:
        """Файлы результата задачи из её рабочей папки."""
        root = (self.task_workspace / task_id).resolve()
        out: list[dict] = []
        if not root.is_dir():
            return out
        for path in sorted(root.rglob("*")):
            if path.is_dir() or not path.is_file():
                continue
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            out.append({
                "name": path.name,
                "path": path.relative_to(root).as_posix(),
                "title": path.name,
                "type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                "size": f"{size // 1024} КБ" if size >= 1024 else f"{size} Б",
            })
        return out[:200]

    def task_file_bytes(self, task_id: str, name: str) -> tuple[bytes, str] | None:
        """Прочитать файл результата. None — файла нет или путь чужой."""
        root = (self.task_workspace / task_id).resolve()
        try:
            target = (root / (name or "")).resolve()
            target.relative_to(root)
        except (ValueError, OSError):
            return None
        if not target.is_file():
            return None
        try:
            data = target.read_bytes()
        except OSError:
            return None
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return data, ctype

    async def reminder_loop(self) -> None:
        """Fires due reminders once a second and tells every client."""
        while True:
            try:
                await asyncio.sleep(REMINDER_TICK_SECONDS)
                now = time.time()
                due = await asyncio.to_thread(self.state.due_reminders, now)
                for rem in due:
                    step = {"daily": 86400.0, "weekly": 604800.0}.get(rem.get("repeat"))
                    next_at = None
                    if step:
                        next_at = rem["fire_at"] + step
                        while next_at <= now:
                            next_at += step
                    await asyncio.to_thread(self.state.fire_reminder,
                                            rem["id"], now, next_at)
                    snap = await asyncio.to_thread(self._reminder_snapshot)
                    await self.broadcast({"type": "reminder-fired",
                                          "reminder": rem,
                                          "fired_at": now,
                                          **snap})
            except asyncio.CancelledError:
                raise
            except Exception:
                continue

    @staticmethod
    def _next_clock(hour: int, minute: int, now: float,
                    tomorrow: bool = False) -> float:
        when = datetime.fromtimestamp(now).replace(
            hour=hour, minute=minute, second=0, microsecond=0)
        if tomorrow:
            when += timedelta(days=1)
        elif when.timestamp() <= now:
            when += timedelta(days=1)
        return when.timestamp()

    @classmethod
    def _reminder_intent(cls, text: str) -> tuple[str, dict] | None:
        """Chat commands (F03): ('reminder', payload) | ('clarify', {}).

        Understands: «напомни X через 10 минут», «напомни X в 18:30»,
        «напомни X завтра в 08:00», «будильник на 7:00», «таймер на 5 минут».
        Returns None when the text is not a reminder command at all.
        """
        raw = (text or "").strip()
        low = raw.lower()
        now = time.time()
        units = (("сек", 1), ("мин", 60), ("час", 3600), ("ден", 86400))

        def unit_seconds(word: str) -> int | None:
            for prefix, mult in units:
                if word.startswith(prefix):
                    return mult
            return None

        if low.startswith("будильник"):
            m = re.search(r"(?:на|в)\s+(\d{1,2})[:.](\d{2})", low)
            if not m:
                return "clarify", {}
            hour, minute = int(m.group(1)), int(m.group(2))
            if not (0 <= hour < 24 and 0 <= minute < 60):
                return "clarify", {}
            return "reminder", {"kind": "alarm", "repeat": "daily",
                                 "fire_at": cls._next_clock(hour, minute, now),
                                 "text": "Будильник"}
        if low.startswith("таймер"):
            m = re.search(r"(\d+)\s*([а-яё]+)", low)
            if not m:
                return "clarify", {}
            mult = unit_seconds(m.group(2))
            if not mult:
                return "clarify", {}
            return "reminder", {"kind": "timer", "repeat": "none",
                                 "fire_at": now + int(m.group(1)) * mult,
                                 "text": raw.strip(" .!") or "Таймер"}
        if not low.startswith("напомни"):
            return None
        body = raw[len("напомни"):].strip()
        low_body = body.lower()
        m = re.search(r"через\s+(\d+)\s*([а-яё]+)", low_body)
        if m:
            mult = unit_seconds(m.group(2))
            if mult:
                text_part = (body[:m.start()] + " " + body[m.end():]).strip(" ,—–-.")
                return "reminder", {"kind": "reminder", "repeat": "none",
                                     "fire_at": now + int(m.group(1)) * mult,
                                     "text": text_part or "Напоминание"}
        m = re.search(r"(завтра)?\s*(?:в|на)\s+(\d{1,2})[:.](\d{2})", low_body)
        if m:
            hour, minute = int(m.group(2)), int(m.group(3))
            if not (0 <= hour < 24 and 0 <= minute < 60):
                return "clarify", {}
            fire_at = cls._next_clock(hour, minute, now, tomorrow=bool(m.group(1)))
            text_part = (body[:m.start()] + " " + body[m.end():]).strip(" ,—–-.")
            return "reminder", {"kind": "reminder", "repeat": "none",
                                 "fire_at": fire_at,
                                 "text": text_part or "Напоминание"}
        return "clarify", {}

    # --- test support ---------------------------------------------------------
    def clear_all_test_data(self) -> dict:
        """Test-only: clear all user data (memory, chat, events, money, tasks, settings)."""
        with self.state._lock, self.state._connect() as conn:
            conn.execute("DELETE FROM memory_notes")
            conn.execute("DELETE FROM reminders")
            conn.execute("DELETE FROM chat_messages")
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM money_records")
            conn.execute("DELETE FROM tasks")
            conn.execute("DELETE FROM client_notes")
            conn.execute(
                "DELETE FROM settings WHERE key IN (?, ?)",
                (SOUL_SETTING, CONSTITUTION_SETTING),
            )
        return {"ok": True, **self._memory_snapshot(),
                "reminders": self._reminder_snapshot(),
                "tasks": self._task_snapshot()}

    def set_soul_request(self, data: dict) -> dict:
        soul = str(data.get("soul", "")).strip()
        constitution = str(data.get("constitution", "")).strip()
        if len(soul) > 4000 or len(constitution) > 4000:
            return {"ok": False, "error": "Текст длиннее 4000 символов"}
        self.state.set_setting(SOUL_SETTING, soul)
        self.state.set_setting(CONSTITUTION_SETTING, constitution)
        return {"ok": True, **self._memory_snapshot()}

    def memory_context_text(self) -> str:
        """System-context block for the brain: constitution, soul, notes."""
        parts: list[str] = []
        # «Руки»/погода: модель должна знать место владельца и не спрашивать
        # город, если он не назван в запросе.
        weather_city = self.state.get_setting("weather_city", "").strip()
        if weather_city:
            parts.append(
                f"Основной город владельца: {weather_city}. Если в запросе о "
                "погоде город не назван — вызывай умение weather с этим городом "
                "(не переспрашивай).")
        constitution = self.state.get_setting(CONSTITUTION_SETTING, "").strip()
        if constitution:
            parts.append("Конституция (правила, которыми ты живёшь):\n" + constitution)
        soul = self.state.get_setting(SOUL_SETTING, "").strip()
        if soul:
            parts.append("Душа (твой характер и тон):\n" + soul)
        notes = self.state.active_memory_context(limit=40)
        if notes:
            lines = "\n".join(
                "- " + (MEMORY_KIND_LABELS.get(n["kind"], n["kind"]) + ": ")
                + (n["text"] or "") for n in notes)
            parts.append("Что ты помнишь о владельце (актуальное):\n" + lines)
        return "\n\n".join(parts).strip()

    @staticmethod
    def _memory_intent(text: str) -> tuple[str, str] | None:
        """Chat commands (F05): ('remember', text) | ('history', query)."""
        low = text.strip().lower()
        for prefix in ("запомни:", "запомни,", "запомни "):
            if low.startswith(prefix):
                return "remember", text.strip()[len(prefix):].strip()
        if low.startswith(("что помнишь", "что ты помнишь", "как менялось",
                           "покажи память", "покажи, что помнишь")):
            query = low
            for marker in ("про ", "о ", "об "):
                idx = query.rfind(marker)
                if idx > 0:
                    tail = query[idx + len(marker):].strip().rstrip("?.! ")
                    if tail and len(tail) <= 80:
                        return "history", tail
                    break
            return "history", ""
        return None

    def recent_memory_text(self, query: str = "", limit: int = 8) -> str:
        notes = self.state.list_memory(search=query, limit=limit)
        if not notes:
            return "Я пока ничего не помню" + (f" про «{query}»." if query else ".")
        lines = []
        for n in notes:
            when = datetime.fromtimestamp(
                n["updated_at"]).strftime("%d.%m.%Y")
            lines.append(f"- {when}: {n['text']}")
        head = (f"Помню про «{query}»: " if query else "Помню сейчас:\n")
        return head + "\n".join(lines)

    def memory_history_text(self, query: str = "", limit: int = 6) -> str:
        notes = self.state.list_memory(search=query, limit=limit)
        if not notes:
            return ("Ничего про это не помню — спросите «запомни …», "
                    "и я запишу.")
        blocks = []
        for n in notes:
            chain = self.state.memory_chain(n["id"])
            if len(chain) <= 1:
                blocks.append(f"«{n['text']}» — изменений не было.")
            else:
                steps = " → ".join(
                    "«" + c["text"] + "» (" + datetime.fromtimestamp(
                        c["created_at"]).strftime("%d.%m.%Y") + ")"
                    for c in chain)
                blocks.append("Как менялось: " + steps)
        return "\n".join(blocks)

    # --- «Руки» (tool-calling, релиз 1) --------------------------------------
    # Модель решает, когда вызвать умение; владелец решает, какие умения
    # доступны и где спрашивать разрешение (release-scope #14). Исполнение
    # пишет в те же таблицы state, что и экраны, — записи сразу видны.
    TOOL_CONFIRM_TIMEOUT_SECONDS = 180.0
    MAX_TOOL_CALLS_PER_TURN = 3

    # Русские слова категории → коды money_records (иначе — «other»).
    CATEGORY_RU_MAP = (
        (("продукт", "еда", "кафе", "ресторан", "обед", "ужин", "завтрак"), "food"),
        (("транспорт", "такси", "бензин", "заправк", "автобус", "метро", "поезд",
          "билет"), "transport"),
        (("жиль", "аренд", "кварти", "коммунал", "ремонт"), "housing"),
        (("здоров", "лекарств", "аптек", "врач", "клиник", "больниц"), "health"),
        (("развлеч", "кино", "театр", "концерт", "подписк"), "entertainment"),
        (("покупк", "шопинг", "одежд", "обув", "техник"), "shopping"),
    )

    def _tools_cfg(self) -> dict:
        return self.state.get_json_setting("tools_config", {})

    def tools_snapshot(self) -> dict:
        return {"tools": tools_mod.snapshot(self._tools_cfg())}

    def set_tool_config(self, tool_id: str, enabled: bool, ask: bool) -> dict:
        """Обновить вкл/выкл и «спрашивать разрешение» одного умения."""
        if tool_id not in tools_mod.TOOLS:
            return {"ok": False, "error": f"Неизвестное умение: {tool_id}"}
        cfg = self._tools_cfg()
        entry = cfg.get(tool_id) or {}
        entry["enabled"] = bool(enabled)
        entry["ask"] = bool(ask)
        cfg[tool_id] = entry
        self.state.set_json_setting("tools_config", cfg)
        return {"ok": True, **self.tools_snapshot()}

    def set_searxng_url(self, url: str) -> dict:
        """Сохраняет URL экземпляра SearXNG для поиска в интернете."""
        self.state.set_setting("searxng_url", (url or "").strip())
        return {"ok": True, "url": self.state.get_setting("searxng_url", "")}

    # --- Вкладка «Погода» (тот же wttr.in, что и умение «Руки») -------------
    WEATHER_CACHE_SECONDS = 900.0  # 15 минут: wttr.in не дёргаем на каждый взгляд

    def _weather_cached(self, location: str) -> dict:
        """Виджет-ответ с кэшем на WEATHER_CACHE_SECONDS (ключ — место)."""
        now = time.time()
        key = location.casefold()
        entry = self._weather_cache.get(key)
        if entry and now - float(entry.get("ts") or 0) < self.WEATHER_CACHE_SECONDS:
            result = dict(entry.get("result") or {})
            result["cached"] = True
            return result
        result = _weather_detail(location)
        if result.get("ok"):
            self._weather_cache[key] = {"ts": now, "result": result}
        result["cached"] = False
        return result

    def weather_request(self, city: str = "", geo: bool = False) -> dict:
        """Погода для вкладки «Погода»: город, геолокация или сохранённый город.

        Бесплатный wttr.in без ключей; ответ кэшируется на 15 минут.
        """
        if geo:
            coords = self.state.get_setting("weather_geo_coords", "").strip()
            if not coords:
                return {"ok": False, "city": "", "cached": False,
                        "summary": "Геолокация не включена — нажмите «Моё "
                                   "местоположение» и разрешите доступ."}
            result = self._weather_cached(coords)
            result["city"] = "Моё местоположение"
            result["geo"] = True
            return result
        city = (city or "").strip() or \
            self.state.get_setting("weather_city", "").strip()
        if not city:
            return {"ok": False, "city": "", "cached": False,
                    "summary": "Укажите город — и здесь будет погода: "
                               "сейчас, сегодня по часам и на три дня."}
        self.state.set_setting("weather_city", city)
        return self._weather_cached(city)

    def weather_geo_request(self, lat, lon, enabled: bool = True) -> dict:
        """Геолокация из браузера: сохранить координаты и показать погоду там."""
        if not enabled:
            self.state.set_setting("weather_geo_enabled", "0")
            return {"ok": True, "geo_enabled": False}
        try:
            lat_f, lon_f = float(lat), float(lon)
        except (TypeError, ValueError):
            return {"ok": False, "geo_enabled": True,
                    "summary": "Не понял координаты — попробуйте ещё раз."}
        self.state.set_setting("weather_geo_enabled", "1")
        coords = f"{lat_f:.4f},{lon_f:.4f}"
        self.state.set_setting("weather_geo_coords", coords)
        result = self._weather_cached(coords)
        result["city"] = "Моё местоположение"
        result["geo"] = True
        result["geo_enabled"] = True
        return result

    def _weather_watch_list(self) -> list:
        """Список городов наблюдения (всегда list: get_json_setting отдаёт {}
        для пустого значения — приводим к списку)."""
        cities = self.state.get_json_setting("weather_watch", [])
        return cities if isinstance(cities, list) else []

    def weather_watch_request(self, op: str, city: str = "",
                              country: str = "") -> dict:
        """Города «наблюдения»: add | remove | list (хранятся в settings)."""
        cities = self._weather_watch_list()
        if op == "add":
            city = (city or "").strip()
            if not city:
                return {"ok": False, "cities": cities,
                        "error": "Укажите город"}
            if not any(str(c.get("city", "")).casefold() == city.casefold()
                       for c in cities):
                cities.append({"city": city, "country": (country or "").strip()})
                self.state.set_json_setting("weather_watch", cities)
            return {"ok": True, "cities": cities}
        if op == "remove":
            keep = [c for c in cities
                    if str(c.get("city", "")).casefold()
                    != (city or "").strip().casefold()]
            if len(keep) != len(cities):
                self.state.set_json_setting("weather_watch", keep)
            return {"ok": True, "cities": keep}
        return {"ok": True, "cities": cities}

    # --- Голоса Piper «по кнопке» (вкладка «Голос») --------------------------
    # Голоса не вкладываются в программу (по ~60 МБ каждый): владелец
    # скачивает только нужные — пары мужской/женский для трёх языков.
    def _piper_voices_dir(self) -> str:
        cfg = self.state.get_json_setting("voice_config", {})
        d = str(cfg.get("piper_voices_dir") or "").strip()
        return d or str(APP_DIR.parent / "models" / "piper")

    def piper_catalog_snapshot(self) -> dict:
        d = self._piper_voices_dir()
        return {"dir": d, "voices": piper_voices.catalog_snapshot(d)}

    async def _piper_download(self, voice_id: str, ws) -> None:
        """Скачивание голоса в фоне с прогрессом; каталог обновляется сам."""
        if voice_id in self._piper_downloads:
            await ws.send(json.dumps(
                {"type": "piper-download", "id": voice_id,
                 "state": "error", "error": "Этот голос уже скачивается"},
                ensure_ascii=False))
            return
        self._piper_downloads.add(voice_id)
        d = self._piper_voices_dir()
        await self.broadcast({"type": "piper-download", "id": voice_id,
                              "state": "started"})
        loop = asyncio.get_running_loop()

        def progress(pct: int) -> None:
            asyncio.run_coroutine_threadsafe(
                self.broadcast({"type": "piper-download", "id": voice_id,
                                "state": "progress", "percent": pct}),
                loop)

        try:
            res = await asyncio.to_thread(piper_voices.download_voice,
                                          voice_id, d, progress)
        finally:
            self._piper_downloads.discard(voice_id)
        if res.get("ok"):
            await self.broadcast({"type": "piper-download", "id": voice_id,
                                  "state": "done"})
            snap = await asyncio.to_thread(self.piper_catalog_snapshot)
            await self.broadcast({"type": "piper-voices", **snap})
            # Список голосов в выпадающем списке должен обновиться сразу.
            await self.broadcast({"type": "voice",
                                  "voice": self.voice_statuses()})
        else:
            await self.broadcast({"type": "piper-download", "id": voice_id,
                                  "state": "error",
                                  "error": res.get("error", "Ошибка загрузки")})

    # --- Модели Vosk «по кнопке» (вкладка «Слух») ----------------------------
    # Симметрично голосам Piper: модель (~40–45 МБ) не вкладывается в
    # программу, владелец скачивает только нужный язык (ru/es/en).
    def _vosk_models_base(self) -> str:
        cfg = self.state.get_json_setting("voice_config", {})
        d = str(cfg.get("vosk_models_base_dir") or "").strip()
        return d or str(APP_DIR.parent / "models" / "vosk")

    def vosk_catalog_snapshot(self) -> dict:
        d = self._vosk_models_base()
        return {"dir": d, "models": vosk_models.catalog_snapshot(d)}

    def _offline_ears_info(self) -> dict:
        """Что сказать UI про офлайн-слух: доступен ли Vosk и какая модель."""
        ok, err = offline_ears.vosk_available()
        if not ok:
            return {"available": False, "error": err, "model": ""}
        cfg = self.state.get_json_setting("voice_config", {})
        configured = str(cfg.get("vosk_model_dir") or "").strip()
        model_dir = configured if configured and Path(configured).is_dir() \
            else vosk_models.find_installed_model(self._vosk_models_base())
        if not model_dir:
            return {"available": False,
                    "error": ("Модель Vosk не найдена — скачайте её в списке "
                              "«Доступные модели Vosk» ниже."),
                    "model": ""}
        return {"available": True, "error": "", "model": model_dir}

    def _offline_dialog_timeout(self) -> float:
        """Диалоговое окно после ответа: настройка владельца или 30 с."""
        try:
            v = float(self.state.get_setting("offline_dialog_timeout", "") or "")
            if 3.0 <= v <= 300.0:
                return v
        except ValueError:
            pass
        return offline_ears.DIALOG_TIMEOUT_SEC

    def _search_intent(self, text: str) -> str | None:
        """Явный запрос на поиск в интернете: возвращает запрос или None."""
        low = text.lower()
        triggers = ("найди", "поищи", "поиск", "курс", "цена", "стоимость",
                    "сколько", "интернете", "в инете", "гугли", "what is",
                    "price of", "сколько стоит", "сколько стоит")
        if not any(t in low for t in triggers):
            return None
        # Убираем триггерные слова, оставляем суть запроса
        q = low
        for t in ("найди", "поищи", "поиск", "в интернете", "в инете", "гугли",
                  "курс", "цена", "стоимость", "what is", "price of"):
            q = q.replace(t, " ").strip()
        q = q.strip(" :—-")
        return q or None

    def _dialogue_active(self) -> bool:
        """Есть ли сейчас открытое диалоговое окно (можно задать вопрос без имени)."""
        return time.time() <= self._dialogue_deadline

    def _resolve_vosk_model(self):
        """(модель, "") или (None, честная ошибка). Грузится один раз."""
        ok, err = offline_ears.vosk_available()
        if not ok:
            return None, err
        cfg = self.state.get_json_setting("voice_config", {})
        configured = str(cfg.get("vosk_model_dir") or "").strip()
        model_dir = ""
        if configured and Path(configured).is_dir():
            model_dir = configured
        else:
            model_dir = vosk_models.find_installed_model(self._vosk_models_base())
        if not model_dir:
            return None, ("Модель Vosk не найдена — скачайте её в «Слух» → "
                          "«Доступные модели Vosk».")
        if self._vosk_model is None or self._vosk_model_path != model_dir:
            self._vosk_model = offline_ears.load_vosk_model(model_dir)
            self._vosk_model_path = model_dir
        return self._vosk_model, ""

    async def _vosk_download(self, model_id: str, ws) -> None:
        """Скачивание модели в фоне: прогресс, распаковка, автоподхват пути."""
        if model_id in self._vosk_downloads:
            await ws.send(json.dumps(
                {"type": "vosk-download", "id": model_id,
                 "state": "error", "error": "Эта модель уже скачивается"},
                ensure_ascii=False))
            return
        self._vosk_downloads.add(model_id)
        base = self._vosk_models_base()
        await self.broadcast({"type": "vosk-download", "id": model_id,
                              "state": "started"})
        loop = asyncio.get_running_loop()

        def progress(pct: int) -> None:
            asyncio.run_coroutine_threadsafe(
                self.broadcast({"type": "vosk-download", "id": model_id,
                                "state": "progress", "percent": pct}),
                loop)

        try:
            res = await asyncio.to_thread(vosk_models.download_model,
                                          model_id, base, progress)
        finally:
            self._vosk_downloads.discard(model_id)
        if res.get("ok"):
            model_dir = res.get("model_dir", "")
            # Путь к модели не задан — сохраняем скачанный, Vosk заработает
            # сразу, без «Сохранить путь».
            cfg = self.state.get_json_setting("voice_config", {})
            if not str(cfg.get("vosk_model_dir") or "").strip() and model_dir:
                cfg["vosk_model_dir"] = model_dir
                self.state.set_json_setting("voice_config", cfg)
            self._build_voice()
            await self.broadcast({"type": "vosk-download", "id": model_id,
                                  "state": "done", "model_dir": model_dir})
            snap = await asyncio.to_thread(self.vosk_catalog_snapshot)
            await self.broadcast({"type": "vosk-models", **snap})
            await self.broadcast({"type": "voice",
                                  "voice": self.voice_statuses()})
        else:
            await self.broadcast({"type": "vosk-download", "id": model_id,
                                  "state": "error",
                                  "error": res.get("error", "Ошибка загрузки")})

    def answer_tool_confirmation(self, call_id: str, approved: bool) -> bool:
        """Ответ владельца на подтверждение умения (паттерн _task_confirm)."""
        future = self.tool_confirmations.get(call_id)
        if future is None or future.done():
            return False
        future.set_result(bool(approved))
        return True

    @staticmethod
    def _map_money_category(raw: str) -> str:
        low = (raw or "").strip().lower()
        if low in Core.MONEY_CATEGORIES:
            return low
        for words, code in Core.CATEGORY_RU_MAP:
            if any(w in low for w in words):
                return code
        return "other"

    @classmethod
    def _tool_parse_when(cls, value) -> float | None:
        """when умений: timestamp (сек), ISO-дата или ЧЧ:ММ → epoch (local)."""
        if isinstance(value, (int, float)) and float(value) > 0:
            return float(value)
        s = str(value or "").strip()
        if not s:
            return None
        if s.replace(".", "", 1).isdigit():
            num = float(s)
            return num if num > 0 else None
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
        m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", s)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2))
            if 0 <= hour < 24 and 0 <= minute < 60:
                return cls._next_clock(hour, minute, time.time())
        return None

    async def _tool_confirm_async(self, call: dict) -> bool:
        """Карточка подтверждения в UI + ожидание «да/нет» от владельца."""
        spec = tools_mod.TOOLS.get(call["name"])
        title = spec.title if spec else call["name"]
        cid = call.get("id") or f"tc{int(time.time() * 1000)}"
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self.tool_confirmations[cid] = future
        await self.broadcast({"type": "tool-confirm", "id": cid,
                              "tool": call["name"], "title": title,
                              "question": self._tool_question(call)})
        try:
            return await asyncio.wait_for(
                future, timeout=self.TOOL_CONFIRM_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            return False
        finally:
            self.tool_confirmations.pop(cid, None)

    @staticmethod
    def _tool_question(call: dict) -> str:
        """Человеческий вопрос: что именно собирается сделать Kora."""
        name = call.get("name", "")
        args = call.get("arguments") or {}
        if name == "money_add":
            kind = {"expense": "расход", "income": "доход",
                    "plan": "план"}.get(args.get("kind"), str(args.get("kind", "")))
            note = f" («{args.get('note')}»)" if args.get("note") else ""
            return (f"Записать {kind} {args.get('amount', '?')} "
                    f"{args.get('currency') or 'USD'}{note}?")
        if name == "reminder_set":
            return f"Поставить напоминание «{args.get('text', '')}»?"
        if name == "task_add":
            return f"Поставить задачу «{args.get('goal', '')}» в очередь?"
        if name == "note_save":
            return f"Запомнить в память: «{str(args.get('text', ''))[:120]}»?"
        if name == "client_note":
            return (f"Записать в «Клиенты»: {args.get('who', '')} — "
                    f"{str(args.get('text', ''))[:120]}?")
        if name == "calendar_list":
            return "Показать календарь?"
        if name == "calc":
            return f"Посчитать: {args.get('expression', '')}?"
        if name == "weather":
            return f"Посмотреть погоду: {args.get('city', '')}?"
        if name == "web_search":
            return f"Поискать в интернете: {args.get('query', '')}?"
        spec = tools_mod.TOOLS.get(name)
        return f"Разрешить умение «{spec.title if spec else name}»?"

    def _execute_tool(self, name: str, args: dict,
                      source: str = "chat") -> dict:
        """Выполняет умение и возвращает {ok, summary} — текст для модели.

        Пишет в те же таблицы state, что и экраны; вызывается вне event loop.
        """
        args = args if isinstance(args, dict) else {}
        try:
            if name == "money_add":
                data = {"kind": args.get("kind"), "amount": args.get("amount"),
                        "currency": args.get("currency") or "USD",
                        # Категория: явная, иначе — угадываем по тексту записи.
                        "category": self._map_money_category(
                            str(args.get("category") or args.get("note") or "")),
                        "note": args.get("note"),
                        "occurred_on": args.get("date")}
                res = self.add_money_request(data)
                if not res.get("ok"):
                    return {"ok": False,
                            "summary": res.get("error", "Ошибка записи денег")}
                rec = res["record"]
                amount = rec["amount_minor"] / 100
                kind = {"expense": "расход", "income": "доход",
                        "plan": "план"}.get(rec["kind"], rec["kind"])
                return {"ok": True,
                        "summary": (f"Записано: {kind} {amount:g} "
                                    f"{rec['currency']} ({rec['category']}). "
                                    "Запись в учёте.")}
            if name == "reminder_set":
                fire_at = self._tool_parse_when(args.get("when"))
                if fire_at is None:
                    return {"ok": False,
                            "summary": "Не удалось понять время напоминания"}
                res = self.add_reminder_request(
                    {"text": args.get("text"), "kind": args.get("kind"),
                     "repeat": args.get("repeat"), "fire_at": fire_at,
                     "source": source}, default_source=source)
                if not res.get("ok"):
                    return {"ok": False,
                            "summary": res.get("error", "Ошибка напоминания")}
                when = datetime.fromtimestamp(fire_at).strftime("%d.%m.%Y %H:%M")
                return {"ok": True,
                        "summary": f"Напоминание «{args.get('text')}» — на {when}."}
            if name == "task_add":
                res = self.add_task_request({"goal": args.get("goal"),
                                             "source": source},
                                            default_source=source)
                if not res.get("ok"):
                    return {"ok": False,
                            "summary": res.get("error", "Ошибка задачи")}
                return {"ok": True,
                        "summary": ("Задача добавлена в очередь «Задачи». "
                                    "Запустить её можно на экране «Задачи» "
                                    "кнопкой «Начать».")}
            if name == "calendar_list":
                today = date.today()
                d0 = self._parse_day(str(args.get("from") or ""), today)
                d1 = self._parse_day(str(args.get("to") or ""),
                                     d0 + timedelta(days=7))
                start = datetime(d0.year, d0.month, d0.day)
                end = datetime(d1.year, d1.month, d1.day) + timedelta(days=1)
                events = self.state.list_events(start.timestamp(), end.timestamp())
                if not events:
                    return {"ok": True,
                            "summary": (f"С {d0.isoformat()} по "
                                        f"{d1.isoformat()} событий нет.")}
                lines = []
                for ev in events[:20]:
                    when = datetime.fromtimestamp(ev["start_at"]).strftime(
                        "%d.%m %H:%M")
                    lines.append(f"- {when}: {ev['title']}")
                return {"ok": True, "summary": "События:\n" + "\n".join(lines)}
            if name == "note_save":
                res = self.add_memory_request(
                    {"text": args.get("text"), "kind": args.get("kind"),
                     "source": source}, default_source=source)
                if not res.get("ok"):
                    return {"ok": False,
                            "summary": res.get("error", "Ошибка памяти")}
                return {"ok": True, "summary": "Записано в память."}
            if name == "client_note":
                who = str(args.get("who") or "").strip()
                text = str(args.get("text") or "").strip()
                if not who or not text:
                    return {"ok": False,
                            "summary": "Для записи в «Клиенты» нужны имя и суть"}
                note = self.state.add_client_note(
                    who, text, kind=str(args.get("kind") or "note"),
                    company=str(args.get("company") or "").strip() or None,
                    phone=str(args.get("phone") or "").strip() or None,
                    email=str(args.get("email") or "").strip() or None,
                    source=source)
                return {"ok": True,
                        "summary": (f"Записано в «Клиенты»: {note['client']} — "
                                    f"{text[:120]}")}
            if name == "calc":
                value, error = _safe_calc(str(args.get("expression") or ""))
                if error:
                    return {"ok": False, "summary": f"Ошибка в выражении: {error}"}
                return {"ok": True, "summary": f"Результат: {value}"}
            if name == "weather":
                # Город не назван — по умолчанию берём место владельца:
                # сохранённый «мой город», иначе геолокацию (включённую).
                city = str(args.get("city") or "").strip()
                if not city:
                    city = self.state.get_setting("weather_city", "").strip()
                if not city and self.state.get_setting(
                        "weather_geo_enabled", "") == "1":
                    city = self.state.get_setting("weather_geo_coords", "").strip()
                return _weather_now(city)
            if name == "web_search":
                return _web_search(self.state, str(args.get("query") or ""))
            return {"ok": False, "summary": f"Неизвестное умение: {name}"}
        except Exception as exc:  # noqa: BLE001 — умение не роняет сервер
            return {"ok": False, "summary": f"Умение не выполнилось: {exc}"}

    async def _run_tool_calls(self, calls: list[dict],
                              reply_provider: str) -> tuple[str, str, str | None]:
        """Подтверждения → исполнение → сводка результатов.

        Возвращает (answer, provider, model): для демо-мозга — готовая
        русская сводка от сервера; для настоящего мозга — второй ход модели.
        """
        cfg = self._tools_cfg()
        results: list[str] = []
        for call in (calls or [])[:self.MAX_TOOL_CALLS_PER_TURN]:
            name = call.get("name", "")
            spec = tools_mod.TOOLS.get(name)
            if spec is None:
                results.append(f"{name} — умение не найдено")
                continue
            if not tools_mod.tool_settings(cfg, name)["enabled"]:
                results.append(f"{name} — умение выключено владельцем")
                continue
            approved = True
            if tools_mod.needs_confirmation(name, cfg):
                approved = await self._tool_confirm_async(call)
                await self.broadcast({"type": "tool-confirm-answered",
                                      "id": call.get("id", ""),
                                      "approved": approved})
            if not approved:
                results.append(f"{spec.title} — владелец отклонил")
                continue
            res = await asyncio.to_thread(self._execute_tool, name,
                                          call.get("arguments") or {})
            results.append(f"{spec.title} — {res.get('summary', '')}")
            await self.broadcast({"type": "tool-executed", "tool": name,
                                  "args": call.get("arguments") or {},
                                  "ok": bool(res.get("ok")),
                                  "summary": res.get("summary", "")})
        # Экраны обновляются сразу: записи уже в state.
        snap = await asyncio.to_thread(self.planner_snapshot)
        await self.broadcast({"type": "planner", **snap})
        await self.broadcast({"type": "reminders",
                              **await asyncio.to_thread(self._reminder_snapshot)})
        await self.broadcast({"type": "memory",
                              **await asyncio.to_thread(self._memory_snapshot)})
        await self.broadcast({"type": "tasks",
                              **await asyncio.to_thread(self._task_snapshot)})
        if reply_provider == "echo":
            # Демо-мозг не умеет формулировать — сводку говорим сами.
            return _tool_answer_from_summaries(results), "echo", "echo-1"
        brain = self.brains.get(self.active_id, self.brains["echo"])
        follow_prompt = (
            "Только что выполнил умения по запросу пользователя. Результаты:\n"
            + "\n".join(results)
            + "\n\nДай пользователю короткий ответ по-русски о том, что сделано "
              "(или почему не удалось). Не вызывай умения ещё раз.")
        reply2 = await asyncio.to_thread(brain.reply, follow_prompt, [], None)
        if reply2.error or not reply2.text:
            return _tool_answer_from_summaries(results), reply_provider, None
        return reply2.text, reply2.provider, reply2.model

    async def broadcast(self, payload: dict) -> None:
        if not self.clients:
            return
        msg = json.dumps(payload, ensure_ascii=False)
        dead = set()

        async def send_one(client) -> None:
            try:
                # A half-open client (closed tab, crashed probe) must not
                # starve everyone else: bound each send in time.
                await asyncio.wait_for(client.send(msg), timeout=5)
            except Exception:
                dead.add(client)

        # Send to every client concurrently: one stalled socket must not
        # delay the live ones by its timeout (that showed up as flaky
        # UI state in e2e runs).
        await asyncio.gather(*(send_one(c) for c in list(self.clients)))
        self.clients -= dead

    async def handle_user_text(self, text: str, source: str = "text") -> None:
        text = (text or "").strip()
        msg = self.state.add_message("user", text, None)
        await self.broadcast({"type": "user", "message": msg, "source": source})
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
                    when = datetime.fromtimestamp(payload["fire_at"]).strftime(
                        "%d.%m.%Y %H:%M")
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
            await self.broadcast({"type": "state", "state": "dialogue"})
            self._dialogue_deadline = time.time() + self._offline_dialog_timeout()
            return
        await self.broadcast({"type": "state", "state": "thinking"})
        brain = self.brains.get(self.active_id, self.brains["echo"])
        history = [{"role": m["role"], "content": m["text"]}
                   for m in self.state.history(10) if m["id"] != msg["id"]
                   and m["role"] in ("user", "assistant")]
        ctx = self.memory_context_text()
        if ctx:
            history = [{"role": "system", "content": ctx}] + history
        # «Руки»: включённые умения уходят мозгу как tool-определения.
        tool_defs = tools_mod.openai_tool_defs(self._tools_cfg())
        reply = await asyncio.to_thread(brain.reply, text, history, tool_defs)
        if reply.error:
            await self.broadcast({"type": "error", "text": reply.error, "provider": reply.provider})
            await self.broadcast({"type": "state", "state": "dialogue"})
            self._dialogue_deadline = time.time() + self._offline_dialog_timeout()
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
        # Если модель не вызвала web_search, но пользователь просит поиск —
        # делаем поиск сами и подмешиваем результат в ответ (fallback для
        # моделей без поддержки tool calls, например nemotron).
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
        self._dialogue_deadline = time.time() + self._offline_dialog_timeout()

    async def warm_provider_statuses(self) -> None:
        """Держать кэш сетевых проб провайдеров свежим в фоне.

        Первая проба (локальный рантайм, BYOK) ходит по сети и занимает
        пару секунд. Делаем её заранее и повторяем по таймеру, чтобы клиент
        всегда получал приветствие сразу, не дожидаясь сети.
        """
        while True:
            try:
                await asyncio.to_thread(self.provider_statuses, True)
            except Exception:  # noqa: BLE001 — фоновый прогон не должен ронять сервер
                pass
            await asyncio.sleep(PROVIDER_STATUS_TTL)

    async def handle_ws(self, ws) -> None:
        self.clients.add(ws)
        try:
            # Статусы провайдеров — с сетевыми пробами, поэтому вне event loop.
            providers = await asyncio.to_thread(self.provider_statuses)
            await ws.send(json.dumps({
                "type": "hello",
                "history": self.state.history(50),
                "providers": providers,
                "brain_presets": BYOK_PRESETS,
                "voice": self.voice_statuses(),
                "planner": self.planner_snapshot(),
                "memory": self._memory_snapshot(),
                "reminders": self._reminder_snapshot(),
                "tasks": self._task_snapshot(),
                "tools": self.tools_snapshot(),
                "offline_ears": self._offline_ears_info(),
                "weather_city": self.state.get_setting("weather_city", ""),
                "weather_watch": self._weather_watch_list(),
                "weather_geo": self.state.get_setting(
                    "weather_geo_enabled", "") == "1",
                "searxng_url": self.state.get_setting("searxng_url", ""),
                "active_brain": self.active_id,
                "state": "idle",
            }, ensure_ascii=False))
            # Офлайн-слух (Vosk): сессия на это соединение. Рабочий поток
            # сессии шлёт события через emit и команды через on_command —
            # оба планируются в этот event loop из другого потока.
            offline = None
            proxy_task: Optional[asyncio.Task] = None  # прокси в речевой сервер
            speech_ws = None  # WS соединение с речевым сервером
            loop = asyncio.get_running_loop()

            def _emit(payload: dict) -> None:
                loop.call_soon_threadsafe(
                    lambda: asyncio.create_task(self.broadcast(payload)))

            def _on_command(text: str) -> None:
                loop.call_soon_threadsafe(
                    lambda: asyncio.create_task(
                        self.handle_user_text(text, source="voice")))

            async for raw in ws:
                # Бинарный кадр — PCM от микрофона браузера (офлайн-слух).
                if isinstance(raw, (bytes, bytearray, memoryview)):
                    if speech_ws is not None:
                        try:
                            await speech_ws.send(bytes(raw))
                        except Exception:  # noqa: BLE001
                            pass
                    elif offline is not None:
                        offline.feed(bytes(raw))
                    continue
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
                elif kind == "voice-preview":
                    # «Прослушать голос»: синтезируем тестовую фразу текущим
                    # голосом/конфигом из формы и возвращаем аудио или ошибку.
                    text = (data.get("text") or "").strip() or \
                        "Проверка голоса. Так звучит выбранное имя."
                    result = await asyncio.to_thread(
                        self._preview_synth,
                        data.get("provider") or "",
                        data.get("config") or {},
                        text)
                    await ws.send(json.dumps(result, ensure_ascii=False))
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
                    try:
                        res = await asyncio.wait_for(
                            asyncio.to_thread(probe.check), timeout=BYOK_PROBE_TIMEOUT)
                    except (asyncio.TimeoutError, TimeoutError):
                        res = {"ok": False, "models": [],
                               "error": "Оператор не отвечает дольше "
                                        f"{int(BYOK_PROBE_TIMEOUT)} секунд — "
                                        "проверьте адрес и интернет"}
                    except Exception as exc:  # noqa: BLE001 — проба не должна ронять ядро
                        res = {"ok": False, "models": [],
                               "error": f"Не удалось проверить ключ: {exc}"}
                    await ws.send(json.dumps({"type": "byok-probe", **res},
                                             ensure_ascii=False))
                elif kind == "probe":
                    providers = await asyncio.to_thread(self.provider_statuses, True)
                    await ws.send(json.dumps({"type": "providers",
                                               "providers": providers},
                                              ensure_ascii=False))
                elif kind == "select":
                    res = await asyncio.to_thread(
                        self.select_brain, data.get("provider", ""),
                        data.get("config") or {})
                    await ws.send(json.dumps({"type": "providers",
                                               "providers": res.get("providers", []),
                                               "active_brain": self.active_id,
                                               "error": res.get("error")}, ensure_ascii=False))
                elif kind == "clear":
                    self.state.clear_history()
                    await ws.send(json.dumps({"type": "cleared"}, ensure_ascii=False))
                elif kind == "planner":
                    snap = await asyncio.to_thread(
                        self.planner_snapshot,
                        data.get("year"), data.get("month"),
                        data.get("period", "month"), data.get("currency"))
                    await ws.send(json.dumps({"type": "planner", **snap},
                                             ensure_ascii=False))
                elif kind == "event-add":
                    res = await asyncio.to_thread(self.add_event_request,
                                                  data.get("event") or {})
                    if res.get("pending"):
                        await self.broadcast({"type": "planner-pending",
                                              "pending": res["pending"]})
                        await ws.send(json.dumps({"type": "event-ok", **res},
                                                 ensure_ascii=False))
                    elif res.get("ok"):
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка события")},
                                                 ensure_ascii=False))
                elif kind == "event-confirm":
                    res = await asyncio.to_thread(self.confirm_event,
                                                  data.get("id", ""))
                    if res.get("ok"):
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка подтверждения")},
                                                 ensure_ascii=False))
                elif kind == "event-cancel":
                    ok = self.cancel_pending_event(data.get("id", ""))
                    snap = await asyncio.to_thread(self.planner_snapshot)
                    await self.broadcast({"type": "planner", **snap})
                    if not ok:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Заявка не найдена"}, ensure_ascii=False))
                elif kind == "event-delete":
                    removed = await asyncio.to_thread(self.state.delete_event,
                                                      data.get("id", ""))
                    if removed:
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Событие не найдено"}, ensure_ascii=False))
                elif kind == "money-add":
                    res = await asyncio.to_thread(self.add_money_request,
                                                  data.get("record") or {})
                    if res.get("ok"):
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка записи денег")},
                                                 ensure_ascii=False))
                elif kind == "money-delete":
                    removed = await asyncio.to_thread(self.state.delete_money,
                                                      data.get("id", ""))
                    if removed:
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Запись не найдена"}, ensure_ascii=False))
                elif kind == "memory":
                    snap = await asyncio.to_thread(
                        self._memory_snapshot,
                        data.get("kind"),
                        str(data.get("search") or ""))
                    await ws.send(json.dumps({"type": "memory", **snap},
                                             ensure_ascii=False))
                elif kind == "memory-add":
                    res = await asyncio.to_thread(
                        self.add_memory_request, data.get("note") or {})
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка памяти")},
                                                 ensure_ascii=False))
                elif kind == "memory-delete":
                    res = await asyncio.to_thread(
                        self.delete_memory_request, data.get("id", ""))
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Запись не найдена")},
                                                 ensure_ascii=False))
                elif kind == "memory-soul":
                    res = await asyncio.to_thread(
                        self.set_soul_request, data.get("soul") or {})
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка души")},
                                                 ensure_ascii=False))
                elif kind == "memory-clear":
                    res = await asyncio.to_thread(self.clear_memory_request)
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка очистки")},
                                                 ensure_ascii=False))
                elif kind == "reminders":
                    snap = await asyncio.to_thread(self._reminder_snapshot)
                    await ws.send(json.dumps({"type": "reminders", **snap},
                                             ensure_ascii=False))
                elif kind == "reminder-add":
                    res = await asyncio.to_thread(
                        self.add_reminder_request, data.get("reminder") or {})
                    if res.get("ok"):
                        await self.broadcast({"type": "reminders", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка напоминания")},
                                                 ensure_ascii=False))
                elif kind == "reminder-delete":
                    res = await asyncio.to_thread(
                        self.delete_reminder_request, data.get("id", ""))
                    if res.get("ok"):
                        await self.broadcast({"type": "reminders", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Напоминание не найдено")},
                                                 ensure_ascii=False))
                elif kind == "tasks":
                    snap = await asyncio.to_thread(self.list_tasks_request,
                                                   data.get("status"))
                    await ws.send(json.dumps({"type": "tasks", **snap},
                                             ensure_ascii=False))
                elif kind == "task-get":
                    snap = await asyncio.to_thread(self.get_task_request,
                                                   data.get("id", ""))
                    await ws.send(json.dumps({"type": "task", **snap},
                                             ensure_ascii=False))
                elif kind == "task-add":
                    res = await asyncio.to_thread(self.add_task_request,
                                                  data.get("task") or {})
                    if res.get("ok"):
                        await self.broadcast({"type": "tasks", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка задачи")},
                                                 ensure_ascii=False))
                elif kind == "task-update":
                    res = await asyncio.to_thread(self.update_task_request,
                                                  data.get("id", ""),
                                                  data.get("updates") or {})
                    if res.get("ok"):
                        await ws.send(json.dumps({"type": "task",
                                                  "task": res.get("task")},
                                                 ensure_ascii=False))
                        snap = await asyncio.to_thread(self._task_snapshot)
                        await self.broadcast({"type": "tasks", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка обновления задачи")},
                                                 ensure_ascii=False))
                elif kind == "task-delete":
                    res = await asyncio.to_thread(self.delete_task_request,
                                                  data.get("id", ""))
                    if res.get("ok"):
                        await self.broadcast({"type": "tasks", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Задача не найдена")},
                                                 ensure_ascii=False))
                # --- UI task protocol (F08) ---
                elif kind == "task-start":
                    goal = (data.get("goal") or "").strip()
                    project = data.get("project")
                    settings = data.get("settings") or {}
                    if not goal:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Цель задачи не указана"},
                                                 ensure_ascii=False))
                    else:
                        res = await self.start_task(goal, project, settings)
                        if res.get("ok"):
                            await ws.send(json.dumps({"type": "task",
                                                      "task": res["task"]},
                                                     ensure_ascii=False))
                        else:
                            await ws.send(json.dumps({"type": "error",
                                                      "text": res.get("error", "Ошибка задачи")},
                                                     ensure_ascii=False))
                elif kind == "task-confirm-answer":
                    ok = self.answer_task_confirmation(
                        data.get("id", ""), bool(data.get("approved", False)))
                    await ws.send(json.dumps({"type": "task-confirm-answered",
                                              "id": data.get("id", ""), "ok": ok},
                                             ensure_ascii=False))
                elif kind == "task-stop":
                    stopped = self.stop_task(data.get("id", ""))
                    await ws.send(json.dumps({"type": "task-stop-requested",
                                              "id": data.get("id", ""), "ok": stopped},
                                             ensure_ascii=False))
                elif kind == "task-files":
                    files = await asyncio.to_thread(self.task_files,
                                                     data.get("id", ""))
                    await ws.send(json.dumps({"type": "task-files", "id": data.get("id", ""),
                                              "files": files}, ensure_ascii=False))
                # --- «Руки» (tool-calling): экран умений + подтверждения ---
                elif kind == "tools":
                    snap = await asyncio.to_thread(self.tools_snapshot)
                    await ws.send(json.dumps({"type": "tools", **snap},
                                             ensure_ascii=False))
                elif kind == "tools-config":
                    res = await asyncio.to_thread(
                        self.set_tool_config,
                        str(data.get("id") or ""),
                        bool(data.get("enabled", True)),
                        bool(data.get("ask", False)))
                    if res.get("ok"):
                        await self.broadcast({"type": "tools",
                                              "tools": res["tools"]})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка умений")},
                                                 ensure_ascii=False))
                elif kind == "weather":
                    res = await asyncio.to_thread(
                        self.weather_request, str(data.get("city") or ""),
                        bool(data.get("geo")))
                    await ws.send(json.dumps({"type": "weather", **res},
                                             ensure_ascii=False))
                elif kind == "weather-geo":
                    res = await asyncio.to_thread(
                        self.weather_geo_request, data.get("lat"),
                        data.get("lon"), bool(data.get("enabled", True)))
                    await ws.send(json.dumps({"type": "weather", **res},
                                             ensure_ascii=False))
                elif kind == "weather-watch":
                    res = await asyncio.to_thread(
                        self.weather_watch_request,
                        str(data.get("op") or "list"),
                        str(data.get("city") or ""),
                        str(data.get("country") or ""))
                    await ws.send(json.dumps({"type": "weather-watch", **res},
                                             ensure_ascii=False))
                elif kind == "piper-voices":
                    snap = await asyncio.to_thread(self.piper_catalog_snapshot)
                    await ws.send(json.dumps({"type": "piper-voices", **snap},
                                             ensure_ascii=False))
                elif kind == "piper-download":
                    await self._piper_download(str(data.get("id") or ""), ws)
                elif kind == "vosk-models":
                    snap = await asyncio.to_thread(self.vosk_catalog_snapshot)
                    await ws.send(json.dumps({"type": "vosk-models", **snap},
                                             ensure_ascii=False))
                elif kind == "vosk-download":
                    await self._vosk_download(str(data.get("id") or ""), ws)
                elif kind == "searxng":
                    res = await asyncio.to_thread(
                        self.set_searxng_url, str(data.get("url") or ""))
                    await ws.send(json.dumps({"type": "searxng", **res},
                                              ensure_ascii=False))
                # --- Офлайн-слух (Vosk): стриминг микрофона в ядро --------
                elif kind == "offline-start":
                    # Локальный Vosk (старое поведение).
                    # Речевой сервер подключается отдельно при первом офлайн-старте,
                    # если он запущен (см. speech_ws ниже).
                    model, err = await asyncio.to_thread(
                        self._resolve_vosk_model)
                    if model is None:
                        await ws.send(json.dumps(
                            {"type": "offline-ear", "event": "error",
                             "text": err}, ensure_ascii=False))
                    else:
                        session = offline_ears.OfflineEarsSession(
                            model, _emit, _on_command,
                            dialog_timeout=self._offline_dialog_timeout())
                        try:
                            session.start()
                            offline = session
                            await ws.send(json.dumps(
                                {"type": "offline-ear", "event": "ready"},
                                ensure_ascii=False))
                        except Exception as exc:  # noqa: BLE001
                            await ws.send(json.dumps(
                                {"type": "offline-ear", "event": "error",
                                 "text": f"Не удалось запустить Vosk: {exc}"},
                                ensure_ascii=False))
                elif kind == "offline-stop":
                    if offline is not None:
                        offline.stop()
                        offline = None
                    if speech_ws is not None:
                        try:
                            await speech_ws.send(
                                json.dumps({"type": "stop"},
                                           ensure_ascii=False))
                            await speech_ws.close()
                        except Exception:  # noqa: BLE001
                            pass
                        speech_ws = None
                    await ws.send(json.dumps(
                        {"type": "offline-ear", "event": "stopped"},
                        ensure_ascii=False))
                elif kind == "offline-dialog-open":
                    # Клиент доскашал ответ — открываем диалоговое окно:
                    # следующий вопрос прозвучит без имени.
                    if offline is not None:
                        offline.open_dialogue()
                    elif speech_ws is not None:
                        try:
                            await speech_ws.send(
                                json.dumps({"type": "dialog-open"},
                                           ensure_ascii=False))
                        except Exception:  # noqa: BLE001
                            pass
                elif kind == "tool-confirm-answer":
                    ok = self.answer_tool_confirmation(
                        str(data.get("id") or ""),
                        bool(data.get("approved", False)))
                    await ws.send(json.dumps({"type": "tool-confirm-answered",
                                              "id": data.get("id", ""), "ok": ok},
                                             ensure_ascii=False))
        except Exception:
            pass
        finally:
            if offline is not None:
                offline.stop()
            if speech_ws is not None:
                try:
                    await speech_ws.close()
                except Exception:  # noqa: BLE001
                    pass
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
    if p.name == "manifest.webmanifest":
        ctype = "application/manifest+json; charset=utf-8"
    elif p.name == "sw.js":
        ctype = "text/javascript"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/json",
                                              "text/javascript"):
        ctype += "; charset=utf-8"
    return Response(200, "OK", Headers([("Content-Type", ctype)]), body)


def _parse_query(path: str) -> tuple[str, str]:
    if "?" in path:
        base, qs = path.split("?", 1)
        return base, qs
    return path, ""


def _request_token(request, qs: str) -> str:
    """Токен доступа: из query-параметра или заголовка X-Bastet-Token."""
    values = urllib.parse.parse_qs(qs)
    for value in values.get("token", []):
        if value:
            return value.strip()
    headers = getattr(request, "headers", None)
    if headers is not None:
        try:
            header = headers.get("X-Bastet-Token") or ""
        except Exception:  # noqa: BLE001 — заголовки могут отсутствовать
            header = ""
        if header.strip():
            return header.strip()
    return ""


def _peer_is_local(connection) -> bool:
    """Клиент на самом компьютере — доверенный (без токена)."""
    return lan.is_loopback(lan.client_ip(connection))


def _host_allowed(request) -> bool:
    """Защита от подмены Host (DNS-rebinding): ждём только IP/localhost."""
    headers = getattr(request, "headers", None)
    if headers is None:
        return True
    try:
        host = (headers.get("Host") or "").strip()
    except Exception:  # noqa: BLE001
        return True
    if not host:
        return True
    hostname = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    hostname = hostname.strip("[]")
    if hostname in ("localhost", ""):
        return True
    try:
        import ipaddress

        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        return False


def _pair_payload(core: Core) -> dict:
    """Данные для подключения телефона: адрес, токен, QR, сертификат."""
    ip = lan.lan_ip()
    token = core.lan_token()
    scheme = "https" if LAN_TLS else "http"
    url = f"{scheme}://{ip}:{LAN_PORT}/?token={token}&pwa=1"
    return {
        "enabled": LAN_ENABLED,
        "ip": ip,
        "port": LAN_PORT,
        "scheme": scheme,
        "token": token,
        "url": url,
        "qr_svg": lan.qr_svg(url).decode("utf-8"),
        "ca_pem": core.lan_ca_pem(),
    }


async def http_handler(core: Core, request, connection=None,
                       require_token: bool = False) -> Response:
    path, qs = _parse_query(request.path)
    # Код доступа защищает данные и канал событий. Статика (HTML/CSS/JS)
    # остаётся открытой: без неё телефон не смог бы загрузить интерфейс,
    # ведь токен из ссылки не переносится на вложенные запросы.
    protected = (path.startswith("/api/") or path.startswith("/ws")
                 or path == "/core/stream")
    # Тестовый сброс данных недоступен из сети вовсе — даже с верным кодом.
    if path == "/api/test/clear" and not _peer_is_local(connection):
        return Response(403, "Forbidden",
                        Headers([("Content-Type", "text/plain; charset=utf-8")]),
                        "Только с компьютера владельца".encode("utf-8"))
    if require_token and protected and not _peer_is_local(connection):
        if not _host_allowed(request):
            return Response(403, "Forbidden",
                            Headers([("Content-Type", "text/plain; charset=utf-8")]),
                            "Host не распознан".encode("utf-8"))
        if not lan.token_matches(core.lan_token(), _request_token(request, qs)):
            return Response(401, "Unauthorized",
                            Headers([("Content-Type", "text/plain; charset=utf-8")]),
                            "Нужен код доступа".encode("utf-8"))
    if path.startswith("/ws") or path == "/core/stream":
        return None  # let websockets upgrade
    if path == "/api/health" and request.method == "GET":
        body = json.dumps({"status": "ok", "ts": time.time()}, ensure_ascii=False).encode("utf-8")
        return Response(200, "OK", Headers([("Content-Type", "application/json; charset=utf-8")]), body)
    if path == "/api/pair" and request.method == "GET":
        # Данные для подключения телефона видит только сам компьютер:
        # код доступа не должен утекать в сеть.
        if not _peer_is_local(connection):
            return Response(403, "Forbidden",
                            Headers([("Content-Type", "text/plain; charset=utf-8")]),
                            "Только с компьютера владельца".encode("utf-8"))
        body = json.dumps(_pair_payload(core), ensure_ascii=False).encode("utf-8")
        return Response(200, "OK", Headers([("Content-Type", "application/json; charset=utf-8")]), body)
    if path == "/api/tasks" and request.method == "GET":
        snap = await asyncio.to_thread(core.list_tasks_request)
        body = json.dumps(snap, ensure_ascii=False).encode("utf-8")
        return Response(200, "OK", Headers([("Content-Type", "application/json; charset=utf-8")]), body)
    if path.startswith("/api/tasks/") and request.method == "GET":
        rest = path[len("/api/tasks/"):]
        parts = rest.split("/")
        task_id = parts[0]
        if len(parts) == 1:
            snap = await asyncio.to_thread(core.get_task_request, task_id)
            body = json.dumps(snap, ensure_ascii=False).encode("utf-8")
            return Response(200 if snap.get("ok") else 404, "OK",
                            Headers([("Content-Type", "application/json; charset=utf-8")]), body)
        if parts[1] == "files":
            files = await asyncio.to_thread(core.task_files, task_id)
            body = json.dumps({"ok": True, "files": files}, ensure_ascii=False).encode("utf-8")
            return Response(200, "OK", Headers([("Content-Type", "application/json; charset=utf-8")]), body)
        if parts[1] == "file":
            name = urllib.parse.parse_qs(qs).get("name", [""])[0]
            found = await asyncio.to_thread(core.task_file_bytes, task_id, name)
            if found is None:
                return Response(404, "Not Found",
                                Headers([("Content-Type", "text/plain; charset=utf-8")]),
                                ("Файл не найден: " + name).encode("utf-8"))
            data, ctype = found
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            return Response(200, "OK", Headers([("Content-Type", ctype)]), data)
    if path == "/api/test/clear" and request.method == "POST":
        res = core.clear_all_test_data()
        # Pending events live in RAM (they are not confirmed yet), so the
        # database wipe does not touch them — drop them here, otherwise a
        # leftover card from an earlier run sticks to the planner screen.
        core.pending_events.clear()
        if res.get("ok"):
            await core.broadcast({"type": "memory", **core._memory_snapshot()})
            await core.broadcast({"type": "reminders", **core._reminder_snapshot()})
            await core.broadcast({"type": "tasks", **core._task_snapshot()})
            snap = await asyncio.to_thread(core.planner_snapshot)
            await core.broadcast({"type": "planner", **snap})
        body = json.dumps(res, ensure_ascii=False).encode("utf-8")
        return Response(200, "OK", Headers([("Content-Type", "application/json; charset=utf-8")]), body)
    return _static_response(core, path)


async def main() -> None:
    core = Core()

    # Запуск речевого сервера как отдельного процесса (если автозапуск включён).
    core.start_speech_server()
    # Проверка доступности речевого сервера (не блокирует старт ядра).
    asyncio.create_task(core.is_speech_available())

    async def handler(ws):
        await core.handle_ws(ws)

    async def http_conn(connection, request):
        return await http_handler(core, request, connection=connection)

    async def lan_http_conn(connection, request):
        return await http_handler(core, request, connection=connection,
                                 require_token=True)

    # Локальный слушатель: только сам компьютер, без кода доступа.
    async with serve(handler, HOST, PORT, process_request=http_conn) as server:
        print(f"Bastet core: http://{HOST}:{PORT}/  ws://{HOST}:{PORT}/core/stream")
        ticker = asyncio.create_task(core.reminder_loop())
        # Прогрев сетевых проб провайдеров — чтобы первый клиент не ждал.
        warmup = asyncio.create_task(core.warm_provider_statuses())
        lan_task = None
        if LAN_ENABLED:
            lan_task = asyncio.create_task(_serve_lan(core, handler, lan_http_conn))
        try:
            await server.serve_forever()
        finally:
            core.stop_speech_server()
            ticker.cancel()
            warmup.cancel()
            if lan_task is not None:
                lan_task.cancel()
                try:
                    await lan_task
                except (asyncio.CancelledError, Exception):  # noqa: BLE001
                    pass


async def _serve_lan(core: Core, handler, lan_http_conn) -> None:
    """Слушатель для телефона: HTTPS со своим CA + обязательный код доступа.

    Отдельный порт: локальный остаётся без кода, в сети код нужен всегда.
    """
    ssl_ctx = None
    scheme = "http"
    if LAN_TLS:
        ca_cert, srv_cert, srv_key = lan.ensure_certs(STATE_DIR / "certs", lan.lan_ip())
        ssl_ctx = lan.tls_context(srv_cert, srv_key)
        scheme = "https"
    async with serve(handler, LAN_HOST, LAN_PORT, process_request=lan_http_conn,
                     ssl=ssl_ctx) as server:
        token = core.lan_token()
        print(f"Bastet LAN: {scheme}://{lan.lan_ip()}:{LAN_PORT}/  (код доступа обязателен)")
        print(f"  код доступа: {token}")
        if LAN_TLS:
            print(f"  сертификат CA: {ca_cert}")
        print(f"  подключение телефона: {scheme}://{lan.lan_ip()}:{LAN_PORT}/?token={token}&pwa=1")
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())

