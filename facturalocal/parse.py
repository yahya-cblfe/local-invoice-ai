"""Spanish amount and date parsing, tolerant to OCR noise."""
from __future__ import annotations

import datetime as dt
import re

MONTHS = {
    # es
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    # ca
    "gener": 1, "febrer": 2, "març": 3, "marc": 3, "maig": 5, "juny": 6, "juliol": 7,
    "agost": 8, "setembre": 9, "octubre_ca": 10, "novembre": 11, "desembre": 12,
    # short
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12,
    # en (foreign suppliers)
    "january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12, "jan": 1, "apr": 4, "aug": 8, "dec": 12,
}

# An amount token: optional sign, digits with . or space thousands, , or . decimals.
AMOUNT_RE = re.compile(
    r"(?<![\w/])(-|−)?(?:€\s?)?"
    r"(\d{1,3}(?:,\d{3})+\.\d{2}(?!\d)|\d{1,3}(?:[\.\s]\d{3})+(?:[,\.]\d{1,2})?|\d+(?:[,\.]\d{1,2})?)"
    r"(?:\s?(?:€|EUR|eur|euros))?(?![\w/])"
)

_OCR_DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "B": "8"})


_OCR_IN_NUMBER = re.compile(r"(?<=\d)[OolIS](?=[\d,\.])|(?<=[\d,\.])[OolIS](?=\d)")


def fix_ocr_in_numbers(line: str) -> str:
    """'1O,5O' -> '10,50' (only letters sandwiched by digits / separators); '389, 52' -> '389,52'."""
    line = re.sub(r"(?<=\d)[;,]\s(?=\d{2}(?!\d))", ",", line)
    line = re.sub(r"(?<=\d);(?=\d{2}(?!\d))", ",", line)
    line = re.sub(r"\bx[lI](?=\s)", "x1", line)
    # OCR of a minus sign as '=' glued to the last amount of the line ("IVA 21% =42,00"); "3 x 1,50 = 4,50" keeps its space
    line = re.sub(r"(?<=\s)=(?=\d{1,3}(?:[.,]\d{3})*[.,]\d{2}\s*(?:€|eur)?\s*$)", "-", line, flags=re.I)
    line = re.sub(r"(?<![\d,\.])(\d{1,3}(?:,\d{3})+):(\d{2})(?!\d)", r"\1.\2", line)  # OCR '1,500:40' (English format)
    line = re.sub(r"\b([A-HJ-NP-SUVW])[O](?=\d{6,7}\b)", r"\g<1>0", line)  # CIF 'BO6083141'
    line = re.sub(r"(?<=\d)[O](?=\d)", "0", line)
    # dates read with O for 0: "2O/11/2O26"
    line = re.sub(r"(?<![A-Za-z\d])[\dO]{1,2}/[\dO]{1,2}/[\dO]{4}(?![A-Za-z\d])",
                  lambda m: m.group(0).replace("O", "0") if sum(c.isdigit() for c in m.group(0)) >= 4 else m.group(0), line)
    prev = None
    while prev != line:
        prev = line
        line = _OCR_IN_NUMBER.sub(lambda m: m.group(0).translate(_OCR_DIGIT_FIX), line)
    return line


