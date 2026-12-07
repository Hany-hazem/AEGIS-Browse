# AEGIS-Browse architecture (Task 1 view)

AEGIS-Browse is a safety browser for Egyptian teens that **checks unknown pages with AI before they open**, keeps **only labels and counts**, and gives parents a **calm digest**. Specific evidence reaches a parent **only in a logged emergency the teen can see**.

It is **three AI agents on deterministic guardrails**:

| Component | AI? | Owner |
|---|---|---|
| Sentinel guardrails (blocklists, category lists, permissions) | No | Task 4 |
| **Context Evaluator**: checks each unknown page before it opens | Yes | Task 1 |
| Redaction gate, number check, ledger/audit | No (code) | Task 1 |
| **Digest**: decides what is worth telling the parent | Yes | Task 1 |
| **Escalation**: decides whether break-glass fires | Yes | Task 1 |

Decisions and their reasons: [decisions.md](decisions.md). Numbers: [measurements.md](measurements.md). API: [contracts.md](contracts.md).

## 1. System overview

For the video and the proposal: [diagrams/system-overview.html](diagrams/system-overview.html) (interactive, exports PNG/SVG; source `diagrams/system-overview.json`, made with Archify).

```mermaid
flowchart LR
  subgraph PC["Teen's Windows PC"]
    B["AEGIS browser<br/>(Firefox build, T3)"]
    X["Built-in extension (T4)<br/>Sentinel rules · Readability text<br/>NSFWJS · event log (labels, 7 d)<br/>encrypted vault (severe, 14 d)"]
    B --- X
  end

  subgraph R["Render free: FastAPI (T1 + T2 auth)"]
    API["/v1 API<br/>classify · reports · digest · stats<br/>ledger · alerts · vault · settings · pair"]
    AG["Agents<br/>Evaluator · Digest · Escalation"]
    GR["Guardrails (code)<br/>re-clean · publish() · number check"]
    RT["Model router<br/>breakers · deadlines · fail closed"]
    REG["Worker registry<br/>(in memory, 1 process)"]
    API --> AG --> RT --> REG
    AG --> GR
  end

  DB[("Neon Postgres<br/>accounts · pairing · settings<br/>daily_reports · ledger · audit<br/>alerts · verdict_cache")]
  OR["OpenRouter :free<br/>(fallback, demo server only)"]
  D["Parent dashboard (T2)<br/>static site"]

  subgraph AI["AI PC (hackathon stand-in)"]
    W["worker (Python)<br/>dials out · heartbeat 5 s<br/>injection guard on CPU"]
    J1["llama-server :8182<br/>Judge 1 Qwen3Guard-Gen-4B"]
    J2["llama-server :8183<br/>Judge 2 Nemotron 3.5 CS"]
    Q["Strata :8181<br/>Qwen4-35B-A3B<br/>System 2 · Digest"]
    W --> J1 & J2 & Q
  end

  X -- "HTTPS JSON<br/>cleaned text, daily counts" --> API
  API -- "verdict + keys only" --> X
  W -- "WSS, outbound only" --> REG
  RT -. "fallback" .-> OR
  GR --> DB
  D -- "HTTPS, parent JWT" --> API
```

Nothing listens on the home network: the AI PC **dials out** to Render. Model servers bind `127.0.0.1` only.

## 2. Context Evaluator: `/v1/classify`

```mermaid
sequenceDiagram
  autonumber
  participant X as Extension (T4)
  participant A as Agent API (Render)
  participant C as Cache (LRU → Neon ≤300 ms)
  participant W as Worker (AI PC)
  participant J as Judges + injection
  participant S as System 2 (Qwen4)

  X->>X: Sentinel / allowlist / category list / local cache?<br/>known → open or block, no server call
  X->>A: POST /v1/classify (cleaned domain+path, ≤12k chars text)
  Note over X: shows "Checking this page..."<br/>browser timeout 15 s → fail closed
  A->>A: validate · re-clean · strip special tokens<br/>load stored settings → policy_key
  A->>C: key = sha256(policy|domain|path|content_hash)
  alt cache hit
    C-->>A: label, judges
  else miss
    A->>W: judge_bundle job (deadline_ms)
    W->>J: in parallel: Judge 1 (3 chunks), Judge 2 (custom policy), injection (512-tok chunks)
    J-->>W: labels + native categories
    W-->>A: result (one WS round trip)
    alt all safe, no injection, no heavy NSFW
      A->>A: allow (decided_by=judges)
    else anything else
      A->>W: system2 job (blind: no judge labels)
      W->>S: json_schema, thinking off, temp 0
      S-->>W: {label, category, severity, reason_code, action}
      opt action = read_more and ≥6 s left
        A->>W: system2 again with next chunk (once)
      end
      W-->>A: verdict
      A->>A: decision rules (ADR-09): disagree → block · help-seeking cap<br/>politics/piracy → count_only · severe → vault + Escalation
    end
    A->>C: write (worker verdicts only, never chat/fallback/fail-closed)
  end
  A-->>X: verdict, label, keys (links_key, help text_key), escalation
```

