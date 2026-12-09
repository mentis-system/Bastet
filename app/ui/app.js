"use strict";
/* Bastet Studio UI logic: WebSocket to core, widget states, chat, brain cards.
   All copy is ours; behaviour mirrors the F01/F02 slice from recon. */

const $ = (s) => document.querySelector(s);

const els = {
  conn: $("#connStatus"),
  orb: $("#orb"),
  widgetState: $("#widgetState"),
  messages: $("#messages"),
  composer: $("#composer"),
  composerInput: $("#composerInput"),
  sendBtn: $("#sendBtn"),
  clearBtn: $("#clearBtn"),
  fab: $("#fab"),
  nav: $("#nav"),
  viewTitle: $("#viewTitle"),
  activeBrainBadge: $("#activeBrainBadge"),
  providerGrid: $("#providerGrid"),
  configCard: $("#configCard"),
  configTitle: $("#configTitle"),
  configForm: $("#configForm"),
  configError: $("#configError"),
  probeBtn: $("#probeBtn"),
  stubTitle: $("#stubTitle"),
  themeToggle: $("#themeToggle"),
};

const PROVIDER_META = {
  echo: { title: "Демо-мозг", blurb: "Шаблонные ответы для проверки диалога. Не настоящий ИИ." },
  subscription: { title: "Подписка «из коробки»", blurb: "Наш вендорский сервис: ключи держим мы, вы просто пользуетесь." },
  byok: { title: "Свой ключ (BYOK)", blurb: "Ваше облако и ваш API-ключ. Платите провайдеру сами." },
  local: { title: "Локальный ИИ", blurb: "Рантайм ставите вы сами (Ollama, LM Studio, llama.cpp). Мы его находим и подключаемся." },
};

const STATE_LABELS = {
  idle: "Готово к разговору",
  listening: "Слушаю…",
  thinking: "Думаю…",
  speaking: "Отвечаю…",
  error: "Что-то пошло не так",
};

const PROVIDER_STATE_LABELS = {
  "not-configured": "Не настроен",
  searching: "Ищу…",
  found: "Настроен",
  connected: "Подключён",
  error: "Не отвечает",
};

let ws = null;
let selectedProviderForConfig = null;
let providers = [];

function setConn(on) {
  els.conn.textContent = on ? "Ядро подключено" : "Нет связи с ядром";
  els.conn.classList.toggle("is-on", on);
  els.sendBtn.disabled = !on;
  els.composerInput.disabled = !on;
}

function setWidgetState(state) {
  els.orb.className = "orb orb-" + state;
  els.widgetState.textContent = STATE_LABELS[state] || state;
}

function scrollChat() {
  els.messages.scrollTop = els.messages.scrollHeight;
}

function addMessage(m) {
  const div = document.createElement("div");
  div.className = "msg " + (m.role === "user" ? "msg-user" : "msg-assistant");
  div.textContent = m.text;
  if (m.provider) {
    const meta = document.createElement("span");
    meta.className = "msg-meta";
    meta.textContent = "мозг: " + m.provider + (m.model ? " · " + m.model : "");
    div.appendChild(meta);
  }
  els.messages.appendChild(div);
  scrollChat();
}

function addError(text) {
  const div = document.createElement("div");
  div.className = "msg msg-error";
  div.textContent = text;
  els.messages.appendChild(div);
  scrollChat();
}

function renderProviders(list) {
  providers = list || [];
  const active = providers.find((p) => p.active);
  els.activeBrainBadge.textContent = "мозг: " + (active ? (PROVIDER_META[active.id]?.title || active.id) : "—");
  els.providerGrid.innerHTML = "";
  if (!providers.length) {
    els.providerGrid.innerHTML = '<p class="muted">Источники ещё не проверены.</p>';
    return;
  }
  for (const p of providers) {
    const meta = PROVIDER_META[p.id] || { title: p.id, blurb: "" };
    const card = document.createElement("div");
    card.className = "card provider-card" + (p.active ? " is-active" : "");
    const h = document.createElement("h3");
    h.textContent = meta.title + (p.active ? " · активный" : "");
    const pill = document.createElement("span");
    pill.className = "state-pill state-" + p.state;
    pill.textContent = PROVIDER_STATE_LABELS[p.state] || p.state;
    const blurb = document.createElement("p");
    blurb.className = "muted";
    blurb.textContent = meta.blurb;
    const detail = document.createElement("p");
    detail.className = "muted";
    detail.textContent = p.detail || "";
    const models = document.createElement("p");
    models.className = "muted";
    models.textContent = (p.models && p.models.length) ? "Модели: " + p.models.join(", ") : "";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn " + (p.active ? "btn-ghost" : "btn-primary") + " btn-sm";
    btn.textContent = p.active ? "Настроить" : "Выбрать этот мозг";
    btn.addEventListener("click", () => openConfig(p.id));
    card.append(h, pill, blurb, detail, models, btn);
    els.providerGrid.appendChild(card);
  }
}

