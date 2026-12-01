"""Decimal money helpers. Gold JSON stores amounts as two-decimal strings."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
MONEY_RE_SOURCE = r"^-?(?:0|[1-9]\d*)\.\d{2}$"


def q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def money_str(value: Decimal) -> str:
    rounded = q2(value)
    if rounded == 0:
        rounded = Decimal("0.00")
    return f"{rounded:.2f}"


def parse_decimal(value) -> Decimal | None:
    """Accept gold strings, JSON numbers, and ES/FR/UK printed amounts."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip()
    if not text or text.lower() == "null":
        return None
    for token in ("€", "£", "EUR", "GBP", "eur", "gbp"):
        text = text.replace(token, "")
    text = text.replace(" ", "").replace("\u00a0", "")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except Exception:
        return None


def same_money(left, right, tolerance: Decimal = CENT) -> bool:
    a = parse_decimal(left)
    b = parse_decimal(right)
    if a is None or b is None:
        return a is None and b is None
    return abs(q2(a) - q2(b)) <= tolerance


def format_amount(value: Decimal, language: str) -> str:
    """Locale printing. The model must still emit canonical '.' decimals."""
    negative = value < 0
    text = f"{q2(abs(value)):.2f}"
    whole, frac = text.split(".")
    if language in ("en_GB", "en_IE"):
        grouped = f"{int(whole):,}"
        body = f"{grouped}.{frac}"
    elif language == "fr":
        parts: list[str] = []
        rest = whole
        while rest:
            parts.append(rest[-3:])
            rest = rest[:-3]
        grouped = " ".join(reversed(parts))
        body = f"{grouped},{frac}"
    else:
        parts = []
        rest = whole
        while rest:
            parts.append(rest[-3:])
            rest = rest[:-3]
        grouped = ".".join(reversed(parts))
        body = f"{grouped},{frac}"
    return f"-{body}" if negative else body


def currency_amount(value: Decimal, language: str, currency: str) -> str:
    amount = format_amount(value, language)
    if language == "en_GB" and currency == "GBP":
        return f"£{amount}"
    if language == "en_IE":
        return f"€{amount}"
    if language == "en_GB":
        return f"{amount} {currency}"
    return f"{amount} €" if currency == "EUR" else f"{amount} {currency}"
