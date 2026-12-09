# Component specs — Bastet (по recon.md, визуал и тексты свои)

Формат: variants / sizes / states / tokens / a11y / used on.
Общее: все интерактивные элементы — мин. высота 44px (touch), фокус — кольцо
2px `focus-ring` (см. tokens.css), reduced-motion уважается. Тексты пустых
состояний и подсказки пишем своими словами.

## Button
  variants  primary, secondary, ghost, danger
  sizes     sm 32px, md 40px, lg 48px
  states    default, hover, active, focus-visible (2px ring, focus-ring), disabled, loading
  tokens    primary: bg accent, text on-accent; secondary: bg surface-2, text text; radius md, font sm/600
  a11y      настоящий <button>; loading сохраняет подпись для скринридера (aria-busy)
  used on   S02, S05, S08, S11, S16, виджет Да/Нет

## ConfirmYesNo (подтверждение рискованного действия)
  variants  inline (в виджете/чате), modal
  states    ожидание ответа, голосовой ответ («да/нет»), тайм-аут без ответа, отменено
  tokens    Да = primary, Нет = secondary; modal: bg overlay 60%, surface card, shadow pop, radius lg
  a11y      фокус в модалке на «Нет» (безопасный вариант); Esc = Нет; aria-live объясняет, что спрашивает ассистент
  used on   S01, S05 (запись денег/встречи), S08, S11

## WidgetOrb (виджет: аватар + орбита задачи)
  variants  idle-аватар, орбита задачи вокруг
  states    idle, listening (пульсация кольца), thinking (точки), speaking (волна), task (орбита шагов), waiting (ждёт Да/Нет)
  tokens    ядро — avatar_refs персонажа (свои ассеты); кольцо: accent-strong (listening), text-muted (idle), success (done), warning (waiting)
  a11y      кнопка «спрячься» с клавиатуры; состояние — sr-only текст; reduced-motion гасит пульсацию
  used on   S01, S07

## MicButton («позвать» / микрофон)
  variants  имя (клик), микрофон, «спрячься»
  states    active (слушает), busy (болтает — тап = перебить), disabled (нет микрофона), error (доступ запрещён → подсказка)
  tokens    иконки Lucide (mic/mic-off/eye-off); active: bg accent-strong, text on-accent; radius pill
  a11y      aria-label с состоянием; перебивание кликом, не только голосом
  used on   S01, S02

## ChatThread (лента чата)
  variants  текст, голос (транскрипт), картинка, схема/диаграмма
  states    пуста (своя подсказка), заполнена, streaming, error (мозг недоступен → предложить подписку/локально)
  tokens    пользователь: bg accent, text on-accent, radius lg; ассистент: bg surface-2, text text; font sm/base
  a11y      aria-live="polite"; картинки — с alt-текстом от модели
  used on   S02

## ChatComposer (ввод)
  variants  текст + голос, вложения (фото)
  states    default, listening (диктовка), disabled (мозг не выбран), error (файл не принят)
  tokens    bg surface, border border-input, radius pill; настоящий <input>/<textarea>
  a11y      Enter — отправить, Shift+Enter — новая строка; горячие клавиши — sr-only подсказка
  used on   S02

## ProviderCard (мастер выбора мозга, S03)
  variants  подписка вендора, BYOK-облако, локальный рантайм (Ollama/llama.cpp/LM Studio/vLLM)
  states    not-configured, searching, found, connected, error (ключ неверен / рантайм не отвечает)
  tokens    card: bg surface, border, radius lg, shadow card; статус — точка success/warning/danger + текст
  a11y      radio-группа; ошибка текстом, не только цветом; ключ — type=password, хранится только в state/
  used on   S03 (F02)

## Toggle (тумблер возможности)
  variants  on/off
  states    default, hover, focus-visible, disabled (зависит от другой настройки), loading
  tokens    on: bg accent; off: bg surface-2 + border-input; knob: bg text
  a11y      role=switch, aria-checked; подпись всегда видимым текстом
  used on   S04

## SearchField (поиск настроек)
  variants  default
  states    empty (placeholder своим текстом), typing, no-results (своими словами)
  tokens    bg surface, border-input, radius md, иконка Lucide search
  a11y      label sr-only; фильтрация по мере ввода
  used on   S04

## CalendarMonth / MoneyPanel (S05)
  variants  месяц-сетка, список дня, график периода
  states    empty (своя подсказка), filled, period (день/неделя/месяц/год), conflict (пересечение → предупреждение + ConfirmYesNo)
  tokens    доход: success, расход: danger, план: text-muted; день с событиями — точка accent-strong; суммы — mono

