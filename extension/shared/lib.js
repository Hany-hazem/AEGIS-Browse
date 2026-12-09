// Pure helpers shared by the background, the content script and the Node tests (no browser APIs here).
(function (root) {
  "use strict";

  const EMAIL = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i;
  const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  // One path segment -> "[email]" / "[id]" when it looks personal or like an identifier (brief Task 4 §4.3).
  function maskSegment(seg) {
    let s;
    try { s = decodeURIComponent(seg); } catch (_) { s = seg; }
    if (EMAIL.test(s)) return "[email]";
    if (UUID.test(s) || /^[0-9a-f]{12,}$/i.test(s) || /^\d{6,}$/.test(s)) return "[id]";
    if (s.length >= 20 && /\d/.test(s) && /^[A-Za-z0-9_\-]+$/.test(s)) return "[id]";
    return seg;
  }

  // Full URL -> {domain, path}: no query string, no fragment, no user info, masked IDs. Never send location.href.
  function cleanUrl(href) {
    const u = new URL(href);
    const domain = u.hostname.toLowerCase().replace(/^www\./, "");
    const path = u.pathname.split("/").map(maskSegment).join("/").slice(0, 2048) || "/";
    return { domain, path };
  }

  // Search-results pages: the query is what the teen asked, so each search is its own page (in memory only, never stored).
  const SEARCH = [[/(^|\.)google\.[a-z.]+$/, /^\/search$/, "q"], [/(^|\.)bing\.com$/, /^\/search$/, "q"],
                  [/(^|\.)duckduckgo\.com$/, /^\/$/, "q"], [/^search\.yahoo\.com$/, /^\/search/, "p"],
                  [/(^|\.)youtube\.com$/, /^\/results$/, "search_query"], [/^search\.brave\.com$/, /^\/search$/, "q"],
                  [/(^|\.)yandex\.[a-z.]+$/, /^\/search\/?$/, "text"]];
  function searchQuery(href) {
    let u;
    try { u = new URL(href); } catch (_) { return ""; }
    const host = u.hostname.toLowerCase();
    const hit = SEARCH.find(([h, p]) => h.test(host) && p.test(u.pathname));
    return hit ? (u.searchParams.get(hit[2]) || "").trim().replace(/\s+/g, " ").toLowerCase().slice(0, 500) : "";
  }

  // "0.3.1" > "0.3.0"; anything after a dash ("-beta") is ignored
  function newerVersion(latest, current) {
    const n = (v) => String(v || "").split("-")[0].split(".").map((x) => parseInt(x, 10) || 0);
    const a = n(latest), b = n(current);
    for (let i = 0; i < Math.max(a.length, b.length); i++) {
      if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0);
    }
    return false;
  }

  // example.com matches example.com and any subdomain of it.
  function domainIn(domain, set) {
    const parts = domain.split(".");
    for (let i = 0; i < parts.length - 1; i++) {
      if (set.has(parts.slice(i).join("."))) return true;
    }
    return false;
  }

  function luhnOk(digits) {
    let sum = 0;
    for (let i = 0; i < digits.length; i++) {
      let d = digits.charCodeAt(digits.length - 1 - i) - 48;
      if (i % 2 === 1) { d *= 2; if (d > 9) d -= 9; }
      sum += d;
    }
    return digits.length > 0 && sum % 10 === 0;
  }

  // Card-like value: 13-19 digits (spaces/dashes allowed) that pass Luhn. Returns only true/false.
  function looksLikeCard(value) {
    const digits = String(value || "").replace(/[\s-]/g, "");
    return /^\d{13,19}$/.test(digits) && luhnOk(digits);
  }

  // Cut at a word boundary at or before max chars (Arabic text included).
  function cutWords(text, max) {
    if (text.length <= max) return text;
    const cut = text.slice(0, max);
    const sp = cut.lastIndexOf(" ");
    return sp > 0 ? cut.slice(0, sp) : cut;
  }

  const COUNT_ONLY = new Set(["news_politics", "piracy"]);
  const STUDY = new Set(["education", "health"]);

  function kindOf(category, verdict) {
    if (STUDY.has(category)) return "study";
    return verdict === "allow" ? "leisure" : "other";
  }

  // Event log entries of one day -> the daily report body (contracts/examples/report.request.json).
  // events: [{t, label, category, verdict, count_only, injection, source}]  (never a URL or a title)
  function buildReport(date, tz, events, screenByHour, minutesByKind, final) {
    const verdicts = {}, blocks = {}, countsOnly = {};
    let checked = 0, injections = 0;
    for (const e of events) {
      if (e.source === "server") checked++;
      verdicts[e.verdict] = (verdicts[e.verdict] || 0) + 1;
      if (e.verdict === "block" && e.category) blocks[e.category] = (blocks[e.category] || 0) + 1;
      if (e.count_only && COUNT_ONLY.has(e.category)) countsOnly[e.category] = (countsOnly[e.category] || 0) + 1;
      if (e.injection) injections++;
    }
    return {
      schema_version: "2.1", date, tz, final: !!final,
      screen_time_min_by_hour: screenByHour.slice(0, 24).map((m) => Math.round(m)),
      minutes_by_kind: minutesByKind, pages_checked: checked, verdicts,
      blocks_by_category: blocks, counts_only: countsOnly, injection_attempts: injections, trackers_blocked: 0,
    };
  }

  // Web chat (ADR-24): [{sender, text}] -> "User A: ..." lines. Sender names are replaced everywhere, also when a
  // message mentions them; the server re-masks @handles, emails and phones. Returns only the masked text.
  function maskChat(messages, maxMessages) {
    const alias = new Map();
    for (const m of messages) {
      const s = String(m.sender || "").trim();
      if (s && !alias.has(s)) alias.set(s, "User " + String.fromCharCode(65 + (alias.size % 26)));
    }
    const names = [...alias.keys()].sort((a, b) => b.length - a.length);  // longest first: "Omar_99" before "Omar"
    const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const re = names.length ? new RegExp(names.map(esc).join("|"), "gi") : null;
    const byLower = new Map(names.map((n) => [n.toLowerCase(), alias.get(n)]));
    return messages.slice(-(maxMessages || 30)).map((m) => {
      const who = alias.get(String(m.sender || "").trim()) || "User ?";
      const text = re ? String(m.text || "").replace(re, (x) => byLower.get(x.toLowerCase()) || x) : String(m.text || "");
      return `${who}: ${text.replace(/\s+/g, " ").trim()}`;
    }).join("\n");
  }

  // view-source: and about:reader show a page without our content script; returns the real http(s) page to load instead.
  function unwrapViewer(url) {
    let u = String(url || "");
    for (let i = 0; i < 5; i++) {
      if (u.startsWith("view-source:")) { u = u.slice("view-source:".length); continue; }
      if (u.startsWith("about:reader?")) { u = new URLSearchParams(u.slice("about:reader?".length)).get("url") || ""; continue; }
      break;
    }
    return u !== String(url || "") && /^https?:/i.test(u) ? u : null;
  }

  // URLhaus/OpenPhish lines -> {hosts, urls} (ADR-35). A bare host or an IP blocks the whole host; a URL with a path
  // blocks only that "host/path", so one payload on a shared host (github.com) does not block every page there.
  function feedEntries(text) {
    const hosts = [], urls = [];
    for (const line of String(text || "").split("\n")) {
      const t = line.trim();
      if (!t || t.startsWith("#")) continue;
      let u;
      try { u = new URL(t); } catch (_) { continue; }
      const host = u.hostname.toLowerCase().replace(/^www\./, "");
      const ip = /^[\d.]+$/.test(host) || host.startsWith("[");
      if (ip || u.pathname === "/" || u.pathname === "") hosts.push(host);
      else urls.push(host + u.pathname);
    }
    return { hosts, urls };
  }

  // Bloom filter lookup for the big UT1 adult list; must match tools/build_ut1.py (32-bit FNV-1a, double hashing).
  function fnv(s, seed) {
    let h = seed >>> 0;
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619) >>> 0;
    return h;
  }
  function bloomHas(bits, m, k, s) {
    if (/[^\x00-\x7f]/.test(s)) return false;  // the list is ASCII (punycode) only
    const h1 = fnv(s, 2166136261), h2 = (fnv(s, 0x5bd1e995) | 1) >>> 0;
    for (let i = 0; i < k; i++) {
      const x = ((h1 + Math.imul(i, h2)) >>> 0) % m;
      if (!(bits[x >>> 3] & (1 << (x & 7)))) return false;
    }
    return true;
  }

  // "Ask AEGIS" request body: question trimmed and capped; the page only as domain + cleaned path, and only for web pages.
  function askBody(question, href) {
    const body = { schema_version: "2.1", question: String(question || "").trim().slice(0, 500) };
    if (href && /^https?:/i.test(href)) {
      try { body.page = cleanUrl(href); } catch (_) { /* not a URL: ask without the page */ }
    }
    return body;
  }

  const api = { bloomHas, feedEntries, unwrapViewer, maskChat, cleanUrl, searchQuery, newerVersion, maskSegment, domainIn, luhnOk, looksLikeCard, cutWords, kindOf, buildReport, askBody };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.AegisLib = api;
})(typeof self !== "undefined" ? self : this);
