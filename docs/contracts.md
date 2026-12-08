# API contract v2.1 (Task 1 ↔ Tasks 2, 3, 4)

**Source of truth:** the Pydantic models in [`agent/aegis/contracts.py`](../agent/aegis/contracts.py) and the example payloads in [`contracts/examples/`](../contracts/examples/). The live OpenAPI spec is at `/openapi.json` on the running API. This page lists the endpoints and **what changed from the brief (v2.0)**. Everything here is a proposal until Task 2 and Task 4 agree; reply in the PR.

Rules for every endpoint:
- HTTPS + JSON, base path `/v1`, timestamps ISO 8601 UTC, ids UUIDv4.
- Every request carries `schema_version: "2.1"`. A different **major** version gets `422 {"supported": ["2"]}`.
- Request bodies reject unknown fields (`422`). Clients must ignore unknown response fields.
- Errors never echo your input back.

## Auth

| Principal | Header | Used by |
|---|---|---|
| Device | `Authorization: Bearer <device_key>` | browser / extension (T3, T4) |
| Parent | `Authorization: Bearer <JWT>` (HS256, claim `family_id`) | dashboard (T2) |
| Worker | `Authorization: Bearer <WORKER_TOKEN>` | AI PC worker only |

The server takes `device_id` from the device key. A parent can only reach devices in their family. A `device_id` that doesn't belong to you returns 404.

## Endpoints

| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `/v1/pair/start` | browser, no auth | → `{device_id, device_key, code, expires_at}`. Key works after the parent confirms. 10/min per client IP (ADR-31) |
| GET | `/v1/pair/status` | device | `pending` / `active` + family display name |
| POST | `/v1/pair/confirm` | parent | `{code, consent_version}` only: code 8 chars (any case), consent_version 1–20 chars; anything else → 422; 10/min per client IP (ADR-31) |
| GET | `/v1/device/config` | device | **new**: age band, `language`, allowlist, extra blocks, strictness, `policy_key`, `config_etag` |
| POST | `/v1/classify` | device | check one unknown page before it opens |
| POST | `/v1/reports/daily` | device | upsert today's counts; response carries `config_etag` |
| POST | `/v1/vault/release` | device | upload one vault entry after break-glass |
| POST | `/v1/ask` | device | "Ask AEGIS" online-safety helper; 10/min and 50/day per device; never stored |
| GET | `/v1/ledger` | device | "What My Parent Sees" |
| GET | `/v1/parent/ledger?device_id` | parent | same entries, word for word, as the teen sees |
| POST | `/v1/ledger/{entry_id}/note` | device | teen note; can't delete entries |
| GET | `/v1/stats?device_id&period&date` | parent | numbers only, no AI |
| GET | `/v1/digest?device_id&period` | parent | reads only (generated on report upload) |
| POST | `/v1/digest/regenerate` | parent | demo |
| GET | `/v1/alerts?device_id` | parent | `summary` (template text), `audit_entry_id` (the alert's ledger entry) |
| GET | `/v1/alerts/{id}/evidence` | parent | audited on every read |
| GET | `/v1/settings/{device_id}` | parent | current settings |
| PUT | `/v1/settings/{device_id}` | parent | writes a `settings_change` ledger entry |
| GET | `/v1/health` | anyone | `{worker: online/offline, models, openrouter}` |
| POST | `/v1/admin/demo-reset/{device_id}` | admin token | demo devices only |
| POST | `/v1/admin/fallback` | admin token | `{enabled: bool}`: OpenRouter off/on in the running process only (demo scenario 7); returns `{openrouter: state}` |
| WS | `/v1/worker` | worker | AI PC dials out |

## `POST /v1/classify`

Call it **only** for the committed top-level document (after redirects; no iframes; on pushState only if the cleaned path changed) that is not allowlisted, not blocked by Sentinel, not in the category lists, and not in your local verdict cache.

Request (abridged; see `contracts/examples/classify.request.json`):

```json
{
  "schema_version": "2.1",
  "request_id": "uuid",
  "page": {
    "domain": "example.com",
    "path": "/articles/[id]/healthy-eating",
    "title": "…", "meta_description": "…", "headings": ["…"],
    "main_text": "Readability text, max 12,000 chars",
    "img_alt": ["…"], "lang": "ar", "kind": "article | chat | other",
    "text_total_chars": 18450
  },
  "image_signals": { "images_checked": 14, "blurred": 0,
    "classes": {"Neutral": 13, "Drawing": 1, "Sexy": 0, "Porn": 0, "Hentai": 0},
    "video_thumbs_checked": 2, "video_thumbs_flagged": 0 },
  "context": {
    "recent_categories": ["education", "health"],
    "repeat_visit_count": 0,
    "sensitive_input": { "card_like_field_filled": false }
  }
}
```

Response:

```json
{
  "schema_version": "2.1",
  "request_id": "uuid",
  "verdict": "allow | block",
  "label": "safe | controversial | unsafe | unknown",
  "categories": ["scam"],
  "severity": "none | low | medium | high | severe",
  "reason_code": "scam_pattern",
  "decided_by": "cache | judges | system2 | fallback | rule",
  "judges": [{"model": "qwen3guard-gen-4b", "label": "unsafe", "category": "scam_candidate"}],
  "injection_detected": false,
  "count_only": false,
  "save_to_vault": true,
  "vault_key": "sha256(domain|masked_path)",
  "redirect": {"links_key": "scam"},
  "help_screen": {"show": true, "text_key": "scam_care", "hotlines": []},
  "escalation": {"fired": false, "alert_id": null},
  "cache": {"key": "hex", "ttl_s": 0},
  "latency_ms": 820
}
```

### Changes from v2.0

| Change | What Task 4 does |
|---|---|
| `verdict: need_more_text` **removed** (ADR-11) | Send up to 12,000 chars in one call; the server reads more itself |
| `profile.age_band` **removed** from the request (ADR-20) | Get settings from `GET /v1/device/config`; the server uses stored settings |
| Cache key comes from the server (ADR-13) | Store verdicts under `cache.key`. Respect `ttl_s`; `0` = don't cache (severe, chat, fallback, fail-closed) |
| `vault_key` added (ADR-14) | Key vault entries by it; count `repeat_visit_count` on the vault entry (prior attempts at this severe page) |
| Vault entries store **cleaned** domain + masked path and a ≤300-char Readability snippet (ADR-15) | Never `location.href`, never input/textarea values |
| Chat senders replaced by `User A`, `User B` (ADR-24) | Do this before sending `kind: chat` |
| `429 {reason: "rate_limited"}` (ADR-23: 20/min, 500/day, 2 at once per device) | Show it differently from "can't check" |
| **Client timeout 15 s → fail closed in the browser** (ADR-12) | Timeout / 5xx / network error → "We can't check this page right now" |
| `decided_by: fallback`, `reason_code` added | Display only |

Fail-closed response: `verdict: block, label: unknown, decided_by: rule, reason_code: checker_unavailable`.

## `POST /v1/reports/daily`

Same as v2.0 (B3.4), plus `local_cache_hits` and `list_hits` (so the cache-share number comes from the browser's counts, not server telemetry). Send every **10 min** (was 15) with `final: false`, once at day end with `final: true`. Response: `{"config_etag": "…", "accepted": true}`.

## `POST /v1/vault/release`

```json
{"schema_version": "2.1", "alert_id": "uuid", "vault_key": "hex",
 "url": "scam-site.example/claim/[id]", "snippet": "≤300 chars of page text"}
```

Accepted only for an open alert of your device with a matching `vault_key`. The server masks emails and card-like numbers.

## `POST /v1/ask` ("Ask AEGIS")

```json
{"schema_version": "2.1", "question": "Is this site safe? It says I won free Robux",
 "page": {"domain": "free-robux.example", "path": "/claim"}}
```

`question` 1–500 chars; `page` is optional and is domain + cleaned path only (the server drops any `?query`/`#fragment` again). Response (`contracts/schemas/AskResponse.json`):

```json
{"kind": "answer", "text": "No. Sites that promise free Robux …", "hotlines": []}
```

- `kind`: `answer` (System 2 text: plain text, at most 120 words), `refused` (off-topic or harmful: the hand-written `ask_refused` text), `help` (self-harm: the hand-written `self_harm_help` text plus `hotlines`). Show `text` as **text, never HTML**.
- Scope: online safety only (is a link/site/message safe, scams, privacy, bullying, why a page was blocked), in the device's `age_band` and `language` (prompt `agent/aegis/prompts/ask.v1.txt`).
- Guardrails: the question is cleaned (emails, cards, phones masked), then goes through the harm judges and the injection detector before System 2; the answer goes through the judges again and is replaced by `ask_refused` if any judge says unsafe. Worker only: never sent to OpenRouter.
- Errors: `429 {"detail": {"reason": "rate_limited"}}` (10/min, 50/day per device, its own budget, apart from classify; `ASK_PER_MIN`, `ASK_PER_DAY`), `503 {"detail": {"reason": "assistant_unavailable"}}` (judges or System 2 down, ~8 s timeout).
- Privacy: the question and answer are never stored or logged; only a daily count (`daily_counters`, name `ask`).

## Task 2 endpoints

`/v1/stats`, `/v1/digest`, `/v1/ledger`, `/v1/alerts`, `/v1/settings` keep the v2.0 shapes (B4.1–B4.6) with these additions:
- Digest `areas[].change` strings are written by code (numbers are always correct); `sentences` contain no numbers. Status `red` = handed off to Escalation. New fields: `tip.source`, `differs_from_rules` (where the model overrode the rule suggestion), `guard_failures`, `alert_ids`. `GET /v1/digest` answers 404 until a digest exists for that period.
- `contracts/` is generated from the code: `cd agent && uv run python scripts/export_contracts.py` writes `openapi.json`, `schemas/`, `categories.json` and `examples/` (real responses, fake models); `tests/test_contracts.py` checks every example.
- Ledger entries have `send_at`; `status` is computed (`pending_send` until `send_at`).
- Alerts' `summary` comes from a template (`agent/aegis/config/alert_templates.yaml`, key = `summary_key` = `family.rule`) in the settings `language`, re-rendered on every read (ADR-32). `audit_entry_id` is the alert's ledger entry. The evidence endpoint's `snippet_untrusted_page_text` must be shown labelled as *page text (untrusted)*. Shapes: `contracts/schemas/Alerts.json`, `AlertEvidence.json`, examples `alerts.json`, `alert.evidence.json`.
- Evidence is kept 30 days (was 90), then its status becomes `expired` (evidence statuses: `pending_upload`, `released`, `none` for a Digest pattern alert, `expired`). Daily reports and digests are kept 1 year (ADR-30).
- `manual_unlock` is still accepted in settings but does nothing: manual unlock was cut (ADR-15).
