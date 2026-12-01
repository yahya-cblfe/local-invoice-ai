#!/usr/bin/env python3
"""The hand-written realistic sets (eval/realistas*.jsonl, 56 docs) printed and 'scanned' as JPEG (rotation, blur,
speckle, JPEG 60–85), then read back with the product's own OCR. Measures the realistic formats the way clients
actually send them (photos / scans). Images → data/realistas_jpg/ (not committed); OCR text + truth →
eval/realistas_jpg.jsonl (committed, so scripts/regresion.py can re-score without OCR).
  nice -n 10 .venv/bin/python scripts/make_realistas_jpg.py
  nice -n 10 .venv/bin/python scripts/make_realistas_jpg.py --conjuntos realistas6,realistas7 --nombre realistas_jpg2 --semilla 43
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.synth.generate import read_jsonl, write_jsonl  # noqa: E402
from facturalocal.synth.render import render_example  # noqa: E402

import argparse  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--conjuntos", default="realistas,realistas2,realistas3,realistas4,realistas5",
                help="sets to scan (default = the 56 docs of the first blind scanned set, seed 41)")
ap.add_argument("--nombre", default="realistas_jpg")
ap.add_argument("--semilla", type=int, default=41)
a = ap.parse_args()
out_dir = ROOT / "data" / a.nombre
tess = Config.from_env(modo="reglas").tessdata
rng = random.Random(a.semilla)
rows = []
for f in [ROOT / "eval" / f"{c}.jsonl" for c in a.conjuntos.split(",")]:
    for r in read_jsonl(f):
        p = render_example(r, out_dir, "jpg", rng, name=r["id"])
        rows.append({"id": r["id"] + ".jpg", "text": ingest_path(p, tess).text, "truth": r["truth"]})
        print(p.name, flush=True)
write_jsonl(rows, ROOT / "eval" / f"{a.nombre}.jsonl")
print(f"{len(rows)} documentos → eval/{a.nombre}.jsonl")
