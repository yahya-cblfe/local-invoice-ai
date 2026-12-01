import datetime as dt

from facturalocal.config import Config
from facturalocal.pipeline import Pipeline

TODAY = dt.date(2026, 11, 25)
P = Pipeline(Config(modo="reglas"))

TICKET = """SUPER EJEMPLO FICTICIO, S.A.
NIF A08723918
FACTURA SIMPLIFICADA 0099-001-000123
10/11/2026 12:00
ARROZ 1KG            B   1,10
DETERGENTE           A  12,10
TOTAL                13,20 EUR
     %IVA     BASE     CUOTA     TOTAL
A   21,00    10,00      2,10     12,10
B   10,00     1,00      0,10      1,10
"""


def test_per_rate_table_rows_are_summed():
    d = P.process_text(TICKET, today=TODAY)
    assert (d["base_imponible"], d["cuota_iva"], d["total"]) == (11.0, 2.2, 13.2)
    assert {r["tipo"] for r in d["desglose_iva"]} == {21.0, 10.0}


def test_lost_table_row_never_silent():
    # OCR lost the second row: rows 1 add up by themselves, the printed TOTAL does not match → review
    d = P.process_text(TICKET.replace("B   10,00     1,00      0,10      1,10\n", ""), today=TODAY, meta={"ocr": True})
    assert d["total"] == 13.2 and d["requiere_revision"]


def test_bare_re_column_after_rate():
    t = """MAYORISTA FICTICIO, S.L.   NIF B17742081
Cliente: BAR FICTICIO  NIF 39187452Y
FACTURA Nº 26/00001   Fecha 13-11-2026
 Base       %IVA   IVA     %RE    RE
  100,00    4,00   4,00    0,50   0,50
   50,00   10,00   5,00    1,40   0,70
                         TOTAL FACTURA     160,20 EUR
"""
    d = P.process_text(t, today=TODAY)
    assert (d["base_imponible"], d["cuota_iva"], d["recargo_equivalencia"], d["total"]) == (150.0, 9.0, 1.2, 160.2)


def test_credit_note_and_abbreviated_simplified_numbers():
    t = "DISTRIBUIDORA FICTICIA, S.A.\nC.I.F. A17499633\nFACTURA DE ABONO\nNº abono: AB-2026-000099\nFecha: 20/11/2026\n" \
        "Base imponible 21%   -10,00\nCuota IVA 21%   -2,10\nIMPORTE ABONO   -12,10 €\n"
    assert P.process_text(t, today=TODAY)["numero"] == "AB-2026-000099"
    t2 = "SUPER FICTICIO SA\nCIF A17810540\nFRA.SIMPL. 0233-0001-000777\n22/11/26 09:31\nPAN   1,10 B\nTOTAL   1,10\n" \
         "IVA   BASE IMP.   CUOTA\nB 10%      1,00    0,10\n"
    d = P.process_text(t2, today=TODAY)
    assert d["numero"] == "0233-0001-000777"
    assert (d["base_imponible"], d["cuota_iva"]) == (1.0, 0.1)


def test_iva_line_with_legal_reference_and_sentence_amounts():
    t = "INSTALADOR FICTICIO, S.L.   NIF B17863150\nFACTURA\nNúmero de factura: IG-2026-0001\nFecha: 19/11/2026\n" \
        "Base imponible   1.000,00\nIVA 10% (art. 91.Uno.2.10º LIVA, vivienda)   100,00\nTOTAL FACTURA   1.100,00\n"
    d = P.process_text(t, today=TODAY)
    assert d["cuota_iva"] == 100.0 and not d["requiere_revision"], d["motivos_revision"]
    t2 = "LABORATORIO FICTICIO, S.L.\nNIF B66879313\nFACTURA número 2026-LC-0001\nBarcelona, 3 de noviembre de 2026\n" \
         "Importe bruto: 100,00 €. I.V.A. al 21 por ciento: 21,00 €.\nImporte total de la factura: 121,00 €.\n"
    d2 = P.process_text(t2, today=TODAY)
    assert (d2["base_imponible"], d2["cuota_iva"], d2["total"]) == (100.0, 21.0, 121.0)


def test_order_email_is_not_an_invoice():
    t = "De: Bar Ficticio <bar@example.com>\nAsunto: PEDIDO para el lunes\n\nHola, os paso el pedido:\n" \
        "  Tomate 10 kg\n  Patata 1 saco\nTotal aprox. 50 €. Factura a nombre de Bar Ficticio, NIF 39187452Y.\n"
    assert not P.process_text(t, today=TODAY)["es_factura"]


def test_ocr_header_and_ordinal_repairs():
    from facturalocal.ocr_fix import normalize_ocr_text as n
    assert n("FACTURA Serie A  N”.26/08841 Fecha 13-11-2026") == "FACTURA Serie A  Nº 26/08841 Fecha 13-11-2026"
    assert n("Base FIVA IVA SRE RE") == "Base %IVA IVA %RE RE"
    assert n("BASE IMPONIBLE 3 IVA CUOTA IVA TOTAL") == "BASE IMPONIBLE %IVA CUOTA IVA TOTAL"
    assert n("Base imponible 65,10 SRE") == "Base imponible 65,10 SRE"  # lines with amounts untouched


