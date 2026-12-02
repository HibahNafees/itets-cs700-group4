// E2E-01 and TC-27: `npm run e2e`. Starts its own isolated, freshly seeded stack (see tests/e2e/stack.js).
import { defineConfig } from '@playwright/test';
import { BASE_URL, webServer } from './tests/e2e/stack.js';

export default defineConfig({
  testDir: 'tests/e2e',
  globalSetup: './tests/e2e/global-setup.js',
  webServer,
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  outputDir: 'test-results/e2e',
  reporter: [['list'], ['junit', { outputFile: 'test-results/e2e-junit.xml' }]],
  use: {
    baseURL: BASE_URL,
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
});
