// Diagnostic: print node targets for aria-prohibited-attr (and any serious+).
const { chromium } = require('playwright');
const AxeBuilder = require('@axe-core/playwright').default;

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  await page.goto('http://127.0.0.1:8765/', { waitUntil: 'networkidle' });
  const results = await new AxeBuilder({ page }).analyze();
  for (const v of results.violations) {
    console.log('RULE', v.id, '| impact', v.impact, '| nodes', v.nodes.length);
    for (const n of v.nodes) {
      console.log('  target:', JSON.stringify(n.target));
      console.log('  html  :', n.html.slice(0, 220));
      for (const c of n.any.concat(n.all, n.none)) {
        if (c.message) console.log('  msg   :', c.message.slice(0, 220));
      }
    }
  }
  console.log('DONE');
  await browser.close();
})();
