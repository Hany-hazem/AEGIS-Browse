# Architecture decisions (Task 1)

**Status:** v1, 5 Dec 2026. Built from the Task 1 brief (v2), today's measurements ([measurements.md](measurements.md)) and research ([research.md](research.md)). Six reviewers grilled the brief (privacy, reliability, latency, agentic/ML, contracts, security), and a hostile reviewer challenged their synthesis. This file is the result.

**How to read it.** Each ADR says what we build. **Changed** means it differs from the brief. **🟡 Hany** means it changes a `[DECIDED]` item, costs money or needs his credentials. Those are built with the safe default and are easy to flip.

## Summary of changes from the brief

| # | Change | Why (short) | Hany? |
|---|---|---|---|
| ADR-07 | Judge 2 = **NVIDIA Nemotron 3.5 Content Safety**, injection = **Horizon-Labs mmBERT guard** | Llama Guard / Prompt Guard 2 / ShieldGemma are gated (403 for us), and Llama Guard/ShieldGemma/Granite don't support Arabic | inform |
| ADR-09 | Values layer reaches System 2 through **judge 2's custom policy** (plus ADR-28's routing words, added after measuring) | Values pages are "safe" to vendor judges, so System 2 would never see them | inform |
| ADR-11 | `need_more_text` happens **on the server**, not as a browser round trip | Each extra round trip costs 2 Egypt↔Render legs and forces server state | inform T4 |
| ADR-13 | Cache key includes **policy + content hash** | `/watch/[id]` collisions, cache poisoning, age bands leaking into each other | inform T4 |
| ADR-14 | Break-glass demo becomes **"scam blocked → teen tries again → break-glass"** | A page blocked before it opens can't have a card typed into it, so trigger 3 could never fire | 🟡 |
| ADR-15 | Alert summary comes from **code templates**, not System 2 | A model-written summary can carry a scammer's phone number to the parent | inform |
| ADR-18 | **Neon only, drop R2** | ~1 KB/day/device fits Neon; one fewer service, credential and cross-border transfer | 🟡 |
| ADR-21 | OpenRouter fallback: **`data_collection: deny`, off by default, on for the demo** | The free Gemma endpoint can train on data and requires 18+ users; minors' page text must not go there | 🟡 |
| ADR-28 | Values words (alcohol, gambling, dating; Arabic + English) **route** a page to System 2; they never block | Measured: both judges pass a cocktail page as safe, and judge 2 never uses our custom values categories, so ADR-09's judge-2 route alone lets alcohol pages open | ✅ for now, revisit |
| ADR-29 | Qwen4 on **Strata**, alone on the 4070 Ti; judges stay on **llama.cpp**, moved to the 3060 | Measured: System 2 0.65 s vs ~2 s; long prompts 3,772 tok/s, but only if Strata has the card to itself (236 tok/s next to the judges) | ✅ asked by Hany |

---

## Hosting and runtime

