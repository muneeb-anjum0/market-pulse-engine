const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const base = process.env.LIVE_API_URL || 'http://127.0.0.1:8000';

async function check(page, viewport) {
  const failures = [];
  page.on('pageerror', error => failures.push(error.message));
  // Keep the live search and history reads while leaving the database untouched.
  await page.route('**/api/threads', route => route.request().method() === 'POST'
    ? route.fulfill({ json: { id: 'browser-check' } }) : route.continue());
  await page.goto(base);
  await page.getByRole('heading', { name: 'Vantage', exact: true }).waitFor();
  const accent = () => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim().toLowerCase());
  assert.equal(await accent(), 'rgb(5, 150, 105)');
  const heights = await page.locator('.perspectives summary, .mode-switch').evaluateAll(nodes => nodes.map(node => node.offsetHeight));
  assert.deepEqual(heights, [36, 36]);
  await page.getByRole('button', { name: 'Research', exact: true }).click();
  await page.waitForFunction(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim().toLowerCase() === 'rgb(29, 78, 216)');
  await page.getByRole('button', { name: 'AI Summary', exact: true }).click();
  await page.waitForFunction(() => {
    const canvas = document.querySelector('.electric-border__canvas');
    const gl = canvas?.getContext('webgl2');
    if (!gl || gl.isContextLost() || !canvas.style.width) return false;
    window.borderCheck = { canvas, gl };
    return true;
  });
  await page.getByRole('button', { name: 'News', exact: true }).click();
  await page.getByRole('button', { name: 'Research', exact: true }).click();
  assert(await page.evaluate(() => {
    const canvas = document.querySelector('.electric-border__canvas');
    return canvas === window.borderCheck.canvas && canvas.getContext('webgl2') === window.borderCheck.gl;
  }));
  await page.reload();
  await page.waitForFunction(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim().toLowerCase() === 'rgb(29, 78, 216)');
  assert.equal(await page.getByRole('button', { name: 'AI Summary', exact: true }).getAttribute('aria-pressed'), 'true');
  await page.keyboard.press('Control+k');
  await page.getByRole('dialog', { name: 'Research History' }).waitFor();
  assert.equal(await page.locator('#thread-vault').evaluate(node => getComputedStyle(node).backgroundColor), 'rgb(255, 255, 255)');
  await page.keyboard.press('Escape');
  await page.getByRole('dialog', { name: 'Research History' }).waitFor({ state: 'hidden' });
  assert(await page.locator('.suggestion-card').count() >= 2);
  await page.getByRole('textbox', { name: 'Your question' }).fill('what is 2 + 2?');
  const origin = (await page.locator('.dock').boundingBox()).y;
  await page.getByRole('button', { name: 'Send question' }).click();
  assert(await page.locator('.dock').evaluate(dock => dock.getAnimations().some(
    animation => animation.effect.getTiming().duration === 420)));
  await page.waitForFunction(start => document.querySelector('.dock').getBoundingClientRect().top > start + 20, origin);
  await page.getByText('Vantage Research covers published studies and clearly identified preprints.').waitFor();
  assert.equal(await page.locator('.source-links a').count(), 0);
  const canvas = await page.locator('.electric-border__canvas').boundingBox();
  assert(canvas.x >= 0 && canvas.y >= 0 && canvas.x + canvas.width <= viewport.width && canvas.y + canvas.height <= viewport.height,
    'ElectricBorder canvas should keep its full 64px drawing margin inside the viewport');
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.getByRole('button', { name: '+ New Chat', exact: true }).click();
  await page.getByRole('button', { name: 'News', exact: true }).click();
  await page.getByRole('button', { name: 'Instant Brief', exact: true }).click();
  await page.getByRole('textbox', { name: 'Your question' }).fill('what happened with BISP payments?');
  await page.getByRole('button', { name: 'Send question' }).click();
  const source = page.locator('.source-links a').first();
  await source.waitFor({ timeout: 25000 });
  assert.match(await source.getAttribute('href'), /^https?:/);
  assert.equal(await source.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(await page.locator('.coverage-tone').evaluate(node => node.offsetHeight), 28);
  assert.deepEqual(failures, []);
}

(async () => {
  const browser = await chromium.launch({ args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}) });
  try {
    for (const viewport of [{ width: 1440, height: 960 }, { width: 390, height: 844 }, { width: 320, height: 740 }]) {
      const page = await browser.newPage({ viewport });
      await check(page, viewport);
      console.log('Verified browser layout and interactions at ' + viewport.width + 'px');
      await page.close();
    }
    if (process.env.CHECK_REFRESH === '1') {
      const page = await browser.newPage();
      await page.goto(base);
      await page.getByRole('heading', { name: 'Vantage', exact: true }).waitFor();
      const queued = page.waitForResponse(response => response.url().includes('/api/refresh?domain=news'));
      const status = page.waitForResponse(response => response.url().includes('/api/status?job_id='));
      await page.getByRole('button', { name: 'Refresh', exact: false }).click();
      await page.getByRole('button', { name: 'Syncing...' }).waitFor();
      assert.equal((await queued).status(), 202);
      assert((await (await status).json()).refresh.job_id);
      const job = await (await queued).json();
      await page.getByRole('status').filter({ hasText: /Synced [\d,]+ new articles/ }).waitFor({ timeout: 150000 });
      console.log('Verified live Refresh completion for ' + job.job_id);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
