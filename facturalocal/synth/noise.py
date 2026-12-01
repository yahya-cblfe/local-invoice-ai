"""OCR-like corruption of clean text."""
from __future__ import annotations

import random

CONFUSIONS = {"0": "O", "O": "0", "1": "l", "l": "1", "5": "S", "S": "5", "8": "B", ",": ".", "é": "e",
              "á": "a", "í": "i", "ó": "o", "ú": "u", "ñ": "n", "º": "o", "€": "E", "I": "1", "rn": "m"}


def ocr_noise(rng: random.Random, text: str, level: float | None = None) -> str:
    level = level if level is not None else rng.uniform(0.005, 0.03)
    out_lines = []
    for line in text.splitlines():
        if rng.random() < 0.05 and len(line) > 30:  # break a line
            cut = rng.randint(10, len(line) - 10)
            out_lines += [line[:cut], line[cut:]]
            continue
        chars = list(line)
        for i, c in enumerate(chars):
            r = rng.random()
            if r < level and c in CONFUSIONS:
                # keep amounts mostly intact: digits corrupt at half the rate
                if c.isdigit() and rng.random() < 0.5:
                    continue
                chars[i] = CONFUSIONS[c]
            elif r < level * 1.3 and c == " " and rng.random() < 0.3:
                chars[i] = "  "
        line = "".join(chars)
        if rng.random() < 0.1:
            line = "   " + line
        out_lines.append(line)
    if rng.random() < 0.3:
        out_lines.insert(0, rng.choice(["~", "|", "' .", "_", "»"]))
    return "\n".join(out_lines) + "\n"
