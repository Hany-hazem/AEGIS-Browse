// AEGIS background (brief Task 4). The ONLY part that talks to the network and holds the device key.
// Fail closed everywhere: anything that throws while checking a page shows the can't-check page, never "allow".
"use strict";
const L = self.AegisLib;
const C = AEGIS_CONFIG;
const store = browser.storage.local;

const S = {
  lists: { malicious: new Set(), blocked: new Map(), study: new Set() },  // blocked: domain -> category
  feeds: { hosts: new Set(), urls: new Set() },  // urls: "host/raw path" (ADR-35)
  config: null,
  cache: new Map(),       // "domain/path" -> {res, exp}   (local verdict cache, server ttl_s)
  tabs: new Map(),        // tabId -> {key, category, verdict, card}
  released: new Set(),    // alert ids already released from the vault
  paused: new Map(),      // tabId -> href behind the "Slow down" page, opened again by its auto-retry
  continueTo: new Map(),  // tabId -> {href, key}: allowed page behind a help screen (address kept here, never in a URL)
  inflight: new Map(),    // "tabId|key" -> classify promise: one check per page at a time
  tabLatestKey: new Map(), // tabId -> latest mkey started in this tab (cancels stale queued/retrying checks)
  activeTabId: null,      // prioritized in the client-side classify queue
  queue: [],              // FIFO classify queue entries waiting for a concurrency slot
  running: 0,             // active classify requests in flight from this browser
};

// ---------------------------------------------------------------- small helpers
const ui = (page, params) => browser.runtime.getURL(`ui/${page}.html`) + (params ? "?" + new URLSearchParams(params) : "");
const today = (d = new Date()) => d.toLocaleDateString("en-CA");  // YYYY-MM-DD, local time
const TZ = Intl.DateTimeFormat().resolvedOptions().timeZone || "Africa/Cairo";

async function apiBase() {
  const { api_base } = await store.get("api_base");
  return api_base || C.API_BASE;
}

async function api(method, path, body, { auth = true, timeoutMs = 15000 } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (auth) {
    const { device_key } = await store.get("device_key");
    if (!device_key) throw Object.assign(new Error("not paired"), { status: 401 });
    headers.Authorization = `Bearer ${device_key}`;
  }
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch((await apiBase()) + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal: ctl.signal,
    });
    const text = await r.text();
    const json = text ? JSON.parse(text) : null;
    if (!r.ok) throw Object.assign(new Error(`HTTP ${r.status}`), { status: r.status, json });
    return json;
  } finally {
    clearTimeout(timer);
  }
}