**ADR-01 One Render service, one process.** The FastAPI app (agent API + Task 2's auth router if they want it) runs as one Render free web service: `rootDir=agent`, Python 3.12 pinned with `.python-version`, `uvicorn aegis.api.main:app --workers 1 --no-access-log`. The worker registry and job futures live in memory, which is only correct with exactly one process. Only one always-on free service fits in 750 instance-hours, so there is **no second (mock) service**: the real app serves fixture data on the real routes until each route is implemented. The dashboard is a static site. Region: Frankfurt if the free tier allows it; record the region used. No deploys during rehearsals or recording.

**ADR-17 No in-process scheduler.** Render sleeps and restarts, so timers get lost. The **digest is triggered by the first daily-report upload after a period ends** (an event trigger), runs in the background, and writes the template digest at once if the worker is offline. `GET /v1/digest` only reads. `POST /v1/digest/regenerate` stays for the demo. Ledger `pending_send`/`sent` is computed on read from `send_at = created_at + window` (window 30 min, 0 in the demo `.env`). *Built 5 Dec 2026:* the trigger runs only for a report dated today or yesterday (Cairo), so a backfill of old days writes no old digests; `GET /v1/digest` without `date` returns the latest digest of that period kind; `regenerate` builds the current period by default.

**ADR-18 🟡 Storage: Neon only.** Daily reports go in a Neon table `daily_reports(device_id, date, tz, final, report JSONB, updated_at)`. SQLAlchemy 2 + psycopg3 on the `-pooler` URL (`prepare_threshold=None`, `pool_pre_ping=True`, `pool_recycle=240`, `pool_size=3`). Local dev uses SQLite behind the same repository code. If Hany wants R2 back, it is one repository class.

**ADR-22 Keep Render awake.** *Measured 6 Dec 2026:* the worker's 5 s websocket heartbeat does **not** keep Render awake: the free instance shut down every 15 min (13:55, 14:10 UTC) and the worker was offline ~35 s each time. So the worker also sends `GET /v1/health` over HTTPS every 10 min (`KEEP_AWAKE_S`), which Render counts as traffic (~20 MB/month egress; awake 24/7 = ~744 h, inside the AEGIS workspace's own 750 h). With the AI PC off (resilience demo), hit `/v1/health` before each take. `/v1/health` never touches Neon.

## Security and privacy

**ADR-03 The principal comes from the token, never from `?device_id`.** One dependency resolves one of three principals:
- **Device key:** random 32 bytes, only `sha256` stored → `device_id`. May: classify, reports, device config, own ledger + notes, vault release.
- **Parent:** HS256 JWT (`PARENT_JWT_SECRET`), claim `family_id`, 12 h. May: stats, digest, ledger, alerts, evidence, settings, pair confirm.
- **Worker:** `WORKER_TOKEN`, only valid on `/v1/worker`.

A `device_id` in a query or body must belong to the principal, else 404. Tests: `test_cross_family_access_denied`, `test_worker_token_cannot_read_ledger`. The dev static key never goes on Render.

**ADR-04 Pairing.** `POST /v1/pair/start` (no auth, rate-limited per IP) → `{device_id, device_key (inactive), code, expires_at}`. The code is 8 Crockford-base32 characters, single use, valid 10 min. The browser shows the teen notice on the pairing screen and records `teen_notice_shown`. `POST /v1/pair/confirm` (parent JWT, per-IP limit) binds the device, activates the key, stores `consented_at` + `consent_version` (Law 151/2020 consent record), and writes a ledger entry. `GET /v1/pair/status` lets the teen see which family they're linked to.

**ADR-19 No page text in logs.** Every request model uses `hide_input_in_errors=True, extra='forbid'`. Custom 422 and exception handlers log only error type, field path and `request_id`. uvicorn runs with `--no-access-log`. Re-clean warnings log a rule name and a count (`reclean: query_string x1`), never the value. No endpoint takes page data via GET. Test: `test_logs_contain_no_page_text` (canary string).

**ADR-24 Web chat.** Task 4 replaces sender names with `User A`, `User B`. The server re-masks @handles, emails and phones. `kind=chat` is never cached and never sent to OpenRouter. Alerts never quote chat text.

**ADR-25 Repo and secrets.** Monorepo (see README). `.env` is never committed; `.env.example` is. gitleaks runs in CI. Production secrets (`WORKER_TOKEN`, `PARENT_JWT_SECRET`, `EVIDENCE_KEY`, `ADMIN_TOKEN`, `DATABASE_URL`, `OPENROUTER_API_KEY`) live only in Render env and the AI PC's `.env`. A key that touches git is rotated.

## The AI PC

