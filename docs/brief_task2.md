# Task 2 brief: parent dashboard, login and settings

> **Who this is for:** the Task 2 teammate. You don't need AI or backend experience to start. Read [team.md](team.md) first (10 minutes), then this page. Ask Hany when something is unclear; don't guess an API field.
>
> Markers: **`[DECIDED]`** agreed, ask before changing · **`[ASSUMPTION]`** a proposal, change it if you have a reason · **`[OPEN]`** yours to decide.

## 1. What you build, in one paragraph

A **website for parents**. A parent creates an account, pairs it with their teen's AEGIS browser using a code, and then sees a **calm summary**: green/yellow/red per area, 3–4 sentences, one tip. They can read the same "What My Parent Sees" ledger the teen sees, open an **alert** in an emergency, and change **settings** (age band, language, allowlist, how strict, how much data the AI sees). The website never shows a list of sites the teen visited, because the system never collects one.

## 2. Where you fit

```mermaid
flowchart LR
  P(("Parent")) --> D
  subgraph T2["Task 2 (you)"]
    D["Dashboard website<br/>(static: HTML/JS)"]
    L["Login + accounts<br/>/v1/auth/*"]
  end
  D -- "email + password" --> L
  L -- "parent JWT" --> D
  D -- "Bearer JWT" --> API["Agent API (Task 1)<br/>stats · digest · ledger<br/>alerts · settings · pair"]
  L --> DB[("Neon Postgres")]
  API --> DB
  B["Teen's browser (Tasks 3+4)"] -- "shows a pairing code" --> P
```

**The split `[ASSUMPTION]`:** Task 1 already has every data endpoint and checks the parent's token. **You own:** the website, and the **login/register** endpoints that create accounts and hand out the token. The token format is fixed: an HS256 JWT with claim `family_id`, signed with `PARENT_JWT_SECRET`. A helper already exists: `mint_parent_jwt()` in [`agent/aegis/api/auth.py`](../agent/aegis/api/auth.py).

## 3. Screens

```mermaid
flowchart TD
  R[Register / Login] --> LANG{First login?}
  LANG -- yes --> PL[Pick language<br/>English / Egyptian Arabic] --> CON[Consent screen<br/>Law 151/2020]
  CON --> PAIR[Pair a device<br/>enter the code from the teen's browser]
  LANG -- no --> HOME
  PAIR --> HOME[Home: this week's digest<br/>traffic lights + sentences + tip]
  HOME --> ST[Stats<br/>charts, numbers only]
  HOME --> LED[Ledger<br/>same text the teen sees + teen notes]
  HOME --> AL[Alerts<br/>break-glass only]
  AL --> EV["Evidence<br/>'page text (untrusted)'"]
  HOME --> SET[Settings]
```

| Screen | Calls | Notes |
|---|---|---|
| Register / Login | `POST /v1/auth/register`, `POST /v1/auth/login` (you build) | email + password; store only a password hash |
| Language | saved in settings `language` | `[DECIDED]` English or Egyptian Arabic, chosen at first login, stays until changed. Arabic = right-to-left (`dir="rtl"`) |
| Consent | sent as `consent_version` in pair confirm | short plain text: what's collected (labels and counts), what isn't (URLs), when evidence is shared |
| Pair | `POST /v1/pair/confirm {code, consent_version}` | the teen's browser shows the code |
| Home (digest) | `GET /v1/digest?device_id&period=day\|week` | `[DECIDED]` **no scores**: green / yellow / red per area + 3–4 sentences + one tip |
| Stats | `GET /v1/stats?device_id&period&date` | screen time by day, study vs leisure, pages blocked, after-midnight nights vs the teen's normal |
| Ledger | `GET /v1/ledger?device_id` | must match the teen's sidebar **word for word**, including teen notes; show `pending_send` vs `sent` |
| Alerts | `GET /v1/alerts?device_id` | rare by design; show category, summary, what triggered it |
| Evidence | `GET /v1/alerts/{id}/evidence` | every read is logged and the teen sees it; label the snippet *"page text (untrusted)"* |
| Settings | `PUT /v1/settings/{device_id}` | every change shows up in the teen's ledger |
| Health badge | `GET /v1/health` | small "AI checker online/offline" dot |

