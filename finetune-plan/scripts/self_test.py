"""CPU checks for the data pipeline. Does not load a model or touch the GPU."""

from __future__ import annotations

import json
import random
import re
import shutil
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.compare_baseline import decide, protocol
from scripts.eval_extraction import consistency_ok, gold_as_predictions, score, time_predictions
from scripts.export_gguf import write_export
from scripts.catalog import LABELS
from scripts.generate_invoices import DEFAULT_WEIGHTS, build_record, generate
from scripts.invoice_build import build_issuer_pool, company_name, gold_from_invoice
from scripts.money import currency_amount, format_amount, money_str, parse_decimal, q2
from scripts.ocr_noise import apply_noise
from scripts.render_pdf import write_invoice_pdf
from scripts.render_text import _cell, _rate, _side_by_side, render_invoice, total_token
from scripts.schema_tools import canonical_dumps, validate_invoice, validate_with_jsonschema
from scripts.split_dedupe import dedupe, run as split_run, split_rows
from scripts.tax_ids import (
    cif_control_digit,
    es_cif,
    de_vat,
    es_iban,
    es_nie,
    es_nif,
    gb_vat,
    it_vat,
    nif_letter,
    pt_nif,
    valid_es_cif,
    valid_es_nif_or_nie,
    valid_iban,
    valid_issuer,
)
from scripts.train_qlora import check_rows, dry_run, load_config

OUT = ROOT / "data" / "selftest"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def test_tax_ids() -> None:
    check(nif_letter(12345678) == "Z", "12345678Z control letter")
    check(valid_es_nif_or_nie("12345678Z"), "known NIF")
    check(valid_es_nif_or_nie("X1234567L"), "known NIE")
    check(cif_control_digit("1234567") == 4, "CIF control digit")
    check(valid_es_cif("B12345674"), "known CIF digit")
    rng = random.Random(1)
    for _ in range(30):
        check(valid_es_nif_or_nie(es_nif(rng)), "NIF roundtrip")
        check(valid_es_nif_or_nie(es_nie(rng)), "NIE roundtrip")
        check(valid_es_cif(es_cif(rng)), "CIF roundtrip")
        check(valid_iban(es_iban(rng)), "IBAN roundtrip")
        for country, builder in (
            ("PT", lambda: pt_nif(rng)),
            ("GB", lambda: gb_vat(rng)),
            ("IT", lambda: it_vat(rng)),
        ):
            value = builder()
            check(valid_issuer(value, country), f"{country} {value}")
        check(valid_issuer("ES" + es_nif(rng), "ES"), "ES canonical")
        german = de_vat(rng)
        check(valid_issuer(german, "DE"), f"DE checksum {german}")
        flipped = german[:-1] + ("0" if german[-1] != "0" else "1")
        check(not valid_issuer(flipped, "DE"), "DE checksum must reject a flipped digit")
    check(valid_issuer("DE136695976", "DE"), "DE 136695976 matches ISO 7064 MOD 11,10")
    check(money_str(Decimal("-0.001")) == "0.00", "negative zero")
    check(_rate("13.50", "en_IE") == "13.50", "Irish fractional rate keeps the dot")
    check(_rate("5.50", "fr") == "5,50", "French fractional rate uses a comma")
    check(_rate("21.00", "es") == "21", "integral rate drops the decimals")
    check(company_name(random.Random(3), "es", None).endswith(("S.L.", "S.A.", "S.L.U.")), "fallback company")

    class _Coop:
        def company(self):
            return "Soluciones TU S.Coop."

    check(company_name(random.Random(1), "es", _Coop()) == "Soluciones TU S.Coop.", "S.Coop. must not gain a second suffix")


