// @ts-check
const { defineConfig } = require('@playwright/test');

// Bastet UI is served by the Python core on http://127.0.0.1:8765/.
// Tests assume the server is already running (started manually or via
// `python -m core.server` from app/). We do NOT auto-start it so e2e runs
// stay decoupled from the dev server lifecycle.
module.exports = defineConfig({
  testDir: './tests',
  timeout: 30_000,
  expect: { timeout: 5_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:8765',
    viewport: { width: 1440, height: 900 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'chromium' },
  ],
});
