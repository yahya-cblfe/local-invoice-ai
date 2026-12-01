"""Synthetic tax ids with the public check digits we can actually compute.

ES CIF control: odd positions (1-based) doubled, digits summed, plus even
positions; control = (10 - sum % 10) % 10. Digit orgs A/B/E/H, letter orgs
P/Q/R/S/N/W mapped through JABCDEFGHI.
NIF/NIE letter: TRWAGMYFPDXBNJZSQVHLCKE[number % 23], NIE X/Y/Z -> 0/1/2.
PT NIF, FR TVA key (12 + 3 * SIREN) % 97, IT partita IVA Luhn-like check,
and GB 9-digit VAT (8..2 weights on the first 7 digits, last two make the
total divisible by 97) are checked. DE uses the ISO 7064 MOD 11,10 product
method on the first 8 digits. IE is format-only: the check letter depends
on a conversion table that has changed, and a wrong table would be worse
than no check.
"""

from __future__ import annotations

import random

NIF_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
CIF_LETTERS = "JABCDEFGHI"
DIGIT_ORGS = "ABEH"
LETTER_ORGS = "PQRSNW"


def _digits(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randrange(10)) for _ in range(n))


def nif_letter(number: int) -> str:
    return NIF_LETTERS[number % 23]


def es_nif(rng: random.Random) -> str:
    number = rng.randrange(10_000_000, 100_000_000)
    return f"{number:08d}{nif_letter(number)}"


def es_nie(rng: random.Random) -> str:
    prefix = rng.choice("XYZ")
    body = _digits(rng, 7)
    mapped = int({"X": "0", "Y": "1", "Z": "2"}[prefix] + body)
    return f"{prefix}{body}{nif_letter(mapped)}"


def cif_control_digit(seven: str) -> int:
    if len(seven) != 7 or not seven.isdigit():
        raise ValueError("CIF body must be 7 digits")
    total = 0
    for index, char in enumerate(seven):
        digit = int(char)
        if index % 2 == 0:
            digit *= 2
            total += digit // 10 + digit % 10
        else:
            total += digit
    return (10 - (total % 10)) % 10


def es_cif(rng: random.Random, org: str | None = None) -> str:
    org = org or rng.choice(DIGIT_ORGS + LETTER_ORGS)
    body = _digits(rng, 7)
    control = cif_control_digit(body)
    if org in DIGIT_ORGS:
        tail = str(control)
    else:
        tail = CIF_LETTERS[control]
    return f"{org}{body}{tail}"


def es_issuer_id(rng: random.Random, kind: str | None = None) -> str:
    kind = kind or rng.choices(["cif", "nif", "nie"], weights=[6, 3, 1])[0]
    if kind == "cif":
        raw = es_cif(rng)
    elif kind == "nie":
        raw = es_nie(rng)
    else:
        raw = es_nif(rng)
    return "ES" + raw


def es_raw(canonical: str) -> str:
    return canonical[2:] if canonical.startswith("ES") else canonical


def valid_es_nif_or_nie(raw: str) -> bool:
    if len(raw) == 9 and raw[:8].isdigit() and raw[8] in NIF_LETTERS:
        return nif_letter(int(raw[:8])) == raw[8]
    if len(raw) == 9 and raw[0] in "XYZ" and raw[1:8].isdigit() and raw[8] in NIF_LETTERS:
        mapped = int({"X": "0", "Y": "1", "Z": "2"}[raw[0]] + raw[1:8])
        return nif_letter(mapped) == raw[8]
    return False


def valid_es_cif(raw: str) -> bool:
    if len(raw) != 9 or raw[0] not in DIGIT_ORGS + LETTER_ORGS or not raw[1:8].isdigit():
        return False
    control = cif_control_digit(raw[1:8])
    if raw[0] in DIGIT_ORGS:
        return raw[8] == str(control)
    return raw[8] == CIF_LETTERS[control]


def valid_es_canonical(canonical: str) -> bool:
    if not canonical.startswith("ES") or len(canonical) != 11:
        return False
    raw = canonical[2:]
    return valid_es_nif_or_nie(raw) or valid_es_cif(raw)


def pt_nif(rng: random.Random, first: str = "5") -> str:
    body = first + _digits(rng, 7)
    total = sum(int(char) * weight for char, weight in zip(body, range(9, 1, -1)))
    check = 11 - (total % 11)
    if check >= 10:
        check = 0
    return "PT" + body + str(check)


def valid_pt(canonical: str) -> bool:
    if len(canonical) != 11 or not canonical.startswith("PT") or not canonical[2:].isdigit():
        return False
    body, check = canonical[2:10], int(canonical[10])
    total = sum(int(char) * weight for char, weight in zip(body, range(9, 1, -1)))
    expected = 11 - (total % 11)
    if expected >= 10:
        expected = 0
    return check == expected


