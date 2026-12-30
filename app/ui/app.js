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
  wakeToggle: $("#wakeToggle"),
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
  toolsList: $("#toolsList"),
  toolsCount: $("#toolsCount"),
  toolConfirmCard: $("#toolConfirmCard"),
  toolConfirmText: $("#toolConfirmText"),
  toolConfirmYes: $("#toolConfirmYes"),
  toolConfirmNo: $("#toolConfirmNo"),
  weatherForm: $("#weatherForm"),
  weatherCity: $("#weatherCity"),
  weatherStatus: $("#weatherStatus"),
  weatherGeoBtn: $("#weatherGeoBtn"),
  weatherNowCard: $("#weatherNowCard"),
  weatherNowTemp: $("#weatherNowTemp"),
  weatherNowCity: $("#weatherNowCity"),
  weatherNowDesc: $("#weatherNowDesc"),
  weatherNowMeta: $("#weatherNowMeta"),
  weatherHourly: $("#weatherHourly"),
  weatherDays: $("#weatherDays"),
  weatherWatchList: $("#weatherWatchList"),
  weatherWatchForm: $("#weatherWatchForm"),
  weatherWatchCity: $("#weatherWatchCity"),
  weatherWatchCountry: $("#weatherWatchCountry"),
  piperCatalog: $("#piperCatalog"),
  voskCatalog: $("#voskCatalog"),
  offlineEarsBtn: $("#offlineEarsBtn"),
  offlineEarsStatus: $("#offlineEarsStatus"),
  themeToggle: $("#themeToggle"),
  earsGrid: $("#earsGrid"),
  voiceGrid: $("#voiceGrid"),
  earsConfigCard: $("#earsConfigCard"),
  earsConfigForm: $("#earsConfigForm"),
  voiceConfigCard: $("#voiceConfigCard"),
  voiceConfigForm: $("#voiceConfigForm"),
  probeVoiceBtn: $("#probeVoiceBtn"),
  previewVoiceBtn: $("#previewVoiceBtn"),
  piperDirInput: $("#cfgPiperDir"),
  piperVoiceSelectEl: $("#cfgPiperVoice"),
  voiceConfigError: $("#voiceConfigError"),
  voiceConfigOk: $("#voiceConfigOk"),
  voiceTestMicBtn: $("#voiceTestMicBtn"),
  voiceTestSpeakBtn: $("#voiceTestSpeakBtn"),
  voiceTestStatus: $("#voiceTestStatus"),
  earsTestMicBtn: $("#earsTestMicBtn"),
  earsTestSpeakBtn: $("#earsTestSpeakBtn"),
  earsTestStatus: $("#earsTestStatus"),
  piperVoiceSelect: $("#cfgPiperVoice"),
  piperVoiceNote: $("#cfgPiperVoiceNote"),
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
  alarmBanner: $("#alarmBanner"),
  alarmBannerText: $("#alarmBannerText"),
  alarmStopBtn: $("#alarmStopBtn"),

  // --- F08 tasks ---
  newTaskBtn: $("#newTaskBtn"),
  newTaskModal: $("#newTaskModal"),
  newTaskForm: $("#newTaskForm"),
  newTaskGoal: $("#newTaskGoal"),
  newTaskProject: $("#newTaskProject"),
  newTaskCancel: $("#newTaskCancel"),
  newTaskError: $("#newTaskError"),
  ideasGrid: $("#ideasGrid"),
  taskList: $("#taskList"),
  taskCounts: $("#taskCounts"),
  taskDetail: $("#taskDetail"),
  taskDetailTitle: $("#taskDetailTitle"),
  taskStatusBadge: $("#taskStatusBadge"),
  taskStopBtn: $("#taskStopBtn"),
  taskConfirmCard: $("#taskConfirmCard"),
  taskConfirmText: $("#taskConfirmText"),
  taskConfirmYes: $("#taskConfirmYes"),
  taskConfirmNo: $("#taskConfirmNo"),
  taskSettingsBtn: $("#taskSettingsBtn"),
  taskCloseBtn: $("#taskCloseBtn"),
  taskTabs: $("#taskTabs"),
  taskPlanPanel: $("#taskPlanPanel"),
  taskJournalPanel: $("#taskJournalPanel"),
  taskResultsPanel: $("#taskResultsPanel"),
  taskSettingsModal: $("#taskSettingsModal"),
  taskSettingsForm: $("#taskSettingsForm"),
  taskModel: $("#taskModel"),
  taskCheckerModel: $("#taskCheckerModel"),
  taskMaxSteps: $("#taskMaxSteps"),
  taskMaxBreaks: $("#taskMaxBreaks"),
  taskMaxHelpers: $("#taskMaxHelpers"),
  taskBudget: $("#taskBudget"),
  taskStepsPerHelper: $("#taskStepsPerHelper"),
  taskAutoExecute: $("#taskAutoExecute"),
  taskSelfCheck: $("#taskSelfCheck"),
  taskLearn: $("#taskLearn"),
  taskSettingsCancel: $("#taskSettingsCancel"),
  taskSettingsError: $("#taskSettingsError"),
  tasksGuideLink: $("#tasksGuideLink"),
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
  dialogue: "Диалог — слушаю следующий вопрос…",
  error: "Что-то пошло не так",
};

