# Invoice extraction, QLoRA on one RTX 5060 Ti

Ready-to-run plan and code for a small model that reads an invoice and returns one JSON object. Spanish invoices are the main slice. Portuguese, French, Italian, German, UK, and Irish invoices are in the same schema so a later pass can raise their weight. Nothing here downloads a model or starts a GPU job.

The product prompts are Spanish. These docs are English.

Read `PLAN.md` for the model choice, the VRAM budget, and the ship rule. Read `DATASET.md` for the JSONL. The field contract is `schema.json`.

## What is already safe to run

`make check` compiles the scripts and runs a CPU self-test: tax-id round trips, gold arithmetic, OCR noise, one PDF, a 48-row generate/split, both training dry-runs, and the export files. It does not import torch.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
make check
```

The venv in this folder already has that data stack (Python 3.14.8, faker 40.63.0, reportlab 5.1.0, PyYAML 6.0.4, jsonschema 4.26.0).

Other CPU targets:

| Target | What it does |
| --- | --- |
| `make sample` | Rewrites `data/sample.jsonl` (8 invoices, seed 7). |
| `make generate` | Writes 12,000 invoices to `data/raw.jsonl` and a PDF every 50 rows. |
| `make split` | Drops duplicates and writes `data/train.jsonl`, `val`, `test`. |
| `make train-dry` | Checks the primary YAML against `data/train.jsonl`. No weights. |
| `make train-dry-ablation` | Same check for the Qwen3.5 bf16 LoRA config. |
| `make eval-self` | Scores `data/test.jsonl` against its own gold JSON. |
| `make export` | Rewrites `export/Modelfile` and `export/commands.sh`. Does not convert a model. |
| `make train` | Refuses. It prints the real command and exits 2. |

## Training, later, when the GPU is free

Use a second venv. The system Python is 3.14. If the cu128 PyTorch wheel has no cp314 build, install Python 3.12 and use that. Do not train on the Arch `python-pytorch` package.

```bash
python3.12 -m venv .venv-train
.venv-train/bin/pip install torch --index-url https://download.pytorch.org/whl/cu128
.venv-train/bin/pip install -r requirements-train.txt
```

Before the long run, confirm the card and the 4-bit kernels yourself:

```bash
.venv-train/bin/python -c "import torch; print(torch.version.cuda, torch.cuda.get_device_capability())"
.venv-train/bin/python -m bitsandbytes
```

Capability must be `(12, 0)` and bitsandbytes must load the CUDA 12.8 library (`libbitsandbytes_cuda128`). If `xformers` fails on sm_120, uninstall it and let Unsloth use Triton.

Then, only when nothing else needs the GPU:

```bash
make generate && make split
.venv-train/bin/python -m scripts.train_qlora --config configs/qlora_qwen3_4b.yaml
```

`--dry-run` never imports torch. It also rejects a schema-valid assistant JSON whose line formula or invoice identity does not close. The real `train()` path tries Unsloth, then TRL+PEFT. Qwen3.5 tries `FastModel` before `FastLanguageModel`. An Unsloth import failure is the only fallback. A failed `from_pretrained` stops. It refuses 4-bit Qwen3.5. The ablation config is `configs/lora_qwen35_4b_bf16.yaml` (`load_in_4bit: false`). Both configs set LoRA dropout to 0.0 so Unsloth can use its fast kernel. Training rows are a prompt/completion split; the Spanish prompt is not in the loss. The ablation target list includes the Gated DeltaNet projection names, and the trainer keeps only text `nn.Linear` leaves that exist.

Watch the first step's VRAM. The budget in `PLAN.md` is an estimate from the config shapes, not a measurement on this card. If the peak goes past about 14 GB, set `max_seq_length` to 2048 and keep the batch at 1.

## Score and export

Predictions are JSONL of `{id, output, latency_ms}`. `output` is the raw model string.

```bash
.venv/bin/python -m scripts.eval_extraction --gold data/test.jsonl --pred reports/finetuned.jsonl --language es --out reports/finetuned_eval.json
.venv/bin/python -m scripts.compare_baseline --protocol
.venv/bin/python -m scripts.compare_baseline --finetuned reports/finetuned_eval.json --untuned reports/untuned_eval.json --big reports/big_eval.json --spanish-n 400
```

Score the Spanish slice before the ship call. A report that mixes languages is forced to `iterate`. When `--language es` is set and `--spanish-n` is omitted, the decision uses that report's `n`. Numeric consistency is the rate among schema-valid predictions. It includes the line formula `cantidad * precio * (1 - descuento/100) = base` and the rate breakdown. `line_math_rate` is that formula on the prediction itself. `line_fields` is agreement with the gold, by line index, for quantity, unit price, discount, VAT rate, and line base. `line_f1` can be 1 while the quantity is wrong. The exact field rate is the headline; `fuzzy` is also stored, including `emisor.direccion`. `compare_baseline --protocol` prints the ship gates and the Modelfile sampling budget (`num_predict` 2048, `num_ctx` 8192, temperature 0, seed 3407). Use that budget for all three systems. `compare_baseline` sets `provisional` when the Spanish n is missing or below 300. Do not treat a provisional `ship` as a decision.

`make export` writes the Ollama Modelfile and `export/commands.sh`. The Modelfile sets temperature 0, seed 3407, `num_ctx` 8192 and `num_predict` 2048. A 12-line JSON object does not fit in 1024 new tokens. Run that shell script yourself after training. It merges on CPU, converts with `convert_hf_to_gguf.py`, then `llama-quantize` to Q4_K_M. `llama-quantize` cannot read a Hugging Face folder. Score that Q4_K_M file separately from the NF4 adapter. The script is for the Qwen3 primary; a Qwen3.5 GGUF needs the `qwen3_5` architecture. Prefer a llama.cpp build against CUDA 12.8 for inference on this card, and time a CUDA 13 build before keeping it. Do not start `ollama` until you mean to serve the model. The grammar in `export/factura.gbnf` has not been executed against llama.cpp.

## Real invoices

This tree generates synthetic documents only. Do not point the generator or the trainer at `facturas.db` or a `datos/` folder. A second phase, after the synthetic model has a measured score, is to label real invoices into the same schema and mix a small real slice into train. That labeling step is not in this repo.

## Layout

```text
PLAN.md                 model, VRAM, hyperparameters, timeline, ship rule
DATASET.md              JSONL and the legal assumptions in the generator
schema.json             Draft 2020-12 contract
prompts/                Spanish system and user prompts
configs/                primary QLoRA YAML and the Qwen3.5 ablation
scripts/                generate, split, train, eval, export, compare
export/factura.gbnf    llama.cpp grammar for the sorted-key object
export/Modelfile       temperature 0, seed 3407, Spanish system prompt
```
