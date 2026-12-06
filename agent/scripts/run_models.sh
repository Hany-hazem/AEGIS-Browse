#!/usr/bin/env bash
# Starts the AI PC's model servers (judges on localhost, Strata on the LAN). See docs/runbook.md and ADR-29.
#   System 1 judges: llama.cpp on the RTX 3060 (ports 8182, 8183).
#   System 2 / Digest: Qwen4-35B-A3B on Strata, alone on the RTX 4070 Ti, 256K context, 2 slots, on 127.0.0.1:8180.
#   The LAN reaches it on :8181 through the PC-wide strata-meter (systemd --user, ~/ai-models/strata-meter, not part
#   of this repo): API key per agent, tokens counted per key. The worker's key is STRATA_API_KEY in agent/.env.
#   QWEN4_BACKEND=llamacpp falls back to llama.cpp.
# Paths/ports come from env so another machine is a config change.
set -euo pipefail

LLAMA_SERVER="${LLAMA_SERVER:-$HOME/projects/llama.cpp/build/bin/llama-server}"
STRATA_DIR="${STRATA_DIR:-$HOME/ai-models/Strata-new/terminal}"
MODELS="${AEGIS_MODELS_DIR:-/run/media/hani/data/ai-models}"
QWEN4_DIR="$MODELS/qwen4-35b-a3b/UD-Q5_K_XL"
LOGS="${AEGIS_LOG_DIR:-/tmp/aegis-models}"
mkdir -p "$LOGS"

# -lv 2: warnings and errors only, so prompts are never written to the log files.
COMMON=(--host 127.0.0.1 --no-webui -lv 2 -fa on --metrics)  # --metrics: token counters for strata-meter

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
if [ "${QWEN4_BACKEND:-strata}" = strata ]; then
  # Strata's launcher numbers cards like nvidia-smi: --gpu 0 = 4070 Ti. Sharing that card with the judges
  # cut long-prompt reading from ~3,800 to ~240 tok/s, so it gets the card alone (measured, ADR-29).
  # 512K does not fit next to the desktop's VRAM use; 256K does. --no-tui returns once it serves.
  # Pictures: Qwen engine >= 0.1.75 and mmproj-BF16.gguf beside the shards (read on the CPU); setup must have run with --vision yes once.
  STRATA_PORT="${STRATA_PORT:-8180}"
  # The abliterated mix GGUF, prepared by hand into its own Strata data folder (Strata's setup accepts only Unsloth's files);
  # STRATA_CONFIG= (empty) falls back to Unsloth's UD-Q5_K_XL through `strata launch`. Rebuild it: <that folder>/prepare.sh
  STRATA_CONFIG="${STRATA_CONFIG-$HOME/ai-models/strata ai/Strata-data-mix/strata-qwen4-35b-a3b-abliterated-mix.json}"
  if curl -sf "http://127.0.0.1:$STRATA_PORT/health" >/dev/null; then echo "strata already up on :$STRATA_PORT"
  elif [ -n "$STRATA_CONFIG" ]; then
    (cd "$STRATA_DIR" && exec nohup .venv/bin/python -m serve.server --engine strata --config "$STRATA_CONFIG" --host 127.0.0.1 \
      --port "$STRATA_PORT" --parallel "${STRATA_SLOTS:-2}" >"$LOGS/strata-mix.log" 2>&1) &
    until curl -sf "http://127.0.0.1:$STRATA_PORT/health" >/dev/null; do sleep 1; done
  else
  (cd "$STRATA_DIR" && .venv/bin/python strata.py launch \
    --model-path "$QWEN4_DIR" --model ud-q5_k_xl --family qwen4-35b-a3b \
    --context "${QWEN4_CONTEXT:-256k}" --vision "${QWEN4_VISION:-on}" --tune skip --gpu "${STRATA_GPU:-0}" --parallel "${STRATA_SLOTS:-2}" \
    --access local --no-api-key --port "$STRATA_PORT" --no-tui)
  fi
  systemctl --user is-active -q strata-meter || systemctl --user start strata-meter   # the LAN door on :8181
elif curl -sf "http://127.0.0.1:$QWEN4_PORT/health" >/dev/null; then
  echo "qwen4 already up on :$QWEN4_PORT"
else
  # Old layout: llama.cpp, experts of 24 of 41 layers in RAM, split over both cards.
  start qwen4 "$QWEN4_PORT" -m "$QWEN4_DIR/Qwen4-35B-A3B-UD-Q5_K_XL-00001-of-00002.gguf" \
    -ngl 999 --n-cpu-moe "${QWEN4_N_CPU_MOE:-24}" -ts "${QWEN4_TS:-9,12}" -c 16384 --parallel 2
fi
until curl -sf "http://127.0.0.1:$QWEN4_PORT/health" >/dev/null; do sleep 1; done; echo ":$QWEN4_PORT ready"
