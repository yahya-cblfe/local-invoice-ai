# Modelo local: LoRA → GGUF → Ollama

The optional LLM extractor is `Qwen/Qwen3-1.7B` (Apache-2.0) fine-tuned with LoRA on the
synthetic SFT set. It is only used in `FACTURALOCAL_MODO=hibrido|llm`; the default rules mode
does not need it.

## 1. Data

```bash
.venv/bin/python scripts/build_sft.py --n-train 5000 --n-val 200 --ocr-n 300   # → data/sft/{train,val}.jsonl
```

Chat format (system + user = document text, assistant = compact JSON). 300 of the training
documents are real tesseract output of rendered PNGs, the rest use simulated OCR noise on ~30 %.
The holdout layouts (`tabla_resumen`, `email_texto`) are never in the SFT set.

## 2. Train (short window on a shared GPU)

```bash
pgrep -il '^(cs2|ShadowOfMord.*)$' || \
flock /home/yss/Documents/ai-jobs/claude-team/gpu.lock nice -n 10 \
  env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True HF_HUB_OFFLINE=1 \
  .venv-train/bin/python scripts/train_lora.py --max-minutes 25
```

bf16 LoRA r=16 α=32 on all linear layers (17.4 M trainable), seq ≤ 1,536, batch 4 × accum 4,
lr 2e-4 cosine. Loss is computed only on assistant tokens and the LM head runs only on those
positions (full-vocab logits for every token OOM'd at batch 4). Measured on the RTX 5060 Ti:
**≈5.4 GB peak VRAM, ≈5.2 s/step**. `--vram-fraction 0.6` caps the process; `--max-minutes`
stops and saves the adapter when the budget ends. Logs: `runs/lora-qwen3-1.7b/train.log`,
`summary.json`.

## 3. Evaluate

```bash
flock …/gpu.lock .venv-train/bin/python scripts/eval_llm.py --adapter runs/lora-qwen3-1.7b/adapter --name lora \
      --extra data/eval_png.jsonl
.venv/bin/python scripts/score_llm.py --name lora      # CPU, same harness as the rules engine
.venv/bin/python scripts/eval_report.py --solo-md      # refresh docs/eval.md
```

## 4. Export

```bash
scripts/export_gguf.sh runs/lora-qwen3-1.7b/adapter    # merge (CPU) → GGUF f16 → Q4_K_M (~1.1 GB)
ollama create facturalocal -f runs/export/Modelfile     # registers the model locally
FACTURALOCAL_MODO=hibrido .venv/bin/facturalocal procesar samples/
```

`export/Modelfile` reproduces the training chat template exactly (Qwen3, thinking disabled),
temperature 0, and the Spanish system prompt. At request time `facturalocal.llm` also passes a
JSON schema through Ollama's `format`, so the output is always parseable JSON.

To run the model CPU-only on a laptop without a GPU, Ollama does that automatically; to force
it on a machine with a GPU, pass `"options": {"num_gpu": 0}`.

## Fallback

If no model is available, `hibrido` reports `llm.activo=false` in `/v1/salud` and the pipeline
uses rules only. Nothing else changes.
