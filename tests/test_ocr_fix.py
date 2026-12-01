"""OCR-only repairs of phone photos of thermal tickets (fake companies)."""
import datetime as dt

from facturalocal.config import Config
from facturalocal.nif import cif_control
from facturalocal.ocr_fix import amount_variants, amounts_proven, normalize_ocr_text
from facturalocal.pipeline import Pipeline

TODAY = dt.date(2026, 11, 25)


def cif(org, digits):
    d, l = cif_control(org, digits)
    return f"{org}{digits}{l if org in 'KPQRSNW' else d}"


REST = cif("B", "1766554")


def _run(text, ocr=True):
    return Pipeline(Config(modo="reglas")).process_text(text, mis_nifs=[], today=TODAY, meta={"ocr": True} if ocr else None)


def test_labels_glued_or_broken():
    t = normalize_ocr_text("FACTURASIMPLIFICADANB0458-2611-0077123\nIVA21%   11.69\nBASE IMPONIBLE55.66\n"
                           "CIFA08114555\nC1F B17633181\nIVAZ1% 1169\nTOTAL (IVAINCL) 3430\nTotal 48,40日\nNa T001-004512\n"
                           "Fecha 2026-1O-13")
    assert "FACTURA SIMPLIFICADA Nº 0458-2611-0077123" in t
    assert "IVA 21%   11.69" in t and "BASE IMPONIBLE 55.66" in t
    assert "CIF A08114555" in t and "CIF B17633181" in t
    assert "IVA21% 1169" in t  # label repaired, value untouched
    assert "(IVA INCL) 3430" in t and "48,40 €" in t
    assert "Nº T001-004512" in t and "2026-10-13" in t


def test_lost_decimal_comma_repaired_only_when_amounts_prove_it():
    text = f"""RESTAURANT CAN PROVA SL
NIF {REST}
FACTURA SIMPLIFICADA
Nº T001-004512
Fecha: 25/10/2026
2 MENU DIA 1450 29,00
TOTAL (IVA INCL) 3430
Base Imp. %IVA Cuota
31,18 10,00 3,12
"""
    d = _run(text)
    assert (d["base_imponible"], d["cuota_iva"], d["total"]) == (31.18, 3.12, 34.30)
    assert any(c["regla"] == "reparacion_ocr" and c["ok"] for c in d["validaciones"])
    # the same lost comma with amounts that do not add up: no repair, the document stays in review
    d2 = _run(text.replace("3430", "3530"))
    assert d2["total"] != 35.30 and d2["requiere_revision"]
    # a digital PDF is never re-read
    d3 = _run(text, ocr=False)
    assert d3["total"] != 34.30


def test_merged_columns_split():
    v = dict(amount_variants(["31,18 10,003.12", "1AGUA1L   2,502,50"]))
    assert v["columnas_unidas"] == ["31,18 10,00 3.12", "1AGUA1L   2,50 2,50"]


def test_amounts_proven():
    ok = {"base_imponible": 31.18, "cuota_iva": 3.12, "total": 34.3, "desglose_iva": [{"tipo": 10.0, "base": 31.18, "cuota": 3.12}]}
    assert amounts_proven(ok, [])
    assert not amounts_proven(ok | {"total": 34.5}, [])
    assert not amounts_proven(ok | {"desglose_iva": [{"tipo": 21.0, "base": 31.18, "cuota": 3.12}]}, [])
    assert not amounts_proven(ok, ["cuota_iva"])  # a derived amount proves nothing
    incl = {"base_imponible": 6.07, "cuota_iva": 1.28, "total": 7.35, "desglose_iva": [{"tipo": 21.0, "base": 6.07, "cuota": 1.28}]}
    assert amounts_proven(incl, ["base_imponible"])  # IVA-included receipt: printed cuota = total × 21/121
    assert not amounts_proven(incl | {"cuota_iva": 1.30, "base_imponible": 6.05}, ["base_imponible"])


