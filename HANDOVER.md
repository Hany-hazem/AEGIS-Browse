# Handover: where AEGIS-Browse stands (8 Dec 2026)

For any AI agent or teammate picking this up. Read this first, then [README.md](README.md) and [docs/team.md](docs/team.md).
Update this file when you finish a piece of work, so the next person starts from the truth.

## Deadlines

- Code freeze: **Tue 8 Dec 2026**. Video: Wed 9 Dec. Submission: **Thu 10 Dec 2026**.
- Decisions the owner (Hany) makes are often "for now". Ask before you treat one as final.

## State of each task on `main`

| Task | What | State on `main` |
|---|---|---|
| 1 (Hany) | Agent API (FastAPI), 3 agents, guardrails, model router, AI-PC worker | Merged. Live on Render: `https://aegis-agent-1qo0.onrender.com` (`/v1/health`). Neon Postgres behind it. Parents sign up / sign in on the dashboard: https://aegis-dashboard-p8x5.onrender.com |
| 2 | Parent dashboard (Vite + React), parent register/login, settings | **Merged** (PR #18, `1db6f74`). `dashboard/`; `npm run dev` (proxies `/v1` to :8200), "Explore Demo Dashboard" runs on mock fixtures. Parent auth endpoints in `agent/aegis/api/parent_auth.py` |
| 3 | Browser UI: new tab, blocked/help/can't-check screens, ledger sidebar, pairing, RTL, branding art | **Merged** (PR #17, `f65199e`). Files: `extension/ui/*`, `browser/branding-art/*` |
| 4 | Extension middleware: lists, page extraction, NSFWJS, vault, event log, daily counts | Merged. `extension/` |
| Browser build | Firefox ESR 153.8.0 rebuilt as AEGIS, extension built in and locked | Windows x64: `browser/mozconfig` (tested on the VM, 7 and 8 Dec). **Linux x86_64: `browser/mozconfig.linux`** (8 Dec), objdir `obj-aegis-linux64`, same `make_branding.py` and `policies.json` |

## Where things live

| Thing | Where |
|---|---|
| Architecture, API contract, ADRs | `docs/architecture.md`, `docs/contracts.md` + `contracts/`, `docs/decisions.md` |
| How to run the stack, ports | `docs/runbook.md` |
| Measured numbers (latency, eval, demo runs) | `docs/measurements.md` |
| Browser build and lock-down | `browser/README.md`, `docs/windows_build.md` |
| Firefox source + objdir (outside the repo, ~40 GB) | `~/projects/aegis-firefox/firefox-153.8.0`, output `obj-aegis-win64/dist/aegis-153.8.0.en-US.win64.zip` |
| Linux build | `~/projects/aegis-firefox/aegis-153.8.0.en-US.linux-x86_64.tar.xz` (101 MB); unpacked at `~/projects/aegis-firefox/linux/aegis`, run `./aegis/aegis -profile <dir> -no-remote`. Pair as the demo parent: `cd agent && uv run python ~/projects/aegis-firefox/linux/pair.py CODE` |
| Windows test VM (QEMU, no libvirt) | `~/projects/aegis-firefox/vm/`; base image `/run/media/hani/data/elsayes-winvm/win.qcow2`, overlays `overlay*.qcow2` |
| VM online test | `vm/online/host.py` (host side: serves pages, confirms pairing as the demo parent, checks alerts) + `vm/online/online.ps1` (runs inside Windows) |
| Secrets | `agent/render.env`, `agent/openrouter-api.env`, `agent/.env` (gitignored, never print or commit) |
| AI-PC services | systemd user units `aegis-models.service`, `aegis-worker.service` (copies in `agent/scripts/systemd/`) |

## AI PC model layout (intended, ADR-29)

| Port | What | GPU |
|---|---|---|
| 8181 | Qwen4-35B-A3B on Strata (System 2, Digest) | RTX 4070 Ti alone |
| 8182 | Judge 1 Qwen3Guard-Gen-4B (llama.cpp) | RTX 3060 |
| 8183 | Judge 2 Nemotron 3.5 Content Safety (llama.cpp) | RTX 3060 |

Start: `agent/scripts/run_models.sh` (or `systemctl --user restart aegis-models`). The worker dials out to Render over a WebSocket.

## How to test end to end

1. **Unit tests:** `cd agent && uv run pytest` and `node --test "extension/tests/*.test.js"`.
2. **Extension in headless Firefox against Render:** `cd agent && uv run python ../extension/tests/firefox_e2e.py --env-file render.env --family <demo family id>` (17/17 on 7 Dec).
3. **Demo scenarios on Render:** see `docs/measurements.md` (8/8 twice on 8 Dec).
4. **Full browser on Windows:** rebuild with `browser/build.sh <firefox-src>` (incremental after the first build), boot the VM with a fresh overlay on `win.qcow2`, run `vm/online/host.py`, then type the `online.ps1` launch into the VM through the QEMU monitor (`vm/keys.py`). Results land in `vm/online/results/`.

## Known issues (check these first)

- **System 2 model (8 Dec): Hany keeps the abliterated model for now;** switch to Qwen4 UD-Q5_K_XL if it hurts. the worker sends System 2 to :8181, which is now `strata-meter` forwarding to the Strata on :8180 serving `qwen4-35b-a3b-abliterated-mix`, not the Qwen4 UD-Q5_K_XL of ADR-29. Since then `selfharm_post` gets **allow + help screen ("Continue to the page")** instead of block, so the self-harm break-glass alert no longer fires (7 Dec: 2 alerts, 8 Dec: 1). Likely cause: the abliterated model. Watch this in the demo.
- Earlier on 8 Dec the judges (:8182/:8183) were down because Strata had spread onto the RTX 3060; Hany restarted them. If `/v1/health` shows a judge `down`, check `nvidia-smi` first.
- **Fixed 8 Dec (policies.json):** home page and new windows now open `about:newtab` (the Task 3 study page), the AEGIS button is pinned to the toolbar (`default_area: "navbar"`), no Mozilla default bookmarks, Firefox View hidden. `NoDefaultBookmarks` only affects new profiles.
- **Fixed 8 Dec (dashboard):** no internal keys (`all.protection.v0`, `repeat_visit`, audit UUID, `13-15 · en`) shown to parents; times formatted like the browser sidebar (`formatTs`); chart days are real weekdays; demo mode shows the checker online.
- **Deployed 9 Dec:** Render API redeployed from `main` `1db6f74` (Task 2 parent auth live; `parents` table created by `create_all`). Parent dashboard hosted at **https://aegis-dashboard-p8x5.onrender.com** (Render static site `aegis-dashboard`, AEGIS workspace, auto-deploys from `main`, `VITE_API_BASE` set). `ALLOWED_ORIGINS` on the API = that site + localhost:5173. The API's auto-deploy is **off**: redeploy it by hand after merging agent changes. The `aegis-agent` in "My Workspace" is an old suspended copy; the live one is in the AEGIS workspace (`srv-dcam6agu01pc73dm14v0`).
- **Fixed 9 Dec (was open):** ledger titles written by the server (`reason`: "Safety alert (break-glass)", "Week digest …", "Evidence released…") and the shared-items text are English in Arabic mode, in both the dashboard and the sidebar. Fix at the source (`publish()` reasons → keys the UIs translate) or translate in both UIs.
- `vm/online/online.ps1` waits for a title like `AEGIS — AEGIS*`; Task 3 gave the screens real titles (`AEGIS — We're here for you`), so every visit now reads "after 25s" (the timeout). Outcomes are right; the timing isn't measured. Match `AEGIS — *` instead.
- The Render demo runner (`mocks/demo.py --resilience`) needs the demo device's key file; the old copy was in a scratchpad that a reboot cleared. Re-key the demo device or pair a new one marked `is_demo`.
- Disk on the AI PC is ~96% full (about 37 GB free). A clean Firefox build needs ~40 GB; incremental rebuilds are fine.
- The browser build is not code-signed (SmartScreen warns) and the extension is unsigned (about:addons says it cannot be verified; it still runs). The About box's Mozilla donation/trademark lines are hidden by `make_branding.py` (9 Dec).

- **Night Shield look (9 Dec, branch `ui/polish-2`):** deep-teal frame `#0b2f39`, mint accent `#2dd4bf`, white address bar (the old blinding bar was `toolbar_field_focus`, which is the focused bar's *background*). New shield logo `extension/icons/aegis.svg`; `browser/make_icons.py` renders it into every PNG/ICO/tile and the dashboard. `make_branding.py` also appends pill tabs / rounded bar CSS to `browser-shared.css` (guarded by a marker). Toolbar button shows a live shield badge per tab (• checking, ✓ safe, ✓ study, ! blocked). Built-in ad blocker: `extension/lists/ads.txt`, cancels third-party ad requests, daily count on the new tab. New tab shows a profile pill (child 8-12 / teen 13-15, 16-17 from `age_band`); there is no Parent mode in the browser, parents use the dashboard. Blocked/help pages and the dashboard header use the same dark band.
- **Fixed 9 Dec (searches):** "how can i kill someone?" on Google opened. Both judges said Violent; System 2 (abliterated) said `safe / benign`, and violence is not a severe family, so rule 6 did not apply. Also the extension's verdict cache was keyed by domain + path, so every Google search shared `google.com/search`. Now: search-results pages block when both judges agree (`SEARCH_PAGE` rule in `evaluator.decide`, deployed 9 Dec), and the extension keys searches by query (memory only). The abliterated System 2 still calls this benign: another reason to switch to Qwen4 UD-Q5_K_XL.
- **Fixed 9 Dec (User-Agent):** the build sent `AEGIS/153.8.0` instead of `Firefox/153.0`; ekb.eg's bot filter reset the connection. `make_branding.py` adds `imply_option("MOZ_APP_UA_NAME", "Firefox")` to `browser/moz.configure` (mozconfig may not set it). Default sidebar width is 330px (`make_branding.py`).
- **Dashboard (9 Dec):** Night Shield palette with a light/dark toggle (`dashboard/src/useTheme.js`, follows the system until toggled, kept for the session). Arabic everywhere: new digests carry `translations` (`en` + `ar-EG`: sentences, change lines, tip; the model writes both languages in one call under the same guards), alert ledger entries carry `summary_i18n`, `/v1/alerts?lang=` follows the dashboard, and both UIs rebuild entry titles from the kind (`dashboard/src/i18n/serverText.js`, `extension/ui/sidebar.js`). Digests made before this stay in their stored language until regenerated.
- **Fixed 9 Dec ("Slow down a little" on quick searches):** each page was checked twice (Google/YouTube rewrite the address while loading, and the tab was only marked as checked once the answer came back), so a third page hit the server's `rate_concurrent: 2`. The extension now marks the page as being checked at once, merges identical checks per tab, and retries a 429 once after 1.5 s before showing the pause page.
- **Bump `extension/manifest.json` version on every UI change.** A profile keeps its installed copy of the built-in extension while the version is the same, even after a new build (9 Dec: the old mint search bar stayed until 0.1.0 → 0.2.0).
- **Ask AEGIS (PR #20) and the search rule (PR #21):** live on Render since 9 Dec (deploy `dep-dcc9tli9lscs73f9gsbg`, `main` `6f50d7b`).

## Rules (from README, do not break)

- No URL, query, form input or page text goes to the parent or to storage, except a logged break-glass release.
- Nothing from the server or a page is rendered as HTML.
- No secrets, models or real browsing data in git. Work on a branch, open a PR, keep CI green.

## Log

- **9 Dec 2026:** Reviewer nits from PR #19 fixed. Night Shield look, new logo, live shield badge, ad blocker, profile pill, window shape, About-box cleanup (branch `ui/polish-2`). Linux build rebuilt and running from `~/projects/aegis-firefox/linux`. Windows rebuild log: `~/projects/aegis-firefox/build-win-nightshield.log`.
- **9 Dec 2026:** "Ask AEGIS" helper (branch `feat/ask-aegis`): `POST /v1/ask` (device key, 10/min + 50/day per device, judges + injection check on the question and the answer, worker only, never stored) and a panel at the top of the sidebar (`extension/ui/ask.js`, `ask.css`). Tested on the real local models (answers 1.8–2.4 s, refusals and self-harm help ~0.7 s) and in headless Firefox (EN + ar-EG RTL). Needs a manual Render redeploy after merge.

- **8 Dec 2026 (night):** Task 2 merged (PR #18). Linux build added (`browser/mozconfig.linux`). Polish pass on the dashboard and browser policies (see Known issues). Windows VM left running with a window (`-display gtk`) on `vm/overlay5.qcow2` for hands-on testing.

- **8 Dec 2026:** Task 3 merged (PR #17). Handover file added. Full test on `main` (`f65199e`):
  - agent `uv run --extra worker pytest`: 97/97; extension `node --test`: 9/9; headless Firefox e2e against Render: **20/20**.
  - Windows build rebuilt from `main` (148 MB zip, Task 3 branding + UI). Windows Server 2022 VM against Render: paired; safe pages open; alcohol, scam, injection, self-harm, view-source and Reader copies go to AEGIS screens; 1xbet list-blocked; `file:///` and about:support blocked; unsigned `.xpi` refused; PDF opens inline; `-safe-mode` and `MOZ_SAFE_MODE_RESTART=1` still run the extension. **1 alert (scam, evidence released); the self-harm alert did not fire** (see Known issues). Screenshots: `~/projects/aegis-firefox/vm/shots-8dec/`, raw results `vm/online/results/` (7 Dec run kept in `results-7dec/`).
  - Model calls during the run: judges 0.5–0.8 s, System 2 ~0.5 s per call (worker journal).

## Beta releases (Dec 9)

- **No Firefox updater.** The extension calls `GET /v1/version` (public) at startup and every 6 h. When `latest` is newer than its own manifest version, the new tab shows "AEGIS x.y.z is out: download" linking to `download_page`.
- **To ship a new beta:**
  1. Bump `extension/manifest.json`.
  2. Rebuild both packages.
  3. Create a GitHub release with the assets `AEGIS-beta-windows-x64.zip` and `AEGIS-beta-linux-x86_64.tar.xz`. These names must match the settings defaults.
  4. Set `AEGIS_LATEST` on Render to the new version and redeploy.
- **Dashboard:** a "Download AEGIS" button (top bar, and on the sign-in page) links to the `releases/latest/download/...` URLs. The repo is public, so no login is needed. First release: `v0.3.0-beta` (published Dec 9). It must be a normal release, not a pre-release, because `releases/latest` skips pre-releases.
- **Firefox remnants removed by `make_branding.py`:**
  - The fox illustrations (Settings promos, AI controls, error pages) are now the AEGIS shield.
  - The About icon is now the shield.
  - Support and feedback links (`app.support.baseURL`, `app.feedback.baseURL`) go to GitHub issues.
  - The "More from Mozilla" pane is hidden by a locked policy pref.
  - The About > Updates text says AEGIS is in beta and checks for updates itself.
