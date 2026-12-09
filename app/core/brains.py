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


@dataclass
class BrainReply:
    text: str
    provider: str
    model: str | None = None
    error: str | None = None


@dataclass
class ProviderStatus:
    id: str
    kind: str  # subscription | byok | local
    state: str  # not-configured | searching | found | connected | error
    detail: str = ""
    models: list[str] = field(default_factory=list)


class BrainProvider:
    """Interface every brain source implements."""

    id: str = "base"
    kind: str = "local"

    def status(self) -> ProviderStatus:
        raise NotImplementedError

    def reply(self, prompt: str, history: list[dict]) -> BrainReply:
        raise NotImplementedError


class EchoBrain(BrainProvider):
    """Fake brain for the slice: template replies (own words)."""

    id = "echo"
    kind = "local"

    def status(self) -> ProviderStatus:
        return ProviderStatus(id=self.id, kind=self.kind, state="connected",
                              detail="Демо-мозг вертикального среза (не настоящий ИИ)")

    def reply(self, prompt: str, history: list[dict]) -> BrainReply:
        text = prompt.strip()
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

    def reply(self, prompt: str, history: list[dict]) -> BrainReply:
        return BrainReply(text="", provider=self.id,
                          error="Подписка ещё не подключена: вендорский сервис появится на этапе replica-backend. Выберите демо-мозг или локальный ИИ.")


class ByokBrain(BrainProvider):
    """Customer's own cloud key (OpenAI-compatible chat completions)."""

    id = "byok"
    kind = "byok"

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def status(self) -> ProviderStatus:
        if not self.base_url or not self.api_key or not self.model:
            return ProviderStatus(id=self.id, kind=self.kind, state="not-configured",
                                  detail="Укажите адрес облака, свой ключ и модель")
        return ProviderStatus(id=self.id, kind=self.kind, state="found",
                              detail=f"Модель {self.model} задана; проверка — на этапе backend")

    def reply(self, prompt: str, history: list[dict]) -> BrainReply:
        if not self.base_url or not self.api_key:
            return BrainReply(text="", provider=self.id,
                              error="Свой ключ не задан: заполните карточку BYOK в Студии «Мозг».")
        payload = json.dumps({
            "model": self.model,
            "messages": history + [{"role": "user", "content": prompt}],
        }).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/chat/completions", data=payload, method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - customer-chosen URL
                data = json.loads(resp.read().decode("utf-8"))
            text = data["choices"][0]["message"]["content"]
            return BrainReply(text=text, provider=self.id, model=self.model)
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

    def _get_json(self, path: str) -> dict | None:
        try:
            with urllib.request.urlopen(self.base_url + path, timeout=3) as resp:  # noqa: S310
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, ValueError):
            return None

    def status(self) -> ProviderStatus:
        data = self._get_json("/api/tags")
        if data is not None:
            models = [m.get("name", "?") for m in data.get("models", [])]
            return ProviderStatus(id=self.id, kind=self.kind, state="connected",
                                  detail=f"Локальный рантайм отвечает: {self.base_url}",
                                  models=models)
        data = self._get_json("/v1/models")
        if data is not None:
            models = [m.get("id", "?") for m in data.get("data", [])]
            return ProviderStatus(id=self.id, kind=self.kind, state="connected",
                                  detail=f"Локальный рантайм (OpenAI-совм.) отвечает: {self.base_url}",
                                  models=models)
        return ProviderStatus(id=self.id, kind=self.kind, state="error",
                              detail=f"Не отвечает: {self.base_url}. Поставьте рантайм сами или выберите подписку.")

    def reply(self, prompt: str, history: list[dict]) -> BrainReply:
        st = self.status()
        if st.state != "connected" or not st.models:
            return BrainReply(text="", provider=self.id, error=st.detail)
        payload = json.dumps({
            "model": st.models[0],
            "messages": history + [{"role": "user", "content": prompt}],
            "stream": False,
        }).encode("utf-8")
        for path in ("/api/chat", "/v1/chat/completions"):
            try:
                req = urllib.request.Request(self.base_url + path, data=payload, method="POST",
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
                    data = json.loads(resp.read().decode("utf-8"))
                text = (data.get("message") or {}).get("content") or \
                       data["choices"][0]["message"]["content"]
                return BrainReply(text=text, provider=self.id, model=st.models[0])
            except (urllib.error.URLError, KeyError, IndexError, ValueError):
                continue
        return BrainReply(text="", provider=self.id,
                          error="Локальный рантайм найден, но чат не ответил. Проверьте, что сервер запущен.")

