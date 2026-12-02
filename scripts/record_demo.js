// Demo video (staff -> viewer -> admin) at 1440x900, one continuous recording.
// Run: npm run demo-video  (isolated, freshly seeded stack; then scripts/convert_demo_video.sh makes the MP4)
import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { BASE_URL, ROOT } from '../tests/e2e/stack.js';
import { USERS } from '../tests/e2e/helpers.js';

const SIZE = { width: 1440, height: 900 };
const RAW_DIR = path.join(ROOT, 'test-results', 'demo-raw');
const RAW = path.join(RAW_DIR, 'itets_demo.webm');

const pause = (page, ms = 1200) => page.waitForTimeout(ms);

// A caption strip at the bottom of the screen, so the video explains itself without narration.
async function caption(page, text) {
  await page.evaluate((t) => {
    let el = document.getElementById('demo-caption');
    if (!el) {
      el = document.createElement('div');
      el.id = 'demo-caption';
      el.setAttribute('aria-hidden', 'true');
      Object.assign(el.style, {
        position: 'fixed', left: '50%', bottom: '24px', transform: 'translateX(-50%)', zIndex: 9999,
        background: 'rgba(17,24,39,0.92)', color: '#fff', padding: '10px 22px', borderRadius: '8px',
        font: '600 20px system-ui, sans-serif', pointerEvents: 'none', maxWidth: '80%', textAlign: 'center',
      });
      document.body.appendChild(el);
    }
    el.textContent = t;
  }, text);
  await pause(page, 1600);
}

async function typeSlow(locator, text) {
  await locator.click();
  await locator.pressSequentially(text, { delay: 60 });
}

async function signIn(page, role, label) {
  await page.goto('/login');
  await caption(page, `${label} signs in`);
  await typeSlow(page.getByLabel('Username'), USERS[role].username);
  await page.getByLabel('Password').fill(USERS[role].password); // masked on screen, never typed visibly
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('heading', { level: 1, name: 'Equipment' }).waitFor();
  await pause(page);
}

async function signOut(page) {
  await page.getByRole('button', { name: 'Sign out' }).click();
  await page.getByRole('heading', { name: 'Sign in' }).waitFor();
  await pause(page, 800);
}

async function search(page, text) {
  await typeSlow(page.getByLabel('Search', { exact: true }), text);
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/equipment?')),
    page.getByRole('button', { name: 'Search' }).click(),
  ]);
  await pause(page);
}