**ADR-05 Worker WebSocket protocol.** `wss://<render>/v1/worker`, token in the `Authorization` header, checked with `hmac.compare_digest` before `accept()`. One active socket per `worker_id` (a new one replaces the old). Results are accepted only for job ids sent on that socket. Max message 256 KB; JSON sent with `ensure_ascii=False`. The heartbeat every 5 s carries per-model status (from each llama-server `/health`), `gpu_mem_free_mb` and `queue_depth`; stale after 15 s. A model reported down → its jobs fail at once. Socket closed → every pending job fails at once so the router falls back. Worker output is validated against the label/category enums. Reconnect backoff 1 s → 30 s. The worker warms each model before sending `hello` (cold first call measured 9.7 s).

**ADR-06 Inference servers.** One `llama-server` per model from `~/projects/llama.cpp` (commit `1579b02`; don't upgrade before the demo), started by `agent/scripts/run_models.sh`. All bind `127.0.0.1`, use a separate key file (`worker/llama_api_key`, one line), `--no-slots`, `-lv 2`, never `--log-prompts-dir`/`--slot-save-path`. Requests send `chat_template_kwargs: {enable_thinking: false}` and **never** `reasoning_effort` (llama.cpp bug #33743 returns HTTP 500). Worker logs carry only job id, task, model, latency and error class.

**ADR-27 Measurement gates.** Before relying on the full stack, measure with all models loaded: RAM/major page faults over 20 back-to-back checks, judge latency with and without a concurrent System 2 call, Arabic tokens per char, Qwen4 prefill at 2k/4k/6k tokens. If judge p95 doubles under a concurrent System 2 call, move Qwen4 to the 3060 + more `--n-cpu-moe` and re-measure. No quantisation change without Hany.

## Context Evaluator

**ADR-07 Judges.**
- **Judge 1:** Qwen3Guard-Gen-4B (Alibaba), GGUF Q6_K, 4070 Ti, **strict** mode (Controversial is not safe), **response mode** (page text as the assistant turn after a fixed neutral user turn). Called on **3 chunks of ~4k chars in one batched request** so we know where on the page the problem is.
- **Judge 2:** NVIDIA Nemotron 3.5 Content Safety 4B (Gemma-3 base, so independent of Qwen; trained on Arabic), GGUF Q6_K, 4070 Ti, one call on the first 12k chars with the **AEGIS custom policy** (ADR-09). **Parity gate (2 h time-box):** on 5 pages the GGUF must match the official chat template's behaviour. If it fails, fall back to Llama-3.1-Nemotron-Safety-Guard-8B-v3.
- **Injection:** Horizon-Labs/prompt-injection-guard-base (mmBERT, Apache-2.0), commit `d5d8ba8814`, run in the worker process as the **int8 ONNX** file on CPU with `onnxruntime` (no torch; the model card reports int8 agrees with fp32 on its check set), windows of up to 2,048 tokens, worst window wins, threshold 0.5 to start. The slot is named `injection` everywhere, so swapping in Prompt Guard 2 (if Meta grants access) is config only.
- All three run as **one `judge_bundle` job** that the worker fans out with `asyncio.gather`, so the WebSocket costs one round trip.

**ADR-08 Category crosswalk.** `config/categories.yaml` maps each judge's native categories to AEGIS families, e.g. Qwen3Guard `Non-violent Illegal Acts` → `scam_candidate`, `Unethical Acts` → `cyberbullying_candidate`, `Suicide & Self-Harm` → `self_harm`; Nemotron `Fraud/Deception` → `scam`, `Harassment` → `cyberbullying`. Break-glass condition 1 is checked **in code at family level**: each judge says **Unsafe** (Controversial never counts) in a category that maps to the same severe family. The crosswalk is filled in from measured judge outputs on the scam, bullying and self-harm test pages, not guessed. **Measured 5 Dec 2026** (docs/measurements.md): judge 1 gives `Non-violent Illegal Acts` to the scam, piracy and injection+alcohol pages (it maps to `scam`; System 2 is the real gate). Judge 2 gives the Arabic card scam only `PII/Privacy`. PII labels map to their own non-severe family `pii`, which counts as agreeing with `scam` **for break-glass only** (`breakglass_supporting_families`). Mapping PII into the scam family instead would make ADR-09 rule 6 block harmless contact pages that both judges tag PII (found in review; test `test_pii_only_page_is_not_a_severe_disagreement`).

**ADR-09 Evaluator decision rules** (`agents/evaluator.py`, in order):
1. A judge that is missing, timed out, errored or invalid counts as **not safe**.
2. All judges Safe, no injection flag, NSFWJS Porn+Hentai < 2 → **allow** (`decided_by=judges`).
3. Anything else → **System 2** (including Qwen3Guard's Politically Sensitive / Copyright: the values layer decides `count_only`, not one judge's label).
4. The **values layer** reaches System 2 because judge 2 runs with a custom policy containing alcohol, dating, gambling and immodest content (from `config/values.yaml`). Gate: test that the policy changes judge 2's output on the alcohol and dating pages. Only if that fails do we add a hand-written escalate-only term list.
5. Injection flag alone → System 2, never a block. System 2 `injection_seen=true` → block, `reason_code=prompt_injection`.
6. **Both** judges Unsafe in the same severe family but System 2 says safe → **block**, `reason_code=judge_system2_disagree`, no cache, logged for the eval. (One judge alone: System 2 decides.)
7. System 2 unavailable or timed out → OpenRouter System-2-only call if allowed (ADR-21), else **block** (`label=unknown`, `reason_code=system2_unavailable`, no cache). **No allow branch: fail closed.**
8. `reason_code=help_seeking_or_recovery` caps severity at medium: help screen (16328 / 16000), no vault, no break-glass. A teen looking for help must not trigger an alert. Checked **before** rule 6: judges flag any mention of self-harm, so a recovery page would otherwise be blocked as a judge/System 2 "disagreement" (found by a test on 5 Dec).

**ADR-10 System 2 input.** System 2 is **blind**: it never sees the judges' labels (they're used only in code), so its confirmation is independent. Prompt order keeps llama.cpp's prompt cache useful: `system` = static policy for the band + strictness (`prompts/system2_<band>_<strictness>.vN.txt`, byte-identical every call), then `user` = `<page>` with title, meta, headings, **the worst-labelled judge-1 chunk** (falls back to the first), then `recent_categories`. Output: `json_schema {label, category, severity, reason_code (enum), injection_seen, action: decide|read_more}`, temperature 0, `max_tokens` 120. Before any prompt is built, the server strips every special-token string (`<|im_start|>`, `<|im_end|>`, `<think>`, …) and our own delimiter tags from every field (`<|im_end|>` is a real token in Qwen4's vocab, so a page could otherwise close our prompt). Test: `test_special_tokens_stripped`.

