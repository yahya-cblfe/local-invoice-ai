# Plan: QLoRA invoice extraction on one RTX 5060 Ti 16 GB

Date of this plan: 2026-11-24. Owner: Yahya, Figueres. Machine: Arch Linux, one Blackwell RTX 5060 Ti 16 GB (compute capability 12.0, `sm_120`), CUDA 12.8 or newer. No training run and no weight download has been done. Every VRAM figure below is computed or copied from a vendor doc, and the first real step has to measure the card.

## Decision

Primary run: **QLoRA NF4 on `Qwen/Qwen3-4B-Instruct-2507`**.

Config: `configs/qlora_qwen3_4b.yaml`. Trainer: `scripts/train_qlora.py` (Unsloth, falling back to TRL+PEFT).

Ablation, not the default: **bf16 LoRA on `Qwen/Qwen3.5-4B`**, `configs/lora_qwen35_4b_bf16.yaml`. Unsloth tells you not to 4-bit that architecture. The trainer exits if a config asks for 4-bit Qwen3.5 anyway.

Why this 4B and not a newer or smaller name:

- The published config is a normal dense `Qwen3ForCausalLM`: 36 layers, hidden 2560, intermediate 9728, 32 query heads, 8 KV heads, head dim 128, vocab 151936, tied embeddings, `rope_theta` 5e6, context 262144, `torch_dtype` bfloat16. Source: [config.json](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/raw/main/config.json). Counting those matmuls, the tied embedding, and the per-layer RMSNorms (including `q_norm` / `k_norm` of size `head_dim`) gives **4,022,468,096 parameters**. Check that against the safetensors index when the weights are actually downloaded.
- It is a text model with a standard linear stack. Unsloth's QLoRA path applies to it. The 2507 instruct checkpoint is the non-thinking Qwen3. The trainer still renders with thinking disabled and drops any row whose template still contains `<think>`.
- `Qwen/Qwen3.5-4B` is the ablation (hybrid Gated DeltaNet + attention, 201 languages, multimodal, thinking on by default). Its model card headline is MMLU-Pro **79.1**. That table is the default thinking-mode comparison (peers include Qwen3-30B-A3B-Thinking). It is not a matched non-thinking score against this primary's **69.6**. Unsloth's fine-tune page says 4-bit QLoRA has a higher-than-normal quantization error on every Qwen3.5 size, and that the supported recipe is bf16 LoRA. They publish **about 10 GB** for 4B bf16 LoRA (0.8B 3 GB, 2B 5 GB, 4B 10 GB, 9B 22 GB, 27B 56 GB), and they require **transformers v5**. Thinking is turned off with `chat_template_kwargs={"enable_thinking": False}`. Qwen3.5 does not honor a `/nothink` tag. Sources: [Unsloth Qwen3.5 fine-tune](https://unsloth.ai/docs/models/qwen3.5/fine-tune), [Qwen3.5-4B model card](https://huggingface.co/Qwen/Qwen3.5-4B). Ten gigabytes fits in 16 GB with less room for a 3072-token activation than the NF4 run, so 3.5 runs after the QLoRA baseline exists.
- The ablation target list adds the Gated DeltaNet leaves that `Qwen3_5GatedDeltaNet` actually declares in current transformers: `in_proj_qkv`, `in_proj_z`, `in_proj_a`, `in_proj_b`, `out_proj` ([modeling_qwen3_5.py](https://github.com/huggingface/transformers/blob/main/src/transformers/models/qwen3_5/modeling_qwen3_5.py)). `linattn_*` names stay in the YAML as aliases the trainer drops when the leaf is absent. `conv1d` is a grouped `Conv1d`, not an `nn.Linear`, so it stays frozen on purpose. The text stack is 32 layers, 24 of them DeltaNet and 8 full attention, hidden 2560, MLP intermediate 9216, attention head dim 256 with the output-gate doubling `q_proj` (16 heads × 256 × 2). Counting LoRA rank 16 on those text linears, and not on the vision tower, gives **32,464,896 adapter parameters, about 62 MiB bf16**. That is a shape count, not a measured allocation. The first ablation log must print `in_proj_qkv` and `out_proj` under "LoRA targets present". If those names are missing, the run is only training the eight attention blocks and the MLPs. At train time the script keeps only `nn.Linear` leaves that exist on the text stack, prints missing and extra names, and freezes anything whose name contains `visual`, `vision`, `audio`, or `mtp`. PEFT's `exclude_modules` and Unsloth's `finetune_vision_layers=False` are passed only when that parameter exists on the installed signature. A missing Unsloth import falls back to TRL+PEFT. For Qwen3.5 the trainer tries `FastModel` first and `FastLanguageModel` second, because the checkpoint is a vision-language model; the primary Qwen3 path stays on `FastLanguageModel`. A failed `from_pretrained` stops; it does not load the weights a second time. Unsloth turns 4-bit back on unless `load_in_16bit=True`, so the ablation passes that flag and exits if the installed signature does not have it. 4-bit Qwen3.5 still exits in `train()`. A third-party October 2026 recipe did fit NF4 LoRA of this 4B on a 12 GB card (about 6.7 GB peak, short sequences, 21M trainable parameters). That shows a 4-bit load can fit. It does not override Unsloth's quantization-error warning, and this repo still refuses that recipe. Source: [aiml.training Qwen3.5-4B LoRA](https://aiml.training/docs/tutorials/lora-fine-tuning-qwen3.5-4b/).
- Gemma 4 E4B is Apache-2.0 and scores in the same band as a 4B on some text benchmarks (MMLU-Pro 69.4 on the model card). The "E" means effective parameters: **4.5B effective, about 8B once per-layer embeddings are counted**. A 16-bit load of that checkpoint is on the order of 16–18 GB before activations, which does not fit this card. 4-bit inference fits; 4-bit training still has to carry the embedding tables and the audio/vision towers. The job is text JSON. Sources: [Gemma 4 model card](https://gemma.ai/models/gemma-4/model-card/), [Gemma 4 technical report](https://ar5iv.labs.arxiv.org/html/2607.02770).
- Gemma 4 E2B is smaller (2.3B effective, 5.1B with embeddings) and a weaker text model (MMLU-Pro 60.0 on the same card). It is a fallback only if the 4B QLoRA run OOMs after the sequence cut below.
- Gemma 3 4B is a dense transformer, so QLoRA would fit it, and it is older than both this 2507 checkpoint and Gemma 4. The Gemma 4 card's non-thinking Gemma 3 27B reference is MMLU-Pro 67.6, under the 69.6 of the primary. No Gemma YAML. The dataset, the chat template, and the grammar are written for Qwen.
- Qwen3-1.7B is the latency ablation. On the Qwen3.5-2B comparison table its non-thinking MMLU-Pro is **40.2**, next to the 2507 checkpoint's 69.6. Use it when the 4B is too slow, after the 4B score exists. There is no 1.7B config in this repo.
- `Qwen/Qwen3.5-2B` is a tight-VRAM fallback only. The same table gives non-thinking MMLU-Pro **55.3** and thinking **66.5**, and Unsloth publishes about **5 GB** for its bf16 LoRA. That is weaker than the 4B instruct on the matched non-thinking number, so this repo has no YAML for it. The same "no 4-bit Qwen3.5" rule applies.
- Qwen3.6 ships as **27B** and **35B-A3B** only. Qwen3.8 ships as **27B** and **2.4T-A95B**. The Unsloth catalog in November 2026 has no dense Qwen3.6 or Qwen3.8 inside 1.5B–4B. Sources: [Qwen3.6](https://unsloth.ai/docs/models/qwen3.6), [Qwen3.8](https://unsloth.ai/docs/models/qwen3.8). The big-model baseline stays `Qwen3.5-35B-A3B`, or a model you already have, on another machine or behind an API.

## Blackwell install

Unsloth documents RTX 5060–5090 support for the current pip install: [Blackwell + Unsloth](https://unsloth.ai/docs/basics/fine-tuning-llms-with-blackwell-rtx-50-series-and-unsloth).

bitsandbytes has shipped `sm_120` since about **0.45.3**. The CUDA 12.8 and CUDA 13 Linux wheels include it; the CUDA 11.8–12.6 wheels stop at `sm_90`. The May 2026 maintainer note on [issue 1937](https://github.com/bitsandbytes-foundation/bitsandbytes/issues/1937) says those wheels work with a PyTorch build of CUDA 12.8 or newer. A cu126 torch wheel fails with an architecture list that ends at `sm_90`. Match the bitsandbytes library to torch: a cu128 torch loads `libbitsandbytes_cuda128`.

Do not use Arch's `python-pytorch` package for this. Install torch from the cu128 index into `.venv-train`. This machine's default Python is 3.14.8, which is fine for `make check`. If the cu128 wheel has no cp314 tag, create `.venv-train` with Python 3.12. Commands are in `README.md` and `requirements-train.txt`.

`xformers` wheels often omit `sm_120`. If the import fails, uninstall `xformers` and let Unsloth use Triton. A source build needs `TORCH_CUDA_ARCH_LIST=12.0`.

Confirm, later, on a free GPU: `torch.cuda.get_device_capability()` is `(12, 0)` and `python -m bitsandbytes` loads the 12.8 library. This plan does not run those commands.

## VRAM budget (not measured)

Shapes from the Qwen3-4B-Instruct-2507 config. LoRA rank 16 on `q,k,v,o,gate,up,down`.

| Piece | Count | Memory |
| --- | ---: | --- |
| All parameters | 4,022,468,096 | 8.04 GB at bf16, too tight once activations exist |
| `nn.Linear` weights (what NF4 stores) | 3,633,315,840 | ~1.69 GB of raw 4-bit, about **1.8–2.0 GB** with double-quant scales |
| Tied token embedding, left in bf16 | 151,936 × 2,560 | **742 MiB** |
| LoRA on the seven projections, 36 layers | 33,030,144 | **63 MiB** at bf16 |
| 8-bit Adam moments for those LoRA weights | 2 × 33M bytes | **~63 MiB** |
| Activations, batch 1, seq 3072, Unsloth checkpointing | — | the rest of the peak |

Per layer the LoRA size is `r * (in + out)` on each projection: q 16×(2560+4096), k and v 16×(2560+1024), o 16×(4096+2560), gate and up 16×(2560+9728), down 16×(9728+2560). That is 917,504 parameters per layer, times 36.

Planning peak for the primary recipe: **7–10 GB**. The card has 16 GB. Leave at least 2 GB for the desktop. If step 1 reports more than about 14 GB, set `max_seq_length` to 2048, then 1536, before touching the rank. Do not raise the micro-batch above 1 until a full step has finished under 12 GB.

The Qwen3.5-4B ablation is the Unsloth published **~10 GB** bf16 LoRA figure, not a local measurement. Dropout is 0.0 on both YAMLs: Unsloth's fast LoRA kernel requires dropout 0, and a non-zero value leaves the path that the 7–10 GB figure assumes. Weight decay 0.01 is the regularizer on the primary run. The ablation uses two epochs, learning rate 5e-5, `adamw_8bit`, `load_in_4bit: false`.

Q4_K_M inference of the merged 4B is a separate, smaller footprint (weights on the order of 2.5 GB plus KV cache). Serving and training do not run at the same time.

## Data

Full field list, chat format, and the generator's tax rules: `DATASET.md` and `schema.json`.

Short version. Twelve thousand synthetic invoices, seed 7, 80 issuers per language. Mix: Spanish 62, Catalan 8, PT/FR/IT/DE 6 each, UK and Ireland 3 each. Catalan uses Spanish tax and Catalan labels. Noise: clean 50, layout 25, label OCR 17, arithmetic 8. The arithmetic variant corrupts the printed total only. Gold stays the true total, and the Spanish prompt says to recover it when the other numbers determine it.

Layouts are classic, simplified, modern, client-first, semicolon table, and email. The table layout uses localized headers (`Base`, `HT`, `Impon.`, `Netto`, `Net`) and locale amounts. The gold JSON is never printed as a `resumen;` row.

The page never prints the ISO date. Gold `fecha` is still `YYYY-MM-DD`, and the Spanish prompt says to map day/month/year, month names, and dotted dates onto that form. Dates run from 2023-01-01 through 2026-11-24. A category line, when present, is a natural-language phrase (`Software y licencias`), about 10% of non-simplified invoices. The enum id stays in the JSON. The prompt says to map the phrase onto `categoria_gasto`, and, when the phrase is absent, to infer the id from the line descriptions and to use `otro` only when none of the ids fit. `€` is EUR and `£` is GBP. The prompt also says to copy a tax id as printed, then add the country prefix and remove spaces, and not to "correct" a damaged id. Line descriptions are printed in full. The classic table used to keep 42 characters; several catalog phrases are longer than that, so the gold string would not have been on the page. Simplified invoices have one or two lines, quantity in {1, 2, 0.50, 1.50}, and a unit price from €1.50 to €80, near the Spanish €400 simplified-invoice band. The ticket prints `cantidad x precio`, the VAT rate and the line base. A discount is printed only when it is not zero; the Spanish prompt says to emit `0.00` otherwise. A layout that showed only the line base made the quantity and the unit price unknowable. German simplified invoices use a unit price up to €39.99 so the total stays under the €250 Kleinbetragsrechnung cap (§33 UStDV) after 19% VAT. Line base is `qty * price * (1 - discount/100)`, quantized to cents. VAT is half-up per rate on the summed line bases. `money_str` writes a negative zero as `0.00`. The client tax id is retried so it differs from the issuer. A PDF uses DejaVu Sans when one of the three usual system paths already has it, and Helvetica with latin-1 replacement otherwise. Long PDF lines wrap at 100 characters instead of being sliced. The generator does not install fonts. Arithmetic noise changes the last whole printed total. It does not treat `12,00 €` as a match inside `112,00 €`, or `234,56 €` as a match inside the French grouping `1 234,56 €`. Label noise still swaps `o/0`, `l/1`, `s/5`, and `B/8` on names and headings. It does not touch the printed issuer id, the printed client id, or the invoice number: those characters are not determined by the arithmetic, and a rewritten CIF would train the model to emit a gold id that is not on the page. A two-column header stacks the parties when the left line is longer than 38 characters, so a long address does not swallow the other party's tax id. The semicolon layout replaces `;` inside a cell with a comma. Email chrome exists for every language in the mix. PT, FR, IT, and DE no longer fall back to "Hola,". The dry-run rejects a schema-valid assistant JSON whose line formula or invoice identity does not close.

Split is stratified by language, then by issuer, after exact and near dedupe. A supplier never appears in two splits. Each language aims at 80/10/10 of its own rows, largest issuer first, ties broken by `sum(ord(c) for c in issuer_id)`. A language with fewer than three issuers stays in train. With three or more, the last issuers are reserved so val and test each receive one when every issuer is large relative to the 10% target. The 48-row self-test builds three issuers per language, so that reservation fires and the row counts are not 80/10/10:

```text
kept 48 of 50 (exact 1, near 1); train 30, val 6, test 12
```

Train holds the largest issuer of each language, which is why it has 30 of the 48 rows. Val 6 and test 12 are the other two issuers after the name-hash tie break on this seed. The 12,000-row run uses 80 issuers per language. There the deficit fill should approach 80/10/10, and the reservation only matters if a split would otherwise stay empty. That 12k ratio has not been measured.

Legal assumptions baked into the generator, not into the schema:

- Spain and Catalonia: IVA 21/10/4. IRPF 15% or 7% for a self-employed professional invoicing a company, otherwise 0. Recargo de equivalencia 5.20/1.40/0.50 on some goods invoices to a company.
- Portugal 23/13/6, with IRS 25% on some professional invoices. France 20/10/5.5. Italy 22/10/4, with ritenuta 20% on some. Germany 19/7. UK 20/5/0 in GBP. Ireland 23/13.5/9/0 in EUR.
- VAT is half-up per rate on the summed base. `total = base + cuota IVA + recargo − retención`.
- ES CIF, NIF, and NIE check digits, PT NIF, FR TVA key, IT partita IVA, GB VAT, and the German USt-IdNr are generated valid. The German check is ISO 7064 MOD 11,10 on the eight body digits (product starts at 10). The self-test locks `DE136695976` and rejects a flipped last digit. Ireland stays format-only. Other vectors: NIF `12345678Z`, NIE `X1234567L`, CIF `B12345674`.

These are training-data conventions. A real AEAT case can differ (recargo eligibility, IRPF reduced rate, cash basis, several surcharges). The schema does not try to encode the statute. It encodes the JSON the app wants.

Synthetic text will not match phone photos of Girona invoices. After the synthetic score exists, label a few hundred real invoices into this schema and mix them in. Do not read `facturas.db` or any `datos/` directory from this tree. That database is out of scope for this pass.

## Hyperparameters

Primary file `configs/qlora_qwen3_4b.yaml`.

| Knob | Value | Why |
| --- | --- | --- |
| Quantization | NF4, double quant, compute bf16 | Standard QLoRA. Fits the linear stack in ~2 GB. |
| LoRA | r=16, alpha=32, dropout 0.0, no rsLoRA, bias none | About 33M trainable parameters, 0.8% of the model. Dropout 0 keeps Unsloth's fast kernel, which is what the 7–10 GB budget assumes. |
| Targets | `q_proj k_proj v_proj o_proj gate_proj up_proj down_proj` | All attention and MLP linears. No embeddings, no lm_head (they are tied). |
| Sequence | 3072, packing off | A six-line invoice plus the Spanish prompt fits. Packing would glue JSON objects together. |
| Batch | micro-batch 1, grad accumulation 16, effective 16 | One sequence is the safe Blackwell default. |
| Optimizer | `paged_adamw_8bit`, weight decay 0.01, grad clip 1.0 | 8-bit moments keep the adapter state small. |
| Schedule | lr 1e-4, cosine, warmup 0.05, 3 epochs, seed 3407 | Completion-only SFT on a few thousand JSON strings. 2e-4 is the usual upper try if loss is flat after epoch 1. |
| Loss | assistant span only | The dataset is `prompt` / `completion` columns. `completion_only_loss=True`, `assistant_only_loss=False`. `dataset_text_field` is unset on that path, so the Spanish prompt is not in the loss. TRL 0.20 removed `DataCollatorForCompletionOnlyLM`. The collator is the fallback only when `SFTConfig` has no `completion_only_loss` flag. Passing both can mask every label. A render that still contains `<think>` is dropped. |
| Response template | `<\|im_start\|>assistant\n` | Qwen3 chat template. Rows that do not contain it are dropped and counted. |
| Eval / save | every 150 steps, keep 2 checkpoints | On ~9,600 train rows that is a few times per epoch. |
| Logging | `report_to: none` | No cloud logger. |

Ablation differences: `load_in_4bit: false`, lr 5e-5, 2 epochs, `adamw_8bit`, weight decay 0, `enable_thinking: false`. Same rank and the same seven Qwen3 projections, plus the DeltaNet names above. Same sequence. The trainer prints which of those leaves exist. Vision, audio, and the MTP head stay frozen.

Expected length of the primary run, before dedupe: 12,000 rows, about 80% train, effective batch 16, 3 epochs → **about 1,800 optimizer steps**. Time the first 20 steps. A planning range for seq 3072 on this card is **2–6 hours**. The range is wide because checkpointing and the first Triton compile dominate, and neither has been timed here.

## Training procedure

1. `make check` on the data venv. Already the gate for this repo.
2. Build `.venv-train` as in the README. Confirm capability 12.0 when the GPU is free.
3. `make generate && make split`.
4. `make train-dry` on the full train file. It must report `bad rows: 0`. A `chars/3` warning means some rows will be dropped once the tokenizer is loaded; read that count before the overnight run. The dry-run exits with a path if `data/train.jsonl` does not exist yet.
5. Start `scripts.train_qlora` with the primary YAML. Read the peak at step 1 before leaving it overnight.
6. If every row is dropped, the script prints the tail of the first rendered example. Fix the response template against that tail. Do not lower the schema check to keep the rows.
7. Save is the PEFT adapter plus tokenizer under `outputs/qwen3-4b-factura-qlora`.

## Evaluation

`scripts/eval_extraction.py` never loads a model. Predictions are `{id, output, latency_ms}`. `output` may be fenced or wrapped in `<think>`. The scorer strips those and parses the outermost object.

Reported metrics:

- JSON parse rate.
- Schema-valid rate (`schema.json`, additional properties forbidden).
- Numeric consistency: line bases sum to `base_imponible`, each line base equals `cantidad * precio_unitario * (1 - descuento_pct/100)` within 0.02, the line bases grouped by rate match `desglose_iva`, each VAT row matches `base * rate` half-up within 0.02, recargo rows sum to `recargo_equivalencia`, and `base + IVA + recargo − IRPF = total`. `line_math_rate` is the line-formula slice of that check, on the same schema-valid denominator.
- Exact and value accuracy on the headline fields. Money exact means the canonical two-decimal string. Value match allows an equal amount written another way.
- Fuzzy match at SequenceMatcher ≥ 0.90 on normalized names, addresses, and `numero`. Money and rates use numeric equality. `nif` is compared after stripping spaces and punctuation. The headline number for every field stays the exact rate. The report also stores `fields[path].fuzzy`. `emisor.direccion` is in that headline report and is not a ship gate.
- Line agreement against the gold, by index: `line_fields.count_match_rate` over invoices, and exact rates for `descripcion`, `cantidad`, `precio_unitario`, `descuento_pct`, `tipo_iva`, and `base` over gold lines. A missing prediction counts as a miss on every gold line. `line_math_rate` is a different number: it checks the prediction against itself, not against the gold. `line_f1` matches a line when the description is similar and the base string matches. It can be 1.0 while the quantity is wrong. Read `line_fields` for that.
- Numeric consistency is the rate among schema-valid predictions (`numeric_consistency_scope: schema_valid_predictions`, with `numeric_consistency_support`). A JSON-invalid row is not in that denominator.
- `fecha` must be a real calendar day. `2026-02-31` matches the JSON Schema pattern and fails `validate_invoice`.
- Latency mean, p50, p95 from the supplied `latency_ms`. `time_predictions` is the helper for a local `predict(text)` function.
- `--language es` scores one language. The ship call uses that slice. A report with `language_filter` other than `es` and more than one language in `by_language` is forced to **iterate**, with a reason to re-score. When the filter is already `es` and `--spanish-n` is omitted, `decide()` uses `report["n"]`. `decide()` sets `provisional` when that n is missing or below 300. The label can still be `ship`; do not act on a provisional call.

Ship gates, Spanish test slice, **n ≥ 300**. Below that, `decide()` still returns a label but marks it provisional.

| Metric | Minimum |
| --- | ---: |
| JSON valid | 0.99 |
| Schema valid | 0.98 |
| Numeric consistency | 0.98 |
| Exact `nif`, `fecha`, `numero`, `total`, `base_imponible`, `cuota_iva` | 0.95 |
| Exact `categoria_gasto` | 0.90 |

`categoria_gasto` is the soft one: the page shows it only about 10% of the time. If that gate is the only miss, the first lever is a higher print rate in the generator, then more real labels. Do not relax `total` or `nif` to compensate.

Latency is recorded and not a ship gate. Watch item for the Q4_K_M build: p95 under 8 seconds on a one-page invoice. Measure it. Do not treat 8 seconds as a promise.

## Comparison against a big model

Three systems, same `data/test.jsonl`, same Spanish prompt, and the same sampling budget as `export/Modelfile`: temperature 0, seed 3407, `num_ctx` 8192, `num_predict` 2048. `python -m scripts.compare_baseline --protocol` prints that budget. 1024 new tokens clips a 12-line object, so the comparison does not use it:

1. Untuned `Qwen/Qwen3-4B-Instruct-2507`.
2. This fine-tune. Report whether the number came from the adapter or from the Q4_K_M GGUF. Those are different systems.
3. A big model you already have access to, or `Qwen3.5-35B-A3B` on a machine that can hold it. Not on the 16 GB card.

`numind/NuExtract3` is the Apache-2.0 extraction model NuMind trained from Qwen3.5-4B (May 2026). On the model card's own ~600-document set, the top row NuExtract3.4-4B-RL scores 0.651 ± 0.019 against 0.417 ± 0.031 for untuned Qwen3.5-4B. That is their benchmark, not this schema. It is evidence that a small extraction fine-tune moves document JSON, and it is a later candidate once the input is a page image. It is not the training base here: Unsloth advises against 4-bit Qwen3.5, its native template is not this schema, and a raw score against `schema.json` would mix two contracts. The ship rule stays the three systems below.

`scripts/compare_baseline.py` encodes the rule:

- **skip-finetune** if the untuned 4B already clears every gate and the adapter does not gain at least 0.01 exact on `total`.
- **iterate** if the fine-tune misses a gate, or if the big model leads `total` by more than **0.03**.
- **ship** when the fine-tune clears the gates and the big-model lead on `total` is at most 0.03.

A 0.03 gap is the point where the small local model is close enough that privacy and latency win over another point of exact-match. A larger gap means the adapter has not learned the format yet; fix data or training before serving it.

Run the protocol printer with `python -m scripts.compare_baseline --protocol`.

## Export

`make export` writes files only.

- `export/Modelfile`: `FROM` the Q4_K_M file, temperature 0, `seed 3407`, top_p 0.8, top_k 20, num_ctx 8192, num_predict 2048, stop at `<|im_end|>`, Spanish system prompt. 1024 new tokens is short of a 12-line object. Qwen3-4B's KV cache is 2 × 36 layers × 8 KV heads × 128 × 2 bytes, about 144 KiB per token, so 8192 tokens is about 1.1 GB of bf16 cache on top of a ~2.5 GB Q4_K_M. That fits next to the desktop. Some Ollama builds rewrite temperature 0; the seed is there so a rerun stays put when they do.
- `export/factura.gbnf`: llama.cpp grammar for the sorted-key object. Whitespace is optional. `uinteger` puts the multi-digit alternative first (`[1-9] [0-9]* | [0-9]`), because a PEG grammar that takes one digit first then fails the decimal point. `nif` and `receptor.nif` use `tax_id`: a quote, one of `ES|PT|FR|IT|DE|GB|IE`, then `[A-Z0-9]+`. The issuer id is required. The client id may be null. Strings are not semantically checked; `schema_tools.py` is. The unicode escape is four `hex` tokens.
- `export/commands.sh`: CPU merge with `device_map=cpu` (about 20 GB of system RAM, no GPU), then `convert_hf_to_gguf.py --outtype bf16`, then `llama-quantize` of that GGUF to Q4_K_M. `llama-quantize` reads GGUF, not a Hugging Face directory. Use a llama.cpp tag that knows `Qwen3ForCausalLM`. This script is the Qwen3 primary. A Qwen3.5 merge needs the `qwen35` / `qwen3_5` architecture. Score the Q4_K_M file on its own. [TRL discussion 7231](https://github.com/huggingface/trl/discussions/7231) (2026-09-16) reports a Qwen3.5 NF4 adapter at 100% exact on the NF4 base and 67% exact on the bf16 base, with JSON validity 100% in both (n=100). The GGUF number and the adapter number are different systems.

Inference on this card: build llama.cpp against **CUDA 12.8**. A CUDA 13 bundle has been reported slower on RTX 50-series in [unsloth issue 11349](https://github.com/unslothai/unsloth/issues/11349); the report is disputed. Time both before choosing. Unsloth can also `save_pretrained_gguf(..., quantization_method="q4_k_m")` at the end of a GPU run. Prefer the llama.cpp path so the quantizer and the server are the same build.

Do not start `ollama create` until you intend to serve. The Modelfile is the artifact.

Grammar-constrained decoding is a check, not the training target. Run a handful of invoices through `llama-cli --grammar-file export/factura.gbnf` and confirm the constrained string still passes `schema.json`. The grammar still accepts strings the schema rejects: any alphanumerics after the country prefix, and any eight date digits, including 31 February.

## Timeline

| Step | Where | Time |
| --- | --- | --- |
| Data venv and `make check` | CPU, this repo | done in this pass; a clean machine is under 10 minutes |
| Training venv, cu128 torch, Unsloth, bitsandbytes probe | CPU install, one GPU probe | 1–2 hours the first time |
| `make generate && make split` (12k) | CPU | a few minutes, plus PDF time if `--pdf-dir` stays on |
| `make train-dry` on the full split | CPU | seconds |
| Primary QLoRA, ~1,800 steps | RTX 5060 Ti | 2–6 hours after the step-1 VRAM check |
| Spanish eval, n ≥ 300, plus a stratified other-language slice | same card, Q4 or the adapter | budget an evening; 1,200 full-test generations can be a couple of hours |
| Untuned 4B and the big-model baseline | 4B local, big model elsewhere | same prompts, one sitting |
| GGUF merge, convert, quantize, 20-invoice grammar spot check | CPU merge, then GPU only if you time tokens/s | under an hour after the merge |
| Decision via `compare_baseline` | CPU | minutes |

Stop after the synthetic ship/iterate call. Real invoices are a second project.

## Risks

- The VRAM band is arithmetic plus Unsloth's published 3.5 number. The first step can still OOM if the desktop compositor and a browser are using several gigabytes. Measure, then cut sequence length.
- Completion-only loss depends on the installed TRL. The script picks one mechanism and prints which. On the first real run, confirm prompt tokens are masked. A loss that looks like full-sequence language-model loss on a long Spanish prompt means the prompt/completion split missed.
- Qwen3.5's chat template can emit an empty `<think>` block even when `enable_thinking` is false. Those rows are dropped, and the drop is silent per row. If the ablation drops everything, print one render and match the template before training. The 2507 instruct card says that checkpoint does not emit think blocks; the same drop still applies if a render contains one.
- The 48-row split (train 30, val 6, test 12) is the three-issuer reservation, not the 12k ratio. Read `data/split_report.json` after `make split` before quoting 80/10/10.
- The generator's companies, streets, and line items are Faker plus a small hand list. A model can memorize "Figueres" and the phrase list. The issuer-grouped split reduces supplier memorization. It does not create real OCR.
- Category accuracy on real tickets will be worse than on this phrase list. The 0.90 gate is for the synthetic Spanish test.
- GBNF is untested against llama.cpp here. It is reviewed as text. The schema validator is the semantic check.
- `export/commands.sh` is generated and gitignored. `make check` rewrites it.

## What this pass did not do

No model download, no `torch` import, no GPU kernel, no `ollama`, no `blender`, no system package install, no read of `facturas.db` or `datos/`. The latest CPU evidence is the pass 4 section of `PROGRESS.md`. The 48-row self-test split above is unchanged: train 30, val 6, test 12. Rechecked the same day: Unsloth still refuses 4-bit Qwen3.5, the bitsandbytes cu128 Linux wheel still lists `sm_120`, Gemma 4 E4B is still 4.5B effective and about 8B with embeddings, and Qwen3.6 / Qwen3.8 still have no dense model inside 1.5B–4B. The newest dense name in that family is a 27B.
