// Records the extension's teen-facing screens (standalone, URL params) + the live settings screen.
// Extension shots: 1600x900 viewport, CSS zoom injected so the card fills the frame.
// usage: node record_ext.mjs [--only name1,name2]
import { chromium } from 'playwright';
import { mkdirSync, renameSync, readFileSync, rmSync, existsSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const EXT = 'http://127.0.0.1:8090';
const DASH = 'http://localhost:5173';
const OUT = path.join(ROOT, 'captures', 'footage');
const JWT = readFileSync('/home/hani/.hermes/cache/scratch/aegis_parent.jwt', 'utf8').trim();
const W = 1600, H = 900;
const only = (process.argv.find(a => a.startsWith('--only=')) || '').slice(7).split(',').filter(Boolean);
mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function record(name, steps) {
  if (only.length && !only.includes(name)) return;
  const vdir = path.join(tmpdir(), `aegis-ext-${name}-${Date.now()}`);
  mkdirSync(vdir, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: vdir, size: { width: W, height: H } } });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e).slice(0, 120)));
  await steps(page, errors);
  const raw = await page.video().path();
  await ctx.close();
  await browser.close();
  const dest = path.join(OUT, `${name}.webm`);
  if (existsSync(dest)) rmSync(dest);
  renameSync(raw, dest);
  rmSync(vdir, { recursive: true, force: true });
  console.log(`OK ${name} (${(statSync(dest).size / 1024).toFixed(0)} KB)${errors.length ? ` pageerrors=${errors[0]}` : ''}`);
}

// extension screen: zoom the card to fill the frame, then hold still
function extShot(url, holdMs = 4200) {
  const log = m => console.log(`  [${new Date().toISOString().slice(11, 19)}] ${m}`);
  return async page => {
    log('goto ' + url);
    await page.goto(EXT + url, { waitUntil: 'networkidle', timeout: 25000 });
    log('loaded, settling');
    await sleep(900);
    const box = await page.evaluate(() => {
      const el = document.querySelector('.card') || document.querySelector('.page-shell') || document.body;
      const r = el.getBoundingClientRect();
      return { x: r.x, y: r.y, w: r.width, h: r.height };
    });
    log('box ' + JSON.stringify(box));
    const zoom = Math.min(2.8, Math.max(1.15, Math.min((W - 260) / box.w, (H - 150) / box.h)));
    await page.addStyleTag({ content: `html { zoom: ${zoom.toFixed(2)}; }` });
    log('zoom ' + zoom.toFixed(2));
    await sleep(300);
    await page.evaluate(() => {
      const el = document.querySelector('.card') || document.querySelector('.page-shell') || document.body;
      el.scrollIntoView({ block: 'center', inline: 'center' });
    });
    log('centered, holding ' + holdMs + 'ms');
    await sleep(500);
    await sleep(holdMs);
    log('hold done');
  };
}

const shots = [
  { name: 'ext_blocked_scam', steps: extShot('/ui/blocked.html?reason=scam_pattern&links=scam&lang=en') },
  { name: 'ext_values', steps: extShot('/ui/blocked.html?reason=values_layer_block&links=values&cat=alcohol&lang=en') },
  { name: 'ext_help', steps: extShot('/ui/help.html?text=self_harm_help&hot=16328,16000&cont=1&lang=en', 4600) },
  { name: 'ext_cantcheck', steps: extShot('/ui/cant-check.html?lang=en') },
  { name: 'ext_ratelimit', steps: extShot('/ui/rate-limited.html?why=busy&limit=20&wait=30&lang=en') },
  { name: 'dash_settings_ar', steps: async page => {
      await page.addInitScript(([token]) => {
        sessionStorage.setItem('aegis_parent_token', token);
        sessionStorage.setItem('aegis_parent_name', 'Hany');
        sessionStorage.setItem('aegis_dashboard_theme', 'dark');
      }, [JWT]);
      await page.goto(DASH, { waitUntil: 'networkidle' });
      await page.waitForSelector('.nav-tabs', { timeout: 20000 });
      await page.locator('.nav-tab').nth(4).click();
      await sleep(2500);   // let the settings screen settle
      await sleep(20500);  // hold still — no clicks, no scrolling, top of page
    } },
];

for (const s of shots) {
  try { await record(s.name, s.steps); }
  catch (e) { console.error(`FAIL ${s.name}: ${String(e).slice(0, 200)}`); process.exitCode = 1; }
}
console.log('record_ext done');
