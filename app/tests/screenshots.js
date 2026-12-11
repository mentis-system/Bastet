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

  // Seed a couple of reminders through the core socket so the screenshot
  // shows a real list, and clean them up afterwards (the owner's own
  // reminders stay untouched).
  const seeded = await page.evaluate(() => new Promise((resolve) => {
    const ids = [];
    let sent = false;
    const ws = new WebSocket('ws://127.0.0.1:8765/core/stream');
    ws.onopen = () => {
      const now = Date.now() / 1000;
      ws.send(JSON.stringify({ type: 'reminder-add', reminder: {
        text: 'Позвонить маме', kind: 'reminder', fire_at: now + 3600,
        repeat: 'none', source: 'manual' } }));
      ws.send(JSON.stringify({ type: 'reminder-add', reminder: {
        text: 'Размяться и выпить воды', kind: 'timer', fire_at: now + 1800,
        repeat: 'none', source: 'manual' } }));
      sent = true;
    };
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === 'reminders' && msg.reminders) {
        msg.reminders.forEach((r) => {
          if (r.text === 'Позвонить маме' || r.text === 'Размяться и выпить воды') {
            if (!ids.includes(r.id)) ids.push(r.id);
          }
        });
      }
    };
    setTimeout(() => { ws.close(); resolve(ids); }, 1500);
  }));

  const views = ['chat', 'planner', 'finance-personal', 'brain', 'voice', 'memory', 'reminders'];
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

  // remove the seeded rows again
  await page.evaluate((ids) => new Promise((resolve) => {
    if (!ids.length) return resolve();
    const ws = new WebSocket('ws://127.0.0.1:8765/core/stream');
    ws.onopen = () => ids.forEach((id) => {
      ws.send(JSON.stringify({ type: 'reminder-delete', id: id }));
    });
    setTimeout(() => { ws.close(); resolve(); }, 800);
  }), seeded);

  await browser.close();
  console.log('console errors:', errors.length ? errors : 'none');
  console.log('seeded reminders cleaned:', seeded.length);
})();
