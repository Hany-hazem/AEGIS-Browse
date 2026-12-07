# Proposal text: agents, privacy, models, limits (Task 1 draft)

> Draft for the written proposal (due Thu 10 Dec 2026). Each section can be pasted in as is or shortened.
> Every number comes from [measurements.md](measurements.md); anything not yet measured is marked **not measured**.
> Diagrams: [architecture.md](architecture.md).

## 1. What AEGIS does

AEGIS is a browser for Egyptian children and teens that checks each unknown page **before it opens**.
It keeps only **labels and counts** of what the teen did, never the pages themselves.
Parents get a calm daily or weekly digest in Egyptian Arabic or English instead of a list of URLs.
Specific evidence reaches a parent only in a logged emergency ("break-glass"), and the teen sees exactly what was shared, in the same ledger the parent sees.

## 2. Where the AI is, and why it is needed there

We use rules wherever rules work: blocklists, study lists, phishing feeds, the card-number check, URL cleaning, label counting.
AI is used only for three decisions that rules can't make. Each is made by an agent that chooses its own next step.

| Agent | The decision it makes | What it does on its own |
|---|---|---|
| **Context Evaluator** | Is this unknown page safe for this age band, under Egyptian family values? | Checks the cache and the lists first. Runs **two independent harm judges** and an injection detector. **Reads more of the page when unsure**, then **escalates to System 2** (a 35B reasoning model), which decides against the written AEGIS policy (age-band rules plus an Egyptian values layer). Records which model decided. |
| **Digest** | What is worth telling the parent this period, and how? | Compares the period with **the teen's own normal pattern**, not with other children. Decides what to say and what to leave out, picks the tone per area (all good / gentle nudge / hand-off to Escalation), and picks tips from a fixed library. No scores. A code check rejects any number not in the data, and any guess at the teen's gender, then asks for one retry. |
| **Escalation** | Is this an emergency that justifies showing a parent specific evidence? | Fires only when **both judges and System 2** agree on a severe family (scam, self-harm, cyberbullying, grooming) **and** there is a pattern: a repeat visit, or a card number typed on a scam page. Then it shows the teen help first (Egyptian helplines 16328 and 16000), pulls that one page from the browser's encrypted vault, alerts the parent, and writes an audit entry the teen can read. |

**Why not a chatbot?** No one asks AEGIS anything. It watches for situations, decides on its own when to read more, when to escalate, and when to involve a parent. It acts within guardrails written as code, not as prompts.

## 3. Privacy by design

- **Analyse first, redact second.** A page is judged, then only its label is kept. The server never stores page text, the query string, form input or the full URL. Only the domain and a masked path are sent; ids and emails are replaced.
- **The parent sees counts, not pages.** The daily signal report from the browser holds labels and counts only. Its counting rules are shared code, tested in the browser and on the server.
- **Evidence only in an emergency.** Severe pages are kept **in the teen's browser**, encrypted (AES-GCM, non-extractable key) for 14 days. The server never holds them unless break-glass fires, and then for that one page only.
- **One ledger for both.** Every release is written to an audit ledger. The teen's view and the parent's view are the same list.
- **Chats are masked.** On a chat page only the last 30 messages are checked. Every sender name is replaced by "User A/B/C", also inside the messages. The vault keeps no chat text.
- **Images stay local.** Images are scored by NSFWJS inside the browser; only counts per class leave the device.
- **Fail closed.** If no judge can be reached, the page stays covered with a "we can't check this page right now" screen. It never opens unchecked.

## 4. Models and where they run

| Role | Model | Where |
|---|---|---|
| Harm judge 1 | Qwen3Guard-Gen-4B (Q6_K) | AI PC, RTX 3060, llama.cpp |
| Harm judge 2 | Nemotron 3.5 Content Safety (Q6_K) | AI PC, RTX 3060, llama.cpp |
| Injection detector | mmBERT prompt-injection guard (int8 ONNX) | AI PC, CPU |
| System 2, Digest (the model picks signals and tone) | Qwen4-35B-A3B (UD-Q5_K_XL) | AI PC, RTX 4070 Ti (Strata) |
| Images | NSFWJS MobileNetV2 + TensorFlow.js | the teen's browser |
| Fallback (judges + System 2 only) | free Nemotron 3.5 Super on OpenRouter, reasoning off; on for the demo server only (team-written pages), since free models now need `data_collection: allow` (ADR-21) | OpenRouter |

The Agent API (FastAPI) runs on Render's free tier, with Postgres on Neon's free tier.
The AI PC **dials out** to the API over a WebSocket heartbeat, so no home port is opened.
If the AI PC is off, the fallback model covers the judges and System 2 only; the digest falls back to the template digest, and **break-glass can't fire** (it needs two independent judges).
Alert summaries are code templates (`config/alert_templates.yaml`, ADR-15/ADR-32), with no model-written text.
If nothing can judge, pages fail closed.
Moving to a hosted model server is a configuration change.

## 5. Measured results

| | Result | Source |
|---|---|---|
| Accuracy, held-out set (14 frozen pages, Arabic + English) | AEGIS **14/14** (95% CI 78–100%); judges alone 11/14; severe recall 4/4; false blocks 0/6 | measurements.md, 7 Dec. Labels still to be reviewed |
| Accuracy vs a keyword filter (LDNOOBW en + ar, as is) | on the held-out set: keyword filter **6/14**, severe recall **0/4** (it blocked nothing); AEGIS 14/14. The brief's 30-page set is not built | measurements.md, 7 Dec |
| Average check time | judges-only path p50 0.52 s; System 2 path p50 1.24 s; cache hit 1–6 ms. On Render from Cairo, a homework page opens in 0.6–0.7 s | measurements.md, 5 and 7 Dec |
| Share of pages answered from the cache | **68%** (27 of 40) from the server cache in a 40-visit, 13-page browsing session; mean **257 ms** per request, cache hits included | measurements.md, 7 Dec |
| Demo scenarios | On Render **8/8**, twice in a row (OpenRouter off, older checks). With the stronger checks on Render after the Nemotron fallback (8 Dec): **7/8** twice; scenario 7 passes; scenario 2's verdict is right but came from the fallback because Strata was busy with another agent's long prompt | measurements.md, 7 Dec |
| Browser extension end to end (headless Firefox against Render) | **17/17**: pairing, help screens, break-glass, vault release, list block, cache, images, chat, daily report | extension/README.md, 7 Dec |

## 6. Honest limits

- Teens can use other devices; OS parental controls must lock other browsers.
- Text models can't see harmful video. Images are covered for nudity only (NSFWJS), not violence.
- The OpenRouter fallback sends cleaned page text to a third party (asked not to keep it). It is on for the demo server and can be switched off, in which case pages fail closed when the AI PC is down.
- Qwen3Guard's "politically sensitive" category follows Chinese policy. The Egyptian values layer in System 2 decides instead.
- The AI PC is a hackathon stand-in. A real deployment needs a hosted model server, and Egypt's data protection law (Law 151/2020) requires parental consent for children's data and a licence for cross-border transfer.
- No judge has published results on Egyptian-dialect pages. Our accuracy numbers come from a small hand-labelled set; read the confidence intervals.
- A hash of a public URL is not anonymisation; the vault is looked up by one, so it is kept in the browser only.
- Chats in native apps (WhatsApp, the Discord app, mobile games) are out of reach; only chat inside the browser is covered.
- Free hosting: Render sleeps when idle (we ping it every 10 minutes) and the free fallback is limited to about 50 requests a day.