**Fail closed:** worker stale and fallback off (or exhausted) → `block / unknown / checker_unavailable`. Known-safe and cached-safe sites keep opening because they never reach this endpoint.

**Breakers (ADR-33):** the router keeps one breaker each for the worker judges, the worker LLM and OpenRouter. 3 real failures (timeout, worker error, OpenRouter 5xx) within 60 s open it for 30 s, so a hung but heartbeating model costs one deadline per page only until it trips; while open that path is skipped at once (judges/digest fail closed or use the template, System 2 goes to the fallback if allowed).

### Decision rules (ADR-09)

```mermaid
flowchart TD
  S([judge_bundle result]) --> M{any judge missing,<br/>timed out or invalid?}
  M -- yes --> S2
  M -- no --> A{all Safe + no injection<br/>+ NSFW below limit?}
  A -- yes --> ALLOW[allow · cache]
  A -- no --> S2[System 2]
  S2 --> U{System 2 answered?}
  U -- "no (one worker retry first,<br/>not after a timeout)" --> F{fallback allowed?}
  F -- yes --> OR[OpenRouter System-2-only<br/>no cache · no break-glass]
  F -- no --> BLK[block · unknown · system2_unavailable]
  U -- yes --> I{injection_seen?}
  I -- yes --> BI[block · prompt_injection]
  I -- no --> D{both judges Unsafe, same severe family,<br/>System 2 says safe?}
  D -- yes --> BD[block · judge_system2_disagree · no cache]
  D -- no --> V[apply System 2 verdict]
  V --> H{help_seeking_or_recovery?}
  H -- yes --> HS[help screen · severity ≤ medium · no vault]
  H -- no --> CO{news_politics / piracy?}
  CO -- yes --> CNT[count_only · open/block per values.yaml]
  CO -- no --> SEV{severity = severe?}
  SEV -- yes --> VAULT[save_to_vault · Escalation check]
  SEV -- no --> OUT[allow / block]
```

## 3. Escalation (break-glass)

```mermaid
sequenceDiagram
  autonumber
  participant T as Teen's browser
  participant A as Agent API
  participant E as Escalation agent
  participant L as Ledger + audit
  participant P as Parent dashboard

  T->>A: classify (fake giveaway)
  A-->>T: block · scam · severe · save_to_vault · ttl_s=0
  T->>T: vault stores cleaned domain+path + ≤300-char snippet
  Note over T: teen tries the page again
  T->>A: classify (repeat_visit_count = 1)
  A->>E: trigger check
  E->>E: 1. both judges Unsafe in "scam" family?<br/>2. System 2 confirms?<br/>3. repeat visit or fixed rule?
  alt all three hold (and worker path, not fallback)
    E->>L: alert + audit entry (template summary, no model text)
    A-->>T: escalation.fired, alert_id, help_screen (hotlines from config)
    T->>T: care message first
    T->>A: POST /v1/vault/release (that one entry)
    A->>A: re-clean · mask [email]/[card] · encrypt
    A->>P: alert with evidence (every read audited)
    L-->>T: "What My Parent Sees" shows the release
  else not met
    E-->>A: no alert · label counted · vault entry expires in 14 d
  end
```

## 4. Daily reports → Digest

