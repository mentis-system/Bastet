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

const REAL_VIEWS = ['chat', 'planner', 'finance-personal', 'brain', 'voice', 'memory'];

test.describe('Bastet sidebar restructure', () => {
  test('UI loads with no console errors; 8 groups; 35 inactive items', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/', { waitUntil: 'domcontentloaded' });

    await expect(page.locator('#view-chat')).toBeVisible();
    await expect(page.locator('#nav .nav-group-title')).toHaveCount(8);
    await expect(page.locator('#nav .nav-item.is-inactive')).toHaveCount(35);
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

    await page.locator('#nav .nav-item[data-stub="Задачи"]').click();
    await expect(page.locator('#view-stub')).toBeVisible();
    await expect(page.locator('#view-stub')).toContainText('Задачи');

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
});
