# Progress

Owner: Yahya. Working folder: `/home/yss/Documents/ai-jobs/finetune-plan`.
Task: QLoRA plan and code for invoice-to-JSON extraction on one RTX 5060 Ti 16 GB. No training, no model downloads, no GPU.

## Plan

1. Read the folder. The previous pass wrote no deliverables (it hit a headless timeout).
2. Check current 1.5B–4B models and Blackwell `sm_120` support, then lock a QLoRA target.
3. Write schema, Spanish prompts, synthetic generator, split/dedupe, train/eval/export scripts, comparison plan, Makefile, README.
4. Prove the CPU path with `py_compile` and a small generator self-test. Do not train.

## Done

- 2026-11-24: folder was empty of deliverables (`prompt.md` and pass logs only). No `PROGRESS.md`, no scripts.
- 2026-11-24 (this pass): full CPU toolkit, plan, and docs. See the dated section below.

## Test results

Latest command, pass 4: `.venv/bin/python -m py_compile scripts/*.py && .venv/bin/python -m scripts.self_test`. Exit 0, `self-test ok`. The 48-row split inside that run is still train 30, val 6, test 12. Primary dry-run: 30 train / 6 val / 0 bad rows, about 37,389 tokens (chars/4), 6 optimizer steps. Ablation dry-run: 4 optimizer steps, `load_in_4bit: False`. The longer prompt is why the token estimate moved from 35,023. Details are in the pass 4 section.

## TODO

- Build `.venv-train` with Python 3.12 and a cu128 PyTorch wheel when the GPU is free. Confirm capability `(12, 0)` and `python -m bitsandbytes`.
- `make generate && make split` for the 12,000-row set. Read `data/split_report.json`. The 80/10/10 ratio is the target for 80 issuers per language. It is not what the 48-row self-test prints. Read the dry-run `chars/3` warning before training.
- Real QLoRA. Measure VRAM at step 1. The 7–10 GB band in `PLAN.md` is not a measurement. Confirm the log says `using prompt/completion columns`. On the ablation, confirm the log lists `in_proj_qkv` and `out_proj` as present and that the load line says `load_in_16bit=True`.
- Score untuned 4B, the fine-tune, and a big model with `--language es`. Run `compare_baseline`. A `provisional: true` result is not a ship call. Score the Q4_K_M GGUF separately from the NF4 adapter.
- Grammar-check `export/factura.gbnf` with llama.cpp. It has not been executed.
- Phase 2: real labeled invoices. Do not read `facturas.db` or `datos/` as a shortcut. `numind/NuExtract3` is a later image-input candidate, not a drop-in score against this schema.

---

## 2026-11-24 — pass 1 (grok2), critique and finish

The previous pass left no deliverables. This pass wrote the toolkit, then reviewed it against the brief and against current Unsloth / bitsandbytes / llama.cpp docs.

### What improved

- Primary model locked to `Qwen/Qwen3-4B-Instruct-2507` QLoRA. Qwen3.5-4B is a bf16 LoRA ablation because Unsloth advises against 4-bit Qwen3.5 (higher quantization error; 4B bf16 LoRA published at about 10 GB; transformers v5). Gemma 4 E4B is rejected as the primary: 4.5B effective, about 8B with per-layer embeddings, so a 16-bit load does not fit in 16 GB. Sources are in `PLAN.md`.
- Parameter count and LoRA size recomputed from the published config: 4,022,468,096 parameters, 33,030,144 LoRA parameters at r=16 (63 MiB bf16), embeddings 742 MiB. VRAM peak is still an estimate.
- `tabla` layout no longer prints schema column names or a `resumen;` row of canonical JSON amounts. That row was answer leakage. Totals are locale-formatted in every layout.
- Earlier realism fixes kept: legal-form suffixes are not doubled, Italian/Portuguese addresses do not get Spanish floors, dates use the local pattern, VAT lines do not say "sobre" in German, email and scan junk are not Spanish on non-Spanish invoices.
- `export/commands.sh` converts with `convert_hf_to_gguf.py` and then quantizes the bf16 GGUF. The previous script passed the Hugging Face folder to `llama-quantize`, which only reads GGUF.
- Trainer: refuses 4-bit Qwen3.5, passes `load_in_16bit` for the ablation, retries `torch_dtype` if `dtype` is rejected, renders Qwen3.5 with `chat_template_kwargs.enable_thinking=false` and drops a render that still contains `<think>`, and does not attach `DataCollatorForCompletionOnlyLM` when `SFTConfig` already has a completion-only flag.
- Docs: `PLAN.md`, `DATASET.md`, `README.md`, `requirements.txt`, `requirements-train.txt`, `Makefile`. `make train` prints the real command and exits 2.

