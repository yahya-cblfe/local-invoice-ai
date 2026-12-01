# DECISIONS — fine-tune push towards "perfect with small models" (26/11/2026, 00:40–09:00)

Instruction (Yahya, 26/11 00:36): fine-tune until it is perfect with small models; open source allowed.
Target: ≥ 98 % all-key-fields correct and 0 silent errors on held-out scans and phone photos, plus the
120-doc Ollama bench. Small = ≤ ~4 B parameters, fits the 16 GB RTX 5060 Ti; the product must still run on a
CPU laptop.

## Starting point (measured 00:40–01:05, before any change)

| set (rules mode) | all-key | silent |
|---|---|---|
| scanned realistic 1–13 (`realistas_jpg*`, 136 docs) | 84.8–93.8 % | 0 % |
| phone photos sets 1–5 (tuning) / 6–13 (held-out) | 78.3 % / 88.9 % | 2.2 % / 0 % |
| **ticket photos (new, blind, 46 photos, f95b24c)** | **0 %** (detection 59 %) | 2.5 % |
| LoRA v1, hybrid, photos 1–5 / 6–13 | 82.6 % / 85.7 % | 2.2 % / 0 % |
| LoRA v1, model alone, realistic digital sets | 50–100 % | up to 14 % |

What this says:
1. **OCR is the bottleneck on photos, not extraction.** Ticket photos lose decimal commas ("34,30" → "3430")
   and shadowed strips come out as gibberish; no extractor can recover fields that are not in the text.
2. **The LoRA v1 does not generalise to formats it never saw.** It was trained on 8 synthetic layouts; on the
   hand-written sets it is worse than the rules and hybrid adds little. More of the same synthetic data was
   already tried (v2) and did not help.
3. The NB category classifier is overconfident outside the synthetic distribution (third-party set 68 %).

## Decisions (in the order they will be worked)

### D1. Fresh blind sets frozen first
Hand-written sets 14–16 (30 docs, new sectors) plus scanned / phone-photo / ticket-photo versions are written
and committed *before* any tuning (`eval/ciego/`, not globbed by `regresion.py`, written by a separate agent
that cannot see the extraction code). Final numbers are quoted on these; the old sets are no longer blind for
the rules. `tickets_foto` (f95b24c) is also blind: it is never used for tuning; a separate ticket-photo set
with a different seed is used for development.

### D2. OCR: benchmark an open OCR engine against tesseract by character error rate
Ground-truth text exists for every realistic doc, so OCR engines can be compared by CER against the source
text, on tuning images only, without looking at extraction scores. Candidates (commercial-use licences):
RapidOCR = PaddleOCR PP-OCR models on ONNX Runtime (Apache-2.0, CPU-fast, pip); docTR (Apache-2.0).
Excluded: Surya (GPL code, weights with revenue restrictions), Qwen2.5-VL-3B (research licence).
Rule: a new engine only ships if it lowers CER on photos **and** does not raise it on scans; output must be
re-laid out into lines (boxes → rows) because the rules engine depends on line structure.
Optional, later: a small Apache-2.0 VLM (Qwen3-VL-2B) as a second reader for documents that end in review.

### D3. LoRA v3 on varied, *OCR-degraded* training data — never on any eval document
- New procedural generator features drawn from the failure classes seen in 13 realistic sets (IVA included,
  recargo, IRPF, suplidos/fees outside the base, client block first, totals boxed first, tickets, Catalan /
  English, two-page, negatives of many kinds), randomised labels/orders/widths.
- Rendered as scans, page photos and ticket photos and passed through the *product's* OCR, so the model
  learns to repair real OCR noise (missing decimal commas, broken labels) using the arithmetic.
- Base model: Qwen3-1.7B (Apache-2.0) as v1; also try Qwen3-4B (fits in bf16 LoRA with the VRAM cap) and
  Qwen3-0.6B for speed. Pick by held-out realistic score (the 13 hand-written sets are unseen by the model:
  they stay out of the training data, so they are a fair model test).
- Ship only if hybrid ≥ rules on every set and silent errors do not rise.

### D4. Silent errors → review, by agreement
Hybrid already sends rules/model disagreements to review. Extend with self-consistency only where cheap:
an OCR-damaged amount that is "repaired" by the arithmetic is accepted only when rules or the model see the
same value, otherwise review.

### D5. Category: replace / calibrate the NB classifier
Train a calibrated linear model (logistic regression, own code or scikit-learn BSD) on more varied
synthetic text; low-confidence predictions are marked uncertain instead of guessed. Category is not a key
field, so this comes after D2–D4.

### D6. Bench
Re-run the 120-doc Ollama CPU bench with the fixed client (allowed again by the 26/11 instruction) for v1,
and for any new exported model.

Honesty rules: held-out sets stay blind; every number in STATUS states which set and whether it is blind;
regressions are reported, not hidden. Licences in `docs/LICENCIAS.md`.

## Outcome (26/11, 06:10) — what was done, what was not

