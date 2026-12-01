#!/usr/bin/env python3
"""Re-OCR an image set with the current product code (parallel) and rebuild the eval jsonl with the truth of a
reference jsonl. Images named <id>_p<k>.jpg (one per page, phone photos) or <id>.jpg (one per document).
  nice -n 10 .venv/bin/python scripts/exp_fotos.py --imagenes data/fotos_movil --ref eval/fotos_movil.jsonl \
      --salida /tmp/fm.jsonl
Then: score with facturalocal.evaluate (see --puntuar).
"""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
os.environ.setdefault("FACTURALOCAL_QR", "0")

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.synth.generate import read_jsonl, write_jsonl  # noqa: E402

TESS = Config.from_env(modo="reglas").tessdata


def _ocr(p: str) -> tuple[str, str, list[str]]:
    r = ingest_path(Path(p), TESS)
    return p, r.text, r.avisos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--imagenes", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--hilos", type=int, default=8)
    ap.add_argument("--puntuar", default="", help="etiqueta: puntúa y guarda en /tmp/<etiqueta>.json")
    a = ap.parse_args()
    ref = {r["id"]: r for r in read_jsonl(Path(a.ref))}
    imgs = sorted(str(p) for p in Path(a.imagenes).glob("*.jpg"))
    with ProcessPoolExecutor(a.hilos) as ex:
        res = list(ex.map(_ocr, imgs))
    pages: dict[str, list] = {}
    nfoto = 0
    for p, text, av in res:
        stem = Path(p).stem
        m = re.match(r"(.*)_p(\d+)$", stem)
        doc, k = (m.group(1), int(m.group(2))) if m else (stem, 1)
        pages.setdefault(doc + ".jpg", []).append((k, text))
        nfoto += any("foto" in x for x in av)
    rows = []
    for rid, r in ref.items():
        pg = sorted(pages.get(rid, []))
        rows.append({"id": rid, "text": "\n".join(t for _, t in pg), "truth": r["truth"]})
    write_jsonl(rows, Path(a.salida))
    print(f"{len(rows)} docs, {nfoto}/{len(imgs)} imágenes con limpieza de foto → {a.salida}", file=sys.stderr)
    if a.puntuar:
        from facturalocal.evaluate import evaluate
        from facturalocal.pipeline import Pipeline
        d = evaluate(Pipeline(Config(modo="reglas")), rows, label=a.puntuar)
        Path(f"/tmp/{a.puntuar}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
        print(json.dumps({"todos_clave": d["campos"]["_todos_clave"], "deteccion": d["deteccion"]["accuracy"],
                          "revision": d["revision"], "campos": d["campos"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