```mermaid
flowchart LR
  EL["Browser event log<br/>labels only, 7 d"] -->|"plain code counts"| DR["POST /v1/reports/daily<br/>every 10 min, final at day end"]
  DR --> T[("daily_reports<br/>JSONB, Neon")]
  DR -->|"first upload after a period ends"| DG
  subgraph DG["Digest agent (background)"]
    ST["stats + teen's own baseline<br/>(4 weeks, code)"] --> RE["rule engine (code)<br/>age-band rules + values layer<br/>→ candidate signals"]
    RE --> LLM["Qwen4 chooses: include? status?<br/>tip_id · 3-4 sentences (no numbers)"]
    LLM --> G1{"number check:<br/>no digits / number words"}
    G1 -- fail twice --> TPL["template digest (code)"]
    G1 -- ok --> G2{"tip_id in library?"}
    G2 -- no --> TPL
  end
  G2 -- yes --> PUB["redaction.publish()<br/>→ ledger (pending_send → sent)"]
  TPL --> PUB
  PUB --> TEEN["Teen sidebar ledger"] & PAR["Parent dashboard<br/>(same text, word for word)"]
```

Numbers in the digest are always written by code from templates. The model only decides what to say, the tone and the tip.

## 5. What data goes where

```mermaid
flowchart LR
  subgraph Browser
    PT["page text + domain/path<br/>(cleaned)"]
    QS["query strings · fragments<br/>form input"]
    LB["labels / counts"]
    EV["evidence (severe only)"]
  end
  PT -->|"checked, never stored"| SRV["Render"] -->|"never logged"| AIPC["AI PC models"]
  PT -.->|"fallback only, demo server"| ORF["OpenRouter"]
  QS -->|"never leaves"| X(("✕"))
  LB -->|"daily report"| SRV2["Neon: daily_reports"] -->|"Digest, counts only"| PARENT["Parent"]
  EV -->|"only after break-glass, re-cleaned, encrypted"| ALERT["Neon: alerts"] --> PARENT
```

| Data | Browser | Render | AI PC / OpenRouter | Parent |
|---|---|---|---|---|
| Cleaned page text + domain/path | extracted | passes through, **never stored or logged** | checked, not logged | never |
| Query strings, fragments, form input | stay in browser | rejected/stripped | never | never |
| Labels / categories | event log, 7 days | in daily reports | — | as counts |
| Verdict cache | copy (by key) | key hash → label, no device/family | — | never |
| Evidence (URL + snippet) | encrypted vault, 14 days | only after break-glass, encrypted, 30 days | — | only after break-glass |

## 6. AI PC layout (measured)

| Process | Port | Device | Memory |
|---|---|---|---|
| Qwen4-35B-A3B UD-Q5_K_XL (System 2, Digest), **Strata**, 256K, 3 slots, `STRATA_YIELDS_MAX=64` (ADR-29 update) | 8181 | 4070 Ti alone; experts streamed from locked RAM | ~11.6 GB VRAM, ~36 GB RAM |
| Judge 1 Qwen3Guard-Gen-4B Q6_K, llama.cpp | 8182 | 3060 | ~4.6 GB VRAM |
| Judge 2 Nemotron 3.5 Content Safety Q6_K, llama.cpp | 8183 | 3060 | ~3.9 GB VRAM |
| Injection guard (mmBERT, int8 ONNX, onnxruntime) | in worker | CPU | ~1.5 GB RSS (measured) |
| Local Agent API (dev only) | 8200 | CPU | — |

On Render the same API code runs, and the worker connects to `wss://<app>.onrender.com/v1/worker` instead of `ws://127.0.0.1:8200/v1/worker`. Moving to a hosted model server is a config change (`models.yaml` endpoints).

## 7. Known limits (say these in the proposal)

Proposal-ready text, with the measured numbers: [proposal_task1.md](proposal_task1.md).

- Teens can use other devices; OS parental controls must lock other browsers.
- Text models can't see harmful video; images are covered for nudity only.
- The OpenRouter fallback sends cleaned page text to a third party, and the free Nemotron it uses needs `data_collection: allow` (the provider may train on it). So it is on only for the Render demo server, which sees team-written pages only, and off by default elsewhere; with a non-`deny` provider the code also offers it to demo devices only, so a real teen's device fails closed instead (ADR-21).
- Qwen3Guard's "politically sensitive" follows Chinese policy; the Egyptian values layer in System 2 decides instead.
- The AI PC is a stand-in; real deployment needs a hosted model server, parental consent and a cross-border licence under Law 151/2020.
- No judge has published results on Egyptian-dialect web pages; our numbers come from a small hand-labelled set.
- A hash of a public URL is not anonymisation.
- Native-app chats (WhatsApp, Discord app) are out of reach.
