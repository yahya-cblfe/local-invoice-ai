"""Libro registro export: one row per IVA rate, recargo spread, invoice-level amounts once."""
from facturalocal.export import libro_rows, to_libro_csv


def _doc(**kw):
    f = {"es_factura": True, "tipo_documento": "factura", "direccion": "gasto", "fecha": "2026-05-04", "numero": "A-7",
         "emisor": {"nombre": "Distribuciones Ficticias SL", "nif": "B66123459"}, "receptor": {"nombre": "Yo", "nif": "12345678Z"},
         "desglose_iva": [{"tipo": 21.0, "base": 100.0, "cuota": 21.0}, {"tipo": 10.0, "base": 50.0, "cuota": 5.0}],
         "base_imponible": 150.0, "cuota_iva": 26.0, "recargo_equivalencia": 5.9, "retencion_irpf": None, "total": 181.9,
         "categoria": "compras_mercaderia", "cuenta_pgc_sugerida": "600"}
    f.update(kw)
    return {"id": 3, "estado": "ok", "final": f}


def test_libro_rows_per_rate_with_recargo():
    rows = libro_rows(_doc())
    assert len(rows) == 2
    assert rows[0]["periodo"] == "2T" and rows[0]["ejercicio"] == "2026"
    assert (rows[0]["tipo_iva"], rows[0]["base_imponible"], rows[0]["cuota_iva"]) == ("21", "100,00", "21,00")
    assert (rows[0]["tipo_recargo"], rows[0]["cuota_recargo"]) == ("5,2", "5,20")
    assert (rows[1]["tipo_recargo"], rows[1]["cuota_recargo"]) == ("1,4", "0,70")
    assert rows[0]["total_factura"] == "181,90" and rows[1]["total_factura"] == ""


def test_libro_irpf_once_and_eu_vat_country():
    d = _doc(desglose_iva=[{"tipo": 21.0, "base": 1000.0, "cuota": 210.0}], recargo_equivalencia=0.0,
             retencion_irpf={"tipo": 15.0, "importe": 150.0}, total=1060.0,
             emisor={"nombre": "Studio Fictif SARL", "nif": "FR12345678901"})
    (r,) = libro_rows(d, decimal_comma=False)
    assert r["retencion_irpf"] == "150.00" and r["nif_pais"] == "FR" and r["cuota_recargo"] == ""


def test_libro_split_by_direction():
    docs = [_doc(), _doc(direccion="ingreso", fecha="2026-01-02")]
    rec = to_libro_csv(docs, "recibidas").lstrip("﻿").splitlines()
    exp = to_libro_csv(docs, "expedidas").lstrip("﻿").splitlines()
    assert len(rec) == 3 and len(exp) == 3
    assert exp[1].startswith("2026;1T;2026-01-02;A-7;completa;ES;12345678Z;Yo;")


def test_template_export_libro_and_fixed_values():
    import json
    from pathlib import Path

    import pytest

    from facturalocal.export import PlantillaError, to_template

    root = Path(__file__).resolve().parent.parent
    tpl = json.loads((root / "export" / "plantillas" / "recibidas_generica.json").read_text())
    out = to_template([_doc(), _doc(direccion="ingreso")], tpl).lstrip("﻿").splitlines()
    assert out[0].startswith("Fecha;Serie/Número;NIF proveedor") and out[0].endswith("Cuenta proveedor")
    assert len(out) == 3  # 2 IVA rows of the expense; the income is not in this book
    assert out[1].startswith("04/05/2026;A-7;B66123459;") and out[1].endswith(";600;400")
    simple = json.loads((root / "export" / "plantillas" / "excel_simple.json").read_text())
    assert len(to_template([_doc()], simple).splitlines()) == 2
    with pytest.raises(PlantillaError):
        to_template([_doc()], {"columnas": [{"campo": "no_existe"}]})
