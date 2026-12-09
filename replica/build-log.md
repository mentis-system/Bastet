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