### Test results (CPU only)

Command: `.venv/bin/python -m py_compile scripts/*.py && .venv/bin/python -m scripts.self_test`

Result: exit 0, `self-test ok`.

Observed on the 48-row generate inside that test:

```text
kept 48 of 50 (exact 1, near 1); train 38, val 5, test 5
```

Primary dry-run: `Qwen/Qwen3-4B-Instruct-2507`, `load_in_4bit: True`, 38 train / 5 val / 0 bad rows, about 38,935 tokens (chars/4), 9 optimizer steps. Ablation dry-run: `Qwen/Qwen3.5-4B`, `load_in_4bit: False`, dropout 0, 6 steps. Neither dry-run imported torch.

`data/sample.jsonl` rewritten by the same test: 8 rows, seed 7, default weights, at least 3 Spanish. `export/Modelfile` and `export/commands.sh` rewritten. `commands.sh` contains `convert_hf_to_gguf.py` and quantizes `export/qwen3-4b-instruct-2507-factura-bf16.gguf`.

Data venv: Python 3.14.8, faker 40.63.0, reportlab 5.1.0, PyYAML 6.0.4, jsonschema 4.26.0.

`make check` was run after the Makefile landed. Same self-test, exit 0. `make train` prints the real command and exits 2. It does not load a model.

Not run: training, model download, `python -m bitsandbytes`, llama.cpp, ollama, any GPU command.

### Remaining TODO

- Training venv and the sm_120 probe, when the GPU is free.
- Full 12k generate, the QLoRA run, step-1 VRAM.
- Three-way eval and the ship / skip-finetune / iterate call.
- llama.cpp grammar spot check.
- Real invoices, as a later labeling pass outside `facturas.db`.

---

## 2026-11-24 — pass 2 (grok2), critique and fixes

Pass 1 left a working CPU toolkit. This pass checked the model choice against current cards, then fixed generator, split, loss masking, LoRA targeting, the grammar, and the ship rule. Docs match the green self-test below. No git commit.

### What improved

- Primary stays `Qwen/Qwen3-4B-Instruct-2507` QLoRA. The model card's non-thinking MMLU-Pro is 69.6. Qwen3.5-4B's headline 79.1 is the default thinking-mode table, so it is not a matched comparison. Qwen3.6 is 27B and 35B-A3B only. Qwen3.8 is 27B and 2.4T-A95B. No new in-band dense. Qwen3-1.7B non-thinking MMLU-Pro on the Qwen3.5-2B table is 40.2. Qwen3.5-2B non-thinking is 55.3, with Unsloth's ~5 GB bf16 LoRA; it is a tight-VRAM fallback and has no YAML. Parameter counts in `PLAN.md` are unchanged: 4,022,468,096 total, 33,030,144 LoRA parameters, 63 MiB bf16.
- Both YAMLs use LoRA dropout 0.0. Unsloth's fast kernel, and the 7–10 GB planning band, assume that. Weight decay stays 0.01 on the primary.
- Training rows are a prompt/completion split (`completion_only_loss=True`, `assistant_only_loss=False`). A render that still contains `<think>` is dropped. Unsloth falls back only when the import fails. `from_pretrained` does not load twice. The ablation target list adds `in_proj_*` and `linattn_*`. The trainer keeps existing text `nn.Linear` leaves and freezes vision, audio, and MTP.
- German USt-IdNr uses ISO 7064 MOD 11,10. The self-test locks `DE136695976` and rejects a flipped digit. Ireland stays format-only. Amounts cannot be `-0.00`. The page never prints an ISO date or a category enum id. Simplified invoices stay near the €400 band. Line base is `qty * price * (1 - discount/100)`. Portuguese surcharge label is `Sobretaxa`. PDFs use DejaVu Sans when the system font is already installed.
- The split is per language. Fewer than three issuers stay in train. Three or more reserve an issuer for val and test when the 10% target would otherwise get nothing. The 48-row self-test therefore moved from train 38 / val 5 / test 5 to train 30 / val 6 / test 12. That is three issuers per language, not the 12k ratio.
- Eval stores fuzzy rates, scores one language with `--language`, and reports numeric consistency among schema-valid predictions. `2026-02-31` fails the hand validator. A mixed-language report cannot ship. The grammar uses `tax_id` and a longer-first integer. The Modelfile sets seed 3407. `commands.sh` says to score Q4_K_M separately and cites TRL discussion 7231.

