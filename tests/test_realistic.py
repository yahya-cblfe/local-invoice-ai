"""Hand-written invoices in formats the generator does not produce (fake companies)."""
import datetime as dt

import pytest

from facturalocal.config import Config
from facturalocal.nif import DNI_LETTERS, cif_control
from facturalocal.pipeline import Pipeline

TODAY = dt.date(2026, 11, 25)


def cif(org, digits):
    d, l = cif_control(org, digits)
    return f"{org}{digits}{l if org in 'KPQRSNW' else d}"


def dni(n):
    return f"{n:08d}{DNI_LETTERS[n % 23]}"


OWN = cif("B", "1734567")
TELCO = cif("A", "0811223")
REST = cif("B", "1766554")
FREE = dni(41234567)

CASES = [
    (  # telco bill, totals before the breakdown, dotted date
        f"""                                                    FACTURA
   Fibra Nord Comunicaciones, S.A.U.                  Nº Factura: FN-26-0001234567
   CIF {TELCO[0]}-{TELCO[1:]}                                      Fecha Factura: 01.10.2026
   Apartado de Correos 100, 08080 Barcelona           Periodo: 01.09.2026 - 30.09.2026

   Titular: Serveis Digitals Tramuntana, S.L.         NIF: {OWN}

   Resumen
   Cuotas y servicios                                          40,00 €
   Importe total factura                                       48,40 €

   Base imponible (21%)                    40,00 €
   IVA 21%                                  8,40 €
   Se cargará en su cuenta el 05.10.2026
""",
        dict(emisor_nif=TELCO, numero="FN-26-0001234567", fecha="2026-10-01", base=40.0, iva=8.4, total=48.4,
             categoria="telefonia_internet")),
    (  # restaurant ticket in Catalan, OCR-like spacing
        f"""RESTAURANT CAN PEP
C.I.F. {REST[0]}-{REST[1:]}
C/ Major 5 - 17600 FIGUERES
Fra. Simplificada: 2026/001234
Data: 12/10/2026 14:35
2 MENU DIA        13,50   27,00
1 CAFE             1,40    1,40
TOTAL EUROS               28,40
BASE IMP. 10%  25,82   IVA  2,58
GRACIES PER LA SEVA VISITA
""",
        dict(emisor_nif=REST, numero="2026/001234", fecha="2026-10-12", base=25.82, iva=2.58, total=28.4,
             categoria="viajes_dietas", tipo="factura_simplificada")),
    (  # freelance designer, IRPF, amounts with € prefix
        f"""Marta Soler Vidal
Diseño gráfico y web
NIF: {FREE}
marta@example.invalid

Factura n.º 2026-017
Fecha: 3 de noviembre de 2026

Cliente: Serveis Digitals Tramuntana S.L. — CIF {OWN}

Concepto                                   Importe
Diseño de banners campaña otoño          €600,00

Base imponible                           €600,00
IVA (21 %)                               €126,00
IRPF (-15 %)                             -€90,00
Total                                    €636,00
""",
        dict(emisor_nif=FREE, numero="2026-017", fecha="2026-11-03", base=600.0, iva=126.0, total=636.0,
             irpf=90.0)),
]


@pytest.mark.parametrize("text,exp", CASES)
def test_realistic(text, exp):
    d = Pipeline(Config(modo="reglas")).process_text(text, mis_nifs=[OWN], today=TODAY)
    assert d["es_factura"], d["tipo_documento"]
    got = dict(emisor_nif=d["emisor"]["nif"], numero=d["numero"], fecha=d["fecha"], base=d["base_imponible"],
               iva=d["cuota_iva"], total=d["total"])
    for k in ("emisor_nif", "numero", "fecha", "base", "iva", "total"):
        assert got[k] == exp[k], (k, got, d["validaciones"])
    if "irpf" in exp:
        assert d["retencion_irpf"]["importe"] == exp["irpf"]
    if "categoria" in exp:
        assert d["categoria"] == exp["categoria"]
    if "tipo" in exp:
        assert d["tipo_documento"] == exp["tipo"]
    assert d["direccion"] == "gasto"
    assert not any(v["ok"] is False for v in d["validaciones"]), d["validaciones"]