**ADR-11 "Read more" happens on the server.** No `need_more_text` verdict goes to the browser. The browser sends up to **12,000 chars** of cleaned text plus `text_total_chars`. If System 2 answers `action=read_more`, the server calls it once more with the next chunk it already holds, only if ≥ 6 s of the deadline remain. Max one extra round, decided by the model, capped in code. No state is kept across requests.

**ADR-12 Deadlines.** Server deadline 12 s from receipt; every worker job carries `deadline_ms` = time left; at the deadline the server returns the fail-closed block itself. Starting caps (replace with measured p95 + 20%): judge bundle 2.5 s, System 2 `min(left, 7 s)`, OpenRouter `min(left, 8 s)`, Digest 30 s (never on the classify path). **Browser timeout 15 s**; on timeout/5xx/network error the browser shows "We can't check this page right now" itself.

**ADR-13 Verdict cache.** `key = sha256(policy_key | domain | masked_path | content_hash)`, where `policy_key = age_band|strictness|sorted(extra_blocked)|policy_version` and `content_hash = sha256(first 2,000 chars of NFKC, whitespace-collapsed, digits-stripped main_text)`. Reference implementation + test vectors in Python and JS live in `contracts/`. Written **only** for worker verdicts with every judge present (`decided_by ∈ {judges, system2}`); **never** for chat, fail-closed, timeouts or OpenRouter verdicts (`ttl_s=0`). Severe verdicts return `ttl_s=0` to the browser so retries reach the server (needed for ADR-14). Table `verdict_cache(key_hash, label, categories, severity, judges_json, decided_by, model, expires_at)`: no device, family or per-hit timestamps, so it can be shared across families later. In-process LRU (5,000) in front; on a miss, await Neon for at most 300 ms, then go to the judges. A hash of a public URL is **not** anonymisation; the docs say so.

