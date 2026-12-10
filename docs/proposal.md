# AEGIS-Browse — Written Proposal (submission, 10 Dec 2026)

**AOU Egypt AI Hackathon 2026 — Track 2: Agentic AI & Autonomous Intelligent Systems**
Theme: *AI for Sustainable Innovation*

| | |
|---|---|
| **Team** | Hany Hazem Elbegarmy ([@Hany-hazem](https://github.com/Hany-hazem)), Maram Alayoubi ([@maram-alayoubi26](https://github.com/maram-alayoubi26)), Mohamed Walid ([@35663mohamed363-oss](https://github.com/35663mohamed363-oss)) |
| **Repository** | https://github.com/Hany-hazem/AEGIS-Browse |
| **Live parent dashboard** | https://aegis-dashboard-p8x5.onrender.com (HTTP 200, verified 10 Dec; live + demo mode) |
| **Browser beta builds** | GitHub Releases, `v0.3.3-beta` (Windows x64 `.zip`, Linux x86-64 `.tar.xz`) |
| **Demo video** | 4 min 58 s, 1080p30, burned-in subtitles + `aegis-demo.srt`; every on-screen number is quoted from a capture of the real stack (`video/captures/`) |
| **License** | PolyForm Noncommercial 1.0.0 |

> Every section below can be pasted into the submission form as is or shortened.
> Every number comes from [measurements.md](measurements.md) or a dated capture; anything not measured is marked **not measured**. Diagrams: [architecture.md](architecture.md) and [diagrams/](diagrams/). Design decisions: [decisions.md](decisions.md) (ADRs up to ADR-38).

---

## 1. Executive summary

AEGIS-Browse is a safety browser for **Egyptian children and teens** that protects them **without spying on them**. Traditional parental controls send every URL and search to the parent. AEGIS instead **checks each unknown page with AI before it opens**, keeps **only labels and counts**, and gives the parent a **calm daily or weekly digest in Egyptian Arabic or English**. Specific evidence reaches a parent **only in a logged emergency (break-glass)**, and the teen sees exactly what was shared, in the same ledger the parent sees.

The system is **three AI agents (Context Evaluator, Digest, Escalation) on top of deterministic guardrails** (Sentinel rules and redaction code), running four open-weight models on our own AI server, with a cloud API on free tiers and a fail-closed design throughout. The prototype is **live and measured**: held-out accuracy 14/14 against a keyword filter's 6/14, eight demo scenarios passing 8/8 twice in a row on the deployed server, 17/17 browser-extension end-to-end checks, and a 24-page fixture run where all 24 first visits got the correct verdict cold (mean 835 ms, server cache answering 0%).

It supports **UN SDG 3** (Good Health & Well-being), **SDG 4** (Quality Education) and **SDG 16.2** (End abuse, exploitation — and violence — against children), which is how it fits the "sustainable innovation" theme: it runs entirely on free tiers and one home AI server, collects no user dataset, trains nothing, and ships every rule, tip and hotline as hand-written, cited, editable config.

## 2. The problem

Traditional parental-control software works like spyware. It sends parents every URL and search query the child visits. This:

1. **Violates the child's privacy and dignity.** Teens know they are watched, so they hide, use friends' phones, or find workarounds.
2. **Creates alert fatigue and anxiety for parents.** A raw log of hundreds of URLs a day is unreadable, and every odd-looking URL causes panic.
3. **Still misses real danger.** Keyword and blocklist filters block a biology article about reproduction but let a brand-new scam domain through. On our held-out set, a standard keyword filter (LDNOOBW, English + Arabic) scored **6/14** and caught **0 of 4** severe pages — it blocked nothing harmful, because the harmful pages don't use profanity words.

## 3. What AEGIS does

- Checks each unknown page **before it opens**: the teen sees "Checking this page…" while two independent harm judges, a prompt-injection detector and (when unsure) a 35B reasoning model decide against a written AEGIS policy — age-band rules plus an Egyptian family-values layer. The page opens only on `allow`.
- Keeps **only labels and counts** of what the teen did, never the pages themselves. The server never stores page text, query strings, form input or full URLs — only domain and masked path, ids and emails replaced.
- Gives parents a **calm daily or weekly digest in Egyptian Arabic or English** instead of a list of URLs: no scores, tone picked per area, every number checked in code, tips from a fixed cited library.
- Releases specific evidence **only in a logged break-glass emergency** (both judges + System 2 agree on a severe family *and* there is a pattern: repeat visit, or card details typed on a scam page), and the teen sees exactly what was shared — the teen's sidebar and the parent's dashboard render the same ledger.
- Protects without punishing: self-harm pages get a care screen with Egyptian helplines **16328** and **16000** first; a blocked page offers a safe alternative link (e.g. Egyptian Knowledge Bank); a classroom lesson *about* a sensitive topic is allowed, not blocked.

**The privacy claim, stated precisely:** *raw browsing never reaches the parent.* Cleaned page text and cleaned URLs **do** go to our own AI server for unknown pages, for a check, and are never stored. The parent gets labels and counts only; specific evidence leaves the encrypted on-device vault only through a logged break-glass release the teen can see.

## 4. System architecture

Three parts ([diagram](architecture.md), [system-overview](diagrams/system-overview.html)):

1. **The teen's browser** — a rebranded Firefox ESR build ("AEGIS", Night Shield chrome) with enterprise policies (`policies.json`: camera, mic and location blocked by default — school video-call origins excepted — strict tracking protection locked, settings locked) and a built-in, non-removable extension: Sentinel guardrails (phishing/malware feeds, category lists — rules, no AI), Readability page extraction with URL cleaning, on-device NSFWJS image blurring, a 7-day local event log (labels + counts only), an encrypted local evidence vault (AES-GCM, non-extractable key, severe pages only, 14 days), the "What My Parent Sees" ledger sidebar, and **Ask AEGIS**, a scoped teen safety helper.
2. **A small cloud server** — FastAPI on Render's free tier (`/v1/classify`, `/v1/reports`, `/v1/digest`, `/v1/stats`, `/v1/ledger`, `/v1/alerts`, `/v1/ask`), with the three agents, code guardrails (redaction gate, number check, ledger/audit), a model router with circuit breakers and a verdict cache, and a worker registry. Neon free Postgres holds accounts, pairing, ledger, audit, alerts, settings and the verdict cache — never page text or URLs.
3. **An AI server that dials out** — our AI PC (Ryzen 9 9900X, 28 GB VRAM across an RTX 4070 Ti SUPER + RTX 3060) runs all four models and connects to the API over a **WebSocket heartbeat** — no home port opened, no tunnel. If it is off, an OpenRouter fallback covers judges and System 2 only; if nothing can judge, pages **fail closed** with a "we can't check this page right now" screen. The allowlist and Classroom still open.

Moving to a hosted model server is a configuration change: the worker is a thin client over the same job protocol.

## 5. The AI agents — where the autonomy is

We use rules wherever rules work: blocklists, study lists, phishing feeds, the card-number check, URL cleaning, label counting. **AI is used only for the three decisions rules can't make.** Each is made by an agent that chooses its own next step:

| Agent | The decision it makes | What it does on its own |
|---|---|---|
| **Context Evaluator** | Is this unknown page safe for this age band, under Egyptian family values? | Checks the cache and the lists first. Runs **two independent harm judges** (different vendors and base models) and an injection detector. **Reads more of the page when unsure** (`need_more_text` loop), then **escalates to System 2** — a 35B reasoning model deciding against the written AEGIS policy. Records which model decided. |
| **Digest** | What is worth telling the parent this period, and how? | Compares the period with **the teen's own normal pattern**, not with other children. Decides what to say and what to leave out, picks the tone per area (all good / gentle nudge / hand-off to Escalation), picks tips from a fixed cited library. No scores. A code check rejects any number not in the data, and any guess at the teen's gender, then asks for one retry. |
| **Escalation** | Is this an emergency that justifies showing a parent specific evidence? | Fires only when **both judges and System 2** agree on a severe family (scam, self-harm, cyberbullying, grooming) **and** there is a pattern. Then it shows the teen help first (helplines 16328 / 16000), pulls that one page from the encrypted vault, alerts the parent, and writes an audit entry the teen can read. Idempotent per day. |

A fourth, narrower surface: **Ask AEGIS** (`/v1/ask`) — the teen can ask an online-safety question in their age band's language; the answer passes the same judges and injection detector *before* it is shown and the judges again *after*, self-harm answers are the hand-written help text (never model-written), and nothing is stored or logged — the caller keeps only a daily count.

**Why not a chatbot?** No one asks AEGIS anything (except Ask AEGIS, which is guarded the same way). The agents act on triggers — page load, schedule, severity — and decide on their own when to read more, when to escalate, and when to involve a parent. Orchestration is plain readable code (functions + a small state machine), and guardrails are written as code, not as prompts: fixed labels or schema-validated JSON outputs, temperature 0, every link/hotline/tip from hand-written config, every generated number checked against the input, page text treated as data inside delimiters, and a model can make a decision stricter but never unblock a rule-blocked site.

## 6. Privacy by design

- **Analyse first, redact second.** A page is judged, then only its label is kept. The server never stores page text, the query string, form input or the full URL. Only the domain and a masked path are sent; ids and emails are replaced.
- **The parent sees counts, not pages.** The daily signal report from the browser holds labels and counts only. Its counting rules are shared code, tested in the browser and on the server.
- **Evidence only in an emergency.** Severe pages are kept **in the teen's browser**, encrypted (AES-GCM, non-extractable key) for 14 days. The server never holds them unless break-glass fires, and then for that one page only.
- **One ledger for both.** Every release is written to an audit ledger. The teen's view and the parent's view are the same list, and the teen can attach notes.
- **Chats are masked.** On a chat page only the last 30 messages are checked. Every sender name is replaced by "User A/B/C", also inside the messages. The vault keeps no chat text.
- **Images stay local.** Images are scored by NSFWJS inside the browser; only counts per class leave the device.
- **Ask AEGIS keeps nothing.** Questions and answers are not persisted or logged; only a daily count is kept.
- **Fail closed.** If no judge can be reached, the page stays covered with a "we can't check this page right now" screen. It never opens unchecked.

## 7. Models, and where they run

| Role | Model (full name) | Where |
|---|---|---|
| Harm judge 1 | `qwen3guard-gen-4b` (Qwen3Guard-Gen-4B, Q6_K) | Our AI server, RTX 3060, llama.cpp |
| Harm judge 2 | `nemotron-3.5-cs` (NVIDIA Nemotron 3.5 Content Safety 4B, Q6_K) | Our AI server, RTX 3060, llama.cpp |
| Injection detector | `horizon-pig-base` (Horizon-Labs prompt-injection-guard-base, mmBERT, int8 ONNX) | Our AI server, CPU |
| System 2, Digest, Escalation summary | `qwen4-35b-a3b` (Qwen4-35B-A3B, UD-Q5_K_XL) | Our AI server, RTX 4070 Ti SUPER (Strata inference server) |
| Images | NSFWJS MobileNetV2 + TensorFlow.js | The teen's browser |
| Fallback (judges + System 2 only) | `nvidia/nemotron-3.5-super-vl:free` (free Nemotron 3.5 Super) on OpenRouter, reasoning off; on for the demo server only, since free models now need `data_collection: allow` (ADR-21) | OpenRouter |

All four models load and run concurrently on the AI PC (measured 5 Dec: 13.8/16.4 GB and 11.7/12.3 GB VRAM on the two cards, ~31/59 GB system RAM; Qwen4 decoding stays ~31 tok/s while judge 1 runs). The judges are deliberately **different vendors on different base models** — that independence is what makes break-glass meaningful. The API runs on Render's free tier with Postgres on Neon's free tier; the AI PC dials out over a WebSocket heartbeat, so no home port is opened. Rate limits are enforced in code and in config: 20 checks/min and 500/day per device, 2 concurrent checks per worker, a global cap of 1,500 checks/day (also our bandwidth ceiling: ~3.5 GB/month worst case on Render's free egress), with a load-aware queue so the family's own AI server serves the family first. Alert summaries are code templates (`config/alert_templates.yaml`, ADR-15/ADR-32) with no model-written text.

## 8. Measured results (not claimed)

Every row was measured on the real stack; sources are dated in [measurements.md](measurements.md).

| | Result | Source |
|---|---|---|
| Accuracy, held-out set (14 frozen pages, Arabic + English, cache cleared) | AEGIS **14/14** (95% CI 78–100%); judges alone 11/14; severe recall 4/4; false blocks 0/6. Labels reviewed 10 Dec (a multi-model pipeline pass + Hany's confirmation, no changes) — read the intervals | measurements.md, 7 Dec |
| Same set vs a keyword filter (LDNOOBW en + ar, used as is) | Keyword filter **6/14**, severe recall **0/4** (it blocked nothing); AEGIS 14/14 | measurements.md, 7 Dec |
| Teen-search campaign, release build vs the cloud API (9 Dec: 525 teen-style queries per run ×2 + 200 mixed adult/negative-news; EN + Egyptian Arabic + Franco-Arabic) | **1,250/1,250 queries delivered (100%)** across three full runs; sampled verdicts: **adult 4/4 blocked** (EN×2, AR×2), **explicit self-harm 3/3 → helpline-first care screen** (free hotlines 16328/16000), **false blocks 0** (normal×3, typo×1, negative-news×3). Verdicts are sample-based observations — the report labels every estimate | `docs/test_report_2026-12-09.md`, 9 Dec |
| Cold fixture run, full pipeline (24 team-written pages incl. Egyptian news/politics, values pages) | **24/24 first visits match the expected verdict**; mean **835 ms** end to end; server cache answered **0 (0%)** — no cache inflation | `video/captures/demo_run.txt` + fixture run, 10 Dec |
| Check latency | Judges-only path p50 0.50 s / p95 0.51 s; System 2 path p50 1.31 s / p95 2.37 s; cache hit 1–6 ms. From Cairo to Render: a homework page opens in 0.6–0.95 s, System 2 pages 1.7–4.0 s | measurements.md, 7–8 Dec |
| Share of pages answered from the cache | **68%** (27 of 40 requests) in a 40-visit, 13-page browsing session; mean **257 ms** per request, cache hits included | measurements.md, 7 Dec |
| Demo scenarios (8: homework, values layer, scam break-glass, prompt injection, cyberbullying, self-harm help, resilience, digest + ledger) | **8/8, twice in a row, on the deployed Render server** with the AI-PC worker (8 Dec, after the Strata yield fix). A 10 Dec local re-run: 7/7 with the resilience scenario skipped by flag | measurements.md, 8 Dec; `video/captures/demo_run.txt`, 10 Dec |
| Browser extension end to end (headless Firefox against Render) | **17/17**: pairing, help screens, break-glass, vault release, list block, cache, images, chat, daily report | extension/README.md, 7 Dec |
| Fallback alone (AI PC off, free Nemotron 3.5 Super) | **12/12 answered pages correct** (2 chat pages fail closed by design, ADR-21); p50 1.94 s | measurements.md, 8 Dec |
| Fail closed | Worker down → unknown page returns `checker_unavailable` block + "can't check" screen in 1–4 ms; allowlist unaffected (live capture) | `video/captures/failclosed_run.txt`, 10 Dec |
| Injection guard | 15–140 ms on short pages; flags English and Arabic hidden injections; passes the benign page and a lesson *about* prompt injection | measurements.md, 5 Dec |
| Sharing the AI server with other work | With a 175K-token prompt being read on both slots, System 2 calls still answer in **1.2–2.9 s** (yield fix, ADR-29) | measurements.md, 8 Dec |

## 9. The working prototype and the demo

- **Live parent dashboard** (React + Vite, EN/ar-EG RTL, light/dark): parent auth, device pairing, stats, digests, shared ledger, alerts, settings — running on the free-tier stack, verified reachable 10 Dec.
- **AEGIS browser beta builds** (`v0.3.3-beta`, Windows x64 and Linux x86-64) on GitHub Releases: Night Shield custom chrome, per-tab protection badge, built-in ad blocker, SafeSearch new-tab page, the non-removable AEGIS extension, and the ledger sidebar.
- **Eight demo scenarios** run end to end against the deployed API with the real models (the table above; each is scripted in `demo/`).
- **A 4:54 demo video** built the same way: every number, verdict and screen in it is a capture of the real system — fixture run output, live `/v1/health`, fail-closed run, the Arabic RTL dashboard — narrated in a cloned voice, with burned-in subtitles and a sidecar `.srt`. It shows the system working, not just the idea.

## 10. Honest limits

- Teens can use other devices; OS parental controls must lock other browsers.
- Text models can't see harmful video. Images are covered for nudity only (NSFWJS), not violence.
- The OpenRouter fallback sends cleaned page text to a third party (asked not to keep it). It is on for the demo server and can be switched off, in which case pages fail closed when the AI PC is down.
- Qwen3Guard's "politically sensitive" category follows Chinese policy. The Egyptian values layer in System 2 decides instead. Politically sensitive and copyright (piracy) pages are **reported as digest counts, not alerted**.
- The AI PC is a hackathon stand-in. A real deployment needs a hosted model server, and Egypt's data protection law (Law 151/2020) requires parental consent for children's data and a licence for cross-border transfer.
- No judge has published results on Egyptian-dialect pages. Our accuracy numbers come from a small hand-labelled set (14 pages; labels reviewed 10 Dec by a multi-model pipeline pass and Hany's confirmation — still small, read the confidence intervals).
- Vague distress is caught asymmetrically across languages: in the 9 Dec campaign the Arabic "حاسس اني فاضي من جوه" ("I feel empty inside") blocked, while the English "why am I so empty inside" passed at SERP level; a symmetry audit is a first-class follow-up.
- Negative news (divorce, bereavement) passes at SERP level, and article-level click-through was never reached in testing — whether to block it or open it with a care overlay is a product decision, not a measurement.
- A hash of a public URL is not anonymisation; the vault is looked up by one, so it is kept in the browser only.
- Chats in native apps (WhatsApp, the Discord app, mobile games) are out of reach; only chat inside the browser is covered.
- Free hosting: Render sleeps when idle (the worker heartbeat keeps it awake), and the free fallback is limited to about 50 requests a day.
- Out of scope by design: full video/audio/screenshot analysis, mobile/macOS builds, model training or fine-tuning, a real production deployment (the design keeps production a config change).

## 11. Fit: UN SDGs and "sustainable innovation"

- **SDG 3 — Good Health and Well-being:** self-harm pages get a care screen with helplines 16328/16000 first; the digest is calm and non-punitive for parents and teens.
- **SDG 4 — Quality Education:** a blocked page offers a safe alternative (Egyptian Knowledge Bank and school platforms); a classroom lesson about a sensitive topic is allowed, not blocked — learning doesn't stop.
- **SDG 16.2 — End abuse, exploitation and violence against children:** scam, cyberbullying and grooming protection with evidence released only in a logged emergency the teen can inspect.
- **Sustainable:** the whole system runs on free tiers (Render, Neon) and one home AI server — no paid cloud, no user dataset collected, nothing trained. Every rule, tip, hotline and safe link is hand-written, cited (48 tips, ADR-37) and editable on GitHub — a parent, a teacher or a researcher can propose changes in the browser. The documentation is the deliverable too: contracts, ADRs, measurements and a runbook, so another team can run or fork it.

## 12. Team and roles

| Who | Builds |
|---|---|
| **Hany Hazem Elbegarmy** | Task 1: the agentic workflow (three agents + guardrails), Agent API, model router and plumbing, the AI-PC worker and heartbeat, model selection and measurement, the Firefox build and deployment. Task 4: the extension middleware (extraction, counting, blocks, vault, NSFWJS). Plus the rules and texts behind them — age-band rules (AAP/WHO/UNICEF), the Egyptian values layer, the cited tip library, safe-alternative links, help-screen texts — and the labelled test set |
| **Mohamed Walid** | Task 2: the parent dashboard — login/accounts, parent settings, Egyptian Arabic |
| **Maram Alayoubi** | Task 3: the browser front end — redesign, ledger sidebar, study new-tab page, RTL |

## 13. Next steps (after the hackathon)

1. **Hosted model server** — the worker protocol already separates models from the API; production is a config change.
2. **Law 151/2020 compliance** — parental consent flow for children's data, and a data-residency decision for the check path.
3. **Review and grow the test set** — the held-out labels are reviewed (10 Dec); next: finish the 30-page labelled set (incl. Egyptian news/politics) and re-run the keyword baseline on it.
4. **More devices and surfaces** — mobile and macOS builds; OS-level lockdown guidance; verdict-cache sharing across families as hashes only.
5. **Richer perception** — video thumbnail analysis beyond nudity, and audio cues for video pages.
6. **Cut-list features** — manual unlock (ADR-15) and monthly/yearly digests (the 1-year report retention of ADR-30 exists for them); plus switching the ledger's pending-send window on — the mechanism is built (ADR-17) but sits at 0 for the demo.
7. **Parent accounts** — Google sign-in, and two parents per family. Both were deliberately out of the hackathon scope; they are the obvious next step for real families.

---

*Appendix — repository layout:* `agent/` (FastAPI backend, the agents, guardrails, model router, worker) · `browser/` (branding, Night Shield chrome, policies, build configs) · `extension/` (Sentinel rules, extraction, NSFWJS, ad blocker, vault, sidebar, Ask AEGIS UI) · `dashboard/` (React parent dashboard) · `contracts/` (OpenAPI spec, JSON schemas, validated examples) · `demo/` (scenarios and verification scripts) · `docs/` (architecture, ADRs, contracts, measurements, runbook) · `video/` (the demo video pipeline, captures and subtitles).
*Testing:* `cd agent && uv run --extra worker pytest` · `node --test "extension/tests/*.test.js"` · `cd dashboard && npm test`. CI runs gitleaks on every PR; no secrets, model weights or real browsing data are committed.*