def test_gestoria_with_suplidos():
    g = cif("B", "1755443")
    text = f"""GESTORIA EMPORDÀ ASSESSORS S.L.
CIF: {g}
Factura nº G-2026/311          Fecha: 05/11/2026
Cliente: Serveis Digitals Tramuntana S.L.   CIF: {OWN}

Honorarios gestión fiscal octubre                    120,00
Suplidos (tasas registro pagadas por cuenta del cliente)   45,60

Base imponible:                                      120,00
IVA 21%:                                              25,20
Total suplidos:                                       45,60
TOTAL FACTURA:                                       190,80 €
"""
    d = Pipeline(Config(modo="reglas")).process_text(text, mis_nifs=[OWN], today=TODAY)
    assert (d["base_imponible"], d["cuota_iva"], d["suplidos"], d["total"]) == (120.0, 25.2, 45.6, 190.8)
    assert not d["requiere_revision"], d["validaciones"]
    assert d["categoria"] == "servicios_profesionales"


def test_eu_supplier_reverse_charge():
    text = f"""Cloudnest Software Ltd.
1 Harbour Square, Dublin 2, Ireland
VAT: IE 6388047V

INVOICE / FACTURA
Invoice no.: INV-2026-10-4471
Date: 2026-10-31

Bill to: Serveis Digitals Tramuntana S.L.
VAT: ES{OWN}

Team plan (10 seats), October 2026                 290,00 €

Subtotal                                           290,00 €
VAT 0% (reverse charge / inversión del sujeto pasivo)  0,00 €
Total                                              290,00 €
"""
    d = Pipeline(Config(modo="reglas")).process_text(text, mis_nifs=[OWN], today=TODAY)
    assert d["emisor"]["nif"] == "IE6388047V" and d["receptor"]["nif"] == OWN
    assert (d["numero"], d["fecha"], d["base_imponible"], d["cuota_iva"], d["total"]) == ("INV-2026-10-4471", "2026-10-31", 290.0, 0.0, 290.0)
    assert d["direccion"] == "gasto" and d["categoria"] == "software_suscripciones"
    assert not d["requiere_revision"], d["validaciones"]


def test_realistic_eval_set_floor():
    """eval/realistas.jsonl: 14 hand-written documents in real-world styles (blind score was 50 %)."""
    import json
    from pathlib import Path

    from facturalocal.evaluate import evaluate

    for name in ("realistas", "realistas2", "realistas3"):  # blind: 50 %, 60 %, 50 % (eval/*-ciego-reglas.json)
        rows = [json.loads(x) for x in (Path(__file__).resolve().parent.parent / "eval" / f"{name}.jsonl").read_text().splitlines()]
        r = evaluate(Pipeline(Config(modo="reglas")), rows, today=TODAY)
        assert r["deteccion"]["accuracy"] == 1.0
        assert r["campos"]["_todos_clave"] >= 0.9
        assert r["revision"]["errores_sin_revision"] == 0.0


def test_realistas4_rules_regressions():
    """Set 4 (written blind) after the generic fixes: two-column header, IVA-included cuota line,
    'Factura simplificada T-…', OCR date '2O/11/2O26', 'IMPORTE 3,20 EUR', 'Badalona' ≠ 'lona'."""
    import json
    from pathlib import Path

    from facturalocal.extract_rules import RulesExtractor

    root = Path(__file__).resolve().parent.parent
    rows = {json.loads(x)["id"]: json.loads(x) for f in ("realistas4", "realistas5", "realistas6", "realistas7", "realistas8", "realistas9", "realistas10", "realistas11", "realistas12", "realistas13")
            for x in (root / "eval" / f"{f}.jsonl").read_text().splitlines()}
    p = Pipeline(Config(modo="reglas"))
    for rid, r in rows.items():
        t = r["truth"]
        res = p.process_text(r["text"], mis_nifs=t["_meta"]["mis_nifs"])
        assert res["es_factura"] == t["es_factura"], rid
        if not t["es_factura"]:
            continue
        for k in ("numero", "fecha", "base_imponible", "cuota_iva", "total"):
            assert res[k] == t[k], (rid, k, res[k], t[k])
        assert res["emisor"]["nif"] == t["emisor"]["nif"], rid
    two_col = rows["real4-01-dos_columnas"]
    out = RulesExtractor().extract(two_col["text"], two_col["truth"]["_meta"]["mis_nifs"])
    assert out["emisor"]["nombre"] == "Laia Vidal Ferrer"
    assert p.process_text(rows["real4-10-euro_prefijo"]["text"])["categoria"] == "equipos_informaticos"


