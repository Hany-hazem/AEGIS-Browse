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
