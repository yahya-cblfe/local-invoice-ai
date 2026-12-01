"""OCR-only repairs for images and scans (phone photos of thermal tickets above all).

Two kinds, both applied only when the text came from OCR (pipeline meta {"ocr": True}):

* `normalize_ocr_text`: label repairs that do not change any value — words glued by the OCR ("FACTURASIMPLIFICADA",
  "IVA21%", "BASE IMPONIBLE55.66", "CIFA08114555"), broken labels ("C1F" for CIF, "IVAZ1%" for IVA21%, "Na"/"NB"
  for Nº before a document number) and the euro sign read as "日" by the second OCR engine.
* `amount_variants`: amounts that lost their decimal separator ("TOTAL 3430" for 34,30) or whose columns were merged
  ("10,003.12", "2,502,50"). These DO change values, so the extractor uses a variant only when its amounts prove
  themselves (base + IVA = total and IVA = base × printed rate, see `amounts_proven`); an unproven repair is dropped
  and the document keeps its original reading (and its review).
"""
from __future__ import annotations

import re

_SUBS: list[tuple[re.Pattern, str]] = [
    # the second OCR engine reads "€" as "日"
    (re.compile(r"(?<=\d)\s*日"), " €"),
    (re.compile(r"日"), "€"),
    (re.compile(r"\bTVA(?=\s?\d{1,2}\s?%)"), "IVA"),
    (re.compile(r"(?<=simpl)[/|!1l](?=ficada)", re.I), "I"),
    # words glued by the OCR
    (re.compile(r"\b(factura|fra\.?)(?=simpl)", re.I), r"\1 "),
    (re.compile(r"(simplificada)(?=[A-Za-z]{0,3}\d)", re.I), r"\1 "),
    (re.compile(r"\b(ticket|tiquet)(?=regal)", re.I), r"\1 "),
    (re.compile(r"\b(iva)(?=incl)", re.I), r"\1 "),
    (re.compile(r"\b(total)(?=apagar\b)", re.I), r"\1 "),
    (re.compile(r"(?<=\s)(a)(?=pagar\b)", re.I), r"\1 "),
    # label glued to its value: "IVA21%", "BASE IMPONIBLE55.66", "incluido1.28", "21%0.83", "(21%)1.95"
    (re.compile(r"\b(iva|imponible|imposable|importe|import|total|cuota|subtotal|base)(?=\d)", re.I), r"\1 "),
    (re.compile(r"(incluid[oa]|inclos|incl\.?)(?=\d)", re.I), r"\1 "),
    (re.compile(r"(?<=\d%)(?=\d)|(?<=\d%\))(?=\d)"), " "),
    (re.compile(r"\b(ticket|tiquet)(?=\d{3})", re.I), r"\1 "),
    (re.compile(r"(?<=/\d{2}/20\d{2})(?=\d)|(?<=/\d/20\d{2})(?=\d)"), " "),  # "13/11/202617:22": date glued to the time
    (re.compile(r"(?<!\d)(\d{1,2}/\d{1,2}):(20\d{2})(?!\d)"), r"\1/\2"),  # "27/10:2026"
    (re.compile(r"^([A-Z])(?=\d{1,2}\s?%\s)", re.M), r"\1 "),  # IVA-table row code glued to the rate: "B21% 6,20 1,30"
    (re.compile(r"^[0-9](?=(?:4|10|21)\s?%\s+\d)", re.M), "X "),  # IVA-table row code read as a digit: "610% 8,14 0,81"
    (re.compile(r"(?<=\d)·(?=\d)"), "-"),  # "0003·118204"
    (re.compile(r"(?<=\d)(?=(?:0[1-9]|[12]\d|3[01])/(?:0[1-9]|1[0-2])/20\d{2}(?!\d))(?<=\d{4})"), " "),  # "11820423/11/2026"
    (re.compile(r"(?<![\d/])(\d{1,2}/\d{1,2}) (20\d{2})(?!\d)"), r"\1/\2"),  # "21/10 2026"
    (re.compile(r"\bN[tíi1l]m\b\.?"), "Núm."),
    # broken labels
    (re.compile(r"\b(?:totat|totol|tota1|t0tal|ioial|tolal|toial|totai)\b"), "total"),
    (re.compile(r"\b(?:TOTAT|TOTOL|TOTA1|T0TAL|IOIAL|TOLAL|TOIAL|TOTAI)\b"), "TOTAL"),
    (re.compile(r"\b(?:Totat|Totol|Tota1|T0tal|Ioial|Tolal|Toial|Totai)\b"), "Total"),
    (re.compile(r"^(\s*)otal\b", re.M), r"\1Total"),
    (re.compile(r"^(\s*)OTAL\b", re.M), r"\1TOTAL"),
    (re.compile(r"\b(?!subtotal\b)sub[a-z]{0,2}otal\b", re.I), "Subtotal"),
    (re.compile(r"(^|\s)(?!base\b)[A-Za-z]{1,4}\s(?=imp[o0]n[il1]ble\b|imp[o0][sc]able\b)", re.I), r"\1Base "),
    (re.compile(r"\bimpocable\b", re.I), "imposable"),
    (re.compile(r"\bincl(?!uid[oa]s?\b|os\b|òs\b|us\b|uded\b|uye\b|ou\b)[a-z]{1,3}\b", re.I), "incl"),  # "inclas", "inclxy"
    (re.compile(r"\bN[uúEe]?mero\s?de\s?[lft]actura\b", re.I), "Numero de factura"),
    (re.compile(r"\b[lt]actura\b"), "factura"),
    (re.compile(r"^(\s*)actura\b", re.M), r"\1Factura"),  # first letter cut at the photo's edge
    (re.compile(r"\b(factura|rebut|recibo)(\s+)n[tií1l]{1,2}m\b\.?", re.I), r"\1\2núm."),
    (re.compile(r"\bIVAZ(?=\d\s?%)"), "IVA2"),
    (re.compile(r"\b1VA(?=\b|\d)"), "IVA"),
    (re.compile(r"\b(?:C[1lIL]F|C\.[1lIL]\.?F|CAF|MIF)\b\.?(?=[\s:\-\.]*[A-Z0-9]{8,9}\b)"), "CIF"),
    (re.compile(r"\b(NIF|CIF|DNI)(?=[A-Z]?\d{7,8}[A-Z0-9]?\b)"), r"\1 "),
    (re.compile(r"\b(NIF|CIF)-(?=[A-Z0-9]{9}\b)"), r"\1 "),
    # "Nº" read as "Na", "NB", "NE", "NI", "N2" before a document number (start of line / after the title)
    (re.compile(r"(^|factura simplificada\s|factura\s|simplificada\s)\s*N[aBEI12ª][BEI]?\s?(?=[A-Z]{0,3}[\-/]?\d[\dA-Z]*[\-/\.])", re.I | re.M),
     r"\1Nº "),
    (re.compile(r"((?:factura|simplificada)\s)n\s(?=[A-Z]{0,3}[\-/]?\d[\dA-Z]*[\-/\.])", re.I), r"\1Nº "),
    # "SIMPLIFICADAC-26-18842": title glued to the number; "5IMPLIFICADA" (S read as 5)
    (re.compile(r"\b5(?=IMPLIFICADA)"), "S"),
    (re.compile(r"(?<=SIMPLIFICADA)(?=[A-Z]{0,3}-?\d)"), " "),
    # "Nº" read as N” / N" / N' (quote for the ordinal sign) before a document number: "N”.26/08841"
    (re.compile(r"\bN[”“\"'’]\.?\s?(?=[A-Z]{0,3}[\-/]?\d[\dA-Z]*[\-/\.])"), "Nº "),
]