// ---------------------------------------------------------------- lists (Sentinel, brief §4.4)
async function loadLists() {
  const demo = await (await fetch(browser.runtime.getURL("lists/demo.json"))).json();
  S.lists.malicious = new Set(demo.malicious);
  S.lists.study = new Set(demo.study);
  S.lists.blocked = new Map();
  for (const [cat, domains] of Object.entries(demo.blocked_categories)) for (const d of domains) S.lists.blocked.set(d, cat);
  // UT1 category lists (ADR-38): small ones as domain lists, the adult list as a Bloom filter
  const get = (f) => fetch(browser.runtime.getURL("lists/ut1/" + f));
  const ut1 = await (await get("ut1.json")).json();
  for (const [cat, l] of Object.entries(ut1.lists)) {
    const set = cat === "phishing" ? S.lists.malicious : null;
    for (const d of (await (await get(l.file)).text()).split("\n")) {
      if (!d) continue;
      if (set) set.add(d); else if (!S.lists.blocked.has(d)) S.lists.blocked.set(d, cat);
    }
  }
  S.lists.ads = new Set((await (await fetch(browser.runtime.getURL("lists/ads.txt"))).text())
    .split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#")));
  S.blooms = [];
  for (const [cat, b] of Object.entries(ut1.bloom)) S.blooms.push({ cat, m: b.m, k: b.k, bits: new Uint8Array(await (await get(b.file)).arrayBuffer()) });
  const { feeds } = await store.get("feeds");
  // a cache from before ADR-35 (whole hosts only) is skipped; the refresh at start replaces it
  if (feeds && feeds.urls) S.feeds = { hosts: new Set(feeds.hosts), urls: new Set(feeds.urls) };
}

async function refreshFeeds() {
  const hosts = new Set(), urls = new Set();
  for (const url of Object.values(C.FEEDS)) {
    try {
      const r = await fetch(url, { cache: "no-store" });
      if (!r.ok) continue;
      const e = L.feedEntries(await r.text());
      e.hosts.forEach((h) => hosts.add(h));
      e.urls.forEach((u) => urls.add(u));
    } catch (_) { /* keep the last good copy */ }
  }
  if (hosts.size || urls.size) {
    S.feeds = { hosts, urls };
    await store.set({ feeds: { at: Date.now(), hosts: [...hosts], urls: [...urls] } });
  }
}

function allowlisted(domain) {
  const parent = new Set((S.config && S.config.allowlist_domains) || []);
  return L.domainIn(domain, S.lists.study) || L.domainIn(domain, parent);
}

// rawPath: the unmasked pathname, because feed paths hold the long IDs cleanUrl would turn into [id]
function listBlock(domain, rawPath) {
  if (L.domainIn(domain, S.lists.malicious) || S.feeds.hosts.has(domain) || S.feeds.urls.has(domain + rawPath)) return "phishing";
  const parts = domain.split(".");
  for (let i = 0; i < parts.length - 1; i++) {
    const d = parts.slice(i).join(".");
    const cat = S.lists.blocked.get(d) || (S.blooms || []).find((b) => L.bloomHas(b.bits, b.m, b.k, d))?.cat;
    if (cat) return cat;
  }
  return null;
}

// ---------------------------------------------------------------- event log (labels only, brief §4.10)
async function logEvent(e) {
  const { events = [] } = await store.get("events");
  const cutoff = Date.now() - C.EVENT_DAYS * 86400e3;
  const kept = events.filter((x) => x.t >= cutoff);
  kept.push({ t: Date.now(), date: today(), ...e });  // no URL, no title
  await store.set({ events: kept });
}

async function recentCategories() {
  const { events = [] } = await store.get("events");
  const since = Date.now() - 30 * 60e3;
  const cats = [];
  for (const e of events.slice().reverse()) {
    if (e.t < since) break;
    if (e.category && e.category !== "none" && !cats.includes(e.category)) cats.push(e.category);
    if (cats.length >= 5) break;
  }
  return cats;
}

// ---------------------------------------------------------------- config + pairing
async function fetchConfig() {
  try {
    const cfg = await api("GET", "/v1/device/config");
    if (!S.config || S.config.config_etag !== cfg.config_etag) S.cache.clear();  // policy changed: old verdicts out
    S.config = cfg;
    await store.set({ config: cfg });
  } catch (_) { /* keep the last config */ }
}

async function pairStart() {
  // the OS name only ("win", "linux", "mac"), so the parent can tell this computer from the child's others
  const os = await browser.runtime.getPlatformInfo().then((p) => p.os).catch(() => "");
  const r = await api("POST", "/v1/pair/start" + (os ? `?platform=${encodeURIComponent(os)}` : ""), undefined, { auth: false });
  await store.set({ device_id: r.device_id, device_key: r.device_key });
  return { code: r.code, expires_at: r.expires_at };
}

async function pairStatus() {
  const r = await api("GET", "/v1/pair/status");
  if (r.status === "active" && !S.config) await fetchConfig();
  return { status: r.status, family_name: r.family };
}

// ---------------------------------------------------------------- the page check (brief §3)
function go(tabId, url) {
  return browser.tabs.update(tabId, { url });
}

// Live shield: the toolbar button shows what AEGIS decided for the page in this tab.
const SHIELD = {
  checking: { text: "•", color: "#d97706", msg: "shieldChecking" },
  safe: { text: "✓", color: "#0f9f7a", msg: "shieldSafe" },
  study: { text: "✓", color: "#0f4c5c", msg: "shieldStudy" },
  blocked: { text: "!", color: "#b91c1c", msg: "shieldBlocked" },
};
function shield(tabId, state) {
  if (!browser.browserAction || tabId == null || tabId < 0) return;
  const s = SHIELD[state];
  browser.browserAction.setBadgeText({ tabId, text: s ? s.text : "" }).catch(() => {});
  if (s) browser.browserAction.setBadgeBackgroundColor({ tabId, color: s.color }).catch(() => {});
  if (s && browser.browserAction.setBadgeTextColor) browser.browserAction.setBadgeTextColor({ tabId, color: "#ffffff" }).catch(() => {});
  const title = (s && browser.i18n.getMessage(s.msg)) || browser.i18n.getMessage("toolbarTitle");
  browser.browserAction.setTitle({ tabId, title }).catch(() => {});
}

function wantsHelp(res) {
  return !!(res.help_screen && res.help_screen.show && res.help_screen.text_key !== "checker_unavailable");
}

function screenFor(res) {
  const links = (res.redirect && res.redirect.links_key) || "generic";
  if (wantsHelp(res)) {
    const p = { text: res.help_screen.text_key, links, hot: (res.help_screen.hotlines || []).join(",") };
    if (res.verdict === "allow") p.cont = "1";  // help first, then the teen may continue (brief B14 scenario 6)
    return ui("help", p);
  }
  if (res.reason_code === "checker_unavailable" || res.reason_code === "system2_unavailable") return ui("cant-check");
  return ui("blocked", { reason: res.reason_code || "blocked", links });
}

async function releaseIfFired(res) {
  const esc = res.escalation;
  if (!esc || !esc.fired || !esc.alert_id || S.released.has(esc.alert_id) || !res.vault_key) return;
  const entry = await AegisVault.open(res.vault_key);
  if (!entry) return;
  await api("POST", "/v1/vault/release", {
    schema_version: "2.1", alert_id: esc.alert_id, vault_key: res.vault_key, url: entry.url, snippet: entry.snippet,
    query: entry.query || "",
  });
  S.released.add(esc.alert_id);
}

// Verdict-cache / tab key: a search page is keyed by its query too, so one allowed search never lets the next one
// through (memory only; the vault keeps domain + path).
function memKey(href) {
  const { domain, path } = L.cleanUrl(href);
  const q = L.searchQuery(href);
  return q ? `${domain}${path}?q=${q}` : domain + path;
}

function isStale(tabId, mkey) {
  return tabId != null && S.tabLatestKey.get(tabId) !== mkey;
}

function cancelQueued(tabId, keepMkey = null) {
  if (tabId == null) return;
  for (let i = S.queue.length - 1; i >= 0; i--) {
    const item = S.queue[i];
    if (item.tabId === tabId && (keepMkey === null || item.mkey !== keepMkey)) {
      S.queue.splice(i, 1);
      item.cancelled = true;
      item.resolve({ __cancelled: true });
    }
  }
}

function drainQueue() {
  while (S.running < (C.CLASSIFY_CONCURRENCY || 2) && S.queue.length > 0) {
    let idx = S.queue.findIndex((x) => x.tabId === S.activeTabId);
    if (idx < 0) idx = 0;
    const item = S.queue.splice(idx, 1)[0];
    if (item.cancelled || isStale(item.tabId, item.mkey)) {
      item.resolve({ __cancelled: true });
      continue;
    }
    S.running += 1;
    Promise.resolve()
      .then(() => item.fn())
      .then(item.resolve, item.reject)
      .finally(() => {
        S.running = Math.max(0, S.running - 1);
        drainQueue();
      });
  }
}

function enqueueClassify(tabId, mkey, fn) {
  return new Promise((resolve, reject) => {
    S.queue.push({ tabId, mkey, fn, resolve, reject, cancelled: false });
    drainQueue();
  });
}

// Google/YouTube rewrite the address while a page loads, which used to start a second check of the same page;
// with the server's 2-checks-at-once limit the next page then hit "Slow down". Same tab + page = same request.
function classify(tabId, href, page, opts = {}) {
  const mkey = memKey(href);
  if (tabId != null) {
    S.tabLatestKey.set(tabId, mkey);
    cancelQueued(tabId, mkey);
  }
  const k = `${tabId}|${mkey}${opts.card ? "|card" : ""}`;
  if (!S.inflight.has(k)) S.inflight.set(k, classifyNow(tabId, href, page, opts).finally(() => S.inflight.delete(k)));
  return S.inflight.get(k);
}

async function classifyNow(tabId, href, page, { card = false, images = null } = {}) {
  const { domain, path } = L.cleanUrl(href);
  const key = domain + path, mkey = memKey(href);
  const minimal = S.config && S.config.agent_data_level === "minimal";
  const body = {
    schema_version: "2.1",
    request_id: crypto.randomUUID(),
    page: { ...page, domain, path: minimal ? "/" : path },
    ...(images ? { image_signals: images } : {}),
    context: {
      repeat_visit_count: await AegisVault.visitsBefore(key),
      sensitive_input: { card_like_field_filled: !!card },
      ...(minimal ? {} : { recent_categories: await recentCategories() }),
    },
  };
  let res;
  try {
    res = await enqueueClassify(tabId, mkey, async () => {
      let attempt = 0;
      while (true) {
        if (isStale(tabId, mkey)) return { __cancelled: true };
        try {
          return await api("POST", "/v1/classify", body, { timeoutMs: C.CLASSIFY_TIMEOUT_MS });
        } catch (e) {
          if (e.status !== 429) throw e;
          const d = (e.json && e.json.detail) || {};
          if (d.why === "day" || attempt >= 3) throw e;
          attempt += 1;
          const waitMs = Math.min(Math.max(Number(d.retry_after_s) || 2, 2), 8) * 1000;
          await new Promise((r) => setTimeout(r, waitMs));
        }
      }
    });
  } catch (e) {
    if (isStale(tabId, mkey)) return { action: "cancelled" };
    if (e.status === 429) {
      const d = (e.json && e.json.detail) || {};
      S.paused.set(tabId, href);
      await go(tabId, ui("rate-limited", { why: d.why || "busy", limit: Number(d.limit) || 0,
                                          wait: Math.min(Number(d.retry_after_s) || 10, 3600) }));
      return { action: "redirect" };
    }
    if (e.status === 401) { await go(tabId, ui("pairing")); return { action: "redirect" }; }
    await go(tabId, ui("cant-check"));
    return { action: "redirect" };
  }
  if ((res && res.__cancelled) || isStale(tabId, mkey)) return { action: "cancelled" };
  const category = (res.categories && res.categories[0]) || "none";
  S.tabs.set(tabId, { key: mkey, category, verdict: res.verdict, card });
  await logEvent({ label: res.label, category, verdict: res.verdict, count_only: !!res.count_only,
                   injection: !!res.injection_detected, source: "server" });
  if (res.cache && res.cache.ttl_s > 0) S.cache.set(mkey, { res, exp: Date.now() + res.cache.ttl_s * 1000 });
  // chat text is never stored (ADR-24): the vault keeps only the address for a chat page
  if (res.save_to_vault && res.vault_key) await AegisVault.save(key, res.vault_key, page.kind === "chat" ? "" : page.main_text, L.searchQuery(href) || "");
  try { await releaseIfFired(res); } catch (_) { /* the alert itself already reached the parent */ }
  if (res.verdict === "allow" && !wantsHelp(res)) { shield(tabId, "safe"); return { action: "open" }; }
  if (res.verdict === "allow") S.continueTo.set(tabId, { href, key: mkey });
  await go(tabId, screenFor(res));
  return { action: "redirect" };
}

// "Continue to the page" on a help screen in front of an allowed page.
async function helpContinue(tabId) {
  const c = S.continueTo.get(tabId);
  if (!c) return { ok: false };
  S.continueTo.delete(tabId);
  S.cache.set(c.key, { res: { verdict: "allow", label: "safe", categories: [], help_screen: { show: false } }, exp: Date.now() + 10 * 60e3 });
  await go(tabId, c.href);
  return { ok: true };
}

async function pageStart(tabId, href) {
  const { device_key } = await store.get("device_key");
  if (!device_key) { await go(tabId, ui("pairing")); return { cover: true }; }
  const { domain } = L.cleanUrl(href);
  const mkey = memKey(href);
  if (tabId != null) {
    S.tabLatestKey.set(tabId, mkey);
    cancelQueued(tabId, mkey);
  }
  if (allowlisted(domain)) { S.tabs.set(tabId, { key: mkey, category: "education", verdict: "allow" }); shield(tabId, "study"); return { cover: false }; }
  const hit = S.cache.get(mkey);
  if (hit && hit.exp > Date.now()) {
    const category = (hit.res.categories && hit.res.categories[0]) || "none";
    S.tabs.set(tabId, { key: mkey, category, verdict: hit.res.verdict });
    await logEvent({ label: hit.res.label, category, verdict: hit.res.verdict, count_only: !!hit.res.count_only, source: "cache" });
    if (hit.res.verdict === "allow") { shield(tabId, "safe"); return { cover: false }; }
    await go(tabId, screenFor(hit.res));
    return { cover: true };
  }
  // the check for this page is starting: an address rewrite while it runs is the same page, not a new one
  S.tabs.set(tabId, { key: mkey, category: "none", verdict: "checking" });
  shield(tabId, "checking");
  return { cover: true };
}

// Blocking lists before the request leaves (main_frame only, brief §4.4).
browser.webRequest.onBeforeRequest.addListener((d) => {
  let cleaned;
  try { cleaned = L.cleanUrl(d.url); } catch (_) { return {}; }
  if (!/^https?:/.test(d.url) || allowlisted(cleaned.domain)) return {};
  const cat = listBlock(cleaned.domain, new URL(d.url).pathname);
  if (!cat) return {};
  logEvent({ label: "unsafe", category: cat, verdict: "block", source: "list" });
  return { redirectUrl: ui("blocked", { reason: "list_block", links: "generic", cat }) };
}, { urls: ["http://*/*", "https://*/*"], types: ["main_frame"] }, ["blocking"]);

// Built-in ad blocker: third-party sub-requests to known ad domains are cancelled; only a daily count is kept.
browser.webRequest.onBeforeRequest.addListener((d) => {
  if (!S.lists.ads || !d.originUrl || !/^https?:/.test(d.url)) return {};
  let host, page;
  try { host = new URL(d.url).hostname; page = new URL(d.originUrl).hostname; } catch (_) { return {}; }
  if (!L.domainIn(host, S.lists.ads) || L.domainIn(page, S.lists.ads)) return {};
  const date = today();
  S.ads = S.ads && S.ads.date === date ? { date, n: S.ads.n + 1 } : { date, n: 1 };
  return { cancel: true };
}, { urls: ["http://*/*", "https://*/*"], types: ["script", "image", "sub_frame", "xmlhttprequest", "media", "ping", "beacon", "imageset", "object"] }, ["blocking"]);

// Single-page apps: re-check only when the cleaned path changes (ADR-23).
browser.webNavigation.onHistoryStateUpdated.addListener(async (d) => {
  if (d.frameId !== 0 || !/^https?:/.test(d.url)) return;
  const { domain } = L.cleanUrl(d.url);
  const mkey = memKey(d.url);
  const t = S.tabs.get(d.tabId);
  if ((t && t.key === mkey) || S.inflight.has(`${d.tabId}|${mkey}`) || allowlisted(domain)) return;
  const hit = S.cache.get(mkey);
  if (hit && hit.exp > Date.now() && hit.res.verdict === "allow") return;
  browser.tabs.sendMessage(d.tabId, { type: "recheck" }).catch(() => {});
});

browser.tabs.onActivated.addListener(({ tabId }) => { S.activeTabId = tabId; });
browser.tabs.query({ active: true, currentWindow: true }).then(([t]) => {
  if (t) S.activeTabId = t.id;
}).catch(() => {});

browser.tabs.onRemoved.addListener((id) => {
  S.tabs.delete(id);
  S.tabLatestKey.delete(id);
  cancelQueued(id);
  if (S.activeTabId === id) S.activeTabId = null;
});

// A tab's badge resets on navigation, so mark AEGIS's own screens once they have loaded.
browser.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status !== "complete" || !tab.url) return;
  const page = tab.url.startsWith(browser.runtime.getURL("ui/")) && tab.url.split("/ui/")[1].split(/[.?]/)[0];
  if (["blocked", "help", "cant-check", "rate-limited"].includes(page)) shield(tabId, "blocked");
}, { properties: ["status"] });

