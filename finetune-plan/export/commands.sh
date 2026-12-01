#!/usr/bin/env bash
# Review before running. This file is not invoked by `make check` or `make export`.
# `make export` only writes this file. Do not run it while another job needs the GPU.
# The CPU merge wants about 20 GB of system RAM for a 4B bf16 model. It does not need the GPU.
set -euo pipefail

# 1. Merge the adapter into a 16-bit folder.
# Unsloth alternative, after a GPU training run, is model.save_pretrained_gguf(..., quantization_method="q4_k_m").
# This script uses llama.cpp so the quantizer and the inference build are the same binary.
python - <<'PY'
from peft import AutoPeftModelForCausalLM
from transformers import AutoTokenizer
model = AutoPeftModelForCausalLM.from_pretrained("outputs/qwen3-4b-factura-qlora", device_map="cpu")
model = model.merge_and_unload()
model.save_pretrained("outputs/qwen3-4b-factura-qlora/merged-bf16")
AutoTokenizer.from_pretrained("outputs/qwen3-4b-factura-qlora").save_pretrained("outputs/qwen3-4b-factura-qlora/merged-bf16")
PY

# 2. Convert the HF folder to bf16 GGUF, then quantize that file.
# llama-quantize reads GGUF. It does not read a Hugging Face directory.
# convert_hf_to_gguf.py lives in the llama.cpp source tree. Use the same tag you built.
# Prefer a CUDA 12.8 llama.cpp build for inference on Blackwell (sm_120). A CUDA 13
# bundle has been reported slower on RTX 50-series; time both if tokens/s look wrong.
# https://github.com/unslothai/unsloth/issues/11349
python convert_hf_to_gguf.py \
  "outputs/qwen3-4b-factura-qlora/merged-bf16" \
  --outfile "export/qwen3-4b-instruct-2507-factura-bf16.gguf" \
  --outtype bf16

llama-quantize \
  "export/qwen3-4b-instruct-2507-factura-bf16.gguf" \
  "export/qwen3-4b-instruct-2507-factura-q4_k_m.gguf" \
  Q4_K_M

# 3. Optional grammar-constrained check. The grammar matches the sorted-key target.
# llama-cli -m "export/qwen3-4b-instruct-2507-factura-q4_k_m.gguf" --grammar-file export/factura.gbnf -p "..."

# 4. Score the Q4_K_M file on data/test.jsonl before trusting the adapter eval.
# An adapter measured on the NF4 base is a different system from this GGUF.
# Qwen3.5 is worse: a 4-bit-trained adapter served on the bf16 base has been
# reported to lose a large exact-match gap (TRL discussion 7231). This script
# is for the Qwen3 primary, whose 4-bit error is the ordinary QLoRA kind.
# llama.cpp must know Qwen3ForCausalLM. A Qwen3.5 merge needs a build that
# knows the qwen3_5 architecture, and this Modelfile is not that merge.

# 5. Ollama, only when you intend to start the server.
# ollama create factura-qwen3 --file export/Modelfile

# Base weights used for the merge: Qwen/Qwen3-4B-Instruct-2507