def test_english_thousands_comma_amounts():
    from facturalocal.parse import find_amounts

    assert find_amounts("Subtotal   1,240.00") == [1240.0]
    assert find_amounts("TOTAL DUE (EUR)   12,500.40") == [12500.4]
    assert find_amounts("Total 1.240,00 €") == [1240.0]
    assert find_amounts("IVA 21,00") == [21.0]


def test_ocr_invoice_number_o_for_zero_and_doubtful_codes():
    from facturalocal.extract_rules import fix_ocr_numero, numero_ocr_dudoso

    assert fix_ocr_numero("TOO1-004512") == "T001-004512"
    assert fix_ocr_numero("FAC-2O26-0O12") == "FAC-2026-0012"
    assert fix_ocr_numero("ESGKO1AB2026") == "ESGKO1AB2026"  # mixed code: not guessed
    assert fix_ocr_numero("FOTO-12") == "FOTO-12"
    assert numero_ocr_dudoso("ESGKO1AB2026")
    assert numero_ocr_dudoso("1") and numero_ocr_dudoso("FEP-26-0.77")
    assert not numero_ocr_dudoso("FEP-26-077") and not numero_ocr_dudoso("2026.118")
    assert not numero_ocr_dudoso("FAC25-01277") and not numero_ocr_dudoso("2026-A-0187") and not numero_ocr_dudoso(None)
    text = """Mercat Online Oficina, S.L.  NIF B86402175
Número de factura: ESGKO1AB2026
Fecha de factura: 10/11/2026
Total sin IVA 45,45 €
IVA 21 % 9,54 €
Total 54,99 €"""
    p = Pipeline(Config(modo="reglas"))
    assert "baja_confianza:numero" in p.process_text(text, today=TODAY, meta={"ocr": True})["motivos_revision"]
    assert "baja_confianza:numero" not in p.process_text(text, today=TODAY)["motivos_revision"]


def test_ocr_layout_quirks():
    from facturalocal.extract_rules import RulesExtractor

    own = "B17563420"
    r = RulesExtractor()
    # blank lines between a pipe table header and its values; "Nº" read as "N0"
    o = r.extract("ENGINYERIA X, S.L. | CIF B17473851\nFACTURA N0 26-0277 | FECHA 16/11/2026\n\n"
                  "BASE IMPONIBLE | IVA 21% | TOTAL\n\n1.234,56 | 259,26 | 1.493,82\n", [own])
    assert (o["numero"], o["base_imponible"], o["cuota_iva"], o["total"]) == ("26-0277", 1234.56, 259.26, 1493.82)
    # "%IVA" read as "*IVA" in a summary table with recargo
    o = r.extract("DISTRIBUCIONES X, S.A.\nC.I.F.: A17204587 Nº Fra.: G-118204\nFecha: 20/10/2026\n"
                  "B.IMPONIBLE *IVA CUOTA IVA %R.E. CUOTA R.E.\n200,00 21,00 42,00 5,20 10,40\n"
                  "TOTAL FACTURA: 252,40\n", [own])
    assert (o["base_imponible"], o["cuota_iva"], o["recargo_equivalencia"], o["total"]) == (200.0, 42.0, 10.4, 252.4)
    # English amounts with the decimal point read as ':'
    o = r.extract("INVOICE\nInvoice No.: LP-1\nSubtotal 1,240.00\nVAT (21%) 260.40\nTOTAL DUE (EUR) 1,500:40\n", [own])
    assert o["total"] == 1500.4


def test_review_fixes_detection_tables_numbers_vat():
    from facturalocal.classify import detect
    from facturalocal.extract_rules import RulesExtractor
    from facturalocal.nif import find_all

    # a till ticket that prints a card-payment slip is still an invoice; a covering e-mail with an inline invoice too
    assert detect("FACTURA SIMPLIFICADA T-2026-0451\nBAR CENTRAL SL NIF B17345674\nTOTAL 24,00\nIVA 10% incluido\n"
                  "JUSTIFICANTE DE PAGO - TARJETA")[0] != "no_factura"
    assert detect("FACTURA 2026-11\nLe adjuntamos la factura del mes.\nBase 100,00\nIVA 21% 21,00\nTotal 121,00")[0] != "no_factura"
    # 'Base imponible / IVA' where the IVA column holds the rate: never read 21 as the cuota
    o = RulesExtractor().extract("EMPRESA X SL\nNIF B17345674\nFactura 1\nFecha 01/11/2026\n"
                                 "Base imponible     IVA\n200,00             21%\nTOTAL 242,00\n", [])
    assert o["cuota_iva"] != 21.0
    # O→0 in invoice numbers only for OCR text
    text = "EMPRESA X SL\nNIF B17345674\nFactura Nº: PO1234\nFecha 01/11/2026\nBase imponible 100,00\nIVA 21% 21,00\nTotal 121,00\n"
    p = Pipeline(Config(modo="reglas"))
    assert p.process_text(text, today=TODAY)["numero"] == "PO1234"
    assert p.process_text(text.replace("PO1234", "TOO1-004512"), today=TODAY, meta={"ocr": True})["numero"] == "T001-004512"
    # a foreign VAT id must follow a real label word, not 'privat'
    assert not [v for v, _, _ in find_all("servei privat de neteja, ref FR40303265045") if v.startswith("FR")]
    assert [v for v, _, _ in find_all("N° TVA intracommunautaire : FR40303265045") if v.startswith("FR")]


