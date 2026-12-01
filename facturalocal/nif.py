"""Spanish tax-id (NIF / DNI / NIE / CIF) validation, normalisation and fake generation."""
from __future__ import annotations

import random
import re

DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
CIF_ORG_LETTERS = "ABCDEFGHJNPQRSUVW"
CIF_CONTROL_LETTERS = "JABCDEFGHI"
# Organisation letters whose control character must be a letter / a digit.
_CIF_LETTER_CONTROL = set("KPQRSNW")
_CIF_DIGIT_CONTROL = set("ABEH")

# Candidate pattern used when scanning free text (allows separators and ES prefix).
NIF_CANDIDATE_RE = re.compile(
    r"(?<![A-Z0-9])(?:ES[\s\-]?)?"
    r"(?:[A-HJNP-SUVW][\s\-\.]?\d{2}[\.\s]?\d{3}[\.\s]?\d{2}[\s\-\.]?[0-9A-J]"  # CIF
    r"|[XYZ][\s\-]?\d{7}[\s\-]?[A-Z]"  # NIE
    r"|\d{2}[\.\s]?\d{3}[\.\s]?\d{3}[\s\-]?[A-Z])"  # DNI
    r"(?![A-Z0-9])",
    re.IGNORECASE,
)


def normalize(value: str | None) -> str | None:
    """Uppercase, strip separators and an optional ES prefix."""
    if not value:
        return None
    v = re.sub(r"[\s\-\.]", "", str(value)).upper()
    if v.startswith("ES") and len(v) == 11:
        v = v[2:]
    return v or None


def _dni_ok(v: str) -> bool:
    return bool(re.fullmatch(r"\d{8}[A-Z]", v)) and DNI_LETTERS[int(v[:8]) % 23] == v[8]


def _nie_ok(v: str) -> bool:
    if not re.fullmatch(r"[XYZ]\d{7}[A-Z]", v):
        return False
    num = str("XYZ".index(v[0])) + v[1:8]
    return DNI_LETTERS[int(num) % 23] == v[8]


def cif_control(org: str, digits: str) -> tuple[str, str]:
    """Return (digit control, letter control) for a CIF body of 7 digits."""
    total = 0
    for i, ch in enumerate(digits):
        n = int(ch)
        if i % 2 == 0:  # odd positions (1st, 3rd, ...) are doubled
            n *= 2
            total += n // 10 + n % 10
        else:
            total += n
    c = (10 - total % 10) % 10
    return str(c), CIF_CONTROL_LETTERS[c]


def _cif_ok(v: str) -> bool:
    if not re.fullmatch(r"[A-HJNP-SUVW]\d{7}[0-9A-J]", v):
        return False
    digit, letter = cif_control(v[0], v[1:8])
    ctrl = v[8]
    if v[0] in _CIF_LETTER_CONTROL:
        return ctrl == letter
    if v[0] in _CIF_DIGIT_CONTROL:
        return ctrl == digit
    return ctrl in (digit, letter)


EU_PREFIXES = "AT|BE|BG|CY|CZ|DE|DK|EE|EL|FI|FR|HR|HU|IE|IT|LT|LU|LV|MT|NL|PL|PT|RO|SE|SI|SK|XI|GB"  # GB: UK, outside the EU
EU_VAT_FULL = re.compile(rf"(?:{EU_PREFIXES})[0-9A-Z]{{8,12}}")
EU_VAT_RE = re.compile(rf"(?<![A-Z0-9])((?:{EU_PREFIXES})\s?[0-9A-Z][0-9A-Z ]{{6,13}}[0-9A-Z])(?![A-Z0-9])")


def kind(value: str | None) -> str | None:
    v = normalize(value)
    if not v:
        return None
    if EU_VAT_FULL.fullmatch(v) and sum(c.isdigit() for c in v) >= 6:
        return "VAT_GB" if v.startswith("GB") else "VAT_UE"  # format only: checksums differ per country, not verified
    if _dni_ok(v):
        return "DNI"
    if _nie_ok(v):
        return "NIE"
    if _cif_ok(v):
        return "CIF"
    return None


def is_valid(value: str | None) -> bool:
    return kind(value) is not None


