#!/usr/bin/env python3
"""Add the second OCR reading (`text_alt`, RapidOCR via facturalocal/ocr2.py) to image-based eval sets, in place.
Images are looked up in data/<set>/ (<id> itself, or <stem>_p1.jpg, _p2.jpg … for multi-page photos).
No scoring here. Run in the venv that has rapidocr:
  nice -n 10 .venv-ocr/bin/python scripts/add_ocr_alt.py eval/fotos_movil.jsonl data/eval_jpg.jsonl …
"""
import os
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FACTURALOCAL_OCR2_HILOS", "2")

from facturalocal import ocr2  # noqa: E402
from facturalocal.synth.generate import read_jsonl, write_jsonl  # noqa: E402


def imgs_for(set_dir: Path, rid: str) -> list[Path]:
    p = set_dir / rid
    if p.is_file():
        return [p]
    stem = rid.rsplit(".", 1)[0]
    return sorted(set_dir.glob(f"{stem}_p*.jpg"), key=lambda x: int(x.stem.rsplit("_p", 1)[1]))


def work(paths):
    outs = [ocr2.leer(p) for p in paths]
    return None if any(o is None for o in outs) or not paths else "\n".join(outs)


def main():
    for f in (Path(x).resolve() for x in sys.argv[1:]):
        rel = f.relative_to(ROOT / ("eval" if f.parts[-2] != "data" and "eval" in f.parts else "data"))
        set_dir = ROOT / "data" / rel.with_suffix("")
        rows = read_jsonl(f)
        jobs = [imgs_for(set_dir, r["id"]) for r in rows]
        missing = sum(1 for j in jobs if not j)
        with Pool(6) as pool:
            alts = pool.map(work, jobs, chunksize=2)
        for r, a in zip(rows, alts):
            if a is not None:
                r["text_alt"] = a
        write_jsonl(rows, f)
        print(f"{f.relative_to(ROOT)}: {sum(a is not None for a in alts)}/{len(rows)} con text_alt (sin imagen: {missing})", flush=True)


if __name__ == "__main__":
    main()
