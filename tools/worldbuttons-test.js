// Car Factory Tycoon — © 2026 Brakeco Games. All rights reserved.
// Browsertest voor de upgradeknoppen in de 3D-fabriek (Auto Production en Sales Team).
// Gebruik: python3 -m http.server 8123 &  →  node tools/worldbuttons-test.js [url] [screenshotmap]
const { chromium, devices } = require('playwright');
const path = require('path'), fs = require('fs');
const URL = process.argv[2] || 'http://localhost:8123/index.html?cg=0';
const OUT = process.argv[3] || path.join(__dirname, '..', 'dist', 'shots-world');
fs.mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
const check = (n, ok, info) => { results.push(ok); console.log((ok ? '  ✓ ' : '  ✗ ') + n + (info ? ' — ' + info : '')); };

async function run(browser, label, opts, touch) {
  console.log(`\n== ${label} ==`);
  const ctx = await browser.newContext(opts); const p = await ctx.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
  await p.goto(URL);
  await p.waitForFunction(() => !document.getElementById('loading'));
  await sleep(600);
  const btn = id => p.evaluate(id => CFT.Render.upgButtons[id] || null, id);
  const tapAt = async (x, y) => { if (touch) await p.touchscreen.tap(x, y); else await p.mouse.click(x, y); };
  const noOverlap = b => p.evaluate(b => !CFT.Render.blockers.some(r => b.x < r.x + r.w && b.x + b.w > r.x && b.y < r.y + r.h && b.y + b.h > r.y), b);
  const inView = b => p.evaluate(b => b.x >= 0 && b.y >= 0 && b.x + b.w <= innerWidth && b.y + b.h <= innerHeight, b);

  // arm: grijs
  let b = await btn('autoProd');
  check(`[${label}] Auto Production button visible at start`, !!b, b && `${Math.round(b.w)}×${Math.round(b.h)} at ${Math.round(b.x)},${Math.round(b.y)}`);
  check(`[${label}] grey when not affordable`, b && !b.afford);
  b && check(`[${label}] no overlap with UI`, await noOverlap(b));
  await p.screenshot({ path: `${OUT}/${label}-1-grey.png` });
  // genoeg geld: groen en pulserend + hint
  await p.evaluate(() => { CFT.Game.s.money = 100; CFT.Game.s.tut = 4; });
  await sleep(700);
  b = await btn('autoProd');
  const hint = await p.evaluate(() => { const h = document.getElementById('hint'); return h.hidden ? '' : h.textContent; });
  check(`[${label}] green when affordable`, b && b.afford);
  check(`[${label}] tutorial hint points to factory button`, /Auto Production/.test(hint), hint);
  await p.screenshot({ path: `${OUT}/${label}-2-green.png` });
  // kopen door te tikken/klikken
  await tapAt(b.x + b.w / 2, b.y + b.h / 2);
  await sleep(400);
  let lv = await p.evaluate(() => CFT.Game.s.upg.autoProd);
  check(`[${label}] buy Auto Production from 3D world`, lv === 1, 'level ' + lv + ', money ' + await p.evaluate(() => CFT.Game.s.money.toFixed(0)));
  b = await btn('autoProd');
  check(`[${label}] shows level after purchase`, b && b.lvl === 1);

  // Sales Team
  await p.evaluate(() => { CFT.Game.s.money = 300; });
  await sleep(500);
  b = await btn('autoSell');
  check(`[${label}] Sales Team button visible`, !!b && b.afford);
  b && check(`[${label}] Sales Team no overlap with UI`, await noOverlap(b));
  if (b) await tapAt(b.x + b.w / 2, b.y + b.h / 2);
  await sleep(400);
  check(`[${label}] buy Sales Team from 3D world`, await p.evaluate(() => CFT.Game.s.upg.autoSell) === 1);
  await p.screenshot({ path: `${OUT}/${label}-3-bought.png` });

  // camerabewegingen: knoppen volgen het 3D-object, blijven in beeld en leesbaar
  await p.evaluate(() => { CFT.Game.s.money = 1e5; });
  const states = [];
  for (const [name, fn] of [
    ['rotate', () => CFT.Render.rotate(0.6)],
    ['rotate-back', () => CFT.Render.rotate(-1.2)],
    ['zoom-in', () => CFT.Render.zoomAt(innerWidth / 2, innerHeight / 2, 1.6)],
    ['zoom-out', () => CFT.Render.zoomAt(innerWidth / 2, innerHeight / 2, 1 / 2.4)],
    ['pan', () => CFT.Render.pan(-60, 30)],
    ['tilt', () => CFT.Render.rotate(0, 0.3)],
  ]) {
    const before = await btn('autoProd');
    await p.evaluate(fn); await sleep(900);
    const after = await btn('autoProd'), sell = await btn('autoSell');
    const moved = before && after ? Math.hypot(after.x - before.x, after.y - before.y) : null;
    states.push(after);
    const okSize = !after || (after.h >= 22 && after.h <= 50);
    check(`[${label}] camera ${name}: button follows object`, (after ? (await inView(after)) && (await noOverlap(after)) : true) && okSize,
      after ? `moved ${Math.round(moved)}px, size ${Math.round(after.w)}×${Math.round(after.h)}${sell ? '' : ', sales button off-screen/hidden'}` : 'off-screen (hidden)');
    await p.screenshot({ path: `${OUT}/${label}-4-${name}.png` });
  }
  // vrije camera: met knop klikken na draaien/zoomen werkt nog steeds
  b = await btn('autoProd') || await btn('autoSell');
  if (b) { const id = await btn('autoProd') ? 'autoProd' : 'autoSell'; const l0 = await p.evaluate(id => CFT.Game.s.upg[id], id); await tapAt(b.x + b.w / 2, b.y + b.h / 2); await sleep(300);
    check(`[${label}] buy after camera move`, await p.evaluate(id => CFT.Game.s.upg[id], id) === l0 + 1); }
  // terug naar overzicht
  await p.evaluate(() => { CFT.Render.cam.user = false; CFT.UI.layoutPads(); });
  await sleep(900);
  // paneel: 'In factory' verwijst naar de knop
  await p.evaluate(() => CFT.UI.openTab('upgrades')); await sleep(300);
  const loc = await p.evaluate(() => !!document.querySelector('[data-act="locate:autoSell"]'));
  check(`[${label}] Upgrades panel points to factory`, loc);
  if (loc) { await p.evaluate(() => document.querySelector('[data-act="locate:autoSell"]').click()); await sleep(1200);
    b = await btn('autoSell');
    check(`[${label}] 'In factory' focuses Sales Team button`, !!b && await p.evaluate(() => CFT.UI.tab === null), b ? `${Math.round(b.x)},${Math.round(b.y)}` : '');
    await p.screenshot({ path: `${OUT}/${label}-5-locate.png` }); }
  // maximaal: knop verdwijnt
  await p.evaluate(() => { const G = CFT.Game; G.s.money = 1e12; while (G.buyUpgrade('autoProd')); while (G.buyUpgrade('autoSell')); });
  await sleep(500);
  check(`[${label}] buttons disappear when maxed`, !(await btn('autoProd')) && !(await btn('autoSell')));
  check(`[${label}] no JS errors`, errs.length === 0, errs.slice(0, 3).join(' | '));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  await run(browser, 'desktop', { viewport: { width: 1366, height: 768 } }, false);
  await run(browser, 'desktop-small', { viewport: { width: 1024, height: 640 } }, false);
  await run(browser, 'tablet', { ...devices['iPad Mini'] }, true);
  await run(browser, 'phone', { ...devices['iPhone 13'] }, true);
  await run(browser, 'phone-land', { ...devices['iPhone 13 landscape'] }, true);
  await browser.close();
  const fail = results.filter(r => !r).length;
  console.log(`\n${results.length - fail}/${results.length} checks passed`);
  process.exit(fail ? 1 : 0);
})();
