#!/usr/bin/env bash
# Starts the three llama.cpp servers on the AI PC (localhost only, request logging minimal).
# Paths/ports come from env so another machine is a config change. See docs/runbook.md.
set -euo pipefail

LLAMA_SERVER="${LLAMA_SERVER:-$HOME/projects/llama.cpp/build/bin/llama-server}"
MODELS="${AEGIS_MODELS_DIR:-/run/media/hani/data/ai-models}"
LOGS="${AEGIS_LOG_DIR:-/tmp/aegis-models}"
mkdir -p "$LOGS"

# -lv 2: warnings and errors only, so prompts are never written to the log files.
COMMON=(--host 127.0.0.1 --no-webui -lv 2 -fa on)

start() {  # name port args...
  local name=$1 port=$2; shift 2
  if curl -sf "http://127.0.0.1:$port/health" >/dev/null; then echo "$name already up on :$port"; return; fi
  nohup "$LLAMA_SERVER" "${COMMON[@]}" --port "$port" "$@" >"$LOGS/$name.log" 2>&1 &
  echo "$name starting on :$port (log $LOGS/$name.log)"
}

# System 2 / Digest / Escalation: Qwen4-35B-A3B. Experts of 24 of 41 layers stay in RAM (measured fit).
start qwen4 "${QWEN4_PORT:-8181}" \
  -m "$MODELS/qwen4-35b-a3b/UD-Q5_K_XL/Qwen4-35B-A3B-UD-Q5_K_XL-00001-of-00002.gguf" \
  -ngl 999 --n-cpu-moe "${QWEN4_N_CPU_MOE:-24}" -ts "${QWEN4_TS:-9,12}" -c 16384 --parallel 2

# Harm judge 1 (Alibaba) and harm judge 2 (NVIDIA, Gemma base): both pinned to the 4070 Ti.
start judge1 "${JUDGE1_PORT:-8182}" -m "$MODELS/guards/gguf/Qwen3Guard-Gen-4B.Q6_K.gguf" \
  -dev CUDA0 -ngl 999 -c 8192 --parallel 2
start judge2 "${JUDGE2_PORT:-8183}" -m "$MODELS/guards/gguf/Nemotron-3.5-Content-Safety.Q6_K.gguf" \
  -dev CUDA0 -ngl 999 -c 8192 --parallel 2

for p in "${QWEN4_PORT:-8181}" "${JUDGE1_PORT:-8182}" "${JUDGE2_PORT:-8183}"; do
  until curl -sf "http://127.0.0.1:$p/health" >/dev/null; do sleep 1; done; echo ":$p ready"
done
