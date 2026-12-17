// @ts-check
const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

// replica-test: edge cases and negative cases for the implemented flows
// (F01-F08 of replica/recon.md). Every test fails on console errors, on
// page errors and on any 5xx response.
function watchErrors(page, bag) {
  page.on('console', (msg) => {
    if (msg.type() === 'error') bag.push('console: ' + msg.text());
  });
  page.on('pageerror', (err) => bag.push('pageerror: ' + err.message));
  page.on('response', (res) => {
    if (res.status() >= 500) bag.push(res.status() + ' on ' + res.url());
  });
}

async function openApp(page) {
  await page.goto('/', { waitUntil: 'domcontentloaded' });
  await expect(page.locator('#connStatus')).toHaveText('Ядро подключено', { timeout: 10000 });
}

// Open the app with an empty database: clear the test data through REST and
// reload, so the chat history on screen matches the cleared state.
async function freshApp(page) {
  await page.goto('/', { waitUntil: 'domcontentloaded' });
  const res = await page.request.post('/api/test/clear');
  expect(res.ok()).toBeTruthy();
  await page.reload({ waitUntil: 'domcontentloaded' });
  await expect(page.locator('#connStatus')).toHaveText('Ядро подключено', { timeout: 10000 });
}

async function openView(page, view) {
  await page.locator(`#nav .nav-item[data-view="${view}"]`).first().click();
  await expect(page.locator(`#view-${view}`)).toBeVisible();
}

const REAL_VIEWS = [
  'chat', 'planner', 'finance-personal', 'brain', 'voice', 'memory', 'reminders', 'tasks',
  'phone',
];

test.describe('F01 разговор', () => {
  test('F01-H1: сообщение уходит в ядро и появляется в ленте', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);

    await page.locator('#composerInput').fill('Привет, Бастет');
    await page.locator('#sendBtn').click();

    await expect(page.locator('#messages .msg-user')).toContainText('Привет, Бастет', { timeout: 10000 });
    await expect(page.locator('#composerInput')).toHaveValue('');
    // the core answers or honestly reports a failure — the turn must finish
    await expect(page.locator('#messages .msg-assistant, #messages .msg-error').first())
      .toBeVisible({ timeout: 20000 });

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F01-E1: пустое сообщение не отправляется', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);

    await page.locator('#sendBtn').click();
    await page.locator('#composerInput').fill('   ');
    await page.locator('#sendBtn').click();

    await expect(page.locator('#messages .msg-user')).toHaveCount(0);
    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F01-E2: длинный текст с эмодзи доходит целиком', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);

    const long = 'Проверка длинного сообщения '.repeat(40) + '🙂';
    await page.locator('#composerInput').fill(long);
    await page.locator('#sendBtn').click();

    const sent = page.locator('#messages .msg-user').last();
    await expect(sent).toContainText('🙂', { timeout: 10000 });
    expect((await sent.innerText()).length).toBeGreaterThan(500);

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F01-E3: перезагрузка возвращает переписку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);

    await page.locator('#composerInput').fill('e2e: переписка переживает перезагрузку');
    await page.locator('#sendBtn').click();
    await expect(page.locator('#messages .msg-user')).toContainText('переживает перезагрузку', { timeout: 10000 });

    await page.reload({ waitUntil: 'domcontentloaded' });
    await expect(page.locator('#connStatus')).toHaveText('Ядро подключено', { timeout: 10000 });
    await expect(page.locator('#messages .msg-user'))
      .toContainText('переживает перезагрузку', { timeout: 10000 });

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F01-E4: узкий экран (375px) не ломает вёрстку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.setViewportSize({ width: 375, height: 720 });
    await openApp(page);

    for (const view of REAL_VIEWS) {
      await openView(page, view);
      const overflow = await page.evaluate(() =>
        document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow, 'horizontal overflow on view: ' + view).toBeLessThanOrEqual(2);
    }

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});

