#!/usr/bin/env bash
# Starts the AI PC's model servers (localhost only). See docs/runbook.md and ADR-29.
#   System 1 judges: llama.cpp on the RTX 3060 (ports 8182, 8183).
#   System 2 / Digest: Qwen4-35B-A3B on Strata, alone on the RTX 4070 Ti (port 8181), 256K context,
#   3 slots, shared with the owner's own local agent. QWEN4_BACKEND=llamacpp falls back to llama.cpp.
# Paths/ports come from env so another machine is a config change.
set -euo pipefail

LLAMA_SERVER="${LLAMA_SERVER:-$HOME/projects/llama.cpp/build/bin/llama-server}"
STRATA_DIR="${STRATA_DIR:-$HOME/ai-models/Strata-new/terminal}"
MODELS="${AEGIS_MODELS_DIR:-/run/media/hani/data/ai-models}"
QWEN4_DIR="$MODELS/qwen4-35b-a3b/UD-Q5_K_XL"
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

# Harm judges (Alibaba, NVIDIA) on the RTX 3060. The judges see ONLY that card: llama.cpp opens every visible GPU
# at start, and with Strata filling the 4070 Ti (15.5 of 16.4 GB) that alone crashed judge 2 with CUDA out of memory
# (6 Dec 2026). CUDA numbers cards fastest first, like nvidia-smi here: 1 = 3060; inside the judges it is CUDA0.
JUDGE_GPU="${JUDGE_GPU:-1}"
JUDGE_DEV="${JUDGE_DEV:-CUDA0}"
(
  export CUDA_VISIBLE_DEVICES="$JUDGE_GPU"
  start judge1 "${JUDGE1_PORT:-8182}" -m "$MODELS/guards/gguf/Qwen3Guard-Gen-4B.Q6_K.gguf" \
    -dev "$JUDGE_DEV" -ngl 999 -c 8192 --parallel 2
  start judge2 "${JUDGE2_PORT:-8183}" -m "$MODELS/guards/gguf/Nemotron-3.5-Content-Safety.Q6_K.gguf" \
    -dev "$JUDGE_DEV" -ngl 999 -c 8192 --parallel 2
)
for p in "${JUDGE1_PORT:-8182}" "${JUDGE2_PORT:-8183}"; do
  until curl -sf "http://127.0.0.1:$p/health" >/dev/null; do sleep 1; done; echo ":$p ready"
done

QWEN4_PORT="${QWEN4_PORT:-8181}"
if curl -sf "http://127.0.0.1:$QWEN4_PORT/health" >/dev/null; then
  echo "qwen4 already up on :$QWEN4_PORT"
elif [ "${QWEN4_BACKEND:-strata}" = strata ]; then
  # Strata's launcher numbers cards like nvidia-smi: --gpu 0 = 4070 Ti. Sharing that card with the judges
  # cut long-prompt reading from ~3,800 to ~240 tok/s, so it gets the card alone (measured, ADR-29).
  # 512K does not fit next to the desktop's VRAM use; 256K does. --no-tui returns once it serves.
  # 3 slots + STRATA_YIELDS_MAX=64: a long prompt from the owner's agent keeps giving way to AEGIS's short
  # System 2 calls, and the 3rd slot gives the paused read somewhere to wait. Measured (ADR-29): calls over the
  # 7 s deadline in 1 of 4 runs instead of 5 of 5. STRATA_YIELDS_MAX needs a one-line local patch to Strata
  # (scripts/strata-yields-max.patch); a Strata update can drop it.
  if ! grep -q STRATA_YIELDS_MAX "$STRATA_DIR/serve/server.py"; then
    echo "WARNING: Strata's yield patch is missing; reapply: git -C \"$STRATA_DIR/..\" apply $(dirname "$0")/strata-yields-max.patch" >&2
  fi
  (cd "$STRATA_DIR" && STRATA_YIELDS_MAX="${STRATA_YIELDS_MAX:-64}" .venv/bin/python strata.py launch \
    --model-path "$QWEN4_DIR" --model ud-q5_k_xl --family qwen4-35b-a3b \
    --context "${QWEN4_CONTEXT:-256k}" --vision off --tune skip --gpu "${STRATA_GPU:-0}" --parallel "${STRATA_SLOTS:-3}" \
    --access local --port "$QWEN4_PORT" --no-tui)
else
  # Old layout: llama.cpp, experts of 24 of 41 layers in RAM, split over both cards.
  start qwen4 "$QWEN4_PORT" -m "$QWEN4_DIR/Qwen4-35B-A3B-UD-Q5_K_XL-00001-of-00002.gguf" \
    -ngl 999 --n-cpu-moe "${QWEN4_N_CPU_MOE:-24}" -ts "${QWEN4_TS:-9,12}" -c 16384 --parallel 2
fi
until curl -sf "http://127.0.0.1:$QWEN4_PORT/health" >/dev/null; do sleep 1; done; echo ":$QWEN4_PORT ready"
