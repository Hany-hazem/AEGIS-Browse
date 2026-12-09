// Encrypted vault for severe pages (brief Task 4 §4.12-13). Entry = cleaned URL + <=300-char snippet, AES-GCM with a
// non-extractable key kept in IndexedDB. Looked up by SHA-256(cleaned URL) so the plain address is never an index.
// Only the one entry named by an escalation ever leaves (vault release); entries expire after VAULT_DAYS.
const AegisVault = (() => {
  "use strict";
  const DB = "aegis-vault";
  let dbp = null;

  function db() {
    if (!dbp) {
      dbp = new Promise((resolve, reject) => {
        const r = indexedDB.open(DB, 1);
        r.onupgradeneeded = () => {
          r.result.createObjectStore("keys");
          r.result.createObjectStore("entries", { keyPath: "urlhash" });
        };
        r.onsuccess = () => resolve(r.result);
        r.onerror = () => reject(r.error);
      });
    }
    return dbp;
  }

  async function tx(store, mode, fn) {
    const d = await db();
    return new Promise((resolve, reject) => {
      const t = d.transaction(store, mode);
      const req = fn(t.objectStore(store));
      t.oncomplete = () => resolve(req && req.result);
      t.onerror = () => reject(t.error);
    });
  }

  async function key() {
    let k = await tx("keys", "readonly", (s) => s.get("aes"));
    if (!k) {
      k = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
      await tx("keys", "readwrite", (s) => s.put(k, "aes"));
    }
    return k;
  }

  async function sha(text) {
    const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
  }

  async function save(cleanedUrl, vaultKey, snippet, query = "") {
    const urlhash = await sha(cleanedUrl);
    const old = await tx("entries", "readonly", (s) => s.get(urlhash));
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const plain = new TextEncoder().encode(JSON.stringify({ url: cleanedUrl, snippet: String(snippet || "").slice(0, 300), query: String(query || "").slice(0, 200) }));
    const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await key(), plain);
    await tx("entries", "readwrite", (s) => s.put({
      urlhash, vault_key: vaultKey, iv, data, created: old ? old.created : Date.now(), visits: (old ? old.visits : 0) + 1,
    }));
  }

  // How many times this cleaned URL was saved before (-> context.repeat_visit_count).
  async function visitsBefore(cleanedUrl) {
    const h = await sha(cleanedUrl);
    const row = await tx("entries", "readonly", (s) => s.get(h));
    return row ? row.visits : 0;
  }

  async function findByVaultKey(vaultKey) {
    const all = await tx("entries", "readonly", (s) => s.getAll());
    return (all || []).find((e) => e.vault_key === vaultKey) || null;
  }

  async function open(vaultKey) {
    const row = await findByVaultKey(vaultKey);
    if (!row) return null;
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: row.iv }, await key(), row.data);
    return JSON.parse(new TextDecoder().decode(plain));
  }

  async function prune(days) {
    const cutoff = Date.now() - days * 86400e3;
    const all = (await tx("entries", "readonly", (s) => s.getAll())) || [];
    for (const e of all) if (e.created < cutoff) await tx("entries", "readwrite", (s) => s.delete(e.urlhash));
  }

  return { sha, save, open, prune, visitsBefore };
})();
