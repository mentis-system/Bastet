"""Brain providers (LLM sources) behind one interface.

Three customer tiers from architecture.md:
1. subscription  - our vendor cloud service (keys held by vendor)
2. byok          - customer's own cloud key
3. local         - local runtime the customer installed himself
   (Ollama / llama.cpp / LM Studio / vLLM - probed over HTTP)

EchoBrain is the fake data layer for the vertical slice (replica-build
Step 2): same signatures, so swapping the real backend changes no UI code.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field


BYOK_PRESETS: dict[str, dict] = {
    # id -> preset. base_url = OpenAI-compatible root; model = suggested default.
    "openai": {
        "label": "OpenAI (ChatGPT)",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "suggested_models": ["gpt-4o-mini", "gpt-4o"],
        "key_hint": "sk-… из кабинета OpenAI (platform.openai.com → API keys)",
        "needs_key": True,
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.0-flash",
        "suggested_models": ["gemini-2.0-flash", "gemini-2.5-flash"],
        "key_hint": "Ключ из Google AI Studio (aistudio.google.com → API keys)",
        "needs_key": True,
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "suggested_models": ["openai/gpt-4o-mini", "google/gemini-2.0-flash-001"],
        "key_hint": "sk-or-… из openrouter.ai → Settings → API Keys",
        "needs_key": True,
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "suggested_models": ["deepseek-chat"],
        "key_hint": "Ключ из platform.deepseek.com → API keys",
        "needs_key": True,
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "suggested_models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
        "key_hint": "gsk_… из console.groq.com → API Keys",
        "needs_key": True,
    },
    "mistral": {
        "label": "Mistral AI",
        "base_url": "https://api.mistral.ai/v1",
        "model": "mistral-small-latest",
        "suggested_models": ["mistral-small-latest", "mistral-medium-latest"],
        "key_hint": "Ключ из console.mistral.ai → API keys",
        "needs_key": True,
    },
    "nvidia": {
        # Бесплатный доступ через Nvidia NIM (integrate.api.nvidia.com).
        # Ключ пользователь вставляет сам: build.nvidia.com → Get API Keys.
        # nemotron-3.5-lightning НЕ поддерживает tool calling (поиск в интернете).
        # Для поиска выберите модель с tool calling (например, openai/gpt-4o-mini).
        # Полный список моделей подтягивается от Nvidia при проверке ключа.
        "label": "Nvidia (бесплатно)",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "suggested_models": [
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
            "nvidia/nemotron-3.5-decision-8b",
            "nvidia/nemotron-3.5-embed-8b",
        ],
        "key_hint": "Ключ из build.nvidia.com → Get API Keys (бесплатный тариф). Нажмите «Проверить ключ» — подтянется полный список моделей Nvidia. Для поиска в интернете выберите модель, поддерживающую tool calling, и настройте SearXNG ниже.",
        "needs_key": True,
    },
    "ollama": {
        "label": "Ollama (локально, свой ПК)",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "",
        "suggested_models": [],
        "key_hint": "Ключ не нужен: локальный рантайм отвечает без ключа",
        "needs_key": False,
    },
    "custom": {
        "label": "Свой адрес (OpenAI-совместимый)",
        "base_url": "",
        "model": "",
        "suggested_models": [],
        "key_hint": "Адрес и ключ вашего сервиса (LM Studio, vLLM и т.п.)",
        "needs_key": True,
    },
}


def _split_v1(base_url: str) -> str:
    """Strip a trailing /chat/completions or /models so joins stay clean."""
    url = (base_url or "").rstrip("/")
    for suffix in ("/chat/completions", "/models"):
        if url.endswith(suffix):
            return url[: -len(suffix)].rstrip("/")
    return url

@dataclass
class BrainReply:
    text: str
    provider: str
    model: str | None = None
    error: str | None = None
    # «Руки» (tool-calling): если модель вызвала умение — список вызовов
    # в OpenAI-совместимом виде: [{"id":…, "name":…, "arguments": {…}}, …].
    tool_calls: list = field(default_factory=list)


def _normalize_tool_calls(raw: list) -> list[dict]:
    """OpenAI tool_calls → [{id, name, arguments(dict)}]; JSON-строки парсим."""
    out = []
    for i, call in enumerate(raw or []):
        if not isinstance(call, dict):
            continue
        fn = call.get("function") or {}
        name = fn.get("name") or call.get("name") or ""
        if not name:
            continue
        args = fn.get("arguments") if "arguments" in fn else call.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except ValueError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        out.append({"id": str(call.get("id") or f"call_{i}"),
                    "name": str(name), "arguments": args})
    return out


@dataclass
class ProviderStatus:
    id: str
    kind: str  # subscription | byok | local
    state: str  # not-configured | searching | found | connected | error
    detail: str = ""
    models: list[str] = field(default_factory=list)
    preset: str = ""
    preset_label: str = ""
    key_set: bool = False


class BrainProvider:
    """Interface every brain source implements."""

    id: str = "base"
    kind: str = "local"

    def status(self) -> ProviderStatus:
        raise NotImplementedError

    def reply(self, prompt: str, history: list[dict],
              tools: list[dict] | None = None) -> BrainReply:
        raise NotImplementedError


class EchoBrain(BrainProvider):
    """Fake brain for the slice: template replies (own words).

    «Руки» релиза 1: у демо-мозга нет настоящей модели, поэтому tool_calls
    он собирает детерминированным разбором фраз (только для включённых
    умений — список приходит в tools). Так демо-сценарий «записать расход»
    работает и без ключа.
    """

    id = "echo"
    kind = "local"

    def status(self) -> ProviderStatus:
        return ProviderStatus(id=self.id, kind=self.kind, state="connected",
                              detail="Демо-мозг вертикального среза (не настоящий ИИ)")

    @staticmethod
    def _enabled_names(tools: list[dict] | None) -> set[str]:
        names = set()
        for t in tools or []:
            fn = t.get("function") or {}
            if fn.get("name"):
                names.add(fn["name"])
        return names

    def _keyword_tool_calls(self, text: str,
                            tools: list[dict] | None) -> list[dict]:
        """Детерминированный fallback «Рук» для демо-режима без ключа."""
        import re as _re
        allowed = self._enabled_names(tools)
        if not allowed:
            return []
        low = text.lower()

        def call(name: str, args: dict) -> dict:
            return {"id": f"echo_{name}", "name": name, "arguments": args}

        if "calc" in allowed:
            m = _re.search(r"(?:посчитай|вычисли|сколько будет)\s*[:\-]?\s*(.+)", low)
            if m and _re.search(r"\d", m.group(1)):
                return [call("calc", {"expression": m.group(1).strip(" ?.!")})]
        if "weather" in allowed and "погод" in low:
            # Корень «погод» — ловит погоду/погоду/погоды во всех падежах.
            # Город назван — берём его; не назван («покажи погоду») — пустая
            # строка: сервер подставит сохранённый город владельца или гео.
            m = _re.search(r"погод\w*\s+в\s+([а-яёa-z\-\s]{2,40})", low)
            city = m.group(1).strip() if m else ""
            return [call("weather", {"city": city})]
        if "web_search" in allowed:
            m = _re.search(r"(?:найди в интернете|поищи в интернете|погугли)\s*[:\-]?\s*(.+)", low)
            if m:
                return [call("web_search", {"query": m.group(1).strip(" ?.!")})]
        if "money_add" in allowed:
            amount_m = _re.search(r"(\d+(?:[.,]\d+)?)", text)
            if amount_m:
                currency = "USD"
                for word, code in (("доллар", "USD"), ("евро", "EUR"),
                                   ("рубл", "RUB"), ("гривен|гривн", "UAH"),
                                   ("злот", "PLN"), ("тенге", "KZT"),
                                   ("лир", "TRY"), ("фунт", "GBP"),
                                   ("франк", "CHF"), ("крон", "SEK")):
                    if _re.search(word, low):
                        currency = code
                        break
                if _re.search(r"расход|потратил|купил|заплатил|оплатил", low):
                    kind = "expense"
                elif _re.search(r"доход|получил|поступил|зарплат", low):
                    kind = "income"
                else:
                    kind = None
                if kind:
                    return [call("money_add", {
                        "kind": kind, "amount": float(amount_m.group(1).replace(",", ".")),
                        "currency": currency, "note": text.strip()[:120]})]
        if "note_save" in allowed and _re.search(r"запиши в заметку|сохрани заметку", low):
            body = _re.sub(r"^.*(запиши в заметку|сохрани заметку)\s*[:\-]?", "", low)
            if body.strip():
                return [call("note_save", {"text": text.strip()})]
        if "calendar_list" in allowed and _re.search(
                r"что у меня (завтра|сегодня|на неделе|в календаре)|какие (события|встречи)", low):
            return [call("calendar_list", {})]
        return []

    def reply(self, prompt: str, history: list[dict],
              tools: list[dict] | None = None) -> BrainReply:
        text = prompt.strip()
        calls = self._keyword_tool_calls(text, tools)
        if calls:
            return BrainReply(text="", provider=self.id, model="echo-1",
                              tool_calls=calls)
        if not text:
            answer = "Я вас слушаю. Скажите или напишите, что нужно сделать."
        elif text.lower().startswith("привет"):
            answer = (f"Здравствуйте! Вы написали: «{text}». Демо-мозг отвечает "
                      "шаблоном; настоящий мозг подключится на этапе replica-backend.")
        else:
            answer = (f"Вы сказали: «{text}». Это демо-ответ среза F01: ввод дошёл "
                      "до мозга, ответ вернулся в чат и виджет.")
        return BrainReply(text=answer, provider=self.id, model="echo-1")


class SubscriptionBrain(BrainProvider):
    """Vendor subscription cloud. Real endpoint arrives with replica-backend;
    until then it honestly reports not-configured."""

    id = "subscription"
    kind = "subscription"

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def status(self) -> ProviderStatus:
        if not self.base_url or not self.api_key:
            return ProviderStatus(id=self.id, kind=self.kind, state="not-configured",
                                  detail="Войдите по подписке или укажите адрес вендорского сервиса")
        return ProviderStatus(id=self.id, kind=self.kind, state="found",
                              detail="Сервис подписки задан; проверка — на этапе backend")

    def reply(self, prompt: str, history: list[dict],
              tools: list[dict] | None = None) -> BrainReply:
        return BrainReply(text="", provider=self.id,
                          error="Подписка ещё не подключена: вендорский сервис появится на этапе replica-backend. Выберите демо-мозг или локальный ИИ.")


def _http_error_detail(exc: "urllib.error.HTTPError") -> str:
    """Достаёт внятную причину из тела ответа оператора.

    OpenAI-совместимые сервисы (OpenRouter и т.п.) кладут текст в
    {"error": {"message": ...}} — например «Rate limit exceeded:
    free-models-per-day». Без этого пользователь видит лишь голый
    «HTTP 429» и не может понять, что происходит. Пустая строка, если
    тело недоступно или не разбирается.
    """
    try:
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - тело может быть недоступно
        return ""
    if not raw:
        return ""
    try:
        data = json.loads(raw)
        err = data.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or ""
            if msg:
                return str(msg)[:400]
        elif isinstance(err, str) and err:
            return err[:400]
    except ValueError:
        pass
    return raw[:200]


class ByokBrain(BrainProvider):
    """Customer's own cloud key (OpenAI-compatible chat completions).

    Presets (openai/gemini/openrouter/deepseek/groq/mistral/ollama/custom)
    only pre-fill base_url + suggested model; afterwards everything is
    edited by the customer. check() does a real GET /models so the UI can
    say honestly whether the key works before saving.
    """

    id = "byok"
    kind = "byok"

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "",
                 preset: str = "") -> None:
        self.base_url = _split_v1(base_url)
        self.api_key = api_key
        self.model = model
        self.preset = preset or "custom"

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def check(self, timeout: float = 10.0) -> dict:
        """Probe GET /models. Returns {ok, models, error}; never raises."""
        if not self.base_url:
            return {"ok": False, "models": [], "error": "Не указан адрес оператора"}
        req = urllib.request.Request(self.base_url + "/models",
                                     headers=self._headers(), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = _http_error_detail(exc)
            hint = f" — {detail}" if detail else " — ключ или модель не приняты"
            return {"ok": False, "models": [],
                    "error": f"Оператор ответил HTTP {exc.code}{hint}"}
        except (urllib.error.URLError, ValueError, TimeoutError) as exc:
            return {"ok": False, "models": [], "error": f"Оператор не отвечает: {exc}"}
        models = [str(m.get("id")) for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
        if not models:
            return {"ok": False, "models": [],
                    "error": "Оператор ответил, но список моделей пуст"}
        return {"ok": True, "models": models[:50], "error": ""}

    def status(self) -> ProviderStatus:
        preset = BYOK_PRESETS.get(self.preset, {})
        label = preset.get("label", "")
        base = ProviderStatus(id=self.id, kind=self.kind, state="not-configured",
                              preset=self.preset, preset_label=label,
                              key_set=bool(self.api_key))
        if not self.base_url:
            base.state = "not-configured"
            base.detail = "Выберите оператора и вставьте свой ключ — или оставьте демо-мозг"
            return base
        if preset.get("needs_key", True) and not self.api_key:
            base.state = "not-configured"
            base.detail = f"Оператор «{label}» выбран, но ключ не вставлен"
            return base
        if not self.model:
            base.state = "found"
            base.detail = f"Оператор «{label}» задан; выберите модель после проверки ключа"
            base.models = list(preset.get("suggested_models", []))
            return base
        base.state = "found"
        base.detail = f"{label}: модель {self.model} задана; ключ сохранён на этом устройстве"
        base.models = [self.model]
        return base

    def reply(self, prompt: str, history: list[dict],
              tools: list[dict] | None = None) -> BrainReply:
        preset = BYOK_PRESETS.get(self.preset, {})
        if not self.base_url:
            return BrainReply(text="", provider=self.id,
                              error="Свой ключ не задан: выберите оператора в Студии «Мозг».")
        if preset.get("needs_key", True) and not self.api_key:
            return BrainReply(text="", provider=self.id,
                              error="Свой ключ не задан: вставьте ключ оператора в Студии «Мозг».")
        if not self.model:
            return BrainReply(text="", provider=self.id,
                              error="Модель не выбрана: нажмите «Проверить ключ» и выберите модель.")
        body = {
            "model": self.model,
            "messages": history + [{"role": "user", "content": prompt}],
        }
        # «Руки»: умеющие tool_calls операторы получают определения умений.
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/chat/completions", data=payload, method="POST",
            headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - customer-chosen URL
                data = json.loads(resp.read().decode("utf-8"))
            message = data["choices"][0]["message"]
            text = message.get("content") or ""
            calls = _normalize_tool_calls(message.get("tool_calls") or [])
            return BrainReply(text=text, provider=self.id, model=self.model,
                              tool_calls=calls)
        except urllib.error.HTTPError as exc:
            detail = _http_error_detail(exc)
            hint = f": {detail}" if detail else ""
            return BrainReply(text="", provider=self.id,
                              error=f"Облако по своему ключу ответило ошибкой "
                                    f"HTTP {exc.code}{hint}")
        except (urllib.error.URLError, KeyError, IndexError, ValueError) as exc:
            return BrainReply(text="", provider=self.id,
                              error=f"Облако по своему ключу не ответило: {exc}")


class LocalBrain(BrainProvider):
    """Local runtime installed by the customer himself (Ollama et al.).

    Probes the Ollama-style /api/tags endpoint; LM Studio / llama.cpp
    servers expose OpenAI-compatible /v1/models - we try tags first,
    then fall back to the OpenAI shape.
    """

    id = "local"
    kind = "local"

    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")

    def _get_json(self, path: str, timeout: float = 3.0) -> dict | None:
        try:
            with urllib.request.urlopen(self.base_url + path, timeout=timeout) as resp:  # noqa: S310
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, ValueError):
            return None

    def status(self) -> ProviderStatus:
        # Статус спрашиваем быстро: проба рантайма не должна держать
        # сервер (статус нужен при каждом подключении к WebSocket).
        data = self._get_json("/api/tags", timeout=1.0)
        if data is not None:
            models = [m.get("name", "?") for m in data.get("models", [])]
            return ProviderStatus(id=self.id, kind=self.kind, state="connected",
                                  detail=f"Локальный рантайм отвечает: {self.base_url}",
                                  models=models)
        data = self._get_json("/v1/models", timeout=1.0)
        if data is not None:
            models = [m.get("id", "?") for m in data.get("data", [])]
            return ProviderStatus(id=self.id, kind=self.kind, state="connected",
                                  detail=f"Локальный рантайм (OpenAI-совм.) отвечает: {self.base_url}",
                                  models=models)
        return ProviderStatus(id=self.id, kind=self.kind, state="error",
                              detail=f"Не отвечает: {self.base_url}. Поставьте рантайм сами или выберите подписку.")

    def reply(self, prompt: str, history: list[dict],
              tools: list[dict] | None = None) -> BrainReply:
        st = self.status()
        if st.state != "connected" or not st.models:
            return BrainReply(text="", provider=self.id, error=st.detail)
        body = {
            "model": st.models[0],
            "messages": history + [{"role": "user", "content": prompt}],
            "stream": False,
        }
        # «Руки»: Ollama и OpenAI-совместимые рантаймы принимают OpenAI-tools.
        if tools:
            body["tools"] = tools
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        for path in ("/api/chat", "/v1/chat/completions"):
            try:
                req = urllib.request.Request(self.base_url + path, data=payload, method="POST",
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
                    data = json.loads(resp.read().decode("utf-8"))
                if "message" in data:  # Ollama /api/chat
                    message = data.get("message") or {}
                    text = message.get("content") or ""
                    calls = _normalize_tool_calls(message.get("tool_calls") or [])
                else:                  # OpenAI-совместимый /v1/chat/completions
                    message = data["choices"][0]["message"]
                    text = message.get("content") or ""
                    calls = _normalize_tool_calls(message.get("tool_calls") or [])
                return BrainReply(text=text, provider=self.id, model=st.models[0],
                                  tool_calls=calls)
            except (urllib.error.URLError, KeyError, IndexError, ValueError):
                continue
        return BrainReply(text="", provider=self.id,
                          error="Локальный рантайм найден, но чат не ответил. Проверьте, что сервер запущен.")

