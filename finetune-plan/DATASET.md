# Dataset format

English notes for the invoice JSONL. The chat text the model sees is Spanish (`prompts/system_es.txt`, `prompts/user_es.txt`). One training example is one invoice: a document string in, one JSON object out.

## Files

| File | Role |
| --- | --- |
| `data/raw.jsonl` | Generator output. Gitignored. |
| `data/train.jsonl`, `data/val.jsonl`, `data/test.jsonl` | After dedupe and the issuer split. Gitignored. |
| `data/*.messages.jsonl` | Same splits, reduced to `id` and `messages`, which is what SFT reads. |
| `data/split_report.json` | Exact/near drop counts and per-language split sizes. |
| `data/sample.jsonl` | Eight rows, seed 7, default language weights. Checked in so the format is visible without a 12k run. |
| `data/pdf/` | Optional ReportLab renders of the clean text, every 50th row when `--pdf-dir` is set. Gitignored. |

`scripts/train_qlora.py` reads the `messages` field. Extra keys are ignored by training and used by the scorer.

## Record

Each line is one JSON object:

```json
{
  "id": "inv_7_000000",
  "language": "es",
  "country": "ES",
  "layout": "clasica",
  "noise": "none",
  "issuer_id": "ESB12345674",
  "category_printed": false,
  "text": "FACTURA\n...",
  "gold": {"emisor": {"nombre": "...", "direccion": "..."}, "nif": "ESB12345674"},
  "messages": [
    {"role": "system", "content": "<prompts/system_es.txt>"},
    {"role": "user", "content": "Extrae los campos de esta factura.\n\nDocumento:\n---\n...\n---"},
    {"role": "assistant", "content": "{\"base_imponible\":\"100.00\",...}"}
  ]
}
```

`gold` is the same object as the assistant message, before serialization. `issuer_id` equals `gold.nif`. A PDF path is added only when a PDF was written.

Roles are exactly `system`, `user`, `assistant`, in that order. The dry-run rejects any other shape, and it rejects an assistant message that is not schema-valid.

## Assistant JSON

The assistant string is `json.dumps(..., ensure_ascii=False, separators=(",", ":"), sort_keys=True)`. Key order is part of the training target so the GBNF in `export/factura.gbnf` can require one order. The scorer parses JSON and ignores key order.

Amounts are strings with a dot and two decimals (`1234.56`, `-10.00`). Dates are `YYYY-MM-DD`. `nif` is the issuer id with a country prefix and no spaces: `ES`, `PT`, `FR`, `IT`, `DE`, `GB`, or `IE`. The client id, when present, lives in `receptor.nif`. A simplified invoice sets `receptor.nombre`, `receptor.nif`, and `receptor.direccion` to `null`.

`tipo_iva` is that single rate when `desglose_iva` has one row, and `null` when it has more than one. `irpf` is always present. With no withholding it is `{"impuesto": null, "tipo": "0.00", "cuota": "0.00"}`. The tax name is `IRPF` (Spain, including Catalan invoices), `IRS` (Portugal), or `ritenuta` (Italy).

`categoria_gasto` is one of the 16 ids in `schema.json`. On about 10% of non-simplified invoices the page prints a natural-language phrase from `CATEGORY_PRINT` (`Software y licencias` for `software`). The enum id is not on the page. Otherwise the model has to infer the id from the line descriptions. The Spanish prompt says to do that, and to use `otro` only when no id fits. Those descriptions are drawn from a per-category phrase list, so the synthetic task is solvable. Real invoices will be less tidy. The prompt also maps `€` to EUR and `£` to GBP, and it tells the model to copy a tax id rather than repair one.

The page date is a local pattern (day/month/year, a month name, or dots). It is never `fecha.isoformat()`. Gold `fecha` is ISO, and the system prompt tells the model to emit `AAAA-MM-DD`. The hand validator rejects an impossible day such as `2026-02-31` after the `YYYY-MM-DD` pattern match. Draft 2020-12 pattern alone still allows that string.

Line base is `cantidad * precio_unitario * (1 - descuento_pct/100)`, then half-up to cents. `money_str` writes a rounded negative zero as `0.00`. Fractional rates on the page use a dot for `en_GB` and `en_IE` and a comma otherwise. An integer rate in the VAT summary drops the decimals (`21`, not `21,00`). The line-table header, including the semicolon layout, is `labels['base_col']`: `Base` (es, ca, pt), `HT` (fr), `Impon.` (it), `Netto` (de), `Net` (en_GB, en_IE). Descriptions are not clipped. A 42-character slice hid the tail of several catalog phrases, so the gold string was not on the page. The Portuguese surcharge label is `Sobretaxa`. Email local-parts are accent-stripped. The client party is retried up to six times so `receptor.nif` differs from the issuer. A PDF registers DejaVu Sans when the file already exists at `/usr/share/fonts/TTF/DejaVuSans.ttf`, `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`, or `/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf`. Otherwise it uses Helvetica and replaces characters outside latin-1. Lines wrap at 100 characters. The generator does not install fonts. Invoice dates run from 2023-01-01 through 2026-11-24.

Identity that must hold, within 0.02 in the scorer and exactly in the generator:

```text
total = base_imponible + cuota_iva + recargo_equivalencia - irpf.cuota
```

VAT is rounded half-up per rate on the summed line bases, not line by line. `recargo_equivalencia` is the sum of the surcharge column. It is `0.00` outside the Spanish/Catalan retail-goods case.

## Mix

