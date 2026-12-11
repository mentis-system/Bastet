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
  calGrid: $("#calGrid"),
  calMonthTitle: $("#calMonthTitle"),
  calPrevBtn: $("#calPrevBtn"),
  calNextBtn: $("#calNextBtn"),
  calTodayBtn: $("#calTodayBtn"),
  dayList: $("#dayList"),
  dayListTitle: $("#dayListTitle"),
  eventForm: $("#eventForm"),
  evTitle: $("#evTitle"),
  evDate: $("#evDate"),
  evStart: $("#evStart"),
  evEnd: $("#evEnd"),
  evReminder: $("#evReminder"),
  eventError: $("#eventError"),
  eventStatus: $("#eventStatus"),
  pendingBox: $("#pendingBox"),
  moneyPeriodLabel: $("#moneyPeriodLabel"),
  moneyCurrencyFilter: $("#moneyCurrencyFilter"),
  moneyCurrencyNote: $("#moneyCurrencyNote"),
  moneyTotals: $("#moneyTotals"),
  moneyBars: $("#moneyBars"),
  moneyList: $("#moneyList"),
  moneyForm: $("#moneyForm"),
  moneyKind: $("#moneyKind"),
  moneyCurrency: $("#moneyCurrency"),
  moneyAmount: $("#moneyAmount"),
  moneyCategory: $("#moneyCategory"),
  moneyNote: $("#moneyNote"),
  moneyError: $("#moneyError"),
  moneyStatus: $("#moneyStatus"),
  bvForm: $("#browserVoiceForm"),
  bvLang: $("#bvLang"),
  bvVoice: $("#bvVoice"),
  bvRate: $("#bvRate"),
  bvPitch: $("#bvPitch"),
  bvVolume: $("#bvVolume"),
  bvRateVal: $("#bvRateVal"),
  bvPitchVal: $("#bvPitchVal"),
  bvVolumeVal: $("#bvVolumeVal"),
  bvPhrase: $("#bvPhrase"),
  bvInterim: $("#bvInterim"),
  bvAutoSend: $("#bvAutoSend"),
  bvTestBtn: $("#bvTestBtn"),
  bvStatus: $("#bvStatus"),
  memoryCounts: $("#memoryCounts"),
  memorySearch: $("#memorySearch"),
  memoryList: $("#memoryList"),
  memorySupersededNote: $("#memorySupersededNote"),
  memoryForm: $("#memoryForm"),
  memoryKind: $("#memoryKind"),
  memoryText: $("#memoryText"),
  memoryError: $("#memoryError"),
  memoryStatus: $("#memoryStatus"),
  memoryCancelEditBtn: $("#memoryCancelEditBtn"),
  soulForm: $("#soulForm"),
  soulText: $("#soulText"),
  constitutionText: $("#constitutionText"),
  soulError: $("#soulError"),
  soulStatus: $("#soulStatus"),
  reminderCounts: $("#reminderCounts"),
  reminderList: $("#reminderList"),
  reminderFiredList: $("#reminderFiredList"),
  reminderForm: $("#reminderForm"),
  reminderKind: $("#reminderKind"),
  reminderText: $("#reminderText"),
  reminderWhen: $("#reminderWhen"),
  reminderMinutes: $("#reminderMinutes"),
  reminderRepeat: $("#reminderRepeat"),
  reminderError: $("#reminderError"),
  reminderStatus: $("#reminderStatus"),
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

// --- S05 planner state ---
let plannerData = null; // last snapshot from core
let calYear = null;
let calMonth = null;
let selectedDay = null; // 'YYYY-MM-DD'
let moneyPeriod = "month";
let moneyCurrencyFilter = "ALL";
let moneyDefaultCurrency = "USD";
let lastAddedEventId = null;
let lastAddedMoneyId = null;

// --- S10 memory & soul state ---
let memoryData = null; // last memory snapshot from core
let memoryKindFilter = "all";
let memorySearchText = "";
let memoryEditingId = null; // note id being corrected (supersede flow)

// --- S09 reminders state ---
let reminderData = null; // last reminders snapshot from core

const MONTH_NAMES = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"];
const CATEGORY_LABELS = {
  food: "Еда", transport: "Транспорт", housing: "Жильё и счётчики", health: "Здоровье",
  entertainment: "Развлечения", shopping: "Покупки", income_other: "Доход — прочее", other: "Прочее",
};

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

// --- browser voice settings (S05 voice & hearing screen) -------------------
const BASTET_VOICE_KEY = "bastet-voice-settings";
const DEFAULT_BV = { lang: "ru-RU", voiceName: "", rate: 1, pitch: 1,
                     volume: 1, interim: false, autoSend: true };

function loadBrowserVoiceSettings() {
  try {
    const raw = localStorage.getItem(BASTET_VOICE_KEY);
    if (raw) return Object.assign({}, DEFAULT_BV, JSON.parse(raw) || {});
  } catch (_) {}
  return Object.assign({}, DEFAULT_BV);
}

let browserVoiceSettings = loadBrowserVoiceSettings();
let browserVoices = [];

function saveBrowserVoiceSettings() {
  try { localStorage.setItem(BASTET_VOICE_KEY, JSON.stringify(browserVoiceSettings)); } catch (_) {}
}