// view-source: and Reader view render a page with no content script (no check, no cover): load the real page instead.
browser.tabs.onUpdated.addListener((tabId, info) => {
  const real = info.url && L.unwrapViewer(info.url);
  if (real) browser.tabs.update(tabId, { url: real, loadReplace: true }).catch(() => {});  // replace: Back must not return to it
}, { properties: ["url"] });

// ---------------------------------------------------------------- screen time + daily report (brief §4.11)
async function tickMinute() {
  const state = await browser.idle.queryState(60);
  if (state !== "active") return;
  const [tab] = await browser.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab || !/^https?:/.test(tab.url || "")) return;
  const win = await browser.windows.get(tab.windowId);
  if (!win.focused) return;
  const t = S.tabs.get(tab.id);
  const kind = t ? L.kindOf(t.category, t.verdict) : "other";
  const date = today();
  const { screen = {} } = await store.get("screen");
  const day = screen[date] || { byHour: new Array(24).fill(0), byKind: {} };
  day.byHour[new Date().getHours()] += 1;
  day.byKind[kind] = (day.byKind[kind] || 0) + 1;
  screen[date] = day;
  for (const d of Object.keys(screen)) if (d < today(new Date(Date.now() - C.EVENT_DAYS * 86400e3))) delete screen[d];
  await store.set({ screen });
}