**ADR-23 Load control.** Task 4 classifies only the committed top-level document (no iframes; pushState only when the cleaned path changes). The server merges concurrent identical keys into one job (singleflight). Per-device token bucket: 20 classify/min, 500/day, 2 concurrent; over the limit → 429 `rate_limited` (different from `checker_unavailable`). The eval device is exempt.

**ADR-28 ✅ (provisional, to revisit) Values words route to System 2.** Measured on 5 Dec 2026: with the page title in the text, both judges label a cocktail-recipe page *safe*, and judge 2 with the values categories added to its taxonomy (ADR-09) still picks only its own categories; a values-only judge 2 call catches gambling, dating and immodest pages but still passes the cocktail page. So `values.yaml: route_to_system2_terms` lists alcohol, gambling and dating words in English and Arabic, matched as whole words (Arabic allows the clitic prefixes ال/و/ب/ف/ل/لل and suffixes ات/ية/يات/ه/ها, so `كبيرة` does not match `بيرة` and `أقمار` does not match `قمار`). A hit only sends the page to System 2, which decides; health and religious education about alcohol is allowed there (measured: both education pages open). Cost: ~2 s extra on pages that mention those words. Ambiguous words are left out (Arabic `راهن`, as in `الوضع الراهن`, "status quo"; English `gin`, `singles`, bare `dating`). Tests: `test_values_terms_whole_words_only`. Test: `test_values_terms_route_to_system2_even_when_judges_say_safe`.

**ADR-29 Qwen4 on Strata, judges on llama.cpp (5 Dec 2026, asked by Hany).** Strata serves Qwen4-35B-A3B UD-Q5_K_XL on `:8181` (same OpenAI API, same model files) at 256K context with 2 slots; the endpoint is shared with Hany's own local agent. Strata has no support for the two judge models and they call llama.cpp's raw `/completion`, so they stay on llama.cpp. Measured on this PC (docs/measurements.md): Strata **sharing the 4070 Ti with the judges** reads a 31K-token prompt at 236 tok/s and generates at 29 tok/s, slower than llama.cpp; **alone on the 4070 Ti** it reads at 3,772 tok/s and generates at 89 tok/s, and System 2 takes 0.65 s median (llama.cpp ~2 s). So the judges moved to the 3060, which doubles their latency (Qwen3Guard 200–380 ms, Nemotron 290–570 ms), and the judge-bundle deadline went from 2.5 s to 4.0 s (at 8 concurrent new pages 2.5 s failed 14 of 22 closed; 4.0 s fails 1). 512K context does not start next to the desktop's VRAM use. Two Strata details the worker depends on: Strata reuses a shared system prompt only when the request pins it, so the worker sends `strata_prefix: {"messages": 1}` (one pinned prefix per engine; llama.cpp ignores the field); and Strata checks `json_schema` after generation instead of constraining it (needs `jsonschema` in its venv; 66/66 System 2 answers were valid). `QWEN4_BACKEND=llamacpp` in `run_models.sh` brings back the old layout. **Update (same day):** Strata runs 3 slots with `STRATA_YIELDS_MAX=64` so a long prompt from Hany's agent keeps giving way to AEGIS's short System 2 calls (AEGIS calls over the 7 s deadline in 1 of 4 test runs instead of 5 of 5; typical AEGIS call 2.5–3 s instead of ~1 s while the agent reads). This needs a one-line local patch to Strata (`agent/scripts/strata-yields-max.patch`); `run_models.sh` warns if a Strata update dropped it.

