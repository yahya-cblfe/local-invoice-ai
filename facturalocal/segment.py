"""Split a multi-page PDF (a scanned batch) into one document per invoice.

A page starts a new invoice when it carries its own invoice number (and issuer) different from the
invoice being built; pages without a number (continuations, terms, annexes) stay with the previous
one. Only split when at least two groups look like complete invoices (number + total); otherwise the
file is treated as a single multi-page document, as before.
"""
from __future__ import annotations

import re

from . import classify
from . import nif as N
from .extract_rules import RulesExtractor

_RULES = RulesExtractor()


def _page_info(text: str) -> dict:
    tipo, _ = classify.detect(text) if text.strip() else ("no_factura", 0.0)
    r = _RULES.extract(text, [])
    num = (r.get("numero") or "").strip().upper() or None
    low = text.lower()
    # a page subtotal ("Total página 450,00") is not an invoice's final total
    total = None if re.search(r"total\s+(?:de\s+)?p[aá]g", low) else r.get("total")
    return {"tipo": tipo, "numero": num, "emisor": N.normalize((r.get("emisor") or {}).get("nif")),
            "total": total, "vacia": sum(c.isalnum() for c in text) < 30,
            # continuation marks: later pages of one invoice, or a copy of it
            "continua": bool(re.search(r"suma y sigue|suma anterior|\bcontinuaci[oó]n\b|\bcontin[uú]a\b|\bcopia\b|\bduplicado\b|"
                                       r"p[aá]g(?:ina|\.)?\s*(?:[2-9]|\d{2,})\s*(?:de|/)\s*\d+", low)),
            "cabecera": bool(re.search(r"\b(factura|fra\.|invoice|ticket|tiquet)\b", "\n".join(low.splitlines()[:8])))}


def segment_pages(pages: list[str]) -> list[list[int]]:
    """Return groups of page indexes (0-based). One group = one document."""
    if len(pages) < 2:
        return [list(range(len(pages)))]
    infos = [_page_info(p) for p in pages]
    groups: list[list[int]] = []
    cur_num = cur_em = None
    cur_total = False
    for i, inf in enumerate(infos):
        invoice_like = inf["tipo"] != "no_factura"
        new_num = inf["numero"] is not None and inf["numero"] != cur_num
        # a different issuer with its own total is another invoice even if its number was not read (OCR)
        new_em = inf["emisor"] is not None and cur_em is not None and inf["emisor"] != cur_em and inf["total"] is not None
        # one invoice has one final total: a second page with its own total (and no continuation marks) is another
        # invoice, e.g. two invoices from the same supplier where OCR could not read the first number
        second_total = inf["total"] is not None and cur_total and not inf["continua"] and \
            (inf["numero"] is None or inf["numero"] != cur_num) and inf["emisor"] is not None and inf["cabecera"]
        starts = invoice_like and ((new_num and (cur_num is not None or (cur_em and inf["emisor"] and inf["emisor"] != cur_em)))
                                   or new_em or second_total)
        if not groups or starts:
            groups.append([i])
            cur_num, cur_em, cur_total = inf["numero"], inf["emisor"], inf["total"] is not None
        else:
            groups[-1].append(i)
            cur_num = cur_num or inf["numero"]
            cur_em = cur_em or inf["emisor"]
            cur_total = cur_total or inf["total"] is not None
    complete = [g for g in groups if any(infos[i]["numero"] for i in g) and any(infos[i]["total"] is not None for i in g)]
    if len(groups) < 2 or len(complete) < 2:
        return [list(range(len(pages)))]
    return groups