function fillBrowserVoices() {
  if (!("speechSynthesis" in window)) return;
  const list = window.speechSynthesis.getVoices() || [];
  if (list.length) browserVoices = list;
  const sel = els.bvVoice;
  if (!sel) return;
  const keep = browserVoiceSettings.voiceName;
  sel.innerHTML = "";
  const def = document.createElement("option");
  def.value = "";
  def.textContent = "Системный по умолчанию";
  sel.appendChild(def);
  browserVoices.forEach((v, i) => {
    const o = document.createElement("option");
    o.value = v.name;
    o.textContent = (v.name || ("voice-" + i)) + " [" + (v.lang || "?") + "]";
    sel.appendChild(o);
  });
  sel.value = keep && browserVoices.some((v) => v.name === keep) ? keep : "";
}

function applyBrowserVoiceFormValues() {
  const s = browserVoiceSettings;
  if (!els.bvForm) return;
  els.bvLang.value = s.lang || "ru-RU";
  els.bvRate.value = String(s.rate);
  els.bvPitch.value = String(s.pitch);
  els.bvVolume.value = String(s.volume);
  els.bvRateVal.textContent = Number(s.rate).toFixed(1);
  els.bvPitchVal.textContent = Number(s.pitch).toFixed(1);
  els.bvVolumeVal.textContent = Number(s.volume).toFixed(1);
  els.bvInterim.checked = !!s.interim;
  els.bvAutoSend.checked = !!s.autoSend;
  fillBrowserVoices();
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
  const s = browserVoiceSettings;
  utter.lang = s.lang || "ru-RU";
  utter.rate = Number.isFinite(Number(s.rate)) ? Number(s.rate) : 1;
  utter.pitch = Number.isFinite(Number(s.pitch)) ? Number(s.pitch) : 1;
  utter.volume = Number.isFinite(Number(s.volume)) ? Number(s.volume) : 1;
  if (s.voiceName) {
    const v = (browserVoices || []).find((x) => x.name === s.voiceName);
    if (v) utter.voice = v;
  }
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

// --- S05 planner helpers ----------------------------------------------------
function pad2(n) { return String(n).padStart(2, "0"); }
function isoDay(d) { return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); }
function fmtDay(dayStr) {
  const p = dayStr.split("-");
  return p.length === 3 ? (p[2] + "." + p[1] + "." + p[0]) : dayStr;
}
function fmtTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
}
function fmtDayRu(dayStr) {
  const d = new Date(dayStr + "T00:00:00");
  if (isNaN(d)) return dayStr;
  return d.toLocaleDateString("ru-RU", { day: "numeric", month: "long" });
}
function fmtMoney(minor, currency) {
  const cur = (currency || moneyDefaultCurrency || "USD").toUpperCase();
  const neg = minor < 0;
  const abs = Math.abs(minor);
  const whole = Math.floor(abs / 100);
  const frac = abs % 100;
  const wholeStr = String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  const num = wholeStr + (frac ? "," + pad2(frac) : "");
  return (neg ? "−" : "") + num + " " + cur;
}
function eventDayKey(ev) {
  if (ev.date_only) return ev.date_only;
  const d = new Date(ev.start_at * 1000);
  return isoDay(d);
}
function shiftMonth(y, m, delta) {
  const d = new Date(y, m - 1 + delta, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}
function requestPlanner() {
  if (!wsOpen()) return;
  ws.send(JSON.stringify({ type: "planner", year: calYear, month: calMonth,
                           period: moneyPeriod, currency: moneyCurrencyFilter }));
}

function renderCalendar() {
  if (!plannerData || calYear == null) return;
  const monthInfo = plannerData.month || {};
  const events = monthInfo.events || [];
  const byDay = {};
  events.forEach((ev) => {
    const k = eventDayKey(ev);
    (byDay[k] = byDay[k] || []).push(ev);
  });
  els.calMonthTitle.textContent = (MONTH_NAMES[calMonth - 1] || "") + " " + calYear;
  const first = new Date(calYear, calMonth - 1, 1);
  const lead = (first.getDay() + 6) % 7; // Monday-first offset
  const daysInMonth = new Date(calYear, calMonth, 0).getDate();
  const prevDays = new Date(calYear, calMonth - 1, 0).getDate();
  const todayStr = plannerData.today || isoDay(new Date());
  els.calGrid.innerHTML = "";
  const totalCells = Math.ceil((lead + daysInMonth) / 7) * 7;
  for (let i = 0; i < totalCells; i++) {
    const cellDate = new Date(calYear, calMonth - 1, 1 - lead + i);
    const key = isoDay(cellDate);
    const outside = cellDate.getMonth() !== calMonth - 1;
    const dayEvents = byDay[key] || [];
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "cal-cell" +
      (outside ? " is-outside" : "") +
      (key === todayStr ? " is-today" : "") +
      (key === selectedDay ? " is-selected" : "");
    btn.setAttribute("role", "gridcell");
    btn.dataset.day = key;
    btn.setAttribute("aria-label", fmtDayRu(key) + (dayEvents.length ? ", дел: " + dayEvents.length : ""));
    const dayNum = document.createElement("span");
    dayNum.className = "cal-day";
    dayNum.textContent = String(cellDate.getDate());
    btn.appendChild(dayNum);
    if (dayEvents.length) {
      const cnt = document.createElement("span");
      cnt.className = "cal-count";
      cnt.textContent = "дел: " + dayEvents.length;
      btn.appendChild(cnt);
    }
    btn.addEventListener("click", () => {
      selectedDay = key;
      if (cellDate.getFullYear() !== calYear || cellDate.getMonth() + 1 !== calMonth) {
        calYear = cellDate.getFullYear();
        calMonth = cellDate.getMonth() + 1;
        requestPlanner();
      } else {
        renderCalendar();
        renderDayList();
      }
    });
    els.calGrid.appendChild(btn);
  }
}

function renderDayList() {
  if (!plannerData || !selectedDay) return;
  const monthEvents = (plannerData.month && plannerData.month.events) || [];
  const periodEvents = plannerData.events || [];
  const pool = monthEvents.length >= periodEvents.length ? monthEvents : periodEvents;
  const dayEvents = pool.filter((ev) => eventDayKey(ev) === selectedDay);
  els.dayListTitle.textContent = "Дела: " + fmtDayRu(selectedDay);
  els.dayList.innerHTML = "";
  if (!dayEvents.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "В этот день дел нет.";
    els.dayList.appendChild(p);
    return;
  }
  dayEvents.forEach((ev) => {
    const row = document.createElement("div");
    row.className = "day-item";
    const left = document.createElement("span");
    const when = ev.date_only ? "Весь день" : (fmtTime(ev.start_at) + (ev.end_at ? "–" + fmtTime(ev.end_at) : ""));
    left.textContent = when + " · " + ev.title;
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn btn-ghost btn-sm";
    del.textContent = "Отменить";
    del.addEventListener("click", () => {
      if (wsOpen()) ws.send(JSON.stringify({ type: "event-delete", id: ev.id }));
    });
    row.append(left, del);
    els.dayList.appendChild(row);
  });
}

const KIND_LABELS = { income: "Доход", expense: "Расход", plan: "План" };


function renderMoney() {
  if (!plannerData || !plannerData.money) return;
  const totals = plannerData.money.totals || {};
  const activeCurrency = plannerData.currency || moneyCurrencyFilter || "ALL";
  const currencies = plannerData.currencies || totals.currencies || [];
  if (els.moneyCurrencyFilter) {
    els.moneyCurrencyFilter.innerHTML = "";
    ["ALL"].concat(currencies).forEach((cur) => {
      const on = cur === activeCurrency;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-sm " + (on ? "btn-primary" : "btn-ghost");
      b.textContent = cur === "ALL" ? "Все валюты" : cur;
      b.dataset.currency = cur;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.addEventListener("click", () => {
        moneyCurrencyFilter = cur;
        if (cur !== "ALL") {
          moneyDefaultCurrency = cur;
          if (els.moneyCurrency) els.moneyCurrency.value = cur;
        }
        requestPlanner();
      });
      els.moneyCurrencyFilter.appendChild(b);
    });
  }
  if (els.moneyCurrencyNote) {
    els.moneyCurrencyNote.textContent = activeCurrency === "ALL" && currencies.length > 1
      ? "Суммы разных валют не складываются: счётчики сверху — каждая валюта отдельно. Выберите одну валюту, чтобы увидеть общий остаток по ней."
      : "";
  }
  const range = plannerData.period_range || {};
  els.moneyPeriodLabel.textContent = range.from
    ? "Период: " + fmtDay(range.from) + " — " + fmtDay(range.to || range.from)
    : "";
  els.moneyTotals.innerHTML = "";
  const byCurrency = totals.by_currency || {};
  const groups = activeCurrency === "ALL"
    ? Object.keys(byCurrency).sort().map((cur) => [cur, byCurrency[cur]])
    : [[activeCurrency, byCurrency[activeCurrency] ||
        { income: totals.income || 0, expense: totals.expense || 0,
          plan: totals.plan || 0, balance_minor: totals.balance_minor || 0 }]];
  if (!groups.length) {
    groups.push(["USD", { income: 0, expense: 0, plan: 0, balance_minor: 0 }]);
  }
  groups.forEach(([cur, g]) => {
    [
      ["Доход", g.income || 0],
      ["Расход", g.expense || 0],
      ["Остаток", g.balance_minor || 0],
      ["План", g.plan || 0],
    ].forEach(([label, value]) => {
      const s = document.createElement("span");
      s.className = "stat";
      s.textContent = label + " (" + cur + "): " + fmtMoney(value, cur);
      els.moneyTotals.appendChild(s);
    });
  });
  // category bars (largest first, relative width)
  const activeGroup = activeCurrency === "ALL" ? null : (byCurrency[activeCurrency] || totals);
  const byCat = activeGroup && activeGroup.by_category
    ? (activeGroup.by_category.expense || {})
    : (totals.by_category || {}).expense || {};
  const entries = Object.entries(byCat).sort((a, b) => b[1].total_minor - a[1].total_minor);
  const max = entries.length ? entries[0][1].total_minor : 0;
  els.moneyBars.innerHTML = "";
  entries.slice(0, 6).forEach(([cat, info]) => {
    const row = document.createElement("div");
    row.className = "money-bar";
    const name = document.createElement("span");
    name.textContent = CATEGORY_LABELS[cat] || cat;
    const track = document.createElement("span");
    track.className = "bar-track";
    const fill = document.createElement("span");
    fill.className = "bar-fill";
    fill.style.display = "block";
    fill.style.width = (max ? Math.max(4, Math.round(info.total_minor / max * 100)) : 0) + "%";
    track.appendChild(fill);
    const val = document.createElement("span");
    val.textContent = fmtMoney(info.total_minor, activeCurrency === "ALL" ? moneyDefaultCurrency : activeCurrency);
    row.append(name, track, val);
    els.moneyBars.appendChild(row);
  });
  // records list
  const records = plannerData.money.records || [];
  els.moneyList.innerHTML = "";
  if (!records.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Записей за период пока нет.";
    els.moneyList.appendChild(p);
    return;
  }
  records.forEach((rec) => {
    const row = document.createElement("div");
    row.className = "money-item";
    const left = document.createElement("span");
    const sign = rec.kind === "income" ? "+" : (rec.kind === "expense" ? "−" : "");
    left.textContent = fmtDay(rec.occurred_on) + " · " + (KIND_LABELS[rec.kind] || rec.kind) +
      " · " + (CATEGORY_LABELS[rec.category] || rec.category) +
      (rec.note ? " · " + rec.note : "") + " · " + sign + fmtMoney(rec.amount_minor, rec.currency);
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn btn-ghost btn-sm";
    del.textContent = "Отменить";
    del.addEventListener("click", () => {
      if (wsOpen()) ws.send(JSON.stringify({ type: "money-delete", id: rec.id }));
    });
    row.append(left, del);
    els.moneyList.appendChild(row);
  });
}

function renderPending() {
  const pendings = (plannerData && plannerData.pending) || [];
  els.pendingBox.innerHTML = "";
  els.pendingBox.hidden = !pendings.length;
  pendings.forEach((p) => {
    const card = document.createElement("div");
    card.className = "card pending-card";
    const h = document.createElement("p");
    const when = p.date_only ? fmtDayRu(p.date_only) :
      (fmtDayRu(eventDayKey(p)) + ", " + fmtTime(p.start_at) + (p.end_at ? "–" + fmtTime(p.end_at) : ""));
    h.textContent = "Записать: «" + p.title + "» — " + when + "?";
    card.appendChild(h);
    if (p.conflicts && p.conflicts.length) {
      const c = document.createElement("p");
      c.className = "muted";
      c.textContent = "Пересекается с: " + p.conflicts.map((ev) =>
        "«" + ev.title + "» (" + fmtTime(ev.start_at) + (ev.end_at ? "–" + fmtTime(ev.end_at) : "") + ")").join(", ") + ".";
      card.appendChild(c);
    }
    const actions = document.createElement("div");
    actions.className = "actions";
    const yes = document.createElement("button");
    yes.type = "button";
    yes.className = "btn btn-primary btn-sm";
    yes.textContent = "Да, записать";
    yes.addEventListener("click", () => {
      if (wsOpen()) ws.send(JSON.stringify({ type: "event-confirm", id: p.id }));
    });
    const no = document.createElement("button");
    no.type = "button";
    no.className = "btn btn-ghost btn-sm";
    no.textContent = "Нет";
    no.addEventListener("click", () => {
      if (wsOpen()) ws.send(JSON.stringify({ type: "event-cancel", id: p.id }));
    });
    actions.append(yes, no);
    card.appendChild(actions);
    els.pendingBox.appendChild(card);
  });
}

// --- S10 memory & soul (F05) -------------------------------------------------
const MEMORY_KIND_LABELS = {
  fact: "Факт", preference: "Предпочтение", context: "Контекст",
};
const MEMORY_SOURCE_LABELS = {
  voice: "голосом", chat: "из чата", manual: "вручную",
};

function fmtDateTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return pad2(d.getDate()) + "." + pad2(d.getMonth() + 1) + "." +
    d.getFullYear() + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
}