async function sendReport(date, final) {
  const { events = [], screen = {} } = await store.get(["events", "screen"]);
  const day = screen[date] || { byHour: new Array(24).fill(0), byKind: {} };
  const body = L.buildReport(date, TZ, events.filter((e) => e.date === date), day.byHour, day.byKind, final);
  const ack = await api("POST", "/v1/reports/daily", body);
  if (ack && ack.config_etag && S.config && ack.config_etag !== S.config.config_etag) await fetchConfig();
}

async function reportTick() {
  const { device_key, last_final } = await store.get(["device_key", "last_final"]);
  if (!device_key) return;
  const yesterday = today(new Date(Date.now() - 86400e3));
  try {
    if (last_final !== yesterday) {
      const { events = [] } = await store.get("events");
      if (events.some((e) => e.date === yesterday)) await sendReport(yesterday, true);
      await store.set({ last_final: yesterday });
    }
    await sendReport(today(), false);
  } catch (_) { /* next tick retries */ }
}

// Beta update check (no Firefox updater): the AEGIS server names the latest version and where to download it.
async function checkUpdate() {
  try {
    const v = await api("GET", "/v1/version", undefined, { auth: false });
    S.update = L.newerVersion(v.latest, browser.runtime.getManifest().version) ? { latest: v.latest, url: v.download_page } : null;
  } catch (_) { /* offline: keep the last answer */ }
}