| decision | status | measured effect |
|---|---|---|
| D1 blind sets first | done: sets 14–16 (+scan/photo/ticket, 144 docs) frozen a547807; fresh set 17 (40 docs) written after all fixes by an agent that never saw the code | the only numbers quoted as "blind" |
| D2 second OCR engine | done: RapidOCR (PaddleOCR PP-OCRv6 small, ONNX, Apache-2.0) as a *second reading*, not a replacement (alone it was worse on scans: CER 0.105 vs 0.084) | blind 14–16 scans 45.5 → 63.6 %, photos 36.4 → 50.0 %, tickets 0 → 37.5/40 % |
| D3 LoRA v3 | **trained 27/11, not shipped**: 5500 synthetic docs (60 % through real OCR of scans/photos/tickets), 1 epoch, 31 min. Hybrid vs v1: blind set 19 79→86 / 71→79 / 64→79 / 25→25 % (dig/scan/photo/ticket), 120-doc bench 95.8 = 95.8 % with fewer reviews (24→17 %), but set 18 slightly worse, llm-only mode 90.6→81.3 %, and 2 vs 1 silent errors over sets 17–19 (152 docs). D3's own rule (silent errors must not rise) → v1 stays default; v3 kept as `facturalocal-v3` for tests | v1 |
| D4 agreement → review | done (`process_dual`, policy picked among 5 variants on tuning sets) + arithmetic-proven OCR amount repairs (`ocr_fix.py`) | silent errors on tuning image sets → 0; blind set 17: 0/40 silent |
| D5 category | not done (category is not a key field; earlier tempering experiment rejected) | — |
| D6 Ollama bench | done (CPU, fixed client): agreement with bf16 32 → 99.3 %, hybrid 95.8 % all-key, 0 silent, p50 4.6 s/doc | |

Target ≥ 98 % all-key on held-out scans and photos: **not reached.** Blind set 17 (fresh formats): digital 50 %, scanned 40 %,
photos 50 %, tickets 0 % (4 photos) — with 0 silent errors and 100 % detection. The OCR work generalises (scans/photos
of set 17 rose from 30/20 % to 40/50 % against the pre-push product); unseen *layouts* are now the limit, which is what
D3 (a model trained on varied, OCR-degraded layouts) was meant to address — the next session's first job.

## D7 (27/11). Use the hardware the client has: tiers, measured before shipped

Owner request: work on every machine, from a basic laptop to an average business desktop, using general small models
(qwen3 1.7b / 4b / 8b / 14b, already in Ollama) where they help. Decision written before measuring.

**Tiers to test (not assumed):**
- (a) **Sin modelo** — rules only (today's default). Any computer.
- (b) **Portátil básico** — rules + fine-tuned 1.7B v1 on CPU (today's hybrid). ~2 GB RAM free, no GPU.
- (c) **Portátil de oficina / sobremesa** — hybrid v1 + a general model (qwen3 4b or 8b) as an *independent second reader*.
- (d) **Sobremesa potente / GPU** — same as (c) with 8b/14b.
- (e) variant for (b)/(c): **v1 + v3 agreement** (two fine-tuned 1.7B models; cheap, CPU-friendly).

**How a second reader is used (agreement policy):**
- It reads the OCR text (both OCR readings when there are two) with a JSON-schema-constrained output (`format` in
  Ollama). General models were not trained on our output, so the grammar is used for them (the "no grammar" rule of
  D3/diag-ollama applies only to our own Q4 fine-tune).
- *Veto* (safety): a document hybrid would accept automatically is accepted only if the second reader agrees on every
  key field (invoice or not, issuer NIF, number, date, base, VAT, total); any disagreement → review with reason
  `segundo_lector`. This can only add reviews, never silent errors.
- *Rescue* (more automation), tested separately: a document in review only for "soft" reasons (low confidence, OCR
  readings differ, rules/model disagree) is accepted if the second reader agrees with the kept values on every key
  field **and** the arithmetic check passes. Ships only if silent errors do not rise.
- Also measured: each general model as **sole extractor** (product `llm` mode with its validators).

**Measurement:** 120-doc synthetic bench (holdout, holdout2, eval_jpg; first 40 each) and sets 17–19 per type
(digital / scanned / phone photo / ticket photo). Set 19 has had no fixes since its blind scoring; sets 17–18 had rule
fixes (not blind for rules) but no model has seen any of them. Policy choices (veto vs rescue, which reasons are
"soft") are made on the bench + tuning sets (`tickets_foto_ajuste`, `fotos_movil`), not on sets 17–19. Per
configuration: all-key %, automatic+correct, review rate, **silent errors**, s/doc on GPU and on CPU (`num_gpu: 0`),
RAM/VRAM.

**Ship rule:** a configuration becomes a tier default only if silent errors do not rise vs hybrid v1 on the same
documents. Automatic tier choice: a hardware check (RAM, NVIDIA/AMD/Apple GPU memory, installed Ollama models) picks
the best shipped tier and the web page / CLI say in one plain-Spanish line which mode runs and why; the user can
override with `FACTURALOCAL_MODO` / `FACTURALOCAL_NIVEL`.

**D7 outcome (27/11, measured on 374 docs, `eval/lectores-resultados.json`):** a second reader does not raise accuracy
(values stay the hybrid's); it decides what is accepted unattended. Strict veto is safe but costly (qwen3:4b: 70 → 57
automatic of 152); the *credible* veto (chosen on bench + tuning sets only) keeps 70/152 with **0 silent errors**
(hybrid v1: 71/152, 1 silent — a set-19 ticket). v3 and qwen3:1.7b as readers: also 0 silent, 67 and 65 automatic.
qwen3:8b/14b readers: 1 silent (they agree with the wrong ticket value), slower → no "potente" level ships. Rescue
raises silent errors with every reader → not shipped. General models as sole extractor: 2–5 silent on sets 17–19 and
7–11 on the ticket tuning set → never used alone. Shipped (hardware.py): reglas / basico (hybrid v1) / oficina (v1 +
qwen3:4b on GPU ≥ 6 GB, else v3 on CPU with ≥ 8 GB RAM, else qwen3:4b on CPU with ≥ 16 GB), credible veto, no rescue.
Evidence is thin on the safety side (one error avoided); the cost side (1–4 more reviews per 152) is well measured.
