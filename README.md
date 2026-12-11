# AEGIS-Browser

**A safety browser for Egyptian children and teens that protects without spying.**

AEGIS-Browse evaluates unknown web pages with AI **before they open**, keeps **only aggregate labels and counts** (never browsing history or chat logs), and gives parents a **calm daily or weekly digest** in English or Egyptian Arabic (`ar-EG`). Specific evidence reaches a parent **only in a logged break-glass emergency**, and the teen sees the exact same shared ledger in the browser sidebar.

Built for **AOU Egypt AI Hackathon 2026 — Track 2: Agentic AI**, supporting **UN SDG 3** (Good Health & Well-being), **SDG 4** (Quality Education), and **SDG 16.2** (End Abuse & Exploitation of Children).

---

## Key Features

- **Pre-Open AI Protection:** Three cooperating agents (**Context Evaluator**, **Digest**, **Escalation**) layered over deterministic Sentinel rules, UT1 category lists, and on-device NSFWJS image scoring. Unknown pages pass through dual safety judges, a prompt-injection detector, and a context-aware System 2 model before opening.
- **Privacy by Design:** Query strings, raw HTML, form inputs, and browsing history are never stored. The server stores only anonymized labels, daily counts, and logged break-glass entries.
- **Bilingual Parent Digests (`EN` & `ar-EG`):** Calm, non-punitive daily and weekly summaries generated in both English and Egyptian Arabic, paired with cited parenting tips.
- **Transparent Shared Ledger ("What My Parent Sees"):** Parents and teens see the exact same audit trail of digests, settings changes, and emergency alerts — teens can attach their own notes to any entry.
- **Ask AEGIS (Teen Safety Helper):** Scoped online-safety Q&A panel in the browser sidebar with double-judge guardrails, Egyptian helpline routing (`16328` / `16000`) for self-harm, and zero persistence of questions or answers.
- **Night Shield Custom Browser & Parent Dashboard:** Custom-branded Firefox ESR build with deep-teal Night Shield chrome, live per-tab protection badge, built-in third-party ad blocker, and SafeSearch New Tab page, paired with a React Parent Dashboard supporting light/dark mode and full Arabic RTL.

---

## Try & Download (Beta)

- **Parent Dashboard (Live + Demo Mode):** https://aegis-dashboard-p8x5.onrender.com
- **AEGIS Browser Beta Builds (Windows x64 `.zip` & Linux x86-64 `.tar.xz`):** [GitHub Releases](https://github.com/Hany-hazem/AEGIS-Browse/releases/latest)

---

## Repository Layout

| Folder | Description |
|---|---|
| [`agent/`](agent/) | FastAPI backend, Context Evaluator / Digest / Escalation / Ask AEGIS agents, guardrails, model router, and local GPU worker |
| [`browser/`](browser/) | AEGIS browser branding, Night Shield chrome styling, enterprise policies, icon generator, and Windows/Linux Firefox ESR build configs |
| [`extension/`](extension/) | Built-in WebExtension: Sentinel rules, Readability page extraction, on-device NSFWJS, ad blocker, encrypted local vault, sidebar, and New Tab UI |
| [`dashboard/`](dashboard/) | React + Vite Parent Dashboard (parent auth, device pairing, stats, digests, shared ledger, alerts, settings, EN/ar-EG RTL, light/dark mode) |
| [`contracts/`](contracts/) | OpenAPI spec, JSON Schemas, and validated example payloads for all API endpoints |
| [`demo/`](demo/) | Demo scenarios and verification scripts |
| [`docs/`](docs/) | Architecture, ADRs, API contracts, measurements, and runbook |

---

## Documentation

- [Proposal](docs/proposal.md) — the written hackathon submission (Word build: `python3 docs/build_proposal.py` → `docs/AEGIS-Browse_Proposal.docx`)
- [Architecture Overview](docs/architecture.md) — system diagrams and data flow
- [API Contracts](docs/contracts.md) — endpoints, schemas, and privacy guarantees
- [Architecture Decision Records](docs/decisions.md) — design decisions and trade-offs
- [Runbook](docs/runbook.md) — local setup, testing, and deployment guide

---

## Running Tests Locally

```bash
# Backend & agents (Python / uv)
cd agent && uv run --extra worker pytest

# Browser extension (Node.js)
node --test "extension/tests/*.test.js"

# Parent dashboard (React / Vite)
cd dashboard && npm test && npm run build
```

---

## Core Rules

- **Never commit secrets.** `.env` files are gitignored (copy `.env.example`); CI runs `gitleaks` on every PR.
- **Never commit model weights** (`*.gguf`, `*.safetensors`) or real browsing data.
- **Privacy is the product:** no code path may send a query string, raw HTML, form input, or URL to storage or to a parent outside `redaction.publish()` or a logged break-glass release.

---

## Team

- **Hany Hazem Elbegarmy** ([@Hany-hazem](https://github.com/Hany-hazem))
- **Maram Alayoubi** ([@maram-alayoubi26](https://github.com/maram-alayoubi26))
- **Mohamed Walid** ([@35663mohamed363-oss](https://github.com/35663mohamed363-oss))

---

## License

Copyright (c) 2026 AEGIS-Browse Contributors (Hany Hazem Elbegarmy, Maram Alayoubi, Mohamed Walid).

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). You may use, copy, modify, and share this project for **personal, educational, and non-commercial research purposes**, provided you keep copyright and license notices intact. **Commercial use is not permitted** without prior written permission from the authors.