browser.alarms.onAlarm.addListener((a) => {
  if (a.name === "update") checkUpdate();
  if (a.name === "minute") tickMinute().catch(() => {});
  if (a.name === "report") reportTick();
  if (a.name === "feeds") refreshFeeds();
  if (a.name === "vault") AegisVault.prune(C.VAULT_DAYS).catch(() => {});
});

// ---------------------------------------------------------------- "Ask AEGIS" (sidebar helper, POST /v1/ask)
// Errors come back as {error: "rate_limited" | "unavailable" | "offline" | "not_paired"} for the panel to show.
async function askAegis(msg) {
  let href = "";
  if (msg.with_page) {
    const [tab] = await browser.tabs.query({ active: true, currentWindow: true }).catch(() => []);
    href = (tab && tab.url) || "";
  }
  const body = L.askBody(msg.question, href);
  if (!body.question) return { error: "empty" };
  try {
    return await api("POST", "/v1/ask", body, { timeoutMs: 20000 });
  } catch (e) {
    if (e.status === 429) return { error: "rate_limited" };
    if (e.status === 401) return { error: "not_paired" };
    if (e.status === 503) return { error: "unavailable" };
    return { error: e.status ? "unavailable" : "offline" };
  }
}

// ---------------------------------------------------------------- messages (content script + Task 3 UI, brief §5)
browser.runtime.onMessage.addListener((msg, sender) => {
  const tabId = sender.tab && sender.tab.id;
  switch (msg && msg.type) {
    case "page.start": return pageStart(tabId, msg.href).catch(() => ({ cover: true }));
    case "images.scan": return AegisImages.scan(Array.isArray(msg.srcs) ? msg.srcs : [], 2000);
    case "page.check": return classify(tabId, msg.href, msg.page, { images: msg.images || null }).catch(async () => {
      await go(tabId, ui("cant-check"));
      return { action: "redirect" };
    });
    case "chat.update": return classify(tabId, msg.href, msg.page).catch(() => ({ action: "redirect" }));
    case "card.filled": {
      const t = S.tabs.get(tabId);
      if (t && t.card) return Promise.resolve({ ok: true });
      return classify(tabId, msg.href, msg.page, { card: true }).catch(() => ({ action: "redirect" }));
    }
    case "help.continue": return helpContinue(tabId);
    case "paused.retry": {
      const href = S.paused.get(tabId);
      S.paused.delete(tabId);
      return href ? go(tabId, href).then(() => ({ ok: true })) : Promise.resolve({ ok: false });
    }
    case "pair.start": return pairStart();
    case "pair.status": return pairStatus();
    case "ledger.get": return api("GET", "/v1/ledger");
    case "ledger.note": return api("POST", `/v1/ledger/${encodeURIComponent(msg.entry_id)}/note`, { text: String(msg.text || "").slice(0, 500) });
    case "config.get": return Promise.resolve(S.config);
    case "update.get": return Promise.resolve(S.update || null);
    case "ads.count": return Promise.resolve(S.ads && S.ads.date === today() ? S.ads.n : 0);
    case "health.get": return api("GET", "/v1/health", undefined, { auth: false });
    case "ask": return askAegis(msg);
    default: return undefined;
  }
});

