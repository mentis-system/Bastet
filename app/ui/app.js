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
  micBtn: $("#micBtn"),
  micStatus: $("#micStatus"),
  speakToggle: $("#speakToggle"),
  stopSpeakBtn: $("#stopSpeakBtn"),
  voiceWidgetHint: $("#voiceWidgetHint"),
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
  earsGrid: $("#earsGrid"),
  voiceGrid: $("#voiceGrid"),
  earsConfigCard: $("#earsConfigCard"),
  earsConfigForm: $("#earsConfigForm"),
  voiceConfigCard: $("#voiceConfigCard"),
  voiceConfigForm: $("#voiceConfigForm"),
  probeVoiceBtn: $("#probeVoiceBtn"),
  voiceTestMicBtn: $("#voiceTestMicBtn"),
  voiceTestSpeakBtn: $("#voiceTestSpeakBtn"),
  voiceTestStatus: $("#voiceTestStatus"),
};

const PROVIDER_META = {
  echo: { title: "Демо-мозг", blurb: "Шаблонные ответы для проверки диалога. Не настоящий ИИ." },
  subscription: { title: "Подписка «из коробки»", blurb: "Наш вендорский сервис: ключи держим мы, вы просто пользуетесь." },
  byok: { title: "Свой ключ (BYOK)", blurb: "Ваше облако и ваш API-ключ. Платите провайдеру сами." },
  local: { title: "Локальный ИИ", blurb: "Рантайм ставите вы сами (Ollama, LM Studio, llama.cpp). Мы его находим и подключаемся." },
};

const EARS_META = {
  browser: { title: "Браузерный слух (Web Speech)", blurb: "Распознавание в странице: работает сейчас, нужен интернет и разрешение микрофона." },
  vosk: { title: "Офлайн Vosk", blurb: "Локальное распознавание своей моделью: без облака, пакет и модель ставите сами." },
};

