import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { TRANSLATIONS, translate } from "../src/i18n/translations.js";
import { createClient, resetMockState } from "../src/api/client.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DASH_DIR = path.resolve(__dirname, "..");
const SRC_DIR = path.resolve(DASH_DIR, "src");

describe("translations", () => {
  it("keeps full key parity between English and Egyptian Arabic", () => {
    const enKeys = Object.keys(TRANSLATIONS.en).sort();
    const arKeys = Object.keys(TRANSLATIONS["ar-EG"]).sort();
    expect(arKeys).toEqual(enKeys);
  });

  it("interpolates variables cleanly", () => {
    expect(translate("en", "kpiUsual", { n: 540 })).toBe("Usual: 540 min");
    expect(translate("ar-EG", "kpiUsual", { n: 540 })).toBe("المعتاد: 540 دقيقة");
  });
});

describe("demo mock client", () => {
  it("loads fixtures, supports teen notes, and logs settings changes to the ledger", async () => {
    resetMockState();
    const client = createClient({ demo: true, lang: "en" });
    const devs = await client.listDevices();
    expect(devs.devices.length).toBe(1);
    const id = devs.devices[0].device_id;

    const digest = await client.getDigest(id, "week");
    expect(digest.language).toBe("en");
    expect(digest.areas.length).toBeGreaterThan(0);
    expect(digest.sentences.length).toBeGreaterThanOrEqual(3);

    const beforeLedger = await client.getLedger(id);
    const digestLedger = beforeLedger.entries.find((e) => e.kind === "digest");
    expect(digestLedger.teen_notes.length).toBeGreaterThan(0);

    const st = await client.getSettings(id);
    const res = await client.putSettings(id, { ...st, values_strictness: "stricter" });
    expect(res.ok).toBe(true);
    expect(res.changed).toContain("values_strictness");

    const afterLedger = await client.getLedger(id);
    expect(afterLedger.entries.length).toBe(beforeLedger.entries.length + 1);
    expect(afterLedger.entries[0].kind).toBe("settings_change");
  });

  it("serves Egyptian Arabic digest, alerts, and ledger entries when lang is ar-EG", async () => {
    resetMockState();
    const arClient = createClient({ demo: true, lang: "ar-EG" });
    const [{ device_id: id }] = (await arClient.listDevices()).devices;

    const digest = await arClient.getDigest(id, "week");
    expect(digest.language).toBe("ar-EG");
    expect(digest.sentences[0]).toContain("ملخص هادي");

    const alerts = await arClient.getAlerts(id);
    expect(alerts.alerts[0].summary).toContain("نصب");

    const ev = await arClient.getAlertEvidence(alerts.alerts[0].alert_id);
    expect(ev.status).toBe("released");
    expect(ev.snippet_untrusted_page_text).toBeTruthy();

    const ledger = await arClient.getLedger(id);
    const ledgerDigest = ledger.entries.find((e) => e.kind === "digest");
    expect(ledgerDigest.payload.sentences).toEqual(digest.sentences);
  });
});

describe("privacy and security rules (brief §8)", () => {
  function walk(dir) {
    const files = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) files.push(...walk(full));
      else if (/\.(js|jsx|css|html)$/.test(entry.name)) files.push(full);
    }
    return files;
  }

  it("never uses dangerouslySetInnerHTML, innerHTML, or localStorage", () => {
    for (const file of walk(SRC_DIR)) {
      if (!/\.(js|jsx)$/.test(file)) continue;
      const src = fs.readFileSync(file, "utf8");
      expect(src).not.toContain("dangerouslySetInnerHTML");
      expect(src).not.toContain("innerHTML");
      expect(src).not.toContain("localStorage");
    }
  });

  it("loads no third-party fonts, CDNs, or analytics scripts", () => {
    const checkFiles = [...walk(SRC_DIR), path.join(DASH_DIR, "index.html")];
    const forbidden = ["fonts.googleapis.com", "fonts.gstatic.com", "unpkg.com", "jsdelivr.net", "cdnjs.cloudflare.com", "googletagmanager"];
    for (const file of checkFiles) {
      const src = fs.readFileSync(file, "utf8");
      for (const domain of forbidden) {
        expect(src).not.toContain(domain);
      }
    }
  });
});
