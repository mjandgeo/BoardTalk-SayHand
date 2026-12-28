/* Optional browser smoke test (Node + playwright-core + Edge/Chrome). Run:
     D:/node.exe tests/ui_smoke.cjs
   Or set PLAYWRIGHT_CORE to the playwright-core module path and BROWSER_EXE to a browser executable. */
const path = require('path');
const fs = require('fs');
const candidates = [
  process.env.PLAYWRIGHT_CORE,
  'C:/Users/mj/orca/projects/sayhand/skydive-local/_tools/browser/node_modules/playwright-core',
  path.join(__dirname, '..', 'node_modules', 'playwright-core'),
  'playwright-core',
].filter(Boolean);
let chromium = null;
for (const c of candidates) { try { chromium = require(c).chromium; break; } catch (e) {} }
if (!chromium) { console.error('SKIP: playwright-core not found (set PLAYWRIGHT_CORE)'); process.exit(0); }
const browsers = [
  process.env.BROWSER_EXE,
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
].filter(Boolean);
(async () => {
  let browser = null;
  for (const exe of browsers) {
    if (!fs.existsSync(exe)) continue;
    try { browser = await chromium.launch({ executablePath: exe, headless: true, args: ['--no-sandbox'] }); break; } catch (e) {}
  }
  if (!browser) { console.error('SKIP: no browser executable found (set BROWSER_EXE)'); process.exit(0); }
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push('PAGEERROR: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push('CONSOLE: ' + m.text()); });
  await page.goto('file:///' + path.resolve(__dirname, '..', 'web', 'index.html').replace(/\\/g, '/'), { waitUntil: 'load' });
  await page.waitForTimeout(700);
  const init = await page.evaluate(() => ({
    comps: document.querySelectorAll('.comp').length, tracks: document.querySelectorAll('.track').length,
    title: document.getElementById('lesson-title').textContent, lessonHidden: document.getElementById('lesson-card').hidden,
    qa: window.__QA_DATA__.entries.length
  }));
  await page.click('#btn-next'); await page.waitForTimeout(300);
  const step2 = await page.evaluate(() => document.getElementById('step-progress').textContent);
  await page.click('#btn-fit'); await page.waitForTimeout(500);
  const pos = await page.evaluate(() => {
    const g = document.querySelector('.comp[data-ref="U401"]'); const r = g.querySelector('.comp-hit').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  await page.mouse.click(pos.x, pos.y); await page.waitForTimeout(400);
  const sel = await page.evaluate(() => ({ ref: document.getElementById('comp-ref').textContent, hidden: document.getElementById('comp-info').hidden }));
  await page.fill('#qa-input', 'U401为什么会热'); await page.click('#qa-send'); await page.waitForTimeout(150);
  const qaOk = await page.evaluate(() => document.getElementById('qa-answer').innerText.includes('U401'));
  await page.click('.board-tab[data-board="M2"]'); await page.waitForTimeout(400);
  const m2 = await page.evaluate(() => ({ comps: document.querySelectorAll('.comp').length, name: document.getElementById('board-name').textContent }));
  await page.click('#btn-compare'); await page.waitForTimeout(300);
  const cmp = await page.evaluate(() => ({ hidden: document.getElementById('compare-card').hidden, steps: document.querySelectorAll('.cmp-step').length }));
  console.log(JSON.stringify({ init, step2, sel, qaOk, m2, cmp, errors }, null, 1));
  const ok = init.comps === 147 && init.tracks === 1774 && init.qa >= 40 && !init.lessonHidden && step2 === '2 / 12'
    && sel.ref === 'U401' && sel.hidden === false && qaOk && m2.comps === 207 && cmp.hidden === false && cmp.steps >= 4 && errors.length === 0;
  await browser.close();
  console.log(ok ? 'PASS UI smoke' : 'FAIL UI smoke');
  process.exit(ok ? 0 : 1);
})().catch(e => { console.error('UI smoke error', e); process.exit(1); });
