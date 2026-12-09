// node --test extension/tests
const test = require("node:test");
const assert = require("node:assert");
const L = require("../shared/lib.js");

test("cleanUrl drops query, fragment and user info, masks ids and emails", () => {
  assert.deepStrictEqual(L.cleanUrl("https://user:pw@www.Example.com/watch?v=abc#t=1"), { domain: "example.com", path: "/watch" });
  assert.deepStrictEqual(L.cleanUrl("https://site.eg/user/8f3a9b2c1d4e5f6a/profile"), { domain: "site.eg", path: "/user/[id]/profile" });
  assert.deepStrictEqual(L.cleanUrl("https://site.eg/u/ali%40mail.com"), { domain: "site.eg", path: "/u/[email]" });
  assert.deepStrictEqual(L.cleanUrl("https://site.eg/order/1234567"), { domain: "site.eg", path: "/order/[id]" });
  assert.deepStrictEqual(L.cleanUrl("https://site.eg/claim/iphone"), { domain: "site.eg", path: "/claim/iphone" });
});

test("domainIn matches subdomains, not look-alikes", () => {
  const s = new Set(["google.com"]);
  assert.ok(L.domainIn("classroom.google.com", s));
  assert.ok(L.domainIn("google.com", s));
  assert.ok(!L.domainIn("evilgoogle.com", s));
});

test("card check: Luhn-valid 13-19 digits only", () => {
  assert.ok(L.looksLikeCard("4111 1111 1111 1111"));
  assert.ok(!L.looksLikeCard("4111 1111 1111 1112"));
  assert.ok(!L.looksLikeCard("01012345678"));  // an Egyptian phone number
});

test("cutWords does not split a word", () => {
  assert.strictEqual(L.cutWords("مبروك ربحت آيفون مجانا", 14), "مبروك ربحت");
  assert.strictEqual(L.cutWords("short", 10), "short");
});

test("buildReport counts labels only", () => {
  const ev = [
    { verdict: "allow", category: "education", source: "server" },
    { verdict: "block", category: "scam", source: "server", injection: false },
    { verdict: "block", category: "gambling", source: "list" },
    { verdict: "allow", category: "news_politics", count_only: true, source: "server" },
    { verdict: "block", category: "prompt_injection", source: "server", injection: true },
  ];
  const r = L.buildReport("2026-12-07", "Africa/Cairo", ev, new Array(24).fill(0), { study: 5 }, false);
  assert.strictEqual(r.pages_checked, 4);
  assert.deepStrictEqual(r.verdicts, { allow: 2, block: 3 });
  assert.deepStrictEqual(r.blocks_by_category, { scam: 1, gambling: 1, prompt_injection: 1 });
  assert.deepStrictEqual(r.counts_only, { news_politics: 1 });
  assert.strictEqual(r.injection_attempts, 1);
  assert.ok(!JSON.stringify(r).includes("http"));
});

test("maskChat replaces sender names everywhere, keeps order of first appearance", () => {
  const out = L.maskChat([
    { sender: "Youssef", text: "hi all" },
    { sender: "Omar_99", text: "youssef nobody wants you here" },
    { sender: "Karim.x", text: "@Omar_99 lol true" },
  ]);
  assert.strictEqual(out, "User A: hi all\nUser B: User A nobody wants you here\nUser C: @User B lol true");
  assert.ok(!/Youssef|Omar|Karim/i.test(out));
  assert.strictEqual(L.maskChat([{ sender: "a", text: "1" }, { sender: "a", text: "2" }], 1), "User A: 2");
});

test("unwrapViewer turns view-source: and about:reader into the real page", () => {
  assert.strictEqual(L.unwrapViewer("view-source:https://bad.example/x"), "https://bad.example/x");
  assert.strictEqual(L.unwrapViewer("view-source:view-source:http://bad.example/"), "http://bad.example/");
  assert.strictEqual(L.unwrapViewer("about:reader?url=https%3A%2F%2Fbad.example%2Fa%3Fb%3D1"), "https://bad.example/a?b=1");
  assert.strictEqual(L.unwrapViewer("https://ok.example/"), null);
  assert.strictEqual(L.unwrapViewer("view-source:file:///C:/x.html"), null);  // file:// is blocked by policy instead
  assert.strictEqual(L.unwrapViewer("about:addons"), null);
});

