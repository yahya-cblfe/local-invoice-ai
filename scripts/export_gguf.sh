#!/usr/bin/env bash
# LoRA adapter → merged HF → GGUF f16 → Q4_K_M → Ollama model "facturalocal".
# CPU only except the final `ollama create` (light); run that last step under the GPU lock if you share the GPU.
#   scripts/export_gguf.sh runs/lora-qwen3-1.7b/adapter
set -euo pipefail
cd "$(dirname "$0")/.."
ADAPTER=${1:-runs/lora-qwen3-1.7b/adapter}
OUT=${OUT:-runs/export}
LLAMA=${LLAMA:-tools/llama.cpp}
mkdir -p "$OUT"
export HF_HUB_OFFLINE=1
nice -n 10 .venv-train/bin/python scripts/merge_lora.py --adapter "$ADAPTER" --out "$OUT/merged"
nice -n 10 .venv-train/bin/python "$LLAMA/convert_hf_to_gguf.py" "$OUT/merged" --outtype f16 --outfile "$OUT/facturalocal-f16.gguf"
nice -n 10 "$LLAMA/build/bin/llama-quantize" "$OUT/facturalocal-f16.gguf" "$OUT/facturalocal-q4_k_m.gguf" Q4_K_M
rm -f "$OUT/facturalocal-f16.gguf"
ls -lh "$OUT"/*.gguf
sed "s#^FROM .*#FROM $(realpath "$OUT/facturalocal-q4_k_m.gguf")#" export/Modelfile > "$OUT/Modelfile"
if [[ "${CREATE_OLLAMA:-0}" == 1 ]]; then
  ollama create facturalocal -f "$OUT/Modelfile"
fi
echo "Listo. Para registrar en Ollama: ollama create facturalocal -f $OUT/Modelfile"