Real response examples are in [`contracts/examples/`](../contracts/examples/), JSON Schemas in [`contracts/schemas/`](../contracts/schemas/), the full OpenAPI spec in [`contracts/openapi.json`](../contracts/openapi.json); endpoint notes in [contracts.md](contracts.md) and sections B4.1–B4.6 of [brief_task1.md](brief_task1.md#b4-interface-contract-with-task-2-agent-api--parent-dashboard). The exact field names are the Pydantic models in [`agent/aegis/contracts.py`](../agent/aegis/contracts.py).

## 4. Settings form (maps 1:1 to the API)

| Field | Values | UI |
|---|---|---|
| `age_band` | `8-12`, `13-15`, `16-17` | radio buttons |
| `language` | `en`, `ar-EG` | toggle |
| `digest_periods` | any of `day`, `week`, `month`, `year` | checkboxes (day + week default) |
| `allowlist_domains` | up to 200 domains | list with add/remove, e.g. `classroom.google.com` |
| `values_strictness` | `default`, `stricter` | `[DECIDED]` parents can make it **stricter, never looser** |
| `extra_blocked_categories` | e.g. `dating`, `gambling` (full list: `Category` in contracts.py) | checkboxes |
| `manual_unlock` | true/false, **off by default** | switch with a warning: it can only reveal severe items from the last 14 days, and the teen sees each use |
| `agent_data_level` | `standard`, `minimal` | this is the "how obscured is the data sent to the AI" option. `minimal` hides the URL path and recent categories, so checks are a bit less accurate. Explain that in one line |

## 5. Login and accounts `[ASSUMPTION]`, decide with Hany on day 1

Proposal: add a small file `agent/aegis/api/parent_auth.py` to the same FastAPI app (Python), with:

```
POST /v1/auth/register  {email, password, display_name}  → {token}
POST /v1/auth/login     {email, password}                → {token}
```

- Store accounts in Neon (a `parents` table: id, email, password_hash, family_id, created_at). One parent account = one `family_id`.
- Hash passwords with **argon2** (`argon2-cffi`) or bcrypt. Never store or log the password.
- Return `mint_parent_jwt(family_id)`. The dashboard keeps it in memory or `sessionStorage` (not `localStorage`), and sends `Authorization: Bearer <token>`.
- Rate-limit login (e.g. 5 tries per minute per email) so nobody can guess passwords.
- Out of scope for the hackathon: password reset emails, Google sign-in, two parents per family. Mention them as "next steps" in the proposal.

If you'd rather not write Python, say so on day 1 and Hany will add these two endpoints; you then only build the website.

## 6. Suggested stack `[ASSUMPTION]`

| Need | Pick | Why |
|---|---|---|
| Framework | **Vite + React** (JavaScript is fine; TypeScript if you know it) | fast to start, lots of tutorials |
| Charts | **Chart.js** (`react-chartjs-2`) or Recharts | simple bar/line charts |
| Translations | a small `en.json` / `ar.json` + a `t()` helper, or `react-i18next` | Arabic needs `dir="rtl"` on `<html>` |
| Styling | plain CSS or Tailwind; follow the team's design guidelines when they arrive | |
| Hosting | **Render Static Site** or **Cloudflare Pages** (both free) | it's just static files |

Folder: `dashboard/` at the repo root.

## 7. Day 1: get something on screen

1. **Install:** Git, Node.js LTS, VS Code. Clone the repo. Create a branch: `git switch -c task2/dashboard`.
2. **Create the app:**
   ```bash
   npm create vite@latest dashboard -- --template react
   cd dashboard && npm install && npm run dev
   ```
3. **Start with fake data.** Copy the real example responses from [`contracts/examples/`](../contracts/examples/) (`stats.week.json`, `digest.week.template.json`, `ledger.json`, `health.json`) into `dashboard/src/mock/`. They are generated from the server code, so they match the real API. Alerts aren't there yet; use the example in [brief_task1.md § B4.4](brief_task1.md#b44-get-v1alerts-and-get-v1alertsidevidence). Build the Home and Ledger screens from those files first. You don't need the server to make progress.
4. **Then connect to the real API locally** (ask Hany to help the first time):
   ```bash
   cd agent && uv sync && cp .env.example .env   # Hany gives you dev values
   uv run uvicorn aegis.api.main:app --port 8200
   # a parent token for the built-in dev family:
   uv run python -c "from aegis.api.auth import mint_parent_jwt; from aegis.settings import get_settings; print(mint_parent_jwt(get_settings().dev_family_id))"
   ```
   The dev device id is `00000000-0000-4000-8000-0000000000d1`. `uv run python -m mocks.fake_dashboard --regenerate` prints what your dashboard should show, so you can compare. The dashboard endpoints work without the AI PC; the digest may come back as a template digest.
5. **Avoid CORS errors in development** with Vite's proxy (`vite.config.js`):
   ```js
   export default { server: { proxy: { '/v1': 'http://127.0.0.1:8200' } } }
   ```
   Then call `fetch('/v1/stats?...')`. For the deployed site, Hany adds the dashboard's address to the API's allowed origins `[OPEN]`.

## 8. Rules you must not break

- **Render server text as text.** In React, `{entry.reason}` is safe; `dangerouslySetInnerHTML` is **forbidden**. The evidence snippet is text from a scam page and may contain HTML or script.
- **Show the ledger exactly as the server sends it.** Don't reword, shorten or "improve" digest sentences; the teen must see the same words.
- No analytics, trackers or third-party fonts loaded from other sites on the dashboard: it's a privacy product. Bundle fonts locally.
- Show a parent only their own family. The server already enforces this (404 for other devices); don't work around a 404.
- Numbers in the digest come from the server. Never compute or edit them in the UI.

## 9. Things to look up (search terms)

- "Vite React tutorial", "React fetch API with useEffect", "React Router basics"
- "Chart.js React bar chart"
- "CSS right-to-left dir rtl Arabic layout", "logical properties margin-inline-start"
- "argon2-cffi password hashing", "FastAPI APIRouter tutorial" (if you write the auth endpoints)
- "JWT explained" (just to understand the token; you don't need to sign it in JS)
- "Render static site deploy" or "Cloudflare Pages deploy Vite"

## 10. Done when

- [ ] A parent can register, log in, pick a language, consent, and pair with the dev device using a code
- [ ] Home shows the digest with traffic lights, sentences and tip, in English **and** Egyptian Arabic (RTL)
- [ ] Ledger matches the teen's sidebar word for word (scenario 8)
- [ ] Alert + evidence screen works for the scam demo (scenario 3); the evidence is labelled untrusted
- [ ] Settings save, and the change appears in the ledger
- [ ] Health badge shows offline when the AI PC is off (scenario 7)
- [ ] Deployed to a free static host; the link is in the README

**Cut list if behind (in order):** monthly/yearly periods → stats charts (show numbers in a table) → health badge → register (seed one demo parent account and keep only login).

## 11. Open questions for you and Hany

- `[OPEN]` Auth endpoints: you or Hany? (section 5)
- `[OPEN]` Dashboard address for the API's allowed origins (CORS).
- `[OPEN]` Design guidelines (fonts, colours) come from the teammate; until then keep styling minimal so it's easy to restyle.
- `[OPEN]` One device per family for the demo, or a device picker?