def test_rejected_document_with_invoice_structure_goes_to_review():
    p = Pipeline(Config(modo="reglas"))
    nif = cif("B", "1734567")
    text = (f"PRESUPUESTO\nEMPRESA X SL  NIF {nif}\nNº: P-2026-14\nFecha 01/11/2026\n"
            "Base imponible 100,00\nIVA 21% 21,00\nTotal 121,00\n")
    d = p.process_text(text, today=TODAY)
    assert d["es_factura"] is False
    assert "parece_factura" in d["motivos_revision"] and d["requiere_revision"]
    plain = p.process_text("Acta de la reunión del 3 de noviembre.\nAsistentes: 4.\n", today=TODAY)
    assert "parece_factura" not in plain["motivos_revision"]


def test_second_review_scenarios():
    from facturalocal.classify import detect
    from facturalocal.extract_rules import RulesExtractor

    nif = cif("B", "1734567")
    head = f"EMPRESA X SL\nNIF {nif}\nFactura Nº: F-1\n"
    r = RulesExtractor()
    # exempt amount + 'Total a pagar': the payment-line swap must not pick the taxed-only 'Total'
    o = r.extract(head + "Fecha 01/11/2026\nBase imponible 1.000,00\nIVA 21% 210,00\nExento art. 20 50,00\n"
                  "Total 1.210,00\nTotal a pagar 1.260,00\n", [])
    assert o["total"] == 1260.0
    # 'emitida por …' is not a date label
    o = r.extract(head + "Factura emitida por cuenta de terceros. Vencimiento 30/12/2026\nFecha 01/11/2026\n"
                  "Base imponible 100,00\nIVA 21% 21,00\nTotal 121,00\n", [])
    assert o["fecha"] == "2026-11-01"
    # 'Base … IVA incluido …' on one line: the second number is not the cuota
    o = r.extract(head + "Fecha 01/11/2026\nBase imponible 1.000,00   IVA incluido 1.210,00\n", [])
    assert o["cuota_iva"] != 1210.0
    # a quote without a printed total is not 'parece_factura'
    p = Pipeline(Config(modo="reglas"))
    d = p.process_text(f"PRESUPUESTO\nEMPRESA X SL  NIF {nif}\nNº: P-2026-14\nFecha 01/11/2026\n"
                       "Base imponible 100,00\nIVA 21% 21,00\n", today=TODAY)
    assert d["es_factura"] is False and "parece_factura" not in d["motivos_revision"]
    # a gestoría invoice whose concept mentions the withholding certificate is still an invoice
    assert detect(f"GESTORIA X SL\nNIF {nif}\nFACTURA 2026/77\nFecha 01/11/2026\n"
                  "Presentación modelo 190 y certificado de retenciones 2026     120,00\n"
                  "Base imponible 120,00\nIVA 21% 25,20\nTotal 145,20\n")[0] == "factura"


def test_ocr_number_quote_irish_vat_and_minus_space():
    from facturalocal.extract_rules import RulesExtractor
    from facturalocal.nif import find_all

    nif = cif("B", "1734567")
    o = RulesExtractor().extract(f"TELECOM X, S.A. NIF {nif}\nFactura n” TN-2611-554120 Fecha de emisión 05/11/2026\n"
                                 "Base imponible: 51,86 IVA 21%:-10,89\nTotal 62,75\n", [])
    assert o["numero"] == "TN-2611-554120" and o["cuota_iva"] == 10.89
    assert "IE9876543W" in [v for v, _, _ in find_all("VAT number: '1E9876543W")]