# summary-table header (a "base" label and no amounts): "%" read as F / S / 3 / * / $ before IVA or RE
_HDR_PCT = re.compile(r"(?:(?<=\s)|^)(?:[FS\*\$#]|3\s)(?=(?:IVA|I\.V\.A\.?|RE|R\.E\.?)\b)")


_DATE_O = re.compile(r"(?<![A-Za-z\d])(?:[\dO]{4}[\-/\.][\dO]{1,2}[\-/\.][\dO]{1,2}|[\dO]{1,2}[\-\.][\dO]{1,2}[\-\.][\dO]{4})(?![A-Za-z\d])")


def normalize_ocr_text(text: str) -> str:
    """Repair OCR-broken labels; values are never changed (only an O read for 0 inside a date: '2026-1O-13')."""
    out = []
    for ln in text.splitlines():
        for rx, rep in _SUBS:
            ln = rx.sub(rep, ln)
        if re.search(r"\bbase\b", ln, re.I) and not re.search(r"\d[,\.]\d", ln):
            ln = _HDR_PCT.sub("%", ln)
        ln = _DATE_O.sub(lambda m: m.group(0).replace("O", "0") if sum(c.isdigit() for c in m.group(0)) >= 5 else m.group(0), ln)
        out.append(ln)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


# ----------------------------------------------------------------- amounts (arithmetic proof required)
_MERGED = re.compile(r"(?<![\d,\.])(\d{1,4}[,\.]\d{2})(\d{1,4}[,\.]\d{2})(?![\d,\.])")
_BARE_INT = re.compile(r"(?<![\w\-/\.,:%])(\d{3,5})(?![\w\-/\.,:%]|\s?%)")
_NOT_MONEY_LINE = re.compile(r"\b(hora|hr|mesa|caja|term|terminal|op|tel|telf|litros|km|cp|surt|surtidor|tarjeta|visa|"
                             r"mastercard|n\.?\s?ticket|nº|caja|operaci)\b", re.I)