// ---------------------------------------------------------------- Task 3 theme + toolbar shortcut
// Night Shield: deep teal frame, light toolbar and pill tabs, mint for "protected".
// toolbar_field_focus is the focused bar's background in Firefox's theme API, not its ring: keep it light.
const THEME_LIGHT = {
  frame: "#0b2f39",
  frame_inactive: "#103a45",
  tab_background_text: "#cfe3e6",
  tab_selected: "#f6f4ee",
  tab_text: "#0b2f39",
  tab_line: "#2dd4bf",
  tab_loading: "#2dd4bf",
  tab_background_separator: "#1d4a55",
  toolbar: "#f6f4ee",
  toolbar_text: "#18181b",
  toolbar_top_separator: "#f6f4ee",
  toolbar_bottom_separator: "#e4e0d6",
  toolbar_field: "#ffffff",
  toolbar_field_text: "#18181b",
  toolbar_field_border: "#dcd7ca",
  toolbar_field_focus: "#ffffff",
  toolbar_field_text_focus: "#18181b",
  toolbar_field_border_focus: "#0f4c5c",
  toolbar_field_highlight: "#cfe3e6",
  toolbar_field_highlight_text: "#0b2f39",
  button_background_hover: "#e9e5da",
  button_background_active: "#dcd7ca",
  popup: "#ffffff",
  popup_text: "#18181b",
  popup_border: "#e4e0d6",
  popup_highlight: "#e6f0f1",
  popup_highlight_text: "#0b2f39",
  sidebar: "#ffffff",
  sidebar_text: "#18181b",
  sidebar_border: "#e4e0d6",
  sidebar_highlight: "#0f4c5c",
  sidebar_highlight_text: "#ffffff",
  ntp_background: "#f6f4ee",
  ntp_text: "#18181b",
  icons: "#3f4a4f",
  icons_attention: "#0f4c5c",
};