def test_ocr_two_char_numero_mark_and_re_label():
    from facturalocal.extract_rules import RulesExtractor

    r = RulesExtractor()
    assert r.extract("MINUTA DE HONORARIOS /-FACTURA n*% 2026-041\nFecha: 10/11/2026\nTotal 786,00\n", [])["numero"] == "2026-041"
    o = r.extract("X SA NIF A17144205\nFACTURA: MT/1\nBase imponible 490,00\nIVA 21% 102, 90\nRE. 5,2% 25,48\nTOTAL 618,38\n", [])
    assert (o["recargo_equivalencia"], o["cuota_iva"], o["total"]) == (25.48, 102.9, 618.38)


def test_third_review_scenarios():
    from facturalocal.classify import category
    from facturalocal.extract_rules import RulesExtractor

    nif = cif("B", "1734567")
    r = RulesExtractor()
    head = f"EMPRESA X SL\nNIF {nif}\nFactura Nº: F-1\nFecha 01/11/2026\n"
    o = r.extract(head + "Base imponible 100,00\nExento art. 20 20,00\nIVA 21%:-21,00\nTotal 141,00\n", [])
    assert (o["base_imponible"], o["cuota_iva"], o["total"]) == (120.0, 21.0, 141.0)
    o = r.extract(head + "Base imponible 500,00\nIVA 21% 105,00\nRE. 0,62% 3,10\nTotal 608,10\n", [])
    assert o["recargo_equivalencia"] == 3.1
    o = r.extract(head + "Base imponible 100,00\nRecargo s/ combustible 4,50\nIVA 21% 21,95\nTotal 126,45\n", [])
    assert not o["recargo_equivalencia"]
    assert category("Arquitectura X SLP\nInspección técnica de edificios (ITE) 300,00\n",
                    "Arquitectura X SLP")[0] != "combustible_vehiculo"
    o = r.extract(f"EMPRESA X SL\nNIF {nif}\nConcepto: \"Instalación\" mantenimiento anual\nTotal 121,00\n", [])
    assert o["numero"] is None


def test_set12_non_iva_charges():
    """Set 12 (written blind): municipal fees on a water bill outside the base; insurance levies (Consorcio, CLEA) are
    not recargo de equivalencia; 'IVA incluido (21 %) 1,95' on a toll ticket is the cuota; 'Tiquet-factura simplificada
    T-…' number; the Social Security contribution receipt is not an invoice."""
    from facturalocal.extract_rules import RulesExtractor
    x = RulesExtractor()
    agua = ("AIGUES FICTICIES, S.A.\nFACTURA Núm. 2026-1\nData factura: 18/11/2026\nConsum d'aigua 18 m3   36,70\n"
            "  IVA 10 %   3,67\nTaxa de clavegueram (Ajuntament)   9,80\nTasa de basuras municipal   12,50\nTOTAL FACTURA   62,67 €\n")
    o = x.extract(agua)
    assert (o["base_imponible"], o["cuota_iva"], o["total"], o["suplidos"]) == (36.7, 3.67, 62.67, 22.3)
    seguro = ("RECIBO DE PRIMA Nº 26-1\nFecha de emisión: 20/11/2026\nPrima neta   285,00\n"
              "Recargo Consorcio de Compensación de Seguros   0,43\nImpuesto sobre Primas de Seguros (8 %)   22,80\n"
              "Recargo CLEA (0,15 %)   0,43\nTOTAL RECIBO   308,66 €\nOperación exenta de IVA\n")
    assert x.extract(seguro)["recargo_equivalencia"] == 0.0
    peaje = "AUTOPISTAS, S.A.\nFACTURA SIMPLIFICADA Nº 0458-2611\n20/11/2026\nIMPORTE        11,25 €\nIVA incluido (21 %)   1,95 €\n"
    o = x.extract(peaje)
    assert (o["total"], o["cuota_iva"], o["base_imponible"]) == (11.25, 1.95, 9.3)
    assert x.extract("PARKING\nTiquet-factura simplificada T-26-552091\nTotal 4,80 €\nBase 3,97 IVA 21% 0,83\n")["numero"] == "T-26-552091"
    tgss = ("TESORERÍA GENERAL DE LA SEGURIDAD SOCIAL\nRECIBO DE LIQUIDACIÓN DE COTIZACIONES\nTitular: X  NIF 40999999X\n"
            "Base de cotización 1.150,00\nCuota 294,00\nFecha de cargo: 30/11/2026\n")
    assert not Pipeline(Config(modo="reglas")).process_text(tgss)["es_factura"]