def test_unaligned_ocr_summary_row_read_in_header_order():
    t = """MATERIALES FICTICIOS, S.A.
NIF A17088428
FACTURA N°: FV26-0000001 FECHA: 12/11/2026
PORTES Portes camión grúa 1 100,00 100,00
BASE IMPONIBLE %IVA CUOTA IVA TOTAL
100,00 21,00 21,00 121,00
"""
    d = P.process_text(t, today=TODAY, meta={"ocr": True})
    assert (d["base_imponible"], d["cuota_iva"], d["total"]) == (100.0, 21.0, 121.0)


def test_issuer_name_cleanup():
    from facturalocal.extract_rules import RulesExtractor as R
    assert R._clean_name("INSTAL-+LACIONS ELECTRIQUES FICTICIES, S.L.") == "INSTAL·LACIONS ELECTRIQUES FICTICIES, S.L."
    assert R._clean_name("Suscripción Pro (noviembre) 100,00 EUR") is None


def test_layout_conventions_prep_line():
    from facturalocal.extract_rules import _prep_line as p
    assert p("Número ................ SPA-26-04412") == "Número :  SPA-26-04412"
    assert p("  SUMA .......    505'00") == "  SUMA :  505,00"
    assert p("FACTURA  Nº   0347   Fecha   12 - XI - 2026") == "FACTURA  Nº   0347   Fecha   12/11/2026"
    assert p("Zk./Nº: T2-2026-008812") == "Nº: T2-2026-008812" and p("Oinarria/Base 46,61") == "Base 46,61"
    assert p("Zk./N*;: T2-2026-008812") == "N*: T2-2026-008812"


def test_total_line_is_never_the_invoice_number():
    t = "SERVICIO FICTICIO, S.L.\nCIF B17620972\nFACTURA\nFecha: 15/11/2026\nBase imponible 100,00\nIVA 21% 21,00\nTOTAL FACTURA 121,00\n"
    assert P.process_text(t, today=TODAY)["numero"] != "121"


def test_header_with_inline_rate_and_unnamed_rate_column():
    t = "COPISTERIA FICTICIA SL\nNIF B17954025\nFRA. SIMPLIFICADA C-26-00001\n19/11/2026 11:02\nTOTAL EUR   12,10\n" \
        "BASE IMP.  IVA 21%   QUOTA\n  10,00              2,10\n IVA INCLÒS\n"
    d = P.process_text(t, today=TODAY)
    assert (d["base_imponible"], d["cuota_iva"], d["total"]) == (10.0, 2.1, 12.1)
    t2 = "CLINICA FICTICIA, S.L.\nCIF B17146937\nFactura nº: VET-0001   Olot, 09/11/2026\n" \
         "     Tipus IVA     Base imposable     Quota IVA        Total\n" \
         "       21 %            100,00            21,00        121,00\n" \
         "       10 %             50,00             5,00         55,00\n" \
         "     TOTAL             150,00            26,00        176,00 €\n"
    d2 = P.process_text(t2, today=TODAY)
    assert (d2["base_imponible"], d2["cuota_iva"], d2["total"]) == (150.0, 26.0, 176.0)


def test_registration_number_is_not_invoice_number_and_series_with_space():
    t = "GESTORIA FICTICIA\nPere Fictici — Gestor Administratiu col·legiat nº 0000\nNIF 39408627J\n\nFactura n.º  GR 26/0001\n" \
        "Fecha        07/11/2026\nBase imponible      100,00\nIVA 21%              21,00\nTotal              121,00\n"
    assert P.process_text(t, today=TODAY)["numero"] == "GR 26/0001"


def test_delivery_note_and_order_confirmation_titles():
    t = "CAVES FICTICIES, S.L.  NIF B43591031\n\nALBARÀ DE LLIURAMENT  (VALORAT)\nNúm. albarà: ALB-26-00001\n" \
        "Import brut   100,00\nIVA 21 %   21,00\nTotal   121,00\n"
    assert not P.process_text(t, today=TODAY)["es_factura"]
    t2 = "De: pedidos@example.com\nAsunto: Confirmación de su pedido nº 7700418-ES\nGracias por su compra en Ficticia S.L. (CIF B86640315)\n" \
         "Subtotal 100,00\nIVA 21% 21,00\nTotal 121,00\n"
    assert not P.process_text(t2, today=TODAY)["es_factura"]


def test_ticket_letter_column_fact_simpl_and_total_line_with_recargo():
    t = "FORN FICTICI\nNIF B43000006\nFACT.SIMPL.: 0412-26-0000001\n14/11/26 10:00\nTOTAL 12,10\n" \
        " IVA   %    BASE   QUOTA\n A    4,00   5,00   0,20\n B   10,00   6,27   0,63\n   IVA INCLÒS\n"
    d = P.process_text(t, today=TODAY)
    assert d["numero"] == "0412-26-0000001"
    assert (d["base_imponible"], d["cuota_iva"]) == (11.27, 0.83)
    t2 = "COOPERATIVA FICTICIA\nNIF F43000004\nFactura núm. C-26-0001\nData: 10/11/2026\n" \
         "Base imposable    Quota IVA   %R.E.   Recàrrec\n" \
         "    4          100,00          4,00     0,5        0,50\n" \
         "   10          200,00         20,00     1,4        2,80\n\n" \
         "  Total base 300,00   Total IVA 24,00   Total recàrrec 3,30\n" \
         "                                              TOTAL FACTURA      327,30 €\n"
    d2 = P.process_text(t2, today=TODAY)
    assert (d2["base_imponible"], d2["cuota_iva"], d2["recargo_equivalencia"], d2["total"]) == (300.0, 24.0, 3.3, 327.3)
