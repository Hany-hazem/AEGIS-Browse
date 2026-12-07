# AEGIS extension (Task 4 middleware)

Firefox extension, Manifest V2 with a persistent background page (brief: [docs/brief_task4.md](../docs/brief_task4.md)).

| Folder | What | Owner |
|---|---|---|
| `background/` | the only part that talks to the network: pairing, lists, `/v1/classify`, verdict cache, vault, event log, daily report | Task 4 |
| `content/cover.js` | covers the page at `document_start`, extracts the text, card-field yes/no signal, single-page-app re-checks | Task 4 |
| `shared/lib.js` | pure helpers (URL cleaning, Luhn, report counting), also tested in Node | Task 4 |
| `ui/` | **placeholder** screens (blocked, help, can't-check, slow-down, pairing); texts copied from the server's help texts | Task 3 restyles |
| `lists/demo.json` | small demo block/study lists; URLhaus + OpenPhish feeds are fetched at run time | Task 4 |

**Run it:** Firefox → `about:debugging` → This Firefox → Load Temporary Add-on → `extension/manifest.json`. The pairing screen opens; the parent enters the code in the dashboard. The API address is `background/config.js` (`API_BASE`); a dev build can override it with `browser.storage.local.set({api_base: "http://127.0.0.1:8200"})` in the background console.

**Tests:**
- `node --test "extension/tests/*.test.js"`: URL cleaning, Luhn, word cutting, report counting.
- `cd agent && uv run python ../extension/tests/firefox_e2e.py --env-file render.env --family <demo family id>`: headless Firefox through geckodriver, real pairing, the demo pages served on localhost, against Render. 14/14 on 7 Dec 2026.

**What it does on every top-level page:** list check before the request leaves (allowlist and study list open, URLhaus/OpenPhish/demo category lists block) → cover → local verdict cache → extract → `POST /v1/classify` (15 s) → open, block screen, or help screen (an allowed page whose verdict asks for help shows the help screen first, with "Continue"). Errors and timeouts show the can't-check page; 429 shows the slow-down page. Severe pages go to the encrypted vault; a fired escalation releases that one entry.

**Privacy:** only domain + masked path ever leaves (no query, fragment or `location.href`); the event log and reports hold labels and counts only; the card signal is true/false; the vault is AES-GCM with a non-extractable key and is looked up by a hash of the address.

**Not done yet (brief cut list):** NSFWJS image blur (sends no image signals), the demo chat page (`kind: chat`, scenario 5), Readability (a small built-in extractor is used), tracker and permission counts (sent as 0), the ledger sidebar (the `ledger.get`/`ledger.note` messages exist for Task 3).
