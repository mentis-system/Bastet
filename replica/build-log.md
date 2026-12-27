# Build log — Bastet (clean-room)

One line per screen/step. Format: ID · date · status · what is missing · harder than expected.

- S10 MEMORY + SOUL (F05) · 2026-12-11 · done (first pass) ·
  core/state.py: memory_notes table (id/text/kind/source/supersedes_id/
  created_at/updated_at) with add/list/delete, supersede chain
  (memory_chain) and counts (total vs current); core/server.py: WS
  memory/memory-add/memory-delete/memory-soul, chat intents «запомни …»
  and «как менялось …», memory snapshot in hello, REST POST
  /api/test/clear (test-only: wipes memory/chat/events/money + soul and
  constitution, answers with the fresh snapshot and broadcasts it to every
  client) — e2e isolates through it instead of the WS memory-clear message.
  UI: memory screen with notes list, supersede chain rendering (old note
  stays visible struck-through), search, kind filter, soul + constitution
  card. Checks: smoke_test.py PASS (incl. new REST clear coverage),
  app/check_ui.py OK, app/tests/ui.spec.js 5/5 PASS and stable
  (--repeat-each=3 → 15/15 PASS). Harder than expected: two real flaky
  causes — page.goto racing the WebSocket handshake (ERR_ABORTED /
  ERR_CONNECTION_REFUSED) and a sequential broadcast() in server.py where
  one half-open socket delayed every live client by its 5 s timeout
  (now asyncio.gather). Also: the memory form submit rides the WebSocket,
  there is no REST endpoint for notes, so the test waits for the broadcast
  (list content / empty #soulStatus), never for a network response. The
  snapshot deliberately keeps superseded notes (the screen draws the
  chain); only counts.current excludes them.

- SHELL+S01/S02/S03 · 2026-12-09 · partial (vertical slice F01+F02 done) ·
  app shell with routing (chat/brain/stub views), widget orb states
  (idle/listening/thinking/speaking), text chat over WebSocket to core,
  brain provider cards (echo/subscription/byok/local probe), SQLite state.
  Missing: real voice loop (Vosk STT + Piper TTS), pywebview desktop shell,
  all other screens (calendar/money, memory, reminders, tasks), full
  backend. · Smoke test green: events user→thinking→speaking→reply→idle;
  Windows PowerShell blocks on long-running output, so smoke ran via
  Start-Process with redirect to files.
- VOICE (S05) · 2026-12-09 · partial (loop wiring done) ·
  core/voice.py: ears/voice providers behind interfaces (browser ears,
  Vosk ears, browser voice, Piper voice, none voice) with honest statuses;
  WS protocol heard/interrupted/voice-select/probe-voice; UI: mic dictation
  in composer, speak toggle + stop (barge-in), S05 screen with provider
  cards, model-dir config forms, mic/speak test. Browser Web Speech loop
  works today (Chrome/Edge; needs internet for recognition). Honest gap:
  vosk/piper-tts/pywebview wheels not installed on CPython 3.14 (pip in
  this venv produced no packages) — statuses say so; server path will use
  Python 3.11/3.12 where wheels exist. Real mic/audio path and Vosk/Piper
  synthesis need an actual model/machine test, not done here.
  Smoke PASS: hello carries voice statuses; heard turn with voice=none
  returns speak=False; voice-select round-trips. Headless Chrome: chat UI
  renders, script errors none observed (check console log). Harder than
  expected: PowerShell hangs on long-running foreground python output —
  redirect to UTF-16 files and read them instead.
- BRAIN BYOK presets (Cline-style) · 2026-12-09 · partial ·
  brains.py BYOK_PRESETS (openai/gemini/openrouter/deepseek/groq/mistral/
  ollama/custom): base_url + suggested model + key hint prefill; check()
  does a real GET /models; status carries preset/preset_label/key_set;
  server select_brain applies preset prefill; WS probe-byok (offloaded,
  saves nothing); hello carries brain_presets. UI S03: operator select
  with autofill, key hint, "Проверить ключ" fills the model datalist.
  Key stored only in local SQLite on the device. Smoke PASS incl.
  presets, probe-no-key honest failure (real HTTP 401 from operator),
  gemini preset select round-trip. Bug caught by smoke: ProviderStatus
  built without required state field crashed hello (WS closed silently).
- S05 Calendar + Money (F04) · 2026-12-09 · partial ·
  state.py: events/money_records tables (SQLite mirrors schema.sql),
  add/list/overlapping/delete events, add/list/delete money, period totals
  with by-category sums. server.py: planner_snapshot (month grid + period
  range day/week/month/year), event-add with overlap detection ->
  pending queue (confirm/cancel), event-delete, money-add (amount text ->
  kopecks, category allowlist), money-delete; WS planner/planner-pending/
  event-ok broadcast; hello carries planner. UI #planner: Monday-first
  month grid with per-day counts, day list with undo, new-event form,
  pending confirm card, money totals/balance, category bars, period
  tabs, money form. Smoke PASS incl. conflict->pending->confirm,
  totals/balance, undo, bad-amount error. Screenshot shot-planner.png:
  Dec 2026 grid, 2 events on the 10th, income 1 000 ₽ over the month.
  Missing: voice add by phrase (needs brain parsing, stage backend),
- VOICE settings + MONEY multi-currency (F04/F01) · 2026-12-09 · partial ·
  Browser voice settings card on the S05 voice screen: language (ru/en/de/es/fr/pl/uk/kk),
  system voice picker (speechSynthesis.getVoices), rate/pitch/volume sliders, test phrase,
  interim + auto-send toggles; persisted in localStorage (bastet-voice-settings), applied
  to speak() and startListening(). Money is multi-currency now: currency select
  (USD/EUR default-first + GBP/CHF/PLN/CZK/HUF/SEK/NOK/DKK/AED/TRY/UAH/KZT/RUB),
  per-record currency stored in minor units, totals grouped by_currency (never
  cross-summed), currency filter tabs (ALL + present currencies), European amount
  format 1.234,56 parsed. WS probe of the live server: hello.planner.currency=ALL,
  RUB legacy rows kept, EUR add/delete round-trip OK. Quick state/server checks PASS;
  full smoke_test.py got slow on this machine (network probes) - multi-currency
  assertions added to smoke for a full run later. Parser bug fixed en route: comma
  was replaced before the European-format branch, so 1.234,56 was rejected.
  Missing: their exact per-tab layout (clean-room: only our recon description is
  available; owner's text walkthrough of each tab would help), offline Vosk/Piper
  settings beyond paths (same wheels gap), iOS shell.
  recurrence, budgets as plans beyond 'plan' kind.
- HANDS thin slice (tool-calling, release-1 #5/#13/#14) · 2026-12-26 · done ·
  New `app/core/tools.py`: registry of 9 abilities (money_add, reminder_set,
  task_add, calendar_list, note_save, client_note + safe calc, weather,
  web_search) with OpenAI-style JSON-schema parameters, dangerous/ask flags,
  owner settings in `tools_config` (enabled/ask per ability). Brains:
  `BrainReply.tool_calls`; ByokBrain/LocalBrain send `tools`+`tool_choice`
  and parse tool_calls (Ollama /api/chat + OpenAI /v1); EchoBrain has a
  deterministic keyword fallback so the demo works without a key. Server:
  `_execute_tool` writes into the same state tables as the screens (new
  `client_notes` table for CRM-lite), owner confirmation via WS
  `tool-confirm`/`tool-confirm-answer` (same pattern as F08 task confirm,
  180 s timeout = decline), `tool-executed` events + instant screen refresh
  (planner/reminders/memory/tasks); echo replies use a server-side Russian
  summary, real brains get a second composing call. Safe calc via ast
  whitelist; weather via wttr.in; web_search via SearXNG (setting
  `searxng_url`) or DuckDuckGo HTML fallback. UI: real «Руки» screen
  (#view-hands) replaces the red stub — toggles, «спрашивать разрешение»
  checkboxes, «опасное» badge, requirement plates; confirmation card in the
  chat view. Tests: new `app/tools_smoke.py` 5/5 PASS (registry in hello,
  calc without confirm, expense -> confirm -> money record with category
  guess, owner decline -> nothing written, disabling an ability), existing
  smoke_test.py PASS, check_ui.py OK (hands view registered, 30 stubs left).
  Missing vs prototype: the other ~68 abilities (media/system/communication/
  AI-generation groups), SearXNG field on the screen (setting exists in DB),
  voice-owner gating (security screen, release-1 #4).
- WEATHER card on the planner · 2026-12-26 · done ·
  Owner asked for a weather tab; placed it as a card at the top of the
  planner screen (no new nav section). Same keyless wttr.in source as the
  weather ability: new WS message `weather` {city?} -> Core.weather_request
  (city falls back to the saved `weather_city` setting, saved on use,
  15-minute in-memory cache so wttr.in is not hit on every glance); hello
  carries `weather_city` to prefill the input. UI: city input + «Показать»
  button in #view-planner, auto-refresh request when the planner opens,
  honest error text in red when the source is down. Tests: tools_smoke.py
  scenario 6 (WS round-trip + cache + saved city, wttr.in patched — no
  network) 6/6 PASS; live probe on the running server returned real London
  weather. check_ui.py OK, node --check OK.
- WEATHER tab (owner request, supersedes the planner card) · 2026-12-26 ·
  done · Owner asked for a dedicated menu tab, widget-style: now + today
  hourly + 3 days, «мой город» (city + country), browser geolocation
  toggle, and a watchlist of cities (city + country). Planner card removed.
  Server: `_wttr_fetch`/`_weather_detail` (j1 → current/today.hourly(8)/
  days(3), ru descriptions), per-location 15-min cache, WS `weather`
  {city?, geo?}, `weather-geo` {lat, lon, enabled} (coords saved, wttr.in
  accepts "lat,lon"), `weather-watch` {op add|remove|list} stored in
  settings `weather_watch`; hello carries weather_city/weather_watch/
  weather_geo. UI: nav item «Погода», section #view-weather with three
  cards (мой город + geo button / big-temp widget + hourly strip + day
  rows / watchlist chips with show + remove), chip click loads that city.
  Tests: tools_smoke.py scenario 6 extended (structured widget answer,
  cache, watch add/remove, geo save + reuse; wttr.in patched) 6/6 PASS;
  live probe returned real Moscow weather (-2°C, 8 hourly slots, 3 days).
  check_ui.py OK, node --check OK.
- PIPER voices on demand (owner decision: don't ship voices in the app) ·
  2026-12-27 · done · New `app/core/piper_voices.py`: catalog of 6 free
  rhasspy/piper-voices (MIT repo) in male+female pairs — ru_RU natasha/
  dmitri, es_ES carlfm/davefx, en_US ljspeech/joe, all medium (~60 MB);
  atomic downloader (.part -> verify size -> rename) with progress
  callback. Server: WS `piper-voices` (catalog + installed flag per voice,
  dir = piper_voices_dir setting or models/piper) and `piper-download`
  (started/progress%/done/error broadcasts, duplicate-download guard,
  auto catalog+voice refresh after success). UI: «Доступные голоса Piper:»
  block inside the Piper card of the Voice tab — rows with name/gender/
  language/quality/size and «Скачать» / «Скачан ✓» / live percent buttons;
  catalog requests when the Voice tab opens. brand_sweep allowlist:
  huggingface.co. Tests: tools_smoke.py scenario 8 (catalog shape, male+
  female pair per language, unknown-voice error) 8/8 PASS; live probe on
  the running server listed all 6 with correct installed flags (carlfm
  missing — downloadable). URL mechanism verified via urllib range read
  (302 -> CDN, 200). check_ui.py OK, node --check OK.
- VOSK models on demand (symmetric to Piper voices) · 2026-12-27 · done ·
  Owner asked whether the Vosk card is ready and will get a download
  button — it wasn't, so it now is. New `app/core/vosk_models.py`:
  catalog of 3 official light Vosk models (Apache 2.0, alphacephei.com) —
  ru (vosk-model-small-ru-0.22, 45M), es (vosk-model-small-es-0.42),
  en-US (vosk-model-small-en-us-0.15); atomic downloader (zip .part ->
  extract -> verify conf/model.conf or am/ -> remove archive) with
  progress. Server: WS `vosk-models` (catalog + installed flag) and
  `vosk-download` (started/progress%/done/error, duplicate guard); on
  success the model path is auto-saved when `vosk_model_dir` is empty and
  `_build_voice` re-runs, so offline ears work immediately without
  «Сохранить путь»; `_build_voice` also auto-detects the first installed
  model on every start when no path is set. UI: «Доступные модели Vosk:»
  block in the Vosk card of the ears tab, same row/button pattern as
  Piper; done state fills the path input. brand_sweep allowlist:
  alphacephei.com. Tests: tools_smoke.py scenario 9 (catalog shape,
  unknown-model error) 9/9 PASS; live probe: ru model installed=True,
  vosk ears status connected with auto-detected path; all 3 URLs verified
  via urllib (200 + zip magic). check_ui.py OK, node --check OK.
- WAKE-WORD «Бастет всегда на слуху» (owner request, browser contour) ·
  2026-12-27 · done · Owner: listen not only on the mic button — wake when
  called by name. Widget gains an «Имя: вкл/выкл» button (persisted in
  localStorage `bastet-wake`, restored + auto-started on next load). A
  separate continuous Web Speech listener waits for «бастет»/«bastet»; on
  detection: soft sine beep (Web Audio, no voice), state «слушаю»; a
  command in the same phrase («Бастет, запиши расход 40») is sent
  immediately, a bare name starts the normal command recognition and after
  the reply the listener returns to waiting. Self-wake impossible: the
  listener pauses while Bastet speaks (browser or server audio) and
  resumes after. Manual mic button pauses/resumes the listener (no double
  recognition). Fatal mic errors disable waiting with an honest message;
  Chrome ends continuous recognition after silence — the listener restarts
  with a 400 ms delay. Checks: node --check OK, check_ui OK, tools_smoke
  9/9 PASS. Mic cannot be automated — live checklist handed to the owner.
- Voice fixes round 3 (owner report: Vosk «Не настроен» despite a downloaded
  model; mic flicker also on the MANUAL button) · 2026-12-27 · done ·
  (1) Vosk: the owner had saved the placeholder path `C:\models\...` from the
  input hint while the real model lives in `models/vosk/` — `_build_voice`
  now falls back to the first actually-installed model whenever the
  configured `vosk_model_dir` is empty OR missing on disk; VoskEars.status
  names the missing folder honestly. Live probe: vosk ears connected with
  the real path despite the broken saved one. (2) Mic flicker on the manual
  button: startListening now tags every instance with an epoch (dead
  instances' handlers are ignored), silently retries up to 2x when an
  instance dies <1.5 s (mic conflict / service hiccup), and the manual mic
  waits 400 ms after pausing the wake listener before starting (the engine
  needs time to release the mic). tools_smoke 9/9 PASS, node --check OK.
  Honest caveat given to the owner: Vosk provider being "connected" does
  NOT mean offline listening works yet — there is still no browser-mic →
  server audio streaming pipeline; that is the next big voice-sprint step
  (offline wake-word + offline ears).
- OFFLINE EARS pipeline (mic → WebSocket → Vosk + wake-word) · 2026-12-27 ·
  done · The fix the owner approved after root-cause analysis: browser Web
  Speech was a dead end for wake-word/offline (instance conflicts →
  "aborted", internet required), and selecting Vosk never routed the mic
  anywhere — the streaming pipeline simply did not exist (the orphaned
  pcm-worklet.js was its only half-built piece). New `core/offline_ears.py`:
  per-connection OfflineEarsSession — worker thread feeding Vosk
  KaldiRecognizer with browser PCM frames, energy gate for silence
  (saves CPU), Vosk endpointing (AcceptWaveform=True) cuts utterances,
  state machine idle(wait «Бастет») → command(10 s timeout, extended while
  speech is heard) → idle; fuzzy wake regex (catches «бастед», «баcтет»);
  commands go through the normal handle_user_text(source="voice") path.
  Server: binary WS frames routed to the session; `offline-start`/`offline-stop`;
  Vosk model loaded once per server and shared; hello carries an honest
  `offline_ears` availability info. UI: the orphaned pcm-worklet.js is now
  wired up (with 48→16 kHz linear resampling fallback for browsers that
  refuse a 16 kHz AudioContext), «Офлайн-слух: вкл» button in the Vosk card,
  live status line (partial/wake/command/timeout), streaming pauses while
  Bastet speaks (no self-hearing), manual mic button and browser wake-word
  yield to the core (one mic consumer at a time), beforeunload stops the
  session. Tests: tools_smoke.py scenario 10 (honest error without vosk
  package, wake_extract unit checks, binary frame without session does not
  crash) 10/10 PASS; live probe on .venv312 (vosk present): hello
  available=True with the real model path, offline-start → ready (real
  model load), silence frames absorbed, offline-stop → stopped, server
  healthy afterwards. Mic path itself is owner-tested (live checklist).
- DIALOGUE WINDOW after the answer (owner: «one question-one answer is not
  enough, I want a conversation; check what timing others use») · 2026-12-27 ·
  done · Industry reference from knowledge: Google Assistant ~5–8 s and
  Alexa ~8 s follow-up context, Siri continuous-conversation ~30 s+ until
  «stop», ChatGPT Voice fully continuous. Chosen default: 30 s (owner asked
  30–60; 60 doubles the risk of background TV speech being taken as a
  command), configurable via the `offline_dialog_timeout` setting (3–300 s).
  OfflineEarsSession gains a third state: idle → command → dialogue. When
  the client finishes speaking the reply (browser TTS onend, server-audio
  onended, or immediately when voice is off) it sends `offline-dialog-open`;
  the session opens a window: any final utterance (with or without the name)
  becomes the next command, the window extends while speech is heard, and on
  expiry emits `dialog_timeout` → UI returns to «Жду имя „Бастет“…». Each
  new answer re-opens the window the same way. rec_factory injection added
  for tests. Tests: tools_smoke.py scenario 10b (state machine on a fake
  recognizer: wake → command → dialog_open → follow-up without name →
  dialog_timeout) 10b PASS, full suite PASS; live probe on .venv312:
  offline-start → ready → offline-dialog-open → dialog_open(30 s) → stopped.
- WAKE-WORD reliability + owner items 1&2 (speech-text cleaning, listening
  indicator) · 2026-12-27 · done · Owner: «dialogue stopped working,
  reacts very poorly to «Бастет»; do items 1 (clean asterisks/slashes from
  speech) and 2 (red mic button while she listens); check the «Бастет»
  trigger». Built a LIVE probe (synth speech with Piper → PCM 16k → real
  Vosk over WebSocket, no microphone needed) — it exposed the root cause:
  «Бастет» is NOT in the VoskSmall-ru vocabulary, so free recognition maps
  it to similar known words (баскет/бастер/бас те/мастиот — varies per run).
  Tested the «Vosk grammar» hypothesis and REJECTED it: with a wake-word
  grammar Vosk returns [unk] for everything (the words are absent from the
  model vocabulary). Fixes: (1) WAKE_RE now catches the family of audible
  variants (бастет/баскет/бастер/бастиет/вастет/пастет) but NOT баскетбол
  (negative lookahead (?!бол)) and NOT мастер (м not in the first-position
  class). (2) Partial-result wake: the name in an intermediate result wakes
  immediately (Vosk's endpoint lags). (3) Command-phase guards: a bare name
  or a single-word fragment (<2 meaningful words) is NOT delivered to the
  brain. (4) Items 1&2: _clean_for_speech (server, before Piper/pyttsx3) +
  cleanForSpeech (client, browser TTS) strip markdown (asterisks, slashes,
  hashes, list bullets, links) from synthesized speech — chat keeps the
  original; the mic button stays red while offline ears are active. Tests:
  tools_smoke scenario 10 extended (regex variants True/False) + new 10d
  (partial-wake; name-only & fragment not delivered; «какая погода»
  delivered) PASS; full smoke_test PASS; live probe: «Бастет раз два три»
  → wake + command «раз два три» (name stripped). Honest limitation: the
  ISOLATED «Бастет» via VoskSmall is still not 100% (rare name absent from
  the vocabulary); the phrase «Бастет <command>» is reliable via partial-
  wake. A dedicated wake-word detector (openWakeWord) is the next step for
  100% isolated-name reliability — pending owner's go-ahead.