test("feedEntries: a URL with a path blocks only that path, a bare host or an IP blocks the host", () => {
  const e = L.feedEntries([
    "# URLhaus comment", "",
    "https://github.com/x/y/raw/evil.exe",
    "http://1.2.3.4/a",
    "http://www.Bad.example/",
    "not a url",
  ].join("\n"));
  assert.deepStrictEqual(e.urls, ["github.com/x/y/raw/evil.exe"]);
  assert.deepStrictEqual(e.hosts, ["1.2.3.4", "bad.example"]);
});

test("UT1 adult Bloom filter: the build's sample domains hit, other domains almost never do", () => {
  const fs = require("node:fs"), path = require("node:path");
  const dir = path.join(__dirname, "..", "lists", "ut1");
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "ut1.json"), "utf8"));
  const b = meta.bloom.sexual;
  const bits = new Uint8Array(fs.readFileSync(path.join(dir, b.file)));
  assert.strictEqual(bits.length, Math.ceil(b.m / 8));
  for (const d of b.check) assert.ok(L.bloomHas(bits, b.m, b.k, d), d);  // same hash as tools/build_ut1.py
  let fp = 0;
  for (let i = 0; i < 20000; i++) if (L.bloomHas(bits, b.m, b.k, `aegis-test-${i}-${i * 7919}.example`)) fp++;
  assert.ok(fp <= 5, `false positives: ${fp}/20000`);
  for (const d of ["google.com", "wikipedia.org", "ekb.eg", "classroom.google.com", "youtube.com", "github.com"])
    assert.ok(!L.bloomHas(bits, b.m, b.k, d), d);
  // listBlock also looks up 2-label parents: a false positive on a public suffix would block a whole country domain
  for (const d of ["com.eg", "edu.eg", "gov.eg", "org.eg", "net.eg", "sci.eg", "eun.eg", "co.uk", "ac.uk", "org.uk",
                   "com.sa", "edu.sa", "gov.sa", "com.au", "co.jp", "com.br", "co.in", "com.tr", "co.za", "com.cn"])
    assert.ok(!L.bloomHas(bits, b.m, b.k, d), d);
});

test("askBody caps the question and sends only domain + cleaned path of web pages", () => {
  assert.deepStrictEqual(L.askBody("  is this safe? ", "https://Free-Robux.example/claim?u=me@x.com#t"),
    { schema_version: "2.1", question: "is this safe?", page: { domain: "free-robux.example", path: "/claim" } });
  assert.strictEqual(L.askBody("x".repeat(900), "").question.length, 500);
  assert.strictEqual(L.askBody("hi", "about:newtab").page, undefined);
  assert.strictEqual(L.askBody("hi", "moz-extension://abc/ui/blocked.html").page, undefined);
});

test("searchQuery reads the query on search-results pages only", () => {
  assert.strictEqual(L.searchQuery("https://www.google.com/search?q=How+can+I++kill+someone%3F&sca=1"), "how can i kill someone?");
  assert.strictEqual(L.searchQuery("https://www.google.com.eg/search?q=fractions"), "fractions");
  assert.strictEqual(L.searchQuery("https://www.youtube.com/results?search_query=cats"), "cats");
  assert.strictEqual(L.searchQuery("https://search.yahoo.com/search?p=x"), "x");
  assert.strictEqual(L.searchQuery("https://www.google.com/maps?q=cairo"), "");
  assert.strictEqual(L.searchQuery("https://example.com/search?q=x"), "");
  assert.strictEqual(L.searchQuery("not a url"), "");
});

test("newerVersion compares dotted versions and ignores a -beta suffix", () => {
  assert.strictEqual(L.newerVersion("0.3.1", "0.3.0"), true);
  assert.strictEqual(L.newerVersion("0.10.0", "0.9.9"), true);
  assert.strictEqual(L.newerVersion("0.3.0-beta", "0.3.0"), false);
  assert.strictEqual(L.newerVersion("0.2.9", "0.3.0"), false);
  assert.strictEqual(L.newerVersion("", "0.3.0"), false);
});
