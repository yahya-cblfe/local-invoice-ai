# Local Invoice AI (FacturaLocal)

Offline reader for Spanish invoices that runs **on the user's own computer**. It decides whether a document is an invoice at all, extracts the key fields (supplier and customer NIF/CIF, number, date, taxable base, IVA per rate, IRPF withholding, total), classifies it as income or expense and by expense category, checks that the numbers add up, and sends anything doubtful to a **human review queue**. Output is CSV/JSON for the accountant (gestoría) plus income and expense ledgers with IVA per invoice.

No cloud: documents never leave the machine and the API listens on `127.0.0.1` only. It runs on an ordinary CPU laptop with a rules engine; a small fine-tuned model (Qwen3-1.7B + LoRA, about 1.1 GB, served by local Ollama) is optional for unusual layouts and phone photos.

> It reads invoices and keeps IVA records. It does not file taxes, does not calculate the cuota de autónomos and is not a substitute for an accountant.

## Easy way to see it

No public live link: it is a desktop/local product by design. The walkthrough below uses fictional documents only.

![Walkthrough: upload a phone photo, review queue, register, pilot report](docs/capturas/recorrido.gif)

| Upload (phone photo) | Review queue | Register | Pilot report |
|---|---|---|---|
| ![](docs/capturas/1_subir_foto_movil.png) | ![](docs/capturas/2_revision.png) | ![](docs/capturas/3_registro.png) | ![](docs/capturas/4_piloto.png) |

1. A simulated phone photo (sheet on a table, shadow, angle) is cropped, levelled and read by two OCR engines. They agree, so it is accepted.
2. The review queue: a total that does not match base + IVA, and a doubtful invoice number (highlighted, with a link to the original).
3. The register: PDFs, scans, receipts and phone photos. Quotes and delivery notes are marked "not an invoice" and left out of totals and exports.
4. Pilot report: sample-based audit of accuracy on the user's own invoices.

Silent MP4 version: [`docs/capturas/recorrido.mp4`](docs/capturas/recorrido.mp4).

## Architecture

```mermaid
flowchart LR
    subgraph In["Inputs"]
        PDF["PDF (text or scanned)"]
        IMG["Phone photos, receipts<br/>PNG/JPG/TIFF/WEBP"]
        EML["Saved emails (.eml)"]
        XML["E-invoices: Facturae .xml/.xsig,<br/>UBL/Peppol, CII, Factur-X/ZUGFeRD"]
    end

    In --> Ingest["ingest.py<br/>type detection · batch split (segment.py)"]
    Ingest --> Foto["foto.py<br/>crop, deskew, light"]
    Foto --> OCR["OCR: tesseract<br/>+ second reader RapidOCR"]
    Ingest -- "text layer / XML" --> Parse
    OCR --> Parse["extract_rules.py + parse.py<br/>rules engine"]
    Parse --> Hybrid{"Hybrid mode?<br/>(hardware.py picks level)"}
    Hybrid -- "yes" --> LLM["Local Ollama<br/>FacturaLocal 1.7B LoRA"]
    Hybrid -- "Office level" --> Second["segundo.py<br/>second model with veto"]
    LLM --> Validate
    Second --> Validate
    Hybrid -- "rules only" --> Validate["validate.py · nif.py · qr.py<br/>base + IVA − IRPF = total,<br/>NIF checksum, duplicates, VeriFactu QR"]
    Validate --> Classify["classify.py<br/>income/expense, category"]
    Classify --> Store[("SQLite register<br/>+ originals")]
    Store --> Review["Review queue<br/>(web UI / CLI)"]
    Store --> Export["CSV / JSON / ledgers<br/>accounting templates"]
    Store --> API["REST API 127.0.0.1:8765<br/>CLI · watch folder"]
```

Design choices (details in [ARCHITECTURE.md](ARCHITECTURE.md) and [DECISIONS.md](DECISIONS.md)):

- **The worst outcome is a silent error** (a wrong field that is accepted without review). Every metric tracks it separately, and accuracy is traded for safety where needed.
- **Hardware levels chosen automatically** at start-up: rules only (any computer, under 1 s/document), basic laptop (rules + 1.7B model on CPU, about 4-5 s), office (adds a second reader that can veto, which removed the last silent error in testing).
- **Blind evaluation**: new test sets are written by an agent that never saw the extractor code, committed before scoring, and scored once.
- **Model shipping rule**: a newer LoRA (v3) scored higher on one blind set but had one more silent error, so v1 stays the default.

## Measured accuracy (fictional documents, 27 Nov 2026)

"All key fields" = issuer NIF, number, date, base, IVA and total all correct. Blind set 19 (60 documents written after all previous fixes; Valencian, Catalan and German formats included):

| Mode | Digital | Scanned | Phone photo | Receipt photo | Silent errors |
|---|---|---|---|---|---|
| Rules only | 57 % | 57 % | 50 % | 17 % | 2 |
| Hybrid (rules + fine-tuned 1.7B, CPU) | 79 % | 71 % | 64 % | 25 % | 1 |

Tuning sets (not blind): synthetic 92-98 %, scanned 94-100 %, phone photos 96-98 %, e-invoice XML 100 %. Real client documents have **not** been measured yet; that is what the built-in pilot report is for. Full numbers in [docs/eval.md](docs/eval.md).

## Stack

Python 3.10+, FastAPI, SQLite · tesseract + RapidOCR (PaddleOCR models), poppler, zbar · Ollama for the local model · Qwen3-1.7B fine-tuned with LoRA (training scripts in `scripts/` and [`finetune-plan/`](finetune-plan/README.md)) · pytest.

## Repository layout

| Path | What it is |
|---|---|
| `facturalocal/` | The package: ingest, OCR, rules extraction, LLM client, validation, classification, store, export, API, CLI, watch folder, pilot report |
| `facturalocal/synth/` | Synthetic invoice generator (fictional companies, 10 layouts, OCR noise, negatives) |
| `facturalocal/models/` | Small naive Bayes classifiers (JSON), trained on synthetic data |
| `scripts/` | Dataset builders, LoRA training/merge, evaluation and regression scripts, demo scripts |
| `samples/` | 19 fictional demo documents, each with its ground truth (`.verdad.json`) |
| `eval/` | Evaluation sets (fictional, hand-written imitations of real formats) and results |
| `finetune-plan/` | The QLoRA fine-tuning plan for a 16 GB GPU: model choice, VRAM budget, dataset spec, configs, scripts |
| `tests/` | pytest suite |
| `LEEME.md` | Original detailed README in Spanish (install, CLI, API, checks, modes) |

## Setup

```bash
# system: poppler, tesseract (+ Spanish data), optional zbar
#   Debian: sudo apt install poppler-utils tesseract-ocr tesseract-ocr-spa zbar-tools
python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
cp .env.example .env                       # placeholders only; put your own NIF in FACTURALOCAL_MIS_NIFS
.venv/bin/python -m pytest -q
.venv/bin/facturalocal --mis-nifs B17345679 procesar samples/   # B17345679 = the fictional demo company
.venv/bin/facturalocal servir              # web UI + API on http://127.0.0.1:8765
```

Optional hybrid mode: install [Ollama](https://ollama.com) and register the model with `export/Modelfile`. Model weights are not included in this repo.

## What is not in this repo

No real invoices, client data or personal tax data. Training runs, model weights (`runs/`, `models/`, `*.gguf`, `*.safetensors`), local registers (`*.sqlite`), the vendored `llama.cpp` and sales material were left out. All companies, people and NIFs in samples and evaluation sets are fictional (valid checksums, invented entities).
