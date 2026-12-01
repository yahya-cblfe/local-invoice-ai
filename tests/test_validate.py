from facturalocal import validate as V


def doc(**kw):
    d = {"es_factura": True, "tipo_documento": "factura", "base_imponible": 100.0, "cuota_iva": 21.0, "total": 121.0,
         "recargo_equivalencia": 0.0, "retencion_irpf": None, "desglose_iva": [{"tipo": 21.0, "base": 100.0, "cuota": 21.0}],
         "emisor": {"nif": "12345678Z"}, "receptor": {"nif": None}, "fecha": "2026-03-01", "numero": "1"}
    d.update(kw)
    return d


def test_total_ok():
    assert V.check_total(doc())["ok"] is True


def test_total_rounding_tolerance():
    assert V.check_total(doc(total=121.01))["ok"] is True
    assert V.check_total(doc(total=121.02))["ok"] is True


def test_total_mismatch_flagged():
    r = V.check_total(doc(total=122.0))
    assert r["ok"] is False and r["diferencia"] == 1.0


def test_irpf_and_recargo():
    d = doc(base_imponible=1000.0, cuota_iva=210.0, recargo_equivalencia=52.0,
            retencion_irpf={"tipo": 15.0, "importe": 150.0}, total=1112.0,
            desglose_iva=[{"tipo": 21.0, "base": 1000.0, "cuota": 210.0}])
    assert V.check_total(d)["ok"] is True
    assert V.check_total(dict(d, total=1262.0))["ok"] is False  # IRPF ignored → mismatch


def test_multi_rate_rows():
    d = doc(base_imponible=300.0, cuota_iva=35.0, total=335.0, desglose_iva=[
        {"tipo": 21.0, "base": 100.0, "cuota": 21.0}, {"tipo": 10.0, "base": 100.0, "cuota": 10.0},
        {"tipo": 4.0, "base": 100.0, "cuota": 4.0}])
    checks = V.validate(d)
    assert all(c["ok"] for c in checks if c["regla"] in ("cuadre_total", "cuota_por_tipo", "suma_bases"))
    bad = dict(d, desglose_iva=[{"tipo": 21.0, "base": 100.0, "cuota": 12.0}])
    assert any(c["regla"] == "cuota_por_tipo" and c["ok"] is False for c in V.validate(bad))


def test_credit_note_negative_amounts():
    d = doc(tipo_documento="rectificativa", base_imponible=-100.0, cuota_iva=-21.0, total=-121.0,
            desglose_iva=[{"tipo": 21.0, "base": -100.0, "cuota": -21.0}])
    assert all(c["ok"] for c in V.validate(d) if c["regla"] in ("cuadre_total", "signo", "cuota_por_tipo"))
    assert any(c["regla"] == "signo" and not c["ok"] for c in V.validate(dict(d, tipo_documento="factura")))


def test_missing_amounts_not_ok_none():
    assert V.check_total(doc(total=None))["ok"] is None


def test_nif_and_date_checks():
    import datetime as dt
    checks = V.validate(doc(emisor={"nif": "12345678A"}, fecha="2030-01-01"), today=dt.date(2026, 11, 25))
    assert any(c["regla"] == "nif_emisor" and not c["ok"] for c in checks)
    assert any(c["regla"] == "fecha" and not c["ok"] for c in checks)
    assert V.tolerance(1) == 0.02 and V.tolerance(3) == 0.04


def test_resumen_top_suppliers():
    from facturalocal.resumen import resumen

    def doc(nif, total, d="gasto"):
        return {"estado": "ok", "final": {"es_factura": True, "direccion": d, "emisor": {"nif": nif, "nombre": nif},
                                          "receptor": {"nif": "C", "nombre": "C"}, "base_imponible": total / 1.21,
                                          "cuota_iva": total - total / 1.21, "total": total, "desglose_iva": []}}
    r = resumen([doc("A", 100), doc("B", 50), doc("A", 21), doc("X", 10, "ingreso")])
    assert [(p["nif"], p["facturas"], p["total"]) for p in r["proveedores"]] == [("A", 2, 121.0), ("B", 1, 50.0)]
    assert r["clientes"][0]["nif"] == "C"
