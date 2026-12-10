// Records the real AEGIS dashboard (demo-mode fixtures + live local-API data) and the
// extension sidebar preview with Playwright. Output: captures/footage/*.webm
// usage: node record.mjs [--only name1,name2] [--smoke]
import { chromium } from 'playwright';
import { mkdirSync, renameSync, readFileSync, rmSync, existsSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const BASE = 'http://localhost:5173';
const OUT = path.join(ROOT, 'captures', 'footage');
const JWT = readFileSync('/home/hani/.hermes/cache/scratch/aegis_parent.jwt', 'utf8').trim();
const W = 1600, H = 900;
const only = (process.argv.find(a => a.startsWith('--only=')) || '').slice(7).split(',').filter(Boolean);
const SMOKE = process.argv.includes('--smoke');
mkdirSync(OUT, { recursive: true });

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function shoot(name, { live = false, lang = 'en', steps }) {
  if (only.length && !only.includes(name)) return null;
  const vdir = path.join(tmpdir(), `aegis-rec-${name}-${Date.now()}`);
  mkdirSync(vdir, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({
    viewport: { width: W, height: H },
    recordVideo: { dir: vdir, size: { width: W, height: H } },
  });
  await ctx.addInitScript(([token, language]) => {
    if (token) {
      sessionStorage.setItem('aegis_parent_token', token);
      sessionStorage.setItem('aegis_parent_name', 'Hany');
    }
    sessionStorage.setItem('aegis_dashboard_lang', language);
    sessionStorage.setItem('aegis_dashboard_theme', 'dark');
  }, [live ? JWT : '', lang]);
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e).slice(0, 120)));
  await page.goto(BASE, { waitUntil: 'networkidle' });
  await steps(page, errors);
  const raw = await page.video().path();
  await ctx.close();
  await browser.close();
  const dest = path.join(OUT, `${name}.webm`);
  if (existsSync(dest)) rmSync(dest);
  renameSync(raw, dest);
  rmSync(vdir, { recursive: true, force: true });
  const kb = (statSync(dest).size / 1024).toFixed(0);
  console.log(`OK ${name} (${kb} KB)${errors.length ? ` pageerrors=${errors.length}: ${errors[0]}` : ''}`);
  return dest;
}

async function enterDemo(page) {
  await page.getByRole('button', { name: /Explore Demo Dashboard/i }).click();
  await page.waitForSelector('.nav-tabs', { timeout: 15000 });
  await sleep(1200);
}
const tab = i => page => page.locator('.nav-tab').nth(i).click().then(() => sleep(1500));

const shots = [
  // --- sign-in landing (the real front door) ---
  { name: 'signin', steps: async page => { await sleep(2500); } },

  // --- demo mode tour (real contract fixtures, English) ---
  { name: 'demo_home', steps: async page => { await enterDemo(page); await sleep(2500); } },
  { name: 'demo_stats', steps: async page => { await enterDemo(page); await tab(1)(page); await sleep(2500); } },
  { name: 'demo_ledger', steps: async page => { await enterDemo(page); await tab(2)(page); await sleep(2500); } },
  { name: 'demo_alerts', steps: async page => {
      await enterDemo(page); await tab(3)(page);
      const ev = page.locator('button, [role=button]').filter({ hasText: /evidence|why|view|reveal|أدلة|الدليل|اعرض|شوف/i }).first();
      if (await ev.count()) { await ev.click().catch(() => {}); await sleep(1500); }
      await sleep(2000);
    } },
  { name: 'demo_settings', steps: async page => { await enterDemo(page); await tab(4)(page); await sleep(2500); } },
  // --- demo mode in Egyptian Arabic (RTL) ---
  { name: 'demo_ar', lang: 'ar', steps: async page => { await enterDemo(page); await sleep(2500); } },

  // --- LIVE mode: real local API, real data from the demo run ---
  { name: 'live_home', live: true, steps: async page => {
      await page.waitForSelector('.nav-tabs', { timeout: 20000 });
      const day = page.getByRole('button', { name: /(يوم|day)/i }).first();
      if (await day.count()) { await day.click().catch(() => {}); await sleep(1000); }
      await sleep(2500); } },
  { name: 'live_stats', live: true, steps: async page => {
      await page.waitForSelector('.nav-tabs', { timeout: 20000 }); await tab(1)(page); await sleep(3000); } },
  { name: 'live_ledger', live: true, steps: async page => {
      await page.waitForSelector('.nav-tabs', { timeout: 20000 }); await tab(2)(page); await sleep(3000); } },
  { name: 'live_alerts', live: true, steps: async page => {
      await page.waitForSelector('.nav-tabs', { timeout: 20000 }); await tab(3)(page); await sleep(1500);
      const ev = page.locator('button, [role=button]').filter({ hasText: /evidence|why|view|reveal|أدلة|الدليل|اعرض|شوف/i }).first();
      if (await ev.count()) { await ev.click().catch(() => {}); await sleep(2000); }
      await sleep(2000); } },
  { name: 'live_ar', live: true, steps: async page => {
      // device settings language ar-EG makes the app render Arabic RTL natively on load
      await page.waitForSelector('.nav-tabs', { timeout: 20000 }); await sleep(2000);
      const day = page.getByRole('button', { name: /(يوم|day)/i }).first();
      if (await day.count()) { await day.click().catch(() => {}); await sleep(1200); }
      await sleep(5000); } },
];

if (SMOKE) {
  // quick check: live mode renders real data, demo mode enters
  const page = await (await chromium.launch()).newPage();
  await page.setViewportSize({ width: W, height: H });
  await page.addInitScript(([token]) => {
    sessionStorage.setItem('aegis_parent_token', token);
    sessionStorage.setItem('aegis_dashboard_theme', 'dark');
  }, [JWT]);
  await page.goto(BASE, { waitUntil: 'networkidle' });
  await page.waitForSelector('.nav-tabs', { timeout: 20000 });
  const text = (await page.locator('body').innerText()).slice(0, 600);
  console.log('LIVE SMOKE OK, first 600 chars:\n', text);
  await page.context().browser().close();
  process.exit(0);
}

for (const s of shots) {
  try { await shoot(s.name, s); }
  catch (e) { console.error(`FAIL ${s.name}: ${String(e).slice(0, 200)}`); process.exitCode = 1; }
}
