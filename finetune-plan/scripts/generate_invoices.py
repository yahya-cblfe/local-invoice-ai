"""Write a JSONL of chat-format invoice examples with gold JSON."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from scripts.catalog import LAYOUTS, TAX
from scripts.invoice_build import (
    build_invoice,
    build_issuer_pool,
    gold_from_invoice,
    messages_for,
)
from scripts.ocr_noise import apply_noise
from scripts.render_pdf import write_invoice_pdf
from scripts.render_text import render_invoice, total_token
from scripts.schema_tools import validate_invoice

DEFAULT_WEIGHTS = {
    "es": 62,
    "ca": 8,
    "pt": 6,
    "fr": 6,
    "it": 6,
    "de": 6,
    "en_GB": 3,
    "en_IE": 3,
}
NOISE_LEVELS = ["none", "layout", "labels", "arithmetic"]
NOISE_WEIGHTS = [50, 25, 17, 8]


def parse_weights(text: str, languages: list[str]) -> dict[str, int]:
    if not text:
        return {language: DEFAULT_WEIGHTS.get(language, 1) for language in languages}
    weights = {}
    for part in text.split(","):
        language, value = part.split("=")
        weights[language.strip()] = int(value)
    missing = [language for language in languages if language not in weights]
    if missing:
        raise SystemExit(f"missing weights for {', '.join(missing)}")
    return weights


def build_record(
    index: int,
    seed: int,
    language: str,
    emisor,
    seq: int,
    *,
    layout: str | None = None,
    noise: str | None = None,
    pdf_dir: Path | None = None,
    pdf_every: int = 0,
) -> dict:
    rng = random.Random(f"{seed}:inv:{index}")
    invoice = build_invoice(rng, language, emisor, layout=layout, seq=seq)
    gold = gold_from_invoice(invoice)
    errors = validate_invoice(gold)
    if errors:
        raise RuntimeError(f"gold failed schema: {errors}")
    clean = render_invoice(invoice, gold)
    level = noise or rng.choices(NOISE_LEVELS, weights=NOISE_WEIGHTS)[0]
    protect = [invoice.issuer_tax_printed, invoice.numero]
    if invoice.client_tax_printed:
        protect.append(invoice.client_tax_printed)
    noisy = apply_noise(
        clean,
        level,
        random.Random(f"{seed}:noise:{index}"),
        total_token(invoice, gold),
        protect,
    )
    record = {
        "id": f"inv_{seed}_{index:06d}",
        "language": language,
        "country": invoice.country,
        "layout": invoice.layout,
        "noise": level,
        "issuer_id": emisor.nif,
        "category_printed": invoice.category_printed,
        "text": noisy,
        "gold": gold,
        "messages": messages_for(noisy, gold),
    }
    if pdf_dir is not None and pdf_every > 0 and index % pdf_every == 0:
        target = pdf_dir / f"{record['id']}.pdf"
        if write_invoice_pdf(target, clean):
            record["pdf"] = str(target)
    return record


def generate(
    n: int,
    seed: int,
    languages: list[str],
    weights: dict[str, int],
    issuers_per_language: int,
    pdf_dir: Path | None,
    pdf_every: int,
) -> list[dict]:
    unknown = [language for language in languages if language not in TAX]
    if unknown:
        raise SystemExit(f"unknown language {unknown}")
    pool = build_issuer_pool(seed, languages, issuers_per_language)
    picker = random.Random(f"{seed}:lang")
    population = [language for language in languages for _ in range(weights[language])]
    seq = {language: {party.nif: 0 for party in pool[language]} for language in languages}
    rows = []
    for index in range(n):
        language = picker.choice(population)
        emisor = picker.choice(pool[language])
        seq[language][emisor.nif] += 1
        rows.append(
            build_record(
                index,
                seed,
                language,
                emisor,
                seq[language][emisor.nif],
                pdf_dir=pdf_dir,
                pdf_every=pdf_every,
            )
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic invoice JSONL")
    parser.add_argument("--n", type=int, default=40)
    parser.add_argument("--out", type=Path, default=Path("data/raw.jsonl"))
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--languages", default="es,ca,pt,fr,it,de,en_GB,en_IE")
    parser.add_argument("--weights", default="", help="es=62,ca=8,pt=6,...")
    parser.add_argument("--issuers-per-language", type=int, default=24)
    parser.add_argument("--pdf-dir", type=Path, default=None)
    parser.add_argument("--pdf-every", type=int, default=25)
    args = parser.parse_args()
    languages = [part.strip() for part in args.languages.split(",") if part.strip()]
    for language in languages:
        if language not in LAYOUTS:
            raise SystemExit(f"unknown language {language}")
    rows = generate(
        args.n,
        args.seed,
        languages,
        parse_weights(args.weights, languages),
        args.issuers_per_language,
        args.pdf_dir,
        args.pdf_every if args.pdf_dir else 0,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} invoices to {args.out}")


if __name__ == "__main__":
    main()