function requestMemory() {
  if (!wsOpen()) return;
  ws.send(JSON.stringify({
    type: "memory",
    kind: memoryKindFilter === "all" ? null : memoryKindFilter,
    search: memorySearchText,
  }));
}

function renderMemory(data) {
  if (!data) return;
  memoryData = data;
  const counts = data.counts || {};
  els.memoryCounts.textContent =
    "Актуальных: " + (counts.current || 0) + " · всего: " + (counts.total || 0) +
    " (факты: " + (counts.fact || 0) + ", предпочтения: " +
    (counts.preference || 0) + ", контекст: " + (counts.context || 0) + ")";
  const soulEl = els.soulText;
  if (document.activeElement !== soulEl) soulEl.value = data.soul || "";
  const consEl = els.constitutionText;
  if (document.activeElement !== consEl) consEl.value = data.constitution || "";
  const notes = data.notes || [];
  const supersededIds = new Set();
  notes.forEach((n) => { if (n.supersedes_id) supersededIds.add(n.supersedes_id); });
  const noteById = {};
  notes.forEach((n) => { noteById[n.id] = n; });
  els.memoryList.innerHTML = "";
  els.memorySupersededNote.hidden = !supersededIds.size;
  if (!notes.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = (memorySearchText || memoryKindFilter !== "all")
      ? "По этому запросу ничего не найдено."
      : "Память пуста. Скажите «запомни …» в диалоге или запишите форму ниже.";
    els.memoryList.appendChild(p);
    return;
  }
  notes.forEach((n) => {
    const isSuperseded = supersededIds.has(n.id);
    const row = document.createElement("div");
    row.className = "memory-item" + (isSuperseded ? " is-superseded" : "");
    const main = document.createElement("div");
    main.className = "memory-main";
    const textEl = document.createElement("div");
    textEl.className = "memory-text";
    textEl.textContent = n.text;
    const meta = document.createElement("div");
    meta.className = "memory-kind";
    meta.textContent =
      (MEMORY_KIND_LABELS[n.kind] || n.kind) + " · " +
      (MEMORY_SOURCE_LABELS[n.source] || n.source || "вручную") + " · " +
      fmtDateTime(n.updated_at || n.created_at) +
      (isSuperseded ? " · заменено более поздней записью" : "");
    main.append(textEl, meta);
    if (isSuperseded) {
      const chain = [n];
      const seen = new Set([n.id]);
      let cur = n;
      while (cur && cur.supersedes_id && !seen.has(cur.supersedes_id)) {
        const prev = noteById[cur.supersedes_id];
        if (!prev) break;
        chain.unshift(prev);
        seen.add(prev.id);
        cur = prev;
      }
      if (chain.length > 1) {
        const ol = document.createElement("ol");
        ol.className = "memory-chain";
        chain.forEach((c) => {
          const li = document.createElement("li");
          li.textContent = "«" + c.text + "» (" + fmtDateTime(c.created_at) + ")";
          ol.appendChild(li);
        });
        main.appendChild(ol);
      }
    }
    const actions = document.createElement("div");
    actions.className = "memory-actions";
    if (!isSuperseded) {
      const fix = document.createElement("button");
      fix.type = "button";
      fix.className = "btn btn-ghost btn-sm";
      fix.textContent = "Исправить";
      fix.addEventListener("click", () => {
        memoryEditingId = n.id;
        els.memoryKind.value = n.kind || "fact";
        els.memoryText.value = n.text || "";
        els.memoryCancelEditBtn.hidden = false;
        els.memoryStatus.textContent =
          "Исправление: старая запись останется в истории (зачёркнута), новая станет актуальной.";
        els.memoryText.focus();
      });
      actions.appendChild(fix);
    }
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn btn-ghost btn-sm";
    del.textContent = "Удалить";
    del.addEventListener("click", () => {
      if (wsOpen()) ws.send(JSON.stringify({ type: "memory-delete", id: n.id }));
    });
    actions.appendChild(del);
    row.append(main, actions);
    els.memoryList.appendChild(row);
  });
}