# OCR often reads the DNI control letter as a digit (Z→2, S→5, B→8, G→6, A→4, T→7, L/I→1)
_DIGIT_AS_LETTER = {"2": "Z", "5": "S", "8": "BSE", "6": "GB", "4": "A", "7": "T", "1": "LJ", "0": "DQC", "9": "Q", "3": "JB"}
_OCR_DNI_RE = re.compile(r"(?<![A-Z0-9])(?:ES)?(\d{8})\s?-?\s?(\d)(?![A-Z0-9])")
# CIF whose digits were OCR'd as letters (BS1124618 → B51124618); accepted only with a valid checksum
_OCR_CIF_RE = re.compile(r"(?<![A-Z0-9])(?:ES)?([A-HJNP-SUVW])[\s\-]?([0-9OSIlB]{7})([0-9A-J])(?![A-Z0-9])")
_LETTER_AS_DIGIT = str.maketrans({"O": "0", "S": "5", "I": "1", "l": "1", "B": "8"})
_OCR_CIF_LEAD_RE = re.compile(r"(?<![A-Z0-9])([0-9])(\d{7}[0-9])(?![A-Z0-9])")
# "6" could be B or G and both always pass the checksum (G takes a digit or a letter control): B (S.L., by far the
# most frequent issuer of tickets and invoices) is taken
_LEAD_DIGIT_AS_LETTER = {"8": "B", "6": "B", "5": "BS", "4": "A", "3": "B", "0": "D"}
_TAXID_LABEL_RE = re.compile(r"\b(nif|cif|dni|n\.i\.f|c\.i\.f|vat|tva|ust-?id|btw|partita iva|nipc)\b[^\n]{0,30}$", re.I)


def find_all(text: str) -> list[tuple[str, int, bool]]:
    """Return (normalised id, char offset, checksum_ok) for every candidate in text."""
    out = []
    for m in NIF_CANDIDATE_RE.finditer(text):
        v = normalize(m.group(0))
        if v and len(v) == 9:
            out.append((v, m.start(), is_valid(v)))
    # repair DNI whose control letter was OCR'd as a digit, only right after a NIF/CIF/DNI label
    taken = {o[1] for o in out}
    for m in _OCR_DNI_RE.finditer(text):
        if m.start() in taken or not _TAXID_LABEL_RE.search(text[max(0, m.start() - 16):m.start()]):
            continue
        expected = DNI_LETTERS[int(m.group(1)) % 23]
        if expected in _DIGIT_AS_LETTER.get(m.group(2), ""):
            out.append((m.group(1) + expected, m.start(), True))
    taken = {o[1] for o in out}
    for m in _OCR_CIF_RE.finditer(text):
        if m.start() in taken or not re.search(r"[OSIlB]", m.group(2)) or \
                not _TAXID_LABEL_RE.search(text[max(0, m.start() - 16):m.start()]):
            continue
        v = m.group(1).upper() + m.group(2).translate(_LETTER_AS_DIGIT) + m.group(3).upper()
        if is_valid(v):
            out.append((v, m.start(), True))
    # CIF whose organisation letter was OCR'd as a digit (617990318 → B17990318), only right after a NIF/CIF label,
    # only with a valid checksum and only when exactly one letter fits (never guessed between two)
    taken = {o[1] for o in out}
    for m in _OCR_CIF_LEAD_RE.finditer(text):
        if m.start() in taken or not _TAXID_LABEL_RE.search(text[max(0, m.start() - 16):m.start()]):
            continue
        fits = {c + m.group(2) for c in _LEAD_DIGIT_AS_LETTER.get(m.group(1), "") if _cif_ok(c + m.group(2))}
        if len(fits) == 1:
            out.append((fits.pop(), m.start(), True))
    # EU VAT ids (foreign suppliers), only right after a tax-id label
    text_eu = re.sub(r"(?<![A-Za-z0-9])1[Ee](?=\d{7}[A-Za-z]{1,2}\b)", "IE", text)  # OCR: Irish "IE" read as "1E" (same length)
    for m in EU_VAT_RE.finditer(text_eu):
        v = re.sub(r"\s", "", m.group(1)).upper()
        if m.start() in taken or not _TAXID_LABEL_RE.search(text[max(0, m.start() - 40):m.start()]):
            continue
        if EU_VAT_FULL.fullmatch(v) and sum(c.isdigit() for c in v) >= 6:
            out.append((v, m.start(), True))
    out.sort(key=lambda o: o[1])
    return out


# ---------------------------------------------------------------- fake generation
def fake_dni(rng: random.Random) -> str:
    n = rng.randint(10_000_000, 79_999_999)
    return f"{n:08d}{DNI_LETTERS[n % 23]}"


def fake_nie(rng: random.Random) -> str:
    p = rng.choice("XYZ")
    n = rng.randint(1_000_000, 9_999_999)
    num = int(str("XYZ".index(p)) + f"{n:07d}")
    return f"{p}{n:07d}{DNI_LETTERS[num % 23]}"


def fake_cif(rng: random.Random, org: str | None = None) -> str:
    org = org or rng.choice("BBBBBBAAAGEJ")
    digits = f"{rng.randint(0, 9_999_999):07d}"
    digit, letter = cif_control(org, digits)
    ctrl = letter if org in _CIF_LETTER_CONTROL else digit
    return f"{org}{digits}{ctrl}"


def corrupt(value: str, rng: random.Random) -> str:
    """Return a tax id with a wrong control character (for negative tests)."""
    last = value[-1]
    pool = "0123456789" if last.isdigit() else DNI_LETTERS
    choices = [c for c in pool if c != last]
    bad = value[:-1] + rng.choice(choices)
    return bad if not is_valid(bad) else corrupt(value, rng)