### Test results (CPU only)

Command, from `/home/yss/Documents/ai-jobs/finetune-plan`:

```text
.venv/bin/python -m py_compile scripts/*.py && .venv/bin/python -m scripts.self_test
```

Result: exit 0, `self-test ok`.

Observed on the 48-row generate inside that test:

```text
kept 48 of 50 (exact 1, near 1); train 30, val 6, test 12
```

Primary dry-run: `Qwen/Qwen3-4B-Instruct-2507`, `load_in_4bit: True`, dropout 0.0, 30 train / 6 val / 0 bad rows, about 33,994 tokens (chars/4), 6 optimizer steps. Ablation dry-run: `Qwen/Qwen3.5-4B`, `load_in_4bit: False`, dropout 0.0, DeltaNet target names listed, 4 optimizer steps. Both printed the prompt/completion loss note. Neither imported torch.

Not run: training, model download, `python -m bitsandbytes`, llama.cpp, ollama, any GPU command, `make generate` for the 12,000-row set.

### Remaining TODO

- Training venv and the sm_120 probe, when the GPU is free.
- Full 12k generate and split. Confirm per-language ratios in `data/split_report.json` before quoting 80/10/10.
- The QLoRA run, step-1 VRAM, and a check that the loss is on the assistant span.
- Three-way eval on `--language es`, then the ship / skip-finetune / iterate call. Score the Q4_K_M GGUF on its own.
- llama.cpp grammar spot check.
- Real invoices, as a later labeling pass outside `facturas.db`.

---

## 2026-11-24 — pass 3 (grok2), critique and fixes

Pass 2 left a working CPU toolkit and a model choice that still holds. This pass checked the Blackwell and Qwen3.5 claims against current docs, then fixed cases where the gold JSON was not on the page. No git commit. No training, no download, no GPU.

### What was already right

- Primary stays `Qwen/Qwen3-4B-Instruct-2507` QLoRA. No new dense model in the 1.5B–4B band replaces it. Qwen3.6 and Qwen3.8 are still 27B and larger. Unsloth still says not to 4-bit Qwen3.5, and still publishes about 10 GB for 4B bf16 LoRA. bitsandbytes' install table (checked 2026-11-24) puts `sm_120` on the CUDA 12.8 and CUDA 13.0–13.2 Linux wheels, and stops the 11.8–12.6 wheels at `sm_90`. The May 2026 maintainer note on issue 1937 matches that.
- Qwen3-4B parameter arithmetic is unchanged: 4,022,468,096 total, 3,633,315,840 linear weights, 33,030,144 LoRA parameters, 63 MiB bf16. Recomputed this pass from the published shapes.
- The 48-row issuer split is still train 30 / val 6 / test 12. That is the three-issuer reservation, not the 12k ratio.

### What was wrong