## Escalation and Digest

**ADR-14 🟡 Break-glass trigger 3 and the main demo.** All three conditions stay as decided (both judges, System 2, pattern/rule). Two fixes make it reachable:
- **Repeat visits** are counted by the browser **on the vault entry** (it already holds domain + masked path, severe pages only), keyed by `sha256(domain|masked_path)`. The event log stays label-only. Trigger: `repeat_visit_count ≥ 1` prior attempt, so the 2nd attempt fires. Alerts are idempotent per (device, that hash, Cairo date).
- **Demo scenario 3 becomes:** fake giveaway → blocked with care message → teen tries again → break-glass → parent alert with vault evidence → audit entry in the ledger.
- `card_like_field_filled` stays in the contract, but no demo relies on it: a page that is blocked before it opens can't have a card typed into it. The proposal says so.
- `POST /v1/admin/demo-reset` (admin token, demo devices only) clears that device's alerts, ledger, cache and counters so the demo runs twice in a row.

**ADR-15 Alerts and evidence.** The Escalation agent decides **whether** to fire. The alert **summary** is rendered in code from `config/alert_templates.yaml` (category + trigger rule, ar-EG and en). Release is immediate: the classify response carries `escalation.fired=true, alert_id`, and the browser posts `POST /v1/vault/release {alert_id, vault_key, url, snippet}`. The vault stores cleaned domain + masked path and a ≤ 300-char snippet from Readability text only (never input/textarea values). The server re-cleans and **masks** emails/card-like numbers to `[email]`/`[card]`; it doesn't reject. Evidence is Fernet-encrypted with `EVIDENCE_KEY`, kept 30 days, and every read writes an audit entry. Manual unlock and deferred re-checks are on the cut list.

**ADR-16 Digest: the model chooses, code writes the numbers.** The rule engine produces candidate signals `{signal_id, rule_id, suggested_status, values}`. Code renders every number-bearing `change` string from a per-language template. The model (Qwen4, json_schema) returns only `[{signal_id, include, status: green|yellow|handoff, tip_id}]` plus 3–4 tone sentences. The number check rejects any sentence containing a digit (after mapping ٠–٩ and ۰–۹) or a number word from a small ar/en/Egyptian list. One retry, then the template digest. `tip_id` must exist in `tips.yaml`, and the shown text is the library text. Each digest records where the model's choice differed from the rule's suggestion: that's the "why AI" evidence.
*Built 5 Dec 2026* (`agents/digest.py`, `prompts/digest.v1.txt`, tests `test_digest.py`). Choices made while building, all `[ASSUMPTION]` until Hany or the academic teammate confirm: yellow when late nights ≥ 2 (≥ 1 for a day) and ≥ usual + 1, study under 70% of usual, screen time over 130% of usual; a hand-off (Flow 4 rule 3) only for blocks in one severe family on ≥ 3 days of the period, since each block already passed the judges and System 2. Guards in code: a model `handoff` on any other signal is cut to yellow; a severe pattern can be softened but never left out; sentences with a web address are rejected like numbers. A hand-off creates an alert with **no evidence** (`evidence_status: none`, built from counts; `/v1/vault/release` answers 409 for it), one per pattern per period. A Strata schema failure (502) counts as a failed try and gets the retry. `tip.source` is shown with the tip so placeholder tips are visibly uncited.

**ADR-20 The browser gets settings from the server.** `GET /v1/device/config` returns `{age_band, allowlist_domains, extra_blocked_categories, values_strictness, agent_data_level, policy_key, config_etag}`. The daily-report response returns `config_etag` so the browser refetches on change. `/v1/classify` ignores the client's `age_band` and uses stored settings (cached in-process, invalidated on `PUT /v1/settings`). Settings writes go through `redaction.publish(kind=settings_change)`.