// --- S09 напоминания, будильник, таймер (F03) --------------------------------
const REMINDER_KIND_LABELS = {
  reminder: "Напоминание", alarm: "Будильник", timer: "Таймер",
};
const REMINDER_REPEAT_LABELS = {
  none: "один раз", daily: "каждый день", weekly: "каждую неделю",
};

function fmtRelative(ts) {
  if (!ts) return "";
  const diff = Math.round(ts - Date.now() / 1000);
  const abs = Math.abs(diff);
  if (abs < 60) return diff >= 0 ? "меньше минуты" : "только что";
  if (abs < 3600) {
    const m = Math.round(abs / 60);
    return diff >= 0 ? "через " + m + " мин" : m + " мин назад";
  }
  if (abs < 86400) {
    const h = Math.round(abs / 3600);
    return diff >= 0 ? "через " + h + " ч" : h + " ч назад";
  }
  const d = Math.round(abs / 86400);
  return diff >= 0 ? "через " + d + " дн" : d + " дн назад";
}

function localInputToEpoch(value) {
  if (!value) return 0;
  const t = new Date(value).getTime();
  return isFinite(t) ? t / 1000 : 0;
}

function defaultReminderWhen() {
  const d = new Date(Date.now() + 3600 * 1000);
  d.setSeconds(0, 0);
  els.reminderWhen.value =
    isoDay(d) + "T" + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
}

