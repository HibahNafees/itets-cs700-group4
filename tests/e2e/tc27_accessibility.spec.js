// TC-27 (NFR-09): axe-core WCAG 2.1 AA on sign-in, list, detail and assign screens (0 serious/critical),
// and a keyboard-only pass: sign in -> search -> assign, without the mouse.
import { test, expect } from '@playwright/test';
import { USERS, seriousViolations, signIn } from './helpers.js';

const TAG = 'LAP-0006'; // Available in the seed (E2E-01 uses LAP-0001)

test('TC-27 axe: sign-in, list, detail and assign screens have 0 serious/critical violations', async ({ page }) => {
  const results = {};
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  results['sign-in'] = await seriousViolations(page);

  await signIn(page, 'staff');
  await expect(page.locator('.result-count')).toHaveText('1,200 of 1,200 records');
  results.list = await seriousViolations(page);

  await page.goto(`/equipment/${TAG}`);
  await expect(page.getByRole('heading', { level: 1, name: TAG })).toBeVisible();
  results.detail = await seriousViolations(page);

  await page.getByRole('button', { name: 'Assign' }).click();
  await expect(page.getByLabel(/^Employee \(/)).toBeVisible();
  results.assign = await seriousViolations(page);

  console.log(`TC-27 axe serious/critical per screen: ${JSON.stringify(Object.fromEntries(
    Object.entries(results).map(([k, v]) => [k, v.length])))}`);
  expect(results).toEqual({ 'sign-in': [], list: [], detail: [], assign: [] });
});

/** Press Tab until the focused element matches `test` (fails after `max` presses). */
async function tabTo(page, description, testFn, max = 60) {
  for (let i = 0; i < max; i += 1) {
    await page.keyboard.press('Tab');
    if (await page.evaluate(testFn)) return i + 1;
  }
  throw new Error(`Tab never reached: ${description}`);
}

test('TC-27 keyboard only: sign in -> search -> assign', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeFocused();

  await tabTo(page, 'username', () => document.activeElement?.name === 'username');
  await page.keyboard.type(USERS.staff.username);
  await page.keyboard.press('Tab');
  await page.keyboard.type(USERS.staff.password);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: 'Equipment' })).toBeFocused();

  // the skip link is reachable from the keyboard (Shift+Tab back from the heading) and jumps to <main>
  for (let i = 0; i < 10 && !(await page.evaluate(() => document.activeElement?.classList.contains('skip-link'))); i += 1) {
    await page.keyboard.press('Shift+Tab');
  }
  await expect(page.getByRole('link', { name: 'Skip to main content' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('main#main')).toBeFocused();

  await tabTo(page, 'search box', () => document.activeElement?.type === 'search');
  await page.keyboard.type(TAG);
  await page.keyboard.press('Enter');
  await expect(page.locator('.result-count')).toHaveText('1 of 1,200 records');

  await tabTo(page, `${TAG} link`, () => document.activeElement?.textContent === 'LAP-0006');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: TAG })).toBeFocused();

  await tabTo(page, 'Assign button', () => document.activeElement?.textContent === 'Assign');
  await page.keyboard.press('Enter');
  await tabTo(page, 'employee filter', () => document.activeElement?.type === 'search');
  await page.keyboard.type('Ortiz');
  await tabTo(page, 'employee picker', () => document.activeElement?.tagName === 'SELECT');
  await page.keyboard.press('ArrowDown'); // first matching employee
  const chosen = await page.evaluate(() => document.activeElement.selectedOptions[0].textContent);
  expect(chosen).toContain('Ortiz');
  await tabTo(page, 'submit Assign', () => document.activeElement?.type === 'submit' && document.activeElement.textContent === 'Assign');
  await page.keyboard.press('Enter');

  const holder = chosen.split(' — ')[0];
  await expect(page.getByRole('status').filter({ hasText: `${TAG} assigned to ${holder}.` })).toBeFocused();
  await expect(page.locator('.subtitle .badge')).toHaveText('Assigned');

  // focus stays visible: the focused element has an outline
  await page.keyboard.press('Tab');
  const outline = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle);
  expect(outline).not.toBe('none');
});