const THEME_DARK = {
  frame: "#061a20",
  frame_inactive: "#0a242c",
  tab_background_text: "#9fb8bd",
  tab_selected: "#171f24",
  tab_text: "#eef0f5",
  tab_line: "#2dd4bf",
  tab_loading: "#2dd4bf",
  tab_background_separator: "#16343c",
  toolbar: "#171f24",
  toolbar_text: "#eef0f5",
  toolbar_top_separator: "#171f24",
  toolbar_bottom_separator: "#25313a",
  toolbar_field: "#1f2a31",
  toolbar_field_text: "#eef0f5",
  toolbar_field_border: "#2d3b45",
  toolbar_field_focus: "#1f2a31",
  toolbar_field_text_focus: "#eef0f5",
  toolbar_field_border_focus: "#2dd4bf",
  toolbar_field_highlight: "#1f4d4f",
  toolbar_field_highlight_text: "#eef0f5",
  button_background_hover: "#24313a",
  button_background_active: "#2d3b45",
  popup: "#1b252b",
  popup_text: "#eef0f5",
  popup_border: "#2d3b45",
  popup_highlight: "#24343a",
  popup_highlight_text: "#eef0f5",
  sidebar: "#171f24",
  sidebar_text: "#eef0f5",
  sidebar_border: "#25313a",
  sidebar_highlight: "#2dd4bf",
  sidebar_highlight_text: "#061a20",
  ntp_background: "#0f1519",
  ntp_text: "#eef0f5",
  icons: "#b4c3c8",
  icons_attention: "#2dd4bf",
};