// Статусы больших задач — те же слова, что и в ядре (core/tasks.py).
const TASK_STATUS_LABELS = {
  pending: "в очереди",
  planning: "составляю план",
  in_progress: "выполняю",
  waiting_confirmation: "жду подтверждения",
  completed: "готово",
  failed: "ошибка",
  stopped: "остановлена",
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
let currentSearxngUrl = ""; // URL экземпляра SearXNG для поиска в интернете
let byokSavedUrl = "";
let byokSavedModel = "";
let voiceState = null; // {ears:[], voices:[], active_ears, active_voice}
let piperVoiceModels = []; // available Piper .onnx voice names from configured dir
let speakEnabled = true;
let listening = false;
let recognition = null;
let speakingNow = false;
// Диалоговое окно после ответа: можно задать следующий вопрос без имени Kora.
let dialogueMode = false;
let dialogueClientTimer = null;        // клиентский таймер возврата к «жду имя»
const DIALOG_CLIENT_TIMEOUT_MS = 60000; // имя нужно снова только через минуту тишины
let currentAudio = null;               // текущий <audio> элемент серверного аудио (Piper)
let bargeInRecognition = null;         // распознавание речи во время ответа (авто-перебивание)

function startBargeInListener() {
  if (bargeInRecognition || !speakingNow) return;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return;
  bargeInRecognition = new SR();
  bargeInRecognition.lang = browserVoiceSettings.lang || "ru-RU";
  bargeInRecognition.interimResults = true;
  bargeInRecognition.continuous = true;
  bargeInRecognition.maxAlternatives = 1;
  bargeInRecognition.onresult = (ev) => {
    let text = "";
    for (let i = 0; i < ev.results.length; i++) {
      const t = (ev.results[i] && ev.results[i][0] && ev.results[i][0].transcript || "").trim();
      if (t) text = (text ? text + " " : "") + t;
    }
    if (text && text.length >= 2) {
      stopBargeInListener();
      bargeIn();
      setTimeout(() => startListening(), 400);
    }
  };
  bargeInRecognition.onend = () => {
    bargeInRecognition = null;
    if (speakingNow) setTimeout(startBargeInListener, 200);
  };
  try { bargeInRecognition.start(); } catch (_) { bargeInRecognition = null; }
}

function stopBargeInListener() {
  if (bargeInRecognition) {
    try { bargeInRecognition.stop(); } catch (_) {}
    bargeInRecognition = null;
  }
}

function stopDialogueClientTimer() {
  if (dialogueClientTimer) {
    clearTimeout(dialogueClientTimer);
    dialogueClientTimer = null;
  }
}

function startDialogueClientTimer() {
  stopDialogueClientTimer();
  dialogueClientTimer = setTimeout(() => {
    dialogueClientTimer = null;
    dialogueMode = false;
    resumeWakeAfterSpeech();
  }, DIALOG_CLIENT_TIMEOUT_MS);
}

// Устойчивость распознавания команды: epoch отсекает обработчики мёртвых
// экземпляров, повторы тихо перезапускают «секундно умершее» распознавание.
let listenEpoch = 0;
let listenRetries = 0;
let listenStartTs = 0;

// Офлайн-слух (Vosk): микрофон → AudioWorklet → бинарные кадры WS → ядро.
let offlineEars = null;    // {ctx, node, src, stream}
let offlineActive = false;
let offlineInfo = null;    // снимок ядра: {available, error, model}

// --- LAN-режим: код доступа для телефона --------------------------------
// Код приходит в ссылке (?token=...), хранится в sessionStorage и
// добавляется к WebSocket и к REST-запросам. На самом компьютере
// (127.0.0.1) код не нужен — запрос уходит без него.
const ACCESS_TOKEN_KEY = "bastet-access-token";

function accessToken() {
  try {
    const fromUrl = new URLSearchParams(location.search).get("token");
    if (fromUrl) {
      sessionStorage.setItem(ACCESS_TOKEN_KEY, fromUrl);
      return fromUrl;
    }
    return sessionStorage.getItem(ACCESS_TOKEN_KEY) || "";
  } catch (_) {
    return "";
  }
}

function withToken(path) {
  const token = accessToken();
  if (!token) return path;
  return path + (path.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(token);
}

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

// --- F08 tasks state ---
let taskData = null; // current task from core
let taskList = []; // last tasks snapshot
const taskCache = {}; // freshest snapshot per task id
let taskSettings = {
  model: "same-as-chat",
  checkerModel: "same-as-task",
  maxSteps: 80,
  maxBreaks: 15,
  maxHelpers: 4,
  budget: "byok-paid",
  stepsPerHelper: 60,
  autoExecute: false,
  selfCheck: true,
  learn: false,
};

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

// Чистит markdown и служебные знаки, чтобы браузерный голос не читал
// «звёздочки», «косые черты» и решётки (зеркало серверной _clean_for_speech).
function cleanForSpeech(text) {
  let t = String(text || "");
  t = t.replace(/```[\s\S]*?```/g, " … ");
  t = t.replace(/`([^`]*)`/g, "$1");
  t = t.replace(/\*\*([^*]*)\*\*/g, "$1");
  t = t.replace(/\*([^*]*)\*/g, "$1");
  t = t.replace(/_{1,3}([^_]*)_{1,3}/g, "$1");
  t = t.replace(/^#{1,6}\s*/gm, "");
  t = t.replace(/^\s*[-•]\s*/gm, "");
  t = t.replace(/\[([^\]]*)\]\([^)]*\)/g, "$1");
  t = t.split("|").join(" ");
  t = t.split("/").join(" ");
  t = t.replace(/\s*—\s*/g, ", ");
  t = t.replace(/[ \t]{2,}/g, " ");
  return t.trim();
}

function speak(text) {
  if (!speakEnabled || !text) return;
  if (!("speechSynthesis" in window)) return;
  const activeProvider = voiceState && voiceState.active_voice;
  if (activeProvider === "none") return;
  // The server decides who speaks via the reply "speak" flag: speak=false when
  // server-side audio (Piper/pyttsx3) is on the way, speak=true for the browser
  // voice OR as a fallback when server synthesis is unavailable. So here we
  // simply run the browser synthesizer when asked to.
  window.speechSynthesis.cancel();
  const clean = cleanForSpeech(text).slice(0, 600);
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
  utter.onstart = () => { speakingNow = true; updateSpeakUI(); pauseWakeForSpeech(); startBargeInListener(); };
  utter.onend = utter.onerror = () => {
    stopBargeInListener();
    speakingNow = false;
    updateSpeakUI();
    sendDialogOpen();
    // Диалог: после ответа автоматически слушаем следующий вопрос без имени.
    if (dialogueMode && !offlineActive) {
      stopDialogueClientTimer();
      startDialogueClientTimer();
      setTimeout(() => startListening(), 600);
      return; // в диалоге не переключаемся на «жду имя» — ждём вопрос в окне
    }
    resumeWakeAfterSpeech();
  };
  window.speechSynthesis.speak(utter);
}

function stopSpeaking() {
  stopBargeInListener();
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  if (currentAudio) {
    try { currentAudio.pause(); currentAudio.currentTime = 0; currentAudio.src = ""; } catch (_) {}
    currentAudio = null;
  }
  speakingNow = false;
  dialogueMode = false;
  stopDialogueClientTimer();
  resumeWakeAfterSpeech();
  updateSpeakUI();
}

function bargeIn() {
  stopSpeaking();
  if (wsOpen()) ws.send(JSON.stringify({ type: "interrupted" }));
  setWidgetState("idle");
}

// --- Wake-word: «Kora всегда на слуху» (браузерный Web Speech) -------------
// Отдельный фоновый слушатель ждёт имя; услышав его, Kora просыпается
// (тихий сигнал), принимает команду (она может быть в той же фразе, что и
// имя) и снова засыпает в ожидание имени. Пока Kora говорит сама, слушатель
// на паузе — чтобы не просыпаться от собственного голоса.
const KORA_WAKE_KEY = "kora-wake";
const WAKE_WORDS = ["kora", "кора"];
let wakeEnabled = false;
let wakeListening = false;
let wakePaused = false;
let wakeRecognition = null;
// Имя услышано: идёт фаза команды — фоновый слушатель не перезапускаем,
// пока движок распознавания полностью не отпустит микрофон (иначе Chrome
// роняет новый экземпляр с «aborted» и режим гаснет через полсекунды).
let wakeHandoff = false;
// Устойчивость фонового слушателя:
let wakeRestartTimer = null;   // один перезапуск за раз (гонка = два экземпляра)
let wakeRestartDelay = 500;    // мс; растёт, если экземпляр живёт меньше секунды
let wakeLastStart = 0;         // когда стартовал текущий экземпляр
let wakeCarry = { text: "", ts: 0 }; // хвост фразы: имя может прозвучать на стыке перезапусков

function loadWakeSettings() {
  try {
    const raw = localStorage.getItem(KORA_WAKE_KEY);
    if (raw) return Boolean((JSON.parse(raw) || {}).enabled);
  } catch (_) {}
  return false;
}

function saveWakeSettings() {
  try {
    localStorage.setItem(KORA_WAKE_KEY, JSON.stringify({ enabled: wakeEnabled }));
  } catch (_) {}
}

function wakeBeep() {
  // Короткий сигнал «слушаю»: один мягкий тон, без голоса — чтобы не
  // разбудить саму себя.
  try {
    const ctx = getAlarmCtx();
    if (!ctx) return;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    const t = ctx.currentTime;
    osc.type = "sine";
    osc.frequency.setValueAtTime(988, t);
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(0.12, t + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.18);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(t);
    osc.stop(t + 0.2);
  } catch (_) {}
}

function setWakeUi() {
  if (!els.wakeToggle) return;
  els.wakeToggle.textContent = wakeEnabled ? "Имя: вкл" : "Имя: выкл";
  els.wakeToggle.classList.toggle("is-active", wakeEnabled);
}

// Нечёткое ловление имени: ASR пишет «Kora» по-разному («кора», «кара»,
// «kora», «k0ra»…). Точное совпадение + мягкий regex,
// чтобы имя не терялось из-за одной буквы.
function wakeMatch(low) {
  for (const w of WAKE_WORDS) {
    const idx = low.indexOf(w);
    if (idx >= 0) return { idx: idx, end: idx + w.length };
  }
  const ru = low.match(/к[оа][рр][аа]/);
  if (ru) return { idx: ru.index, end: ru.index + ru[0].length };
  const en = low.match(/k[o0q]r[ae]/);
  if (en) return { idx: en.index, end: en.index + en[0].length };
  return null;
}

function scheduleWakeRestart() {
  // Один перезапуск за раз: два таймера = два экземпляра распознавания,
  // а Chrome убивает второй — отсюда «секундное включение и выключение».
  if (wakeRestartTimer) clearTimeout(wakeRestartTimer);
  wakeRestartTimer = setTimeout(() => {
    wakeRestartTimer = null;
    if (wakeEnabled && !wakePaused && !speakingNow && !listening
        && !wakeHandoff) {
      startWakeListener();
    }
  }, wakeRestartDelay);
}

function startWakeListener() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR || wakeListening) return;
  // wakeListening ставим СИНХРОННУЮ до start(): иначе второй вызов до
  // onstart создаст второй экземпляр (гонка).
  wakeListening = true;
  wakeLastStart = Date.now();
  wakeRecognition = new SR();
  wakeRecognition.lang = browserVoiceSettings.lang || "ru-RU";
  wakeRecognition.interimResults = true;
  wakeRecognition.continuous = true;
  wakeRecognition.maxAlternatives = 1;
  wakeRecognition.onstart = () => {
    if (!listening) setMicStatus("Жду имя «Kora»…");
  };
  wakeRecognition.onresult = (ev) => {
    let text = "";
    for (let i = 0; i < ev.results.length; i++) {
      const t = (ev.results[i] && ev.results[i][0]
        && ev.results[i][0].transcript || "").trim();
      if (t) text = (text ? text + " " : "") + t;
    }
    // Имя могло прозвучать на стыке перезапусков — сканируем вместе с
    // хвостом предыдущей фразы (если он свежий, младше 2.5 с).
    const carryFresh = wakeCarry.text && (Date.now() - wakeCarry.ts) < 2500;
    const scan = carryFresh ? wakeCarry.text + " " + text : text;
    wakeCarry = { text: text.slice(-80), ts: Date.now() };
    const low = scan.toLowerCase();
    const m = wakeMatch(low);
    if (m) {
      const after = scan.slice(m.end).replace(/^[\s,!.:;–—-]+/, "").trim();
      onWakeDetected(after);
    }
  };
  wakeRecognition.onerror = (ev) => {
    const fatal = ["not-allowed", "service-not-allowed", "audio-capture"];
    if (fatal.indexOf(ev.error) >= 0) {
      wakeEnabled = false;
      saveWakeSettings();
      setWakeUi();
      stopWakeListener();
      setMicStatus(ev.error === "audio-capture"
        ? "Микрофон не найден — ожидание имени выключено."
        : "Микрофон запрещён — ожидание имени выключено. Нажмите «Имя: вкл» снова.");
    }
    // no-speech/aborted/network: перезапустит onend (с бэкоффом).
  };
  wakeRecognition.onend = () => {
    wakeListening = false;
    wakeRecognition = null;
    // Chrome завершает распознавание после тишины даже в continuous-режиме.
    // Если экземпляр прожил меньше 1.5 с — сервис «капризничает», увеличиваем
    // паузу бэкоффом (до 2.5 с), чтобы не дёргать микрофон вхолостую.
    const lived = Date.now() - wakeLastStart;
    wakeRestartDelay = lived < 1500
      ? Math.min(2500, wakeRestartDelay * 2)
      : 500;
    scheduleWakeRestart();
  };
  try {
    wakeRecognition.start();
  } catch (_) {
    wakeListening = false;
    scheduleWakeRestart();
  }
}

function stopWakeListener() {
  wakeListening = false;
  if (wakeRestartTimer) {
    clearTimeout(wakeRestartTimer);
    wakeRestartTimer = null;
  }
  if (wakeRecognition) {
    try { wakeRecognition.stop(); } catch (_) {}
    wakeRecognition = null;
  }
}

function pauseWakeForSpeech() {
  if (wakeListening) {
    wakePaused = true;
    stopWakeListener();
  }
}

function resumeWakeAfterSpeech() {
  if (!wakeEnabled) return;
  wakePaused = false;
  wakeHandoff = false;
  if (!speakingNow && !listening) startWakeListener();
}

function onWakeDetected(afterText) {
  // Останавливаем фоновый слушатель и помечаем фазу команды: движок Chrome
  // освобождает микрофон не сразу, поэтому запуск следующего распознавания
  // откладываем — иначе новый экземпляр падает с «aborted» и режим гаснет.
  const old = wakeRecognition;
  wakeListening = false;
  wakeRecognition = null;
  if (old) {
    try { old.stop(); } catch (_) {}
  }
  // Имя уже обработано — чистим хвост фразы, иначе новое имя будет
  // «ловиться» из carry ещё несколько секунд подряд.
  wakeCarry = { text: "", ts: 0 };
  wakeHandoff = true;
  wakeBeep();
  setWidgetState("listening");
  if (afterText && afterText.length >= 2) {
    // Команда прозвучала в той же фразе, что и имя («Kora, запиши расход…»)
    // — отправляем сразу, не дожидаясь отдельной команды.
    setMicStatus("Имя услышала — отправляю команду…");
    if (wsOpen()) ws.send(JSON.stringify({ type: "heard", text: afterText }));
    // Запасной возврат к ожиданию имени, если озвучки не будет (голос выкл):
    // когда она начнётся, pauseWakeForSpeech снимет слушатель сама.
    setTimeout(() => {
      wakeHandoff = false;
      if (wakeEnabled && !wakePaused && !listening && !speakingNow) {
        startWakeListener();
      }
    }, 2500);
    return;
  }
  // Только имя: через 400 мс (движок отпустил микрофон) слушаем команду.
  setTimeout(() => {
    wakeHandoff = false;
    setMicStatus("Слушаю команду…");
    startListening();
  }, 400);
}

function toggleWake() {
  if (offlineActive) {
    setMicStatus("Офлайн-слух активен — wake-word работает через ядро. " +
      "Выключи офлайн-слух (кнопка в «Слухе»), если нужен браузерный.");
    return;
  }
  wakeEnabled = !wakeEnabled;
  saveWakeSettings();
  setWakeUi();
  if (wakeEnabled) {
    if (speakingNow) {
      wakePaused = true;
      setMicStatus("Буду ждать имя «Kora» после ответа.");
      return;
    }
    setMicStatus("Скажите «Kora» — я проснусь.");
    startWakeListener();
  } else {
    wakePaused = false;
    stopWakeListener();
    setMicStatus("");
  }
}

// --- Бесплатный звук будильника (Web Audio API: без файлов и лицензий) ---
// Цикл: 5 секунд сигнала → 2 секунды тишины → повтор, пока не нажмут «Выключить».
const alarmSound = { ctx: null, master: null, active: false, loopTimer: null };
const ALARM_BURST_SEC = 5;   // сколько секунд звучит сигнал
const ALARM_PAUSE_SEC = 2;   // пауза между циклами

function getAlarmCtx() {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!alarmSound.ctx) alarmSound.ctx = new Ctx();
  if (alarmSound.ctx.state === "suspended") alarmSound.ctx.resume();
  return alarmSound.ctx;
}

// Один рывок длительностью durationSec: два чередующихся тона (тревожная сирена).
function scheduleAlarmBurst(ctx, master, durationSec) {
  const pulse = 0.28;
  const startAt = ctx.currentTime + 0.03;
  const freqA = 880, freqB = 1175;
  let t = startAt;
  let i = 0;
  while (t < startAt + durationSec) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "square";
    osc.frequency.setValueAtTime(i % 2 === 0 ? freqA : freqB, t);
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
    gain.gain.setValueAtTime(0.25, Math.max(t + 0.02, t + pulse - 0.04));
    gain.gain.exponentialRampToValueAtTime(0.0001, t + pulse);
    osc.connect(gain);
    gain.connect(master);
    osc.start(t);
    osc.stop(t + pulse + 0.02);
    t += pulse;
    i++;
  }
}

function startAlarmLoop() {
  stopAlarmLoop();
  const ctx = getAlarmCtx();
  if (!ctx) return;
  alarmSound.active = true;
  // Отдельный master-gain на каждый запуск: остановка плавно глушит только его.
  alarmSound.master = ctx.createGain();
  alarmSound.master.gain.value = 1;
  alarmSound.master.connect(ctx.destination);
  const cycle = () => {
    if (!alarmSound.active) return;
    scheduleAlarmBurst(ctx, alarmSound.master, ALARM_BURST_SEC);
    alarmSound.loopTimer = setTimeout(cycle, (ALARM_BURST_SEC + ALARM_PAUSE_SEC) * 1000);
  };
  cycle();
}

function stopAlarmLoop() {
  alarmSound.active = false;
  if (alarmSound.loopTimer) { clearTimeout(alarmSound.loopTimer); alarmSound.loopTimer = null; }
  const m = alarmSound.master;
  if (m && alarmSound.ctx) {
    try {
      const now = alarmSound.ctx.currentTime;
      m.gain.cancelScheduledValues(now);
      m.gain.setValueAtTime(m.gain.value, now);
      m.gain.linearRampToValueAtTime(0, now + 0.08);
      setTimeout(() => { try { m.disconnect(); } catch (_) {} }, 150);
    } catch (_) {}
  }
  alarmSound.master = null;
}

function showAlarmBanner(text) {
  if (!els.alarmBanner) return;
  els.alarmBannerText.textContent = text;
  els.alarmBanner.hidden = false;
}

function hideAlarmBanner() {
  if (!els.alarmBanner) return;
  els.alarmBanner.hidden = true;
}

// Браузеры требуют жест пользователя для звука — разблокируем при первом клике.
(function unlockAlarmAudio() {
  const unlock = () => {
    getAlarmCtx();
    document.removeEventListener("click", unlock);
    document.removeEventListener("keydown", unlock);
  };
  document.addEventListener("click", unlock);
  document.addEventListener("keydown", unlock);
})();

if (els.alarmStopBtn) {
  els.alarmStopBtn.addEventListener("click", () => {
    stopAlarmLoop();
    hideAlarmBanner();
  });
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

  // Populate Piper voice dropdown from available models
  const piper = (vs.voices || []).find((p) => p.id === "piper");
  if (piper && piper.models && piper.models.length) {
    piperVoiceModels = piper.models;
    const sel = els.piperVoiceSelect;
    const note = els.piperVoiceNote;
    if (sel) {
      const keep = sel.value;
      sel.innerHTML = "";
      piper.models.forEach((name) => {
        const o = document.createElement("option");
        o.value = name;
        o.textContent = name;
        sel.appendChild(o);
      });
      // Restore previous choice if still available, else first
      sel.value = keep && piper.models.includes(keep) ? keep : piper.models[0];
    }
    if (note) note.textContent = "Доступные голоса Piper: " + piper.models.join(", ");
  } else if (piper) {
    piperVoiceModels = [];
    const sel = els.piperVoiceSelect;
    const note = els.piperVoiceNote;
    if (sel) sel.innerHTML = "";
    if (note) note.textContent = "Голосов Piper не найдено в указанной папке. Положите .onnx + .onnx.json файлы и нажмите «Проверить ещё раз».";
  }

  // Подставить сохранённую папку и голос из серверного конфига, чтобы пользователю не вводить пути вручную
  const pcfg = vs.piper_config || {};
  if (els.piperDirInput && pcfg.voices_dir) els.piperDirInput.value = pcfg.voices_dir;
  if (els.piperVoiceSelectEl && pcfg.voice) els.piperVoiceSelectEl.value = pcfg.voice;

  // Populate pyttsx3 voice dropdown from available system voices
  const pyttsx3 = (vs.voices || []).find((p) => p.id === "pyttsx3");
  if (pyttsx3 && pyttsx3.models && pyttsx3.models.length) {
    const sel = els.pyttsx3VoiceSelect;
    const note = els.pyttsx3VoiceNote;
    if (sel) {
      const keep = sel.value;
      sel.innerHTML = '<option value="">Авто (по умолчанию)</option>';
      pyttsx3.models.forEach((name) => {
        const o = document.createElement("option");
        o.value = name;
        o.textContent = name;
        sel.appendChild(o);
      });
      // Restore previous choice if still available
      sel.value = keep && pyttsx3.models.includes(keep) ? keep : "";
    }
    if (note) note.textContent = "Доступно системных голосов: " + pyttsx3.models.length;
  }

  // Populate pyttsx3 config form with saved settings
  if (pyttsx3) {
    // Apply current settings to form
    if (els.pyttsx3Rate) els.pyttsx3Rate.value = 180; // default, could read from config
    if (els.pyttsx3RateVal) els.pyttsx3RateVal.textContent = "180";
    if (els.pyttsx3Volume) els.pyttsx3Volume.value = 1.0;
    if (els.pyttsx3VolumeVal) els.pyttsx3VolumeVal.textContent = "1.0";
  }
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

// The core sends a conflicting event twice: as a broadcast "planner-pending"
// and as a direct "event-ok" reply — add the card to the list only once.
function addPendingItem(p) {
  if (!p || !plannerData) return;
  plannerData.pending = plannerData.pending || [];
  if (plannerData.pending.some((item) => item && item.id === p.id)) return;
  plannerData.pending.push(p);
  renderPending();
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
  const kind = els.reminderKind.value || "reminder";
  const isTimer = kind === "timer";
  $("#reminderWhenRow").hidden = isTimer;
  $("#reminderMinutesRow").hidden = !isTimer;
  // For alarms and timers the text field is an optional label, not the
  // substance of the entry — make that obvious instead of demanding text.
  const label = document.getElementById("reminderTextLabel");
  if (label) {
    label.textContent = kind === "reminder" ? "Что напомнить"
      : kind === "alarm" ? "Название будильника (необязательно)"
      : "Название таймера (необязательно)";
  }
  if (els.reminderText) {
    els.reminderText.placeholder = kind === "reminder" ? "Позвонить маме"
      : kind === "alarm" ? "Например: Подъём"
      : "Например: Заварить чай";
  }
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
  if (providerId === "searxng") return { searxng_url: v("cfgSearxngUrl") };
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
  if (providerId === "byok") updateByokKeySavedHint();
  els.configCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// Ключ никогда не возвращается в браузер (только флаг key_set), поэтому поле
// всегда пустое. Без подписи это выглядит как «ключ забылся» — показываем,
// что ключ на самом деле сохранён на устройстве.
function updateByokKeySavedHint() {
  const el = byokEl("byokKeySaved");
  if (!el) return;
  const byok = (providers || []).find((p) => p.id === "byok");
  if (byok && byok.key_set) {
    el.textContent = "✓ Ключ уже сохранён на этом устройстве. Оставьте поле пустым, "
      + "чтобы сохранить текущий, или введите новый.";
    el.hidden = false;
  } else {
    el.textContent = "";
    el.hidden = true;
  }
}

// --- Поисковый движок (SearXNG / DuckDuckGo) ----------------------------

function loadSearchEngineSettings() {
  const el = document.getElementById("cfgSearchEngineUrl");
  if (el) el.value = currentSearxngUrl;
}

function saveSearchEngineSettings() {
  if (!wsOpen()) {
    document.getElementById("searchEngineError").textContent = "Нет связи с ядром.";
    document.getElementById("searchEngineError").hidden = false;
    document.getElementById("searchEngineOk").hidden = true;
    return;
  }
  const url = document.getElementById("cfgSearchEngineUrl").value.trim();
  currentSearxngUrl = url; // запоминаем сразу, чтобы при возврате на вкладку не подставлялось старое значение
  document.getElementById("cfgSearchEngineUrl").value = url;
  ws.send(JSON.stringify({ type: "searxng", url }));
}

// --- Экран «Подключение»: пульт с телефона ------------------------------
const phoneEls = {
  status: $("#phoneStatus"),
  qrWrap: $("#phoneQrWrap"),
  qr: $("#phoneQr"),
  url: $("#phoneUrl"),
  tokenLabel: $("#phoneTokenLabel"),
  error: $("#phoneError"),
  refresh: $("#phoneRefreshBtn"),
  copy: $("#phoneCopyBtn"),
  cert: $("#phoneCertBtn"),
};
let phonePair = null;
let installPrompt = null;

function setPhoneError(text) {
  if (!phoneEls.error) return;
  phoneEls.error.textContent = text || "";
  phoneEls.error.hidden = !text;
}

async function loadPhonePair() {
  if (!phoneEls.status) return;
  setPhoneError("");
  phoneEls.status.textContent = "Проверяю режим локальной сети…";
  try {
    const response = await fetch("/api/pair", { headers: { "X-Bastet-Token": accessToken() } });
    if (!response.ok) {
      phoneEls.status.textContent = "";
      setPhoneError(response.status === 403
        ? "Данные подключения доступны только с компьютера владельца."
        : "Не удалось получить данные подключения.");
      return;
    }
    const data = await response.json();
    phonePair = data;
    if (!data.enabled) {
      phoneEls.qrWrap.hidden = true;
      phoneEls.copy.hidden = true;
      phoneEls.cert.hidden = true;
      phoneEls.status.textContent = "Доступ с телефона выключен. Включите его при запуске "
        + "Kora (ключ BASTET_LAN=1) — тогда появится код подключения.";
      return;
    }
    phoneEls.qr.innerHTML = data.qr_svg || "";
    phoneEls.url.textContent = data.url || "";
    phoneEls.tokenLabel.textContent = "Код доступа: " + (data.token || "");
    phoneEls.qrWrap.hidden = false;
    phoneEls.copy.hidden = false;
    phoneEls.cert.hidden = !(data.ca_pem && data.scheme === "https");
    phoneEls.status.textContent = "Kora на компьютере ждёт телефон: "
      + (data.scheme || "https") + "://" + (data.ip || "") + ":" + (data.port || "");
  } catch (_) {
    phoneEls.status.textContent = "";
    setPhoneError("Нет связи с ядром — подключение телефона сейчас недоступно.");
  }
}

function copyPhoneLink() {
  if (!phonePair || !phonePair.url) return;
  const done = () => {
    if (!phoneEls.copy) return;
    phoneEls.copy.textContent = "Ссылка скопирована";
    setTimeout(() => { phoneEls.copy.textContent = "Скопировать ссылку"; }, 2000);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(phonePair.url).then(done).catch(() => {});
  }
}

function downloadPhoneCert() {
  if (!phonePair || !phonePair.ca_pem) return;
  const blob = new Blob([phonePair.ca_pem], { type: "application/x-pem-file" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "bastet-ca.crt";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(link.href);
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
});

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
    if (btn.dataset.view === "phone") loadPhonePair();
    if (btn.dataset.view === "hands" && wsOpen()) {
      ws.send(JSON.stringify({ type: "tools" }));
    }
    if (btn.dataset.view === "weather") {
      requestWeather(weatherGeoOn ? "" : (els.weatherCity ? els.weatherCity.value.trim() : ""), weatherGeoOn);
    }
    if (btn.dataset.view === "voice") requestPiperCatalog();
    if (btn.dataset.view === "ears") requestVoskCatalog();
    if (btn.dataset.view === "search-engine") loadSearchEngineSettings();
  }
});

els.fab.addEventListener("click", () => {
  showView("chat", "Диалог с Kora");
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
  // Офлайн-слух активен — микрофон занят ядром; браузерный диктант не нужен.
  if (offlineActive) {
    setMicStatus("Офлайн-слух активен — просто скажи «Kora», потом команду.");
    return;
  }
  // barge-in: starting to speak while the assistant is talking cancels speech
  if (speakingNow) bargeIn();
  listenRetries = 0; // новое действие владельца — счётчик повторов сброшен
  // Ручной микрофон не должен спорить с фоном ожидания имени.
  if (wakeListening) {
    pauseWakeForSpeech();
    // Движку нужно время отпустить микрофон: старт сразу после остановки
    // фонового слушателя погибает в конфликте («секундное включение и
    // выключение»).
    setTimeout(() => startListening(), 400);
    return;
  }
  startListening();
}

function startListening() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    setMicStatus("Распознавание речи не поддерживается этим браузером (нужен Chrome/Edge) — пишите текстом.");
    return;
  }
  // Два экземпляра распознавания конфликтуют за микрофон — гасим фоновый
  // слушатель имени, если он ещё жив (защита на случай гонки).
  if (wakeListening) {
    wakeListening = false;
    if (wakeRecognition) {
      try { wakeRecognition.stop(); } catch (_) {}
      wakeRecognition = null;
    }
  }
  // Каждый экземпляр получает свой epoch: обработчики мёртвых экземпляров
  // (те, что остановлены намеренно или заменены) игнорируются.
  const epoch = ++listenEpoch;
  listenStartTs = Date.now();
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
    if (epoch !== listenEpoch) return; // экземпляр заменён/остановлен — тихо
    const lived = Date.now() - listenStartTs;
    // Экземпляр умер меньше чем за 1.5 с — это конфликт за микрофон или
    // сбой сервиса, а не реальная тишина: тихо перезапускаем (до 2 раз).
    if ((ev.error === "aborted" || ev.error === "no-speech") &&
        listenRetries < 2 && lived < 1500) {
      listenRetries += 1;
      listening = false;
      setTimeout(() => {
        if (epoch === listenEpoch && !listening) startListening();
      }, 500);
      return;
    }
    listenRetries = 0;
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
  recognition.onend = () => {
    if (epoch !== listenEpoch) return;
    if (listening) stopListening();
    if (dialogueMode && dialogueClientTimer) {
      // Ещё в диалоговом окне — слушаем следующий вопрос без имени.
      setTimeout(() => startListening(), 500);
    } else {
      dialogueMode = false;
      resumeWakeAfterSpeech();
    }
  };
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
  // Команда обработана (или микрофон выключен) — снова ждём имя.
  if (wakeEnabled && !wakePaused && !speakingNow) startWakeListener();
}

els.micBtn.addEventListener("click", toggleListening);
els.voiceTestMicBtn.addEventListener("click", toggleListening);
els.voiceTestSpeakBtn.addEventListener("click", () => {
  speak("Проверка голоса Bastet. Озвучка работает.");
  setMicStatus("Прочитал тестовую фразу.");
});
els.earsTestMicBtn.addEventListener("click", toggleListening);
els.earsTestSpeakBtn.addEventListener("click", () => {
  speak("Проверка слуха Bastet. Озвучка работает.");
  setMicStatus("Прочитал тестовую фразу.");
});
els.speakToggle.addEventListener("click", () => {
  speakEnabled = !speakEnabled;
  if (!speakEnabled) stopSpeaking();
  updateSpeakUI();
});
els.stopSpeakBtn.addEventListener("click", bargeIn);
if (els.wakeToggle) els.wakeToggle.addEventListener("click", toggleWake);

// Wake-word: восстанавливаем выбор владельца и, если он включён, сразу
// встаём на имя (если браузер запретит микрофон — честно скажем и выключимся).
wakeEnabled = loadWakeSettings();
setWakeUi();
if (wakeEnabled) startWakeListener();

els.earsConfigForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const dir = document.getElementById("cfgVoskDir").value.trim();
  if (wsOpen()) ws.send(JSON.stringify({
    type: "voice-select", kind: "ears", provider: "vosk",
    config: { vosk_model_dir: dir },
  }));
});

function voiceConfigMsg(text, isError) {
  if (!els.voiceConfigError || !els.voiceConfigOk) return;
  els.voiceConfigError.hidden = !isError;
  els.voiceConfigOk.hidden = isError;
  if (text) {
    (isError ? els.voiceConfigError : els.voiceConfigOk).textContent = text;
    (isError ? els.voiceConfigError : els.voiceConfigOk).hidden = false;
    // Success messages fade away; errors stay visible so the owner has time
    // to read why synthesis failed (e.g. missing piper-tts or model files).
    if (!isError) {
      setTimeout(() => {
        els.voiceConfigError.hidden = true;
        els.voiceConfigOk.hidden = true;
      }, 3000);
    }
  }
}

function sendVoiceSelect(config) {
  if (!wsOpen()) {
    voiceConfigMsg("Нет связи с ядром — настройки не отправлены.", true);
    return false;
  }
  ws.send(JSON.stringify({
    type: "voice-select", kind: "voice", provider: "piper",
    config: config || {},
  }));
  return true;
}

els.voiceConfigForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const dir = (els.piperDirInput && els.piperDirInput.value) || document.getElementById("cfgPiperDir").value;
  const voice = (els.piperVoiceSelectEl && els.piperVoiceSelectEl.value) || document.getElementById("cfgPiperVoice").value;
  voiceConfigMsg("", false);
  if (sendVoiceSelect({
    piper_voices_dir: String(dir).trim(),
    piper_voice: String(voice).trim(),
  })) {
    voiceConfigMsg("Настройки Piper сохранены.", false);
  }
});

els.probeVoiceBtn.addEventListener("click", () => {
  const dir = (els.piperDirInput && els.piperDirInput.value) || document.getElementById("cfgPiperDir").value;
  const voice = (els.piperVoiceSelectEl && els.piperVoiceSelectEl.value) || document.getElementById("cfgPiperVoice").value;
  voiceConfigMsg("", false);
  if (sendVoiceSelect({
    piper_voices_dir: String(dir).trim(),
    piper_voice: String(voice).trim(),
  })) {
    voiceConfigMsg("Проверяю папку с голосами Piper…", false);
  }
});

// «Прослушать голос»: синтезируем тестовую фразу на сервере текущим Piper-
// голосом из формы и проигрываем присланный WAV (или показываем ошибку).
if (els.previewVoiceBtn) {
  els.previewVoiceBtn.addEventListener("click", () => {
    const dir = (els.piperDirInput && els.piperDirInput.value) || document.getElementById("cfgPiperDir").value;
    const voice = (els.piperVoiceSelectEl && els.piperVoiceSelectEl.value) || document.getElementById("cfgPiperVoice").value;
    if (!wsOpen()) {
      voiceConfigMsg("Нет связи с ядром — предпрослушивание недоступно.", true);
      return;
    }
    voiceConfigMsg("Синтезирую образец голоса…", false);
    ws.send(JSON.stringify({
      type: "voice-preview",
      provider: "piper",
      config: {
        piper_voices_dir: String(dir).trim(),
        piper_voice: String(voice).trim(),
      },
    }));
  });
}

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
  const cfg = collectionConfig("byok");
  const preset = (byokPresets || {})[byokPresetId] || {};
  // Без ключа уходить в сеть незачем: оператор всё равно ответит отказом.
  // Говорим прямо и не тратим время пользователя на ожидание.
  if (!cfg.byok_url) {
    byokEl("byokProbeStatus").textContent =
      "Укажите адрес оператора — без него проверять нечего.";
    return;
  }
  if (preset.needs_key !== false && !cfg.byok_key) {
    byokEl("byokProbeStatus").textContent =
      "Вставьте ключ оператора: без него проверка не пройдёт.";
    return;
  }
  byokEl("byokProbeStatus").textContent = "Проверяю ключ у оператора…";
  ws.send(JSON.stringify({ type: "probe-byok", config: cfg }));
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

// --- Поисковый движок: кнопки сохранения и проверки ---------------------
document.getElementById("saveSearchEngineBtn")?.addEventListener("click", saveSearchEngineSettings);
document.getElementById("probeSearchEngineBtn")?.addEventListener("click", saveSearchEngineSettings);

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
      if (data.tasks) renderTaskList(data.tasks);
      if (data.tools) renderTools(data.tools.tools || []);
      if (data.offline_ears) {
        offlineInfo = data.offline_ears;
        if (els.offlineEarsBtn) {
          els.offlineEarsBtn.disabled = !offlineInfo.available;
        }
        if (!offlineInfo.available) updateOfflineEarsUi(offlineInfo.error);
      }
      if (data.weather_city && els.weatherCity) els.weatherCity.value = data.weather_city;
      if (Array.isArray(data.weather_watch)) renderWeatherWatch(data.weather_watch);
      if (data.weather_geo) setWeatherGeoUi(true);
      if (data.searxng_url !== undefined) currentSearxngUrl = data.searxng_url || "";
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
    case "state":
      // Сервер присылает state: "dialogue" после ответа — можно задать
      // следующий вопрос без имени Kora. Включаем автоматическое прослушивание.
      if (data.state === "dialogue") {
        dialogueMode = true;
        stopDialogueClientTimer();
        startDialogueClientTimer();
        setWidgetState("dialogue");
        // Сообщаем серверу открыть диалоговое окно (для оффлайн-сессии Vosk),
        // чтобы следующий вопрос принимался без имени.
        sendDialogOpen();
        // Если голос выключен — начинаем слушать следующий вопрос сразу.
        if (!speakEnabled && !offlineActive) {
          setTimeout(() => startListening(), 600);
        }
      } else if (data.state === "idle") {
        stopDialogueClientTimer();
        dialogueMode = false;
        setWidgetState("idle");
      }
      break;
    case "reply":
      addMessage({ ...data.message, model: data.model });
      // speak=false only when server-side audio is actually being sent;
      // otherwise (browser voice OR server-synth fallback) speak=true.
      const willSpeak = data.speak !== false;
      if (willSpeak) speak(data.message.text);
      // Диалоговое окно после ответа: следующий вопрос без имени.
      stopDialogueClientTimer();
      startDialogueClientTimer();
      sendDialogOpen();
      // Если озвучки не будет — начинаем слушать следующий вопрос сразу.
      if (!willSpeak && !offlineActive) {
        setTimeout(() => startListening(), 600);
      }
      break;
    case "interrupted":
      stopSpeaking();
      setWidgetState("idle");
      break;
    case "voice":
      renderVoiceProviders(data.voice);
      break;
    case "audio": {
      const b64 = data.data || "";
      if (!b64) break;
      // Останавливаем предыдущее аудио, если ещё играет (перебивание).
      if (currentAudio) {
        try { currentAudio.pause(); currentAudio.currentTime = 0; currentAudio.src = ""; } catch (_) {}
      }
      const audio = new Audio("data:audio/wav;base64," + b64);
      currentAudio = audio;
      audio.onplaying = () => { speakingNow = true; updateSpeakUI(); pauseWakeForSpeech(); startBargeInListener(); };
      audio.onended = audio.onerror = () => {
        stopBargeInListener();
        if (currentAudio === audio) currentAudio = null;
        speakingNow = false;
        updateSpeakUI();
        sendDialogOpen();
        // Диалог: после серверного аудио слушаем следующий вопрос без имени.
        if (dialogueMode && !offlineActive) {
          stopDialogueClientTimer();
          startDialogueClientTimer();
          setTimeout(() => startListening(), 600);
        } else {
          resumeWakeAfterSpeech();
        }
      };
      audio.play().catch(() => { if (currentAudio === audio) currentAudio = null; speakingNow = false; updateSpeakUI(); });
      break;
    }
    case "voice-preview": {
      if (data.ok) {
        const audio = new Audio("data:audio/wav;base64," + (data.data || ""));
        audio.play().catch(() => {
          voiceConfigMsg("Не удалось проиграть образец в этом браузере.", true);
        });
        voiceConfigMsg("Воспроизвожу образец выбранного голоса…", false);
      } else {
        voiceConfigMsg(data.error || "Не удалось синтезировать образец голоса.", true);
      }
      break;
    }
    case "planner":
      renderPlanner(data);
      els.eventStatus.textContent = "";
      els.moneyStatus.textContent = "";
      break;
    case "planner-pending":
      addPendingItem(data.pending);
      els.eventStatus.textContent = "Событие пересекается с существующим — нужно подтверждение ниже.";
      break;
    case "event-ok":
      if (data.pending) {
        addPendingItem(data.pending);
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
      // Чистый звук без голоса: звонит по кругу, пока не нажмут «Выключить».
      showAlarmBanner(fired || "Напоминание");
      startAlarmLoop();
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
    case "tasks":
      renderTaskList(data);
      break;
    case "task":
      if (data.task) applyTaskSnapshot(data.task, true);
      break;
    case "task-step":
      if (data.task) applyTaskSnapshot(data.task, false);
      break;
    case "task-done":
      if (data.task) applyTaskSnapshot(data.task, false);
      setWidgetState("speaking");
      speak("Задача выполнена. Результаты готовы.");
      setTimeout(() => setWidgetState("idle"), 1200);
      break;
    case "task-stopped":
      hideTaskConfirm();
      if (data.task) applyTaskSnapshot(data.task, false);
      break;
    case "task-error":
      if (data.task) {
        applyTaskSnapshot(data.task, false);
        if (taskData && taskData.id === data.task.id) {
          taskData.status = "failed";
          taskData.error = data.error;
          renderTaskDetail(taskData);
        }
      }
      break;
    case "task-confirm":
      showTaskConfirm(data.question, data.id);
      setWidgetState("speaking");
      speak(data.question || "Задача ждёт подтверждения.");
      setTimeout(() => setWidgetState("idle"), 1200);
      break;
    case "task-confirm-answered":
      hideTaskConfirm();
      break;
    case "tools":
      renderTools(data.tools || []);
      break;
    case "weather":
      renderWeather(data);
      break;
    case "weather-watch":
      renderWeatherWatch(data.cities || []);
      break;
    case "piper-voices":
      renderPiperCatalog(data);
      break;
    case "piper-download":
      applyPiperDownloadState(data);
      break;
    case "vosk-models":
      renderVoskCatalog(data);
      break;
    case "vosk-download":
      applyVoskDownloadState(data);
      break;
    case "offline-ear": {
      const ev = data.event || "";
      if (ev === "ready") {
        updateOfflineEarsUi("Офлайн-слух работает. Скажи «Kora» — я услышу даже без интернета.");
      } else if (ev === "wake") {
        wakeBeep();
        setWidgetState("listening");
        updateOfflineEarsUi("Имя услышано — слушаю команду…");
      } else if (ev === "partial") {
        if (offlineActive) updateOfflineEarsUi("Слышу: «" + (data.text || "") + "»…");
      } else if (ev === "command") {
        updateOfflineEarsUi("Команда: «" + (data.text || "") + "»");
      } else if (ev === "timeout") {
        if (offlineActive) {
          updateOfflineEarsUi("Жду имя «Kora»…");
          dialogueMode = false;
          stopDialogueClientTimer();
          resumeWakeAfterSpeech();
        }
      } else if (ev === "dialog_open") {
        if (offlineActive) {
          updateOfflineEarsUi("Отвечаю — слушаю следующий вопрос (" +
            (data.seconds || 30) + " с, продлевается, пока говоришь)…");
        }
      } else if (ev === "dialog_timeout") {
        if (offlineActive) {
          updateOfflineEarsUi("Жду имя «Kora»…");
          dialogueMode = false;
          stopDialogueClientTimer();
          resumeWakeAfterSpeech();
        }
      } else if (ev === "error") {
        cleanupOfflineEars();
        updateOfflineEarsUi(data.text || "Ошибка офлайн-слуха.");
      }
      break;
    }
    case "tool-confirm":
      showToolConfirm(data);
      setWidgetState("speaking");
      speak(data.question || "Умение ждёт вашего разрешения.");
      setTimeout(() => setWidgetState("idle"), 1200);
      break;
    case "tool-confirm-answered":
      hideToolConfirm();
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
    case "searxng":
      if (data.ok) {
        currentSearxngUrl = data.url || currentSearxngUrl;
        document.getElementById("searchEngineOk").textContent = "Настройки сохранены.";
        document.getElementById("searchEngineOk").hidden = false;
        document.getElementById("searchEngineError").hidden = true;
        setTimeout(() => { document.getElementById("searchEngineOk").hidden = true; }, 3000);
      } else {
        document.getElementById("searchEngineError").textContent = data.error || "Ошибка сохранения.";
        document.getElementById("searchEngineError").hidden = false;
        document.getElementById("searchEngineOk").hidden = true;
      }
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
  const kind = els.reminderKind.value || "reminder";
  const text = els.reminderText.value.trim();
  // The text is the substance of a reminder; for an alarm or a timer it is an
  // optional label, so we don't block submission when it is empty.
  if (kind === "reminder" && !text) {
    els.reminderError.textContent = "Напишите, что напомнить.";
    els.reminderError.hidden = false;
    return;
  }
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

// --- F08 tasks handlers ---

const TASK_IDEAS = [
  { id: "presentation", title: "Презентация про Bastet", desc: "6 слайдов, структура, стили, работает в браузере", hint: "→ презентация в браузере, листается стрелками" },
  { id: "movies", title: "5 фильмов на вечер", desc: "Фантастика, поиск в интернете, красивые карточки", hint: "→ поищет в интернете и соберёт карточки фильмов" },
  { id: "mortgage", title: "Калькулятор ипотеки", desc: "Сумма, ставка, срок, график платежей", hint: "→ рабочий мини-калькулятор" },
  { id: "transcribe", title: "Расшифровка видео", desc: "Текст и субтитры .srt из файла во Входящих", hint: "→ текст и субтитры .srt; положите ролик в папку «Входящие»" },
];

function renderIdeas() {
  if (!els.ideasGrid) return;
  els.ideasGrid.innerHTML = "";
  TASK_IDEAS.forEach((idea) => {
    const card = document.createElement("div");
    card.className = "idea-card";
    card.innerHTML = "<p>" + idea.title + "</p><span class=\"muted\">" + idea.desc + "</span>";
    card.addEventListener("click", () => { openNewTaskModal(idea); });
    els.ideasGrid.appendChild(card);
  });
}

function openNewTaskModal(preset) {
  if (!els.newTaskModal) return;
  if (preset) {
    els.newTaskGoal.value = preset.title;
    if (preset.id === "presentation") els.newTaskGoal.value = "Сделай презентацию про Bastet на 6 слайдов";
    else if (preset.id === "movies") els.newTaskGoal.value = "Подбери 5 фильмов на вечер, фантастика, и покажи красивой страницей";
    else if (preset.id === "mortgage") els.newTaskGoal.value = "Напиши калькулятор ипотеки: сумма, ставка, срок, график платежей";
    else if (preset.id === "transcribe") els.newTaskGoal.value = "Расшифруй видео из Входящих";
  } else {
    els.newTaskGoal.value = "";
  }
  els.newTaskProject.value = "";
  els.newTaskError.hidden = true;
  els.newTaskError.textContent = "";
  els.newTaskModal.hidden = false;
  els.newTaskGoal.focus();
}

function closeNewTaskModal() {
  if (!els.newTaskModal) return;
  els.newTaskModal.hidden = true;
}

function openTaskSettingsModal() {
  if (!els.taskSettingsModal) return;
  els.taskModel.value = taskSettings.model;
  els.taskCheckerModel.value = taskSettings.checkerModel;
  els.taskMaxSteps.value = taskSettings.maxSteps;
  els.taskMaxBreaks.value = taskSettings.maxBreaks;
  els.taskMaxHelpers.value = taskSettings.maxHelpers;
  els.taskBudget.value = taskSettings.budget;
  els.taskStepsPerHelper.value = taskSettings.stepsPerHelper;
  els.taskAutoExecute.checked = taskSettings.autoExecute;
  els.taskSelfCheck.checked = taskSettings.selfCheck;
  els.taskLearn.checked = taskSettings.learn;
  els.taskSettingsError.hidden = true;
  els.taskSettingsError.textContent = "";
  els.taskSettingsModal.hidden = false;
}

function closeTaskSettingsModal() {
  if (!els.taskSettingsModal) return;
  els.taskSettingsModal.hidden = true;
}

function renderTaskDetail(task, switchTab) {
  if (!task) return;
  taskData = task;
  if (!els.taskDetail) return;
  els.taskDetail.hidden = false;
  els.taskDetailTitle.textContent = task.goal || "Задача";
  if (els.taskStatusBadge) {
    els.taskStatusBadge.textContent = taskStatusLabel(task.status);
  }
  if (els.taskStopBtn) {
    els.taskStopBtn.hidden = !isTaskRunning(task.status);
  }
  if (switchTab !== false) switchTaskTab("plan");
  renderTaskPlan(task);
  renderTaskJournal(task);
  renderTaskResults(task);
  if (els.taskDetail.scrollIntoView) {
    els.taskDetail.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

// Снимок задачи из ядра. open=true — открыть карточку (ответ на запрос
// или новая задача). Иначе — только обновить то, что уже открыто.
function applyTaskSnapshot(task, open) {
  if (!task) return;
  const cached = taskCache[task.id];
  if (!cached || (task.updated_at || 0) >= (cached.updated_at || 0)) {
    taskCache[task.id] = task;
  }
  const best = taskCache[task.id];
  const same = taskData && taskData.id === best.id;
  if (same) {
    if ((best.updated_at || 0) >= (taskData.updated_at || 0)) taskData = best;
    renderTaskDetail(taskData, false);
    return;
  }
  if (open) {
    taskData = best;
    renderTaskDetail(best);
  }
}

function taskStatusLabel(status) {
  return TASK_STATUS_LABELS[status] || status || "неизвестно";
}

function isTaskRunning(status) {
  return status === "planning" || status === "in_progress" ||
    status === "waiting_confirmation";
}

function renderTaskList(snapshot) {
  const tasks = (snapshot && snapshot.tasks) || [];
  taskList = tasks;
  if (els.taskCounts) {
    const counts = (snapshot && snapshot.counts) || {};
    const done = counts.completed || 0;
    els.taskCounts.textContent = "задач: " + (counts.total || tasks.length) +
      (done ? " · готово: " + done : "");
  }
  if (!els.taskList) return;
  els.taskList.innerHTML = "";
  if (!tasks.length) {
    const p = document.createElement("p");
    p.className = "task-empty";
    p.textContent = "Задач пока нет. Поставьте первую — кнопка «Новая задача» выше.";
    els.taskList.appendChild(p);
    return;
  }
  tasks.forEach((task) => {
    const item = document.createElement("div");
    item.className = "task-item";

    const main = document.createElement("button");
    main.type = "button";
    main.className = "task-item-main";
    const title = document.createElement("span");
    title.className = "task-item-title";
    title.textContent = task.goal || "Задача";
    const meta = document.createElement("span");
    meta.className = "task-item-meta";
    const step = task.current_step ? " · шаг " + task.current_step : "";
    meta.textContent = taskStatusLabel(task.status) + step;
    main.appendChild(title);
    main.appendChild(meta);
    main.addEventListener("click", () => openTask(task.id));
    item.appendChild(main);

    const actions = document.createElement("div");
    actions.className = "task-item-actions";
    if (isTaskRunning(task.status)) {
      const stop = document.createElement("button");
      stop.type = "button";
      stop.className = "btn btn-ghost btn-sm";
      stop.textContent = "Остановить";
      stop.addEventListener("click", () => stopTask(task.id));
      actions.appendChild(stop);
    }
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn btn-ghost btn-sm";
    del.textContent = "Удалить";
    del.addEventListener("click", () => deleteTask(task.id));
    actions.appendChild(del);
    item.appendChild(actions);

    els.taskList.appendChild(item);
  });
}

function openTask(taskId) {
  if (!wsOpen()) return;
  ws.send(JSON.stringify({ type: "task-get", id: taskId }));
}

function stopTask(taskId) {
  if (!wsOpen()) return;
  ws.send(JSON.stringify({ type: "task-stop", id: taskId }));
}

function deleteTask(taskId) {
  if (!wsOpen()) return;
  delete taskCache[taskId];
  ws.send(JSON.stringify({ type: "task-delete", id: taskId }));
}

function showTaskConfirm(question, taskId) {
  if (!els.taskConfirmCard) return;
  els.taskConfirmText.textContent = question || "Продолжать?";
  els.taskConfirmCard.dataset.taskId = taskId || "";
  els.taskConfirmCard.hidden = false;
}

function hideTaskConfirm() {
  if (!els.taskConfirmCard) return;
  els.taskConfirmCard.hidden = true;
  els.taskConfirmCard.dataset.taskId = "";
}

function answerTaskConfirm(approved) {
  const card = els.taskConfirmCard;
  const taskId = card ? (card.dataset.taskId || "") : "";
  hideTaskConfirm();
  if (!wsOpen() || !taskId) return;
  ws.send(JSON.stringify({ type: "task-confirm-answer", id: taskId, approved: approved }));
}

function switchTaskTab(tabName) {
  document.querySelectorAll("[data-task-tab]").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.taskTab === tabName);
  });
  document.querySelectorAll(".task-tab-panel").forEach((panel) => {
    panel.classList.toggle("is-active", panel.id === "task" + tabName.charAt(0).toUpperCase() + tabName.slice(1) + "Panel");
  });
}

// --- Голоса Piper «по кнопке»: каталог бесплатных голосов и загрузка -------
let piperVoices = [];        // последний снимок каталога
const piperDlState = {};     // id -> {state, percent, error}

function requestPiperCatalog() {
  if (wsOpen()) ws.send(JSON.stringify({ type: "piper-voices" }));
}

function renderPiperCatalog(data) {
  piperVoices = data.voices || [];
  if (!els.piperCatalog) return;
  els.piperCatalog.innerHTML = "";
  if (!piperVoices.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Список голосов пуст.";
    els.piperCatalog.appendChild(p);
    return;
  }
  piperVoices.forEach((v) => {
    const row = document.createElement("div");
    row.className = "piper-voice-row";
    row.dataset.voice = v.id;

    const info = document.createElement("div");
    info.className = "piper-voice-info";
    const title = document.createElement("span");
    title.className = "piper-voice-title";
    title.textContent = v.title || v.id;
    const meta = document.createElement("span");
    meta.className = "muted piper-voice-meta";
    const gender = v.gender === "female" ? "женский" : "мужской";
    meta.textContent = `${gender} · ${v.lang} · ${v.quality} · ~${v.size_mb} МБ`;
    info.appendChild(title);
    info.appendChild(meta);
    row.appendChild(info);

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-sm " + (v.installed ? "btn-ghost" : "btn-primary");
    btn.dataset.piperBtn = v.id;
    btn.textContent = v.installed ? "Скачан ✓" : "Скачать";
    if (v.installed) btn.disabled = true;
    btn.addEventListener("click", () => {
      ws.send(JSON.stringify({ type: "piper-download", id: v.id }));
    });
    row.appendChild(btn);

    const err = document.createElement("p");
    err.className = "form-error piper-voice-error";
    err.hidden = true;
    err.dataset.piperErr = v.id;
    row.appendChild(err);
    els.piperCatalog.appendChild(row);
  });
  // Восстановить состояние идущих загрузок после перерисовки.
  Object.keys(piperDlState).forEach((id) => applyPiperDownloadState({ id, ...piperDlState[id] }, true));
}

function applyPiperDownloadState(data, silent) {
  const id = data.id || "";
  if (!id) return;
  piperDlState[id] = { state: data.state, percent: data.percent, error: data.error };
  const row = document.querySelector(`.piper-voice-row[data-voice="${id}"]`);
  if (!row) return;
  const btn = row.querySelector(`[data-piper-btn="${id}"]`);
  const err = row.querySelector(`[data-piper-err="${id}"]`);
  if (!btn) return;
  btn.disabled = true;
  if (data.state === "started") {
    btn.textContent = "Скачиваюсь… 0%";
  } else if (data.state === "progress") {
    btn.textContent = `Скачиваюсь… ${data.percent || 0}%`;
  } else if (data.state === "done") {
    delete piperDlState[id];
    btn.textContent = "Скачан ✓";
    requestPiperCatalog();
  } else if (data.state === "error") {
    delete piperDlState[id];
    btn.textContent = "Скачать";
    btn.disabled = false;
    if (err && !silent) {
      err.textContent = data.error || "Не удалось скачать голос.";
      err.hidden = false;
    }
  }
}

// --- Модели Vosk «по кнопке»: каталог и загрузка (симметрично Piper) -------
const voskDlState = {};      // id -> {state, percent, error}

function requestVoskCatalog() {
  if (wsOpen()) ws.send(JSON.stringify({ type: "vosk-models" }));
}

function renderVoskCatalog(data) {
  const models = data.models || [];
  if (!els.voskCatalog) return;
  els.voskCatalog.innerHTML = "";
  if (!models.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Список моделей пуст.";
    els.voskCatalog.appendChild(p);
    return;
  }
  models.forEach((m) => {
    const row = document.createElement("div");
    row.className = "piper-voice-row";
    row.dataset.voice = m.id;

    const info = document.createElement("div");
    info.className = "piper-voice-info";
    const title = document.createElement("span");
    title.className = "piper-voice-title";
    title.textContent = m.title || m.id;
    const meta = document.createElement("span");
    meta.className = "muted piper-voice-meta";
    meta.textContent = `${m.lang} · ~${m.size_mb} МБ · офлайн`;
    info.appendChild(title);
    info.appendChild(meta);
    row.appendChild(info);

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-sm " + (m.installed ? "btn-ghost" : "btn-primary");
    btn.dataset.piperBtn = m.id;
    btn.textContent = m.installed ? "Скачана ✓" : "Скачать";
    if (m.installed) btn.disabled = true;
    btn.addEventListener("click", () => {
      ws.send(JSON.stringify({ type: "vosk-download", id: m.id }));
    });
    row.appendChild(btn);

    const err = document.createElement("p");
    err.className = "form-error piper-voice-error";
    err.hidden = true;
    err.dataset.piperErr = m.id;
    row.appendChild(err);
    els.voskCatalog.appendChild(row);
  });
  Object.keys(voskDlState).forEach((id) =>
    applyVoskDownloadState({ id, ...voskDlState[id] }, true));
}

function applyVoskDownloadState(data, silent) {
  const id = data.id || "";
  if (!id) return;
  voskDlState[id] = { state: data.state, percent: data.percent, error: data.error };
  const row = document.querySelector(`.piper-voice-row[data-voice="${id}"]`);
  if (!row) return;
  const btn = row.querySelector(`[data-piper-btn="${id}"]`);
  const err = row.querySelector(`[data-piper-err="${id}"]`);
  if (!btn) return;
  btn.disabled = true;
  if (data.state === "started") {
    btn.textContent = "Скачиваюсь… 0%";
  } else if (data.state === "progress") {
    btn.textContent = `Скачиваюсь… ${data.percent || 0}%`;
  } else if (data.state === "done") {
    delete voskDlState[id];
    btn.textContent = "Скачана ✓";
    // Путь подхватился сам — просто показываем его в поле формы.
    const dirInput = $("#cfgVoskDir");
    if (dirInput && data.model_dir) dirInput.value = data.model_dir;
    requestVoskCatalog();
  } else if (data.state === "error") {
    delete voskDlState[id];
    btn.textContent = "Скачать";
    btn.disabled = false;
    if (err && !silent) {
      err.textContent = data.error || "Не удалось скачать модель.";
      err.hidden = false;
    }
  }
}

// --- Офлайн-слух (Vosk): микрофон → AudioWorklet → бинарные кадры WS -------
// Ядро распознаёт речь само (Vosk + wake-word «Kora» в потоке) — браузерный
// Web Speech в этом режиме не нужен и не конфликтует.
function updateOfflineEarsUi(statusText) {
  if (els.offlineEarsBtn) {
    els.offlineEarsBtn.textContent = offlineActive
      ? "Офлайн-слух: выкл" : "Офлайн-слух: вкл";
    els.offlineEarsBtn.classList.toggle("is-active", offlineActive);
  }
  if (els.offlineEarsStatus && statusText !== undefined) {
    els.offlineEarsStatus.textContent = statusText || "";
  }
}

// Ответ досказан → ядро открывает диалоговое окно: следующий вопрос
// прозвучит без имени (30 с по умолчанию, продлевается речью).
function sendDialogOpen() {
  if (wsOpen()) {
    ws.send(JSON.stringify({ type: "offline-dialog-open" }));
  }
}

function cleanupOfflineEars() {
  const o = offlineEars;
  offlineEars = null;
  offlineActive = false;
  // Индикатор «всегда на слуху» гаснем вместе со слухом.
  els.micBtn.classList.remove("is-listening");
  els.micBtn.setAttribute("aria-pressed", "false");
  if (o) {
    try { o.node.port.postMessage({ type: "stop" }); } catch (_) {}
    try { o.src.disconnect(); } catch (_) {}
    try { o.ctx.close(); } catch (_) {}
    o.stream.getTracks().forEach((t) => t.stop());
  }
}

async function startOfflineEars() {
  if (offlineActive) return;
  if (!wsOpen()) { updateOfflineEarsUi("Нет связи с ядром."); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    updateOfflineEarsUi("Браузер не даёт микрофон (нужен Chrome/Edge; страница — localhost или https).");
    return;
  }
  if (!offlineInfo || !offlineInfo.available) {
    updateOfflineEarsUi((offlineInfo && offlineInfo.error) ||
      "Ядро ещё не подтвердило готовность Vosk — обнови страницу (Ctrl+F5).");
    return;
  }
  updateOfflineEarsUi("Прошу микрофон…");
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (_) {
    updateOfflineEarsUi("Микрофон не разрешён — офлайн-слух не включится.");
    return;
  }
  const Ctx = window.AudioContext || window.webkitAudioContext;
  let ctx = null;
  try { ctx = new Ctx({ sampleRate: 16000 }); } catch (_) { ctx = new Ctx(); }
  try {
    await ctx.audioWorklet.addModule("/pcm-worklet.js");
  } catch (_) {
    stream.getTracks().forEach((t) => t.stop());
    updateOfflineEarsUi("Не удалось загрузить аудио-обработчик (/pcm-worklet.js).");
    return;
  }
  const src = ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(ctx, "pcm-capture");
  node.port.onmessage = (e) => {
    // Пока Kora говорит — не отправляем звук: она не должна слышать себя.
    if (speakingNow) return;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(e.data);
  };
  src.connect(node);
  offlineEars = { ctx, node, src, stream };
  offlineActive = true;
  // Индикатор: она всегда на слуху — кнопка микрофона горит красным.
  els.micBtn.classList.add("is-listening");
  els.micBtn.setAttribute("aria-pressed", "true");
  // Браузерный слушатель имени уступает место ядру: один потребитель микрофона.
  if (wakeListening) stopWakeListener();
  ws.send(JSON.stringify({ type: "offline-start" }));
  updateOfflineEarsUi("Офлайн-слух включается…");
}

function stopOfflineEars() {
  if (!offlineActive) return;
  offlineActive = false;
  if (wsOpen()) ws.send(JSON.stringify({ type: "offline-stop" }));
  cleanupOfflineEars();
  updateOfflineEarsUi("Офлайн-слух выключен.");
  if (wakeEnabled && !speakingNow) startWakeListener();
}

if (els.offlineEarsBtn) {
  els.offlineEarsBtn.addEventListener("click", () => {
    if (offlineActive) stopOfflineEars();
    else startOfflineEars();
  });
}

// Закрытие страницы/перезагрузка — остановить стриминг на ядре.
window.addEventListener("beforeunload", () => {
  if (offlineActive && ws && ws.readyState === WebSocket.OPEN) {
    try { ws.send(JSON.stringify({ type: "offline-stop" })); } catch (_) {}
  }
});

// --- Вкладка «Погода»: виджет сейчас/по часам/на неделю, мой город,
//     геолокация, города наблюдения. Источник — wttr.in (без ключей). --------
let weatherGeoOn = false;

function requestWeather(city, geo) {
  if (!wsOpen()) return;
  const payload = { type: "weather" };
  if (geo) payload.geo = true;
  else if (city) payload.city = city;
  ws.send(JSON.stringify(payload));
}

function requestWeatherWatch(op, city, country) {
  if (!wsOpen()) return;
  ws.send(JSON.stringify({ type: "weather-watch", op: op || "list",
                           city: city || "", country: country || "" }));
}

function setWeatherGeoUi(on) {
  weatherGeoOn = Boolean(on);
  if (!els.weatherGeoBtn) return;
  els.weatherGeoBtn.textContent = weatherGeoOn
    ? "📍 Моё местоположение (вкл.)" : "📍 Моё местоположение";
  els.weatherGeoBtn.classList.toggle("is-active", weatherGeoOn);
}

function renderWeather(data) {
  if (data.geo_enabled !== undefined) setWeatherGeoUi(data.geo_enabled);
  const errRe = /не отвечает|не понял|ошибк|не включена|координаты/i;
  if (els.weatherStatus) {
    els.weatherStatus.textContent = data.ok ? "" : (data.summary || "");
    els.weatherStatus.classList.toggle("weather-error",
      !data.ok && errRe.test(data.summary || ""));
  }
  if (!els.weatherNowCard) return;
  if (!data.ok) {
    els.weatherNowCard.hidden = true;
    return;
  }
  els.weatherNowCard.hidden = false;
  const cur = data.current || {};
  const today = data.today || {};
  els.weatherNowTemp.textContent =
    (cur.temp !== undefined && cur.temp !== null) ? `${cur.temp}°` : "—";
  els.weatherNowCity.textContent = data.city || "";
  els.weatherNowDesc.textContent = cur.desc || "";
  const meta = [];
  if (cur.feels !== undefined && cur.feels !== null) meta.push(`ощущается как ${cur.feels}°`);
  if (cur.humidity) meta.push(`влажность ${cur.humidity}%`);
  if (cur.wind) meta.push(`ветер ${cur.wind} км/ч`);
  if (today.max !== undefined && today.max !== null) meta.push(`сегодня ${today.min}…${today.max}°`);
  els.weatherNowMeta.textContent = meta.join(" · ");

  els.weatherHourly.innerHTML = "";
  (today.hourly || []).forEach((h) => {
    const cell = document.createElement("div");
    cell.className = "weather-hour";
    const t = document.createElement("div");
    t.className = "weather-hour-t";
    t.textContent = h.t || "";
    const temp = document.createElement("div");
    temp.className = "weather-hour-temp";
    temp.textContent = (h.temp !== undefined && h.temp !== null) ? `${h.temp}°` : "—";
    const desc = document.createElement("div");
    desc.className = "weather-hour-desc muted";
    desc.textContent = h.desc || "";
    cell.appendChild(t);
    cell.appendChild(temp);
    cell.appendChild(desc);
    els.weatherHourly.appendChild(cell);
  });

  els.weatherDays.innerHTML = "";
  const dayNames = ["Сегодня", "Завтра", "Послезавтра"];
  (data.days || []).forEach((d, i) => {
    const row = document.createElement("div");
    row.className = "weather-day";
    const when = document.createElement("div");
    when.className = "weather-day-when";
    when.textContent = dayNames[i] || (d.date || "");
    const desc = document.createElement("div");
    desc.className = "weather-day-desc muted";
    desc.textContent = d.desc || "";
    const temps = document.createElement("div");
    temps.className = "weather-day-temps";
    temps.textContent = `${d.min}…${d.max}°`;
    row.appendChild(when);
    row.appendChild(desc);
    row.appendChild(temps);
    els.weatherDays.appendChild(row);
  });
}

function renderWeatherWatch(cities) {
  if (!els.weatherWatchList) return;
  els.weatherWatchList.innerHTML = "";
  const list = cities || [];
  if (!list.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Городов на наблюдении пока нет.";
    els.weatherWatchList.appendChild(p);
    return;
  }
  list.forEach((c) => {
    const chip = document.createElement("span");
    chip.className = "weather-chip";
    const label = document.createElement("button");
    label.type = "button";
    label.className = "weather-chip-show";
    label.textContent = c.country ? `${c.city}, ${c.country}` : (c.city || "");
    label.title = "Показать погоду этого города";
    label.addEventListener("click", () => {
      requestWeather(`${c.city}${c.country ? ", " + c.country : ""}`, false);
    });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "weather-chip-remove";
    remove.textContent = "✕";
    remove.title = "Убрать из наблюдения";
    remove.addEventListener("click", () => requestWeatherWatch("remove", c.city, ""));
    chip.appendChild(label);
    chip.appendChild(remove);
    els.weatherWatchList.appendChild(chip);
  });
}

if (els.weatherForm) {
  els.weatherForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const city = els.weatherCity.value.trim();
    setWeatherGeoUi(false);
    els.weatherStatus.textContent = city ? "Смотрю погоду…" : "";
    requestWeather(city, false);
  });
}

if (els.weatherWatchForm) {
  els.weatherWatchForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const city = els.weatherWatchCity.value.trim();
    const country = els.weatherWatchCountry.value.trim();
    if (!city) return;
    requestWeatherWatch("add", city, country);
    els.weatherWatchCity.value = "";
    els.weatherWatchCountry.value = "";
  });
}

if (els.weatherGeoBtn) {
  els.weatherGeoBtn.addEventListener("click", () => {
    if (weatherGeoOn) {
      setWeatherGeoUi(false);
      if (wsOpen()) ws.send(JSON.stringify({ type: "weather-geo", enabled: false }));
      return;
    }
    if (!navigator.geolocation) {
      els.weatherStatus.textContent = "Браузер не поддерживает геолокацию — укажите город вручную.";
      return;
    }
    els.weatherStatus.textContent = "Прошу разрешение на геолокацию…";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setWeatherGeoUi(true);
        if (wsOpen()) {
          ws.send(JSON.stringify({ type: "weather-geo",
                                   lat: pos.coords.latitude,
                                   lon: pos.coords.longitude,
                                   enabled: true }));
        }
        els.weatherStatus.textContent = "";
      },
      () => {
        els.weatherStatus.textContent =
          "Геолокация не разрешена — укажите город вручную.";
      },
      { timeout: 10000, maximumAge: 300000 });
  });
}

// --- «Руки» (tool-calling): экран умений и подтверждения -------------------
let currentToolConfirmId = "";

function sendToolConfig(toolId, enabled, ask) {
  if (!wsOpen()) return;
  ws.send(JSON.stringify({ type: "tools-config", id: toolId,
                           enabled: !!enabled, ask: !!ask }));
}

function renderTools(tools) {
  if (!els.toolsList) return;
  els.toolsList.innerHTML = "";
  const list = tools || [];
  let enabledCount = 0;
  list.forEach((t) => {
    if (t.enabled) enabledCount += 1;
    const row = document.createElement("div");
    row.className = "tool-row" + (t.enabled ? "" : " is-off");
    row.dataset.tool = t.id;

    const main = document.createElement("div");
    main.className = "tool-main";
    const head = document.createElement("div");
    head.className = "tool-head";
    const title = document.createElement("span");
    title.className = "tool-title";
    title.textContent = t.title || t.id;
    head.appendChild(title);
    if (t.dangerous) {
      const badge = document.createElement("span");
      badge.className = "badge tool-danger-badge";
      badge.textContent = "опасное";
      head.appendChild(badge);
    }
    const desc = document.createElement("p");
    desc.className = "tool-desc muted";
    desc.textContent = t.description || "";
    main.appendChild(head);
    main.appendChild(desc);
    row.appendChild(main);

    const controls = document.createElement("div");
    controls.className = "tool-controls";

    const toggleLabel = document.createElement("label");
    toggleLabel.className = "tool-toggle-label";
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.checked = !!t.enabled;
    toggle.addEventListener("change", () => sendToolConfig(t.id, toggle.checked, askEl.checked));
    toggleLabel.appendChild(toggle);
    toggleLabel.appendChild(document.createTextNode(" включено"));

    const askLabel = document.createElement("label");
    askLabel.className = "tool-ask-label";
    const askEl = document.createElement("input");
    askEl.type = "checkbox";
    askEl.checked = !!t.ask;
    askEl.disabled = !toggle.checked;
    askEl.addEventListener("change", () => sendToolConfig(t.id, toggle.checked, askEl.checked));
    askLabel.appendChild(askEl);
    askLabel.appendChild(document.createTextNode(" спрашивать разрешение"));
    toggle.addEventListener("change", () => { askEl.disabled = !toggle.checked; });

    controls.appendChild(toggleLabel);
    controls.appendChild(askLabel);
    row.appendChild(controls);

    if (t.requirement) {
      const req = document.createElement("div");
      req.className = "tool-requirement";
      req.textContent = t.requirement;
      row.appendChild(req);
    }
    els.toolsList.appendChild(row);
  });
  if (els.toolsCount) {
    els.toolsCount.textContent = list.length ? `включено: ${enabledCount} из ${list.length}` : "";
  }
}

function showToolConfirm(data) {
  if (!els.toolConfirmCard) return;
  currentToolConfirmId = data.id || "";
  els.toolConfirmText.textContent = data.question || "Разрешить выполнение умения?";
  els.toolConfirmCard.hidden = false;
}

function hideToolConfirm() {
  currentToolConfirmId = "";
  if (els.toolConfirmCard) els.toolConfirmCard.hidden = true;
}

function answerToolConfirm(approved) {
  if (!currentToolConfirmId || !wsOpen()) { hideToolConfirm(); return; }
  ws.send(JSON.stringify({ type: "tool-confirm-answer", id: currentToolConfirmId,
                           approved: !!approved }));
  hideToolConfirm();
}

if (els.toolConfirmYes) {
  els.toolConfirmYes.addEventListener("click", () => answerToolConfirm(true));
}
if (els.toolConfirmNo) {
  els.toolConfirmNo.addEventListener("click", () => answerToolConfirm(false));
}

function connect() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(proto + "//" + location.host + withToken("/core/stream"));
  ws.addEventListener("open", () => setConn(true));
  ws.addEventListener("close", () => { setConn(false); setTimeout(connect, 2000); });
  ws.addEventListener("error", () => setConn(false));
  ws.addEventListener("message", (ev) => {
    try { handleServerMessage(JSON.parse(ev.data)); } catch (_) {}
  });
}

// Task panel renderers
function renderTaskPlan(task) {
  if (!els.taskPlanPanel) return;
  if (!task.plan || !task.plan.length) {
    els.taskPlanPanel.innerHTML = "<p class=\"muted\">План пока не составлен.</p>";
    return;
  }
  els.taskPlanPanel.innerHTML = "";
  task.plan.forEach((step, i) => {
    const div = document.createElement("div");
    div.className = "task-plan-step" + (step.done ? " is-done" : "") + (step.current && !step.done ? " is-current" : "");
    div.innerHTML = "<div class=\"task-plan-step-num\">" + (step.done ? "✓" : (i + 1)) + "</div><div class=\"task-plan-step-content\"><div class=\"task-plan-step-action\">" + escapeHtml(step.action || "") + "</div><div class=\"task-plan-step-status muted\">" + escapeHtml(step.status || "") + "</div></div>";
    els.taskPlanPanel.appendChild(div);
  });
}

function renderTaskJournal(task) {
  if (!els.taskJournalPanel) return;
  if (!task.journal || !task.journal.length) {
    els.taskJournalPanel.innerHTML = "<p class=\"muted\">Журнал пуст.</p>";
    return;
  }
  els.taskJournalPanel.innerHTML = "";
  task.journal.forEach((entry) => {
    const div = document.createElement("div");
    div.className = "task-journal-entry";
    const time = entry.ts ? new Date(entry.ts * 1000).toLocaleTimeString("ru-RU") : "";
    div.innerHTML = "<div class=\"task-journal-entry-header\"><span class=\"task-journal-step\">Шаг " + (entry.step || "—") + "</span><span class=\"task-journal-time muted\">" + time + "</span><span class=\"task-journal-type\">" + escapeHtml(entry.type || "log") + "</span></div><div class=\"task-journal-content\">" + escapeHtml(entry.text || "") + "</div>";
    els.taskJournalPanel.appendChild(div);
  });
  els.taskJournalPanel.scrollTop = els.taskJournalPanel.scrollHeight;
}

function renderTaskResults(task) {
  if (!els.taskResultsPanel) return;
  const files = (task.results && task.results.files) || [];
  if (!files.length) {
    els.taskResultsPanel.innerHTML = "<p class=\"muted\">Результатов пока нет.</p>";
    return;
  }
  els.taskResultsPanel.innerHTML = "";
  files.forEach((file) => {
    const div = document.createElement("div");
    div.className = "task-result-file";
    const info = document.createElement("div");
    info.className = "task-result-file-info";
    const name = document.createElement("div");
    name.className = "task-result-file-name";
    name.textContent = file.title || file.name || "Файл";
    const meta = document.createElement("div");
    meta.className = "task-result-file-meta muted";
    meta.textContent = [file.type, file.size].filter(Boolean).join(" · ");
    info.appendChild(name);
    info.appendChild(meta);

    const actions = document.createElement("div");
    actions.className = "task-result-file-actions";
    if (file.type === "папка") {
      const note = document.createElement("span");
      note.className = "muted";
      note.textContent = "папка";
      actions.appendChild(note);
    } else {
      const url = taskFileUrl(task.id, file.path || file.name || "");
      const open = document.createElement("a");
      open.className = "btn btn-primary btn-sm";
      open.href = url;
      open.target = "_blank";
      open.rel = "noopener";
      open.textContent = "Открыть";
      const save = document.createElement("a");
      save.className = "btn btn-ghost btn-sm";
      save.href = url;
      save.download = file.name || "result";
      save.textContent = "Сохранить";
      actions.appendChild(open);
      actions.appendChild(save);
    }
    div.appendChild(info);
    div.appendChild(actions);
    els.taskResultsPanel.appendChild(div);
  });
}

function taskFileUrl(taskId, name) {
  return withToken("/api/tasks/" + encodeURIComponent(taskId || "") +
    "/file?name=" + encodeURIComponent(name || ""));
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function sendNewTask() {
  const goal = els.newTaskGoal.value.trim();
  const project = els.newTaskProject.value.trim();
  if (!goal) {
    els.newTaskError.textContent = "Опишите цель задачи.";
    els.newTaskError.hidden = false;
    return;
  }
  if (!wsOpen()) {
    els.newTaskError.textContent = "Нет связи с ядром.";
    els.newTaskError.hidden = false;
    return;
  }
  ws.send(JSON.stringify({ type: "task-start", goal: goal, project: project || null, settings: taskSettings }));
  closeNewTaskModal();
}

// Event handlers
if (els.newTaskBtn) {
  els.newTaskBtn.addEventListener("click", () => openNewTaskModal(null));
}
if (els.newTaskCancel) {
  els.newTaskCancel.addEventListener("click", closeNewTaskModal);
}
if (els.newTaskForm) {
  els.newTaskForm.addEventListener("submit", (e) => { e.preventDefault(); sendNewTask(); });
}
if (els.taskSettingsBtn) {
  els.taskSettingsBtn.addEventListener("click", openTaskSettingsModal);
}
if (els.taskCloseBtn) {
  els.taskCloseBtn.addEventListener("click", () => {
    if (els.taskDetail) els.taskDetail.hidden = true;
  });
}
if (els.taskStopBtn) {
  els.taskStopBtn.addEventListener("click", () => {
    if (taskData) stopTask(taskData.id);
  });
}
if (els.taskConfirmYes) {
  els.taskConfirmYes.addEventListener("click", () => answerTaskConfirm(true));
}
if (els.taskConfirmNo) {
  els.taskConfirmNo.addEventListener("click", () => answerTaskConfirm(false));
}
if (els.taskTabs) {
  els.taskTabs.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-task-tab]");
    if (btn) switchTaskTab(btn.dataset.taskTab);
  });
}
if (els.taskSettingsCancel) {
  els.taskSettingsCancel.addEventListener("click", closeTaskSettingsModal);
}
if (els.taskSettingsForm) {
  els.taskSettingsForm.addEventListener("submit", (e) => {
    e.preventDefault();
    taskSettings.model = els.taskModel.value;
    taskSettings.checkerModel = els.taskCheckerModel.value;
    taskSettings.maxSteps = parseInt(els.taskMaxSteps.value, 10) || 80;
    taskSettings.maxBreaks = parseInt(els.taskMaxBreaks.value, 10) || 15;
    taskSettings.maxHelpers = parseInt(els.taskMaxHelpers.value, 10) || 4;
    taskSettings.budget = els.taskBudget.value;
    taskSettings.stepsPerHelper = parseInt(els.taskStepsPerHelper.value, 10) || 60;
    taskSettings.autoExecute = els.taskAutoExecute.checked;
    taskSettings.selfCheck = els.taskSelfCheck.checked;
    taskSettings.learn = els.taskLearn.checked;
    closeTaskSettingsModal();
  });
}

// Try buttons in help section
document.addEventListener("click", (e) => {
  const btn = e.target.closest(".try-btn");
  if (btn) {
    const presetId = btn.dataset.try;
    const preset = TASK_IDEAS.find((i) => i.id === presetId);
    if (preset) openNewTaskModal(preset);
  }
});

if (phoneEls.refresh) {
  phoneEls.refresh.addEventListener("click", loadPhonePair);
}
if (phoneEls.copy) {
  phoneEls.copy.addEventListener("click", copyPhoneLink);
}
if (phoneEls.cert) {
  phoneEls.cert.addEventListener("click", downloadPhoneCert);
}

// Service worker нужен только телефону: на компьютере (127.0.0.1)
// офлайн-оболочка не нужна, а кэш только мешал бы обновлениям.
if ("serviceWorker" in navigator && location.protocol === "https:") {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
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
    showView(hashView, titles[hashView] || "Диалог с Kora");
  }
  els.evDate.value = isoDay(new Date());
  selectedDay = isoDay(new Date());
  defaultReminderWhen();
  renderIdeas();
  connect();
})();

