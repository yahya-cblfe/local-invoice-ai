#!/usr/bin/env python3
"""Scanned batch sample: 3 fake invoices (+ a terms page) rendered as images in ONE PDF, like a
gestoría scanning a stack of paper.   .venv/bin/python scripts/make_lote.py → samples/lote/"""
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.synth.render import render_pdf, render_png  # noqa: E402

rows = {json.loads(x)["id"]: json.loads(x) for x in (ROOT / "eval" / "realistas2.jsonl").read_text().splitlines()}
ids = ["real2-03-saas_es", "real2-07-materiales_descuento", None, "real2-10-catalan_ferreteria"]
TERMS = "Condiciones generales de venta\nLos productos viajan por cuenta del cliente.\nPágina 2 de 2"
out = ROOT / "samples" / "lote"
out.mkdir(parents=True, exist_ok=True)
rng = random.Random(7)
from PIL import Image  # noqa: E402

imgs = []
with tempfile.TemporaryDirectory() as td:
    for k, i in enumerate(ids):
        text = rows[i]["text"] if i else TERMS
        pdf, png = Path(td) / f"p{k}.pdf", Path(td) / f"p{k}.png"
        render_pdf(text, pdf, rng)
        render_png(pdf, png, rng, dpi=150)
        imgs.append(Image.open(png).convert("L").copy())
dst = out / "escaneo_3_facturas.pdf"
imgs[0].save(dst, save_all=True, append_images=imgs[1:], resolution=150)
truth = [{"paginas": p, **{k: rows[i]["truth"][k] for k in ("numero", "fecha", "total")}, "emisor": rows[i]["truth"]["emisor"]}
         for p, i in (("1", ids[0]), ("2-3", ids[1]), ("4", ids[3]))]
(out / "escaneo_3_facturas.verdad.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
print(dst, dst.stat().st_size // 1024, "KB")