def test_scanned_set11_12_ocr_label_noise():
    """Scanned sets 11-12: 'T1F/2026/0311' (I read as 1) is doubtful from a scan → review; stray quotes in number labels;
    'LIQUIDACIÓN DE -PRÉSTAMO' is still a loan settlement (not an invoice)."""
    from facturalocal.extract_rules import RulesExtractor, numero_ocr_dudoso
    assert numero_ocr_dudoso("T1F/2026/0311") and not numero_ocr_dudoso("TIF/2026/0311") and not numero_ocr_dudoso("FV-26-118223")
    x = RulesExtractor()
    assert x.extract("ESTACIO, S.L.\nFACTURA “N* FV-26-118223 21/11/2026\nTOTAL 66,12 €\n")["numero"] == "FV-26-118223"
    assert x.extract("Mercat, S.L.U.\nNúmero de' factura: ES6-2026-1187762\nTotal 50,00 €\n")["numero"] == "ES6-2026-1187762"
    loan = ("BANC FICTICI, S.A:\n\nLIQUIDACIÓN DE -PRÉSTAMO N* 0000-123456\nTitular: X, S.L. NIF B17563420\n"
            "Capital pendiente 18.400,00\nIntereses (tipo 4,25 %) 65,17\nTotal cargo en cuenta 415,17\n")
    assert not Pipeline(Config(modo="reglas")).process_text(loan, meta={"ocr": True})["es_factura"]


def test_set13_freelancer_tagline_and_uk_vat():
    """Set 13: the activity tagline under a freelancer's name is not the issuer name; a UK VAT number is a tax id."""
    from facturalocal.extract_rules import RulesExtractor
    from facturalocal.nif import kind
    t = ("Marta Puig Ficticia\nTraducción y diseño editorial\nNIF: 40661234V\n\nFACTURA Nº F2026-033   Fecha: 10/11/2026\n"
         "Cliente: Fictional Books Ltd · Oxford · VAT GB123456789\nDiseño de cubierta   650,00 €\nBase imponible  650,00 €\n"
         "IVA: operación no sujeta   0,00 €\nTotal factura   650,00 €\n")
    o = RulesExtractor().extract(t, ["40661234V"])
    assert o["emisor"]["nombre"] == "Marta Puig Ficticia" and o["receptor"]["nif"] == "GB123456789"
    assert kind("GB123456789") == "VAT_GB" and kind("DE287654321") == "VAT_UE"
    assert Pipeline(Config(modo="reglas")).process_text("ESPAI COWORK FICTICI, S.L.\nFACTURA C-1\nPuesto fijo coworking  150,00\n"
                                                         "IVA 21% 31,50\nTotal 181,50\n")["categoria"] == "alquiler"


def test_review5_fee_rule_and_iva_incluido_and_distributors():
    """Review 5 #3-#5: a total or IVA line that mentions a municipal fee is still a total / IVA line; 'IVA INCLUIDO 5,00'
    without a rate is the total; 'Distribuidora …' issuers keep their own trade."""
    from facturalocal import classify
    from facturalocal.extract_rules import RulesExtractor
    x = RulesExtractor()
    o = x.extract("AIGUES, S.A.\nFACTURA 1\nConsumo 40,00\nIVA 10% 4,00\nTasa de basuras municipal 12,00\n"
                  "Total factura (incluye tasa municipal) 56,00\n")
    assert (o["total"], o["suplidos"], o["cuota_iva"]) == (56.0, 12.0, 4.0)
    o = x.extract("AIGUES, S.A.\nFACTURA 2\nConsumo 40,00\nIVA 10% s/ tasa alcantarillado municipal 4,00\nTotal 44,00\n")
    assert (o["cuota_iva"], o["total"]) == (4.0, 44.0)
    o = x.extract("ITV, S.L.\nFACTURA 3\nInspección 40,00\nIVA 21% 8,40\nTasas DGT 4,18\nTOTAL 52,58\n")
    assert o["suplidos"] == 4.18 and o["base_imponible"] == 40.0
    assert x.extract("BAR\nTICKET 77\nCafé 1,50\nBocadillo 3,50\nIVA INCLUIDO 5,00\n")["total"] == 5.0
    assert classify.category("x", "Distribuidora de Gasóleos del Vallès SL")[0] == "combustible_vehiculo"
    assert classify.category("x", "Majorista Llibreria i Regal, S.A.")[0] == "compras_mercaderias"
