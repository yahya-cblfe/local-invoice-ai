#!/usr/bin/env python3
"""Rules-mode extraction score of OCR texts saved by scripts/exp_ocr.py (tuning sets only).
  .venv/bin/python scripts/score_ocr_texts.py runs/exp_ocr/fotos_movil-tess.jsonl --fuentes realistas,realistas2,...
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import evaluate  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--fuentes", required=True)
ap.add_argument("--errores", action="store_true")
a = ap.parse_args()
truth = {r["id"]: r["truth"] for f in a.fuentes.split(",") for r in read_jsonl(ROOT / "eval" / f"{f}.jsonl")}
p = Pipeline(Config(modo="reglas"))
for fp in a.files:
    rows = [dict(id=r["id"], text=r["text"], truth=truth[r["doc"]]) for r in read_jsonl(Path(fp)) if r["doc"] in truth]
    res = evaluate(p, rows, label=Path(fp).stem)
    print(f"{Path(fp).stem:40} n={res['n_docs']:3} todos_clave={res['campos']['_todos_clave']:.3f} "
          f"det={res['deteccion']['accuracy']:.3f} rev={res['revision']['tasa']:.3f} "
          f"silent={res['revision']['errores_sin_revision']:.3f}")
    if a.errores:
        for e in res["_errores"][:40]:
            print("   ", json.dumps(e, ensure_ascii=False)[:300])
