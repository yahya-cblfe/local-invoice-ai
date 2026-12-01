#!/usr/bin/env python3
"""Score precomputed LLM predictions (eval/preds-<name>.jsonl) with the standard harness, CPU only.

Modes: 'llm' (model output, rules only fill gaps) and 'hibrido' (validators pick per field).
  .venv/bin/python scripts/score_llm.py --name lora
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import evaluate, save  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402


class Precomputed:
    name = "precomputed"

    def __init__(self, preds: dict[str, dict], texts: dict[str, str]):
        self.by_text = {texts[i]: p for i, p in preds.items() if i in texts}

    def available(self):
        return True

    def extract(self, text, mis_nifs=None):
        from facturalocal.llm import LLMUnavailable
        p = self.by_text.get(text)
        if p is None:
            raise LLMUnavailable("sin predicción")
        return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    a = ap.parse_args()
    preds = {}
    splits = {}
    for line in (ROOT / "eval" / f"preds-{a.name}.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        preds[r["id"]] = r["pred"] if r["pred"] is not None else {"es_factura": None}
        splits.setdefault(r["split"], []).append(r["id"])
    sources = {"test": ROOT / "data" / "test.jsonl", "holdout": ROOT / "data" / "holdout.jsonl",
               "holdout2": ROOT / "data" / "holdout2.jsonl", "eval_png": ROOT / "data" / "eval_png.jsonl",
               "compuesta": ROOT / "data" / "compuesta.jsonl", "eval_jpg": ROOT / "data" / "eval_jpg.jsonl", "eval_jpg2": ROOT / "data" / "eval_jpg2.jsonl"}
    summary = {}
    for split, ids in splits.items():
        src = sources.get(split) or next(ROOT.glob(f"**/{split}.jsonl"))
        rows = {r["id"]: r for r in read_jsonl(src)}
        sel = [rows[i] for i in ids if i in rows]
        texts = {r["id"]: r["text"] for r in sel}
        for modo in ("llm", "hibrido"):
            pl = Pipeline(Config(modo="reglas"))
            pl.cfg.modo = modo
            pl.llm = Precomputed(preds, texts)
            res = evaluate(pl, sel, label=f"{a.name}-{modo}-{split}")
            save(res, ROOT / "eval", f"{a.name}-{modo}-{split}")
            res.pop("_errores")
            summary[f"{modo}/{split}"] = {"n": res["n_docs"], "deteccion_acc": res["deteccion"]["accuracy"],
                                          "todos_clave": res["campos"]["_todos_clave"], "campos": res["campos"],
                                          "categoria": res["categoria_accuracy"], "descuadre": res["descuadre"],
                                          "revision": res["revision"]}
        pr = Pipeline(Config(modo="reglas"))
        res = evaluate(pr, sel, label=f"reglas-{split}-subset")
        res.pop("_errores")
        summary[f"reglas/{split}"] = {"n": res["n_docs"], "deteccion_acc": res["deteccion"]["accuracy"],
                                      "todos_clave": res["campos"]["_todos_clave"], "campos": res["campos"],
                                      "categoria": res["categoria_accuracy"], "descuadre": res["descuadre"],
                                      "revision": res["revision"]}
    (ROOT / "eval" / f"{a.name}-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    for k, v in summary.items():
        print(f"{k:22} n={v['n']:4} det={v['deteccion_acc']:.3f} todos_clave={v['todos_clave']:.3f} "
              f"cat={v['categoria']:.3f} revision={v['revision']['tasa']:.3f} err_sin_rev={v['revision']['errores_sin_revision']:.3f}")


if __name__ == "__main__":
    main()
