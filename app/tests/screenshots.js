// One-off screenshot run (replica-build skill step 7): capture every real
// screen of the current UI into replica/clone-screens/ at 1440px.
// Run: node tests/screenshots.js   (server must be up on 8765)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const outDir = path.join(__dirname, '..', '..', 'replica', 'clone-screens');
  fs.mkdirSync(outDir, { recursive: true });

  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(e.message));

  await page.goto('http://127.0.0.1:8765/', { waitUntil: 'networkidle' });

  const views = ['chat', 'planner', 'finance-personal', 'brain', 'voice', 'memory'];
  for (const view of views) {
    try {
      await page.locator(`#nav .nav-item[data-view="${view}"]`).first().click();
      await page.locator(`#view-${view}`).waitFor({ state: 'visible', timeout: 8000 });
      await page.waitForTimeout(400);
      const file = path.join(outDir, view + '.png');
      await page.screenshot({ path: file, fullPage: true });
      console.log('saved', file);
    } catch (e) {
      console.log('FAILED', view, '-', e.message.split('\n')[0]);
    }
  }
  await browser.close();
  console.log('console errors:', errors.length ? errors : 'none');
})();