const VOICE_META = {
  browser: { title: "Браузерный голос (Web Speech)", blurb: "Синтез системными голосами страницы: работает сейчас, озвучка ответов." },
  piper: { title: "Офлайн Piper", blurb: "Локальный синтез своим голосом (.onnx): пакет и голосовые файлы ставите сами." },
  none: { title: "Без озвучки", blurb: "Ответы только текстом, голосовой контур выключен." },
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
let byokPresets = null; // catalog from core hello (id -> preset)
let byokPresetId = "custom";
let byokSavedUrl = "";
let byokSavedModel = "";
let voiceState = null; // {ears:[], voices:[], active_ears, active_voice}
let speakEnabled = true;
let listening = false;
let recognition = null;
let speakingNow = false;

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

function wsOpen() {
  return ws && ws.readyState === WebSocket.OPEN;
}

function setMicStatus(text) {
  els.micStatus.textContent = text || "";
  els.micStatus.hidden = !text;
  els.voiceTestStatus.textContent = text || "";
}

function updateSpeakUI() {
  els.speakToggle.textContent = speakEnabled ? "Озвучка: вкл" : "Озвучка: выкл";
  els.stopSpeakBtn.hidden = !speakingNow;
}

function speak(text) {
  if (!speakEnabled || !text) return;
  if (!("speechSynthesis" in window)) return;
  const activeProvider = voiceState && voiceState.active_voice;
  if (activeProvider === "none") return;
  // Piper/offline voices are synthesized server-side in the desktop shell;
  // in the Web UI the browser voice speaks until Piper WAV arrives.
  window.speechSynthesis.cancel();
  const clean = String(text).replace(/[#*_`>]/g, "").slice(0, 600);
  const utter = new SpeechSynthesisUtterance(clean);
  utter.lang = "ru-RU";
  utter.rate = 1.0;
  utter.onstart = () => { speakingNow = true; updateSpeakUI(); };
  utter.onend = utter.onerror = () => { speakingNow = false; updateSpeakUI(); };
  window.speechSynthesis.speak(utter);
}

function stopSpeaking() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  speakingNow = false;
  updateSpeakUI();
}

function bargeIn() {
  stopSpeaking();
  if (wsOpen()) ws.send(JSON.stringify({ type: "interrupted" }));
  setWidgetState("idle");
}

function renderVoiceProviders(vs) {
  voiceState = vs || null;
  if (!vs) return;
  const renderGrid = (grid, list, meta, kind) => {
    grid.innerHTML = "";
    (list || []).forEach((p) => {
      const m = meta[p.id] || { title: p.id, blurb: "" };
      const card = document.createElement("div");
      card.className = "card provider-card" + (p.active ? " is-active" : "");
      const h = document.createElement("h3");
      h.textContent = m.title + (p.active ? " · активный" : "");
      const pill = document.createElement("span");
      pill.className = "state-pill state-" + p.state;
      pill.textContent = PROVIDER_STATE_LABELS[p.state] || p.state;
      const blurb = document.createElement("p");
      blurb.className = "muted";
      blurb.textContent = m.blurb;
      const detail = document.createElement("p");
      detail.className = "muted";
      detail.textContent = p.detail || "";
      const models = document.createElement("p");
      models.className = "muted";
      models.textContent = (p.models && p.models.length) ? "Доступно: " + p.models.join(", ") : "";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn " + (p.active ? "btn-ghost" : "btn-primary") + " btn-sm";
      btn.textContent = p.active ? "Настроить" : "Выбрать";
      btn.addEventListener("click", () => {
        if (kind === "ears") {
          if (p.id === "vosk") { els.earsConfigCard.hidden = false; }
          if (wsOpen()) ws.send(JSON.stringify({ type: "voice-select", kind: "ears", provider: p.id }));
        } else {
          if (p.id === "piper") { els.voiceConfigCard.hidden = false; }
          if (wsOpen()) ws.send(JSON.stringify({ type: "voice-select", kind: "voice", provider: p.id }));
        }
      });
      card.append(h, pill, blurb, detail, models, btn);
      grid.appendChild(card);
    });
  };
  renderGrid(els.earsGrid, vs.ears, EARS_META, "ears");
  renderGrid(els.voiceGrid, vs.voices, VOICE_META, "voice");
  const earsActive = (vs.ears || []).find((p) => p.active);
  const voiceActive = (vs.voices || []).find((p) => p.active);
  els.voiceWidgetHint.textContent =
    "Слух: " + (earsActive ? (EARS_META[earsActive.id]?.title || earsActive.id) : "—") +
    " · Голос: " + (voiceActive ? (VOICE_META[voiceActive.id]?.title || voiceActive.id) : "—");
  updateSpeakUI();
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
  const byokSaved = providers.find((p) => p.id === "byok");
  if (byokSaved) {
    byokSavedUrl = byokSaved.url || "";
    byokSavedModel = (byokSaved.models && byokSaved.models[0]) || "";
  }
  const active = providers.find((p) => p.active);
  let badge = active ? (PROVIDER_META[active.id]?.title || active.id) : "—";
  if (active && active.id === "byok" && active.preset_label) badge = active.preset_label;
  els.activeBrainBadge.textContent = "мозг: " + badge;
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
    btn.addEventListener("click", () => {
      openConfig(p.id);
      if (p.id === "byok") applyByokPreset(p.preset || byokPresetId, { keepModel: true });
    });
    card.append(h, pill, blurb, detail, models, btn);
    els.providerGrid.appendChild(card);
  }
}

function byokEl(id) { return document.getElementById(id); }

function applyByokPreset(presetId, opts) {
  byokPresetId = presetId || "custom";
  opts = opts || {};
  const sel = byokEl("cfgByokPreset");
  if (sel) sel.value = byokPresetId;
  const preset = (byokPresets || {})[byokPresetId] || {};
  const urlEl = byokEl("cfgByokUrl");
  const modelEl = byokEl("cfgByokModel");
  if (opts.keepUrl && opts.keepModel) {
    // initial load: don't overwrite anything before the card is opened
  } else if (opts.keepModel) {
    // opening the card: fill empty fields from saved values / preset defaults
    if (!urlEl.value) urlEl.value = byokSavedUrl || preset.base_url || "";
    if (!modelEl.value) modelEl.value = byokSavedModel || preset.model || "";
  } else {
    // operator changed in the select: prefill from the preset (Cline-style)
    urlEl.value = preset.base_url || "";
    modelEl.value = preset.model || "";
  }
  byokEl("byokPresetHint").textContent = preset.key_hint || "";
  byokEl("byokKeyHint").textContent = preset.needs_key === false
    ? "Ключ не нужен: локальный рантайм отвечает без ключа. Он хранится только на этом устройстве."
    : "Ключ хранится только на этом устройстве и уходит напрямую оператору. Мы его не видим и не отправляем на свои серверы.";
  byokEl("byokProbeStatus").textContent = "";
  const dl = byokEl("byokModelList");
  dl.innerHTML = "";
  (preset.suggested_models || []).forEach((m) => {
    const o = document.createElement("option"); o.value = m; dl.appendChild(o);
  });
  byokEl("byokModelsNote").textContent = (preset.suggested_models || []).length
    ? "Подсказки моделей: " + preset.suggested_models.join(", ") + ". Нажмите «Проверить ключ» — появятся все доступные вашему ключу."
    : "Нажмите «Проверить ключ» — подтянутся модели оператора.";
}

function fillByokPresets(presets) {
  byokPresets = presets || {};
  const sel = byokEl("cfgByokPreset");
  if (!sel) return;
  sel.innerHTML = "";
  Object.keys(byokPresets).forEach((id) => {
    const o = document.createElement("option");
    o.value = id;
    o.textContent = byokPresets[id].label || id;
    sel.appendChild(o);
  });
  const byok = (providers || []).find((p) => p.id === "byok");
  applyByokPreset((byok && byok.preset) || "custom", { keepUrl: true, keepModel: true });
}

function collectionConfig(providerId) {
  const v = (id) => { const el = document.getElementById(id); return el ? el.value.trim() : ""; };
  if (providerId === "subscription") return { subscription_url: v("cfgSubIdx"), subscription_key: v("cfgSubKey") };
  if (providerId === "byok") return {
    byok_preset: byokPresetId,
    byok_url: v("cfgByokUrl"),
    byok_key: v("cfgByokKey"),
    byok_model: v("cfgByokModel"),
  };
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

function toggleListening() {
  if (listening) {
    stopListening();
    return;
  }
  // barge-in: starting to speak while the assistant is talking cancels speech
  if (speakingNow) bargeIn();
  startListening();
}

function startListening() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    setMicStatus("Распознавание речи не поддерживается этим браузером (нужен Chrome/Edge) — пишите текстом.");
    return;
  }
  recognition = new SR();
  recognition.lang = "ru-RU";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.onstart = () => {
    listening = true;
    els.micBtn.classList.add("is-listening");
    els.micBtn.setAttribute("aria-pressed", "true");
    setWidgetState("listening");
    setMicStatus("Слушаю… скажите фразу.");
  };
  recognition.onresult = (ev) => {
    const text = ev.results[0][0].transcript.trim();
    stopListening();
    if (text && wsOpen()) {
      ws.send(JSON.stringify({ type: "heard", text }));
      setMicStatus("Услышал: «" + text + "»");
    }
  };
  recognition.onerror = (ev) => {
    stopListening();
    const reasons = {
      "not-allowed": "Микрофон запрещён в браузере — разрешите доступ или пишите текстом.",
      "no-speech": "Не услышал речи — попробуйте ещё раз или пишите текстом.",
      "audio-capture": "Микрофон не найден.",
      "network": "Распознавание браузера требует интернет; офлайн Vosk подключается в разделе «Голос и слух».",
      "aborted": "",
    };
    setMicStatus(reasons[ev.error] || ("Ошибка распознавания: " + ev.error));
  };
  recognition.onend = () => { if (listening) stopListening(); };
  try {
    recognition.start();
  } catch (_) {
    setMicStatus("Не удалось запустить микрофон.");
  }
}