def test_hand_total() -> None:
    languages = ["es", "ca", "pt", "fr", "it", "de", "en_GB", "en_IE"]
    pool = build_issuer_pool(11, languages, 2)
    from scripts.invoice_build import build_invoice

    for language in languages:
        for layout in (None, "simplificada"):
            invoice = build_invoice(random.Random(language + str(layout)), language, pool[language][0], layout=layout, seq=3)
            gold = gold_from_invoice(invoice)
            errors = validate_invoice(gold)
            check(not errors, f"{language} {layout} schema: {errors}")
            extra = validate_with_jsonschema(gold)
            if extra is not None:
                check(not extra, f"jsonschema {language}: {extra[:3]}")
            base = sum((Decimal(line["base"]) for line in gold["lineas"]), Decimal(0))
            check(money_str(base) == gold["base_imponible"], "line bases")
            cuota = sum(
                (q2(Decimal(row["base"]) * Decimal(row["tipo"]) / Decimal(100)) for row in gold["desglose_iva"]),
                Decimal(0),
            )
            check(money_str(cuota) == gold["cuota_iva"], f"cuota {gold}")
            total = (
                Decimal(gold["base_imponible"])
                + Decimal(gold["cuota_iva"])
                + Decimal(gold["recargo_equivalencia"])
                - Decimal(gold["irpf"]["cuota"])
            )
            check(money_str(total) == gold["total"], f"total {gold['total']} vs {total}")
            for row in gold["desglose_iva"]:
                expect = q2(Decimal(row["base"]) * Decimal(row["recargo_tipo"]) / Decimal(100))
                check(money_str(expect) == row["recargo_cuota"], "recargo row")
            text = render_invoice(invoice, gold)
            if language == "de":
                check(" sobre " not in text, "German summary must not use Spanish 'sobre'")
            if language == "it":
                check("bajos" not in text and "2º" not in text, "Spanish floor leaked into Italian")
            check(invoice.fecha.isoformat() not in text, f"{language} printed the ISO date")
            category_label = LABELS[language]["category"]
            enum = gold["categoria_gasto"]
            check(f"{category_label}: {enum}" not in text, f"{language} printed the category id")
            check(f"{category_label};{enum}" not in text, f"{language} tabla printed the category id")
            for line in gold["lineas"]:
                factor = (Decimal("100") - Decimal(line["descuento_pct"])) / Decimal("100")
                expect = money_str(q2(Decimal(line["cantidad"]) * Decimal(line["precio_unitario"]) * factor))
                check(expect == line["base"], f"line base {line}")
                check(line["descripcion"] in text, f"description clipped in {invoice.layout}: {line['descripcion']}")
            if layout == "simplificada":
                for line in gold["lineas"]:
                    fragment = f"{format_amount(Decimal(line['cantidad']), language)} x"
                    check(fragment in text, f"simplified ticket hides quantity: {fragment}")
                    price = currency_amount(Decimal(line["precio_unitario"]), language, invoice.currency)
                    check(price in text, f"simplified ticket hides unit price: {price}")
            bad_date = json.loads(canonical_dumps(gold))
            bad_date["fecha"] = "2026-02-31"
            check(validate_invoice(bad_date), "31 February must fail the calendar check")
            check(invoice.emisor.nombre in text, "issuer name rendered")
            check(invoice.numero in text, "number rendered")
            token = total_token(invoice, gold)
            check(token in text, f"total token missing in {invoice.layout}: {token}")
            parsed = json.loads(canonical_dumps(gold))
            check(parsed["nif"] == gold["nif"], "canonical roundtrip")
    for language in ("es", "fr", "de"):
        invoice = build_invoice(
            random.Random("tabla-" + language), language, pool[language][0], layout="tabla", seq=4
        )
        gold = gold_from_invoice(invoice)
        text = render_invoice(invoice, gold)
        check("descripcion;cantidad" not in text, f"{language} tabla leaked schema column names")
        check("resumen;" not in text, f"{language} tabla leaked a canonical summary row")
        check(gold["total"] not in text, f"{language} tabla printed the canonical total {gold['total']}")
        check(total_token(invoice, gold) in text, f"{language} tabla missing locale total")
        check(all(line.count(";") <= 5 for line in text.splitlines()), f"{language} tabla gained a column")
    check(_cell("Servicio;extra\nlinea") == "Servicio,extra linea", "tabla cell escapes the separator")
    stacked = _side_by_side(
        ["Emisor", "X" * 50, "Calle 1", "NIF/CIF: ESB12345674"],
        ["Cliente", "Cliente SA", "Calle 2", "NIF/CIF: ES12345678Z"],
    )
    check(stacked[1] == "X" * 50, "a long issuer line must not be padded into the client")
    check(stacked[-1].strip() == "NIF/CIF: ES12345678Z", "client tax id stays on its own line")
    greetings = {
        "es": "Hola,",
        "ca": "Hola,",
        "pt": "Olá,",
        "fr": "Bonjour,",
        "it": "Buongiorno,",
        "de": "Guten Tag,",
        "en_GB": "Hello,",
        "en_IE": "Hello,",
    }
    for language, greeting in greetings.items():
        invoice = build_invoice(
            random.Random("mail-" + language), language, pool[language][0], layout="email", seq=2
        )
        text = render_invoice(invoice, gold_from_invoice(invoice))
        check(greeting in text, f"{language} email greeting missing")
        if language not in ("es", "ca"):
            check("Adjuntamos la factura" not in text, f"{language} email fell back to Spanish")
    for seed in range(20):
        invoice = build_invoice(
            random.Random(f"de-small-{seed}"), "de", pool["de"][0], layout="simplificada", seq=seed + 1
        )
        gold = gold_from_invoice(invoice)
        for line in invoice.lineas:
            check(line.precio_unitario <= Decimal("39.99"), f"DE simplified price {line.precio_unitario}")
        check(abs(Decimal(gold["total"])) < Decimal("250"), f"DE Kleinbetrag {gold['total']}")
    high_price = False
    for seed in range(40):
        invoice = build_invoice(
            random.Random(f"es-band-{seed}"), "es", pool["es"][0], layout="simplificada", seq=1
        )
        if any(line.precio_unitario > Decimal("40") for line in invoice.lineas):
            high_price = True
            break
    check(high_price, "Spanish simplified prices no longer reach the €400 band")


