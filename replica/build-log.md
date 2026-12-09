# Build log — Bastet (clean-room)

One line per screen/step. Format: ID · date · status · what is missing · harder than expected.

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