function syncReminderKind() {
  const isTimer = els.reminderKind.value === "timer";
  $("#reminderWhenRow").hidden = isTimer;
  $("#reminderMinutesRow").hidden = !isTimer;
}

function renderReminderList(container, items, fired) {
  container.innerHTML = "";
  if (!items.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = fired
      ? "Пока ничего не сработало."
      : "Напоминаний пока нет. Добавьте ниже или скажите в диалоге «напомни …».";
    container.appendChild(p);
    return;
  }
  items.forEach((r) => {
    const row = document.createElement("div");
    row.className = "reminder-item" + (fired ? " is-fired" : "");
    const main = document.createElement("div");
    main.className = "reminder-main";
    const textEl = document.createElement("div");
    textEl.className = "reminder-text";
    textEl.textContent = r.text;
    const meta = document.createElement("div");
    meta.className = "reminder-meta";
    meta.textContent =
      (REMINDER_KIND_LABELS[r.kind] || r.kind) + " · " +
      (REMINDER_REPEAT_LABELS[r.repeat] || r.repeat) +
      (r.source === "voice" ? " · голосом" : r.source === "chat" ? " · из чата" : "");
    const when = document.createElement("div");
    when.className = "reminder-when";
    when.textContent = fired
      ? "Сработало " + fmtDateTime(r.fired_at)
      : fmtDateTime(r.fire_at) + " · " + fmtRelative(r.fire_at);
    main.append(textEl, meta, when);
    const actions = document.createElement("div");
    actions.className = "reminder-actions";
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn btn-ghost btn-sm";
    del.textContent = "Удалить";
    del.addEventListener("click", () => {
      if (wsOpen()) ws.send(JSON.stringify({ type: "reminder-delete", id: r.id }));
    });
    actions.appendChild(del);
    row.append(main, actions);
    container.appendChild(row);
  });
}

