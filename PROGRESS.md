# PROGRESS.md — коммерческий ассистент (Bastet)

Источник: `projectbrief.md`, `roadmap.md` (файл `context-compact.md` не найден в репозитории — составлено на основе доступной документации).

## [x] Сделано
- [x] Этап 0 — Репозиторий: отдельная папка на ПК, git init, первый коммит банка.
- [x] Этап 1 — Скиллы Replica в Cline: установка и проверка.
- [x] Этап 2 — replica-recon: функциональное описание эталона, `replica/recon.md`, `replica/features.csv` готовы.
- [x] Этап 3 — replica-architect: своя архитектура Core+WebSocket+UI, git-память, allowlist-сеть; `replica/architecture.md`, `replica/schema.sql`.
- [x] Этап 3.5 — replica-design: своя дизайн-система с нуля, WCAG 38 пар — 0 фейлов AA, `replica/design/`.
- [x] Этап 4 — replica-build: все 9 настоящих экранов собраны (F01 Диалог, F02 Мозг, F03 Напоминания, F04 Календарь+финансы, F05 Память и душа, F08 Задачи, Голос и слух). Вертикальный срез F01+F02 готов. Smoke PASS.
- [x] Этап 8.1 — Поставка клиентам: ПК основной канал, телефон — пульт по LAN, Android релиз 2.
- [x] Этап 8.2 — Состав релиза 1 зафиксирован (`replica/release-scope.md`).
- [x] Диалоговый режим: имя один раз, вопрос-ответ-вопрос, таймаут 60с (коммит `d8f0a3a`, pushed в origin/main)
  - `app/core/offline_ears.py`: `DIALOG_TIMEOUT_SEC = 60.0`, состояние `dialogue` не сбрасывается в `idle`
  - `app/core/server.py`: ответы памяти и ошибок шлют `state: "dialogue"` вместо `state: "idle"`
  - `app/ui/app.js`: клиентский таймер `dialogueClientTimer` (60с), `sendDialogOpen()` всегда, авто-barge-in без кнопок
  - `app/ui/app.js`: `stopSpeaking()` останавливает `currentAudio` и `bargeInRecognition`, вызывает `resumeWakeAfterSpeech()`

## [-] В процессе
- [ ] Этап 5 — replica-test / replica-diff: e2e и smoke готовы (29/29 PASS, 87/87 стабильность); осталось визуальное сравнение с `replica/clone-screens/`.
- [ ] Этап 6 — replica-brand + sweep: sweep расширен, история Git переписана, 0 нарушений; осталось ревью юриста.
- [ ] Этап 7 — Свои ассеты: иконки готовы; осталось аватар, 1 голос Piper, свои тексты.
- [ ] Этап 8 — Установщик: `app/desktop.py` готов, `run.bat` работает; осталось собрать Inno Setup .exe и протестировать на чистой Windows VM.

## [ ] Осталось сделать
- [ ] Этап 9 — Аналитика (опционально): PostHog MCP.
- [ ] Этап 10 — Юрист + запуск продаж.
- [ ] Исправление дефекта интерфейса: после ответа появляется надпись «ж...» (требуется проверка через Playwright на http://localhost:8080).

## Блокеры / открытые вопросы
- Файл `context-compact.md` не найден — PROGRESS.md составлен на основе `roadmap.md` и `projectbrief.md`.
- `server-err.log` содержит recurring ошибку `ModuleNotFoundError: No module named 'cryptography'` — сервер не стартует без этого модуля.