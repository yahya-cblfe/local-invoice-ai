import random
import shutil

import pytest

from facturalocal.ingest import IngestError, ingest_bytes, ingest_path
from facturalocal.synth.generate import generate
from facturalocal.synth.render import render_example


def test_unsupported_format():
    with pytest.raises(IngestError):
        ingest_bytes(b"abc", "x.docx")


def test_text_latin1():
    assert "Fábrica" in ingest_bytes("Fábrica".encode("latin-1"), "a.txt").text


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="poppler no instalado")
def test_pdf_text_layer(tmp_path):
    ex = [r for r in generate(10, 31, noise_p=0) if r["truth"]["es_factura"]][0]
    p = render_example(ex, tmp_path, "pdf", random.Random(0))
    ing = ingest_path(p)
    assert ing.fuente == "pdf_texto" and ex["truth"]["numero"] in ing.text


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract no instalado")
def test_png_ocr(tmp_path):
    from facturalocal.config import Config
    ex = [r for r in generate(10, 32, noise_p=0) if r["truth"]["es_factura"]][0]
    p = render_example(ex, tmp_path, "png", random.Random(0))
    ing = ingest_path(p, Config.from_env().tessdata)
    assert ing.ocr and ing.fuente == "imagen_ocr"
    assert ex["truth"]["emisor"]["nif"][:6] in ing.text.replace("-", "").replace(" ", "")


FACTURAE_2 = """<?xml version="1.0" encoding="UTF-8"?>
<fe:Facturae xmlns:fe="http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_1.xml" xmlns:ds="http://www.w3.org/2000/09/xmldsig#">
 <FileHeader><SchemaVersion>3.2.1</SchemaVersion><Modality>L</Modality></FileHeader>
 <Parties>
  <SellerParty><TaxIdentification><PersonTypeCode>F</PersonTypeCode><TaxIdentificationNumber>{seller}</TaxIdentificationNumber></TaxIdentification>
   <Individual><Name>Laia</Name><FirstSurname>Vidal</FirstSurname><SecondSurname>Ferrer</SecondSurname></Individual></SellerParty>
  <BuyerParty><TaxIdentification><TaxIdentificationNumber>{buyer}</TaxIdentificationNumber></TaxIdentification>
   <LegalEntity><CorporateName>Cliente Ficticio &amp; Asociados, S.L.</CorporateName></LegalEntity></BuyerParty>
 </Parties>
 <Invoices>
  <Invoice><InvoiceHeader><InvoiceNumber>0041</InvoiceNumber><InvoiceSeriesCode>LV</InvoiceSeriesCode></InvoiceHeader>
   <InvoiceIssueData><IssueDate>2026-11-12</IssueDate></InvoiceIssueData>
   <TaxesOutputs><Tax><TaxTypeCode>01</TaxTypeCode><TaxRate>21.00</TaxRate><TaxableBase><TotalAmount>850.00</TotalAmount></TaxableBase>
    <TaxAmount><TotalAmount>178.50</TotalAmount></TaxAmount></Tax></TaxesOutputs>
   <TaxesWithheld><Tax><TaxTypeCode>04</TaxTypeCode><TaxRate>15.00</TaxRate><TaxAmount><TotalAmount>127.50</TotalAmount></TaxAmount></Tax></TaxesWithheld>
   <InvoiceTotals><TotalGrossAmountBeforeTaxes>850.00</TotalGrossAmountBeforeTaxes><TotalTaxOutputs>178.50</TotalTaxOutputs>
    <TotalTaxesWithheld>127.50</TotalTaxesWithheld><InvoiceTotal>901.00</InvoiceTotal></InvoiceTotals>
   <Items><InvoiceLine><ItemDescription>Diseño de identidad visual</ItemDescription><GrossAmount>850.00</GrossAmount></InvoiceLine></Items>
  </Invoice>
  <Invoice><InvoiceHeader><InvoiceNumber>0042</InvoiceNumber><InvoiceSeriesCode>LV</InvoiceSeriesCode></InvoiceHeader>
   <InvoiceIssueData><IssueDate>2026-11-20</IssueDate></InvoiceIssueData>
   <TaxesOutputs><Tax><TaxTypeCode>01</TaxTypeCode><TaxRate>21.00</TaxRate><TaxableBase><TotalAmount>100.00</TotalAmount></TaxableBase>
    <TaxAmount><TotalAmount>21.00</TotalAmount></TaxAmount></Tax></TaxesOutputs>
   <InvoiceTotals><TotalGrossAmountBeforeTaxes>100.00</TotalGrossAmountBeforeTaxes><TotalTaxOutputs>21.00</TotalTaxOutputs>
    <InvoiceTotal>121.00</InvoiceTotal></InvoiceTotals>
  </Invoice>
 </Invoices>
 <ds:Signature><ds:SignedInfo/></ds:Signature>
</fe:Facturae>"""