function renderReminders(data) {
  if (!data) return;
  reminderData = data;
  const counts = data.counts || {};
  els.reminderCounts.textContent =
    "Активных: " + (counts.upcoming || 0) + " · сработало: " + (counts.fired || 0) +
    " · всего: " + (counts.total || 0);
  renderReminderList(els.reminderList, data.reminders || [], false);
  renderReminderList(els.reminderFiredList, data.fired || [], true);
}


function renderPlanner(data) {
  if (!data) return;
  plannerData = data;
  const today = data.today || isoDay(new Date());
  if (calYear == null) {
    const t = new Date(today + "T00:00:00");
    calYear = isNaN(t) ? new Date().getFullYear() : t.getFullYear();
    calMonth = isNaN(t) ? new Date().getMonth() + 1 : t.getMonth() + 1;
    selectedDay = today;
  }
  if (data.month && data.month.year) {
    calYear = data.month.year;
    calMonth = data.month.month;
  }
  renderCalendar();
  renderDayList();
  renderMoney();
  renderPending();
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
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("is-active", b === btn));
  }
});

els.fab.addEventListener("click", () => {
  showView("chat", "Диалог с Бастет");
  els.composerInput.focus();
});

const firstStepsBtn = $("#firstStepsBtn");
if (firstStepsBtn) {
  firstStepsBtn.addEventListener("click", () => {
    els.stubTitle.textContent = "Первые шаги";
    showView("stub", "Первые шаги");
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("is-active"));
  });
}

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
  recognition.lang = browserVoiceSettings.lang || "ru-RU";
  recognition.interimResults = !!browserVoiceSettings.interim;
  recognition.maxAlternatives = 1;
  recognition.onstart = () => {
    listening = true;
    els.micBtn.classList.add("is-listening");
    els.micBtn.setAttribute("aria-pressed", "true");
    setWidgetState("listening");
    setMicStatus("Слушаю… скажите фразу.");
  };
  recognition.onresult = (ev) => {
    let finalText = "";
    let interimText = "";
    const showInterim = !!browserVoiceSettings.interim;
    for (let i = 0; i < ev.results.length; i++) {
      const r = ev.results[i];
      const t = (r && r[0] && r[0].transcript || "").trim();
      if (!t) continue;
      if (r.isFinal) finalText = (finalText ? finalText + " " : "") + t;
      else interimText = (interimText ? interimText + " " : "") + t;
    }
    if (!finalText && interimText) {
      if (showInterim) {
        setMicStatus("Слышу промежуточно: «" + interimText + "»…");
        els.composerInput.value = interimText;
      } else {
        setMicStatus("Слышу: «" + interimText + "»…");
      }
      return; // wait for a final result (or onend)
    }
    stopListening();
    if (finalText) {
      els.composerInput.value = finalText.split(" ").slice(0, 60).join(" ");
      setMicStatus("Услышал: «" + finalText + "»");
      if (browserVoiceSettings.autoSend && wsOpen()) {
        ws.send(JSON.stringify({ type: "heard", text: finalText }));
        els.composerInput.value = "";
      }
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

if (els.bvForm) {
  ["bvRate", "bvPitch", "bvVolume"].forEach((id) => {
    els[id].addEventListener("input", () => {
      els.bvRateVal.textContent = Number(els.bvRate.value).toFixed(1);
      els.bvPitchVal.textContent = Number(els.bvPitch.value).toFixed(1);
      els.bvVolumeVal.textContent = Number(els.bvVolume.value).toFixed(1);
    });
  });
  els.bvForm.addEventListener("submit", (e) => {
    e.preventDefault();
    browserVoiceSettings = {
      lang: els.bvLang.value || "ru-RU",
      voiceName: els.bvVoice.value || "",
      rate: Number(els.bvRate.value) || 1,
      pitch: Number(els.bvPitch.value),
      volume: Number(els.bvVolume.value),
      interim: !!els.bvInterim.checked,
      autoSend: !!els.bvAutoSend.checked,
    };
    if (!Number.isFinite(browserVoiceSettings.pitch)) browserVoiceSettings.pitch = 1;
    if (!Number.isFinite(browserVoiceSettings.volume)) browserVoiceSettings.volume = 1;
    saveBrowserVoiceSettings();
    els.bvStatus.textContent = "Сохранено на этом устройстве. Применится к диалогу и тесту ниже.";
  });
  els.bvTestBtn.addEventListener("click", () => {
    const phrase = (els.bvPhrase.value || "").trim() || "Bastet на связи. Проверка голоса.";
    speak(phrase);
    els.bvStatus.textContent = "Прочитал: «" + phrase + "»";
  });
  applyBrowserVoiceFormValues();
  if ("speechSynthesis" in window) {
    window.speechSynthesis.onvoiceschanged = fillBrowserVoices;
  }
}

els.probeBtn.addEventListener("click", () => {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "probe" }));
});

