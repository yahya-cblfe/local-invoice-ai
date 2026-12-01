#!/usr/bin/env python3
"""Sample 18: a Facturae 3.2.2 e-invoice, sample 19: a Factur-X PDF (fake companies) for the demo. Idempotent.
  .venv/bin/python scripts/make_sample_facturae.py → samples/18_factura_electronica_facturae.xml (+ .verdad.json)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.facturae import build_xml  # noqa: E402
from facturalocal.nif import cif_control  # noqa: E402

d, _ = cif_control("B", "1760114")
SELLER = f"B1760114{d}"
DEMO = json.loads((ROOT / "samples" / "INDICE.json").read_text())["empresa_demo"]
OWN = DEMO["nif"] if isinstance(DEMO, dict) else DEMO
truth = {
    "es_factura": True, "tipo_documento": "factura",
    "emisor": {"nombre": "Subministraments Elèctrics Fictici, S.L.", "nif": SELLER},
    "receptor": {"nombre": DEMO.get("nombre", "Serveis Digitals Tramuntana S.L.") if isinstance(DEMO, dict) else "Serveis Digitals Tramuntana S.L.", "nif": OWN},
    "numero": "FE-2026-00318", "fecha": "2026-11-18", "base_imponible": 275.0,
    "desglose_iva": [{"tipo": 21.0, "base": 275.0, "cuota": 57.75}], "cuota_iva": 57.75,
    "recargo_equivalencia": 0.0, "retencion_irpf": None, "total": 332.75, "moneda": "EUR",
    "direccion": "gasto", "categoria": "reparaciones_mantenimiento",
    "_meta": {"layout": "facturae_xml", "mis_nifs": [OWN], "descuadre": False,
              "lineas": [{"descripcion": "Cable RZ1-K 3x2,5 mm (100 m)", "cantidad": 1, "importe": 180.0},
                         {"descripcion": "Cuadro eléctrico 12 módulos con diferencial", "cantidad": 1, "importe": 95.0}]},
}
out = ROOT / "samples" / "18_factura_electronica_facturae.xml"
out.write_bytes(build_xml(truth))
out.with_name(out.stem + ".verdad.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1))
idx = json.loads((ROOT / "samples" / "INDICE.json").read_text())
idx["documentos"] = [x for x in idx["documentos"] if x["archivo"] != out.name] + [
    {"archivo": out.name, "layout": "factura electrónica Facturae 3.2.2", "tipo": "factura",
     "emisor": truth["emisor"]["nombre"], "total": truth["total"], "descuadre": False}]
(ROOT / "samples" / "INDICE.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1))
print(out)

# Sample 19: a Factur-X PDF (visible French invoice + embedded CII XML) from a fictitious French supplier
from facturalocal.facturae import build_cii, build_facturx_pdf  # noqa: E402

t19 = {
    "es_factura": True, "tipo_documento": "factura",
    "emisor": {"nombre": "Papeterie Lumière SARL", "nif": "FR83404833048"},
    "receptor": truth["receptor"], "numero": "FA-2026-00912", "fecha": "2026-11-20", "base_imponible": 640.0,
    "desglose_iva": [{"tipo": 0.0, "base": 640.0, "cuota": 0.0}], "cuota_iva": 0.0, "recargo_equivalencia": 0.0,
    "retencion_irpf": None, "total": 640.0, "moneda": "EUR", "direccion": "gasto", "categoria": "material_oficina",
    "_meta": {"layout": "facturx_pdf", "mis_nifs": [OWN], "descuadre": False,
              "lineas": [{"descripcion": "Papier recyclé A4 80 g (40 ramettes)", "cantidad": 1, "importe": 640.0}]},
}
vis = ["PAPETERIE LUMIÈRE SARL", "12 rue des Imprimeurs, 69002 Lyon - TVA FR83404833048", "",
       "FACTURE N° FA-2026-00912", "Date : 20/11/2026", f"Client : {t19['receptor']['nombre']} (ES{OWN})", "",
       "Papier recyclé A4 80 g (40 ramettes)              640,00 €", "",
       "Total HT                                          640,00 €", "TVA 0 % - autoliquidation",
       "Total TTC                                         640,00 €"]
out19 = ROOT / "samples" / "19_factura_pdf_facturx.pdf"
out19.write_bytes(build_facturx_pdf(t19, xml=build_cii(t19), visibles=vis))
out19.with_name(out19.stem + ".verdad.json").write_text(json.dumps(t19, ensure_ascii=False, indent=1))
idx = json.loads((ROOT / "samples" / "INDICE.json").read_text())
idx["documentos"] = [x for x in idx["documentos"] if x["archivo"] != out19.name] + [
    {"archivo": out19.name, "layout": "PDF Factur-X (XML CII adjunto)", "tipo": "factura",
     "emisor": t19["emisor"]["nombre"], "total": t19["total"], "descuadre": False}]
(ROOT / "samples" / "INDICE.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1))
print(out19)
