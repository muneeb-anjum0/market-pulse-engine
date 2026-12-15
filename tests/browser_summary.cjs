const assert=require('node:assert/strict');
const {chromium}=require('playwright');
(async()=>{
  const browser=await chromium.launch({args:['--no-sandbox']});
  try {
    const page=await browser.newPage({viewport: {width: 1280, height: 900}});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(process.env.LIVE_API_URL || 'http://localhost:8000');
    await page.locator('#mode-toggle').click();
    await page.fill('#question','What happened at the Khairpur police station?');
    await page.locator('#question').press('Enter');
    await page.locator('.response-mode-pill').waitFor({timeout:180000});
    assert.equal(await page.locator('.response-mode-pill').innerText(),'AI Summary');
    assert.equal(await page.locator('.mode-note').count(),0);
    const trigger=page.locator('.tone-trigger'), popup=page.locator('.tone-popover');
    assert(!(await popup.isVisible()));
    const capsule = page.locator('.coverage-tone');
    const before = await capsule.boundingBox();
    await trigger.hover();
    await popup.waitFor();
    await page.waitForTimeout(350);
    const after = await capsule.boundingBox();
    assert(Math.abs(after.x - before.x) <= 1 && after.width > before.width);
    assert.equal(await popup.locator('.tone-stat').count(),3);
    assert.equal(await popup.locator('.tone-pip').count(),await page.locator('.source-links a').count());
    assert.equal(await popup.locator('svg').count(),0);
    await page.mouse.move(0,0);
    await popup.waitFor({state:'hidden'});
    await trigger.focus();
    await popup.waitFor(); await page.waitForTimeout(350);
    const paragraphs = await page.locator('.overview-callout p, .in-depth p').evaluateAll(nodes =>
      nodes.map(node => ({links: node.querySelectorAll('.inline-citation').length,
        endsInLink: node.lastElementChild?.matches('.inline-citation'),
        text: node.textContent})));
    assert(paragraphs.length > 1);
    assert(paragraphs.every(({links, endsInLink, text}) => links && endsInLink && !/\s+[.!?]/.test(text)));
    assert.equal(new Set(paragraphs.map(p => p.text)).size, paragraphs.length);
    assert.deepEqual(errors,[]);
    console.log('Live AI Summary completed. Hover and keyboard focus both revealed',await popup.locator('.tone-pip').count(),'article squares.');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