Default weights in `scripts/generate_invoices.py`:

| Language | Weight | Tax id | Currency | Rates used by the generator |
| --- | ---: | --- | --- | --- |
| `es` | 62 | NIF, NIE, or CIF, prefixed `ES` | EUR | 21 / 10 / 4 |
| `ca` | 8 | Same Spanish ids, Catalan labels | EUR | 21 / 10 / 4 |
| `pt` | 6 | NIF | EUR | 23 / 13 / 6 |
| `fr` | 6 | FR + TVA key | EUR | 20 / 10 / 5.50 |
| `it` | 6 | Partita IVA | EUR | 22 / 10 / 4 |
| `de` | 6 | USt-IdNr, ISO 7064 MOD 11,10 | EUR | 19 / 7 |
| `en_GB` | 3 | 9-digit VAT checksum | GBP | 20 / 5 / 0 |
| `en_IE` | 3 | IE format only | EUR | 23 / 13.50 / 9 / 0 |

Spanish and Catalan issuers are people about 40% of the time, which is what makes IRPF possible. IRPF is 15% most of the time and 7% some of the time, and only when the issuer is a person, the category is professional, and the client is a company. Recargo de equivalencia (5.20 / 1.40 / 0.50) is applied on about 45% of eligible Spanish goods invoices sold to a company. About 12% of invoices are simplified: one or two lines, quantity in {1, 2, 0.50, 1.50}, unit price from €1.50 to €80, near the Spanish €400 simplified-invoice band. The ticket prints `cantidad x precio`, the VAT rate and the line base, so those gold fields are on the page. A zero discount is omitted; the Spanish prompt says to emit `"0.00"`. German simplified unit prices stop at €39.99 so the total stays under the €250 Kleinbetragsrechnung cap after 19% VAT. About 7% of the rest are rectificativas, with negative prices and an `R-` number prefix. The German check digit is ISO 7064 MOD 11,10. `DE136695976` is the locked vector; flipping its last digit fails `valid_issuer`. Ireland stays format-only.

Layouts: `clasica`, `simplificada`, `moderna`, `cliente_primero` (Spanish), `tabla`, and `email` for every language in the mix. The email greeting is Catalan, Portuguese, French, Italian, German, or English on those invoices. It is not the Spanish "Hola," / "Adjuntamos la factura". A two-column header stacks the parties when the left line is longer than 38 characters. Amounts on the page use local thousands separators and a comma or a dot. The gold JSON stays canonical. The `tabla` layout is a semicolon export with localized headers. A semicolon or a newline inside a cell is replaced, so the column count stays fixed. It does not print a row of canonical JSON numbers.

Noise, by weight: `none` 50, `layout` 25, `labels` 17, `arithmetic` 8.

- `layout` drops accents and sometimes wraps or adds a neutral scan marker (`--- 1 / 1 ---`, `[scan]`).
- `labels` also swaps a few letters for digits (`o/0`, `l/1`, `s/5`, `B/8`) outside number runs. The printed issuer id, the printed client id, and the invoice number are masked, including a spaced Spanish CIF such as `B123 4567 4`. Names and headings are still noised. The gold tax id is the undamaged id, and the page now shows that same id.
- `arithmetic` corrupts one digit of the last whole printed total and leaves the gold JSON unchanged. A shorter amount that is only a suffix (`12,00 €` inside `112,00 €`, or `234,56 €` inside `1 234,56 €`) is not the total. The system prompt tells the model to recover the total when the other figures determine it.

## Split

`scripts/split_dedupe.py`:

1. Drop an exact duplicate when the whitespace-normalized document text hashes the same.
2. Drop a near duplicate when issuer, number, date, total, and currency match.
3. Split inside each language, then concatenate. `split_report.json` sets `stratified_by_language: true` and stores per-language counts.
4. Inside a language, group by issuer. An issuer is assigned entirely to train, val, or test. The same supplier never sits in two splits.
5. Targets are 80% / 10% / 10% of that language's rows, largest issuer first. Ties break with `sum(ord(c) for c in issuer) % len(tied)`.
6. A language with fewer than three issuers stays in train. One issuer cannot be both the train supplier and the test supplier.
7. With three or more issuers, if assigning the next issuer to the largest deficit would leave an empty split with no issuer left to fill it, that issuer goes to an empty split instead.

The 48-row self-test (50 lines, one exact duplicate, one near duplicate, three issuers per language, equal language weights) printed:

```text
kept 48 of 50 (exact 1, near 1); train 30, val 6, test 12
```

That is the reservation in step 7, not a failed 80/10/10. Each language puts one issuer in each split, and the largest issuer stays in train, so train has 30 rows. Val 6 and test 12 are the remaining issuers after the name-hash tie break for seed 21. `make generate` uses 80 issuers per language. On that set the deficit fill should approach 80/10/10 per language, and step 7 only binds if a split would otherwise stay empty. Read `data/split_report.json` after the real split. The 12k counts have not been measured.

## Generate

From the repo root, with `.venv`:

```bash
make generate   # 12_000 rows, seed 7, 80 issuers per language, a PDF every 50 rows
make split
```

Smaller runs:

```bash
.venv/bin/python -m scripts.generate_invoices --n 40 --seed 7 --out data/raw.jsonl
.venv/bin/python -m scripts.split_dedupe --in data/raw.jsonl --out-dir data --seed 7
```

The generator checks every gold object with `schema.json` before writing the line. A failing object raises. That check uses the hand validator and, when jsonschema is installed, Draft 2020-12 as well.