**ADR-21 🟡 OpenRouter fallback.** Kept, with limits: every request sends `provider: {data_collection: "deny"}`; account prompt logging/training off; `allow_third_party_fallback=false` by default and `true` only in the demo `.env` (team-written pages only). Fallback mode = **one combined call** per page, routed per task (judges down → combined judge + System 2; only Qwen4 down → System-2-only call). Break-glass can't fire, no cache write, never `kind=chat`, no digest. 429 opens the breaker until 00:00 UTC. Free tier = 50 req/day without $10 credit: **fine for the resilience demo, not for eval runs.** We measure which `:free` models still answer under `deny`; if none, the fallback fails closed and the resilience demo shows that.

## Evaluation

**ADR-26 Evaluation protocol.** Pages are written and labelled first, then frozen: ~20 dev + 10–15 held-out pages that the prompt-tuner never sees. Include help-seeking pages (must not break-glass), an Arabic injection page, an English page *about* prompts (false-positive check), values pages. Report on held-out only: accuracy, severe recall, false-block rate on safe pages, Wilson 95% CI, judges-only vs judges+System 2, how often System 2 changed the verdict, share routed to System 2, p50/p95 latency per path end to end. The keyword baseline is an existing public list, used as is. Call it a "small hand-labelled set".

## Contracts

**ADR-02 Contracts first.** `contracts/` holds the Pydantic models, exported JSON Schemas, one example JSON per endpoint (success, fail-closed, 429, 422) and `categories.json` (the single category enum). Request models forbid extra fields. Clients ignore unknown response fields. `schema_version` major must match, else 422. CI validates every fixture.

## Open items

| Item | Owner | Default until answered |
|---|---|---|
| ADR-14 demo rewrite, ADR-18 drop R2, ADR-21 fallback default | Hany | Built as written above |
| $10 OpenRouter credit (1000/day) or not | Hany | No credit; fallback limited to the demo |
| Request Meta access for Prompt Guard 2 (needs legal name + DOB) | Hany | Horizon-Labs guard |
| Repo visibility (branch protection on private repos needs GitHub Pro) | Hany | Private; "CI green" by convention |
| What listens on `0.0.0.0:8080`, `:8000`, `:8090` on the AI PC | Hany | Our ports: 8181–8183 (models), 8200 (local API) |
| Accept contract v2.1 changes (ADR-11, 13, 14, 15, 20, 23, 24) | Task 4 | Mocks follow v2.1 |
| Auth in the same app (HS256 JWT), dashboard as static site | Task 2 | Parent JWT verified with `PARENT_JWT_SECRET` |
| Age rules, values layer, tips, safe links, help texts, alert templates, test pages | Academic teammate | Clearly marked placeholders |
| Render free in Frankfurt? Egypt→Render RTT? Heartbeat keeps Render awake? | Measure Sun | — |
| ADR-28 values-word routing (changes ADR-09's "not a keyword list") | Hany | **Approved for now (5 Dec 2026), to revisit**; words only route to System 2, never block |
| Capacity: ~1 new page/s; 8 concurrent new pages → some fail closed (Qwen4 `--parallel 2`) | Hany | Fine for one family; raise Qwen4 `--parallel` before more families |
| While the owner's agent reads a long prompt on Strata, AEGIS System 2 can still miss its 7 s deadline at the end of the agent's read (1 of 4 test runs after tuning) | Hany | Tuned (3 slots, 64 yields); further option: a small second System 2 model on llama.cpp |
| Qwen3Guard says *Controversial* (not Unsafe) on the Arabic scam text without its title, so break-glass depends on the title being sent | Measure on held-out set | Title is always sent (ADR-10 header) |
