// §11 screenshots (1440x900) -> docs/screenshots/. Run: npm run screenshots (isolated, freshly seeded stack).
import { test, expect } from '@playwright/test';
import path from 'node:path';
import { ROOT } from '../tests/e2e/stack.js';
import { search, signIn, signOut } from '../tests/e2e/helpers.js';

const OUT = path.join(ROOT, 'docs', 'screenshots');
const shot = (page, name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });

test('capture the nine screenshots', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await shot(page, '01_sign_in');

  await signIn(page, 'staff');
  await expect(page.locator('.result-count')).toHaveText('1,200 of 1,200 records');
  await shot(page, '02_equipment_list_staff');

  // record detail with history: assign then return a device so the history has several entries
  const tag = 'LAP-0007';
  await page.goto(`/equipment/${tag}`);
  await page.getByRole('button', { name: 'Assign' }).click();
  await page.getByLabel('Filter employees').fill('Ortiz');
  const picker = page.getByLabel(/^Employee \(/);
  await picker.selectOption(await picker.locator('option').nth(1).getAttribute('value'));
  await page.locator('form.panel').getByRole('button', { name: 'Assign' }).click();
  await expect(page.locator('.subtitle .badge')).toHaveText('Assigned');
  await page.mouse.move(0, 0);
  await shot(page, '04_record_detail_history');

  // assign conflict: a colleague assigns LAP-0010 while this screen still shows it Available
  const other = 'LAP-0010';
  await page.goto(`/equipment/${other}`);
  await page.getByRole('button', { name: 'Assign' }).click();
  await page.getByLabel('Filter employees').fill('Ortiz');
  await picker.selectOption(await picker.locator('option').nth(1).getAttribute('value'));
  const emp = (await (await page.request.get('/api/employees')).json()).employees[0];
  expect((await page.request.post(`/api/equipment/${other}/assign`, { data: { employee_id: emp.id } })).status()).toBe(200);
  await page.locator('form.panel').getByRole('button', { name: 'Assign' }).click();
  await expect(page.getByRole('alert')).toContainText('Cannot assign.');
  await shot(page, '05_assign_conflict_409');

  await page.goto('/equipment/new');
  await page.getByRole('button', { name: 'Create record' }).click();
  await expect(page.getByRole('alert')).toContainText('Please fix');
  await shot(page, '06_new_record_field_errors');

  await page.goto('/reports');
  await page.getByRole('tab', { name: 'Missing fields' }).click();
  await expect(page.locator('.stat-value')).toHaveText(/%$/);
  await shot(page, '07_reports_missing_fields');
  await page.getByRole('tab', { name: 'Warranty ending' }).click();
  await expect(page.getByRole('heading', { name: 'Warranty ending in the next 90 days' })).toBeVisible();
  await shot(page, '08_reports_warranty');
  await signOut(page);

  await signIn(page, 'viewer');
  await expect(page.locator('main')).toContainText('Assigned (name hidden)');
  await shot(page, '03_equipment_list_viewer_masked');
  await signOut(page);

  await signIn(page, 'admin');
  await page.getByRole('link', { name: 'Users' }).click();
  await expect(page.getByRole('heading', { name: 'Accounts' })).toBeVisible();
  await shot(page, '09_users_admin');
});
