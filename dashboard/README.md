# AEGIS-Browse Parent Dashboard (Task 2)

Static Vite + React parent dashboard and parent account endpoints for AEGIS-Browse ([`docs/brief_task2.md`](../docs/brief_task2.md)).

## Features

- **Account registration & login** (`POST /v1/auth/register`, `POST /v1/auth/login` in `agent/aegis/api/parent_auth.py` with scrypt password hashing, 5/min per-email login throttling, and HS256 `family_id` parent JWTs), plus direct dev JWT sign-in (`mint_parent_jwt`).
- **First-login onboarding:** English / Egyptian Arabic (`ar-EG` with full `dir="rtl"`) picker, Law 151/2020 parental consent, and 8-character browser pairing (`POST /v1/pair/confirm`).
- **Calm digest home:** Green / yellow / red status per area (no scores), 3–4 summary sentences, cited UNICEF/WHO/AAP parenting tip, AI decision transparency panel, and escalation hand-off banner.
- **Activity & protection stats:** Chart.js daily screen-time bar chart, study vs. leisure doughnut chart, and protection counts compared against the teen's own baseline (`GET /v1/stats`).
- **Shared "What My Parent Sees" ledger:** Word-for-word parity with the teen's browser sidebar (`GET /v1/parent/ledger`), including `pending_send` vs. `sent` badges and `<bdi>` teen notes.
- **Break-glass alerts & audited evidence:** Severe safety alerts (`GET /v1/alerts`) and explicit *"Page text (untrusted)"* evidence reveal (`GET /v1/alerts/{id}/evidence`), rendered strictly as plain text.
- **Settings:** 1:1 editor for `PUT /v1/settings/{device_id}` (`age_band`, `language`, `digest_periods`, `allowlist_domains`, `values_strictness`, `extra_blocked_categories`, `manual_unlock`, `agent_data_level`).
- **Privacy & security:** Zero third-party trackers or CDN fonts (IBM Plex Sans & IBM Plex Sans Arabic bundled locally in `public/fonts/`), JWT stored only in tab `sessionStorage`/memory, and zero `dangerouslySetInnerHTML` / `innerHTML`.

## Run locally

```bash
cd dashboard
npm install
npm run dev
```

In development, Vite (`http://localhost:5173`) proxies `/v1` to `http://127.0.0.1:8200` (the FastAPI Agent API). You can also click **Explore Demo Dashboard (Mock Data)** on the sign-in screen to preview every screen in English and Egyptian Arabic using the real contract fixtures in `src/mock/`.

## Build & test

```bash
cd dashboard
npm test
npm run build
```

## Deploy (Render Static Site / Cloudflare Pages)

- **Root directory:** `dashboard`
- **Build command:** `npm ci && npm run build`
- **Publish directory:** `dist`
- **Environment variable:** `VITE_API_BASE=https://aegis-agent-1qo0.onrender.com`
- Add the deployed static site origin to `ALLOWED_ORIGINS` on the Agent API service.