// --- S05 planner handlers ---
function localToEpoch(dayStr, timeStr) {
  const d = new Date(dayStr + "T" + (timeStr || "00:00") + ":00");
  return isNaN(d) ? null : d.getTime() / 1000;
}

els.calPrevBtn.addEventListener("click", () => {
  const s = shiftMonth(calYear, calMonth, -1);
  calYear = s.year; calMonth = s.month;
  requestPlanner();
});
els.calNextBtn.addEventListener("click", () => {
  const s = shiftMonth(calYear, calMonth, 1);
  calYear = s.year; calMonth = s.month;
  requestPlanner();
});
els.calTodayBtn.addEventListener("click", () => {
  const t = new Date();
  calYear = t.getFullYear(); calMonth = t.getMonth() + 1;
  selectedDay = isoDay(t);
  requestPlanner();
});

document.querySelectorAll("[data-period]").forEach((btn) => {
  btn.addEventListener("click", () => {
    moneyPeriod = btn.dataset.period;
    document.querySelectorAll("[data-period]").forEach((b) => {
      const on = b === btn;
      b.classList.toggle("is-active", on);
      b.classList.toggle("btn-primary", on);
      b.classList.toggle("btn-ghost", !on);
    });
    requestPlanner();
  });
});

els.eventForm.addEventListener("submit", (e) => {
  e.preventDefault();
  els.eventError.hidden = true;
  const title = els.evTitle.value.trim();
  const day = els.evDate.value || selectedDay || isoDay(new Date());
  const startStr = els.evStart.value || "10:00";
  const endStr = els.evEnd.value || "";
  const start = localToEpoch(day, startStr);
  const end = endStr ? localToEpoch(day, endStr) : null;
  if (!title) { els.eventError.textContent = "Укажите название события."; els.eventError.hidden = false; return; }
  if (start == null) { els.eventError.textContent = "Укажите день и время начала."; els.eventError.hidden = false; return; }
  if (end != null && end <= start) { els.eventError.textContent = "Окончание должно быть позже начала (или оставьте пустым)."; els.eventError.hidden = false; return; }
  const ev = {
    title,
    start_at: start,
    end_at: end,
    date_only: endStr ? null : day,
    reminder_min: Math.max(0, parseInt(els.evReminder.value || "15", 10) || 0),
    source: "manual",
  };
  if (!wsOpen()) { els.eventStatus.textContent = "Нет связи с ядром."; return; }
  ws.send(JSON.stringify({ type: "event-add", event: ev }));
  els.eventStatus.textContent = "Отправлено ядру…";
});

