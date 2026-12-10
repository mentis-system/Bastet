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

const REAL_VIEWS = ['chat', 'planner', 'finance-personal', 'brain', 'voice'];

test.describe('Bastet sidebar restructure', () => {
  test('UI loads with no console errors; 8 groups; 36 inactive items', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/');

    await expect(page.locator('#view-chat')).toBeVisible();
    await expect(page.locator('#nav .nav-group-title')).toHaveCount(8);
    await expect(page.locator('#nav .nav-item.is-inactive')).toHaveCount(36);
    await expect(page.locator('#firstStepsBtn')).toBeVisible();

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('each real nav item opens its view section', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/');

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
    await page.goto('/');

    await page.locator('#nav .nav-item[data-stub="Задачи"]').click();
    await expect(page.locator('#view-stub')).toBeVisible();
    await expect(page.locator('#view-stub')).toContainText('Задачи');

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });

  test('axe: no serious/critical violations on chat view', async ({ page }) => {
    const errors = [];
    watchErrors(page, errors);
    await page.goto('/');

    const results = await new AxeBuilder({ page }).analyze();
    const blocking = results.violations.filter((v) =>
      ['serious', 'critical'].includes(v.impact));
    expect(blocking.map((v) => v.id + ': ' + v.help)).toEqual([]);

    expect(errors, 'console/page errors:\n' + errors.join('\n')).toEqual([]);
  });
});