def _split_merged(ln: str) -> str:
    return _MERGED.sub(r"\1 \2", ln)


_EURO_AS_CHAR = re.compile(r"(?<![\d,\.])(\d{1,5}[,\.]\d{2})[8Bnu](?![\w,\.])|(?<![\w,\.])(\d{3,5})[nu](?![\w,\.])")


def _euro(ln: str) -> str:
    """'88.628' / '480n': the euro sign read as a trailing 8, B, n or u."""
    return _EURO_AS_CHAR.sub(lambda m: (m.group(1) or m.group(2)) + " €", ln)


def _cents(ln: str) -> str:
    if _NOT_MONEY_LINE.search(ln) or re.search(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}", ln):
        return ln
    return _BARE_INT.sub(lambda m: m.group(1)[:-2] + "," + m.group(1)[-2:], ln)


def amount_variants(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Candidate re-readings of the amount lines: (description, lines). Each must be proven before use."""
    merged = [_split_merged(ln) for ln in lines]
    euro = [_euro(ln) for ln in merged]
    cents = [_cents(ln) for ln in euro]
    out = []
    if merged != lines:
        out.append(("columnas_unidas", merged))
    if euro != merged:
        out.append(("simbolo_euro_leido_como_cifra", euro))
    if cents != euro:
        out.append(("decimales_perdidos", cents))
    return out


def amounts_proven(v: dict, derived: list[str] | set[str]) -> bool:
    """Base + IVA (+ recargo, suplidos − IRPF) = total, and every IVA row's cuota = base × printed rate.
    A base computed as total − IVA counts only for a single-rate IVA-included receipt whose printed IVA matches
    total × rate / (100 + rate)."""
    b, q, t = v.get("base_imponible"), v.get("cuota_iva"), v.get("total")
    if None in (b, q, t) or t <= 0 or b <= 0:
        return False
    rows = v.get("desglose_iva") or []
    derived = set(derived or [])
    if derived - {"base_imponible"}:
        return False
    if derived:
        if len(rows) != 1 or not rows[0].get("tipo"):
            return False
        r = rows[0]["tipo"]
        if abs(t * r / (100 + r) - q) > 0.011:
            return False
    irpf = ((v.get("retencion_irpf") or {}).get("importe")) or 0
    if abs(b + q + (v.get("recargo_equivalencia") or 0) + (v.get("suplidos") or 0) - abs(irpf) - t) > 0.02:
        return False
    if not rows:
        return False
    for r in rows:
        if r.get("base") is None or r.get("cuota") is None or r.get("tipo") is None:
            return False
        if r["tipo"] not in (4.0, 5.0, 10.0, 21.0, 2.0, 7.5) or abs(r["base"] * r["tipo"] / 100 - r["cuota"]) > 0.02:
            return False
    if len(rows) > 1 and abs(sum(r["base"] for r in rows) - b) > 0.02:
        return False
    return True


def fix_ocr_year(fecha: str, today) -> str | None:
    """'2028-10-25' when today is 2026-11-25: an 8 read for a 6 in the year. Returns the repaired ISO date only when
    the original is in the future and the repaired one falls within the last year; otherwise None."""
    import datetime as dt
    try:
        d = dt.date.fromisoformat(fecha)
    except (TypeError, ValueError):
        return None
    if d <= today or "8" not in str(d.year):
        return None
    for y in {int(str(d.year).replace("8", "6")), int(str(d.year)[:3] + str(d.year)[3].replace("8", "6"))}:
        try:
            c = d.replace(year=y)
        except ValueError:
            continue
        if today - dt.timedelta(days=366) <= c <= today:
            return c.isoformat()
    return None