- Simplified tickets printed only the line base. Quantity, unit price and discount were in the gold JSON and not on the page, so those fields were not extractable.
- The classic table kept 42 characters of the description. Several catalog phrases are longer, so the target string was cut.
- Arithmetic noise used a raw substring replace. `12,00 €` is inside `112,00 €`, and `234,56 €` is inside the French grouping `1 234,56 €`, so the noise could edit a line amount and leave the printed total alone.
- The semicolon header used the long summary label (`Base imponible`, `Total HT`) instead of `labels['base_col']`.
- `num_predict` 1024 is short of a 12-line object. `num_ctx` is now 8192 and `num_predict` is 2048. Qwen3-4B bf16 KV at 8192 tokens is about 1.1 GB.
- Numeric consistency checked the invoice identity and not `cantidad * precio * (1 - descuento/100) = base`. A schema-valid object can still have a broken line.
- `decide()` mentioned a small Spanish n in the reasons and still returned `ship` with no `provisional` flag. A missing n was not provisional at all.
- The ablation called `from_pretrained` with `load_in_16bit` unconditionally. Unsloth turns 4-bit back on unless that flag is set, and an install without the argument would have thrown or, worse, quantized Qwen3.5. The loader now passes the flag only when the signature accepts it, and exits if a 16-bit load cannot say so.
- German simplified invoices could exceed the €250 Kleinbetragsrechnung cap (§33 UStDV, still €250 brutto in 2026) while wearing that label. Unit price on those rows now stops at €39.99.
- PDF lines were sliced at 140 characters. They wrap at 100.

### What improved

- Simplified, modern and the line list now print quantity, unit price, VAT rate and line base. A zero discount is omitted. The Spanish prompt says to emit `"0.00"` in that case.
- Descriptions are printed in full. Dates run through 2026-11-24.
- Arithmetic noise changes the last whole total only.
- The grammar uses `unsigned_money` for `cantidad`. Price and line base can still be negative on a credit note.
- Consistency now includes the line formula and the rate breakdown. The report adds `line_math_rate` on the schema-valid denominator.
- `decide()` returns `provisional: true` when Spanish n is missing or below 300.
- Qwen3.5 text LoRA at r=16, vision excluded, is 32,464,896 parameters, about 62 MiB bf16, from the published config (24 DeltaNet layers, 8 full-attention layers, output-gated `q_proj`). The trainer still prints the leaves it actually finds. `conv1d` stays frozen. The first ablation log must show `in_proj_qkv` and `out_proj`.
- Training turns `use_cache` off and skips eval when rendering leaves no validation rows.
- Dry-run names a missing train file instead of raising `FileNotFoundError`, and warns when chars/3 exceeds `max_seq_length`.
- `numind/NuExtract3` is documented as a later image-input model. The model card's top row, NuExtract3.4-4B-RL, is 0.651 ± 0.019 on their set against 0.417 ± 0.031 for untuned Qwen3.5-4B. It does not enter the ship rule. Its template is not this schema.

### Test results (CPU only)

Command, from `/home/yss/Documents/ai-jobs/finetune-plan`, run twice (the second after a one-space join fix):

```text
.venv/bin/python -m py_compile scripts/*.py && .venv/bin/python -m scripts.self_test
```

Result: exit 0, `self-test ok`.

```text
kept 48 of 50 (exact 1, near 1); train 30, val 6, test 12
```

Primary dry-run: `Qwen/Qwen3-4B-Instruct-2507`, `load_in_4bit: True`, dropout 0.0, 30 train / 6 val / 0 bad rows, about 35,023 tokens (chars/4), 6 optimizer steps. Ablation dry-run: `Qwen/Qwen3.5-4B`, `load_in_4bit: False`, dropout 0.0, 4 optimizer steps. Both printed the prompt/completion loss note. Neither imported torch. No `chars/3` warning on this 30-row train file.