def test_noise_and_pdf() -> None:
    text = "Número: A/2026/3\nBase imponible: 10,00 €\nTOTAL: 21,00 €\n"
    noisy = apply_noise(text, "arithmetic", random.Random(2), "21,00 €")
    check("21,00 €" not in noisy, "arithmetic noise should change the printed total")
    check("10,00 €" in noisy, "arithmetic noise should leave the other amount")
    labels = apply_noise("Número de factura 10,00 €", "labels", random.Random(4), "10,00 €")
    check("10,00 €" in labels, "label noise must not eat amounts")
    suffix = apply_noise("Item 112,00 €\nTOTAL: 12,00 €\n", "arithmetic", random.Random(1), "12,00 €")
    check("112,00 €" in suffix, f"arithmetic noise ate a longer amount: {suffix}")
    check(re.search(r"(?<!\d)12,00 €", suffix) is None, f"printed total survived: {suffix}")
    grouped = apply_noise("Total HT: 1 234,56 €\nTOTAL: 234,56 €\n", "arithmetic", random.Random(3), "234,56 €")
    check("1 234,56 €" in grouped, f"arithmetic noise ate a grouped amount: {grouped}")
    page = "NIF/CIF: B12345674\nNúmero: FAC-26-00001\nTOTAL: 10,00 €\n"
    spaced = "NIF/CIF: B123 4567 4\nNúmero: A/2026/3\nTOTAL: 10,00 €\n"
    for seed in range(30):
        kept = apply_noise(page, "labels", random.Random(seed), "10,00 €", protect=["B12345674", "FAC-26-00001"])
        check("B12345674" in kept, f"label noise rewrote the CIF: {kept}")
        check("FAC-26-00001" in kept, f"label noise rewrote the invoice number: {kept}")
        kept_spaced = apply_noise(
            spaced, "labels", random.Random(100 + seed), "10,00 €", protect=["B123 4567 4", "A/2026/3"]
        )
        check("B123 4567 4" in kept_spaced, f"label noise rewrote the spaced CIF: {kept_spaced}")
    pdf_path = OUT / "one.pdf"
    check(write_invoice_pdf(pdf_path, text), "reportlab pdf")
    check(pdf_path.read_bytes().startswith(b"%PDF"), "pdf header")