test('record the demo video', async ({ browser }) => {
  test.setTimeout(300_000);
  fs.rmSync(RAW_DIR, { recursive: true, force: true });
  const context = await browser.newContext({ baseURL: BASE_URL, viewport: SIZE, recordVideo: { dir: RAW_DIR, size: SIZE } });
  const page = await context.newPage();

  // ---------------- IT Staff
  await signIn(page, 'staff', 'IT Staff');
  await caption(page, '1,200 synthetic devices: search, filter, status badges');
  await search(page, 'Szabo');
  await caption(page, 'Staff can search by employee name');
  await page.getByLabel('Search', { exact: true }).fill('');
  await search(page, 'LAP-0007');
  await page.getByRole('link', { name: 'LAP-0007' }).click();
  await page.getByRole('heading', { level: 1, name: 'LAP-0007' }).waitFor();
  await caption(page, 'Record detail: all nine fields and the change history');

  await caption(page, 'Assign the device to an employee');
  await page.getByRole('button', { name: 'Assign' }).click();
  await typeSlow(page.getByLabel('Filter employees'), 'Ortiz');
  const picker = page.getByLabel(/^Employee \(/);
  await picker.selectOption(await picker.locator('option').nth(1).getAttribute('value'));
  await pause(page, 800);
  await page.locator('form.panel').getByRole('button', { name: 'Assign' }).click();
  await expect(page.locator('.subtitle .badge')).toHaveText('Assigned');
  await page.locator('.history-item').first().scrollIntoViewIfNeeded();
  await caption(page, 'Status is now Assigned, and one history entry was written');
  await page.evaluate(() => window.scrollTo(0, 0));

  // 409: a colleague assigns LAP-0010 while this screen still shows it Available
  await page.goto('/equipment/LAP-0010');
  await page.getByRole('heading', { level: 1, name: 'LAP-0010' }).waitFor();
  await caption(page, 'Meanwhile a colleague assigns LAP-0010 from another desk…');
  await page.getByRole('button', { name: 'Assign' }).click();
  await typeSlow(page.getByLabel('Filter employees'), 'Ortiz');
  await picker.selectOption(await picker.locator('option').nth(1).getAttribute('value'));
  const emp = (await (await page.request.get('/api/employees')).json()).employees[0];
  expect((await page.request.post('/api/equipment/LAP-0010/assign', { data: { employee_id: emp.id } })).status()).toBe(200);
  await page.locator('form.panel').getByRole('button', { name: 'Assign' }).click();
  await expect(page.getByRole('alert')).toContainText('Cannot assign.');
  await caption(page, '…so this assignment is refused (409) and nothing is changed');
  await pause(page, 1500);

  await page.goto('/equipment/LAP-0007');
  await page.getByRole('heading', { level: 1, name: 'LAP-0007' }).waitFor();
  await caption(page, 'Record the return');
  await page.getByRole('button', { name: 'Record return' }).click();
  await pause(page, 800);
  await page.getByRole('button', { name: 'Confirm return' }).click();
  await expect(page.locator('.subtitle .badge')).toHaveText('Available');
  await caption(page, 'Back to Available; the history is read-only for every role');

  await page.getByRole('link', { name: 'Reports' }).click();
  await caption(page, 'Reports: inventory counts');
  await page.getByRole('tab', { name: 'Warranty ending' }).click();
  await caption(page, 'Warranties ending in the next 90 days');
  await page.getByRole('tab', { name: 'Missing fields' }).click();
  await expect(page.locator('.stat-value')).toHaveText(/%$/);
  await caption(page, 'Incomplete legacy records and completeness %');
  await signOut(page);

  // ---------------- Viewer
  await signIn(page, 'viewer', 'Viewer');
  await caption(page, 'Viewers see the department only: "Assigned (name hidden)"');
  await search(page, 'Szabo');
  await caption(page, 'Searching by a person\'s name finds nothing for a viewer');
  await page.goto('/equipment/LAP-0002');
  await page.getByRole('heading', { level: 1, name: 'LAP-0002' }).waitFor();
  await caption(page, 'No Edit, Assign, Return or status buttons; names masked in history too');
  await signOut(page);

  // ---------------- Admin
  await signIn(page, 'admin', 'Admin');
  await page.getByRole('link', { name: 'Users' }).click();
  await page.getByRole('heading', { name: 'Accounts' }).waitFor();
  await caption(page, 'Admin manages accounts');
  const form = page.locator('section', { has: page.getByRole('heading', { name: 'Create a user' }) });
  await typeSlow(form.getByLabel('Username'), 'demo.newhire');
  await form.getByLabel('Password').fill(`Demo-${Math.random().toString(36).slice(2, 12)}-pw`);
  await form.getByLabel('Role').selectOption('viewer');
  await form.getByRole('button', { name: 'Create user' }).click();
  await expect(page.getByLabel('Role for demo.newhire')).toBeVisible();
  await caption(page, 'New account created as Viewer (sign-in and account changes are audited)');
  await page.getByLabel('Role for demo.newhire').selectOption('staff');
  await page.getByRole('button', { name: 'Save role' }).click();
  await caption(page, 'Role changed to IT Staff');
  await page.getByRole('button', { name: 'Disable demo.newhire' }).click();
  await caption(page, 'Account disabled: it stops working on its next request');
  await signOut(page);
  await caption(page, 'ITETS prototype – synthetic data only');

  const video = page.video();
  await context.close();
  await video.saveAs(RAW);
});