New checks that passed in that run: full descriptions on the page, simplified quantity and unit price visible, German simplified price ≤ €39.99 and total under €250, Spanish simplified prices still above €40, arithmetic noise leaving `112,00 €` and `1 234,56 €` intact, a 50% discount that is schema-valid but fails the line formula, `provisional` true at n=12 and when n is omitted, `provisional` false at n=400, `num_ctx 8192`, `num_predict 2048`, and `cantidad` bound to `unsigned_money`.

Not run: training, model download, `python -m bitsandbytes`, llama.cpp, ollama, any GPU command, `make generate` for the 12,000-row set.

### Remaining TODO

- Training venv and the sm_120 probe, when the GPU is free.
- Full 12k generate and split. Confirm per-language ratios in `data/split_report.json` before quoting 80/10/10. Read the dry-run length warning.
- The QLoRA run, step-1 VRAM, and a check that the loss is on the assistant span. On the ablation, `load_in_16bit=True` and the DeltaNet leaf names.
- Three-way eval on `--language es`, then the ship / skip-finetune / iterate call. Ignore a provisional label. Score the Q4_K_M GGUF on its own.
- llama.cpp grammar spot check.
- Real invoices, as a later labeling pass outside `facturas.db`.

---

## 2026-11-24 — pass 4 (grok2), critique and fixes

Pass 3 left a working CPU toolkit and a model choice that still holds. This pass rechecked the model and Blackwell claims, then fixed cases where the page and the gold JSON disagreed, and where the comparison protocol still used a token budget the Modelfile had already abandoned. No git commit. No training, no download, no GPU.

### What was already right

- Primary stays `Qwen/Qwen3-4B-Instruct-2507` QLoRA. Rechecked 2026-11-24: Unsloth's Qwen3.5 page still says not to 4-bit that family and still publishes about 10 GB for 4B bf16 LoRA. The bitsandbytes install table still puts `sm_120` on the CUDA 12.8 and CUDA 13.0–13.2 Linux wheels, and still stops the 11.8–12.6 wheels at `sm_90`. Gemma 4 E4B is still 4.5B effective and about 8B with per-layer embeddings (MMLU-Pro 69.4). Gemma 4 E2B is 2.3B effective, 5.1B with embeddings, MMLU-Pro 60.0. Qwen3.6 and Qwen3.8 still have no dense model inside 1.5B–4B. The newest dense name in that line is a 27B.
- Qwen3-4B parameter arithmetic is unchanged: 4,022,468,096 total, 33,030,144 LoRA parameters, 63 MiB bf16. Qwen3.5 text LoRA at r=16, vision excluded, stays 32,464,896 parameters, about 62 MiB bf16.
- The 48-row issuer split is still train 30 / val 6 / test 12. That is the three-issuer reservation, not the 12k ratio.
- An October 2026 third-party recipe did fit NF4 LoRA of Qwen3.5-4B on a 12 GB card (about 6.7 GB peak, short sequences). That shows a 4-bit load can fit. Unsloth's objection is quantization error. This repo still refuses 4-bit Qwen3.5.

### What was wrong

- Label noise could rewrite a Spanish CIF. `B` and `S` are in the confusable set, and the gold id stayed clean, so the target was an identifier that was not on the page. On 80 unprotected renders of `B12345674`, one lost the `B`. The arithmetic does not determine that letter.
- PT, FR, IT, and DE had no email chrome. `render_email` fell back to the Spanish "Hola," / "Adjuntamos la factura". Those languages now have their own greeting, and the layout is in the mix.
- A two-column header padded to 40 characters and kept going when the left party was longer, so the other party's tax id sat on the same line. Lines longer than 38 characters now stack.
- A semicolon inside a tabla cell added a column. Cells replace `;` and newlines.
- `S.Coop.` collapsed to the token `scoop`, which was not in the legal-form list, so the generator appended `S.L.U.` as well.
- The comparison section of `PLAN.md` still said `num_predict` 1024. The Modelfile has been 2048 since pass 3. `--protocol` now prints the Modelfile budget.
- The scorer's line F1 can be 1 when the quantity is wrong, because it only requires a similar description and an equal base. `line_math_rate` checks the prediction against itself. Neither is gold agreement on quantity and price.
- The dry-run accepted a schema-valid assistant JSON whose total did not close.
- The German check digit used `11 - P` and only special-cased 10. The ISO definition is `(11 - P) mod 10`. Every reachable product on an 8-digit body already matched; `P = 0` is unreachable here and used to return `"11"`.
- The Qwen3.5 ablation loaded through `FastLanguageModel` only. Unsloth treats that checkpoint as a vision-language model and documents `FastModel` for it.