function stopListening() {
  listening = false;
  els.micBtn.classList.remove("is-listening");
  els.micBtn.setAttribute("aria-pressed", "false");
  if (recognition) {
    try { recognition.stop(); } catch (_) {}
    recognition = null;
  }
  if (els.orb.classList.contains("orb-listening")) setWidgetState("idle");
}

els.micBtn.addEventListener("click", toggleListening);
els.voiceTestMicBtn.addEventListener("click", toggleListening);
els.voiceTestSpeakBtn.addEventListener("click", () => {
  speak("Проверка голоса Bastet. Озвучка работает.");
  setMicStatus("Прочитал тестовую фразу.");
});
els.speakToggle.addEventListener("click", () => {
  speakEnabled = !speakEnabled;
  if (!speakEnabled) stopSpeaking();
  updateSpeakUI();
});
els.stopSpeakBtn.addEventListener("click", bargeIn);

els.earsConfigForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const dir = document.getElementById("cfgVoskDir").value.trim();
  if (wsOpen()) ws.send(JSON.stringify({
    type: "voice-select", kind: "ears", provider: "vosk",
    config: { vosk_model_dir: dir },
  }));
});

els.voiceConfigForm.addEventListener("submit", (e) => {
  e.preventDefault();
  if (wsOpen()) ws.send(JSON.stringify({
    type: "voice-select", kind: "voice", provider: "piper",
    config: {
      piper_voices_dir: document.getElementById("cfgPiperDir").value.trim(),
      piper_voice: document.getElementById("cfgPiperVoice").value.trim(),
    },
  }));
});

