# Runbook

## Local stack on the AI PC (everything on one machine)

```
browser mock ──HTTP──▶ Agent API :8200 ◀──WS── worker ──HTTP──▶ Strata :8181 (Qwen4) + llama-server :8182/:8183 (judges)
                        (SQLite)                    │            :8182 (judge 1)
                                                    │            :8183 (judge 2)
                                                    └─ injection guard (ONNX, CPU)
```

### 1. Install (once)

```bash
cd agent
uv sync --extra worker            # API + worker deps (no torch)
cp .env.example .env              # then fill in secrets
```

### 2. Start the models

```bash
agent/scripts/run_models.sh
```

It starts the two judges as `llama-server` processes from `~/projects/llama.cpp` (commit `1579b02`) on the RTX 3060, then Qwen4 with **Strata** (`~/ai-models/Strata-new`, v0.2.28, engine 0.1.74) alone on the RTX 4070 Ti at 256K context with 3 slots and `STRATA_YIELDS_MAX=64` (ADR-29). All bind to `127.0.0.1` and the script waits until each `/health` is OK. Strata: stop with `strata launch --stop`, status `strata launch --status`, engine log `~/.local/state/strata/launch/ud-q5_k_xl-256k.engine.log`. `QWEN4_BACKEND=llamacpp` starts the old llama.cpp Qwen4 instead. `STRATA_YIELDS_MAX` needs a one-line local patch to Strata: after `git pull` / `setup.sh --update` in `~/ai-models/Strata-new`, reapply it with `git -C ~/ai-models/Strata-new apply ~/projects/AEGIS-Browse/agent/scripts/strata-yields-max.patch` (the script warns if it is missing). Strata needs `jsonschema` in its venv to check `json_schema` answers (`~/ai-models/Strata-new/terminal/.venv/bin/python -m pip install jsonschema`). Model paths and ports come from env (`AEGIS_MODELS_DIR`, `QWEN4_PORT`, …). Logs: `/tmp/aegis-models/*.log` (warnings only, no prompts).

With `QWEN4_BACKEND=llamacpp`: Qwen4 loads in ~18 s and takes ~13 GB of VRAM with `--n-cpu-moe 24 -ts 9,12`.

### 3. Start the API and the worker

```bash
cd agent
uv run uvicorn aegis.api.main:app --port 8200 --no-access-log
uv run python -m worker.main          # dials ws://127.0.0.1:8200/v1/worker
```

Check: `curl localhost:8200/v1/health` shows `worker: online` and each model `up`.

**Start at login (the live AI PC):** two user services in `agent/scripts/systemd/` start the models (`run_models.sh`, after the model disk is mounted) and the worker (restarted 5 s after any exit). They start at login, not at boot (no linger), because the model disk is mounted by the desktop.

```bash
systemctl --user link agent/scripts/systemd/aegis-models.service agent/scripts/systemd/aegis-worker.service
systemctl --user enable --now aegis-models aegis-worker
journalctl --user -u aegis-worker -f      # "connected to wss://..."
```

A crashed judge is not restarted by itself: `systemctl --user restart aegis-models`.

### 4. Try it

```bash
uv run python -m mocks.fake_browser   # replays test pages through /v1/classify
uv run pytest
```

All 8 demo scenarios (brief B14), PASS/FAIL each: `uv run python -m mocks.demo` (local), or against Render with `--base https://aegis-agent-1qo0.onrender.com --env-file render.env --key-file <device key file> --device <id> --family <id> --resilience` (`--resilience` stops the local `aegis-worker` for scenario 7; the device must be `is_demo` for the reset). Parent view without Task 2 (local only, mints a dev parent token): `uv run python -m mocks.fake_dashboard --regenerate` prints stats, the digest, alerts and the ledger. Held-out evaluation (ADR-26): `uv run python eval/run.py --set heldout --reset` (see `agent/eval/README.md`). Regenerate the shared contract files after changing `contracts.py`: `uv run python scripts/export_contracts.py`.

## Ports used on the AI PC

