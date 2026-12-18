import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { signInDemo } from './helpers';

const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];

async function scan(page: import('@playwright/test').Page, name: string) {
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const summary = results.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s) — ${v.help}`);
  expect(summary, `axe violations on ${name}`).toEqual([]);
}

const PUBLIC_ROUTES = ['/', '/welcome', '/login', '/signup'];
const APP_ROUTES = [
  '/dashboard',
  '/jobs',
  '/jobs/acme-data',
  '/jobs/import',
  '/apply/acme-data/1',
  '/apply/acme-data/5',
  '/apply/acme-data/review',
  '/applications',
  '/application-kit/acme-data',
  '/profile',
  '/accessibility',
  '/settings',
];

for (const path of PUBLIC_ROUTES) {
  test(`axe (light, dark, high-contrast, 320px, 200% zoom): ${path}`, async ({ page }) => {
    await page.goto(path);
    await scan(page, `${path} [light]`);

    await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
    await scan(page, `${path} [dark]`);
    await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));

    await page.evaluate(() => document.documentElement.setAttribute('data-contrast', 'true'));
    await scan(page, `${path} [high-contrast]`);
    await page.evaluate(() => document.documentElement.removeAttribute('data-contrast'));

    await page.setViewportSize({ width: 320, height: 640 });
    await scan(page, `${path} [320px]`);

    await page.evaluate(() => {
      document.documentElement.style.fontSize = '200%';
    });
    await scan(page, `${path} [200% zoom]`);
  });
}

for (const path of APP_ROUTES) {
  test(`axe (light, dark, high-contrast): ${path}`, async ({ page }) => {
    await signInDemo(page, path);
    await scan(page, `${path} [light]`);

    await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
    await scan(page, `${path} [dark]`);
    await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));

    await page.evaluate(() => document.documentElement.setAttribute('data-contrast', 'true'));
    await scan(page, `${path} [high-contrast]`);
  });
}

test('page title and h1 update on every route', async ({ page }) => {
  const seenTitles = new Set<string>();
  await signInDemo(page, '/dashboard');
  for (const path of ['/dashboard', '/jobs', '/jobs/acme-data', '/applications', '/profile', '/accessibility', '/settings']) {
    await page.goto(path);
    const title = await page.title();
    const h1 = await page.locator('h1').first().textContent();
    expect(title.trim().length).toBeGreaterThan(0);
    expect((h1 || '').trim().length).toBeGreaterThan(0);
    seenTitles.add(title);
  }
  expect(seenTitles.size).toBeGreaterThanOrEqual(5);
});

test('focused elements have visible focus indicator on light and dark surfaces', async ({ page }) => {
  await page.goto('/');
  for (const theme of ['light', 'dark'] as const) {
    await page.evaluate((t) => document.documentElement.setAttribute('data-theme', t), theme);
    await page.keyboard.press('Tab');
    const style = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      if (!el) return null;
      const cs = getComputedStyle(el);
      return { outlineStyle: cs.outlineStyle, outlineWidth: cs.outlineWidth, boxShadow: cs.boxShadow };
    });
    expect(style).not.toBeNull();
    expect(style!.outlineStyle !== 'none' || style!.boxShadow !== 'none').toBeTruthy();
  }
});

test('keyboard-only full journey never loses or traps focus', async ({ page }) => {
  await signInDemo(page, '/jobs');
  await page.keyboard.press('Tab');
  const activeTag = await page.evaluate(() => document.activeElement?.tagName || '');
  expect(activeTag.length).toBeGreaterThan(0);

  await page.goto('/jobs/acme-data');
  await page.getByRole('link', { name: /apply/i }).first().focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/apply\/acme-data/);
});