test.describe('F02 выбор мозга', () => {
  // The brain config card is hidden until a provider card is opened — the
  // test must open the card first, otherwise Playwright waits for a hidden
  // element and times out.
  async function openBrainConfig(page, providerText) {
    await openView(page, 'brain');
    const card = page.locator('#providerGrid .provider-card', { hasText: providerText });
    await expect(card).toBeVisible({ timeout: 15000 });
    await card.locator('button').first().click();
    await expect(page.locator('#configCard')).toBeVisible();
  }

  test('F02-E1: выбор оператора подставляет адрес и модель', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await openApp(page);
    await openBrainConfig(page, 'Свой ключ (BYOK)');

    await page.locator('#cfgByokPreset').selectOption('deepseek');
    await expect(page.locator('#cfgByokUrl')).toHaveValue(/deepseek/);
    await expect(page.locator('#cfgByokModel')).not.toHaveValue('');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F02-N1: проверка ключа без ключа даёт понятный ответ', async ({ page }) => {
    test.setTimeout(60_000);
    const errors = [];
    watchErrors(page, errors);
    await openApp(page);
    await openBrainConfig(page, 'Свой ключ (BYOK)');

    await page.locator('#cfgByokKey').fill('');
    await page.locator('#byokProbeBtn').click();

    const status = page.locator('#byokProbeStatus');
    await expect(status).not.toHaveText('Проверяю ключ у оператора…', { timeout: 30000 });
    await expect(status).not.toBeEmpty();

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});

test.describe('F03 напоминания, будильник, таймер', () => {
  test('F03-E1: таймер без минут показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'reminders');

    await page.locator('#reminderKind').selectOption('timer');
    await page.locator('#reminderText').fill('e2e: таймер без минут');
    await page.locator('#reminderMinutes').fill('');
    await page.locator('#reminderForm button[type="submit"]').click();

    await expect(page.locator('#reminderError')).toContainText('через сколько минут');
    await expect(page.locator('#reminderList')).toContainText('Напоминаний пока нет');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F03-E2: напоминание без текста показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'reminders');

    await page.locator('#reminderKind').selectOption('reminder');
    await page.locator('#reminderText').fill('');
    await page.locator('#reminderForm button[type="submit"]').click();

    await expect(page.locator('#reminderError')).toContainText('Напишите, что напомнить.');
    await expect(page.locator('#reminderList')).toContainText('Напоминаний пока нет');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F03-E3: напоминание без даты показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'reminders');

    await page.locator('#reminderKind').selectOption('reminder');
    await page.locator('#reminderText').fill('e2e: без даты');
    await page.locator('#reminderWhen').fill('');
    await page.locator('#reminderForm button[type="submit"]').click();

    await expect(page.locator('#reminderError')).toContainText('Укажите дату и время срабатывания.');
    await expect(page.locator('#reminderList')).toContainText('Напоминаний пока нет');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F03-H1: повтор «каждую неделю» сохраняется и удаляется', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'reminders');

    await page.locator('#reminderKind').selectOption('reminder');
    await page.locator('#reminderRepeat').selectOption('weekly');
    await page.locator('#reminderText').fill('e2e: еженедельная проверка');
    await page.locator('#reminderForm button[type="submit"]').click();

    const item = page.locator('.reminder-item', { hasText: 'еженедельная проверка' });
    await expect(item).toContainText('каждую неделю', { timeout: 10000 });

    await item.locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#reminderList')).not.toContainText('еженедельная проверка');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});
test.describe('F04 календарь и деньги', () => {
  test('F04-E1: событие без названия показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'planner');

    await page.locator('#evDate').fill('2026-12-15');
    await page.locator('#evStart').fill('10:00');
    await page.locator('#evTitle').fill('');
    await page.locator('#eventForm button[type="submit"]').click();

    await expect(page.locator('#eventError')).toContainText('Укажите название события.');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F04-E2: окончание раньше начала показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'planner');

    await page.locator('#evDate').fill('2026-12-15');
    await page.locator('#evTitle').fill('e2e: неверный интервал');
    await page.locator('#evStart').fill('10:00');
    await page.locator('#evEnd').fill('09:00');
    await page.locator('#eventForm button[type="submit"]').click();

    await expect(page.locator('#eventError')).toContainText('Окончание должно быть позже начала');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F04-H1: пересечение даёт карточку подтверждения', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'planner');

    const today = await page.evaluate(() => {
      const d = new Date();
      const p = (n) => String(n).padStart(2, '0');
      return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
    });

    await page.locator('#evDate').fill(today);
    await page.locator('#evTitle').fill('e2e: первая встреча');
    await page.locator('#evStart').fill('10:00');
    await page.locator('#evEnd').fill('11:00');
    await page.locator('#eventForm button[type="submit"]').click();

    await expect(page.locator('#dayList')).toContainText('первая встреча', { timeout: 10000 });
    await expect(page.locator('#pendingBox')).toBeHidden();

    await page.locator('#evTitle').fill('e2e: пересекается');
    await page.locator('#evStart').fill('10:30');
    await page.locator('#evEnd').fill('11:30');
    await page.locator('#eventForm button[type="submit"]').click();

    await expect(page.locator('#pendingBox')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('#pendingBox')).toContainText('Пересекается с:');
    await page.locator('#pendingBox button', { hasText: 'Да, записать' }).click();
    await expect(page.locator('#pendingBox')).toBeHidden({ timeout: 10000 });
    await expect(page.locator('#dayList')).toContainText('пересекается');

    // cleanup: cancel both events of today
    for (const title of ['первая встреча', 'пересекается']) {
      await page.locator('.day-item', { hasText: title })
        .locator('button', { hasText: 'Отменить' }).click();
    }
    await expect(page.locator('#dayList')).toContainText('В этот день дел нет.');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F04-E3: деньги без суммы показывают ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'finance-personal');

    await page.locator('#moneyAmount').fill('');
    await page.locator('#moneyForm button[type="submit"]').click();

    await expect(page.locator('#moneyError')).toContainText('Укажите сумму.');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F04-E4: валюты считаются раздельно', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'finance-personal');

    await page.locator('#moneyKind').selectOption('expense');
    await page.locator('#moneyCurrency').selectOption('USD');
    await page.locator('#moneyAmount').fill('10');
    await page.locator('#moneyForm button[type="submit"]').click();
    await expect(page.locator('#moneyTotals')).toContainText('(USD)', { timeout: 10000 });

    await page.locator('#moneyCurrency').selectOption('EUR');
    await page.locator('#moneyAmount').fill('20');
    await page.locator('#moneyForm button[type="submit"]').click();
    await expect(page.locator('#moneyTotals')).toContainText('(EUR)', { timeout: 10000 });
    // the two currencies must not be added up into one number
    await expect(page.locator('#moneyTotals')).toContainText('(USD)');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});
test.describe('F05 память', () => {
  test('F05-E1: пустая заметка показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'memory');

    await page.locator('#memoryText').fill('');
    await page.locator('#memoryForm button[type="submit"]').click();

    await expect(page.locator('#memoryError')).toContainText('Напишите, что запомнить.');
    await expect(page.locator('#memoryList')).toContainText('Память пуста');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F05-E2: длинная заметка с эмодзи сохраняется целиком', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'memory');

    const long = 'Заметка для проверки длины '.repeat(30) + '🙂';
    await page.locator('#memoryText').fill(long);
    await page.locator('#memoryForm button[type="submit"]').click();

    const item = page.locator('.memory-item', { hasText: 'Заметка для проверки длины' });
    await expect(item).toContainText('🙂', { timeout: 10000 });
    expect((await item.innerText()).length).toBeGreaterThan(400);

    await item.locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#memoryList')).toContainText('Память пуста');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});

test.describe('F08 большая задача в фоне', () => {
  test('F08-E1: пустая цель показывает ошибку', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'tasks');

    await page.locator('#newTaskBtn').click();
    await page.locator('#newTaskGoal').fill('');
    await page.locator('#newTaskForm button[type="submit"]').click();

    await expect(page.locator('#newTaskError')).toContainText('Опишите цель задачи.');
    await expect(page.locator('#taskList')).toContainText('Задач пока нет');

    await page.locator('#newTaskCancel').click();

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('F08-N1: отказ владельца останавливает задачу', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await freshApp(page);
    await openView(page, 'tasks');

    await page.locator('#newTaskBtn').click();
    await page.locator('#newTaskGoal').fill('e2e: задача с отказом владельца');
    await page.locator('#newTaskForm button[type="submit"]').click();

    await expect(page.locator('#taskConfirmCard')).toBeVisible({ timeout: 15000 });
    await page.locator('#taskConfirmNo').click();

    await expect(page.locator('#taskConfirmCard')).toBeHidden({ timeout: 10000 });
    await expect(page.locator('#taskStatusBadge')).toContainText('остановлена', { timeout: 15000 });

    await page.locator('.task-item', { hasText: 'задача с отказом владельца' })
      .locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#taskList')).toContainText('Задач пока нет');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});

test.describe('общие проверки интерфейса', () => {
  test('G-E1: ни один настоящий экран не отдаёт 5xx', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await openApp(page);

    for (const view of REAL_VIEWS) {
      await openView(page, view);
      await page.waitForTimeout(250);
    }

    expect(errors, 'console/page/5xx errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('G-A11y: axe не находит серьёзных нарушений ни на одном экране', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await openApp(page);

    const found = [];
    for (const view of REAL_VIEWS) {
      await openView(page, view);
      const results = await new AxeBuilder({ page }).analyze();
      results.violations
        .filter((v) => ['serious', 'critical'].includes(v.impact))
        .forEach((v) => found.push(view + ' → ' + v.id + ': ' + v.help));
    }

    expect(found, 'axe violations:\n' + found.join('\n')).toEqual([]);
    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});
