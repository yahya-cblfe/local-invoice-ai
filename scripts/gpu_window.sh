#!/usr/bin/env bash
# One short GPU window: evaluate the LoRA adapter (and optionally the base model zero-shot).
# Checks for games and the shared lock; never kills anything.
#   scripts/gpu_window.sh runs/lora-qwen3-1.7b/adapter lora [base]
set -euo pipefail
cd "$(dirname "$0")/.."
ADAPTER=${1:?adapter}
NAME=${2:?name}
LOCK=/home/yss/Documents/ai-jobs/claude-team/gpu.lock
if pgrep -il '^(cs2|ShadowOfMord.*)$'; then echo "Juego en marcha: no uso la GPU."; exit 3; fi
avail=$(free -m | awk 'NR==2{print $7}')
if (( avail < 8000 )); then echo "RAM disponible baja ($avail MB): espero."; exit 4; fi
export HF_HUB_OFFLINE=1 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
flock "$LOCK" nice -n 10 bash -c "
  .venv-train/bin/python scripts/eval_llm.py --adapter '$ADAPTER' --name '$NAME' --n-test 300 --n-holdout 150 \
      --extra data/holdout2.jsonl data/eval_png.jsonl data/compuesta.jsonl --n-extra 150
  if [[ '${3:-}' == base ]]; then
    .venv-train/bin/python scripts/eval_llm.py --name base-zeroshot --n-test 100 --n-holdout 60 \
        --extra data/holdout2.jsonl data/eval_png.jsonl data/compuesta.jsonl --n-extra 60
  fi
"