| Port | What |
|---|---|
| 8181 | Qwen4-35B-A3B on Strata (System 2, Digest; also the owner's local agent) |
| 8182 | Judge 1 Qwen3Guard-Gen-4B |
| 8183 | Judge 2 Nemotron 3.5 Content Safety |
| 8200 | Agent API (local dev only) |

Ports 8000, 8010, 8080, 8090 and 11434 are already used by other software on this PC.

## Render + Neon (Sunday)

- Render: one web service, root `agent/`, Python 3.12 (`.python-version`), start `uvicorn aegis.api.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log`. **Exactly one process** (the worker registry lives in memory).
- Neon: Frankfurt (`aws-eu-central-1`), use the **`-pooler`** connection string as `DATABASE_URL`.
- Secrets go only in Render's environment settings: `WORKER_TOKEN`, `PARENT_JWT_SECRET`, `EVIDENCE_KEY`, `ADMIN_TOKEN`, `DATABASE_URL`, `OPENROUTER_API_KEY`.
- Worker on the AI PC: set `AEGIS_SERVER_WS=wss://aegis-agent-1qo0.onrender.com/v1/worker` and the same `WORKER_TOKEN`.
- Before recording: hit `/v1/health` to wake Render (cold start ~1 min); don't deploy during takes.

**Live (6 Dec 2026):** Render workspace **AEGIS** (its own 750 free hours; card on file), service `aegis-agent` (srv-dcam6agu01pc73dm14v0), free plan, Frankfurt, https://aegis-agent-1qo0.onrender.com, auto-deploy **off** (deploy by hand from the dashboard). Build `cd agent && pip install uv && uv sync --frozen --no-dev --extra postgres`, start `cd agent && .venv/bin/uvicorn ... --workers 1`; env also sets `PYTHON_VERSION=3.12.8` and `UV_PYTHON_DOWNLOADS=never` (a uv-downloaded Python would live outside the kept build dir). Neon project `aegis-browse` (quiet-cloud-19441709), aws-eu-central-1, PG 17, compute fixed at 0.25 CU (no autoscaling), 6 h history. Secrets are in Render env and in the gitignored `agent/render.env`. `GLOBAL_CLASSIFY_PER_DAY=1500` is set in Render env. The first service (`aegis-agent-pe8s` in "My Workspace", srv-dcakkbnlk1mc73ak79vg) is **suspended**, not deleted. `TEST_DATABASE_URL=<postgres url> uv run pytest` runs the suite on Postgres; **never point it at Neon prod** (it drops all tables).

**Free-tier budget (checked 6 Dec 2026).** Neon has no card: it suspends instead of billing. The Render AEGIS workspace **has a card**, so only outbound bandwidth past 5 GB ($0.15/GB) and build minutes past 500 ($5/1,000) could bill; the global classify cap keeps bandwidth at ≤ ~3.5 GB.
| Limit | Free allowance | Our use |
|---|---|---|
| Render instance hours | 750 h/month per workspace | AEGIS has its own workspace: awake 24/7 while the worker is connected = ~744 h, fits. Free instances never bill for hours; past 750 h they suspend. |
| Render outbound bandwidth | 5 GB/month per workspace, then $0.15/GB if a card is on file | Measured (see measurements.md, egress section): 15–65 KB per checked page. `GLOBAL_CLASSIFY_PER_DAY=1500` caps the worst case at ~3.5 GB/month; a realistic month is ~0.1–0.8 GB. |
| Render build minutes | 500/month | ~1–2 min per manual deploy |
| Neon compute | 100 CU-h/month per project | 0.25 CU × hours awake; 24/7 would be 180 CU-h, so the compute must scale to zero when idle (5 min, fixed on Free). **Verified 6 Dec:** it suspends with the API's idle pooled connections open, and the next request resumes it (~1 s) |
| Neon storage / egress | 1 GB / 5 GB per month | ~1 KB/day/device of reports; egress well under 1 GB |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Strata: "too little free VRAM for the prompt path" | Another program holds the 4070 Ti, or the context is too big: 512K does not fit next to the desktop; use 256K (`QWEN4_CONTEXT`) |
| Strata slow (~240 tok/s on long prompts) | The judges or another model share its card. Judges belong on the 3060 (`JUDGE_DEV=CUDA1`) |
| `unknown pre-tokenizer type: 'qwen4'` | Wrong llama.cpp (LM Studio's is too old). Use `~/projects/llama.cpp/build/bin/llama-server` |
| HTTP 500 "Conflicting thinking settings" | Sent `reasoning_effort` without `enable_thinking:false` (llama.cpp #33743). The worker always sends `chat_template_kwargs: {enable_thinking: false}` |
| Every page blocked "can't check" | Worker offline and fallback off. Check `/v1/health`, then the worker log and `run_models.sh` |
| First check very slow (~10 s) | Cold model. The worker warms every model before saying `hello`; wait for it |
