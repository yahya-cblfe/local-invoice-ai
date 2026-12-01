"""Tiny multinomial naive-Bayes text classifier (pure Python, JSON-serialisable).

Used for: document type detection and expense category. Trained on synthetic data
by `facturalocal entrenar-clasificador`; the trained weights live in
`facturalocal/models/*.json` (a few hundred KB) so the product works offline with
no ML dependencies.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from .parse import strip_accents

TOKEN_RE = re.compile(r"[a-zñç]{2,}")
STOP = set("de la el en y a los las del por con para un una al se su sus es que lo o no le".split())


def tokens(text: str) -> list[str]:
    t = strip_accents(text.lower())
    toks = [w for w in TOKEN_RE.findall(t) if w not in STOP]
    bigrams = [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
    return toks + bigrams


class NaiveBayes:
    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha
        self.class_counts: Counter = Counter()
        self.word_counts: dict[str, Counter] = defaultdict(Counter)
        self.totals: Counter = Counter()
        self.vocab: set[str] = set()

    def fit(self, texts: list[str], labels: list[str]) -> "NaiveBayes":
        for t, y in zip(texts, labels):
            toks = set(tokens(t))  # binarised NB: robust to repeated lines
            self.class_counts[y] += 1
            self.word_counts[y].update(toks)
            self.totals[y] += len(toks)
            self.vocab.update(toks)
        return self

    def predict_proba(self, text: str) -> dict[str, float]:
        toks = set(tokens(text)) & self.vocab
        n = sum(self.class_counts.values())
        V = len(self.vocab)
        logp = {}
        for c, cc in self.class_counts.items():
            lp = math.log(cc / n)
            denom = self.totals[c] + self.alpha * V
            wc = self.word_counts[c]
            for w in toks:
                lp += math.log((wc.get(w, 0) + self.alpha) / denom)
            logp[c] = lp
        m = max(logp.values())
        ex = {c: math.exp(v - m) for c, v in logp.items()}
        s = sum(ex.values())
        return {c: v / s for c, v in sorted(ex.items(), key=lambda kv: -kv[1])}

    def predict(self, text: str) -> tuple[str, float]:
        p = self.predict_proba(text)
        c = next(iter(p))
        return c, p[c]

    def prune(self, min_count: int = 2) -> None:
        total = Counter()
        for wc in self.word_counts.values():
            total.update(wc)
        keep = {w for w, n in total.items() if n >= min_count}
        removed = self.vocab - keep
        for c, wc in self.word_counts.items():
            for w in list(wc):
                if w not in keep:
                    self.totals[c] -= wc.pop(w)
        self.vocab = keep
        del removed

    def save(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({
            "alpha": self.alpha, "class_counts": self.class_counts, "totals": self.totals,
            "word_counts": {c: dict(wc) for c, wc in self.word_counts.items()},
        }, ensure_ascii=False))

    @classmethod
    def load(cls, path: Path) -> "NaiveBayes":
        d = json.loads(Path(path).read_text())
        nb = cls(d["alpha"])
        nb.class_counts = Counter(d["class_counts"])
        nb.totals = Counter(d["totals"])
        nb.word_counts = defaultdict(Counter, {c: Counter(wc) for c, wc in d["word_counts"].items()})
        nb.vocab = set().union(*[set(wc) for wc in nb.word_counts.values()]) if nb.word_counts else set()
        return nb