els.moneyForm.addEventListener("submit", (e) => {
  e.preventDefault();
  els.moneyError.hidden = true;
  const amount = els.moneyAmount.value.trim();
  if (!amount) { els.moneyError.textContent = "Укажите сумму."; els.moneyError.hidden = false; return; }
  const rec = {
    kind: els.moneyKind.value,
    currency: (els.moneyCurrency && els.moneyCurrency.value) || "USD",
    amount,
    category: els.moneyCategory.value,
    note: els.moneyNote.value.trim(),
  };
  if (!wsOpen()) { els.moneyStatus.textContent = "Нет связи с ядром."; return; }
  ws.send(JSON.stringify({ type: "money-add", record: rec }));
  els.moneyStatus.textContent = "Отправлено ядру…";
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
      // Planner first: a failure in voice/provider rendering must not
      // leave the calendar empty (hello is one message).
      if (data.planner) {
        renderPlanner(data.planner);
        if (data.memory) renderMemory(data.memory);
        if (!els.evDate.value) els.evDate.value = data.planner.today || isoDay(new Date());
      }
      renderProviders(data.providers || []);
      if (data.brain_presets) fillByokPresets(data.brain_presets);
      if (data.voice) renderVoiceProviders(data.voice);
      updateSpeakUI();
      setWidgetState(data.state || "idle");
      if (!(data.history || []).length) {
        addMessage({ role: "assistant", text: "Здравствуйте! Напишите сообщение или нажмите микрофон и скажите фразу — отвечу от имени выбранного мозга. Источник можно сменить в разделе «Мозг», голос и слух — в «Настройки» → «Слух» и «Голос»." });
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
    case "planner":
      renderPlanner(data);
      els.eventStatus.textContent = "";
      els.moneyStatus.textContent = "";
      break;
    case "planner-pending":
      if (plannerData) {
        plannerData.pending = plannerData.pending || [];
        if (data.pending) plannerData.pending.push(data.pending);
        renderPending();
      }
      els.eventStatus.textContent = "Событие пересекается с существующим — нужно подтверждение ниже.";
      break;
    case "event-ok":
      if (data.pending) {
        if (plannerData) {
          plannerData.pending = plannerData.pending || [];
          plannerData.pending.push(data.pending);
          renderPending();
        }
        els.eventStatus.textContent = "Нужно подтверждение: нажмите «Да, записать» или «Нет».";
      }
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
    case "memory":
      renderMemory(data);
      if (memoryEditingId) {
        memoryEditingId = null;
        els.memoryText.value = "";
        els.memoryCancelEditBtn.hidden = true;
        els.memoryStatus.textContent = "Записано. Старая версия — в истории.";
      }
      els.soulStatus.textContent = "";
      break;
    case "reminders":
      renderReminders(data);
      els.reminderStatus.textContent = "";
      break;
    case "reminder-fired": {
      renderReminders(data);
      const fired = (data.reminder && data.reminder.text) || "";
      els.reminderStatus.textContent = fired ? "Сработало: " + fired : "Сработало напоминание";
      setWidgetState("speaking");
      speak("Сработало напоминание: " + fired);
      setTimeout(() => setWidgetState("idle"), 1200);
      break;
    }
    case "error":
      setWidgetState("error");
      addError(data.text);
      els.eventError.textContent = data.text || "";
      els.eventError.hidden = !data.text;
      els.moneyError.textContent = data.text || "";
      els.moneyError.hidden = !data.text;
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

// --- S10 memory handlers ---
document.querySelectorAll("[data-memory-kind]").forEach((btn) => {
  btn.addEventListener("click", () => {
    memoryKindFilter = btn.dataset.memoryKind;
    document.querySelectorAll("[data-memory-kind]").forEach((b) => {
      const on = b === btn;
      b.classList.toggle("is-active", on);
      b.classList.toggle("btn-primary", on);
      b.classList.toggle("btn-ghost", !on);
    });
    requestMemory();
  });
});

els.memorySearch.addEventListener("input", () => {
  memorySearchText = els.memorySearch.value.trim();
  requestMemory();
});

els.memoryForm.addEventListener("submit", (e) => {
  e.preventDefault();
  els.memoryError.hidden = true;
  const text = els.memoryText.value.trim();
  if (!text) {
    els.memoryError.textContent = "Напишите, что запомнить.";
    els.memoryError.hidden = false;
    return;
  }
  if (!wsOpen()) { els.memoryStatus.textContent = "Нет связи с ядром."; return; }
  const note = {
    text,
    kind: els.memoryKind.value || "fact",
    source: "manual",
  };
  if (memoryEditingId) note.supersedes_id = memoryEditingId;
  ws.send(JSON.stringify({ type: "memory-add", note }));
  els.memoryStatus.textContent = "Отправлено ядру…";
});

els.memoryCancelEditBtn.addEventListener("click", () => {
  memoryEditingId = null;
  els.memoryText.value = "";
  els.memoryCancelEditBtn.hidden = true;
  els.memoryStatus.textContent = "Исправление отменено.";
});

els.soulForm.addEventListener("submit", (e) => {
  e.preventDefault();
  els.soulError.hidden = true;
  if (!wsOpen()) { els.soulStatus.textContent = "Нет связи с ядром."; return; }
  ws.send(JSON.stringify({
    type: "memory-soul",
    soul: {
      soul: els.soulText.value.trim(),
      constitution: els.constitutionText.value.trim(),
    },
  }));
  els.soulStatus.textContent = "Отправлено ядру…";
});

// --- S09 reminder handlers ---
els.reminderKind.addEventListener("change", syncReminderKind);
syncReminderKind();

els.reminderForm.addEventListener("submit", (e) => {
  e.preventDefault();
  els.reminderError.hidden = true;
  const text = els.reminderText.value.trim();
  if (!text) {
    els.reminderError.textContent = "Напишите, что напомнить.";
    els.reminderError.hidden = false;
    return;
  }
  const kind = els.reminderKind.value || "reminder";
  let fireAt = 0;
  if (kind === "timer") {
    const minutes = parseFloat(els.reminderMinutes.value);
    if (!isFinite(minutes) || minutes <= 0) {
      els.reminderError.textContent = "Укажите, через сколько минут сработает таймер.";
      els.reminderError.hidden = false;
      return;
    }
    fireAt = Date.now() / 1000 + minutes * 60;
  } else {
    fireAt = localInputToEpoch(els.reminderWhen.value);
    if (!fireAt) {
      els.reminderError.textContent = "Укажите дату и время срабатывания.";
      els.reminderError.hidden = false;
      return;
    }
  }
  if (!wsOpen()) { els.reminderStatus.textContent = "Нет связи с ядром."; return; }
  ws.send(JSON.stringify({
    type: "reminder-add",
    reminder: {
      text: text,
      kind: kind,
      fire_at: fireAt,
      repeat: els.reminderRepeat.value || "none",
      source: "manual",
    },
  }));
  els.reminderStatus.textContent = "Отправлено ядру…";
});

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
  if (["chat", "brain", "voice", "planner", "finance-personal", "memory", "reminders"].includes(hashView)) {
    const titles = { brain: "Мозг", voice: "Слух", planner: "Календарь", "finance-personal": "Личные", memory: "Память и душа", reminders: "Напоминания" };
    showView(hashView, titles[hashView] || "Диалог с Бастет");
  }
  els.evDate.value = isoDay(new Date());
  selectedDay = isoDay(new Date());
  defaultReminderWhen();
  connect();
})();

