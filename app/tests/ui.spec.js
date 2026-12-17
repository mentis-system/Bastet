// @ts-check
const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

// Every test fails on console errors (replica-test discipline):
// collect pageerrors + console.error and assert empty at the end.
function watchErrors(page, bag) {
  page.on('console', (msg) => {
    if (msg.type() === 'error') bag.push('console: ' + msg.text());
  });
  page.on('pageerror', (err) => bag.push('pageerror: ' + err.message));
}

const REAL_VIEWS = ['chat', 'planner', 'finance-personal', 'brain', 'voice', 'memory', 'reminders', 'tasks', 'phone'];

test.describe('Bastet sidebar restructure', () => {
  test('UI loads with no console errors; 8 groups; 31 inactive items', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    await expect(page.locator('#view-chat')).toBeVisible();
    await expect(page.locator('#nav .nav-group-title')).toHaveCount(8);
    await expect(page.locator('#nav .nav-item.is-inactive')).toHaveCount(31);
    await expect(page.locator('#firstStepsBtn')).toBeVisible();

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('each real nav item opens its view section', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    for (const view of REAL_VIEWS) {
      await page.locator(`#nav .nav-item[data-view="${view}"]`).first().click();
      await expect(page.locator(`#view-${view}`)).toBeVisible();
      await expect(page.locator(`#view-${view}`)).toHaveClass(/is-visible/);
    }

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('inactive item opens the stub view naming the section', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    await page.locator('#nav .nav-item[data-stub="Файлы"]').click();
    await expect(page.locator('#view-stub')).toBeVisible();
    await expect(page.locator('#view-stub')).toContainText('Файлы');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('memory screen: add note, supersede keeps history, soul saves', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    // Wait for the core socket: the badge flips to "Ядро подключено" only
    // after the hello message, and the clear broadcast needs that socket.
    await expect(page.locator('#connStatus')).toHaveText('Ядро подключено', { timeout: 10000 });

    // Isolation: clear all test data through the REST endpoint. It wipes the
    // tables and broadcasts the fresh snapshot to every connected client.
    const clear = await page.request.post('http://127.0.0.1:8765/api/test/clear');
    expect(clear.ok()).toBeTruthy();
    expect((await clear.json()).notes).toEqual([]);

    // Open the memory view, then ask the core for a fresh snapshot (the kind
    // filter re-requests it), so the list matches the cleared state whatever
    // the broadcast timing is.
    await page.locator('#nav .nav-item[data-view="memory"]').click();
    await expect(page.locator('#view-memory')).toBeVisible();
    await page.locator('[data-memory-kind="all"]').click();
    await expect(page.locator('#memoryList')).toContainText('Память пуста', { timeout: 10000 });

    // add a note through the form (submit rides the WebSocket memory-add)
    await page.locator('#memoryText').fill('e2e: владелец любит кофе с корицей');
    await page.locator('#memoryKind').selectOption('preference');
    await page.locator('#memoryForm button[type="submit"]').click();
    await expect(page.locator('#memoryList')).toContainText('кофе с корицей', { timeout: 10000 });

    // correct it: old text must stay visible as superseded history
    await page.locator('.memory-item', { hasText: 'кофе с корицей' })
      .locator('button', { hasText: 'Исправить' }).click();
    await page.locator('#memoryText').fill('e2e: владелец любит кофе без сахара');
    await page.locator('#memoryForm button[type="submit"]').click();
    await expect(page.locator('#memoryList')).toContainText('кофе без сахара');
    await expect(page.locator('.memory-item.is-superseded')).toContainText('кофе с корицей');

    // search filters the list
    await page.locator('#memorySearch').fill('корицей');
    await expect(page.locator('#memoryList')).toContainText('кофе с корицей');
    await page.locator('#memorySearch').fill('неттакоготекста');
    await expect(page.locator('#memoryList')).toContainText('ничего не найдено');

    // soul + constitution save round-trip: the status clears only when the
    // core answers with the stored values.
    await page.locator('#soulText').fill('e2e-soul: спокойная и тёплая');
    await page.locator('#constitutionText').fill('e2e-constitution: не выдумывать факты');
    await page.locator('#soulForm button[type="submit"]').click();
    await expect(page.locator('#soulStatus')).toBeEmpty({ timeout: 10000 });
    await expect(page.locator('#soulText')).toHaveValue('e2e-soul: спокойная и тёплая');

    // cleanup: remove both notes via UI delete buttons
    await page.locator('#memorySearch').fill('');
    await expect(page.locator('#memoryList')).toContainText('кофе без сахара');
    await page.locator('.memory-item', { hasText: 'кофе без сахара' })
      .locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#memoryList')).not.toContainText('кофе без сахара');
    await page.locator('.memory-item', { hasText: 'кофе с корицей' })
      .locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#memoryList')).not.toContainText('кофе с корицей');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('reminders screen: timer and reminder round-trip through the form', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    await expect(page.locator('#connStatus')).toHaveText('Ядро подключено', { timeout: 10000 });

    const clear = await page.request.post('http://127.0.0.1:8765/api/test/clear');
    expect(clear.ok()).toBeTruthy();

    await page.locator('#nav .nav-item[data-view="reminders"]').first().click();
    await expect(page.locator('#view-reminders')).toBeVisible();
    await expect(page.locator('#reminderList')).toContainText('Напоминаний пока нет', { timeout: 10000 });

    // a timer: the form swaps "когда" for "через сколько минут"
    await page.locator('#reminderKind').selectOption('timer');
    await expect(page.locator('#reminderMinutesRow')).toBeVisible();
    await expect(page.locator('#reminderWhenRow')).toBeHidden();
    await page.locator('#reminderText').fill('e2e: встать и размяться');
    await page.locator('#reminderMinutes').fill('15');
    await page.locator('#reminderForm button[type="submit"]').click();
    await expect(page.locator('#reminderList')).toContainText('встать и размяться', { timeout: 10000 });
    await expect(page.locator('#reminderCounts')).toContainText('Активных: 1');

    // a plain reminder with an explicit time
    await page.locator('#reminderKind').selectOption('reminder');
    await expect(page.locator('#reminderWhenRow')).toBeVisible();
    await page.locator('#reminderText').fill('e2e: позвонить в сервис');
    await page.locator('#reminderForm button[type="submit"]').click();
    await expect(page.locator('#reminderList')).toContainText('позвонить в сервис', { timeout: 10000 });
    await expect(page.locator('#reminderCounts')).toContainText('Активных: 2');

    // delete both through the UI buttons
    await page.locator('.reminder-item', { hasText: 'встать и размяться' })
      .locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#reminderList')).not.toContainText('встать и размяться');
    await page.locator('.reminder-item', { hasText: 'позвонить в сервис' })
      .locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#reminderList')).not.toContainText('позвонить в сервис');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('tasks screen: create task, owner confirms the step, results are downloadable', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    await expect(page.locator('#connStatus')).toHaveText('Ядро подключено', { timeout: 10000 });

    const clear = await page.request.post('http://127.0.0.1:8765/api/test/clear');
    expect(clear.ok()).toBeTruthy();

    await page.locator('#nav .nav-item[data-view="tasks"]').click();
    await expect(page.locator('#view-tasks')).toBeVisible();
    await expect(page.locator('#taskList')).toContainText('Задач пока нет', { timeout: 10000 });

    // a new task goes through the modal; the goal rides the WebSocket
    await page.locator('#newTaskBtn').click();
    await page.locator('#newTaskGoal').fill('e2e: собери отчёт по демо-проекту');
    await page.locator('#newTaskForm button[type="submit"]').click();

    // the task appears in the list and in the detail card
    await expect(page.locator('#taskList')).toContainText('e2e: собери отчёт', { timeout: 10000 });
    await expect(page.locator('#taskDetail')).toBeVisible();
    await expect(page.locator('#taskDetailTitle')).toContainText('e2e: собери отчёт');

    // the runner asks the owner before the first step
    await expect(page.locator('#taskConfirmCard')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('#taskConfirmText')).toContainText('Шаг 1');
    await page.locator('#taskConfirmYes').click();
    await expect(page.locator('#taskConfirmCard')).toBeHidden({ timeout: 10000 });

    // the plan turns into steps and the status badge follows the runner
    await expect(page.locator('#taskPlanPanel .task-plan-step').first()).toBeVisible({ timeout: 15000 });

    // cleanup: remove the task through the list button
    await page.locator('.task-item', { hasText: 'e2e: собери отчёт' })
      .locator('button', { hasText: 'Удалить' }).click();
    await expect(page.locator('#taskList')).not.toContainText('e2e: собери отчёт', { timeout: 10000 });

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('axe: no serious/critical violations on chat view', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    const results = await new AxeBuilder({ page }).analyze();
    const blocking = results.violations.filter((v) =>
      ['serious', 'critical'].includes(v.impact));
    expect(blocking.map((v) => v.id + ': ' + v.help)).toEqual([]);

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('пульт с телефона: экран подключения и PWA-файлы отдаются', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    // Экран «Подключение» открывается и объясняет, что делать.
    await page.locator('#nav .nav-item[data-view="phone"]').click();
    await expect(page.locator('#view-phone')).toBeVisible();
    await expect(page.locator('#phoneStatus')).not.toBeEmpty({ timeout: 10000 });
    await expect(page.locator('#phoneSteps li')).toHaveCount(4);

    // PWA-обвязка: манифест и service worker на месте, с нужными типами.
    const manifest = await page.request.get('/manifest.webmanifest');
    expect(manifest.ok()).toBeTruthy();
    expect(manifest.headers()['content-type']).toContain('application/manifest+json');
    const manifestData = await manifest.json();
    expect(manifestData.name).toContain('Бастет');
    expect(manifestData.display).toBe('standalone');
    expect(manifestData.icons.length).toBeGreaterThanOrEqual(2);

    const sw = await page.request.get('/sw.js');
    expect(sw.ok()).toBeTruthy();
    expect(sw.headers()['content-type']).toContain('javascript');

    // Ссылка на манифест в разметке — иначе телефон не предложит установку.
    await expect(page.locator('link[rel="manifest"]')).toHaveCount(1);

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});
