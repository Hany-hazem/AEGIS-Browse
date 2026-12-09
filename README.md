# AEGIS-Browse

A safety browser for Egyptian children and teens that **protects without spying**. Each unknown page is checked by AI **before it opens**; the system keeps **only labels and counts**; parents get a **calm daily or weekly digest** in Egyptian Arabic or English. Specific evidence reaches a parent **only in a logged emergency, and the teen can see exactly what was shared**.

Three AI agents (Context Evaluator, Digest, Escalation) on deterministic guardrails (Sentinel rules, redaction code). AOU Egypt AI Hackathon 2026, Track 2: Agentic AI. Supports UN SDG 3, 4 and 16.2.

## Repo layout

| Folder | What | Owner |
|---|---|---|
| [`agent/`](agent/) | Agent API (FastAPI), the three agents, guardrails, model router, AI-PC worker | Task 1 |
| [`contracts/`](contracts/) | Example payloads + JSON Schemas for every endpoint (the API contract) | Task 1, reviewed by Tasks 2 and 4 |
| [`docs/`](docs/) | Architecture, decisions, contracts, measurements, runbook | everyone |
| [`dashboard/`](dashboard/) | Parent dashboard, login, settings | Task 2 |
| `browser/` | AEGIS browser (Firefox artifact build: branding, prefs, build scripts; no Mozilla source) | Hany (builds on the team's most powerful PC) |
| `extension/` | Built-in extension: Sentinel rules, page extraction, NSFWJS, event log, vault | Task 4 |

Each team creates its own folder when it starts.

## Read first

0. **Teammates on Tasks 2–4:** start with [docs/team.md](docs/team.md) (who builds what), then your brief: [Task 2](docs/brief_task2.md) · [Task 3](docs/brief_task3.md) · [Task 4](docs/brief_task4.md).
1. [docs/architecture.md](docs/architecture.md): how it fits together (diagrams).
2. [docs/contracts.md](docs/contracts.md): the API between the browser, the dashboard and the agent. **Tasks 2 and 4: please review.**
3. [docs/decisions.md](docs/decisions.md): what we decided and why.
4. [docs/runbook.md](docs/runbook.md): how to run it.
5. [docs/proposal_task1.md](docs/proposal_task1.md): proposal text for the agents, privacy, models, results and limits (draft).

## Rules for this repo

- **Never commit secrets.** `.env` files are gitignored; copy `.env.example`. CI runs gitleaks. If a key ever lands in git, tell the team and rotate it.
- **Never commit models** (`*.gguf`, `*.safetensors`) or real browsing data.
- Work on a branch, open a PR, keep CI green. Changes to `contracts/` need a reviewer from the team that consumes them.
- Privacy is the product: no code path may send a query string, raw HTML, form input or URL to storage or to the parent outside `redaction.publish()` or a break-glass release.

## License

Copyright (c) 2026 AEGIS-Browse Contributors (Hany Hazem Elbegarmy, Maram Alayoubi, Mohamed Walid).

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). You may use, copy, modify, and share this project for **personal, educational, and non-commercial research purposes**, provided you keep copyright and license notices intact. **Commercial use is not permitted** without prior written permission from the authors.