def test_more_label_repairs():
    t = normalize_ocr_text("Ticket0003-118204\nData:13/11/202617:22\nB21% 6.20 1.30\nIOIAL   28.59\notal   48.40\n"
                           "Subotal 40.00\nBose imponible 10% 40,00\nImport totat 18,50 (IVA 10% inclas)\n"
                           "Nmerode lactura: NL26-0918822\nFactura ntm. HN-2026-00871\nactura simplificada: LCA-26-009871\n"
                           "Factura simplificada n T-0001-2026-08812\nFACTURASIMPLIFICADANII0458-2611-0077123")
    for want in ("Ticket 0003-118204", "13/11/2026 17:22", "B 21% 6.20", "TOTAL   28.59", "Total   48.40", "Subtotal 40.00",
                 "Base imponible 10% 40,00", "Import total 18,50 (IVA 10% incl)", "Numero de factura: NL26",
                 "Factura núm. HN-2026", "Factura simplificada: LCA", "simplificada Nº T-0001",
                 "SIMPLIFICADA Nº 0458-2611"):
        assert want in t, want
    assert normalize_ocr_text("Base imponible 1") == "Base imponible 1"


def test_cif_lead_letter_read_as_digit():
    from facturalocal import nif as N
    assert N.find_all("CIF 817633181") == [("B17633181", 4, True)]
    assert N.find_all("NIF: 617990318")[0][0] == "B17990318"
    assert N.find_all("Tel 617990318") == []  # no tax-id label: never repaired
    assert N.find_all("NIF 405512886") == [("40551288B", 4, True)]  # DNI control letter B read as 6


def test_iva_included_pairing_needs_the_arithmetic():
    text = f"""APARCAMENT PROVA SA
CIF {REST}
Factura simplificada T-17-2611-004512
Entrada 17/11/2026 09:12
IMPORTE 3.20 EUR
(IVA21% incluido 0,56)
"""
    d = _run(text)
    assert (d["total"], d["cuota_iva"], d["base_imponible"]) == (3.20, 0.56, 2.64)
    d2 = _run(text.replace("0,56", "0,66"))
    assert d2["total"] != 3.20 or d2["cuota_iva"] != 0.66 or d2["requiere_revision"]


def test_euro_sign_read_as_digit_only_when_proven():
    v = dict(amount_variants(["TOTAL APAGAR   88.628", "Total 480n"]))
    assert v["simbolo_euro_leido_como_cifra"] == ["TOTAL APAGAR   88.62 €", "Total 480 €"]
    assert v["decimales_perdidos"][1] == "Total 4,80 €"


def test_future_year_8_for_6():
    from facturalocal.ocr_fix import fix_ocr_year
    assert fix_ocr_year("2028-10-25", TODAY) == "2026-10-25"
    assert fix_ocr_year("2026-10-25", TODAY) is None  # not in the future
    assert fix_ocr_year("2027-01-02", TODAY) is None  # no 8 to blame


def test_number_never_an_iso_date():
    d = _run(f"HOSTING PROVA SL\nNIF {REST}\nFactura n HN\nFecha factura 2026.10.07\nSubtotal 100,00\nIVA 21% 21,00\nTotal 121,00\n")
    assert d["numero"] != "2026.10.07"


def test_ocr_rejection_with_invoice_evidence_is_reviewed():
    p = Pipeline(Config(modo="reglas"))
    text = f"PESTAUPANTEL PORT SL\nNIF {REST}\nFactutasimpthcada P26-118833\n4MenEdelda   40.00\nBase imponible 10%   40.00\n" \
           "IVA 10%   4.00\nTOTAL   44.00\nPropina   5.00\nTotalcobradocon tarjeta   49.00\n"
    d = p.process_text(text, mis_nifs=[], today=TODAY, meta={"ocr": True})
    assert d["es_factura"] or d["requiere_revision"]