def test_facturae_xml_individual_series_withholding_and_two_invoices(tmp_path):
    from fastapi.testclient import TestClient

    from facturalocal.api import create_app
    from facturalocal.config import Config
    from facturalocal.ingest import ingest_bytes
    from facturalocal.nif import DNI_LETTERS, cif_control

    seller = f"{45120987:08d}{DNI_LETTERS[45120987 % 23]}"
    d, _ = cif_control("B", "1734567")
    buyer = f"B1734567{d}"
    xml = FACTURAE_2.format(seller=seller, buyer=buyer).encode()
    ing = ingest_bytes(xml, "factura.xsig")
    assert ing.fuente == "facturae" and not ing.ocr and ing.paginas == 2 and len(ing.paginas_texto) == 2
    c = TestClient(create_app(Config(mis_nifs=[buyer], datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    r = c.post("/v1/documentos?dividir=true", files={"archivo": ("lote.xml", xml)}).json()
    docs = [x["resultado"] for x in r["documentos"]]
    assert [x["numero"] for x in docs] == ["LV-0041", "LV-0042"]
    a = docs[0]
    assert (a["emisor"]["nif"], a["emisor"]["nombre"], a["fecha"], a["base_imponible"], a["cuota_iva"], a["total"]) == \
        (seller, "Laia Vidal Ferrer", "2026-11-12", 850.0, 178.5, 901.0)
    assert a["retencion_irpf"]["importe"] == 127.5 and a["direccion"] == "gasto" and not a["requiere_revision"]
    assert docs[1]["total"] == 121.0 and not docs[1]["requiere_revision"]


def test_facturae_rejects_doctype_and_other_xml():
    import pytest

    from facturalocal.ingest import IngestError, ingest_bytes

    with pytest.raises(IngestError):
        ingest_bytes(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><Facturae>&a;</Facturae>', "x.xml")
    with pytest.raises(IngestError):
        ingest_bytes(b"<Invoice xmlns='urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'/>", "ubl.xml")
    with pytest.raises(IngestError):
        ingest_bytes(b"<no cerrado", "roto.xml")


def test_ubl_invoice_and_credit_note():
    from facturalocal.config import Config
    from facturalocal.facturae import build_ubl
    from facturalocal.ingest import ingest_bytes
    from facturalocal.nif import cif_control
    from facturalocal.pipeline import Pipeline

    d, _ = cif_control("B", "1734567")
    own = f"B1734567{d}"
    e, _ = cif_control("B", "1760114")
    seller = f"B1760114{e}"
    t = {"tipo_documento": "factura", "emisor": {"nombre": "Proveedor Ficticio, S.L.", "nif": seller},
         "receptor": {"nombre": "Cliente, S.L.", "nif": own}, "numero": "INV-2026-77", "fecha": "2026-11-12",
         "base_imponible": 200.0, "desglose_iva": [{"tipo": 21.0, "base": 200.0, "cuota": 42.0}], "cuota_iva": 42.0,
         "retencion_irpf": {"tipo": 15.0, "importe": 30.0}, "total": 212.0, "_meta": {"lineas": [
             {"descripcion": "Consultoría", "importe": 200.0}]}}
    p = Pipeline(Config(modo="reglas"))
    ing = ingest_bytes(build_ubl(t), "peppol.xml")
    assert ing.fuente == "facturae" and not ing.ocr
    r = p.process_text(ing.text, mis_nifs=[own])
    assert (r["numero"], r["emisor"]["nif"], r["base_imponible"], r["cuota_iva"], r["total"]) == ("INV-2026-77", seller, 200.0, 42.0, 212.0)
    assert r["retencion_irpf"]["importe"] == 30.0 and r["direccion"] == "gasto" and not r["requiere_revision"]
    cn = dict(t, tipo_documento="rectificativa", numero="CN-9", base_imponible=-200.0, cuota_iva=-42.0, total=-212.0,
              desglose_iva=[{"tipo": 21.0, "base": -200.0, "cuota": -42.0}], retencion_irpf={"tipo": 15.0, "importe": -30.0})
    r = p.process_text(ingest_bytes(build_ubl(cn), "abono.xml").text, mis_nifs=[own])
    assert r["tipo_documento"] == "rectificativa" and (r["base_imponible"], r["total"]) == (-200.0, -212.0)


def test_einvoice_values_come_from_the_xml_not_the_text(tmp_path):
    from facturalocal.config import Config
    from facturalocal.facturae import build_xml
    from facturalocal.nif import cif_control
    from facturalocal.service import Service

    d, _ = cif_control("B", "1734567")
    own = f"B1734567{d}"
    e, _ = cif_control("A", "1760114")
    seller = f"A1760114{e}"
    t = {"tipo_documento": "factura", "emisor": {"nombre": "Total Base Energía, S.A.", "nif": seller},
         "receptor": {"nombre": "Cliente, S.L.", "nif": own}, "numero": "TB-2026-1", "fecha": "2026-11-10",
         "base_imponible": 100.0, "desglose_iva": [{"tipo": 21.0, "base": 100.0, "cuota": 21.0}], "cuota_iva": 21.0,
         "total": 121.0, "_meta": {"lineas": [{"descripcion": "Total IVA incluido 999,99 suministro", "importe": 100.0}]}}
    svc = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d"))
    r = svc.process_any(build_xml(t), "f.xml")[0]["resultado"]
    assert (r["emisor"]["nombre"], r["base_imponible"], r["cuota_iva"], r["total"]) == ("Total Base Energía, S.A.", 100.0, 21.0, 121.0)
    assert r["fuentes"] == "xml" and not r["requiere_revision"] and r["direccion"] == "gasto"


def _fe(seller, buyer, invoices, extra_tax="", series="F"):
    inv = "".join(
        f"<Invoice><InvoiceHeader>{'' if n is None else f'<InvoiceNumber>{n}</InvoiceNumber>'}<InvoiceSeriesCode>{series}</InvoiceSeriesCode>"
        f"</InvoiceHeader><InvoiceIssueData><IssueDate>2026-11-10</IssueDate></InvoiceIssueData><TaxesOutputs>{taxes}{extra_tax}</TaxesOutputs>"
        f"<InvoiceTotals><TotalGrossAmountBeforeTaxes>{base}</TotalGrossAmountBeforeTaxes><TotalTaxOutputs>{tto}</TotalTaxOutputs>"
        f"<InvoiceTotal>{total}</InvoiceTotal>{sup}</InvoiceTotals></Invoice>"
        for n, taxes, base, tto, total, sup in invoices)
    return (f"<?xml version='1.0' encoding='UTF-8'?><fe:Facturae xmlns:fe='http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml'>"
            f"<Parties><SellerParty><TaxIdentification><TaxIdentificationNumber>{seller}</TaxIdentificationNumber></TaxIdentification>"
            f"<LegalEntity><CorporateName>Emisor Digital SL</CorporateName></LegalEntity></SellerParty><BuyerParty><TaxIdentification>"
            f"<TaxIdentificationNumber>{buyer}</TaxIdentificationNumber></TaxIdentification><LegalEntity><CorporateName>Cliente SL"
            f"</CorporateName></LegalEntity></BuyerParty></Parties><Invoices>{inv}</Invoices></fe:Facturae>").encode()


def _tax(rate, base, cuota, re_rate=None, re_amt=None):
    re_ = (f"<EquivalenceSurcharge>{re_rate}</EquivalenceSurcharge><EquivalenceSurchargeAmount><TotalAmount>{re_amt}"
           f"</TotalAmount></EquivalenceSurchargeAmount>") if re_rate else ""
    return (f"<Tax><TaxTypeCode>01</TaxTypeCode><TaxRate>{rate}</TaxRate><TaxableBase><TotalAmount>{base}</TotalAmount></TaxableBase>"
            f"<TaxAmount><TotalAmount>{cuota}</TotalAmount></TaxAmount>{re_}</Tax>")


def test_einvoice_review_scenarios(tmp_path):
    import pytest

    from facturalocal.config import Config
    from facturalocal.facturae import FacturaeError, build_ubl, parse
    from facturalocal.ingest import IngestError, ingest_bytes
    from facturalocal.nif import cif_control
    from facturalocal.service import Service

    d, _ = cif_control("B", "1734567")
    own = f"B1734567{d}"
    e, _ = cif_control("B", "1760114")
    seller = f"B1760114{e}"
    svc = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d"))
    # Facturae: TotalTaxOutputs includes the recargo; InvoiceTotal excludes suplidos; name 'Emisor Digital SL' kept
    x = _fe(seller, own, [("7", _tax("21.00", "100.00", "21.00", "5.20", "5.20"), "100.00", "26.20", "126.20",
                            "<TotalReimbursableExpenses>10.00</TotalReimbursableExpenses>")])
    r = svc.process_any(x, "re.xml")[0]["resultado"]
    assert (r["cuota_iva"], r["recargo_equivalencia"], r["suplidos"], r["total"]) == (21.0, 5.2, 10.0, 136.2)
    assert r["emisor"]["nombre"] == "Emisor Digital SL" and not r["requiere_revision"]
    # comma decimals / missing rate never crash; series without number → no number
    assert parse(_fe(seller, own, [(None, _tax("21,00", "100.00", "21.00") + _tax("", "0", "0"), "100", "21", "121", "")]))[0]["numero"] is None
    # IGIC (code 03) → review
    igic = "<Tax><TaxTypeCode>03</TaxTypeCode><TaxRate>7.00</TaxRate><TaxAmount><TotalAmount>7.00</TotalAmount></TaxAmount></Tax>"
    r = svc.process_any(_fe(seller, own, [("8", "", "100.00", "7.00", "107.00", "")], extra_tax=igic), "igic.xml")[0]["resultado"]
    assert "impuesto_no_iva" in r["motivos_revision"]
    # two invoices without dividir → review; with dividir → split by structure
    two = _fe(seller, own, [("9", _tax("21.00", "100.00", "21.00"), "100.00", "21.00", "121.00", ""),
                            ("10", _tax("21.00", "50.00", "10.50"), "50.00", "10.50", "60.50", "")])
    assert "varias_facturas" in svc.process_any(two, "dos.xml")[0]["resultado"]["motivos_revision"]
    outs = svc.process_any(two, "dos2.xml", dividir=True)
    assert [o["resultado"]["total"] for o in outs] == [121.0, 60.5]
    # UTF-16 with a DOCTYPE is rejected
    with pytest.raises(IngestError):
        ingest_bytes("<?xml version='1.0' encoding='UTF-16'?><!DOCTYPE x [<!ENTITY a 'b'>]><Facturae/>".encode("utf-16"), "u16.xml")
    with pytest.raises(FacturaeError):
        parse("<!DOCTYPE x><Facturae/>".encode("utf-16"))
    # UBL invoice with negative amounts and withholding
    t = {"tipo_documento": "factura", "emisor": {"nombre": "P SL", "nif": seller}, "receptor": {"nombre": "C", "nif": own},
         "numero": "N-1", "fecha": "2026-11-10", "base_imponible": -100.0, "cuota_iva": -21.0, "total": -106.0,
         "desglose_iva": [{"tipo": 21.0, "base": -100.0, "cuota": -21.0}], "retencion_irpf": {"tipo": 15.0, "importe": -15.0}}
    xml = build_ubl(t).replace(b"<CreditNote", b"<Invoice").replace(b"</CreditNote>", b"</Invoice>").replace(
        b"CreditNote-2", b"Invoice-2").replace(b"CreditNoteLine", b"InvoiceLine")
    xml = xml.replace(b">100.00<", b">-100.00<").replace(b">21.00<", b">-21.00<").replace(b">121.00<", b">-121.00<").replace(b">15.00<", b">-15.00<")
    inv = parse(xml)[0]
    assert (inv["base"], inv["cuota"], inv["total"]) == (-100.0, -21.0, -106.0)


def test_email_with_a_non_invoice_xml_attachment_still_processes_the_rest(tmp_path, factura_txt):
    from email.message import EmailMessage

    from facturalocal.config import Config
    from facturalocal.service import Service

    text, em, own = factura_txt
    m = EmailMessage()
    m["From"], m["Subject"] = "a@b.example", "Factura"
    m.set_content("Adjunto.")
    m.add_attachment(text.encode(), maintype="text", subtype="plain", filename="factura.txt")
    m.add_attachment(b"<metadata><x>1</x></metadata>", maintype="application", subtype="xml", filename="meta.xml")
    outs = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d")).process_any(m.as_bytes(), "correo.eml")
    assert len(outs) == 1 and outs[0]["resultado"]["total"] == 278.3
    assert any("meta.xml" in a for a in outs[0]["resultado"]["avisos_ingesta"])


def test_shipped_einvoice_sample_is_clean(tmp_path):
    import json
    from pathlib import Path

    from facturalocal.config import Config
    from facturalocal.service import Service

    root = Path(__file__).resolve().parent.parent / "samples"
    own = json.loads((root / "INDICE.json").read_text())["empresa_demo"]["nif"]
    truth = json.loads((root / "18_factura_electronica_facturae.verdad.json").read_text())
    r = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d")).process_path(root / "18_factura_electronica_facturae.xml")["resultado"]
    assert not r["requiere_revision"] and r["total"] == truth["total"] and r["receptor"]["nif"] == own


def test_ubl_gln_is_not_taken_as_tax_id():
    from facturalocal.facturae import parse
    xml = (b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" '
           b'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
           b'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"><cbc:ID>X-1</cbc:ID>'
           b'<cbc:IssueDate>2026-11-09</cbc:IssueDate><cac:AccountingSupplierParty><cac:Party><cac:PartyIdentification>'
           b'<cbc:ID schemeID="0088">8437000654321</cbc:ID></cac:PartyIdentification><cac:PartyLegalEntity>'
           b'<cbc:RegistrationName>Lloguer Fictici, S.L.</cbc:RegistrationName><cbc:CompanyID>B17345679</cbc:CompanyID>'
           b'</cac:PartyLegalEntity></cac:Party></cac:AccountingSupplierParty><cac:LegalMonetaryTotal>'
           b'<cbc:TaxExclusiveAmount>100.00</cbc:TaxExclusiveAmount><cbc:TaxInclusiveAmount>121.00</cbc:TaxInclusiveAmount>'
           b'</cac:LegalMonetaryTotal></Invoice>')
    assert parse(xml)[0]["emisor"]["nif"] == "B17345679"
    # a bare GLN with nothing else is not a NIF either
    assert parse(xml.replace(b"<cbc:CompanyID>B17345679</cbc:CompanyID>", b""))[0]["emisor"]["nif"] is None


def test_einvoice_category_comes_from_issuer_and_items_not_template():
    from facturalocal.facturae import build_xml
    from facturalocal.ingest import ingest_bytes
    from facturalocal.pipeline import Pipeline
    t = {"emisor": {"nombre": "Missatgeria Ràpida Fictícia, S.L.", "nif": "B17987652"},
         "receptor": {"nombre": "Cliente, S.L.", "nif": "B17563420"}, "numero": "MR-1", "fecha": "2026-11-15",
         "base_imponible": 18.0, "desglose_iva": [{"tipo": 21.0, "base": 18.0, "cuota": 3.78}], "cuota_iva": 3.78,
         "total": 21.78, "_meta": {"lineas": [{"descripcion": "Recogida programada palé", "importe": 18.0}]}}
    ing = ingest_bytes(build_xml(t), "f.xml")
    d = Pipeline().process_text(ing.text, mis_nifs=["B17563420"], estructurado=ing.estructurado[0])
    assert d["categoria"] == "transporte_mensajeria"


def _t_cii(**kw):
    t = {"emisor": {"nombre": "Druckfarben Fiktiv GmbH", "nif": "B17601147"},
         "receptor": {"nombre": "Cliente, S.L.", "nif": "B17563420"}, "numero": "RE-2026-0042", "fecha": "2026-11-18",
         "base_imponible": 275.0, "desglose_iva": [{"tipo": 21.0, "base": 275.0, "cuota": 57.75}], "cuota_iva": 57.75,
         "total": 332.75, "_meta": {"lineas": [{"descripcion": "Tinta offset", "importe": 275.0}]}}
    t.update(kw)
    return t


def test_cii_invoice_and_credit_note():
    from facturalocal.facturae import build_cii, parse
    inv = parse(build_cii(_t_cii()))[0]
    assert (inv["numero"], inv["fecha"], inv["base"], inv["cuota"], inv["total"]) == ("RE-2026-0042", "2026-11-18", 275.0, 57.75, 332.75)
    assert inv["emisor"]["nif"] == "B17601147" and not inv["rectificativa"]
    cn = parse(build_cii(_t_cii(tipo_documento="rectificativa", base_imponible=-100.0, cuota_iva=-21.0, total=-121.0,
                                desglose_iva=[{"tipo": 21.0, "base": -100.0, "cuota": -21.0}])))[0]
    assert cn["rectificativa"] and (cn["base"], cn["cuota"], cn["total"]) == (-100.0, -21.0, -121.0)


def test_cii_minimum_profile_without_tax_rows_and_foreign_vat():
    from facturalocal.facturae import parse
    xml = ('<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" '
           'xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" '
           'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"><rsm:ExchangedDocument><ram:ID>F-77</ram:ID>'
           '<ram:TypeCode>380</ram:TypeCode><ram:IssueDateTime><udt:DateTimeString format="102">20261102</udt:DateTimeString>'
           '</ram:IssueDateTime></rsm:ExchangedDocument><rsm:SupplyChainTradeTransaction><ram:ApplicableHeaderTradeAgreement>'
           '<ram:SellerTradeParty><ram:Name>Encres SAS</ram:Name><ram:SpecifiedLegalOrganization><ram:ID schemeID="0002">'
           '303265045</ram:ID></ram:SpecifiedLegalOrganization><ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">FR40303265045'
           '</ram:ID></ram:SpecifiedTaxRegistration></ram:SellerTradeParty></ram:ApplicableHeaderTradeAgreement>'
           '<ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>'
           '<ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:TaxBasisTotalAmount>100.00</ram:TaxBasisTotalAmount>'
           '<ram:TaxTotalAmount currencyID="USD">23.00</ram:TaxTotalAmount><ram:TaxTotalAmount currencyID="EUR">21.00'
           '</ram:TaxTotalAmount><ram:GrandTotalAmount>121.00</ram:GrandTotalAmount>'
           '</ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement>'
           '</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>').encode()
    inv = parse(xml)[0]
    assert inv["emisor"]["nif"] == "FR40303265045" and inv["fecha"] == "2026-11-02"
    assert (inv["base"], inv["cuota"], inv["total"]) == (100.0, 21.0, 121.0)


def test_facturx_pdf_reads_embedded_xml_and_flags_mismatch(tmp_path):
    from facturalocal.config import Config
    from facturalocal.facturae import build_facturx_pdf
    from facturalocal.service import Service
    svc = Service(Config(modo="reglas", mis_nifs=["B17563420"], datos_dir=tmp_path))
    out = svc.process_bytes(build_facturx_pdf(_t_cii()), "factura.pdf", guardar=False)
    r = out["resultado"]
    assert out["fuente"] == "pdf_facturx" and r["fuentes"] == "xml" and not r["requiere_revision"], r["motivos_revision"]
    assert (r["numero"], r["total"], r["direccion"]) == ("RE-2026-0042", 332.75, "gasto")
    # the visible PDF says something else than its XML: values from the XML, but a human looks at it
    bad = svc.process_bytes(build_facturx_pdf(_t_cii(), total_visible=323.75), "factura2.pdf", guardar=False)["resultado"]
    assert bad["requiere_revision"] and "pdf_xml_distintos" in bad["motivos_revision"] and bad["total"] == 332.75


def test_pdf_with_non_invoice_xml_attachment_is_read_as_pdf():
    from facturalocal.facturae import build_facturx_pdf
    from facturalocal.ingest import ingest_bytes
    ing = ingest_bytes(build_facturx_pdf(_t_cii(), xml=b"<nota>hola</nota>"), "f.pdf")
    assert ing.fuente == "pdf_texto" and any("no leído" in a for a in ing.avisos)
    assert "332,75" in ing.text


def test_shipped_facturx_sample_processes_without_review(tmp_path):
    import json
    from pathlib import Path

    from facturalocal.config import Config
    from facturalocal.service import Service
    root = Path(__file__).resolve().parent.parent / "samples"
    own = json.loads((root / "INDICE.json").read_text())["empresa_demo"]["nif"]
    truth = json.loads((root / "19_factura_pdf_facturx.verdad.json").read_text())
    out = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d")).process_path(root / "19_factura_pdf_facturx.pdf")
    r = out["resultado"]
    assert out["fuente"] == "pdf_facturx" and not r["requiere_revision"], r["motivos_revision"]
    for k in ("numero", "fecha", "base_imponible", "cuota_iva", "total", "direccion"):
        assert r[k] == truth[k], k
    assert r["emisor"]["nif"] == truth["emisor"]["nif"]


def test_review5_bad_attachment_does_not_crash_pdf_ingest():
    """Review 5 #1: an undecodable XML attachment (unknown filter) → the PDF is read as a PDF."""
    import io

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject

    from facturalocal.facturae import build_facturx_pdf
    from facturalocal.ingest import ingest_bytes
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(build_facturx_pdf(_t_cii()))))
    names = w._root_object["/Names"]["/EmbeddedFiles"]["/Names"]
    ef = names[1].get_object()["/EF"]["/F"].get_object()
    ef[NameObject("/Filter")] = NameObject("/FooDecode")
    buf = io.BytesIO()
    w.write(buf)
    ing = ingest_bytes(buf.getvalue(), "f.pdf")
    assert ing.fuente == "pdf_texto" and "332,75" in ing.text


def test_review5_visible_total_check_with_columns():
    """Review 5 #2: amounts in space-separated columns, no-cents totals, thousands with dot/comma/space."""
    from facturalocal.ingest import total_visible
    assert total_visible("Base imponible      IVA 21%      Total\n100,00      21,00      121,00\n", 121.0)
    assert total_visible("21%   1.000,00   210,00   1.210,00", 1210.0)
    assert total_visible("Total: 121 €", 121.0) and total_visible("Total due €1,234.20", 1234.2)
    assert total_visible("Total HT 1 140,00 €", 1140.0)
    assert not total_visible("TOTAL 1.512,50 €", 1512.05) and not total_visible("12,00 x 3 36,00", 336.0)
    assert not total_visible("Total 1121,00", 121.0)


def test_review5_split_documents_keep_only_their_own_review_reason(tmp_path):
    """Review 5 #6: reasons from reading a multi-invoice file go to the invoice they belong to."""
    from facturalocal.config import Config
    from facturalocal.ingest import Ingested
    from facturalocal.service import Service
    svc = Service(Config(modo="reglas", datos_dir=tmp_path))
    pages = ["FACTURA A-1\nTotal 10,00\n", "FACTURA A-2\nTotal 20,00\n"]
    ing = Ingested("\f".join(pages), "pdf_facturx", False, 2, "0" * 64, [], pages, None,
                   [{"numero": "A-1"}, {"numero": "A-2"}], [("pdf_xml_distintos", "solo la segunda", 1)])
    import facturalocal.service as S
    orig = S.ingest_bytes
    S.ingest_bytes = lambda *a, **k: ing
    try:
        outs = svc.process_bytes_multi(b"x", "lote.pdf", guardar=False)
    finally:
        S.ingest_bytes = orig
    motivos = [o["resultado"]["motivos_revision"] for o in outs]
    assert "pdf_xml_distintos" not in motivos[0] and "pdf_xml_distintos" in motivos[1]


def test_review5_cii_and_ubl_credit_notes_already_negative_stay_negative():
    from facturalocal.facturae import build_cii, build_ubl, parse
    t = _t_cii(tipo_documento="rectificativa", base_imponible=-100.0, cuota_iva=-21.0, total=-121.0,
               desglose_iva=[{"tipo": 21.0, "base": -100.0, "cuota": -21.0}])
    neg = build_cii(t).replace(b"<ram:GrandTotalAmount>121.00", b"<ram:GrandTotalAmount>-121.00").replace(
        b"<ram:TaxBasisTotalAmount>100.00", b"<ram:TaxBasisTotalAmount>-100.00")
    inv = parse(neg)[0]
    assert inv["total"] == -121.0 and inv["base"] == -100.0
    u = build_ubl(t).replace(b">121.00<", b">-121.00<").replace(b">100.00<", b">-100.00<")
    assert parse(u)[0]["total"] == -121.0
