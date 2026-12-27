"""Реестр умений («Руки») — тонкий вертикальный срез релиза 1.

Умение = tool-definition для модели (когда применять + JSON-схема
параметров) + настройки владельца: включено ли умение и должно ли оно
спрашивать разрешение перед действием (release-scope #14).

Модель (BYOK / локальный рантайм) получает список включённых умений в
поле tools запроса и может вернуть tool_calls; демонстрационный
EchoBrain использует детерминированный разбор фраз. Исполнение — в
Core._execute_tool (server.py): каждое умение пишет в существующие
таблицы state и экраны.

Настройки живут в настройках SQLite: tools_config = {id: {enabled, ask}}.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    id: str
    title: str
    description: str          # как определение инструмента для модели
    group: str
    parameters: dict          # JSON Schema параметров
    dangerous: bool = False   # рискованное умение — всегда с подтверждением
    ask_default: bool = False # «спрашивать разрешение» по умолчанию
    requirement: str = ""     # плашка-требование («сначала подключите…»)


TOOLS: dict[str, "ToolSpec"] = {}


def _reg(spec: "ToolSpec") -> "ToolSpec":
    TOOLS[spec.id] = spec
    return spec


# --- Группа «Данные»: умения предпринимателя ------------------------------

_reg(ToolSpec(
    id="money_add",
    title="Деньги: записать",
    group="Данные",
    ask_default=True,
    description=(
        "Записать уже сделанный расход или полученный доход: «купил продукты "
        "на 40», «получил зарплату». kind — expense|income|plan; amount — число; "
        "currency — код валюты (USD, EUR, RUB, UAH…); category — категория по-русски "
        "(«Продукты», «Транспорт»…) или одна из: food, transport, housing, health, "
        "entertainment, shopping, other; note — что именно; date — ГГГГ-ММ-ДД "
        "(пусто — сегодня). Несколько покупок — несколько вызовов."),
    parameters={
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["expense", "income", "plan"]},
            "amount": {"type": "number", "description": "Сумма числом"},
            "currency": {"type": "string", "description": "Код валюты, пусто — USD"},
            "category": {"type": "string",
                         "description": "Категория по-русски или английским кодом"},
            "note": {"type": "string", "description": "Что именно купили/получили"},
            "date": {"type": "string", "description": "Дата ГГГГ-ММ-ДД, пусто — сегодня"},
        },
        "required": ["kind", "amount"],
    },
))

_reg(ToolSpec(
    id="reminder_set",
    title="Напоминания и таймеры",
    group="Данные",
    description=(
        "Поставить напоминание, будильник или таймер. text — о чём напомнить, "
        "коротко; when — когда: числовой timestamp в секундах или ISO-дата "
        "(ГГГГ-ММ-ДДTHH:MM); kind — reminder|alarm|timer; repeat — none|daily|weekly."),
    parameters={
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "when": {"description": "timestamp (сек) или ISO datetime"},
            "kind": {"type": "string", "enum": ["reminder", "alarm", "timer"]},
            "repeat": {"type": "string", "enum": ["none", "daily", "weekly"]},
        },
        "required": ["text", "when"],
    },
))

_reg(ToolSpec(
    id="task_add",
    title="Задача",
    group="Данные",
    description=(
        "Поставить большую задачу в очередь «Задачи» (ассистент составит план "
        "и выполнит в фоне, когда владелец её запустит). goal — цель своими словами."),
    parameters={
        "type": "object",
        "properties": {"goal": {"type": "string"}},
        "required": ["goal"],
    },
))

_reg(ToolSpec(
    id="calendar_list",
    title="Календарь: список",
    group="Данные",
    description=(
        "Список событий календаря за период: «что у меня завтра?», «какие встречи "
        "на неделе?». from/to — ГГГГ-ММ-ДД (пусто — сегодня и следующие 7 дней)."),
    parameters={
        "type": "object",
        "properties": {
            "from": {"type": "string", "description": "ГГГГ-ММ-ДД"},
            "to": {"type": "string", "description": "ГГГГ-ММ-ДД"},
        },
        "required": [],
    },
))

_reg(ToolSpec(
    id="note_save",
    title="Заметки",
    group="Данные",
    description=(
        "Запомнить факт, предпочтение или контекст о владельце (экран «Память "
        "и душа»). text — что запомнить; kind — fact|preference|context."),
    parameters={
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "kind": {"type": "string", "enum": ["fact", "preference", "context"]},
        },
        "required": ["text"],
    },
))

_reg(ToolSpec(
    id="client_note",
    title="Клиенты: записать",
    group="Данные",
    ask_default=True,
    description=(
        "Личная CRM: записать в карточку клиента, о чём договорились, звонок, "
        "сделку. «Запиши: Иванов из „Ромашки“ хочет 200 коробок до пятницы». "
        "who — имя клиента как сказал пользователь; company — компания; text — суть; "
        "kind — note|call|deal; phone, email — если продиктовали."),
    parameters={
        "type": "object",
        "properties": {
            "who": {"type": "string"},
            "company": {"type": "string"},
            "text": {"type": "string"},
            "kind": {"type": "string", "enum": ["note", "call", "deal"]},
            "phone": {"type": "string"},
            "email": {"type": "string"},
        },
        "required": ["who", "text"],
    },
))


# --- Группа «Безопасные»: считаем, смотрим погоду, ищем ------------------

_reg(ToolSpec(
    id="calc",
    title="Калькулятор",
    group="Безопасные",
    description=(
        "Посчитать точно: любые вычисления (проценты, суммы, скидки, деление). "
        "Считай ВСЕГДА этим инструментом, не в уме. expression — арифметическое "
        "выражение: 2350 * 17 / 100, (1200 - 60) * 3."),
    parameters={
        "type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"],
    },
))

_reg(ToolSpec(
    id="weather",
    title="Погода",
    group="Безопасные",
    description=(
        "Погода сейчас по городу (настоящий прогноз). city — город по-русски "
        "или по-английски. Если город не назван («покажи погоду») — вызывай с "
        "пустым city: подставится основной город владельца или его геолокация; "
        "переспрашивать не нужно."),
    parameters={
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
))

_reg(ToolSpec(
    id="web_search",
    title="Поиск в интернете",
    group="Безопасные",
    description=(
        "Найти в интернете свежую информацию (новости, курсы, факты; погоду не ищи "
        "в интернете — бери инструментом weather). Возвращает список результатов "
        "с названиями и ссылками."),
    parameters={
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
))


# --- Настройки владельца и определения для модели -------------------------

def tool_settings(cfg: dict | None, tool_id: str) -> dict:
    """Настройки владельца для умения: {enabled, ask} (с дефолтами)."""
    spec = TOOLS.get(tool_id)
    override = (cfg or {}).get(tool_id) or {}
    if "enabled" in override:
        enabled = bool(override["enabled"])
    else:
        enabled = True
    ask_default = spec.ask_default if spec else False
    if "ask" in override:
        ask = bool(override["ask"])
    else:
        ask = ask_default
    return {"enabled": enabled, "ask": ask}


def snapshot(cfg: dict | None = None) -> list[dict]:
    """Список умений для экрана «Руки» (включая выключенные)."""
    out = []
    for spec in TOOLS.values():
        st = tool_settings(cfg, spec.id)
        out.append({
            "id": spec.id, "title": spec.title, "description": spec.description,
            "group": spec.group, "dangerous": spec.dangerous,
            "requirement": spec.requirement,
            "enabled": st["enabled"], "ask": st["ask"],
        })
    return out


def openai_tool_defs(cfg: dict | None = None) -> list[dict]:
    """Определения включённых умений для OpenAI-совместимого поля tools."""
    defs = []
    for spec in TOOLS.values():
        if not tool_settings(cfg, spec.id)["enabled"]:
            continue
        defs.append({
            "type": "function",
            "function": {
                "name": spec.id,
                "description": spec.description,
                "parameters": spec.parameters,
            },
        })
    return defs


def needs_confirmation(tool_id: str, cfg: dict | None = None) -> bool:
    """Спрашивать ли владельца: рискованное умение всегда, иначе — по настройке."""
    spec = TOOLS.get(tool_id)
    if spec is None:
        return True
    if spec.dangerous:
        return True
    return tool_settings(cfg, tool_id)["ask"]