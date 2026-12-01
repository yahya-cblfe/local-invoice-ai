#!/usr/bin/env python3
"""Structured e-invoices: every synthetic invoice of test/holdout/holdout2 (manipulated ones excluded: an e-invoice
total is computed by the issuer's software) is written as Facturae 3.2.2 XML, as UBL 2.1 (Invoice / CreditNote) and as UN/CEFACT CII (also embedded in a
Factur-X-style PDF, one invoice in five); recargo de equivalencia is skipped outside Facturae and IRPF outside
Facturae/UBL (no standard field), ingested and extracted.
Values come straight from the XML (as in the product); classification and validators run on top.
Round-trip test: the XML comes from our own builders, not from third-party software.
  .venv/bin/python scripts/eval_facturae.py → eval/facturae.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.facturae import build_cii, build_facturx_pdf, build_ubl, build_xml  # noqa: E402
from facturalocal.ingest import ingest_bytes  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

KEYS = ["numero", "fecha", "base_imponible", "cuota_iva", "total", "recargo_equivalencia"]


def exact(d: dict, t: dict) -> bool:
    return (d["es_factura"] and all(d.get(k) == t.get(k) for k in KEYS)
            and d["emisor"]["nif"] == t["emisor"]["nif"] and d["emisor"]["nombre"] == t["emisor"]["nombre"]
            and d["receptor"]["nif"] == t["receptor"]["nif"]
            and (d.get("retencion_irpf") or {}).get("importe") == (t.get("retencion_irpf") or {}).get("importe")
            and d["direccion"] == t["direccion"])


def main():
    p = Pipeline(Config(modo="reglas"))
    rows = [r for s in ("test", "holdout", "holdout2") for r in read_jsonl(ROOT / "data" / f"{s}.jsonl")
            if r["truth"].get("es_factura") and not r["truth"]["_meta"].get("descuadre")]
    res = {}
    for fmt, build in (("facturae", build_xml), ("ubl", build_ubl), ("cii", build_cii), ("facturx_pdf", build_facturx_pdf)):
        n = ok = rev = 0
        fails = []
        for i, r in enumerate(rows):
            t = r["truth"]
            if fmt != "facturae" and t.get("recargo_equivalencia"):
                continue
            if fmt in ("cii", "facturx_pdf") and t.get("retencion_irpf"):  # EN 16931 has no IRPF field
                continue
            if fmt == "facturx_pdf" and i % 5:  # PDFs are slower to build: one in five
                continue
            ing = ingest_bytes(build(t), "f.pdf" if fmt == "facturx_pdf" else "f.xml")
            d = p.process_text(ing.text, mis_nifs=t["_meta"]["mis_nifs"], estructurado=ing.estructurado[0])
            n += 1
            good = exact(d, t) and not ing.revisar
            ok += good
            rev += d["requiere_revision"] or bool(ing.revisar)
            if not good:
                fails.append(r["id"])
        res[fmt] = {"facturas": n, "todos_los_campos": round(ok / n, 4), "revision": round(rev / n, 4), "fallos": fails[:20]}
    (ROOT / "eval" / "facturae.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