def fr_vat(rng: random.Random) -> str:
    siren = rng.randrange(0, 1_000_000_000)
    key = (12 + 3 * (siren % 97)) % 97
    return f"FR{key:02d}{siren:09d}"


def valid_fr(canonical: str) -> bool:
    if len(canonical) != 13 or not canonical.startswith("FR") or not canonical[2:].isdigit():
        return False
    key = int(canonical[2:4])
    siren = int(canonical[4:])
    return key == (12 + 3 * (siren % 97)) % 97


def it_check_digit(first10: str) -> str:
    total = 0
    for index, char in enumerate(first10):
        digit = int(char)
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return str((10 - (total % 10)) % 10)


def it_vat(rng: random.Random) -> str:
    body = _digits(rng, 10)
    return "IT" + body + it_check_digit(body)


def valid_it(canonical: str) -> bool:
    if len(canonical) != 13 or not canonical.startswith("IT") or not canonical[2:].isdigit():
        return False
    return canonical[12] == it_check_digit(canonical[2:12])


def gb_vat(rng: random.Random) -> str:
    seven = _digits(rng, 7)
    weights = (8, 7, 6, 5, 4, 3, 2)
    total = sum(int(char) * weight for char, weight in zip(seven, weights))
    check = (97 - (total % 97)) % 97
    return "GB" + seven + f"{check:02d}"


def valid_gb(canonical: str) -> bool:
    if len(canonical) != 11 or not canonical.startswith("GB") or not canonical[2:].isdigit():
        return False
    digits = canonical[2:]
    weights = (8, 7, 6, 5, 4, 3, 2)
    total = sum(int(char) * weight for char, weight in zip(digits[:7], weights))
    return (total + int(digits[7:])) % 97 == 0


def de_check_digit(first8: str) -> str:
    """ISO 7064 MOD 11,10, the German USt-IdNr check on the first 8 digits."""
    if len(first8) != 8 or not first8.isdigit():
        raise ValueError("German VAT body must be 8 digits")
    product = 10
    for char in first8:
        total = (int(char) + product) % 10
        if total == 0:
            total = 10
        product = (2 * total) % 11
    # (11 - P) mod 10. P is 1..10 for an 8-digit body (2 * 1..10 is never
    # divisible by 11), so the old "11 - P, and 10 becomes 0" branch matched
    # every reachable value. The modulo is the ISO definition, including P = 0.
    return str((11 - product) % 10)


def de_vat(rng: random.Random) -> str:
    body = _digits(rng, 8)
    return "DE" + body + de_check_digit(body)


def valid_de(canonical: str) -> bool:
    if len(canonical) != 11 or not canonical.startswith("DE") or not canonical[2:].isdigit():
        return False
    return canonical[10] == de_check_digit(canonical[2:10])


def ie_vat(rng: random.Random) -> str:
    return "IE" + _digits(rng, 7) + rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def valid_ie(canonical: str) -> bool:
    return (
        len(canonical) == 10
        and canonical.startswith("IE")
        and canonical[2:9].isdigit()
        and canonical[9].isalpha()
    )


def issuer_id(rng: random.Random, country: str) -> str:
    if country == "ES":
        return es_issuer_id(rng)
    if country == "PT":
        return pt_nif(rng)
    if country == "FR":
        return fr_vat(rng)
    if country == "IT":
        return it_vat(rng)
    if country == "DE":
        return de_vat(rng)
    if country == "GB":
        return gb_vat(rng)
    if country == "IE":
        return ie_vat(rng)
    raise ValueError(country)


def valid_issuer(canonical: str, country: str) -> bool:
    checks = {
        "ES": valid_es_canonical,
        "PT": valid_pt,
        "FR": valid_fr,
        "IT": valid_it,
        "DE": valid_de,
        "GB": valid_gb,
        "IE": valid_ie,
    }
    return checks[country](canonical)


def es_iban(rng: random.Random) -> str:
    """Mod-97 IBAN. Bank 9999 is a synthetic code, not a real entity."""
    bban = "9999" + _digits(rng, 16)

    def convert(text: str) -> str:
        out = []
        for char in text:
            if char.isalpha():
                out.append(str(ord(char.upper()) - 55))
            else:
                out.append(char)
        return "".join(out)

    check = 98 - (int(convert(bban + "ES00")) % 97)
    return f"ES{check:02d}{bban}"


def valid_iban(iban: str) -> bool:
    rearranged = iban[4:] + iban[:4]
    converted = "".join(str(ord(char) - 55) if char.isalpha() else char for char in rearranged)
    return int(converted) % 97 == 1
