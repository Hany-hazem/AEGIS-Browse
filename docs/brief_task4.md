# Task 4 brief: the middleware (built-in extension)

> **Who this is for:** the Task 4 teammate. You'll write a **Firefox extension** in JavaScript. If you've never written one, that's fine: section 8 is a day-1 path. Read [team.md](team.md) first, then this page.
>
> Markers: **`[DECIDED]`** agreed, ask before changing · **`[ASSUMPTION]`** a proposal, change it if you have a reason · **`[OPEN]`** yours to decide.

## 1. What you build, in one paragraph

The part of the browser that **sits between the teen and the web**. For every page the teen opens, your code decides in milliseconds whether it's **known** (on a block list, on the parent's allowlist, in a category list, or checked before). If it's unknown, you **cover the page** with "Checking this page...", **extract its text**, send it to the Agent API, and then open it or block it. You also **count** what happened (labels only, never URLs) into a daily report, keep an **encrypted vault** for severe pages, and blur nude images. Task 3 designs the screens; you decide when they show.

## 2. Where you fit

```mermaid
flowchart LR
  subgraph EXT["Built-in extension"]
    direction TB
    BG["background.js (T4)<br/>Sentinel · classify calls<br/>event log · reports · vault<br/>device key"]
    CS["content script (T4)<br/>cover · Readability text<br/>card-field signal · NSFWJS"]
    UIP["UI pages (T3)<br/>blocked · help · sidebar<br/>new tab · pairing"]
    CS <-- "runtime messages" --> BG
    UIP <-- "runtime messages" --> BG
  end
  BG -- "HTTPS + device key<br/>/v1/classify · /v1/reports/daily<br/>/v1/device/config · /v1/vault/release" --> API["Agent API (Task 1)"]
  FEEDS["URLhaus · OpenPhish<br/>UT1 lists · Egyptian list"] --> BG
```

**Boundary with Task 3 `[ASSUMPTION]`:** both of you work in `extension/`. You own `background/` and `content/`; Task 3 owns `ui/`. **Only the background talks to the network** and holds the device key. UI pages ask the background through messages (section 5).

## 3. The flow for every page

```mermaid
flowchart TD
  N([Teen opens a page]) --> CL["clean the URL<br/>domain + path, no query string or fragment"]
  CL --> AL{on the parent's<br/>allowlist?}
  AL -- yes --> OPEN[open · count as list hit]
  AL -- no --> BL{"on URLhaus / OpenPhish<br/>or parent's extra blocks?"}
  BL -- yes --> BLOCK["blocked page (T3)<br/>count by category"]
  BL -- no --> CAT{"in a category list?<br/>UT1 + Egyptian list"}
  CAT -- "adult / gambling / …" --> BLOCK
  CAT -- "study / known safe" --> OPEN
  CAT -- unknown --> CACHE{"local verdict cache<br/>(key from the server)"}
  CACHE -- hit --> APPLY
  CACHE -- miss --> COVER["cover the page:<br/>'Checking this page...' (T3 design)"]
  COVER --> EXTRACT["extract text with Readability<br/>title · meta · headings · main text ≤12k chars<br/>img alt · NSFWJS counts"]
  EXTRACT --> POST["POST /v1/classify<br/>timeout 15 s"]
  POST -- "200" --> APPLY{verdict}
  POST -- "timeout / 5xx / offline" --> CANT["'We can't check this page right now'<br/>fail closed"]
  POST -- "429" --> RL["'Slow down' screen<br/>(different from can't-check)"]
  APPLY -- allow --> UNCOVER[remove the cover]
  APPLY -- block --> BLOCK2["blocked page with links_key<br/>or help screen with text_key"]
  APPLY --> LOG["event log: label + time<br/>never the URL"]
  APPLY -- "save_to_vault" --> VAULT["vault: cleaned URL + ≤300-char snippet<br/>encrypted, 14 days"]
```

**Rules for when to call `/v1/classify` `[DECIDED]` (ADR-23):** only the top-level page (no iframes), only after redirects finish, and on single-page apps only when the cleaned path changes. The server allows 20 checks per minute per device.

## 4. What you build, piece by piece

