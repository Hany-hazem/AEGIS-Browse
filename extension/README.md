# AEGIS extension (Task 4 middleware)

Firefox extension, Manifest V2 with a persistent background page (brief: [docs/brief_task4.md](../docs/brief_task4.md)).

| Folder | What | Owner |
|---|---|---|
| `background/` | the only part that talks to the network: pairing, lists, `/v1/classify`, verdict cache, vault, event log, daily report | Task 4 |
| `content/cover.js` | covers the page at `document_start`, extracts the text, card-field yes/no signal, single-page-app re-checks | Task 4 |
| `background/images.js` | NSFWJS (MobileNetV2) image check, run once in the background page | Task 4 |
| `vendor/` | TensorFlow.js 4.22.0 + NSFWJS 4.3.0, Readability 0.6.0, bundled (see `vendor/README.md` for the CSP patch) | Task 4 |
| `shared/lib.js` | pure helpers (URL cleaning, Luhn, report counting, chat name masking), also tested in Node | Task 4 |
| `ui/` | **placeholder** screens (blocked, help, can't-check, slow-down, pairing); texts copied from the server's help texts | Task 3 restyles |
| `lists/demo.json` | small demo block/study lists (study list = always open); URLhaus + OpenPhish feeds are fetched at run time | Task 4 |
| `lists/ut1/` | UT1 category lists (Université Toulouse Capitole, CC BY-SA 4.0): gambling 95K, dating 10.5K, drugs 614, phishing 246K domains as text; adult 4.6M domains as a 14 MB Bloom filter (1 in 100,000 false positives). Rebuild: `python3 extension/tools/build_ut1.py <unpacked UT1 folder>` (ADR-38) | Task 4 |

**Run it:** Firefox → `about:debugging` → This Firefox → Load Temporary Add-on → `extension/manifest.json`. The pairing screen opens; the parent enters the code in the dashboard. The API address is `background/config.js` (`API_BASE`); a dev build can override it with `browser.storage.local.set({api_base: "http://127.0.0.1:8200"})` in the background console.

**Tests:**
- `node --test "extension/tests/*.test.js"`: URL cleaning, Luhn, word cutting, report counting, chat masking, feed parsing, view-source/Reader unwrapping, the UT1 Bloom filter (same hash as the build script).
- `cd agent && uv run python ../extension/tests/firefox_e2e.py --env-file render.env --family <demo family id>`: headless Firefox through geckodriver, real pairing, the demo pages served on localhost, against Render, including images and the chat page. 17/17 on 7 Dec 2026.

**What it does on every top-level page:** list check before the request leaves (allowlist and study list open, URLhaus/OpenPhish, UT1 and demo category lists block; a feed entry with a path blocks only that address, a bare host or IP the whole host, ADR-35) → cover → local verdict cache → extract (Readability's main text when it finds enough, else the page's `article`/`main`/body text) → `POST /v1/classify` (15 s) → open, block screen, or help screen (an allowed page whose verdict asks for help shows the help screen first, with "Continue"). Errors and timeouts show the can't-check page; 429 shows the slow-down page. Severe pages go to the encrypted vault; a fired escalation releases that one entry.

**Images:** before the check, up to 12 of the largest images (≥ 80 px) are fetched in the background page without cookies and scored by NSFWJS within 2 s. Porn + Hentai ≥ 0.6 or Sexy ≥ 0.85 is blurred with a note; only counts per class go to the server (`image_signals`). Thresholds are the brief's open item. Images are also scored, blur only and with no page check, on allowlisted and cached-allow pages and for images added after the page opened (lazy loading, infinite scroll: one batch of up to 12 new images every 3 s at most) (ADR-36).

**Chat pages** (ADR-24): a page marked `data-aegis-chat` (messages `data-aegis-msg data-sender="..."`) sends only the last 30 messages, with every sender name replaced by User A/B/C, also inside the text. New messages are re-checked after 2.5 s of quiet, at least every 10 s while they keep coming, at most every 6 s. The vault keeps no chat text. Demo page: `demo/chat.html` (`python3 -m http.server -d demo 8765`).

**Privacy:** only domain + masked path ever leaves (no query, fragment or `location.href`); the event log and reports hold labels and counts only; the card signal is true/false; the vault is AES-GCM with a non-extractable key and is looked up by a hash of the address.

**Cuts and limits:** (1) the Egyptian study list is minimal (`ekb.eg`, `moe.gov.eg` plus Google Classroom/Meet, Khan Academy, Wikipedia, Zoom in `lists/demo.json`); (2) tracker and permission-denied counts are sent as 0 because Firefox does not expose them to extensions (brief Task 4 §11); tracking protection (strict) and the camera/mic/location/notification permissions are enforced by `browser/policies.json` instead (ADR-34); (3) the ledger sidebar UI belongs to Task 3; the `ledger.get`/`ledger.note` messages exist. Nothing from the brief's cut list (NSFWJS → screen time → full UT1 → chat) was cut: NSFWJS, screen time, full UT1 (ADR-38) and chat pages all ship.