els.probeVoiceBtn.addEventListener("click", () => {
  if (wsOpen()) ws.send(JSON.stringify({ type: "probe-voice" }));
});

els.probeBtn.addEventListener("click", () => {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "probe" }));
});

byokEl("cfgByokPreset").addEventListener("change", (e) => {
  applyByokPreset(e.target.value);
});

byokEl("byokProbeBtn").addEventListener("click", () => {
  if (!wsOpen()) { byokEl("byokProbeStatus").textContent = "Нет связи с ядром."; return; }
  byokEl("byokProbeStatus").textContent = "Проверяю ключ у оператора…";
  ws.send(JSON.stringify({ type: "probe-byok", config: collectionConfig("byok") }));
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
      if (data.brain_presets) fillByokPresets(data.brain_presets);
      if (data.voice) renderVoiceProviders(data.voice);
      updateSpeakUI();
      setWidgetState(data.state || "idle");
      if (!(data.history || []).length) {
        addMessage({ role: "assistant", text: "Здравствуйте! Напишите сообщение или нажмите микрофон и скажите фразу — отвечу от имени выбранного мозга. Источник можно сменить в разделе «Мозг», голос — в «Голос и слух»." });
      }
      break;
    case "user":
      addMessage(data.message);
      break;
    case "reply":
      addMessage({ ...data.message, model: data.model });
      if (data.speak !== false) speak(data.message.text);
      break;
    case "interrupted":
      stopSpeaking();
      setWidgetState("idle");
      break;
    case "voice":
      renderVoiceProviders(data.voice);
      break;
    case "byok-probe": {
      const st = byokEl("byokProbeStatus");
      if (data.ok) {
        const dl = byokEl("byokModelList");
        dl.innerHTML = "";
        (data.models || []).forEach((m) => {
          const o = document.createElement("option"); o.value = m; dl.appendChild(o);
        });
        st.textContent = "Ключ работает: доступно моделей: " + (data.models || []).length +
          ". Модель можно выбрать из списка в поле «Модель» (начните печатать).";
        byokEl("byokModelsNote").textContent = "Модели от оператора: " + (data.models || []).slice(0, 8).join(", ") + "…";
      } else {
        st.textContent = "Проверка не прошла: " + (data.error || "неизвестная ошибка");
      }
      break;
    }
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
  const hashView = (location.hash || "").replace("#", "");
  if (["chat", "brain", "voice"].includes(hashView)) {
    showView(hashView, hashView === "brain" ? "Мозг" : hashView === "voice" ? "Голос и слух" : "Диалог");
  }
  connect();
})();