def fix_ocr_digits(token: str) -> str:
    """Fix common OCR confusions inside a token that is mostly digits."""
    digits = sum(c.isdigit() for c in token)
    if digits >= max(1, len(token) // 2):
        return token.translate(_OCR_DIGIT_FIX)
    return token


def parse_amount(s: str | None) -> float | None:
    """Parse '1.234,56', '1234.56', '1 234,56 €', '-12,00' → float. None if not an amount."""
    if s is None:
        return None
    t = str(s).strip().replace("€", "").replace("EUR", "").replace("eur", "").strip()
    t = t.replace("−", "-")
    neg = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("-() ")
    t = fix_ocr_digits(t)
    t = t.replace(" ", "")
    if not t or not re.fullmatch(r"[\d\.,]+", t):
        return None
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):  # 1.234,56
            t = t.replace(".", "").replace(",", ".")
        else:  # 1,234.56
            t = t.replace(",", "")
    elif "," in t:
        parts = t.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            t = t.replace(",", ".")
        else:  # thousands comma
            t = t.replace(",", "")
    elif t.count(".") > 1:
        head, _, dec = t.rpartition(".")
        t = head.replace(".", "") + ("." + dec if len(dec) == 2 else dec)
    elif "." in t:
        whole, dec = t.split(".")
        if len(dec) == 3:  # 1.234 -> thousands
            t = whole + dec
    try:
        v = round(float(t), 2)
    except ValueError:
        return None
    return -v if neg else v


def find_amounts(line: str) -> list[float]:
    out = []
    for m in AMOUNT_RE.finditer(line):
        v = parse_amount(m.group(2))
        if v is None:
            continue
        if m.group(1):
            v = -v
        out.append(v)
    return out


def fmt_eur(v: float | None, decimal_comma: bool = True) -> str:
    if v is None:
        return ""
    s = f"{v:.2f}"
    return s.replace(".", ",") if decimal_comma else s


def fmt_es(v: float) -> str:
    """1234.5 -> '1.234,50'"""
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if v < 0 else "") + s


# ------------------------------------------------------------------- dates
DATE_NUM_RE = re.compile(r"(?<!\d)(\d{1,2})\s?[/\-\.]\s?(\d{1,2})\s?[/\-\.]\s?(\d{4}|\d{2})(?!\d)")
DATE_ISO_RE = re.compile(r"(?<!\d)(\d{4})([-\./])(\d{2})\2(\d{2})(?!\d)")
DATE_EN_RE = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b")  # "Oct 3, 2026"
DATE_TXT_RE = re.compile(
    r"(?<!\d)(\d{1,2})(?:['’]?\s*(?:de\s+|d'|del\s+)|\s+|[\-/\.])([A-Za-zçÇáéíóú]{3,10})\.?(?:\s+(?:de\s+|del\s+)?|[\-/\.\s])(\d{4})",
    re.IGNORECASE,
)


def _mk(y: int, m: int, d: int) -> dt.date | None:
    if y < 100:
        y += 2000
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def find_dates(text: str) -> list[tuple[dt.date, int]]:
    """All dates found in text with their offsets."""
    found = []
    for m in DATE_ISO_RE.finditer(text):
        d = _mk(int(m.group(1)), int(m.group(3)), int(m.group(4)))
        if d:
            found.append((d, m.start()))
    for m in DATE_NUM_RE.finditer(text):
        d = _mk(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d:
            found.append((d, m.start()))
    for m in DATE_TXT_RE.finditer(text):
        mon = MONTHS.get(m.group(2).lower().replace("ç", "ç"))
        if mon is None:
            mon = MONTHS.get(strip_accents(m.group(2).lower()))
        if mon:
            d = _mk(int(m.group(3)), mon, int(m.group(1)))
            if d:
                found.append((d, m.start()))
    for m in DATE_EN_RE.finditer(text):
        name = m.group(1).lower()
        mon = MONTHS.get(name) if name not in ("de", "del") else None
        if mon and not any(abs(off - m.start()) < 12 for _, off in found):
            d = _mk(int(m.group(3)), mon, int(m.group(2)))
            if d:
                found.append((d, m.start()))
    found.sort(key=lambda x: x[1])
    return found


def parse_date(s: str | None) -> dt.date | None:
    if not s:
        return None
    r = find_dates(str(s))
    return r[0][0] if r else None


def strip_accents(s: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm_text(s: str) -> str:
    """Lowercase, no accents, collapsed spaces — for label matching."""
    return re.sub(r"\s+", " ", strip_accents(s.lower())).strip()
