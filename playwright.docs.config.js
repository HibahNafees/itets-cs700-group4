// Screenshots on the same isolated, freshly seeded stack:
//   npm run screenshots  -> scripts/screenshots.js -> docs/screenshots/*.png (1440x900)
//   npm run demo-video   -> scripts/record_demo.js -> docs/demo/itets_demo.mp4 (1440x900)
import { defineConfig } from '@playwright/test';
import { BASE_URL, webServer } from './tests/e2e/stack.js';

export default defineConfig({
  testDir: 'scripts',
  testMatch: /(screenshots|record_demo)\.js$/,
  globalSetup: './tests/e2e/global-setup.js',
  webServer,
  workers: 1,
  retries: 0,
  timeout: 300_000,
  outputDir: 'test-results/docs',
  reporter: [['list']],
  use: { baseURL: BASE_URL, viewport: { width: 1440, height: 900 }, screenshot: 'only-on-failure' },
});
