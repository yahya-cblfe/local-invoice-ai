#!/usr/bin/env python3
"""How much does reading the VeriFactu QR help on scanned invoices? Synthetic only.

Renders N test-layout invoices as JPEG scans with a VeriFactu QR pasted in a corner (as 2026 invoices
carry), then scores the rules engine reading the same OCR text without and with the decoded QR.
  .venv/bin/python scripts/eval_qr.py --n 60 --semilla 31
"""
import argparse
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import evaluate, save  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import generate  # noqa: E402
from facturalocal.synth.render import render_example  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=60)
ap.add_argument("--semilla", type=int, default=31)
a = ap.parse_args()
cfg = Config.from_env(modo="reglas")
rng = random.Random(a.semilla)
exs = [e for e in generate(a.n * 2, a.semilla, "test", noise_p=0.0) if e["truth"]["es_factura"]][: a.n]
rows = []
from PIL import Image  # noqa: E402

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    for ex in exs:
        t = ex["truth"]
        # the QR carries the real total, even when the printed one was manipulated
        real_total = round((t["base_imponible"] or 0) + (t["cuota_iva"] or 0) + (t.get("recargo_equivalencia") or 0)
                           - ((t.get("retencion_irpf") or {}).get("importe") or 0), 2) if t["_meta"].get("descuadre") else t["total"]
        f = t["fecha"]
        url = ("https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR?nif=" + t["emisor"]["nif"] +
               "&numserie=" + quote(t["numero"], safe="") + f"&fecha={f[8:10]}-{f[5:7]}-{f[:4]}&importe={real_total:.2f}")
        png = render_example(ex, td, "png", rng)
        subprocess.run(["qrencode", "-o", str(td / "qr.png"), "-s", "4", "-m", "2", url], check=True)
        page, code = Image.open(png).convert("L"), Image.open(td / "qr.png").convert("RGBA").convert("L")
        page.paste(code, (page.width - code.width - 40, page.height - code.height - 40))
        jpg = td / f"{ex['id']}.jpg"
        page.save(jpg, quality=70)
        ing = ingest_path(jpg, cfg.tessdata)
        rows.append({"id": ex["id"], "text": ing.text, "qr": ing.qr or [], "truth": t})


class ConQR(Pipeline):
    def __init__(self, qr_by_text):
        super().__init__(Config(modo="reglas"))
        self.qr_by_text = qr_by_text

    def process_text(self, text, mis_nifs=None, today=None, meta=None, qr_codes=None):
        return super().process_text(text, mis_nifs, today, meta, qr_codes=self.qr_by_text.get(text))


decoded = sum(1 for r in rows if r["qr"])
res = {}
for name, pl in (("sin_qr", Pipeline(Config(modo="reglas"))), ("con_qr", ConQR({r["text"]: r["qr"] for r in rows}))):
    r = evaluate(pl, rows, label=f"qr-{name}")
    save(r, ROOT / "eval", f"qr-{name}")
    res[name] = {"todos_clave": r["campos"]["_todos_clave"], "errores_sin_revision": r["revision"]["errores_sin_revision"],
                 "revision": r["revision"]["tasa"], "descuadre": r["descuadre"]}
out = {"n": len(rows), "qr_leidos": decoded, **res}
print(json.dumps(out, indent=1, ensure_ascii=False))
(ROOT / "eval" / "qr-resumen.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
