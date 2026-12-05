# Runbook

## Local stack on the AI PC (everything on one machine)

```
browser mock ──HTTP──▶ Agent API :8200 ◀──WS── worker ──HTTP──▶ llama-server :8181 (Qwen4)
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

It starts three `llama-server` processes from `~/projects/llama.cpp` (commit `1579b02`, the first build that loads Qwen4), bound to `127.0.0.1`, and waits until each `/health` is OK. Model paths and ports come from env (`AEGIS_MODELS_DIR`, `QWEN4_PORT`, …). Logs: `/tmp/aegis-models/*.log` (warnings only, no prompts).

Measured: Qwen4 loads in ~18 s and takes ~13 GB of VRAM with `--n-cpu-moe 24 -ts 9,12`.

### 3. Start the API and the worker

```bash
cd agent
uv run uvicorn aegis.api.main:app --port 8200 --no-access-log
uv run python -m worker.main          # dials ws://127.0.0.1:8200/v1/worker
```

Check: `curl localhost:8200/v1/health` shows `worker: online` and each model `up`.

### 4. Try it

```bash
uv run python -m mocks.fake_browser   # replays test pages through /v1/classify
uv run pytest
```

## Ports used on the AI PC

| Port | What |
|---|---|
| 8181 | Qwen4-35B-A3B (System 2, Digest) |
| 8182 | Judge 1 Qwen3Guard-Gen-4B |
| 8183 | Judge 2 Nemotron 3.5 Content Safety |
| 8200 | Agent API (local dev only) |

Ports 8000, 8010, 8080, 8090 and 11434 are already used by other software on this PC.

## Render + Neon (Sunday)

- Render: one web service, root `agent/`, Python 3.12 (`.python-version`), start `uvicorn aegis.api.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log`. **Exactly one process** (the worker registry lives in memory).
- Neon: Frankfurt (`aws-eu-central-1`), use the **`-pooler`** connection string as `DATABASE_URL`.
- Secrets go only in Render's environment settings: `WORKER_TOKEN`, `PARENT_JWT_SECRET`, `EVIDENCE_KEY`, `ADMIN_TOKEN`, `DATABASE_URL`, `OPENROUTER_API_KEY`.
- Worker on the AI PC: set `AEGIS_SERVER_WS=wss://<app>.onrender.com/v1/worker` and the same `WORKER_TOKEN`.
- Before recording: hit `/v1/health` to wake Render (cold start ~1 min); don't deploy during takes.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `unknown pre-tokenizer type: 'qwen4'` | Wrong llama.cpp (LM Studio's is too old). Use `~/projects/llama.cpp/build/bin/llama-server` |
| HTTP 500 "Conflicting thinking settings" | Sent `reasoning_effort` without `enable_thinking:false` (llama.cpp #33743). The worker always sends `chat_template_kwargs: {enable_thinking: false}` |
| Every page blocked "can't check" | Worker offline and fallback off. Check `/v1/health`, then the worker log and `run_models.sh` |
| First check very slow (~10 s) | Cold model. The worker warms every model before saying `hello`; wait for it |
