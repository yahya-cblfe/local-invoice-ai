#!/usr/bin/env python3
"""Score the hand-written third-party-style e-invoices (scripts/make_efacturas_terceros.py) through the real file path
(Service.process_any with dividir, nothing stored). Silent error = accepted without review with a wrong key field.
  .venv/bin/python scripts/eval_efacturas_terceros.py [--etiqueta ciego] → eval/efacturas_terceros-<etiqueta>.json
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import FIELDS, KEY_FIELDS, _get, field_ok  # noqa: E402
from facturalocal.ingest import IngestError  # noqa: E402
from facturalocal.service import Service  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--etiqueta", default="reglas")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(ROOT / "eval" / "efacturas_terceros.jsonl")]
    n = ok_all = silent = rev = cat_ok = dir_ok = tipo_ok = esperadas = esperadas_ok = 0
    fld = {f: 0 for f in FIELDS}
    errores, archivos_fallidos = [], []
    with tempfile.TemporaryDirectory() as td:
        svc = Service(Config(modo="reglas", mis_nifs=["B17563420"], datos_dir=Path(td)))
        for r in rows:
            try:
                outs = svc.process_any((ROOT / r["archivo"]).read_bytes(), r["id"], guardar=False, dividir=True)
            except IngestError as e:
                archivos_fallidos.append({"id": r["id"], "error": str(e)})
                n += len(r["truths"])
                continue
            if len(outs) != len(r["truths"]):
                errores.append({"id": r["id"], "campo": "n_facturas", "pred": len(outs), "real": len(r["truths"])})
            for o, t in zip(outs, r["truths"]):
                p = o["resultado"]
                n += 1
                good = bool(p["es_factura"])
                for f in FIELDS:
                    ok = p["es_factura"] and field_ok(f, p, t)
                    fld[f] += ok
                    if f in KEY_FIELDS:
                        good &= ok
                    if not ok:
                        errores.append({"id": r["id"], "campo": f, "pred": _get(p, f) if f != "retencion_irpf" else p.get(f),
                                        "real": _get(t, f) if f != "retencion_irpf" else t.get(f)})
                ok_all += good
                rev += p["requiere_revision"]
                silent += (not good) and not p["requiere_revision"]
                dir_ok += p.get("direccion") == t["direccion"]
                tipo_ok += p.get("tipo_documento") == t["tipo_documento"]
                cat_ok += p.get("categoria") == t["categoria"]
                for k, v in (("direccion", p.get("direccion")), ("tipo_documento", p.get("tipo_documento")),
                             ("categoria", p.get("categoria"))):
                    if v != t[k]:
                        errores.append({"id": r["id"], "campo": k, "pred": v, "real": t[k]})
                esperada = (t.get("_meta") or {}).get("revision_esperada")
                if esperada:
                    esperadas += 1
                    esperadas_ok += esperada in p["motivos_revision"]
                if p["requiere_revision"] and not (esperada and esperada in p["motivos_revision"]):
                    errores.append({"id": r["id"], "campo": "_revision", "pred": p["motivos_revision"], "real": None})
    res = {"archivos": len(rows), "facturas": n, "todos_clave": round(ok_all / n, 4),
           "campos": {f: round(v / n, 4) for f, v in fld.items()}, "direccion": round(dir_ok / n, 4),
           "tipo_documento": round(tipo_ok / n, 4), "categoria": round(cat_ok / n, 4), "revision": round(rev / n, 4),
           "errores_silenciosos": silent, "revision_esperada": f"{esperadas_ok}/{esperadas}", "archivos_rechazados": archivos_fallidos, "_errores": errores}
    (ROOT / "eval" / f"efacturas_terceros-{a.etiqueta}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "_errores"}, ensure_ascii=False, indent=1))
    for e in errores:
        print(f"  {e['id']:<40} {e['campo']:<16} pred={e['pred']!r}  real={e['real']!r}")


if __name__ == "__main__":
    main()
