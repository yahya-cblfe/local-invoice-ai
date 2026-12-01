#!/usr/bin/env python3
"""Rules-mode regression check over every FIXED evaluation set (no regeneration, no OCR, no model).
Compares with eval/regresion-base.json and exits 1 if any set loses all-key accuracy, detection or
category accuracy, or gains silent errors. ~10 s on a laptop.
  .venv/bin/python scripts/regresion.py            # compare
  .venv/bin/python scripts/regresion.py --guardar  # accept the current numbers as the new baseline
Note: `facturalocal evaluar --split X` without --datos-jsonl regenerates data and is NOT comparable.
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

SETS = [ROOT / "data" / f"{s}.jsonl" for s in ("test", "holdout", "holdout2", "compuesta", "eval_pdf", "eval_png",
                                                "eval_jpg", "eval_jpg2")] + sorted((ROOT / "eval").glob("realistas*.jsonl")) \
    + sorted((ROOT / "eval").glob("fotos_movil*.jsonl")) \
    + [ROOT / "eval" / "tickets_foto_ajuste.jsonl"]  # tuning set only: eval/tickets_foto.jsonl is blind, never listed here
BASE = ROOT / "eval" / "regresion-base.json"
TOL = 1e-9

ap = argparse.ArgumentParser()
ap.add_argument("--guardar", action="store_true")
a = ap.parse_args()

p = Pipeline(Config(modo="reglas"))
cur = {}
for f in SETS:
    if not f.is_file():
        continue
    r = evaluate(p, read_jsonl(f), label=f.stem)
    cur[f.stem] = {"n": r["n_docs"], "todos_clave": r["campos"]["_todos_clave"], "deteccion": r["deteccion"]["accuracy"],
                   "categoria": r["categoria_accuracy"], "errores_sin_revision": r["revision"]["errores_sin_revision"],
                   "revision": r["revision"]["tasa"],
                   "descuadre": r["descuadre"]["recall_manipuladas"] if r["descuadre"]["n_manipuladas"] else None}

missing = [f.stem for f in SETS if not f.is_file()]
if missing and a.guardar:
    sys.exit(f"faltan conjuntos ({', '.join(missing)}): no se guarda una línea base incompleta")
# e-invoices (Facturae / UBL round-trip over the synthetic splits): exact-everything rate
if all((ROOT / "data" / f"{x}.jsonl").is_file() for x in ("test", "holdout", "holdout2")):
    sys.path.insert(0, str(ROOT / "scripts"))
    from eval_facturae import exact  # noqa: E402

    from facturalocal.facturae import build_cii, build_ubl, build_xml  # noqa: E402
    from facturalocal.ingest import ingest_bytes  # noqa: E402
    rows = [r for x in ("test", "holdout", "holdout2") for r in read_jsonl(ROOT / "data" / f"{x}.jsonl")
            if r["truth"].get("es_factura") and not r["truth"]["_meta"].get("descuadre")]
    for fmt, build in (("facturae", build_xml), ("ubl", build_ubl), ("cii", build_cii)):
        sel = [r for r in rows if fmt == "facturae" or not r["truth"].get("recargo_equivalencia")]
        sel = [r for r in sel if fmt != "cii" or not r["truth"].get("retencion_irpf")]
        good = rev = cat = silent = det = 0
        for r in sel:
            ing = ingest_bytes(build(r["truth"]), "f.xml")
            d = p.process_text(ing.text, mis_nifs=r["truth"]["_meta"]["mis_nifs"], estructurado=ing.estructurado[0])
            ok_ = exact(d, r["truth"])
            good += ok_
            rev += d["requiere_revision"]
            det += bool(d["es_factura"])
            cat += d.get("categoria") == r["truth"].get("categoria")
            silent += (not ok_) and not d["requiere_revision"]
        k = len(sel)
        cur[f"xml_{fmt}"] = {"n": k, "todos_clave": round(good / k, 4), "deteccion": round(det / k, 4), "categoria": round(cat / k, 4),
                             "errores_sin_revision": round(silent / k, 4), "revision": round(rev / k, 4), "descuadre": None}

# hand-written third-party-style e-invoices (real file path, batches split)
if (ROOT / "eval" / "efacturas_terceros.jsonl").is_file():
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "scripts" / "eval_efacturas_terceros.py"), "--etiqueta", "regresion"],
                   check=True, capture_output=True)
    t = json.loads((ROOT / "eval" / "efacturas_terceros-regresion.json").read_text())
    cur["xml_terceros"] = {"n": t["facturas"], "todos_clave": t["todos_clave"], "deteccion": 1 - len(t["archivos_rechazados"]) / t["archivos"],
                           "categoria": t["categoria"], "errores_sin_revision": round(t["errores_silenciosos"] / t["facturas"], 4),
                           "revision": t["revision"], "descuadre": None}
    (ROOT / "eval" / "efacturas_terceros-regresion.json").unlink()

if a.guardar or not BASE.is_file():
    BASE.write_text(json.dumps(cur, indent=1) + "\n")
    print(f"línea base guardada en {BASE.relative_to(ROOT)}")
base = json.loads(BASE.read_text())
bad = []
print(f"{'conjunto':<14}{'n':>5}  {'todos clave':>18}  {'categoría':>16}  {'err. sin rev.':>16}")
for k, v in cur.items():
    b = base.get(k)
    if b is None:
        print(f"{k:<14}{v['n']:>5}  {v['todos_clave']:>18.1%}  (nuevo, sin línea base)")
        continue
    arrow = lambda key: f"{b[key]:.1%}→{v[key]:.1%}" if abs(b[key] - v[key]) > TOL else f"{v[key]:.1%}"  # noqa: E731
    print(f"{k:<14}{v['n']:>5}  {arrow('todos_clave'):>18}  {arrow('categoria'):>16}  {arrow('errores_sin_revision'):>16}")
    if v["n"] != b["n"]:
        bad.append(f"{k}: n {b['n']} → {v['n']} (¿datos cambiados?)")
    for key in ("todos_clave", "deteccion", "categoria"):
        if v[key] < b[key] - TOL:
            bad.append(f"{k}: {key} {b[key]:.4f} → {v[key]:.4f}")
    if b.get("descuadre") is not None and (v["descuadre"] is None or v["descuadre"] < b["descuadre"] - TOL):
        bad.append(f"{k}: facturas manipuladas detectadas {b['descuadre']:.4f} → {v['descuadre']}")
    if v["errores_sin_revision"] > b["errores_sin_revision"] + TOL:
        bad.append(f"{k}: errores_sin_revision {b['errores_sin_revision']:.4f} → {v['errores_sin_revision']:.4f}")
for k in base:
    if k not in cur:
        bad.append(f"{k}: conjunto ausente (¿falta data/{k}.jsonl? genera los datos con scripts/eval_report.py)")
if bad:
    print("\nREGRESIÓN:\n  " + "\n  ".join(bad))
    sys.exit(1)
print("\nOK: ningún conjunto empeora")