function collectionConfig(providerId) {
  const v = (id) => { const el = document.getElementById(id); return el ? el.value.trim() : ""; };
  if (providerId === "subscription") return { subscription_url: v("cfgSubIdx"), subscription_key: v("cfgSubKey") };
  if (providerId === "byok") return { byok_url: v("cfgByokUrl"), byok_key: v("cfgByokKey"), byok_model: v("cfgByokModel") };
  if (providerId === "local") return { local_url: v("cfgLocalUrl") || "http://127.0.0.1:11434" };
  return {};
}

function openConfig(providerId) {
  selectedProviderForConfig = providerId;
  const meta = PROVIDER_META[providerId] || { title: providerId };
  els.configTitle.textContent = "Источник: " + meta.title;
  els.configCard.hidden = false;
  els.configError.hidden = true;
  document.querySelectorAll("[data-cfg]").forEach((f) => {
    f.hidden = f.getAttribute("data-cfg") !== providerId;
  });
  els.configCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function showView(name, title) {
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("is-visible"));
  const view = document.getElementById("view-" + name);
  if (view) view.classList.add("is-visible");
  els.viewTitle.textContent = title || "";
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.view === name);
  });
}

els.nav.addEventListener("click", (e) => {
  const btn = e.target.closest(".nav-item");
  if (!btn) return;
  if (btn.dataset.view === "stub") {
    els.stubTitle.textContent = btn.dataset.stub || "Раздел";
    showView("stub", btn.dataset.stub || "Раздел");
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("is-active", b === btn));
  } else {
    showView(btn.dataset.view, btn.textContent.trim());
  }
});

els.fab.addEventListener("click", () => {
  showView("chat", "Диалог");
  els.composerInput.focus();
});

els.composer.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = els.composerInput.value.trim();
  if (!text || !ws || ws.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({ type: "say", text }));
  els.composerInput.value = "";
});

els.clearBtn.addEventListener("click", () => {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "clear" }));
});

els.probeBtn.addEventListener("click", () => {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "probe" }));
});

els.configForm.addEventListener("submit", (e) => {
  e.preventDefault();
  if (!selectedProviderForConfig || !ws || ws.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({
    type: "select",
    provider: selectedProviderForConfig,
    config: collectionConfig(selectedProviderForConfig),
  }));
});

els.themeToggle.addEventListener("click", () => {
  const root = document.documentElement;
  const next = root.dataset.theme === "light" ? "dark" : "light";
  root.dataset.theme = next;
  els.themeToggle.textContent = next === "light" ? "Тёмная тема" : "Светлая тема";
  try { localStorage.setItem("bastet-theme", next); } catch (_) {}
});

function handleServerMessage(data) {
  switch (data.type) {
    case "hello":
      els.messages.innerHTML = "";
      (data.history || []).forEach(addMessage);
      renderProviders(data.providers || []);
      setWidgetState(data.state || "idle");
      if (!(data.history || []).length) {
        addMessage({ role: "assistant", text: "Здравствуйте! Напишите сообщение — отвечу от имени выбранного мозга. Источник можно сменить в разделе «Мозг»." });
      }
      break;
    case "user":
      addMessage(data.message);
      break;
    case "reply":
      addMessage({ ...data.message, model: data.model });
      break;
    case "error":
      setWidgetState("error");
      addError(data.text);
      break;
    case "state":
      setWidgetState(data.state);
      break;
    case "providers":
      renderProviders(data.providers || []);
      if (data.error) {
        els.configError.textContent = data.error;
        els.configError.hidden = false;
      } else if (data.active_brain) {
        els.configCard.hidden = true;
      }
      break;
    case "cleared":
      els.messages.innerHTML = "";
      break;
  }
}

function connect() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(proto + "//" + location.host + "/core/stream");
  ws.addEventListener("open", () => setConn(true));
  ws.addEventListener("close", () => { setConn(false); setTimeout(connect, 2000); });
  ws.addEventListener("error", () => setConn(false));
  ws.addEventListener("message", (ev) => {
    try { handleServerMessage(JSON.parse(ev.data)); } catch (_) {}
  });
}

(function init() {
  try {
    const saved = localStorage.getItem("bastet-theme");
    if (saved) {
      document.documentElement.dataset.theme = saved;
      els.themeToggle.textContent = saved === "light" ? "Тёмная тема" : "Светлая тема";
    }
  } catch (_) {}
  setConn(false);
  connect();
})();