| # | Piece | Details |
|---|---|---|
| 1 | **Pairing** | First run: `POST /v1/pair/start` → save `device_id` + `device_key` in `browser.storage.local`; Task 3's pairing screen shows the `code`; poll `GET /v1/pair/status` until `active` |
| 2 | **Device config** | `GET /v1/device/config` → age band, allowlist, extra blocks, `agent_data_level`, `config_etag`. Refetch when a report response returns a different `config_etag` |
| 3 | **URL cleaning** | Keep domain + path. Remove `?query` and `#fragment`. Mask long IDs and emails in the path (`/user/8f3a…` → `/user/[id]`). Never send `location.href` |
| 4 | **Sentinel lists** | Malicious: URLhaus (`https://urlhaus.abuse.ch/downloads/text_online/`) and the OpenPhish free feed (`https://openphish.com/feed.txt`). Categories: UT1 lists (`https://dsi.ut-capitole.fr/blacklists/`) + a hand-made Egyptian list (EKB, school platforms = study). Block in `webRequest.onBeforeRequest` for `main_frame` |
| 5 | **Cover + extraction** | Content script at `document_start` adds a full-screen cover and pauses media. After the DOM loads, run **Readability** (`@mozilla/readability`) on a clone of the document. Send title, meta description, headings, main text (≤12,000 chars), image alt text, `lang`, `text_total_chars` |
| 6 | **Classify call** | Exact request/response: [contracts.md § classify](contracts.md#post-v1classify) and the real examples `classify.request.json`, `classify.block.json`, `classify.fail_closed.json` in [`contracts/examples/`](../contracts/examples/). 15 s timeout → fail closed. Store verdicts under `cache.key` for `ttl_s` seconds; `ttl_s = 0` means don't store |
| 7 | **Card-field signal** | If the teen types into a card-number field (`autocomplete="cc-number"`, or 13–19 digits that pass a Luhn check) on a page, send `context.sensitive_input.card_like_field_filled: true`. **Only the true/false, never the digits** |
| 8 | **Web chat** `[DECIDED]` (ADR-24) | On the team's demo chat page: send incoming messages as `kind: "chat"`, with sender names replaced by `User A`, `User B`. Never store chat text |
| 9 | **Images** | **NSFWJS** (TensorFlow.js) on page images. Blur images classed Porn/Hentai (and Sexy above a threshold `[OPEN]`) with a "this was hidden" note. Send the class counts in `image_signals` |
| 10 | **Event log** | IndexedDB: `{time, label, category, verdict, kind: study/leisure/other}`. **No URL, no title.** Delete entries older than 7 days |
| 11 | **Daily report** | Every 10 minutes `final: false`, at day end `final: true` → `POST /v1/reports/daily`. Fields: [contracts.md § reports](contracts.md#post-v1reportsdaily); example `report.request.json`. Screen time per hour from the active tab + `browser.idle` |
| 12 | **Vault** | Only when a verdict says `save_to_vault`. Key = `vault_key`. Store cleaned URL + ≤300-char snippet, **encrypted** with WebCrypto AES-GCM (key generated once, non-extractable, kept in IndexedDB). Count repeat visits per entry → `context.repeat_visit_count`. Delete after 14 days |
| 13 | **Vault release** | When a classify response has `escalation.fired` with an `alert_id`: send **that one entry** to `POST /v1/vault/release`. Nothing else ever leaves the vault |
| 14 | **Permissions + trackers** | Camera/mic/location/notifications and tracking protection are set by Hany's `policies.json`. You only **count** denied permissions and blocked trackers for the report if Firefox exposes them `[OPEN]` |

## 5. Messages between the UI (T3) and the background (T4)

`[ASSUMPTION]` Agree these names with Task 3 on day 1 and keep this table up to date. UI pages call `browser.runtime.sendMessage({type, ...})`.

| `type` | Sent by | Background answers |
|---|---|---|
| `pair.start` | pairing screen | `{code, expires_at}` |
| `pair.status` | pairing screen | `{status: "pending" \| "active", family_name}` |
| `ledger.get` | sidebar | the `/v1/ledger` response |
| `ledger.note` `{entry_id, text}` | sidebar | `{ok}` |
| `config.get` | any UI page | device config + language |
| `health.get` | blocked / can't-check page | `/v1/health` response |

The background opens UI pages itself: `ui/blocked.html?reason=<reason_code>&links=<links_key>`, `ui/help.html?text=<text_key>`, `ui/cant-check.html`, `ui/rate-limited.html`. Put **keys** in the URL, never the blocked site's address.

## 6. Suggested setup `[ASSUMPTION]`

| Need | Pick |
|---|---|
| Extension format | **Manifest V2** with a persistent background page (still fully supported in Firefox, simplest for blocking `webRequest`). MV3 is fine too if you prefer |
| Run and reload during development | **`web-ext`** (`npm i -g web-ext`, then `web-ext run` in `extension/`) or `about:debugging` → "Load Temporary Add-on" |
| Libraries | `@mozilla/readability`, `nsfwjs` + `@tensorflow/tfjs`. Bundle them into the extension (no CDN at runtime) |
| Bundler | none at first (copy the library files), or **esbuild** later |
| API address | `http://127.0.0.1:8200` locally, the Render URL in the demo; keep it in one config constant |

Folder: `extension/` at the repo root, e.g. `extension/manifest.json`, `extension/background/`, `extension/content/`, `extension/lists/`, `extension/ui/` (Task 3).

## 7. Things that will bite you

- **The UT1 adult list has millions of domains.** Loading all of it into memory is slow. Start with the categories the demo needs and a few thousand entries; measure before loading more `[OPEN]`.
- **The page runs while it's covered.** The cover hides it but its scripts still run. That's acceptable for the hackathon; say it honestly. (Advanced: Firefox's `webRequest.filterResponseData` can hold the response back; only try it if everything else works.)
- **Pages that change without reloading** (YouTube, Gmail) fire `history.pushState`. Use `webNavigation.onHistoryStateUpdated` and re-check only if the cleaned path changed.
- **Arabic text:** don't cut a string in the middle of a word; send `lang` from `<html lang>`.
- **Fail closed means fail closed.** If anything throws while checking, show the can't-check page. Never "allow on error".

## 8. Day 1: get something running

1. **Install:** Git, Node.js LTS, Firefox, VS Code. Clone the repo, branch `git switch -c task4/extension`.
2. **Hello extension:** follow MDN's "Your first extension" tutorial, but in `extension/`. Load it with `web-ext run`.
3. **Block one site:** add `webRequest` + `webRequestBlocking` permissions and block `example.com` by redirecting to a local `blocked.html`.
4. **Extract text:** a content script that runs Readability and `console.log`s the title and the first 200 characters of the main text.
5. **Call the API:** start the API locally (Hany helps the first time; see [runbook.md](runbook.md)), copy `DEV_DEVICE_KEY` from `agent/.env`, and POST one page to `/v1/classify`. Look at `agent/mocks/fake_browser.py`: it does exactly what your background will do, in Python. Without the AI PC the answer is a fail-closed block, which is fine for wiring.
6. Commit, push your branch, open a draft PR so Hany can see progress.

## 9. Things to look up (search terms)

- MDN: "Your first WebExtension", "webRequest.onBeforeRequest blocking", "content_scripts run_at document_start", "runtime.sendMessage", "storage.local", "webNavigation.onHistoryStateUpdated", "idle.queryState"
- "@mozilla/readability parse example"
- "nsfwjs browser example", "tensorflow.js extension"
- "SubtleCrypto AES-GCM encrypt example", "store CryptoKey in IndexedDB"
- "Luhn algorithm JavaScript"
- "web-ext run Firefox"

## 10. Done when

- [ ] Pairing works end to end with the dashboard (Task 2)
- [ ] Phishing test URL is blocked instantly; the allowlist (Classroom) always opens, even with the AI PC off
- [ ] Unknown page: cover → classify → open or block in under ~3 s on the real stack
- [ ] AI PC off and fallback off → can't-check page; 429 → rate-limited page
- [ ] Scam demo: card field signal → vault entry → break-glass → that entry released (scenario 3)
- [ ] Demo chat page with `User A/B` masking (scenario 5)
- [ ] Daily report uploads every 10 minutes with correct counts; no URL anywhere in the event log, reports or console logs
- [ ] Nude test image blurred with a note

**Cut list if behind (in order):** NSFWJS (send zero counts, state the limit) → screen time by hour (send zeros) → full UT1 lists (keep a small demo list) → chat support (then scenario 5 is shown with the fake browser).

## 11. Open questions

- `[OPEN]` Which UT1 categories and how many entries to ship.
- `[OPEN]` NSFWJS thresholds for "Sexy".
- `[OPEN]` Can the extension read Firefox's tracker and permission-denied counts? If not, send 0 and tell Hany.
- `[OPEN]` Message names with Task 3 (section 5).
- `[ASSUMPTION]` Counting rules for the daily report must match the server's; agree a shared JSON example with Hany.
