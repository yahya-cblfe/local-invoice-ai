#!/usr/bin/env python3
"""Dual-OCR combiner prototype (tuning sets only): rules on tesseract text A and RapidOCR text B, per-document policy."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import KEY_FIELDS, _get, evaluate, field_ok  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402


class Dual:
    def __init__(self, alt, policy):
        self.p = Pipeline(Config(modo="reglas"))
        self.alt, self.policy = alt, policy

    def process_text(self, text, **kw):
        a = self.p.process_text(text, **kw)
        bt = self.alt.get(text)
        if bt is None or self.policy == "tess":
            return a
        b = self.p.process_text(bt, **kw)
        if self.policy == "rapid":
            return b
        same = a["es_factura"] == b["es_factura"] and (not a["es_factura"] or all(field_ok(f, a, b) for f in KEY_FIELDS))
        ra, rb = a["requiere_revision"], b["requiere_revision"]
        if same:
            out = a if not ra else b
            if self.policy.startswith("acuerdo_libera"):
                out = dict(out, requiere_revision=ra and rb)
            return out
        # disagreement
        if self.policy.endswith("limpio") and (ra != rb):
            return dict(b if ra else a, requiere_revision=True) if self.policy.endswith("rev_limpio") else (b if ra else a)
        return dict(a if not ra else b, requiere_revision=True, motivos_revision=a.get("motivos_revision", []) + ["ocr_discrepante"])


ap = argparse.ArgumentParser()
ap.add_argument("--set", required=True)
ap.add_argument("--fuentes", default="realistas,realistas2,realistas3,realistas4,realistas5")
a = ap.parse_args()
truth = {r["id"]: r["truth"] for f in a.fuentes.split(",") for r in read_jsonl(ROOT / "eval" / f"{f}.jsonl")}
A = [r for r in read_jsonl(ROOT / "runs/exp_ocr" / f"{a.set}-tess.jsonl") if r["doc"] in truth]
B = {r["id"]: r["text"] for r in read_jsonl(ROOT / "runs/exp_ocr" / f"{a.set}-v6-ch-small.jsonl")}
rows = [dict(id=r["id"] if r["id"].endswith(".jpg") else r["id"] + ".jpg", text=r["text"], truth=truth[r["doc"]]) for r in A]
alt = {r["text"]: B[x["id"]] for r, x in zip(rows, A)}
for pol in ("tess", "rapid", "acuerdo", "acuerdo_libera", "acuerdo_limpio", "acuerdo_libera_limpio", "acuerdo_rev_limpio"):
    res = evaluate(Dual(alt, pol), rows, label=pol)
    print(f"{a.set:22} {pol:24} todos={res['campos']['_todos_clave']:.3f} det={res['deteccion']['accuracy']:.3f} "
          f"rev={res['revision']['tasa']:.3f} silent={res['revision']['errores_sin_revision']:.3f}")
