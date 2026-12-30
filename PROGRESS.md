# PROGRESS.md — коммерческий ассистент (Bastet)

## 🎯 Концепция продукта
Коммерческий голосовой ИИ-ассистент (собственная разработка, метод «чистой комнаты», без кода эталона).
- **Рынки:** Испания, Латинская Америка, США
- **Главный язык релиза:** Испанский (ещё: английский, русский)
- **Язык разработки:** Русский (разработчик знает только его)
- **Принцип:** свой сервер, свой ключ, свои данные — никакой зависимости от облака эталона
- **Убрано:** поисковый движок (SearXNG/DuckDuckGo) — был ошибкой, удалён из кода и UI

## 📊 Этапы разработки (от нуля до релиза)

### [x] Этап 0 — Репозиторий и основа
- Отдельная папка `C:\Bastet_comercia\`, git init, первый коммит
- `.clinerules` — правила работы с проектом

### [x] Этап 1 — Скиллы Replica в Cline
- Установка и проверка навыков replica-*

### [x] Этап 2 — replica-recon (анализ эталона)
- Функциональное описание: `replica/recon.md`, `replica/features.csv`
- 21 экран / 12 потоков эталона проанализировано

### [x] Этап 3 — replica-architect (своя архитектура)
- Core + WebSocket + UI, git-память, allowlist-сеть
- `replica/architecture.md`, `replica/schema.sql`

### [x] Этап 3.5 — replica-design (своя дизайн-система)
- WCAG 38 пар — 0 фейлов AA
- `replica/design/`

### [x] Этап 4 — replica-build (все 9 экранов)
- F01 Диалог с Бастет (чат, WS, состояния orb)
- F02 Мозг (BYOK: OpenAI/Gemini/OpenRouter/DeepSeek/Groq/Mistral/Ollama/custom)
- F03 Напоминания (add/fire/repeat/chat/delete)
- F04 Календарь + Личные финансы
- F05 Память и душа (CRUD заметок, душа/конституция)
- F08 Задачи (фоновый движок, план/журнал/результаты)
- Голос и слух (браузерный Web Speech: диктовка, озвучка, перебивание)
- Smoke PASS

### [x] Этап 8.1 — Поставка клиентам
- ПК — основной канал, телефон — пульт по LAN (HTTPS + CA + токен, QR, PWA)

### [x] Этап 8.2 — Состав релиза 1
- Зафиксирован в `replica/release-scope.md`: 20 функций в релиз, 21 отложенная

### [x] Диалоговый режим (имя один раз → вопрос-ответ-вопрос)
- Коммит `d8f0a3a` pushed в origin/main
- `DIALOG_TIMEOUT_SEC = 60.0` (было 30с)
- Состояние `dialogue` не сбрасывается в `idle` после вопроса
- Ответы памяти и ошибок шлют `state: "dialogue"` вместо `state: "idle"`
- Клиентский таймер возврата к «жду имя» через 60с
- Авто-barge-in (перебивание без кнопок) — реализован, требует тестирования в браузере

### [x] Удаление поискового движка (SearXNG)
- Удалена из `app/core/server.py`: `_web_search()`, `set_searxng_url()`, `searxng` WS-кейс, `searxng_url` в hello, `_search_intent()`, fallback поиска в `handle_user_text`, `web_search` в `_execute_tool`
- Удалена из `app/core/brains.py`: SearXNG упоминание в key_hint, `web_search` инструмент в EchoBrain
- Удалена из `app/core/tools.py`: `web_search` ToolSpec
- Удалена из `app/ui/app.js`: `currentSearxngUrl`, `saveSearchEngineSettings()`, `loadSearchEngineSettings()`,事件监听тели, `case "searxng"`, `searxng_url` в hello, `collectionConfig` сеархенг, nav кнопка
- Удалена из `app/ui/index.html`: вся секция «Поисковый движок», nav-кнопка, конфиг-поле
- Обновлён `app/tools_smoke.py`: 9 → 8 умений, `web_search` убран из списка

## [-] В процессе
- [ ] Этап 5 — replica-test / replica-diff: e2e и smoke готовы (29/29 PASS, 87/87 стабильность); осталось визуальное сравнение с `replica/clone-screens/`.
- [ ] Этап 6 — replica-brand + sweep: sweep расширен, история Git переписана, 0 нарушений; осталось ревью юриста.
- [ ] Этап 7 — Свои ассеты: иконки готовы; осталось аватар, 1 голос Piper, свои тексты.
- [ ] Этап 8 — Установщик: `app/desktop.py` готов, `run.bat` работает; осталось собрать Inno Setup .exe и протестировать на чистой Windows VM.

## [ ] Осталось сделать
- [ ] Этап 9 — Аналитика (опционально): PostHog MCP.
- [ ] Этап 10 — Юрист + запуск продаж.
- [ ] Тестирование диалогового режима в браузере (перебивание, таймаут 60с)
- [ ] Исправление дефекта интерфейса: после ответа появляется надпись «ж...» (требуется проверка через Playwright)

## Блокеры / открытые вопросы
- Файл `context-compact.md` не найден — PROGRESS.md составлен на основе `roadmap.md` и `projectbrief.md`.
- `server-err.log` содержит recurring ошибку `ModuleNotFoundError: No module named 'cryptography'` — сервер не стартует без этого модуля.
- Не протестировано в браузере: диалог, перебивание, авто-barge-in (нет доступа к браузеру у агента)