def test_dataset() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    languages = ["es", "ca", "pt", "fr", "it", "de", "en_GB", "en_IE"]
    rows = generate(48, 21, languages, {language: 1 for language in languages}, 3, OUT / "pdf", 24)
    check(len(rows) == 48, "row count")
    issuers = {row["issuer_id"] for row in rows}
    check(len(issuers) > 8, "issuers are reused but not unique per row")
    for row in rows:
        check(not validate_invoice(row["gold"]), row["id"])
        check(row["messages"][-1]["content"] == canonical_dumps(row["gold"]), "assistant target")
        check(row["gold"]["nif"] == row["issuer_id"], "nif is the issuer")
        country = row["country"]
        check(valid_issuer(row["gold"]["nif"], country), row["gold"]["nif"])
        receptor = row["gold"]["receptor"]["nif"]
        if receptor:
            check(receptor != row["gold"]["nif"], "issuer and client tax ids differ")
        check(parse_decimal(row["gold"]["total"]) is not None, "total parses")
    clean = build_record(0, 5, "es", build_issuer_pool(5, ["es"], 1)["es"][0], 1, noise="none")
    dirty = build_record(0, 5, "es", build_issuer_pool(5, ["es"], 1)["es"][0], 1, noise="arithmetic")
    check(clean["text"] != dirty["text"], "arithmetic variant changes the document")
    check(clean["gold"] == dirty["gold"], "noise must not change the gold JSON")
    broken_total = json.loads(json.dumps(clean))
    payload = json.loads(broken_total["messages"][-1]["content"])
    payload["total"] = "0.00"
    broken_total["messages"][-1]["content"] = canonical_dumps(payload)
    check(check_rows([broken_total]), "dry-run must reject a schema-valid total that does not close")
    check(not check_rows([clean]), "consistent gold passes the dry-run row check")
    sample_path = ROOT / "data" / "sample.jsonl"
    sample_path.parent.mkdir(parents=True, exist_ok=True)
    sample_rows = generate(8, 7, list(DEFAULT_WEIGHTS), DEFAULT_WEIGHTS, 6, None, 0)
    check(sum(row["language"] == "es" for row in sample_rows) >= 3, "sample should be Spanish-heavy")
    with sample_path.open("w", encoding="utf-8") as handle:
        for row in sample_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    raw = OUT / "raw.jsonl"
    with raw.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.write(json.dumps(rows[0], ensure_ascii=False) + "\n")
        near = json.loads(json.dumps(rows[1]))
        near["id"] = "near-dup"
        near["text"] = rows[1]["text"] + "\ncopia"
        near["messages"] = json.loads(json.dumps(rows[1]["messages"]))
        near["messages"][1]["content"] += "\n"
        handle.write(json.dumps(near, ensure_ascii=False) + "\n")
    split_report = split_run(raw, OUT / "split", seed=21)
    check(split_report["dedupe"]["exact"] == 1, f"exact dedupe {split_report}")
    check(split_report["dedupe"]["near"] == 1, f"near dedupe {split_report}")
    splits = {}
    for name in ("train", "val", "test"):
        lines = (OUT / "split" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
        splits[name] = [json.loads(line) for line in lines if line.strip()]
        check(splits[name], f"{name} split is empty")
    seen = {}
    for name, part in splits.items():
        for row in part:
            issuer = row["issuer_id"]
            check(issuer not in seen or seen[issuer] == name, f"issuer {issuer} leaked across splits")
            seen[issuer] = name
    perfect = score(splits["test"], gold_as_predictions(splits["test"]))
    check(perfect["json_valid_rate"] == 1, "self score json")
    check(perfect["schema_valid_rate"] == 1, "self score schema")
    check(perfect["fields"]["total"]["exact"] == 1, "self score total")
    check(perfect["numeric_consistency_rate"] == 1, "self score arithmetic")
    check(perfect["line_math_rate"] == 1, "self score line formula")
    check(perfect["line_f1"] == 1, "self score lines")
    check(perfect["line_fields"]["cantidad"]["exact"] == 1, "line quantity agrees with gold")
    check(perfect["line_fields"]["precio_unitario"]["exact"] == 1, "line price agrees with gold")
    check(perfect["line_fields"]["base"]["exact"] == 1, "line base agrees with gold")
    check(perfect["line_fields"]["count_match_rate"] == 1, "line count agrees with gold")
    check(perfect["fields"]["emisor.nombre"]["fuzzy"] == 1, "self score fuzzy name")
    check(perfect["fields"]["emisor.direccion"]["exact"] == 1, "address exact")
    check(perfect["language_filter"] is None, "unfiltered score")
    check(perfect["latency_ms"]["p50"] is not None, "latency stats")
    spanish_test_n = sum(row["language"] == "es" for row in splits["test"])
    spanish = score(splits["test"], gold_as_predictions(splits["test"]), language="es")
    check(spanish["language_filter"] == "es", "Spanish slice marker")
    check(spanish["n"] == spanish_test_n, "Spanish slice size")
    # Equal weights on 48 rows can leave Spanish with fewer than 3 issuers, so
    # the whole language stays in train. Score whichever split actually has it.
    spanish_rows = splits["test"] if spanish_test_n else splits["train"]
    spanish_scored = score(spanish_rows, gold_as_predictions(spanish_rows), language="es")
    check(spanish_scored["n"] > 0, "Spanish rows were generated")
    check(spanish_scored["fields"]["total"]["exact"] == 1, "Spanish slice total")
    fabricated = []
    for issuer in ("ESAAA", "ESBBB", "ESCCC"):
        for index in range(4):
            fabricated.append(
                {
                    "id": f"{issuer}-{index}",
                    "language": "es",
                    "issuer_id": issuer,
                    "text": f"{issuer} invoice {index}",
                    "gold": {"numero": str(index), "fecha": "2024-01-02", "total": "1.00", "moneda": "EUR"},
                }
            )
    assigned, split_meta = split_rows(fabricated, seed=1)
    check(split_meta["stratified_by_language"] is True, "split is stratified")
    check(all(assigned[name] for name in ("train", "val", "test")), "3 issuers fill every split")
    seen_issuer = {}
    for name, part in assigned.items():
        for row in part:
            check(seen_issuer.get(row["issuer_id"], name) == name, "stratified issuer leak")
            seen_issuer[row["issuer_id"]] = name
    broken = gold_as_predictions(splits["test"])
    broken[0]["output"] = "no json here"
    if len(broken) > 1:
        payload = json.loads(broken[1]["output"])
        payload["total"] = "0.00"
        broken[1]["output"] = json.dumps(payload)
    worse = score(splits["test"], broken)
    check(worse["json_valid_rate"] < 1, "broken json should count")
    check(worse["fields"]["total"]["exact"] < 1, "wrong total should count")
    intact = json.loads(splits["test"][0]["messages"][-1]["content"])
    check(consistency_ok(intact), "gold line formula")
    shifted = json.loads(json.dumps(intact))
    shifted["lineas"][0]["descuento_pct"] = "50.00"
    check(not validate_invoice(shifted), "a 50% discount is still schema-valid")
    check(not consistency_ok(shifted), "line formula must fail when the discount no longer matches the base")
    timed = time_predictions(lambda text: clean["messages"][-1]["content"], [clean])
    check(timed[0]["latency_ms"] >= 0, "timer")
    dry_run(load_config(ROOT / "configs" / "qlora_qwen3_4b.yaml"), OUT / "split" / "train.jsonl", OUT / "split" / "val.jsonl")
    dry_run(load_config(ROOT / "configs" / "lora_qwen35_4b_bf16.yaml"), OUT / "split" / "train.jsonl", OUT / "split" / "val.jsonl")
    write_export(load_config(ROOT / "configs" / "qlora_qwen3_4b.yaml"), ROOT / "export")
    modelfile = (ROOT / "export" / "Modelfile").read_text(encoding="utf-8")
    check(modelfile.startswith("FROM "), "modelfile")
    check("PARAMETER temperature 0" in modelfile, "greedy sampling")
    check("PARAMETER seed 3407" in modelfile, "stable seed")
    check("PARAMETER num_ctx 8192" in modelfile, "context for the prompt plus the JSON")
    check("PARAMETER num_predict 2048" in modelfile, "room for a long line list")
    check(protocol()["inference"]["num_predict"] == 2048, "comparison budget matches the Modelfile")
    check("No corrijas un identificador fiscal" in modelfile, "system prompt tells the model to copy the tax id")
    check("Eres un extractor de facturas" in modelfile, "spanish system prompt")
    commands = (ROOT / "export" / "commands.sh").read_text(encoding="utf-8")
    check("convert_hf_to_gguf.py" in commands, "GGUF export must convert HF to GGUF first")
    check("llama-quantize" in commands and "-bf16.gguf" in commands, "quantize a GGUF, not a folder")
    check('llama-quantize \\\n  "outputs/' not in commands, "llama-quantize must not take the HF folder")
    decision = decide(
        {
            "json_valid_rate": 0.995,
            "schema_valid_rate": 0.99,
            "numeric_consistency_rate": 0.99,
            "fields": {name: {"exact": 0.97} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
            "latency_ms": {"p95": 4000},
        },
        {
            "json_valid_rate": 0.8,
            "schema_valid_rate": 0.7,
            "numeric_consistency_rate": 0.6,
            "fields": {name: {"exact": 0.4} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
        },
        {
            "json_valid_rate": 0.999,
            "schema_valid_rate": 0.99,
            "numeric_consistency_rate": 0.99,
            "fields": {name: {"exact": 0.98} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
        },
        spanish_n=400,
    )
    check(decision["decision"] == "ship", str(decision))
    check(decision["provisional"] is False, str(decision))
    short = decide(
        {
            "json_valid_rate": 0.995,
            "schema_valid_rate": 0.99,
            "numeric_consistency_rate": 0.99,
            "fields": {name: {"exact": 0.97} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
            "latency_ms": {"p95": 4000},
        },
        {
            "json_valid_rate": 0.8,
            "schema_valid_rate": 0.7,
            "numeric_consistency_rate": 0.6,
            "fields": {name: {"exact": 0.4} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
        },
        None,
        spanish_n=12,
    )
    check(short["decision"] == "ship" and short["provisional"] is True, str(short))
    unnamed = decide(
        {
            "json_valid_rate": 0.995,
            "schema_valid_rate": 0.99,
            "numeric_consistency_rate": 0.99,
            "fields": {name: {"exact": 0.97} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
        },
        {
            "json_valid_rate": 0.8,
            "schema_valid_rate": 0.7,
            "numeric_consistency_rate": 0.6,
            "fields": {name: {"exact": 0.4} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
        },
        None,
        None,
    )
    check(unnamed["provisional"] is True, str(unnamed))
    mixed = {
        "json_valid_rate": 0.995,
        "schema_valid_rate": 0.99,
        "numeric_consistency_rate": 0.99,
        "fields": {name: {"exact": 0.97} for name in ("total", "nif", "fecha", "numero", "base_imponible", "cuota_iva", "categoria_gasto")},
        "by_language": {"es": {"n": 1}, "fr": {"n": 1}},
        "language_filter": None,
    }
    mixed_decision = decide(mixed, mixed, None, spanish_n=400)
    check(mixed_decision["decision"] == "iterate", str(mixed_decision))
    grammar = (ROOT / "export" / "factura.gbnf").read_text(encoding="utf-8")
    check("tax_id" in grammar and "{4}" not in grammar, "grammar tax id and no brace quantifier")
    check("[1-9] [0-9]* | [0-9]" in grammar, "multi-digit amounts try the longer alternative first")
    check(
        '\\"cantidad\\"" ws ":" ws unsigned_money' in grammar,
        "quantity must be an unsigned amount",
    )


def main() -> None:
    test_tax_ids()
    test_hand_total()
    test_noise_and_pdf()
    test_dataset()
    print("self-test ok")


if __name__ == "__main__":
    main()
