"""Structured e-invoices → text: Facturae (Spanish format, 3.2 / 3.2.1 / 3.2.2, as used by FACe), UBL 2.x
Invoice / CreditNote (Peppol, also accepted for Spanish B2B e-invoicing) and UN/CEFACT CII (the XML inside
Factur-X / ZUGFeRD PDFs and XRechnung; see ingest.pdf_xml_adjunto).

Every <Invoice> in the file is rendered as a short canonical Spanish text that the rules engine reads exactly
(same labels it already handles), so validation, classification, duplicates and exports work unchanged.
Several invoices in one file become several pages (split with `dividir`, like a scanned batch).

Safety: the file is parsed with the standard library after rejecting any DOCTYPE / ENTITY declaration
(no entity expansion, no external resources). Namespaces are ignored (local names only).
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat


class FacturaeError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(el, *path):
    cur = el
    for name in path:
        if cur is None:
            return None
        cur = next((c for c in cur if _local(c.tag) == name), None)
    return cur


def _children(el, name):
    return [c for c in (el if el is not None else []) if _local(c.tag) == name]


def _text(el, *path) -> str | None:
    n = _child(el, *path) if path else el
    if n is None or n.text is None:
        return None
    return n.text.strip() or None


def _num(el, *path) -> float | None:
    t = _text(el, *path)
    if t is not None and "," in t and "." not in t:  # tolerate "21,00"
        t = t.replace(",", ".")
    try:
        return round(float(t), 2) if t is not None else None
    except ValueError:
        return None


def _reject_dtd(data: bytes) -> None:
    """Refuse any DOCTYPE / ENTITY declaration whatever the encoding (UTF-16 included): expat reports them."""
    def no(*_a):
        raise FacturaeError("XML con DOCTYPE/ENTITY: no se procesa por seguridad")
    p = expat.ParserCreate()
    p.StartDoctypeDeclHandler = no
    p.EntityDeclHandler = no
    try:
        p.Parse(data, True)
    except expat.ExpatError as e:
        raise FacturaeError(f"XML ilegible: {e}") from e


def _es(v: float | None) -> str:
    if v is None:
        return ""
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if v < 0 else "") + s


def _party(p) -> dict:
    if p is None:
        return {"nif": None, "nombre": None}
    nif = _text(p, "TaxIdentification", "TaxIdentificationNumber")
    le, ind = _child(p, "LegalEntity"), _child(p, "Individual")
    if le is not None:
        nombre = _text(le, "CorporateName") or _text(le, "TradeName")
    elif ind is not None:
        nombre = " ".join(x for x in (_text(ind, "Name"), _text(ind, "FirstSurname"), _text(ind, "SecondSurname")) if x)
    else:
        nombre = None
    return {"nif": nif, "nombre": nombre}


def parse(data: bytes) -> list[dict]:
    """Facturae XML → list of invoices as plain dicts (amounts as printed in the file)."""
    _reject_dtd(data)
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise FacturaeError(f"XML ilegible: {e}") from e
    if _local(root.tag) in ("Invoice", "CreditNote") and "ubl" in (root.tag or "").lower():
        return [_parse_ubl(root)]
    if _local(root.tag) in ("CrossIndustryInvoice", "CrossIndustryDocument"):  # CII (Factur-X / ZUGFeRD 1-2 / XRechnung)
        return [_parse_cii(root)]
    if _local(root.tag) != "Facturae":
        raise FacturaeError("el XML no es una factura electrónica Facturae, UBL ni CII")
    seller = _party(_child(root, "Parties", "SellerParty"))
    buyer = _party(_child(root, "Parties", "BuyerParty"))
    out = []
    for inv in _children(_child(root, "Invoices"), "Invoice"):
        h = _child(inv, "InvoiceHeader")
        number, series = _text(h, "InvoiceNumber"), _text(h, "InvoiceSeriesCode")
        numero = None if number is None else (number if not series or number.startswith(series) else f"{series}-{number}")
        taxes, others = [], []
        for t in _children(_child(inv, "TaxesOutputs"), "Tax"):
            code = _text(t, "TaxTypeCode") or "01"
            if code != "01":  # 01 = IVA; 02 IPSI, 03 IGIC… are other regimes: kept apart and sent to review
                others.append({"codigo": code, "tipo": _num(t, "TaxRate"), "cuota": _num(t, "TaxAmount", "TotalAmount")})
                continue
            taxes.append({"tipo": _num(t, "TaxRate"), "base": _num(t, "TaxableBase", "TotalAmount"),
                          "cuota": _num(t, "TaxAmount", "TotalAmount"),
                          "re_tipo": _num(t, "EquivalenceSurcharge"),
                          "re": _num(t, "EquivalenceSurchargeAmount", "TotalAmount")})
        withheld = [{"tipo": _num(t, "TaxRate"), "importe": _num(t, "TaxAmount", "TotalAmount")}
                    for t in _children(_child(inv, "TaxesWithheld"), "Tax")]
        tot = _child(inv, "InvoiceTotals")
        items = [{"descripcion": _text(li, "ItemDescription"), "importe": _num(li, "GrossAmount") or _num(li, "TotalCost")}
                 for li in _children(_child(inv, "Items"), "InvoiceLine")]
        iva = round(sum(t["cuota"] or 0 for t in taxes), 2)
        re_ = round(sum(t["re"] or 0 for t in taxes), 2)
        sup = _num(tot, "TotalReimbursableExpenses")
        inv_total = _num(tot, "InvoiceTotal")
        out.append({
            "otros_impuestos": others,
            "emisor": seller, "receptor": buyer, "numero": numero,
            "fecha": _text(inv, "InvoiceIssueData", "IssueDate"),
            "rectificativa": _child(h, "Corrective") is not None or (_text(h, "InvoiceClass") or "OO") in ("OR", "CR"),
            "rectifica": _text(h, "Corrective", "InvoiceNumber"),
            "impuestos": taxes, "retenciones": withheld, "lineas": items,
            # TotalTaxOutputs includes recargo (and other taxes): the IVA cuota is the sum of the IVA rows.
            # InvoiceTotal excludes reimbursable expenses (suplidos); FacturaLocal's total includes them.
            "base": _num(tot, "TotalGrossAmountBeforeTaxes"), "cuota": iva if taxes else None, "re": re_,
            "retenido": _num(tot, "TotalTaxesWithheld"), "suplidos": sup,
            "total": round(inv_total + (sup or 0), 2) if inv_total is not None else None,
            "moneda": _text(inv, "InvoiceIssueData", "InvoiceCurrencyCode") or "EUR",
        })
    if not out:
        raise FacturaeError("el XML Facturae no contiene facturas")
    return out


def _ubl_party(p) -> dict:
    party = _child(p, "Party")
    # VAT number first, then the legal-entity id; PartyIdentification is often a GLN / DIR3 / internal code, so it is
    # used only when it looks like a tax id (not a 13-14 digit GLN, no GLN/DUNS scheme)
    pid = _child(party, "PartyIdentification", "ID")
    pid_val = _text(pid) if pid is not None else None
    if pid_val and (pid.get("schemeID") in ("0088", "0060", "0130", "0192") or re.fullmatch(r"\d{13,14}", pid_val)):
        pid_val = None
    nif = _text(party, "PartyTaxScheme", "CompanyID") or _text(party, "PartyLegalEntity", "CompanyID") or pid_val
    if nif and nif[:2].upper() == "ES":
        nif = nif[2:]
    nombre = _text(party, "PartyLegalEntity", "RegistrationName") or _text(party, "PartyName", "Name")
    return {"nif": nif, "nombre": nombre}


def _parse_ubl(root) -> dict:
    credit = _local(root.tag) == "CreditNote"
    # credit notes print positive amounts; some ERPs already write them negative: never flip those back
    sign = -1 if credit and (_num(_child(root, "LegalMonetaryTotal"), "TaxInclusiveAmount") or 0) >= 0 else 1
    taxes = []
    for tt in _children(root, "TaxTotal"):
        for st in _children(tt, "TaxSubtotal"):
            cat = _child(st, "TaxCategory")
            if (_text(cat, "TaxScheme", "ID") or "VAT").upper() not in ("VAT", "IVA"):
                continue
            taxes.append({"tipo": _num(cat, "Percent") or 0.0, "base": sign * (_num(st, "TaxableAmount") or 0.0),
                          "cuota": sign * (_num(st, "TaxAmount") or 0.0), "re_tipo": None, "re": None})
    withheld = []
    for wt in _children(root, "WithholdingTaxTotal"):  # UBL 2.3 (IRPF)
        st = _child(wt, "TaxSubtotal")
        withheld.append({"tipo": _num(st, "TaxCategory", "Percent") if st is not None else None,
                         "importe": sign * (_num(wt, "TaxAmount") or 0.0)})
    mt = _child(root, "LegalMonetaryTotal")
    base = _num(mt, "TaxExclusiveAmount")
    incl = _num(mt, "TaxInclusiveAmount")
    if _text(root, "ID") is None or incl is None:
        raise FacturaeError("documento UBL sin número o sin importe total")
    # amounts in document sign (credit notes print positives): withholding takes the sign of the base
    doc_sign = -1 if sign * (base if base is not None else incl) < 0 else 1
    ret = round(sum(abs(w["importe"] or 0) for w in withheld), 2)
    for w in withheld:
        w["importe"] = doc_sign * abs(w["importe"] or 0)
    lines = [{"descripcion": _text(li, "Item", "Name") or _text(li, "Item", "Description"),
              "importe": sign * (_num(li, "LineExtensionAmount") or 0.0)}
             for li in _children(root, "CreditNoteLine" if credit else "InvoiceLine")]
    return {"emisor": _ubl_party(_child(root, "AccountingSupplierParty")),
            "receptor": _ubl_party(_child(root, "AccountingCustomerParty")),
            "numero": _text(root, "ID"), "fecha": _text(root, "IssueDate"),
            "rectificativa": credit, "rectifica": _text(root, "BillingReference", "InvoiceDocumentReference", "ID"),
            "impuestos": taxes, "retenciones": withheld, "lineas": lines,
            "base": sign * base if base is not None else None,
            "cuota": round(sum(t["cuota"] for t in taxes), 2) if taxes else None, "re": 0.0,
            "retenido": ret, "suplidos": None, "otros_impuestos": [],
            "total": round(sign * incl - doc_sign * ret, 2),
            "moneda": _text(root, "DocumentCurrencyCode") or "EUR"}


def _cii_party(p) -> dict:
    if p is None:
        return {"nif": None, "nombre": None}
    regs = {(r.get("schemeID") or "").upper(): _text(r) for r in
            (_child(x, "ID") for x in _children(p, "SpecifiedTaxRegistration")) if r is not None}
    nif = regs.get("VA") or regs.get("FC") or next((v for v in regs.values() if v), None)
    if nif is None:  # legal registration (SIREN/SIRET, NIF…) only when there is no tax registration
        nif = _text(p, "SpecifiedLegalOrganization", "ID")
    if nif and nif[:2].upper() == "ES":
        nif = nif[2:]
    return {"nif": nif, "nombre": _text(p, "Name") or _text(p, "SpecifiedLegalOrganization", "TradingBusinessName")}


def _cii_date(el) -> str | None:
    t = _text(el, "DateTimeString")
    if t and len(t) == 8 and t.isdigit():  # format 102 = YYYYMMDD
        return f"{t[:4]}-{t[4:6]}-{t[6:]}"
    return t


def _first(el, *names):
    return next((c for c in (_child(el, n) for n in names) if c is not None), None)


def _parse_cii(root) -> dict:
    # CII D16B (ZUGFeRD 2.x, Factur-X, XRechnung) and the older ZUGFeRD 1.0 names (CrossIndustryDocument)
    doc = _first(root, "ExchangedDocument", "HeaderExchangedDocument")
    tx = _first(root, "SupplyChainTradeTransaction", "SpecifiedSupplyChainTradeTransaction")
    agr = _first(tx, "ApplicableHeaderTradeAgreement", "ApplicableSupplyChainTradeAgreement")
    sett = _first(tx, "ApplicableHeaderTradeSettlement", "ApplicableSupplyChainTradeSettlement")
    code = _text(doc, "TypeCode") or "380"
    credit = code in ("381", "261", "262", "396", "532")  # credit notes: amounts printed positive (EN 16931)…
    cur = _text(sett, "InvoiceCurrencyCode") or "EUR"
    ms = _first(sett, "SpecifiedTradeSettlementHeaderMonetarySummation", "SpecifiedTradeSettlementMonetarySummation")
    sign = -1 if credit and (_num(ms, "GrandTotalAmount") or 0) >= 0 else 1  # …but some ERPs already write them negative
    taxes = []
    for t in _children(sett, "ApplicableTradeTax"):
        if (_text(t, "TypeCode") or "VAT").upper() != "VAT":
            continue
        rate = _num(t, "RateApplicablePercent")
        taxes.append({"tipo": rate if rate is not None else (_num(t, "ApplicablePercent") or 0.0), "base": sign * (_num(t, "BasisAmount") or 0.0),
                      "cuota": sign * (_num(t, "CalculatedAmount") or 0.0), "re_tipo": None, "re": None})
    # TaxTotalAmount may be repeated in the tax currency: take the one in the invoice currency
    tta = [x for x in _children(ms, "TaxTotalAmount")]
    tt = next((x for x in tta if (x.get("currencyID") or cur) == cur), tta[0] if tta else None)
    base, total = _num(ms, "TaxBasisTotalAmount"), _num(ms, "GrandTotalAmount")
    numero = _text(doc, "ID")
    if numero is None or total is None:
        raise FacturaeError("documento CII sin número o sin importe total")
    lines = []
    for li in _children(tx, "IncludedSupplyChainTradeLineItem"):
        ls = _first(li, "SpecifiedLineTradeSettlement", "SpecifiedSupplyChainTradeSettlement")
        amt = _num(_first(ls, "SpecifiedTradeSettlementLineMonetarySummation", "SpecifiedTradeSettlementMonetarySummation"),
                   "LineTotalAmount")
        lines.append({"descripcion": _text(li, "SpecifiedTradeProduct", "Name"), "importe": sign * (amt or 0.0)})
    cuota = round(sum(t["cuota"] for t in taxes), 2) if taxes else (sign * _num(tt) if tt is not None and _num(tt) is not None else None)
    return {"emisor": _cii_party(_child(agr, "SellerTradeParty")), "receptor": _cii_party(_child(agr, "BuyerTradeParty")),
            "numero": numero, "fecha": _cii_date(_child(doc, "IssueDateTime")),
            "rectificativa": credit or code == "384", "rectifica": _text(sett, "InvoiceReferencedDocument", "IssuerAssignedID"),
            "impuestos": taxes, "retenciones": [], "lineas": lines,
            "base": sign * base if base is not None else None, "cuota": cuota, "re": 0.0, "retenido": 0.0,
            "suplidos": None, "otros_impuestos": [], "total": sign * total, "moneda": cur}


def render_text(inv: dict) -> str:
    """Canonical text for the rules engine (labels it reads exactly)."""
    e, r = inv["emisor"], inv["receptor"]
    try:
        fecha = dt.date.fromisoformat(inv["fecha"]).strftime("%d/%m/%Y") if inv.get("fecha") else ""
    except ValueError:
        fecha = inv.get("fecha") or ""
    L = ["FACTURA RECTIFICATIVA" if inv["rectificativa"] else "FACTURA", "(factura electrónica)",
         f"Emisor: {e['nombre'] or ''} - NIF {e['nif'] or ''}",
         f"Cliente: {r['nombre'] or ''} - NIF {r['nif'] or ''}",
         f"Número de factura: {inv['numero'] or ''}", f"Fecha de expedición: {fecha}"]
    if inv.get("rectifica"):
        L.append(f"Rectifica la factura {inv['rectifica']}")
    L.append("")
    for li in inv["lineas"][:40]:
        if li["descripcion"]:
            L.append(f"{li['descripcion'][:70]}    {_es(li['importe'])}")
    L.append("")
    taxes = inv["impuestos"]
    for t in taxes:
        if t.get("tipo") is None:
            continue
        L.append(f"Base {t['tipo']:g}%: {_es(t['base'])}   IVA {t['tipo']:g}%: {_es(t['cuota'])}")
    for o in inv.get("otros_impuestos") or []:
        L.append(f"Otro impuesto (código {o['codigo']}) {o['tipo'] or 0:g}%: {_es(o['cuota'])}")
    base = inv["base"] if inv["base"] is not None else round(sum(t["base"] or 0 for t in taxes), 2)
    cuota = inv["cuota"] if inv["cuota"] is not None else round(sum(t["cuota"] or 0 for t in taxes), 2)
    L.append(f"Base imponible: {_es(base)}")
    L.append(f"Total IVA: {_es(cuota)}")
    re_total = round(sum(t["re"] or 0 for t in taxes), 2)
    if re_total:
        L.append(f"Recargo de equivalencia: {_es(re_total)}")
    for w in inv["retenciones"]:
        if w["importe"]:
            L.append(f"Retención IRPF {w['tipo'] or 0:g}%: -{_es(abs(w['importe']))}")
    if inv.get("suplidos"):
        L.append(f"Suplidos: {_es(inv['suplidos'])}")
    L.append(f"Total factura: {_es(inv['total'])} {inv.get('moneda') or 'EUR'}")
    return "\n".join(L) + "\n"


def build_xml(t: dict) -> bytes:
    """Ground-truth dict (synthetic generator format) → Facturae 3.2.2 XML. Used for tests, samples and evaluation."""
    def party(tag, p):
        return (f"<{tag}><TaxIdentification><PersonTypeCode>J</PersonTypeCode><ResidenceTypeCode>R</ResidenceTypeCode>"
                f"<TaxIdentificationNumber>{p.get('nif') or ''}</TaxIdentificationNumber></TaxIdentification>"
                f"<LegalEntity><CorporateName>{_x(p.get('nombre') or '')}</CorporateName></LegalEntity></{tag}>")
    rows = t.get("desglose_iva") or []
    re_total = t.get("recargo_equivalencia") or 0.0
    std = {21.0: 5.2, 10.0: 1.4, 4.0: 0.5}
    re_rows = [round((r["base"] or 0) * std.get(r["tipo"], 0) / 100, 2) for r in rows]
    if re_total and abs(sum(re_rows) - re_total) > 0.02:  # not the standard split: all on the first row
        re_rows = [re_total] + [0.0] * (len(rows) - 1)
    taxes = "".join(
        f"<Tax><TaxTypeCode>01</TaxTypeCode><TaxRate>{r['tipo']:.2f}</TaxRate><TaxableBase><TotalAmount>{r['base']:.2f}"
        f"</TotalAmount></TaxableBase><TaxAmount><TotalAmount>{r['cuota']:.2f}</TotalAmount></TaxAmount>"
        + (f"<EquivalenceSurcharge>{std.get(r['tipo'], 0):.2f}</EquivalenceSurcharge><EquivalenceSurchargeAmount>"
           f"<TotalAmount>{rr:.2f}</TotalAmount></EquivalenceSurchargeAmount>" if re_total and rr else "")
        + "</Tax>" for r, rr in zip(rows, re_rows))
    irpf = t.get("retencion_irpf")
    withheld = (f"<TaxesWithheld><Tax><TaxTypeCode>04</TaxTypeCode><TaxRate>{(irpf.get('tipo') or 0):.2f}</TaxRate>"
                f"<TaxableBase><TotalAmount>{t['base_imponible']:.2f}</TotalAmount></TaxableBase><TaxAmount><TotalAmount>"
                f"{abs(irpf['importe']):.2f}</TotalAmount></TaxAmount></Tax></TaxesWithheld>") if irpf else ""
    lines = "".join(f"<InvoiceLine><ItemDescription>{_x(li.get('descripcion') or '')}</ItemDescription>"
                    f"<Quantity>{li.get('cantidad') or 1}</Quantity><GrossAmount>{(li.get('importe') or 0):.2f}</GrossAmount>"
                    f"</InvoiceLine>" for li in (t.get("_meta") or {}).get("lineas") or [])
    corrective = (f"<Corrective><InvoiceNumber>{_x((t.get('_meta') or {}).get('rectifica') or 'ORIG')}</InvoiceNumber>"
                  f"<ReasonCode>01</ReasonCode></Corrective>") if t.get("tipo_documento") == "rectificativa" else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<fe:Facturae xmlns:fe="http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml">'
        "<FileHeader><SchemaVersion>3.2.2</SchemaVersion><Modality>I</Modality><InvoiceIssuerType>EM</InvoiceIssuerType></FileHeader>"
        f"<Parties>{party('SellerParty', t['emisor'])}{party('BuyerParty', t.get('receptor') or {})}</Parties>"
        f"<Invoices><Invoice><InvoiceHeader><InvoiceNumber>{_x(t['numero'])}</InvoiceNumber>"
        f"<InvoiceDocumentType>FC</InvoiceDocumentType><InvoiceClass>{'OR' if corrective else 'OO'}</InvoiceClass>{corrective}"
        f"</InvoiceHeader><InvoiceIssueData><IssueDate>{t['fecha']}</IssueDate><InvoiceCurrencyCode>EUR</InvoiceCurrencyCode>"
        f"<TaxCurrencyCode>EUR</TaxCurrencyCode><LanguageName>es</LanguageName></InvoiceIssueData>"
        f"<TaxesOutputs>{taxes}</TaxesOutputs>{withheld}"
        f"<InvoiceTotals><TotalGrossAmount>{t['base_imponible']:.2f}</TotalGrossAmount>"
        f"<TotalGrossAmountBeforeTaxes>{t['base_imponible']:.2f}</TotalGrossAmountBeforeTaxes>"
        f"<TotalTaxOutputs>{t['cuota_iva'] + (t.get('recargo_equivalencia') or 0):.2f}</TotalTaxOutputs>"
        f"<TotalTaxesWithheld>{abs(irpf['importe']) if irpf else 0:.2f}</TotalTaxesWithheld>"
        f"<InvoiceTotal>{t['total']:.2f}</InvoiceTotal><TotalOutstandingAmount>{t['total']:.2f}</TotalOutstandingAmount>"
        f"<TotalExecutableAmount>{t['total']:.2f}</TotalExecutableAmount></InvoiceTotals>"
        f"<Items>{lines}</Items>"
        "</Invoice></Invoices></fe:Facturae>").encode("utf-8")


def _x(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_ubl(t: dict) -> bytes:
    """Ground-truth dict → UBL 2.1 Invoice (or CreditNote for rectificativas). For tests and evaluation."""
    credit = t.get("tipo_documento") == "rectificativa" or (t.get("total") or 0) < 0
    root, line = ("CreditNote", "CreditNoteLine") if credit else ("Invoice", "InvoiceLine")
    a = abs

    def party(tag, p):
        return (f"<cac:{tag}><cac:Party><cac:PartyName><cbc:Name>{_x(p.get('nombre') or '')}</cbc:Name></cac:PartyName>"
                f"<cac:PartyTaxScheme><cbc:CompanyID>ES{p.get('nif') or ''}</cbc:CompanyID><cac:TaxScheme><cbc:ID>VAT</cbc:ID>"
                f"</cac:TaxScheme></cac:PartyTaxScheme><cac:PartyLegalEntity><cbc:RegistrationName>{_x(p.get('nombre') or '')}"
                f"</cbc:RegistrationName></cac:PartyLegalEntity></cac:Party></cac:{tag}>")
    subs = "".join(f"<cac:TaxSubtotal><cbc:TaxableAmount currencyID=\"EUR\">{a(r['base']):.2f}</cbc:TaxableAmount>"
                   f"<cbc:TaxAmount currencyID=\"EUR\">{a(r['cuota']):.2f}</cbc:TaxAmount><cac:TaxCategory><cbc:ID>S</cbc:ID>"
                   f"<cbc:Percent>{r['tipo']:.2f}</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"
                   f"</cac:TaxCategory></cac:TaxSubtotal>" for r in t.get("desglose_iva") or [])
    irpf = t.get("retencion_irpf")
    wh = (f"<cac:WithholdingTaxTotal><cbc:TaxAmount currencyID=\"EUR\">{a(irpf['importe']):.2f}</cbc:TaxAmount>"
          f"<cac:TaxSubtotal><cbc:TaxAmount currencyID=\"EUR\">{a(irpf['importe']):.2f}</cbc:TaxAmount><cac:TaxCategory>"
          f"<cbc:Percent>{(irpf.get('tipo') or 0):.2f}</cbc:Percent><cac:TaxScheme><cbc:ID>IRPF</cbc:ID></cac:TaxScheme>"
          f"</cac:TaxCategory></cac:TaxSubtotal></cac:WithholdingTaxTotal>") if irpf else ""
    lines = "".join(f"<cac:{line}><cbc:ID>{i}</cbc:ID><cbc:LineExtensionAmount currencyID=\"EUR\">{a(li.get('importe') or 0):.2f}"
                    f"</cbc:LineExtensionAmount><cac:Item><cbc:Name>{_x(li.get('descripcion') or '')}</cbc:Name></cac:Item></cac:{line}>"
                    for i, li in enumerate((t.get("_meta") or {}).get("lineas") or [], 1))
    incl = a(t["total"]) + (a(irpf["importe"]) if irpf else 0)
    return (f'<?xml version="1.0" encoding="UTF-8"?><{root} xmlns="urn:oasis:names:specification:ubl:schema:xsd:{root}-2" '
            'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
            'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
            f"<cbc:CustomizationID>urn:cen.eu:en16931:2017</cbc:CustomizationID><cbc:ID>{_x(t['numero'])}</cbc:ID>"
            f"<cbc:IssueDate>{t['fecha']}</cbc:IssueDate><cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>"
            f"{party('AccountingSupplierParty', t['emisor'])}{party('AccountingCustomerParty', t.get('receptor') or {})}"
            f"<cac:TaxTotal><cbc:TaxAmount currencyID=\"EUR\">{a(t['cuota_iva']):.2f}</cbc:TaxAmount>{subs}</cac:TaxTotal>{wh}"
            f"<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID=\"EUR\">{a(t['base_imponible']):.2f}</cbc:LineExtensionAmount>"
            f"<cbc:TaxExclusiveAmount currencyID=\"EUR\">{a(t['base_imponible']):.2f}</cbc:TaxExclusiveAmount>"
            f"<cbc:TaxInclusiveAmount currencyID=\"EUR\">{incl:.2f}</cbc:TaxInclusiveAmount>"
            f"<cbc:PayableAmount currencyID=\"EUR\">{a(t['total']):.2f}</cbc:PayableAmount></cac:LegalMonetaryTotal>"
            f"{lines}</{root}>").encode("utf-8")


def build_cii(t: dict) -> bytes:
    """Ground-truth dict → UN/CEFACT CII (Factur-X / ZUGFeRD EN 16931 profile). Credit notes (TypeCode 381) print
    positive amounts. No IRPF or recargo (EN 16931 has no field for them). For tests and evaluation."""
    credit = t.get("tipo_documento") == "rectificativa" or (t.get("total") or 0) < 0
    a = abs

    def party(tag, p):
        nif = p.get("nif") or ""
        vat = nif if nif[:2].isalpha() else f"ES{nif}"  # foreign VAT ids already carry their country code
        return (f"<ram:{tag}><ram:Name>{_x(p.get('nombre') or '')}</ram:Name><ram:PostalTradeAddress><ram:CountryID>ES"
                f"</ram:CountryID></ram:PostalTradeAddress><ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">{vat}"
                f"</ram:ID></ram:SpecifiedTaxRegistration></ram:{tag}>")
    lines = "".join(
        f"<ram:IncludedSupplyChainTradeLineItem><ram:AssociatedDocumentLineDocument><ram:LineID>{i}</ram:LineID>"
        f"</ram:AssociatedDocumentLineDocument><ram:SpecifiedTradeProduct><ram:Name>{_x(li.get('descripcion') or '')}"
        f"</ram:Name></ram:SpecifiedTradeProduct><ram:SpecifiedLineTradeSettlement>"
        f"<ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>{a(li.get('importe') or 0):.2f}"
        f"</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement>"
        f"</ram:IncludedSupplyChainTradeLineItem>" for i, li in enumerate((t.get("_meta") or {}).get("lineas") or [], 1))
    taxes = "".join(
        f"<ram:ApplicableTradeTax><ram:CalculatedAmount>{a(r['cuota']):.2f}</ram:CalculatedAmount><ram:TypeCode>VAT"
        f"</ram:TypeCode><ram:BasisAmount>{a(r['base']):.2f}</ram:BasisAmount><ram:CategoryCode>{'S' if r['tipo'] else 'E'}"
        f"</ram:CategoryCode><ram:RateApplicablePercent>{r['tipo']:.2f}</ram:RateApplicablePercent></ram:ApplicableTradeTax>"
        for r in t.get("desglose_iva") or [])
    ref = (f"<ram:InvoiceReferencedDocument><ram:IssuerAssignedID>{_x((t.get('_meta') or {}).get('rectifica') or 'ORIG')}"
           f"</ram:IssuerAssignedID></ram:InvoiceReferencedDocument>") if credit else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rsm:CrossIndustryInvoice '
        'xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" '
        'xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" '
        'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">'
        "<rsm:ExchangedDocumentContext><ram:GuidelineSpecifiedDocumentContextParameter><ram:ID>urn:cen.eu:en16931:2017"
        "</ram:ID></ram:GuidelineSpecifiedDocumentContextParameter></rsm:ExchangedDocumentContext>"
        f"<rsm:ExchangedDocument><ram:ID>{_x(t['numero'])}</ram:ID><ram:TypeCode>{'381' if credit else '380'}</ram:TypeCode>"
        f"<ram:IssueDateTime><udt:DateTimeString format=\"102\">{t['fecha'].replace('-', '')}</udt:DateTimeString>"
        "</ram:IssueDateTime></rsm:ExchangedDocument><rsm:SupplyChainTradeTransaction>"
        f"{lines}<ram:ApplicableHeaderTradeAgreement>{party('SellerTradeParty', t['emisor'])}"
        f"{party('BuyerTradeParty', t.get('receptor') or {})}</ram:ApplicableHeaderTradeAgreement>"
        "<ram:ApplicableHeaderTradeDelivery/><ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR"
        f"</ram:InvoiceCurrencyCode>{taxes}<ram:SpecifiedTradeSettlementHeaderMonetarySummation>"
        f"<ram:LineTotalAmount>{a(t['base_imponible']):.2f}</ram:LineTotalAmount>"
        f"<ram:TaxBasisTotalAmount>{a(t['base_imponible']):.2f}</ram:TaxBasisTotalAmount>"
        f"<ram:TaxTotalAmount currencyID=\"EUR\">{a(t['cuota_iva']):.2f}</ram:TaxTotalAmount>"
        f"<ram:GrandTotalAmount>{a(t['total']):.2f}</ram:GrandTotalAmount>"
        f"<ram:DuePayableAmount>{a(t['total']):.2f}</ram:DuePayableAmount>"
        f"</ram:SpecifiedTradeSettlementHeaderMonetarySummation>{ref}</ram:ApplicableHeaderTradeSettlement>"
        "</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>").encode("utf-8")


def build_facturx_pdf(t: dict, xml: bytes | None = None, total_visible: float | None = None,
                      visibles: list[str] | None = None, nombre: str = "factur-x.xml") -> bytes:
    """A simple visible PDF of the invoice with the CII XML embedded as 'factur-x.xml' (as Factur-X / ZUGFeRD do).
    `total_visible` lets tests print a different total than the XML. For tests, samples and evaluation."""
    import io

    from pypdf import PdfReader, PdfWriter
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    rows = visibles
    if rows is None:
        tv = t["total"] if total_visible is None else total_visible
        rows = [t["emisor"].get("nombre") or "", f"NIF {t['emisor'].get('nif') or ''}", "",
                f"FACTURA {t['numero']}", f"Fecha: {t['fecha']}",
                f"Cliente: {(t.get('receptor') or {}).get('nombre') or ''} - NIF {(t.get('receptor') or {}).get('nif') or ''}", ""]
        rows += [f"{li.get('descripcion') or ''}   {_es(li.get('importe') or 0)}" for li in (t.get("_meta") or {}).get("lineas") or []]
        rows += ["", f"Base imponible: {_es(t['base_imponible'])}", f"IVA: {_es(t['cuota_iva'])}", f"TOTAL: {_es(tv)} EUR"]
    for r in rows:
        c.drawString(60, y, r)
        y -= 16
    c.save()
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(buf.getvalue())))
    w.add_attachment(nombre, xml if xml is not None else build_cii(t))
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()
