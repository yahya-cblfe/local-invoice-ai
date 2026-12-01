"""Character-level OCR noise. Amounts stay intact except in arithmetic mode."""

from __future__ import annotations

import random
import re
import unicodedata

NUMBER = re.compile(r"\d[\d\s.,]*\d|\d")
CONFUSABLE = {"o": "0", "O": "0", "l": "1", "I": "1", "s": "5", "S": "5", "B": "8"}


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def _blocked(text: str, protect: list[str] | None) -> list[bool]:
    """Number runs and caller-supplied tokens stay literal.

    A tax id is not recoverable from the other figures. Swapping B→8 on a
    Spanish CIF taught the model a gold id that was not on the page.
    """
    blocked = [False] * len(text)
    for match in NUMBER.finditer(text):
        for index in range(match.start(), match.end()):
            blocked[index] = True
    for token in protect or []:
        if not token:
            continue
        start = 0
        while True:
            found = text.find(token, start)
            if found < 0:
                break
            for index in range(found, found + len(token)):
                blocked[index] = True
            start = found + len(token)
    return blocked


def _confuse(text: str, rng: random.Random, probability: float, protect: list[str] | None = None) -> str:
    blocked = _blocked(text, protect)
    out = []
    for index, char in enumerate(text):
        if not blocked[index] and char in CONFUSABLE and rng.random() < probability:
            out.append(CONFUSABLE[char])
        else:
            out.append(char)
    return "".join(out)


def _wrap(text: str, rng: random.Random) -> str:
    lines = []
    for line in text.splitlines():
        if len(line) > 88 and rng.random() < 0.35:
            cut = 70 + rng.randrange(0, 12)
            lines.append(line[:cut])
            lines.append(line[cut:].lstrip())
        else:
            lines.append(line)
    if rng.random() < 0.7:
        lines.insert(0, rng.choice(["--- 1 / 1 ---", "[scan]", ""]))
        lines.append(rng.choice(["", "***", "---"]))
    return "\n".join(lines)


def _corrupt_amount(printed: str, rng: random.Random) -> str:
    digits = [index for index, char in enumerate(printed) if char.isdigit()]
    if not digits:
        return printed
    # Prefer a digit that is not the final cents digit, so the corruption is visible.
    index = digits[rng.randrange(0, max(1, len(digits) - 1))]
    replacement = str((int(printed[index]) + 1 + rng.randrange(8)) % 10)
    return printed[:index] + replacement + printed[index + 1 :]


def _amount_boundary(text: str, start: int, end: int) -> bool:
    """True when [start, end) is not a suffix of a longer amount.

    `12,00 €` is a suffix of `112,00 €`. `234,56 €` is a suffix of the French
    grouping `1 234,56 €` and of the Spanish grouping `1.234,56 €`.
    """
    if start > 0:
        prev = text[start - 1]
        if prev.isdigit() or prev in ".,":
            return False
        if prev.isspace() and start >= 2 and text[start - 2].isdigit():
            return False
    if end < len(text) and (text[end].isdigit() or text[end] in ".,"):
        return False
    return True


def _replace_last_amount(text: str, printed: str, rng: random.Random) -> str:
    if not printed:
        return text
    pattern = re.compile(re.escape(printed))
    spans = [match for match in pattern.finditer(text) if _amount_boundary(text, match.start(), match.end())]
    if not spans:
        return text
    corrupted = _corrupt_amount(printed, rng)
    if corrupted == printed:
        return text
    match = spans[-1]
    return text[: match.start()] + corrupted + text[match.end() :]


def apply_noise(
    text: str,
    level: str,
    rng: random.Random,
    total_printed: str,
    protect: list[str] | None = None,
) -> str:
    if level == "none":
        return text
    noisy = text
    if rng.random() < 0.85:
        noisy = _strip_accents(noisy)
    if level in ("labels", "arithmetic"):
        # Accent stripping does not touch tax ids or invoice numbers.
        noisy = _confuse(noisy, rng, 0.035 if level == "labels" else 0.02, protect)
    # Corrupt before wrapping, or a line break can slice the total token.
    # Replace the last whole amount, not a suffix of a larger one.
    if level == "arithmetic":
        noisy = _replace_last_amount(noisy, total_printed, rng)
    noisy = _wrap(noisy, rng)
    return unicodedata.normalize("NFC", noisy)