### What improved

- Label noise masks the printed issuer id, the printed client id, and the invoice number, including a spaced CIF such as `B123 4567 4`. Names and headings are still noised. The Spanish prompt says to copy the tax id, add the country prefix, strip spaces, and not to repair a damaged id. It also says `€` is EUR, `£` is GBP, and that a missing expense phrase is inferred from the lines, with `otro` only when nothing fits.
- `line_fields` reports index-aligned exact rates for description, quantity, unit price, discount, VAT rate, and line base, plus a line-count match rate. `emisor.direccion` is in the headline field report. It is not a ship gate.
- The dry-run rejects a schema-valid row whose line formula or invoice identity does not close.
- The ablation tries Unsloth `FastModel`, then `FastLanguageModel`. The primary stays on `FastLanguageModel`. A failed import is still the only fallback. A failed `from_pretrained` still stops.
- Gemma 3 4B is named in `PLAN.md` as a dense QLoRA candidate this repo does not train. The chat template and the grammar stay on Qwen.

### Test results (CPU only)

Command, from `/home/yss/Documents/ai-jobs/finetune-plan`:

```text
.venv/bin/python -m py_compile scripts/*.py && .venv/bin/python -m scripts.self_test
```

Result: exit 0, `self-test ok`. Run twice. The second run was after the `S.Coop.` fix. Both printed:

```text
kept 48 of 50 (exact 1, near 1); train 30, val 6, test 12
```

Primary dry-run: `Qwen/Qwen3-4B-Instruct-2507`, `load_in_4bit: True`, dropout 0.0, 30 train / 6 val / 0 bad rows, about 37,389 tokens (chars/4), 6 optimizer steps. Ablation dry-run: `Qwen/Qwen3.5-4B`, `load_in_4bit: False`, dropout 0.0, 4 optimizer steps. Both printed the prompt/completion loss note. Neither imported torch. No `chars/3` warning on this 30-row train file.

New checks that passed: protected `B12345674` and spaced `B123 4567 4` across 30 label-noise seeds, German/French/Italian/Portuguese email greetings, tabla cells with no extra semicolon, a long party stacked off the other tax id, `S.Coop.` left without a second suffix, `line_fields` exact on quantity, price, and base, `emisor.direccion` exact, a schema-valid `total` of `0.00` rejected by the dry-run row check, and `protocol()["inference"]["num_predict"] == 2048`.

A separate 80-seed probe, not part of `make check`, rewrote an unprotected `B12345674` once. A generated labels row kept the spaced printed id `ES86 3640 87F`.

Not run: training, model download, `python -m bitsandbytes`, llama.cpp, ollama, any GPU command, `make generate` for the 12,000-row set. The `FastModel` import is untested here because that would import Unsloth.

### Remaining TODO

- Training venv and the sm_120 probe, when the GPU is free. On the ablation log, confirm `unsloth loader: FastModel`, `load_in_16bit=True`, and the DeltaNet leaf names.
- Full 12k generate and split. Confirm per-language ratios in `data/split_report.json` before quoting 80/10/10. Read the dry-run length warning.
- The QLoRA run, step-1 VRAM, and a check that the loss is on the assistant span.
- Three-way eval on `--language es` with the Modelfile budget (`num_predict` 2048), then the ship / skip-finetune / iterate call. Ignore a provisional label. Score the Q4_K_M GGUF on its own. Read `line_fields`, not only `line_f1`.
- llama.cpp grammar spot check.
- Real invoices, as a later labeling pass outside `facturas.db`.