def test_dual_reading_prefers_the_confident_invoice_reading():
    p = Pipeline(Config(modo="reglas"))
    good = f"""GESTIONA PROVA SL
CIF {REST}
Factura: GC-2026-118734
Fecha de factura: 01/11/2026
Importe neto 29,00
IVA (21%) 6,09
Total 35,09
"""
    d = p.process_dual("A\nrn |\n", good, mis_nifs=[], today=TODAY, meta={"ocr": True})
    assert d["es_factura"] and d["total"] == 35.09 and d["requiere_revision"]


def test_table_row_code_tva_and_simplificada():
    t = normalize_ocr_text("610% 8.14 0.81\nTVA21%incluido1.28\nFACTURASIMPL/FICADA NE1760001-26-0019934")
    assert "X 10% 8.14 0.81" in t and "IVA 21%incluido 1.28" in t and "SIMPLIFICADA Nº 1760001-26-0019934" in t
    assert normalize_ocr_text("21% 9,34 1,96") == "21% 9,34 1,96"


def test_disagreeing_readings_complete_each_other():
    p = Pipeline(Config(modo="reglas"))
    a = f"""BRICOLATGE PROVA SA
NIF {REST}
N TICKET: 2611 034-118-9921
TOTAL 50,00
IVA BASE CUOTA
21% 41,32 8,68
"""
    b = f"""BRICOLATGE PROVA SA
NIF {REST}
N.TICKET: 2611-034-118-9921
20/11/2026 18:02
TOTAL 50,00
IVA BASE CUOTA
21% 41.32 8.68
"""
    d = p.process_dual(a.replace("N TICKET: 2611 034-118-9921", "N.TICKET: 2611"), b, mis_nifs=[], today=TODAY,
                       meta={"ocr": True})
    assert d["numero"] == "2611-034-118-9921" and d["fecha"] == "2026-11-20"
    assert d["requiere_revision"] and "ocr_discrepante" in d["motivos_revision"]


def test_number_and_date_glue():
    t = normalize_ocr_text("Ticket0003·11820423/11/2026 12:41\n21/10 2026 18:04\nNtm tiquet 017-26-1188")
    assert "Ticket 0003-118204 23/11/2026 12:41" in t and "21/10/2026 18:04" in t and "Núm. tiquet 017-26-1188" in t


def test_ticket_number_labels():
    d = _run(f"TAXI PROVA\nNIF {REST}\nNúm. tiquet 017-26-1188\nData: 05/11/2026\nIMPORT: 18,70 (IVA 10% incl)\n", ocr=False)
    assert d["numero"] == "017-26-1188"
    d = _run(f"SUPER PROVA SA\nNIF {REST}\nFRA SIMPLIFICADA 0412-000883271\n21/10/2026\nTOTAL 12,10\nIVA 21% 2,10\n", ocr=False)
    assert d["numero"] == "0412-000883271"


def test_second_reading_that_read_nothing_usable_is_not_a_disagreement():
    p = Pipeline(Config(modo="reglas"))
    good = f"""GASOLINERA PROVA SL
CIF {REST}
TICKET:0034567
FECHA 12-10-26
BASE IMPONIBLE 55,66
IVA 21% 11,69
TOTAL 67,35
FACTURA SIMPLIFICADA
"""
    broken = good.replace(f"CIF {REST}", "C1F 8" + REST[1:-1] + "0").replace("IVA 21% 11,69", "IVA 21% 1189")
    d = p.process_dual(good, broken, mis_nifs=[], today=TODAY, meta={"ocr": True})
    assert not d["requiere_revision"] and d["segunda_lectura_ocr"] == "incompleta" and d["total"] == 67.35
    # a different plausible value in the second reading keeps the document in review
    other = good.replace("TICKET:0034567", "TICKET:0034561")
    d2 = p.process_dual(good, other, mis_nifs=[], today=TODAY, meta={"ocr": True})
    assert d2["requiere_revision"] and "ocr_discrepante" in d2["motivos_revision"]