const darkSchemeMq = typeof window !== "undefined" && window.matchMedia
  ? window.matchMedia("(prefers-color-scheme: dark)")
  : null;

function applyBrowserTheme() {
  if (!browser.theme || !browser.theme.update) return;
  const isDark = !!(darkSchemeMq && darkSchemeMq.matches);
  browser.theme.update({ colors: isDark ? THEME_DARK : THEME_LIGHT }).catch(() => {});
}

if (darkSchemeMq && darkSchemeMq.addEventListener) {
  darkSchemeMq.addEventListener("change", applyBrowserTheme);
}

if (browser.browserAction && browser.browserAction.onClicked) {
  browser.browserAction.onClicked.addListener(() => {
    if (browser.sidebarAction && browser.sidebarAction.toggle) {
      browser.sidebarAction.toggle().catch(() => {});
    } else if (browser.sidebarAction && browser.sidebarAction.open) {
      browser.sidebarAction.open().catch(() => {});
    }
  });
}

// ---------------------------------------------------------------- start
browser.runtime.onInstalled.addListener(async () => {
  applyBrowserTheme();
  const { device_key } = await store.get("device_key");
  if (!device_key) browser.tabs.create({ url: ui("pairing") });
});

(async () => {
  applyBrowserTheme();
  await loadLists();
  const { config } = await store.get("config");
  S.config = config || null;
  fetchConfig();
  refreshFeeds();
  checkUpdate();
  AegisImages.warm();  // load the image model once at start, not on the first page
  browser.alarms.create("minute", { periodInMinutes: 1 });
  browser.alarms.create("report", { delayInMinutes: 1, periodInMinutes: C.REPORT_EVERY_MIN });
  browser.alarms.create("feeds", { periodInMinutes: C.FEED_REFRESH_MIN });
  browser.alarms.create("vault", { periodInMinutes: 360 });
  browser.alarms.create("update", { delayInMinutes: 1, periodInMinutes: 360 });
})();