## StepMap (карта шагов задачи) + Journal
  variants  орбита/круг, дорожка-схема
  states    queued, running (шаг N из M), waiting-confirm (Да/Нет), done, failed (журнал раскрывается)
  tokens    текущий: accent-strong; выполнен: success; ожидание: warning; журнал: mono xs, bg surface-2
  a11y      role=progressbar с текстом «шаг N из M»; журнал — списком для скринридера
  used on   S07, S08 (F08)

## TaskList
  variants  список задач
  states    empty, queued, running, waiting, done, failed
  tokens    строки: bg surface, radius md; статус-чип по role-цветам
  a11y      задача — кнопка-ссылка на журнал; статус дублируется текстом
  used on   S08

## ReminderList
  variants  список по времени
  states    scheduled, fired, repeated
  tokens    время — mono; просрочено: danger
  a11y      срабатывание — aria-live; отмена — Button ghost
  used on   S09 (F03)

## MemoryNotes (память с историей)
  variants  заметка, цепочка supersedes
  states    empty, filled, changed («как менялось»), conflict (противоречие → варианты, спросить)
  tokens    карточки bg surface radius md; старая версия — text-muted, зачёркнута
  a11y      история — раскрывающийся список; противоречие — ConfirmYesNo с вариантами текстом
  used on   S10 (F05)

## ScanCapture (фото документа, S11)
  variants  камера, загрузка файла
  states    captured, parsed (поля, запись НЕ автоматически), confirm, unreadable (попросить другое фото своим текстом)
  tokens    превью radius lg; поля Label+Value bg surface-2; суммы — только через ConfirmYesNo
  a11y      распознанный текст правится до подтверждения
  used on   S11 (F06)

## ScannerFrame (QR/штрихкод, S13)
  variants  рамка камеры телефона
  states    scanning, recognized, error (своими словами: ближе/темнее)
  tokens    рамка accent-strong 2px; результат — карточка surface
  a11y      результат озвучивается; кнопка «ввести вручную»
  used on   S13 (F12)

## RouteCard (маршрут, S12)
  variants  walk/transit/car/bike
  states    searching, routed (время и повороты даёт внешняя карта), not-found (выбрать точку)
  tokens    карточка bg surface; «открыть в картах» — primary
  a11y      адрес назначения правится текстом до открытия карты
  used on   S12 (F07)

## ContactCard / InviteQR (S14)
  variants  близкий человек, QR приглашения
  states    empty, invited, connected; QR истёк → перевыпуск
  tokens    аватар — инициалы bg surface-2; QR — свой ассет
  a11y      ссылка-приглашение текстом рядом с QR
  used on   S14 (F09), S20

## VaultPanel (сейф и слепок, S16)
  variants  locked, unlocked
  states    locked (мастер-пароль), unlocked (список), export/import с подтверждением
  tokens    locked: bg surface-2, Lucide lock; секреты не рендерятся до разблокировки
  a11y      type=password; автолок при сворачивании
  used on   S16

## DeviceList (устройства, S20)
  variants  строка устройства
  states    connected, offline-lan, syncing (очередь в state/)
  tokens    точка success/muted + текст; платформа — Lucide
  a11y      «был(а) N мин назад» — своим форматом, обычным текстом
  used on   S20 (F11)

## ProfileCards (профили устройств/режимов)
  variants  телефон/ПК/офлайн-дом/сервер 24/7; детский, для старших
  states    выбранный подсвечен; недоступные модули — disabled с подсказкой почему
  tokens    карточки-radio как ProviderCard
  a11y      radio-группа; описание профиля текстом
  used on   S03, S04, S20

## Toast / InlineAlert
  variants  success, warning, danger, info
  states    появление; автозакрытие (info/success), стойкая (danger)
  tokens    bg surface-2, левая граница role-цвета 4px, radius md, shadow pop
  a11y      role=status/alert; danger живёт ≥ 6 c
  used on   везде

## EmptyState
  variants  экран, секция
  states    —
  tokens    text-muted base, крупная Lucide-иконка, Button primary
  a11y      текст объясняет, что будет после действия
  used on   S02, S05, S10, S14, S15

## Modal / Drawer (база)
  variants  modal (центр), drawer (настройки секции)
  states    open; Esc/клик вне — закрытие; возврат фокуса
  tokens    overlay 60%, card bg surface radius lg shadow pop, padding space-6
  a11y      focus-trap; aria-labelledby; фокус возвращается триггеру
  used on   S16, подтверждение, мастер F02

## Layout (каркас)
  Студия: sidebar 272px + header 56px + content max 1120px.
  Брейки: <640 — одна колонка, виджет внизу; 640–900 — sidebar иконками; >900 — полный.
  Виджет: плавающий, перетаскиваемый. Токены: --layout-*.

## Motion
  fast 120ms (hover/фокус), base 200ms (появление, состояния виджета).
  Пульсация listening и волна speaking при reduced-motion → статичный индикатор.

  a11y      сетка — table с aria-label даты; «Отменить» видна после записи
  used on   S05 (F04)
