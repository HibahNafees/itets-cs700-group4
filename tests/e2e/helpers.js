// Shared helpers for the Playwright specs and the screenshot/video scripts.
import AxeBuilder from '@axe-core/playwright';

export const USERS = {
  admin: { username: 'admin.demo', password: process.env.DEMO_ADMIN_PASSWORD },
  staff: { username: 'staff.demo', password: process.env.DEMO_STAFF_PASSWORD },
  viewer: { username: 'viewer.demo', password: process.env.DEMO_VIEWER_PASSWORD },
};

export async function signIn(page, role) {
  const u = USERS[role];
  if (!u.password) throw new Error(`DEMO_${role.toUpperCase()}_PASSWORD is not set (run via scripts/e2e_stack.sh)`);
  await page.goto('/login');
  await page.getByLabel('Username').fill(u.username);
  await page.getByLabel('Password').fill(u.password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('heading', { level: 1, name: 'Equipment' }).waitFor();
}

export async function signOut(page) {
  await page.getByRole('button', { name: 'Sign out' }).click();
  await page.getByRole('heading', { name: 'Sign in' }).waitFor();
}

/** axe-core, WCAG 2.0/2.1 A and AA rules. Returns only serious and critical violations. */
export async function seriousViolations(page) {
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  return r.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.map((n) => n.target.join(' ')) }));
}

export async function search(page, text) {
  await page.getByLabel('Search', { exact: true }).fill(text);
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/equipment?') && r.url().includes(`q=${encodeURIComponent(text)}`)),
    page.getByRole('button', { name: 'Search' }).click(),
  ]);
}
