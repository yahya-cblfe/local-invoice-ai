#!/usr/bin/env python3
"""Hand-written e-invoices in the style of *other* software (not our builders): FACe-signed Facturae 3.2.1 with ds:Signature,
the old 3.2 namespace, "ES"-prefixed tax ids, general discounts, recargo de equivalencia, exempt rows, batches of two,
negative rectificativas, invoices to a public administration with DIR3 centres, pretty-printed files with a BOM; Peppol
BIS 3 UBL with GLN identifiers, document-level allowances, prepaid and rounding amounts, mixed S/E categories,
reverse charge from a French supplier, a duplicated TaxTotal and UBL 2.3 withholding (IRPF).

Written from knowledge of the formats, after the parser existed but without running it on these files first.
Files 15-21 (CII: Factur-X EN 16931 / MINIMUM, ZUGFeRD 1.0 and 2.1, XRechnung credit note, an edited visible PDF) were
written after the CII reader, by the same author: weaker evidence than the blind sets.
  .venv/bin/python scripts/make_efacturas_terceros.py → eval/efacturas_terceros/*.xml|xsig + eval/efacturas_terceros.jsonl
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from facturalocal.nif import DNI_LETTERS, cif_control  # noqa: E402

OUT = ROOT / "eval" / "efacturas_terceros"
YO = {"nombre": "Taller Gràfic Empordà, S.L.", "nif": "B17563420"}


def cif(org, digits):
    d, letter = cif_control(org, digits)
    return org + digits + (letter if org in "PQRSNW" else d)


def dni(n):
    return f"{n:08d}{DNI_LETTERS[n % 23]}"


SIG = ('<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#" Id="Signature-8f1a"><ds:SignedInfo>'
       '<ds:CanonicalizationMethod Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315"/>'
       '<ds:SignatureMethod Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"/>'
       '<ds:Reference URI=""><ds:DigestValue>q2Vh0QeT1k2Z9m4l3bXk0yJm8xw=</ds:DigestValue></ds:Reference></ds:SignedInfo>'
       '<ds:SignatureValue>TUlJQ2Zha2VzaWduYXR1cmV2YWx1ZQ==</ds:SignatureValue><ds:KeyInfo><ds:X509Data>'
       '<ds:X509Certificate>TUlJRmFrZUNlcnRpZmljYXRl</ds:X509Certificate></ds:X509Data></ds:KeyInfo>'
       '<ds:Object><xades:QualifyingProperties xmlns:xades="http://uri.etsi.org/01903/v1.3.2#">'
       '<xades:SignedProperties><xades:SigningTime>2026-11-12T10:21:33+01:00</xades:SigningTime>'
       '</xades:SignedProperties></xades:QualifyingProperties></ds:Object></ds:Signature>')


def fe_party(tag, nif, nombre=None, persona=None, prefijo="", centros="", tipo="J"):
    if persona:
        ent = (f"<Individual><Name>{persona[0]}</Name><FirstSurname>{persona[1]}</FirstSurname>"
               f"<SecondSurname>{persona[2]}</SecondSurname><AddressInSpain><Address>C/ Major 4</Address>"
               "<PostCode>17600</PostCode><Town>Figueres</Town><Province>Girona</Province><CountryCode>ESP</CountryCode>"
               "</AddressInSpain></Individual>")
    else:
        ent = (f"<LegalEntity><CorporateName>{nombre}</CorporateName><TradeName>{nombre.split(',')[0]}</TradeName>"
               "<AddressInSpain><Address>Pol. Ind. Vilamalla, nau 7</Address><PostCode>17469</PostCode><Town>Vilamalla</Town>"
               "<Province>Girona</Province><CountryCode>ESP</CountryCode></AddressInSpain></LegalEntity>")
    return (f"<{tag}><TaxIdentification><PersonTypeCode>{'F' if persona else tipo}</PersonTypeCode>"
            f"<ResidenceTypeCode>R</ResidenceTypeCode><TaxIdentificationNumber>{prefijo}{nif}</TaxIdentificationNumber>"
            f"</TaxIdentification>{centros}{ent}</{tag}>")


def fe_tax(rate, base, cuota, re_rate=None, re=None, code="01"):
    extra = (f"<EquivalenceSurcharge>{re_rate:.2f}</EquivalenceSurcharge><EquivalenceSurchargeAmount>"
             f"<TotalAmount>{re:.2f}</TotalAmount></EquivalenceSurchargeAmount>") if re_rate else ""
    return (f"<Tax><TaxTypeCode>{code}</TaxTypeCode><TaxRate>{rate:.2f}</TaxRate><TaxableBase><TotalAmount>{base:.2f}"
            f"</TotalAmount></TaxableBase><TaxAmount><TotalAmount>{cuota:.2f}</TotalAmount></TaxAmount>{extra}</Tax>")


def fe_invoice(num, fecha, taxes, gross, before, tax_out, total, withheld="", tot_withheld=0.0, lines="", series=None,
               klass="OO", corrective="", discounts="", tot_disc=None, doc="FC"):
    ser = f"<InvoiceSeriesCode>{series}</InvoiceSeriesCode>" if series else ""
    disc = f"<GeneralDiscounts>{discounts}</GeneralDiscounts>" if discounts else ""
    td = f"<TotalGeneralDiscounts>{tot_disc:.2f}</TotalGeneralDiscounts>" if tot_disc is not None else ""
    return (f"<Invoice><InvoiceHeader><InvoiceNumber>{num}</InvoiceNumber>{ser}<InvoiceDocumentType>{doc}</InvoiceDocumentType>"
            f"<InvoiceClass>{klass}</InvoiceClass>{corrective}</InvoiceHeader><InvoiceIssueData><IssueDate>{fecha}</IssueDate>"
            f"<OperationDate>{fecha}</OperationDate><InvoiceCurrencyCode>EUR</InvoiceCurrencyCode>"
            f"<TaxCurrencyCode>EUR</TaxCurrencyCode><LanguageName>es</LanguageName></InvoiceIssueData>"
            f"<TaxesOutputs>{taxes}</TaxesOutputs>{withheld}<InvoiceTotals><TotalGrossAmount>{gross:.2f}</TotalGrossAmount>"
            f"{disc}{td}<TotalGrossAmountBeforeTaxes>{before:.2f}</TotalGrossAmountBeforeTaxes><TotalTaxOutputs>{tax_out:.2f}"
            f"</TotalTaxOutputs><TotalTaxesWithheld>{tot_withheld:.2f}</TotalTaxesWithheld><InvoiceTotal>{total:.2f}</InvoiceTotal>"
            f"<TotalOutstandingAmount>{total:.2f}</TotalOutstandingAmount><TotalExecutableAmount>{total:.2f}"
            f"</TotalExecutableAmount></InvoiceTotals><Items>{lines}</Items>"
            "<PaymentDetails><Installment><InstallmentDueDate>2026-12-15</InstallmentDueDate>"
            f"<InstallmentAmount>{total:.2f}</InstallmentAmount><PaymentMeans>04</PaymentMeans><AccountToBeCredited>"
            "<IBAN>ES0000000000000000000000</IBAN></AccountToBeCredited></Installment></PaymentDetails></Invoice>")


def fe_line(desc, qty, unit, total, decimals=2, disc=None):
    d = (f"<DiscountsAndRebates><Discount><DiscountReason>Descuento</DiscountReason><DiscountRate>{disc[0]:.4f}</DiscountRate>"
         f"<DiscountAmount>{disc[1]:.{decimals}f}</DiscountAmount></Discount></DiscountsAndRebates>") if disc else ""
    gross = total
    cost = total + (disc[1] if disc else 0)
    return (f"<InvoiceLine><ItemDescription>{desc}</ItemDescription><Quantity>{qty:.2f}</Quantity>"
            f"<UnitOfMeasure>01</UnitOfMeasure><UnitPriceWithoutTax>{unit:.{max(decimals, 2)}f}</UnitPriceWithoutTax>"
            f"<TotalCost>{cost:.{decimals}f}</TotalCost>{d}<GrossAmount>{gross:.{decimals}f}</GrossAmount>"
            "<TaxesOutputs><Tax><TaxTypeCode>01</TaxTypeCode><TaxRate>21.00</TaxRate><TaxableBase><TotalAmount>"
            f"{gross:.2f}</TotalAmount></TaxableBase></Tax></TaxesOutputs></InvoiceLine>")


def facturae(ns, version, seller, buyer, invoices, batch_total, signed=False, prefix="fe", lote="LOTE"):
    p = f"{prefix}:" if prefix else ""
    xmlns = f'xmlns:{prefix}="{ns}"' if prefix else f'xmlns="{ns}"'
    n = len(invoices)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<{p}Facturae {xmlns} xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
            f"<FileHeader><SchemaVersion>{version}</SchemaVersion><Modality>{'L' if n > 1 else 'I'}</Modality>"
            f"<InvoiceIssuerType>EM</InvoiceIssuerType><Batch><BatchIdentifier>{lote}-{n}</BatchIdentifier>"
            f"<InvoicesCount>{n}</InvoicesCount><TotalInvoicesAmount><TotalAmount>{batch_total:.2f}</TotalAmount>"
            f"</TotalInvoicesAmount><TotalOutstandingAmount><TotalAmount>{batch_total:.2f}</TotalAmount></TotalOutstandingAmount>"
            f"<TotalExecutableAmount><TotalAmount>{batch_total:.2f}</TotalAmount></TotalExecutableAmount>"
            "<InvoiceCurrencyCode>EUR</InvoiceCurrencyCode></Batch></FileHeader>"
            f"<Parties>{seller}{buyer}</Parties><Invoices>{''.join(invoices)}</Invoices>"
            f"{SIG if signed else ''}</{p}Facturae>")


UBL_NS = ('xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
          'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"')


def ubl_party(tag, nombre, taxid=None, gln=None, legal_id=None, pais="ES"):
    pid = f'<cac:PartyIdentification><cbc:ID schemeID="0088">{gln}</cbc:ID></cac:PartyIdentification>' if gln else ""
    pts = (f"<cac:PartyTaxScheme><cbc:CompanyID>{taxid}</cbc:CompanyID><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"
           "</cac:PartyTaxScheme>") if taxid else ""
    le = (f"<cac:PartyLegalEntity><cbc:RegistrationName>{nombre}</cbc:RegistrationName>"
          + (f"<cbc:CompanyID>{legal_id}</cbc:CompanyID>" if legal_id else "") + "</cac:PartyLegalEntity>")
    return (f'<cac:{tag}><cac:Party><cbc:EndpointID schemeID="9920">{taxid or legal_id or ""}</cbc:EndpointID>{pid}'
            f"<cac:PartyName><cbc:Name>{nombre.split(',')[0]}</cbc:Name></cac:PartyName><cac:PostalAddress>"
            f"<cbc:StreetName>Rambla 12</cbc:StreetName><cbc:CityName>Figueres</cbc:CityName><cbc:PostalZone>17600</cbc:PostalZone>"
            f"<cac:Country><cbc:IdentificationCode>{pais}</cbc:IdentificationCode></cac:Country></cac:PostalAddress>"
            f"{pts}{le}</cac:Party></cac:{tag}>")


def ubl_sub(base, tax, cat, pct, reason=None):
    r = f"<cbc:TaxExemptionReason>{reason}</cbc:TaxExemptionReason>" if reason else ""
    return (f'<cac:TaxSubtotal><cbc:TaxableAmount currencyID="EUR">{base:.2f}</cbc:TaxableAmount>'
            f'<cbc:TaxAmount currencyID="EUR">{tax:.2f}</cbc:TaxAmount><cac:TaxCategory><cbc:ID>{cat}</cbc:ID>'
            f"<cbc:Percent>{pct:g}</cbc:Percent>{r}<cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:TaxCategory>"
            "</cac:TaxSubtotal>")


def ubl_line(i, desc, amount, cat="S", pct=21, tag="InvoiceLine", qty="InvoicedQuantity"):
    return (f'<cac:{tag}><cbc:ID>{i}</cbc:ID><cbc:{qty} unitCode="C62">1</cbc:{qty}>'
            f'<cbc:LineExtensionAmount currencyID="EUR">{amount:.2f}</cbc:LineExtensionAmount><cac:Item>'
            f"<cbc:Description>{desc}</cbc:Description><cbc:Name>{desc[:40]}</cbc:Name><cac:ClassifiedTaxCategory>"
            f"<cbc:ID>{cat}</cbc:ID><cbc:Percent>{pct:g}</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"
            f'</cac:ClassifiedTaxCategory></cac:Item><cac:Price><cbc:PriceAmount currencyID="EUR">{amount:.2f}'
            "</cbc:PriceAmount></cac:Price></cac:" + tag + ">")


def ubl(num, fecha, supplier, customer, taxtotal, monetary, lines, extra="", root="Invoice", head_extra=""):
    typecode = "<cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>" if root == "Invoice" else "<cbc:CreditNoteTypeCode>381</cbc:CreditNoteTypeCode>"
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<{root} xmlns="urn:oasis:names:specification:ubl:schema:xsd:{root}-2" {UBL_NS}>'
            "<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>"
            "<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>"
            f"<cbc:ID>{num}</cbc:ID><cbc:IssueDate>{fecha}</cbc:IssueDate><cbc:DueDate>2026-12-20</cbc:DueDate>{typecode}"
            f"<cbc:Note>Gracias por su confianza</cbc:Note><cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>"
            f"<cbc:BuyerReference>PED-7781</cbc:BuyerReference>{head_extra}{supplier}{customer}"
            '<cac:PaymentMeans><cbc:PaymentMeansCode>58</cbc:PaymentMeansCode><cac:PayeeFinancialAccount>'
            "<cbc:ID>ES0000000000000000000000</cbc:ID></cac:PayeeFinancialAccount></cac:PaymentMeans>"
            f"{extra}{taxtotal}{monetary}{lines}</{root}>")


def mon(line_ext, excl, incl, payable, allowance=None, prepaid=None, rounding=None):
    a = f'<cbc:AllowanceTotalAmount currencyID="EUR">{allowance:.2f}</cbc:AllowanceTotalAmount>' if allowance else ""
    p = f'<cbc:PrepaidAmount currencyID="EUR">{prepaid:.2f}</cbc:PrepaidAmount>' if prepaid else ""
    r = f'<cbc:PayableRoundingAmount currencyID="EUR">{rounding:.2f}</cbc:PayableRoundingAmount>' if rounding else ""
    return (f'<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID="EUR">{line_ext:.2f}</cbc:LineExtensionAmount>'
            f'<cbc:TaxExclusiveAmount currencyID="EUR">{excl:.2f}</cbc:TaxExclusiveAmount>'
            f'<cbc:TaxInclusiveAmount currencyID="EUR">{incl:.2f}</cbc:TaxInclusiveAmount>{a}{p}{r}'
            f'<cbc:PayableAmount currencyID="EUR">{payable:.2f}</cbc:PayableAmount></cac:LegalMonetaryTotal>')


def truth(emisor, receptor, numero, fecha, rows, total, cat, irpf=None, re=0.0, tipo="factura", direccion="gasto",
          layout=""):
    base = round(sum(r[1] for r in rows), 2)
    cuota = round(sum(r[2] for r in rows), 2)
    return {"es_factura": True, "tipo_documento": tipo, "emisor": emisor, "receptor": receptor, "numero": numero,
            "fecha": fecha, "base_imponible": base,
            "desglose_iva": [{"tipo": float(r[0]), "base": r[1], "cuota": r[2]} for r in rows], "cuota_iva": cuota,
            "recargo_equivalencia": re, "retencion_irpf": irpf, "total": total, "moneda": "EUR",
            "direccion": direccion, "categoria": "ingreso" if direccion == "ingreso" else cat,
            "_meta": {"layout": layout, "mis_nifs": [YO["nif"]], "descuadre": False}}


def build():
    docs = []  # (file name, bytes, [truths])
    yo_fe = fe_party("BuyerParty", YO["nif"], YO["nombre"])

    # 01 FACe-style signed 3.2.1, autónomo seller (Individual), IRPF 15 %
    s = dni(40556812)
    em = {"nombre": "Núria Ferrer Vila", "nif": s}
    inv = fe_invoice("2026-017", "2026-11-12", fe_tax(21, 850, 178.5), 850, 850, 178.5, 901.0,
                     withheld=('<TaxesWithheld><Tax><TaxTypeCode>04</TaxTypeCode><TaxRate>15.00</TaxRate><TaxableBase>'
                               "<TotalAmount>850.00</TotalAmount></TaxableBase><TaxAmount><TotalAmount>127.50</TotalAmount>"
                               "</TaxAmount></Tax></TaxesWithheld>"), tot_withheld=127.5,
                     lines=fe_line("Diseño de catálogo de producto 2027 (24 páginas)", 1, 850, 850))
    x = facturae("http://www.facturae.es/Facturae/2014/v3.2.1/Facturae", "3.2.1",
                 fe_party("SellerParty", s, persona=("Núria", "Ferrer", "Vila")), yo_fe, [inv], 901.0, signed=True)
    docs.append(("01_face_firmada_autonoma_irpf.xsig", x,
                 [truth(em, YO, "2026-017", "2026-11-12", [(21, 850.0, 178.5)], 901.0, "servicios_profesionales",
                        irpf={"tipo": 15.0, "importe": 127.5})]))

    # 02 old 3.2 namespace, "ES"-prefixed tax ids, 6-decimal line amounts, pretty-printed with BOM and CRLF
    s = cif("B", "1765432")
    em = {"nombre": "Distribucions Paperes Alt Empordà, S.L.", "nif": s}
    lines = (fe_line("Papel estucado 150 g SRA3 (5 cajas)", 5, 24.0, 120.0, decimals=6)
             + fe_line("Tóner negro compatible", 2, 65.0, 130.0, decimals=6))
    inv = fe_invoice("FV26-0091", "2026-11-03", fe_tax(21, 250, 52.5), 250, 250, 52.5, 302.5, lines=lines, series="FV26")
    x = facturae("http://www.facturae.es/Facturae/2009/v3.2/Facturae", "3.2",
                 fe_party("SellerParty", s, em["nombre"], prefijo="ES"),
                 fe_party("BuyerParty", YO["nif"], YO["nombre"], prefijo="ES"), [inv], 302.5, prefix="namespace2")
    x = "﻿" + x.replace("><", ">\r\n  <")
    docs.append(("02_v32_prefijo_ES_bom.xml", x,
                 [truth(em, YO, "FV26-0091", "2026-11-03", [(21, 250.0, 52.5)], 302.5, "material_oficina")]))

    # 03 general discount 5 % (TotalGrossAmount 1000 → before taxes 950)
    s = cif("B", "6612345")
    em = {"nombre": "Maquinària Gràfica del Vallès, S.L.", "nif": s}
    inv = fe_invoice("MG/2026/1442", "2026-11-14", fe_tax(21, 950, 199.5), 1000, 950, 199.5, 1149.5,
                     lines=fe_line("Revisión y ajuste guillotina Polar 78", 1, 1000, 1000),
                     discounts="<Discount><DiscountReason>Cliente preferente</DiscountReason><DiscountRate>5.0000</DiscountRate>"
                               "<DiscountAmount>50.00</DiscountAmount></Discount>", tot_disc=50.0)
    x = facturae("http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml", "3.2.2",
                 fe_party("SellerParty", s, em["nombre"]), yo_fe, [inv], 1149.5)
    docs.append(("03_descuento_general.xml", x,
                 [truth(em, YO, "MG/2026/1442", "2026-11-14", [(21, 950.0, 199.5)], 1149.5, "reparaciones_mantenimiento")]))

    # 04 two rates + recargo de equivalencia (we are the retailer here: a shop customer of a wholesaler)
    s = cif("A", "0812345")
    em = {"nombre": "Majorista Llibreria i Regal, S.A.", "nif": s}
    taxes = fe_tax(21, 400, 84, 5.2, 20.8) + fe_tax(10, 200, 20, 1.4, 2.8)
    inv = fe_invoice("A-26-08812", "2026-11-06", taxes, 600, 600, 127.6, 727.6,
                     lines=fe_line("Agendas 2027 surtidas", 40, 10, 400) + fe_line("Libros de lectura infantil", 20, 10, 200))
    x = facturae("http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml", "3.2.2",
                 fe_party("SellerParty", s, em["nombre"]), yo_fe, [inv], 727.6, prefix="fac")
    docs.append(("04_recargo_dos_tipos.xml", x,
                 [truth(em, YO, "A-26-08812", "2026-11-06", [(21, 400.0, 84.0), (10, 200.0, 20.0)], 727.6,
                        "compras_mercaderias", re=23.6)]))

    # 05 exempt training (0 % row)
    s = cif("G", "1733445")
    em = {"nombre": "Fundació Formació Arts Gràfiques", "nif": s}
    inv = fe_invoice("CF-2026-233", "2026-11-17", fe_tax(0, 300, 0), 300, 300, 0, 300,
                     lines=fe_line("Curso preimpresión y color (20 h)", 1, 300, 300))
    x = facturae("http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml", "3.2.2",
                 fe_party("SellerParty", s, em["nombre"]), yo_fe, [inv], 300)
    docs.append(("05_exenta_formacion.xml", x,
                 [truth(em, YO, "CF-2026-233", "2026-11-17", [(0, 300.0, 0.0)], 300.0, "formacion")]))

    # 06 batch of two invoices from the same courier
    s = cif("B", "1798765")
    em = {"nombre": "Missatgeria Ràpida Figueres, S.L.", "nif": s}
    i1 = fe_invoice("MR-2611-0041", "2026-11-15", fe_tax(21, 64.4, 13.52), 64.4, 64.4, 13.52, 77.92,
                    lines=fe_line("Envíos urgentes 1ª quincena (14)", 14, 4.6, 64.4))
    i2 = fe_invoice("MR-2611-0042", "2026-11-15", fe_tax(21, 18.0, 3.78), 18.0, 18.0, 3.78, 21.78,
                    lines=fe_line("Recogida programada palé", 1, 18, 18))
    x = facturae("http://www.facturae.es/Facturae/2014/v3.2.1/Facturae", "3.2.1",
                 fe_party("SellerParty", s, em["nombre"]), yo_fe, [i1, i2], 99.7)
    docs.append(("06_lote_dos_facturas.xml", x,
                 [truth(em, YO, "MR-2611-0041", "2026-11-15", [(21, 64.4, 13.52)], 77.92, "transporte_mensajeria"),
                  truth(em, YO, "MR-2611-0042", "2026-11-15", [(21, 18.0, 3.78)], 21.78, "transporte_mensajeria")]))

    # 07 rectificativa with negative amounts
    s = cif("B", "1765432")
    em = {"nombre": "Distribucions Paperes Alt Empordà, S.L.", "nif": s}
    inv = fe_invoice("FR26-0007", "2026-11-19", fe_tax(21, -100, -21), -100, -100, -21, -121,
                     lines=fe_line("Devolución 1 caja papel estucado dañada", 1, -100, -100), klass="OR",
                     corrective="<Corrective><InvoiceNumber>FV26-0091</InvoiceNumber><ReasonCode>01</ReasonCode>"
                                "<ReasonDescription>Número de la factura</ReasonDescription><TaxPeriod><StartDate>2026-11-01"
                                "</StartDate><EndDate>2026-11-30</EndDate></TaxPeriod><CorrectionMethod>02</CorrectionMethod>"
                                "<CorrectionMethodDescription>Rectificación por diferencias</CorrectionMethodDescription>"
                                "</Corrective>")
    x = facturae("http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml", "3.2.2",
                 fe_party("SellerParty", s, em["nombre"]), yo_fe, [inv], -121)
    docs.append(("07_rectificativa_negativa.xml", x,
                 [truth(em, YO, "FR26-0007", "2026-11-19", [(21, -100.0, -21.0)], -121.0, "material_oficina",
                        tipo="rectificativa")]))

    # 08 our own invoice to a town hall through FACe (DIR3 administrative centres), signed
    q = cif("P", "1706600")
    cli = {"nombre": "Ajuntament de Vilafant", "nif": q}
    centros = "<AdministrativeCentres>" + "".join(
        f"<AdministrativeCentre><CentreCode>L01172160</CentreCode><RoleTypeCode>{r}</RoleTypeCode><AddressInSpain>"
        "<Address>Pl. de l'Ajuntament 1</Address><PostCode>17740</PostCode><Town>Vilafant</Town><Province>Girona</Province>"
        "<CountryCode>ESP</CountryCode></AddressInSpain></AdministrativeCentre>" for r in ("01", "02", "03")) + "</AdministrativeCentres>"
    inv = fe_invoice("2026/A/0210", "2026-11-20", fe_tax(21, 2450, 514.5), 2450, 2450, 514.5, 2964.5,
                     lines=fe_line("Señalética fiesta mayor: 35 banderolas impresas", 35, 70, 2450))
    x = facturae("http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml", "3.2.2",
                 fe_party("SellerParty", YO["nif"], YO["nombre"]),
                 fe_party("BuyerParty", q, cli["nombre"], centros=centros), [inv], 2964.5, signed=True)
    docs.append(("08_emitida_ayuntamiento_face.xsig", x,
                 [truth(YO, cli, "2026/A/0210", "2026-11-20", [(21, 2450.0, 514.5)], 2964.5, "ingreso",
                        direccion="ingreso")]))

    # ---- UBL / Peppol ----
    yo_ubl = ubl_party("AccountingCustomerParty", YO["nombre"], taxid="ES" + YO["nif"])

    # 09 Peppol BIS 3: GLN first, document allowance, prepaid amount
    s = cif("B", "6623456")
    em = {"nombre": "Cloud Impressió SaaS, S.L.", "nif": s}
    allowance = ('<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:AllowanceChargeReason>'
                 'Descuento anual</cbc:AllowanceChargeReason><cbc:Amount currencyID="EUR">20.00</cbc:Amount><cac:TaxCategory>'
                 "<cbc:ID>S</cbc:ID><cbc:Percent>21</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"
                 "</cac:TaxCategory></cac:AllowanceCharge>")
    x = ubl("CIS-2026-11-0458", "2026-11-01",
            ubl_party("AccountingSupplierParty", em["nombre"], taxid="ES" + s, gln="8437000123456", legal_id=s), yo_ubl,
            f'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">105.00</cbc:TaxAmount>{ubl_sub(500, 105, "S", 21)}</cac:TaxTotal>',
            mon(520, 500, 605, 505, allowance=20, prepaid=100),
            ubl_line(1, "Licencia plataforma web-to-print (anual)", 480) + ubl_line(2, "Soporte prioritario", 40),
            extra=allowance)
    docs.append(("09_peppol_gln_descuento_anticipo.xml", x,
                 [truth(em, YO, "CIS-2026-11-0458", "2026-11-01", [(21, 500.0, 105.0)], 605.0, "software_suscripciones")]))

    # 10 no PartyTaxScheme: GLN identification + legal-entity CompanyID; S 21 % and E exempt rows
    s = cif("B", "1734567")
    em = {"nombre": "Lloguer de Maquinària Fluvià, S.L.", "nif": s}
    x = ubl("LMF-0907", "2026-11-09",
            ubl_party("AccountingSupplierParty", em["nombre"], gln="8437000654321", legal_id=s), yo_ubl,
            f'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">63.00</cbc:TaxAmount>{ubl_sub(300, 63, "S", 21)}'
            f'{ubl_sub(50, 0, "E", 0, "Exenta art. 20 LIVA")}</cac:TaxTotal>',
            mon(350, 350, 413, 413),
            ubl_line(1, "Alquiler carretilla elevadora (3 días)", 300) + ubl_line(2, "Seguro obligatorio exento", 50, "E", 0))
    docs.append(("10_ubl_sin_taxscheme_exento.xml", x,
                 [truth(em, YO, "LMF-0907", "2026-11-09", [(21, 300.0, 63.0), (0, 50.0, 0.0)], 413.0, "alquiler")]))

    # 11 payable rounding amount
    s = cif("B", "1745678")
    em = {"nombre": "Bar Restaurant La Cantonada, S.L.", "nif": s}
    x = ubl("T-26-004512", "2026-11-21", ubl_party("AccountingSupplierParty", em["nombre"], taxid="ES" + s), yo_ubl,
            f'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">9.09</cbc:TaxAmount>{ubl_sub(90.91, 9.09, "S", 10)}</cac:TaxTotal>',
            mon(90.91, 90.91, 100.0, 100.0), ubl_line(1, "Menú comida de trabajo (5 personas)", 90.91, pct=10))
    x = x.replace('<cbc:PayableAmount currencyID="EUR">100.00', '<cbc:PayableRoundingAmount currencyID="EUR">0.00'
                  '</cbc:PayableRoundingAmount><cbc:PayableAmount currencyID="EUR">100.00')
    docs.append(("11_ubl_redondeo.xml", x,
                 [truth(em, YO, "T-26-004512", "2026-11-21", [(10, 90.91, 9.09)], 100.0, "viajes_dietas")]))

    # 12 French supplier, reverse charge (AE), FR VAT number
    em = {"nombre": "Encres Lumière SAS", "nif": "FR40303265045"}
    x = ubl("EL-2026-1203", "2026-11-16",
            ubl_party("AccountingSupplierParty", em["nombre"], taxid="FR40303265045", legal_id="303265045", pais="FR"),
            yo_ubl,
            f'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">0.00</cbc:TaxAmount>'
            f'{ubl_sub(860, 0, "AE", 0, "Autoliquidation / inversión del sujeto pasivo")}</cac:TaxTotal>',
            mon(860, 860, 860, 860), ubl_line(1, "Encre offset quadrichromie (lot 4 x 2,5 kg)", 860, "AE", 0))
    docs.append(("12_ubl_francia_inversion.xml", x,
                 [truth(em, YO, "EL-2026-1203", "2026-11-16", [(0, 860.0, 0.0)], 860.0, "compras_mercaderias")]))

    # 13 duplicated TaxTotal (second one in tax currency, no subtotals)
    s = cif("A", "5876543")
    em = {"nombre": "Telecomunicacions Costa Brava, S.A.", "nif": s}
    tt = (f'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">12.60</cbc:TaxAmount>{ubl_sub(60, 12.6, "S", 21)}</cac:TaxTotal>'
          '<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">12.60</cbc:TaxAmount></cac:TaxTotal>')
    x = ubl("TCB-11-2026-778812", "2026-11-02", ubl_party("AccountingSupplierParty", em["nombre"], taxid="ES" + s), yo_ubl,
            tt, mon(60, 60, 72.6, 72.6), ubl_line(1, "Fibra 600 Mb + 2 líneas móviles (noviembre)", 60),
            head_extra="<cbc:TaxCurrencyCode>EUR</cbc:TaxCurrencyCode>")
    docs.append(("13_ubl_taxtotal_doble.xml", x,
                 [truth(em, YO, "TCB-11-2026-778812", "2026-11-02", [(21, 60.0, 12.6)], 72.6, "telefonia_internet")]))

    # 14 UBL 2.3 withholding (IRPF 15 %), professional
    s = dni(40887123)
    em = {"nombre": "Pere Soler Masó", "nif": s}
    wh = ('<cac:WithholdingTaxTotal><cbc:TaxAmount currencyID="EUR">150.00</cbc:TaxAmount><cac:TaxSubtotal>'
          '<cbc:TaxableAmount currencyID="EUR">1000.00</cbc:TaxableAmount><cbc:TaxAmount currencyID="EUR">150.00</cbc:TaxAmount>'
          "<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>15</cbc:Percent><cac:TaxScheme><cbc:ID>IRPF</cbc:ID></cac:TaxScheme>"
          "</cac:TaxCategory></cac:TaxSubtotal></cac:WithholdingTaxTotal>")
    x = ubl("2026-0031", "2026-11-23", ubl_party("AccountingSupplierParty", em["nombre"], taxid="ES" + s), yo_ubl,
            f'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">210.00</cbc:TaxAmount>{ubl_sub(1000, 210, "S", 21)}</cac:TaxTotal>'
            + wh, mon(1000, 1000, 1210, 1060), ubl_line(1, "Asesoramiento fiscal y contable (noviembre)", 1000))
    docs.append(("14_ubl_retencion_irpf.xml", x,
                 [truth(em, YO, "2026-0031", "2026-11-23", [(21, 1000.0, 210.0)], 1060.0, "servicios_profesionales",
                        irpf={"tipo": 15.0, "importe": 150.0})]))
    docs += build_cii_docs()
    return docs


# ---- CII: Factur-X / ZUGFeRD / XRechnung (written after the CII reader existed; see the docstring) ----
CII_NS = ('xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" '
          'xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" '
          'xmlns:qdt="urn:un:unece:uncefact:data:standard:QualifiedDataType:100" '
          'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"')


def cii_party(tag, nombre, va=None, fc=None, legal=None, pais="ES"):
    lo = f'<ram:SpecifiedLegalOrganization><ram:ID schemeID="0002">{legal}</ram:ID></ram:SpecifiedLegalOrganization>' if legal else ""
    regs = "".join(f'<ram:SpecifiedTaxRegistration><ram:ID schemeID="{k}">{v}</ram:ID></ram:SpecifiedTaxRegistration>'
                   for k, v in (("FC", fc), ("VA", va)) if v)
    return (f"<ram:{tag}><ram:Name>{nombre}</ram:Name>{lo}<ram:PostalTradeAddress><ram:PostcodeCode>17600</ram:PostcodeCode>"
            f"<ram:LineOne>Calle 1</ram:LineOne><ram:CityName>Ciudad</ram:CityName><ram:CountryID>{pais}</ram:CountryID>"
            f"</ram:PostalTradeAddress>{regs}</ram:{tag}>")


def cii_tax(base, tax, cat, pct, reason=None):
    r = f"<ram:ExemptionReason>{reason}</ram:ExemptionReason>" if reason else ""
    return (f"<ram:ApplicableTradeTax><ram:CalculatedAmount>{tax:.2f}</ram:CalculatedAmount><ram:TypeCode>VAT</ram:TypeCode>"
            f"{r}<ram:BasisAmount>{base:.2f}</ram:BasisAmount><ram:CategoryCode>{cat}</ram:CategoryCode>"
            f"<ram:RateApplicablePercent>{pct:.2f}</ram:RateApplicablePercent></ram:ApplicableTradeTax>")


def cii_line(i, desc, amount, cat="S", pct=21):
    return (f"<ram:IncludedSupplyChainTradeLineItem><ram:AssociatedDocumentLineDocument><ram:LineID>{i}</ram:LineID>"
            f"</ram:AssociatedDocumentLineDocument><ram:SpecifiedTradeProduct><ram:Name>{desc}</ram:Name>"
            f"</ram:SpecifiedTradeProduct><ram:SpecifiedLineTradeAgreement><ram:NetPriceProductTradePrice><ram:ChargeAmount>"
            f"{amount:.2f}</ram:ChargeAmount></ram:NetPriceProductTradePrice></ram:SpecifiedLineTradeAgreement>"
            f'<ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode="C62">1</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>'
            f"<ram:SpecifiedLineTradeSettlement><ram:ApplicableTradeTax><ram:TypeCode>VAT</ram:TypeCode><ram:CategoryCode>{cat}"
            f"</ram:CategoryCode><ram:RateApplicablePercent>{pct:.2f}</ram:RateApplicablePercent></ram:ApplicableTradeTax>"
            f"<ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>{amount:.2f}</ram:LineTotalAmount>"
            f"</ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement>"
            f"</ram:IncludedSupplyChainTradeLineItem>")


def cii(guideline, num, code, fecha, seller, buyer, lines, taxes, summ, extra_sett="", ref=""):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<rsm:CrossIndustryInvoice {CII_NS}><rsm:ExchangedDocumentContext>'
            f"<ram:GuidelineSpecifiedDocumentContextParameter><ram:ID>{guideline}</ram:ID>"
            f"</ram:GuidelineSpecifiedDocumentContextParameter></rsm:ExchangedDocumentContext><rsm:ExchangedDocument>"
            f"<ram:ID>{num}</ram:ID><ram:TypeCode>{code}</ram:TypeCode><ram:IssueDateTime>"
            f'<udt:DateTimeString format="102">{fecha.replace("-", "")}</udt:DateTimeString></ram:IssueDateTime>'
            f"<ram:IncludedNote><ram:Content>Merci pour votre confiance</ram:Content></ram:IncludedNote></rsm:ExchangedDocument>"
            f"<rsm:SupplyChainTradeTransaction>{lines}<ram:ApplicableHeaderTradeAgreement>"
            f"<ram:BuyerReference>PED-7781</ram:BuyerReference>{seller}{buyer}</ram:ApplicableHeaderTradeAgreement>"
            f"<ram:ApplicableHeaderTradeDelivery/><ram:ApplicableHeaderTradeSettlement>"
            f"<ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>{extra_sett}{taxes}"
            f"<ram:SpecifiedTradePaymentTerms><ram:DueDateDateTime><udt:DateTimeString format=\"102\">20261215"
            f"</udt:DateTimeString></ram:DueDateDateTime></ram:SpecifiedTradePaymentTerms>"
            f"<ram:SpecifiedTradeSettlementHeaderMonetarySummation>{summ}</ram:SpecifiedTradeSettlementHeaderMonetarySummation>"
            f"{ref}</ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>")


def summ(lines, basis, tax, grand, due=None, allowance=None, prepaid=None):
    a = f"<ram:AllowanceTotalAmount>{allowance:.2f}</ram:AllowanceTotalAmount>" if allowance else ""
    p = f"<ram:TotalPrepaidAmount>{prepaid:.2f}</ram:TotalPrepaidAmount>" if prepaid else ""
    return (f"<ram:LineTotalAmount>{lines:.2f}</ram:LineTotalAmount>{a}<ram:TaxBasisTotalAmount>{basis:.2f}"
            f'</ram:TaxBasisTotalAmount><ram:TaxTotalAmount currencyID="EUR">{tax:.2f}</ram:TaxTotalAmount>'
            f"<ram:GrandTotalAmount>{grand:.2f}</ram:GrandTotalAmount>{p}<ram:DuePayableAmount>"
            f"{(grand if due is None else due):.2f}</ram:DuePayableAmount>")


def pdf(xml: str, visibles: list[str], nombre="factur-x.xml") -> bytes:
    from facturalocal.facturae import build_facturx_pdf
    return build_facturx_pdf({}, xml=xml.encode("utf-8"), visibles=visibles, nombre=nombre)


def build_cii_docs():
    docs = []
    yo_cii = cii_party("BuyerTradeParty", YO["nombre"], va="ES" + YO["nif"])
    ef = "urn:cen.eu:en16931:2017"

    # 15 Factur-X EN 16931 from a French supplier: header allowance, reverse charge (AE), French visible layout
    em = {"nombre": "Papeterie Lumière SARL", "nif": "FR83404833048"}
    allow = ("<ram:SpecifiedTradeAllowanceCharge><ram:ChargeIndicator><udt:Indicator>false</udt:Indicator>"
             "</ram:ChargeIndicator><ram:ActualAmount>60.00</ram:ActualAmount><ram:Reason>Remise 5 %</ram:Reason>"
             "<ram:CategoryTradeTax><ram:TypeCode>VAT</ram:TypeCode><ram:CategoryCode>AE</ram:CategoryCode>"
             "<ram:RateApplicablePercent>0.00</ram:RateApplicablePercent></ram:CategoryTradeTax></ram:SpecifiedTradeAllowanceCharge>")
    x = cii(ef, "FA-2026-00877", "380", "2026-11-12",
            cii_party("SellerTradeParty", em["nombre"], va=em["nif"], legal="40483304800021", pais="FR"), yo_cii,
            cii_line(1, "Papier couché 135 g 70x100 (palette)", 1200, "AE", 0),
            cii_tax(1140, 0, "AE", 0, "Autoliquidation"), summ(1200, 1140, 0, 1140, allowance=60), extra_sett=allow)
    vis = ["PAPETERIE LUMIÈRE SARL", "12 rue des Imprimeurs, 69002 Lyon", "TVA intracom. : FR83404833048", "",
           "FACTURE N° FA-2026-00877", "Date : 12/11/2026", "Client : Taller Gràfic Empordà, S.L. (ESB17563420)", "",
           "Papier couché 135 g 70x100 (palette)        1 200,00 €", "Remise 5 %                                   -60,00 €",
           "", "Total HT                                     1 140,00 €", "TVA 0 % - autoliquidation (art. 196 dir. 2006/112)",
           "Total TTC                                    1 140,00 €", "Net à payer                                  1 140,00 €"]
    docs.append(("15_facturx_francia_remise.pdf", pdf(x, vis),
                 [truth(em, YO, "FA-2026-00877", "2026-11-12", [(0, 1140.0, 0.0)], 1140.0, "compras_mercaderias")]))

    # 16 ZUGFeRD 2.1 from a German supplier: FC + VA registrations, intra-EU (K), prepayment, German visible layout
    em = {"nombre": "Druckmaschinen Service Fiktiv GmbH", "nif": "DE123456789"}
    x = cii("urn:cen.eu:en16931:2017#conformant#urn:zugferd.de:2p1:extended", "2026-11-0093", "380", "2026-11-10",
            cii_party("SellerTradeParty", em["nombre"], va=em["nif"], fc="201/113/40209", pais="DE"), yo_cii,
            cii_line(1, "Wartung Heidelberg SM 52 (Servicetechniker, 2 Tage)", 1980, "K", 0)
            + cii_line(2, "Ersatzteil Greiferwelle", 400, "K", 0),
            cii_tax(2380, 0, "K", 0, "Innergemeinschaftliche Lieferung"), summ(2380, 2380, 0, 2380, due=1880, prepaid=500))
    vis = ["Druckmaschinen Service Fiktiv GmbH · Industriestr. 5 · 69115 Heidelberg", "USt-IdNr.: DE123456789",
           "Steuernummer: 201/113/40209", "", "RECHNUNG", "Rechnungsnummer: 2026-11-0093", "Rechnungsdatum: 10.11.2026", "",
           "Pos. Bezeichnung                                   Betrag", "1    Wartung Heidelberg SM 52             1.980,00 EUR",
           "2    Ersatzteil Greiferwelle                400,00 EUR", "", "Nettobetrag                            2.380,00 EUR",
           "Umsatzsteuer 0 % (Steuerschuldnerschaft des Leistungsempfängers)", "Rechnungsbetrag                        2.380,00 EUR",
           "abzgl. Anzahlung vom 15.10.2026         -500,00 EUR", "Zahlbetrag                             1.880,00 EUR"]
    docs.append(("16_zugferd21_alemania_anzahlung.pdf", pdf(x, vis, "zugferd-invoice.xml"),
                 [truth(em, YO, "2026-11-0093", "2026-11-10", [(0, 2380.0, 0.0)], 2380.0, "reparaciones_mantenimiento")]))

    # 17 Factur-X MINIMUM from a Spanish supplier (no lines, no tax rows: only totals)
    s = cif("B", "1756789")
    em = {"nombre": "Agència de Comunicació Fictícia, S.L.", "nif": s}
    x = cii("urn:factur-x.eu:1p0:minimum", "AC-26/118", "380", "2026-11-18",
            cii_party("SellerTradeParty", em["nombre"], va="ES" + s), cii_party("BuyerTradeParty", YO["nombre"]),
            "", "", summ(450, 450, 94.5, 544.5).replace("<ram:LineTotalAmount>450.00</ram:LineTotalAmount>", ""))
    vis = ["Agència de Comunicació Fictícia, S.L. - NIF " + s, "", "FACTURA AC-26/118    Fecha 18/11/2026",
           "Cliente: Taller Gràfic Empordà, S.L. - B17563420", "", "Gestión de redes sociales (noviembre)      450,00",
           "", "Base imponible  450,00", "IVA 21 %         94,50", "TOTAL           544,50 €"]
    docs.append(("17_facturx_minimum_es.pdf", pdf(x, vis),
                 [truth(em, YO, "AC-26/118", "2026-11-18", [(21, 450.0, 94.5)], 544.5, "publicidad_marketing")]))

    # 18 ZUGFeRD 1.0 (CrossIndustryDocument, older names), software subscription, reverse charge
    em = {"nombre": "Cloud Satz Fiktiv GmbH", "nif": "DE298765431"}
    x = ('<?xml version="1.0" encoding="UTF-8"?>\n<rsm:CrossIndustryDocument xmlns:rsm="urn:ferd:CrossIndustryDocument:invoice:1p0" '
         'xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:12" '
         'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:15">'
         "<rsm:SpecifiedExchangedDocumentContext><ram:GuidelineSpecifiedDocumentContextParameter><ram:ID>"
         "urn:ferd:CrossIndustryDocument:invoice:1p0:comfort</ram:ID></ram:GuidelineSpecifiedDocumentContextParameter>"
         "</rsm:SpecifiedExchangedDocumentContext><rsm:HeaderExchangedDocument><ram:ID>CS-2026-55102</ram:ID>"
         "<ram:Name>RECHNUNG</ram:Name><ram:TypeCode>380</ram:TypeCode><ram:IssueDateTime>"
         '<udt:DateTimeString format="102">20261101</udt:DateTimeString></ram:IssueDateTime></rsm:HeaderExchangedDocument>'
         "<rsm:SpecifiedSupplyChainTradeTransaction><ram:ApplicableSupplyChainTradeAgreement><ram:SellerTradeParty>"
         f"<ram:Name>{em['nombre']}</ram:Name><ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">{em['nif']}</ram:ID>"
         "</ram:SpecifiedTaxRegistration></ram:SellerTradeParty><ram:BuyerTradeParty>"
         f"<ram:Name>{YO['nombre']}</ram:Name><ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">ES{YO['nif']}</ram:ID>"
         "</ram:SpecifiedTaxRegistration></ram:BuyerTradeParty></ram:ApplicableSupplyChainTradeAgreement>"
         "<ram:ApplicableSupplyChainTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>"
         '<ram:ApplicableTradeTax><ram:CalculatedAmount currencyID="EUR">0.00</ram:CalculatedAmount><ram:TypeCode>VAT</ram:TypeCode>'
         '<ram:BasisAmount currencyID="EUR">49.00</ram:BasisAmount><ram:CategoryCode>AE</ram:CategoryCode>'
         "<ram:ApplicablePercent>0.00</ram:ApplicablePercent></ram:ApplicableTradeTax>"
         '<ram:SpecifiedTradeSettlementMonetarySummation><ram:LineTotalAmount currencyID="EUR">49.00</ram:LineTotalAmount>'
         '<ram:TaxBasisTotalAmount currencyID="EUR">49.00</ram:TaxBasisTotalAmount><ram:TaxTotalAmount currencyID="EUR">0.00'
         '</ram:TaxTotalAmount><ram:GrandTotalAmount currencyID="EUR">49.00</ram:GrandTotalAmount>'
         "</ram:SpecifiedTradeSettlementMonetarySummation></ram:ApplicableSupplyChainTradeSettlement>"
         "<ram:IncludedSupplyChainTradeLineItem><ram:SpecifiedSupplyChainTradeSettlement>"
         '<ram:SpecifiedTradeSettlementMonetarySummation><ram:LineTotalAmount currencyID="EUR">49.00</ram:LineTotalAmount>'
         "</ram:SpecifiedTradeSettlementMonetarySummation></ram:SpecifiedSupplyChainTradeSettlement><ram:SpecifiedTradeProduct>"
         "<ram:Name>Satz-Software Abo Pro (Monat 11/2026)</ram:Name></ram:SpecifiedTradeProduct>"
         "</ram:IncludedSupplyChainTradeLineItem></rsm:SpecifiedSupplyChainTradeTransaction></rsm:CrossIndustryDocument>")
    vis = ["Cloud Satz Fiktiv GmbH - USt-IdNr. DE298765431", "Rechnung CS-2026-55102 vom 01.11.2026", "",
           "Satz-Software Abo Pro (Monat 11/2026)      49,00 €", "Reverse Charge - Steuerschuldnerschaft des Leistungsempfängers",
           "Gesamtbetrag                               49,00 €"]
    docs.append(("18_zugferd10_suscripcion.pdf", pdf(x, vis, "ZUGFeRD-invoice.xml"),
                 [truth(em, YO, "CS-2026-55102", "2026-11-01", [(0, 49.0, 0.0)], 49.0, "software_suscripciones")]))

    # 19 XRechnung-style CII credit note (381, positive amounts) from a Spanish supplier, as a bare .xml
    s = cif("B", "1765432")
    em = {"nombre": "Distribucions Paperes Alt Empordà, S.L.", "nif": s}
    x = cii("urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0", "AB26-0012", "381", "2026-11-24",
            cii_party("SellerTradeParty", em["nombre"], va="ES" + s), yo_cii,
            cii_line(1, "Abono por rappel anual de compras", 150), cii_tax(150, 31.5, "S", 21),
            summ(150, 150, 31.5, 181.5),
            ref="<ram:InvoiceReferencedDocument><ram:IssuerAssignedID>FV26-0091</ram:IssuerAssignedID></ram:InvoiceReferencedDocument>")
    docs.append(("19_cii_abono_381.xml", x,
                 [truth(em, YO, "AB26-0012", "2026-11-24", [(21, -150.0, -31.5)], -181.5, "compras_mercaderias",
                        tipo="rectificativa")]))

    # 20 Irish SaaS, English number format in the visible PDF
    em = {"nombre": "Fictional Layout Cloud Ltd", "nif": "IE6388047V"}
    x = cii(ef, "INV-0045821", "380", "2026-11-05",
            cii_party("SellerTradeParty", em["nombre"], va=em["nif"], pais="IE"), yo_cii,
            cii_line(1, "Team plan, 12 seats, annual", 1234.2, "AE", 0), cii_tax(1234.2, 0, "AE", 0, "Reverse charge"),
            summ(1234.2, 1234.2, 0, 1234.2))
    vis = ["Fictional Layout Cloud Ltd, 1 Harbour Square, Dublin 2", "VAT IE6388047V", "", "INVOICE INV-0045821",
           "Date: 5 Nov 2026", "Bill to: Taller Grafic Emporda, S.L. - VAT ESB17563420", "",
           "Team plan, 12 seats, annual                €1,234.20", "VAT 0% (reverse charge)                         €0.00",
           "Total due                                  €1,234.20"]
    docs.append(("20_facturx_irlanda_formato_ingles.pdf", pdf(x, vis),
                 [truth(em, YO, "INV-0045821", "2026-11-05", [(0, 1234.2, 0.0)], 1234.2, "software_suscripciones")]))

    # 21 the visible PDF was edited after issue (total 1.512,50 printed; XML says 1.512,05): values from XML + review
    s = cif("B", "1778901")
    em = {"nombre": "Climatització Empordà Fictícia, S.L.", "nif": s}
    x = cii(ef, "CE-2026-301", "380", "2026-11-21", cii_party("SellerTradeParty", em["nombre"], va="ES" + s), yo_cii,
            cii_line(1, "Mantenimiento anual equipos de climatización", 1249.63), cii_tax(1249.63, 262.42, "S", 21),
            summ(1249.63, 1249.63, 262.42, 1512.05))
    vis = ["Climatització Empordà Fictícia, S.L. - NIF " + s, "FACTURA CE-2026-301 - 21/11/2026", "",
           "Mantenimiento anual equipos de climatización     1.249,63", "Base imponible 1.249,63", "IVA 21% 262,42",
           "TOTAL 1.512,50 €"]
    t21 = truth(em, YO, "CE-2026-301", "2026-11-21", [(21, 1249.63, 262.42)], 1512.05, "reparaciones_mantenimiento")
    t21["_meta"]["revision_esperada"] = "pdf_xml_distintos"
    docs.append(("21_facturx_pdf_retocado.pdf", pdf(x, vis), [t21]))
    return docs


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, x, truths in build():
        (OUT / name).write_bytes(x if isinstance(x, bytes) else x.encode("utf-8"))
        rows.append({"id": name, "archivo": f"eval/efacturas_terceros/{name}", "truths": truths})
    with open(ROOT / "eval" / "efacturas_terceros.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} archivos, {sum(len(r['truths']) for r in rows)} facturas → {OUT}")


if __name__ == "__main__":
    main()
