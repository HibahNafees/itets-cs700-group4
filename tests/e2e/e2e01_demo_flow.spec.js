// E2E-01 (demo flow): staff signs in -> searches -> opens a device -> assigns -> sees history ->
// tries to assign again (409 shown) -> returns -> views reports. Viewer sees masked names, no edit buttons.
import { test, expect } from '@playwright/test';
import { search, signIn, signOut } from './helpers.js';

const TAG = 'LAP-0001'; // Available in the seed

test('E2E-01 staff demo flow', async ({ page, context }) => {
  await signIn(page, 'staff');
  await expect(page.locator('.result-count')).toHaveText('1,200 of 1,200 records');

  await search(page, TAG);
  await expect(page.locator('.result-count')).toHaveText('1 of 1,200 records');
  await page.getByRole('link', { name: TAG }).click();
  await expect(page.getByRole('heading', { level: 1, name: TAG })).toBeVisible();
  await expect(page.locator('.subtitle .badge')).toHaveText('Available');

  // a second, stale tab that still shows the device as Available
  const stale = await context.newPage();
  await stale.goto(`/equipment/${TAG}`);
  await expect(stale.getByRole('button', { name: 'Assign' })).toBeEnabled();

  // assign
  await page.getByRole('button', { name: 'Assign' }).click();
  await page.getByLabel('Filter employees').fill('Ortiz');
  const picker = page.getByLabel(/^Employee \(/);
  const option = picker.locator('option').nth(1);
  const holder = (await option.innerText()).split(' — ')[0];
  await picker.selectOption(await option.getAttribute('value'));
  await page.locator('form.panel').getByRole('button', { name: 'Assign' }).click();
  await expect(page.getByRole('status').filter({ hasText: `${TAG} assigned to ${holder}.` })).toBeVisible();
  await expect(page.locator('.subtitle .badge')).toHaveText('Assigned');

  // history shows the assignment, newest first
  const newest = page.locator('.history-item').first();
  await expect(newest.locator('.event-type')).toHaveText('Assigned');
  await expect(newest).toContainText(`Assigned to ${holder}`);
  await expect(page.getByText('The history is read-only for every role.')).toBeVisible();

  // try to assign again from the stale tab -> 409 inline, Assign disabled
  await stale.getByRole('button', { name: 'Assign' }).click();
  const stalePicker = stale.getByLabel(/^Employee \(/);
  await expect(stalePicker.locator('option').nth(2)).toBeAttached();
  await stalePicker.selectOption(await stalePicker.locator('option').nth(2).getAttribute('value'));
  await stale.locator('form.panel').getByRole('button', { name: 'Assign' }).click();
  await expect(stale.getByRole('alert')).toHaveText(
    `Cannot assign. ${TAG} is already assigned to ${holder}. Record a return first. Nothing was changed.`);
  await expect(stale.getByRole('button', { name: 'Assign' })).toBeDisabled();
  await stale.close();

  // return
  await page.getByRole('button', { name: 'Record return' }).click();
  await page.getByLabel('Condition on return').selectOption('Good');
  await page.getByRole('button', { name: 'Confirm return' }).click();
  await expect(page.getByRole('status').filter({ hasText: `${TAG} returned. It is now Available.` })).toBeVisible();
  await expect(page.locator('.subtitle .badge')).toHaveText('Available');
  await expect(page.locator('.history-item .event-type').first()).toHaveText('Returned');

  // reports
  await page.getByRole('link', { name: 'Reports' }).click();
  await expect(page.locator('.lead')).toHaveText('1,200 devices in total.');
  await page.getByRole('tab', { name: 'Warranty ending' }).click();
  await expect(page.getByRole('heading', { name: 'Warranty ending in the next 90 days' })).toBeVisible();
  await expect(page.locator('.result-count')).toContainText('devices');
  await page.getByRole('tab', { name: 'Missing fields' }).click();
  await expect(page.locator('.stat-value')).toHaveText(/^\d+\.\d%$/);

  // signing out from Reports must not send the next user back to Reports (T-172)
  await signOut(page);
  await signIn(page, 'viewer'); // waits for the Equipment heading
  await expect(page).toHaveURL(/\/equipment$/);
});

test('E2E-01 viewer sees masked names and no edit buttons', async ({ page }) => {
  await signIn(page, 'viewer');
  const main = page.locator('main');
  await expect(main).toContainText('Assigned (name hidden)');
  await expect(main).not.toContainText('Jasper Szabo'); // holds LAP-0002 in the seed
  await expect(page.getByRole('link', { name: 'New record' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Users' })).toHaveCount(0);

  await search(page, 'Szabo');
  await expect(page.locator('.result-count')).toHaveText('0 of 1,200 records');

  await page.goto('/equipment/LAP-0002');
  await expect(page.getByRole('heading', { level: 1, name: 'LAP-0002' })).toBeVisible();
  await expect(main).toContainText('Assigned (name hidden) · Sales');
  await expect(main).not.toContainText('Jasper Szabo');
  for (const name of ['Edit record', 'Assign', 'Record return', 'Report as Lost']) {
    await expect(page.getByRole('button', { name, exact: true }).or(page.getByRole('link', { name, exact: true }))).toHaveCount(0);
  }
  await expect(page.getByRole('heading', { name: 'Actions' })).toHaveCount(0);
});
