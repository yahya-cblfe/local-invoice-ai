#!/usr/bin/env python3
"""Create the committed demo set in samples/ (synthetic, fake companies only).

All documents are addressed to / issued by the fictitious demo business
"Serveis Digitals Tramuntana S.L." so ingreso/gasto works with
FACTURALOCAL_MIS_NIFS set to its (fake) CIF.
"""
from __future__ import annotations

import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.synth import entities as E  # noqa: E402
from facturalocal.synth.generate import build_invoice, build_negative, render_text  # noqa: E402
from facturalocal.synth.render import render_example  # noqa: E402

OUT = ROOT / "samples"
OWN = E.OWN[0]

# (file name, fmt, builder kwargs, predicate on truth)
PLAN = [
    ("01_factura_fontaneria", "pdf", dict(layout="clasica", force_dir="gasto"), lambda t: t["categoria"] == "reparaciones_mantenimiento" and not t["_meta"]["descuadre"]),
    ("02_ticket_gasolinera", "png", dict(layout="ticket"), lambda t: t["categoria"] == "combustible_vehiculo" and not t["_meta"]["descuadre"]),
    ("03_minuta_abogado_irpf", "pdf", dict(layout="minuta", force_dir="gasto"), lambda t: t["retencion_irpf"] and not t["_meta"]["descuadre"]),
    ("04_mayorista_multi_iva", "pdf", dict(layout="multi_iva", force_dir="gasto"), lambda t: len(t["desglose_iva"]) >= 2 and not t["_meta"]["descuadre"]),
    ("05_factura_catalan", "jpg", dict(layout="catalan", force_dir="gasto"), lambda t: not t["_meta"]["descuadre"] and t["tipo_documento"] == "factura"),
    ("06_suscripcion_software", "pdf", dict(layout="saas"), lambda t: t["categoria"] == "software_suscripciones" and not t["_meta"]["descuadre"]),
    ("07_luz_suministro", "pdf", dict(layout="suministro"), lambda t: t["categoria"] == "suministros" and not t["_meta"]["descuadre"]),
    ("08_factura_emitida_ingreso", "pdf", dict(layout="clasica", force_dir="ingreso"), lambda t: not t["_meta"]["descuadre"] and t["tipo_documento"] == "factura"),
    ("09_rectificativa_abono", "pdf", dict(layout="compacta", force_dir="gasto"), lambda t: t["tipo_documento"] == "rectificativa" and not t["_meta"]["descuadre"]),
    ("10_descuadre_total", "pdf", dict(layout="clasica", force_dir="gasto", mismatch_p=1.0), lambda t: t["_meta"]["descuadre"]),
    ("11_tabla_resumen", "png", dict(layout="tabla_resumen", force_dir="gasto"), lambda t: not t["_meta"]["descuadre"] and t["tipo_documento"] == "factura"),
    ("12_correo_factura", "txt", dict(layout="email_texto", force_dir="gasto"), lambda t: not t["_meta"]["descuadre"] and t["tipo_documento"] == "factura"),
]
NEG = [("13_presupuesto_no_es_factura", "pdf", "presupuesto"), ("14_albaran_no_es_factura", "png", "albaran"),
       ("15_proforma_no_es_factura", "pdf", "proforma")]


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    rng = random.Random(2026)
    index = []
    for name, fmt, kw, pred in PLAN:
        for _ in range(5000):
            kw2 = dict(kw)
            mp = kw2.pop("mismatch_p", 0.0)
            t = build_invoice(rng, own=OWN, mismatch_p=mp, **kw2)
            if pred(t):
                break
        else:
            raise SystemExit(f"no example for {name}")
        ex = {"id": name, "text": render_text(rng, t), "truth": t}
        render_example(ex, OUT, fmt, rng, name)
        index.append({"archivo": f"{name}.{fmt}", "layout": t["_meta"]["layout"], "tipo": t["tipo_documento"],
                      "emisor": t["emisor"]["nombre"], "total": t["total"], "descuadre": t["_meta"]["descuadre"]})
    for name, fmt, kind in NEG:
        t = build_negative(rng, kind, own=OWN)
        ex = {"id": name, "text": render_text(rng, t), "truth": t}
        t["_meta"].pop("lines_text", None)
        render_example(ex, OUT, fmt, rng, name)
        index.append({"archivo": f"{name}.{fmt}", "layout": t["_meta"]["layout"], "tipo": "no_factura"})
    # duplicate: same invoice as 01, re-sent as a different file
    shutil.copy(OUT / "01_factura_fontaneria.pdf", OUT / "16_duplicado_de_01.pdf")
    shutil.copy(OUT / "01_factura_fontaneria.verdad.json", OUT / "16_duplicado_de_01.verdad.json")
    index.append({"archivo": "16_duplicado_de_01.pdf", "tipo": "factura", "nota": "duplicado de 01"})
    (OUT / "INDICE.json").write_text(json.dumps({"empresa_demo": OWN, "documentos": index}, ensure_ascii=False, indent=1))
    print(f"{len(index)} documentos en {OUT}. NIF propio (ficticio): {OWN['nif']}")


if __name__ == "__main__":
    main()
