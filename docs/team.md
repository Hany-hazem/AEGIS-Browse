# Team map: who builds what

**Start here if you are on Task 2, 3 or 4.** This page shows how the four tasks fit together. Each task has its own brief with first steps:

| Task | Owner | What | Brief |
|---|---|---|---|
| 1 | Hany | Agent API, the three AI agents, model plumbing, AI-PC worker | [brief_task1.md](brief_task1.md) |
| 2 | _teammate_ | Parent dashboard, login/accounts, parent settings | [brief_task2.md](brief_task2.md) |
| 3 | _teammate_ | Browser front end: look and feel, new-tab page, blocked/checking/help screens, ledger sidebar UI | [brief_task3.md](brief_task3.md) |
| 4 | _teammate_ | Middleware in the built-in extension: extract page text, collect counts, block bad sites | [brief_task4.md](brief_task4.md) |
| — | academic teammate | Rules and texts: age bands, Egyptian values layer, tip library, safe links, test pages | [section below](#academic-work-no-code) |

> These briefs are a **push start, not orders**. Edit them in a PR when you find something better. Markers: **`[DECIDED]`** = agreed in the spec review, don't change it without asking Hany. **`[ASSUMPTION]`** = a proposal; change it if you have a reason, and tell the team. **`[OPEN]`** = nobody has decided yet; you can.

## The whole system in one picture

```mermaid
flowchart LR
  subgraph PC["Teen's Windows PC"]
    direction TB
    UI["T3 · Browser UI<br/>theme · new tab · bookmarks<br/>blocked / checking / help pages<br/>ledger sidebar · pairing screen"]
    EXT["T4 · Extension middleware<br/>Sentinel lists · page text<br/>event log · daily counts<br/>vault · NSFWJS"]
    FF["Firefox build (Hany)<br/>branding · policies.json"]
    UI <-- "runtime messages" --> EXT
    FF --- UI & EXT
  end

  API["T1 · Agent API (FastAPI on Render)<br/>/v1/classify · reports · ledger<br/>stats · digest · alerts · settings"]
  AUTH["T2 · Login + accounts<br/>(in the same FastAPI, or beside it)"]
  DB[("Neon Postgres")]
  DASH["T2 · Parent dashboard<br/>(static website)"]
  AI["AI PC (Hany)<br/>judges + Qwen4"]

  EXT -- "HTTPS + device key" --> API
  DASH -- "HTTPS + parent JWT" --> API
  DASH -- "register / login" --> AUTH
  AUTH --> DB
  API --> DB
  AI -- "dials out (WebSocket)" --> API
```

## Who talks to whom

| From → To | What passes | Where it is written down |
|---|---|---|
| T4 → T1 | page checks (`/v1/classify`), daily counts (`/v1/reports/daily`), vault release | [contracts.md](contracts.md), [`contracts/examples/`](../contracts/examples/) |
| T1 → T4 | verdict, label, keys for texts and links, device config | same |
| T3 ↔ T4 | UI asks the extension's background to do things (get ledger, show blocked page) | [brief_task4.md § messages](brief_task4.md#5-messages-between-the-ui-t3-and-the-background-t4) |
| T2 → T1 | parent JWT, pairing confirm, settings | [brief_task2.md](brief_task2.md), [contracts.md](contracts.md) |
| T1 → T2 | stats, digest, ledger, alerts, evidence | same |

**Contract rule:** if you need a field that isn't in [contracts.md](contracts.md), don't invent it on your side. Open a PR or tell Hany, so both ends change together.

## The three rules everyone follows

1. **Raw browsing never reaches the parent.** No URL, search query, form input or page text goes to the parent or to storage, except a break-glass evidence release. If you're about to log or save a URL, stop and ask.
2. **Nothing the server or a web page sends is shown as HTML.** Render it as text, so a hostile page can't inject script into the dashboard or the sidebar.
3. **No secrets in git.** Copy `.env.example` to `.env`. Never commit keys, models or real browsing data.

## Timeline (all tasks)

```mermaid
gantt
  dateFormat YYYY-MM-DD
  axisFormat %a %d
  section Everyone
  Read your brief, set up, first screen on mock data :a1, 2026-12-05, 1d
  Build the core of your task                        :a2, 2026-12-06, 1d
  Connect to the real API, fix what breaks           :a3, 2026-12-07, 1d
  Demo scenarios run twice, CODE FREEZE              :crit, a4, 2026-12-08, 1d
  Record video                                       :a5, 2026-12-09, 1d
  Submit                                             :milestone, 2026-12-10, 0d
```

Submission is **Thu 10 Dec**. Code freeze is **Tue 8 Dec**. If you're behind, cut features from the "cut list" at the end of your brief before you cut quality or privacy.

## The demo the judges will see

Every task has a part in these scenarios. Each brief says which screens or code you own for them.

| # | Scenario | T2 | T3 | T4 |
|---|---|---|---|---|
| 1 | Homework page opens normally | | checking cover | extract + classify |
| 2 | Alcohol/dating page blocked by the Egyptian values layer, with a safe link | | blocked page + link | classify + show block |
| 3 | **Scam page → card details typed → break-glass** (main demo) | alert + evidence screen | help/care screen, ledger entry | card-field signal, vault, release |
| 4 | Hidden prompt injection is flagged | count in stats | blocked page | classify |
| 5 | Bullying in a web chat → escalation | alert | help screen | chat extraction, `User A/B` masking |
| 6 | Self-harm page → help screen with 16328 / 16000 first | | help screen | classify |
| 7 | AI PC off → fallback → "We can't check this page right now", Classroom still opens | health badge | can't-check page | fail closed, allowlist still works |
| 8 | Teen's ledger and parent's dashboard show the same report word for word, in Egyptian Arabic | ledger screen (RTL) | ledger sidebar (RTL) | |

## Academic work (no code)

The AI needs rules and texts written by a person and backed by sources. They live in YAML files in [`agent/aegis/config/`](../agent/aegis/config/), and **you can edit them on GitHub in the browser** (open the file → pencil icon → "Propose changes").

| File | What to write | Sources to start from |
|---|---|---|
| `age_rules.yaml` | Rules per age band (8–12, 13–15, 16–17): screen time, late-night use, study/leisure | AAP Family Media Plan, WHO, UNICEF |
| `values.yaml` | Egyptian family values layer: what counts as alcohol, gambling, dating, immodest content | team decision; keep it conservative |
| `tips.yaml` | 30–50 short parenting tips in English and Egyptian Arabic (48 cited tips in place, ADR-37; review wording and Arabic) | UNICEF and WHO parenting guidance |
| `safe_links.yaml` | Safe-alternative links per category, Arabic and English | Egyptian Knowledge Bank, school platforms |
| `help_texts.yaml` | Care messages the teen sees | keep it short, kind, never blaming |
| test pages | 30 labelled pages incl. Egyptian news/politics, help-seeking, values pages | see ADR-26 in [decisions.md](decisions.md) |

Every rule should name its source. Ask Hany before changing the file structure; changing the words is always fine.
