#!/usr/bin/env python3
"""OCR engine comparison on TUNING images only, against the source text (no extraction scores).

Metrics per image set and engine:
  cer       character error rate (Levenshtein / source length) on whitespace-normalised text
  importes  share of the source's amounts (1.234,56 / 34,30 / 0,69 …) found verbatim in the OCR text
  s/img     seconds per image
OCR texts are saved to runs/exp_ocr/<set>-<engine>.jsonl so extraction can be compared on tuning sets later.

  .venv-ocr/bin/python scripts/exp_ocr.py --imgs data/fotos_movil --fuentes realistas,realistas2,realistas3,realistas4,realistas5
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rapidfuzz.distance import Levenshtein  # noqa: E402

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import _preprocess, ocr_image  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

AMT = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})*,\d{2}(?![\d,])|(?<![\d.,])\d+\.\d{2}(?![\d.])")


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def doc_id(img: Path) -> str:
    return re.sub(r"(_p\d+|_f\d+)$", "", img.stem)


def lines_from_boxes(boxes, txts, gap_spaces: bool = True) -> str:
    """RapidOCR boxes → text lines in reading order (rows by vertical overlap, then left to right)."""
    items = []
    for b, t in zip(boxes, txts):
        xs, ys = [p[0] for p in b], [p[1] for p in b]
        items.append((min(ys), max(ys), min(xs), max(xs), t))
    items.sort(key=lambda r: (r[0] + r[1]) / 2)
    rows: list[list] = []
    for it in items:
        cy, h = (it[0] + it[1]) / 2, it[1] - it[0]
        if rows:
            r = rows[-1]
            rcy = sum((x[0] + x[1]) / 2 for x in r) / len(r)
            rh = sum(x[1] - x[0] for x in r) / len(r)
            if abs(cy - rcy) < 0.5 * min(h, rh):
                r.append(it)
                continue
        rows.append([it])
    out = []
    for r in rows:
        r.sort(key=lambda x: x[2])
        s = r[0][4]
        for prev, cur in zip(r, r[1:]):
            cw = max(1.0, (prev[3] - prev[2]) / max(1, len(prev[4])))
            gap = cur[2] - prev[3]
            s += ("   " if gap_spaces and gap > 2.5 * cw else " ") + cur[4]
        out.append(s)
    return "\n".join(out)


class Rapid:
    def __init__(self, version: str, lang: str, model_type: str, threads: int = -1):
        from rapidocr import LangDet, LangRec, ModelType, OCRVersion, RapidOCR
        ver = {"v4": OCRVersion.PPOCRV4, "v5": OCRVersion.PPOCRV5, "v6": OCRVersion.PPOCRV6}[version]
        mt = {m.value: m for m in ModelType}[model_type]
        params = {"Rec.ocr_version": ver, "Rec.lang_type": {lr.value: lr for lr in LangRec}[lang], "Rec.model_type": mt,
                  "Det.ocr_version": ver, "Det.model_type": mt, "Global.log_level": "error",
                  "EngineConfig.onnxruntime.intra_op_num_threads": threads}
        if version != "v6":
            params["Det.lang_type"] = LangDet.CH
        self.eng = RapidOCR(params=params)

    def __call__(self, img: Path, pre: bool) -> str:
        src = img
        with tempfile.TemporaryDirectory() as td:
            if pre:
                src = Path(td) / "pre.png"
                _preprocess(img, src)
            res = self.eng(str(src))
            if res.boxes is None:
                return ""
            return lines_from_boxes(res.boxes, res.txts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--imgs", required=True, help="directory of .jpg images")
    ap.add_argument("--fuentes", required=True, help="eval/<x>.jsonl names with the source text, comma separated")
    ap.add_argument("--motores", default="tess,v5-latin-mobile,v6-ch-small")
    ap.add_argument("--pre", default="1", help="1 = same Pillow clean-up as the product before RapidOCR")
    ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    src = {}
    for f in a.fuentes.split(","):
        for r in read_jsonl(ROOT / "eval" / f"{f}.jsonl"):
            src[r["id"]] = r["text"]
    imgs = sorted(p for p in Path(a.imgs).glob("*.jpg") if doc_id(p) in src)
    if a.max:
        imgs = imgs[: a.max]
    docs: dict[str, list[Path]] = {}
    for p in imgs:
        docs.setdefault(doc_id(p), []).append(p)
    tess = Config.from_env(modo="reglas").tessdata
    outdir = ROOT / "runs" / "exp_ocr"
    outdir.mkdir(parents=True, exist_ok=True)
    name = Path(a.imgs).name
    for m in a.motores.split(","):
        if m == "tess":
            run = lambda p: ocr_image(p, tess)[0]  # noqa: E731
        else:
            ver, lang, mt = m.split("-")
            eng = Rapid(ver, lang, mt)
            run = lambda p, eng=eng: eng(p, a.pre == "1")  # noqa: E731
        t0, n_img = time.time(), 0
        cer_num = cer_den = am_hit = am_tot = 0
        rows = []
        for d, pages in docs.items():
            if len(pages) > 1 and "_f" in pages[0].stem:  # ticket photos: each photo is a full copy
                groups = [[p] for p in pages]
            else:
                groups = [pages]
            for g in groups:
                text = "\n".join(run(p) for p in g)
                n_img += len(g)
                s, o = norm(src[d]), norm(text)
                cer_num += Levenshtein.distance(s, o)
                cer_den += len(s)
                amts = AMT.findall(src[d])
                am_tot += len(amts)
                am_hit += sum(1 for x in amts if x in text)
                rows.append({"id": g[0].name if len(g) == 1 and "_f" in g[0].stem else d, "doc": d, "text": text})
        dt = time.time() - t0
        (outdir / f"{name}-{m}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(f"{name:22} {m:18} cer={cer_num / max(1, cer_den):.3f} importes={am_hit / max(1, am_tot):.3f} "
              f"s/img={dt / max(1, n_img):.2f}  ({n_img} imgs)", flush=True)


if __name__ == "__main__":
    main()
