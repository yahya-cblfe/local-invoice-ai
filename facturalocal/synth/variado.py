"""Varied synthetic Spanish invoice generator (training breadth for the LLM extractor).

`generate_variado(n, seed, neg_p)` returns rows ``{"id", "text", "truth"}`` whose truth has exactly the
schema of `generate.build_invoice` / `generate.build_negative`.  Unlike the fixed `lay_*` layouts in
generate.py, every document here is composed from independently randomised pieces (document species x
language x header order x party/meta/table/totals styles x label wordings x date / money formats x
distractors), so a trained model sees layouts it cannot memorise.

Species (``_meta.layout = "var_<species>"``): b2b, minuta, ticket (shop / bar / supermarket, IVA
incluido), combustible (fuel / toll / parking tickets), luz, agua, telecom, seguro, mayorista_re,
rectificativa, exenta, isp, intracom, suplidos, pronto_pago, anticipo, multipagina, marketplace, saas,
catalan.  Negatives: ``var_neg_<kind>`` (see NEG_KINDS).

Conventions (mirroring build_invoice; where generate.py has none the choice is stated):
- desglose_iva rows ``{tipo: float, base, cuota}`` sorted by tipo descending; cuota = r2(base*tipo/100)
  per row; base_imponible / cuota_iva / recargo_equivalencia are the sums (RE 0.0 when absent).
- retencion_irpf = ``{tipo, importe}`` with importe = r2(|base|*tipo/100) * sign (positive on normal
  invoices, negative on rectificativas, exactly like build_invoice); printed as a subtraction.
- total = base + cuota + RE - IRPF  (+ suplidos, see below).
- Rectificativas: negative line amounts, bases, cuotas and total.
- Exempt (art. 20 LIVA), inversión del sujeto pasivo and intra-EU reverse charge: a single tipo 0.0 row
  with cuota 0 plus a legend (as build_invoice's exento_txt).
- IVA-included documents (tickets, marketplace): the per-rate base is chosen so that
  base + r2(base*tipo/100) equals the printed gross exactly (build_invoice derives base = r2(total/(1+t))
  and cuota = total - base, which can break cuota = r2(base*t); here both identities hold).  When a
  single-rate ticket prints no base ("IVA incluido" with only the cuota), the base is total - cuota,
  following lay_compuesta; ``_meta.base_impresa`` is False for those.
- NEW (no convention in generate.py) - suplidos and other amounts outside the IVA base (water
  municipal fees / cánones, gestoría suplidos, insurance IPS / Consorcio surcharge): they are NOT part
  of base_imponible nor of desglose_iva; ``total`` is the printed invoice total INCLUDING them (the
  amount the invoice is for), so total = base + cuota + RE - IRPF + suplidos.  Their sum is in
  ``_meta.suplidos`` (0.0 otherwise).  A validator using base + cuota + RE - IRPF will flag these.
- NEW - anticipo / deposit already paid: ``total`` stays the invoice total; a separate line prints the
  remaining amount payable, kept in ``_meta.a_pagar``.
- Prompt-payment discount: applied before IVA; base_imponible is the discounted base (the pre-discount
  subtotal is printed as a distractor).
- Serie/Número printed split: truth numero is the joined "<serie>-<num>" form, which is also printed
  literally elsewhere (payment reference / page footer).
- Intra-EU / foreign suppliers: the tax id is a format-valid EU VAT id kept with its country prefix
  (ES ids lose the ES prefix, as the system prompt says).
- Tickets: receptor {nombre: None, nif: None} unless a customer is printed (then still
  factura_simplificada, as build_invoice does).
Amounts and dates are always printed in some format from which the truth value is literally
recoverable (tests/test_variado.py checks it).  OCR noise is off by default (``noise_p``).
"""
from __future__ import annotations

import datetime as dt
import random

from .. import nif as N
from ..llm import MAX_CHARS
from . import entities as E
from .generate import RE_RATES, _rand_date, r2, show_nif
from .noise import ocr_noise

SPECIES = ["b2b", "minuta", "ticket", "combustible", "luz", "agua", "telecom", "seguro", "mayorista_re",
           "rectificativa", "exenta", "isp", "intracom", "suplidos", "pronto_pago", "anticipo", "multipagina",
           "marketplace", "saas", "catalan"]
SPECIES_W = [14, 7, 8, 5, 4, 3, 4, 3, 5, 5, 4, 3, 4, 4, 4, 4, 4, 4, 5, 5]
NEG_KINDS = ["presupuesto", "proforma", "albaran", "albaran_valorado", "pedido", "recibo_pago", "extracto",
             "nomina", "recordatorio", "carta", "contrato", "certificado_retenciones", "aviso_seguro",
             "recibo_autonomos", "recibo_app"]

# ------------------------------------------------------------------ formatting
MES = {"es": E.MESES,
       "ca": ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre",
              "novembre", "desembre"],
       "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
              "November", "December"]}
MES3 = {"es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
        "ca": ["gen", "feb", "mar", "abr", "mai", "jun", "jul", "ago", "set", "oct", "nov", "des"],
        "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]}
DATE_STYLES = ["dmy", "dmy", "dmy", "dmy_dash", "dmy_short", "dmy_short2", "dmy_dot", "iso", "txt", "txt", "mon",
               "nopad", "dd_mon"]


def _dl(lang: str) -> str:
    return "en" if lang == "en" else ("ca" if lang == "ca" else "es")


def fdate(d: dt.date, style: str, lang: str = "es") -> str:
    lg = _dl(lang)
    if style == "dmy":
        return d.strftime("%d/%m/%Y")
    if style == "dmy_dash":
        return d.strftime("%d-%m-%Y")
    if style == "dmy_short":
        return d.strftime("%d-%m-%y")
    if style == "dmy_short2":
        return d.strftime("%d/%m/%y")
    if style == "dmy_dot":
        return d.strftime("%d.%m.%Y")
    if style == "iso":
        return d.isoformat()
    if style == "nopad":
        return f"{d.day}/{d.month}/{d.year}"
    if style == "mon":
        return f"{d.day}-{MES3[lg][d.month - 1]}-{d.year}"
    if style == "dd_mon":
        return f"{d.day:02d} {MES3[lg][d.month - 1]} {d.year}"
    if style == "us_txt":
        return f"{MES['en'][d.month - 1]} {d.day}, {d.year}"
    # txt
    if lg == "ca":
        mes = MES["ca"][d.month - 1]
        return f"{d.day} {'d' + chr(39) if mes[0] in 'aeiou' else 'de '}{mes} de {d.year}"
    if lg == "en":
        return f"{d.day} {MES['en'][d.month - 1]} {d.year}"
    return f"{d.day} de {MES['es'][d.month - 1]} de {d.year}"


def _date_style(rng, lang):
    if lang == "en":
        return rng.choice(["us_txt", "us_txt", "txt", "dd_mon", "iso", "dmy", "dmy_dot"])
    return rng.choice(DATE_STYLES)


def _money_style(rng, lang):
    if lang == "en" or (lang == "bi" and rng.random() < 0.5):
        cur = rng.choice(["€", "€", "EUR", None])
        return {"dec": ".", "thou": rng.choice([",", ",", ""]), "cur": cur,
                "pos": "pre" if cur == "€" or rng.random() < 0.5 else "post"}
    cur = rng.choice([None, "€", "€", "EUR"])
    return {"dec": ",", "thou": rng.choice([".", ".", ".", "", " "]), "cur": cur,
            "pos": "pre" if rng.random() < 0.15 else "post"}


def fm(v: float, S: dict, cur: bool = True) -> str:
    """Format money per doc style S (dec / thou / cur / pos)."""
    s = f"{abs(v):,.2f}"
    ip, fp = s.split(".")
    s = ip.replace(",", S["thou"]) + S["dec"] + fp
    neg = v < 0
    c = S["cur"] if cur else None
    if c and S["pos"] == "pre":
        s = f"{c}{s}" if c == "€" else f"{c} {s}"
        return "-" + s if neg else s
    s = ("-" + s) if neg else s
    return f"{s} {c}" if c else s


def fq(q, S) -> str:
    if float(q).is_integer():
        return str(int(q))
    return f"{q:.2f}".replace(".", S["dec"])


def fpct(t: float, S: dict | None = None) -> str:
    s = f"{t:g}"
    return s.replace(".", S["dec"]) if S else s.replace(".", ",")


def _dots(label, value, width=60):
    return f"{label} " + "." * max(3, width - len(label) - len(value) - 2) + f" {value}"


# ------------------------------------------------------------------ labels
LBL = {
    "num": {"es": ["Nº factura", "Factura núm.", "Núm.", "Número de factura", "Ref.", "Nº", "Factura nº", "Número",
                   "Fra. nº", "Nº de documento", "Num. Factura", "Factura"],
            "ca": ["Núm. factura", "Factura núm.", "Número", "Núm.", "Ref.", "Número de factura"],
            "en": ["Invoice no.", "Invoice number", "Invoice #", "No.", "Ref.", "Invoice"]},
    "date": {"es": ["Fecha", "Fecha factura", "Fecha de expedición", "Fecha emisión", "F. factura", "Fecha de emisión",
                    "Expedida el", "Fecha expedición"],
             "ca": ["Data", "Data factura", "Data d'emissió", "Data d'expedició"],
             "en": ["Date", "Invoice date", "Date of issue", "Issue date"]},
    "op": {"es": ["Fecha de operación", "Fecha de servicio", "Fecha de entrega", "Fecha pedido"],
           "ca": ["Data d'operació", "Data de lliurament", "Data comanda"],
           "en": ["Service date", "Delivery date", "Order date"]},
    "venc": {"es": ["Vencimiento", "Fecha de vencimiento", "Vto.", "Fecha de pago", "Fecha de cargo"],
             "ca": ["Venciment", "Data de venciment", "Data de pagament"],
             "en": ["Due date", "Payment due", "Due"]},
    "client": {"es": ["Cliente", "Facturar a", "Datos del cliente", "Destinatario", "Razón social", "Comprador",
                      "Datos fiscales del cliente", "A la atención de"],
               "ca": ["Client", "Dades del client", "Facturar a", "Destinatari"],
               "en": ["Bill to", "Billed to", "Customer", "Invoice to"]},
    "issuer": {"es": ["Emisor", "Proveedor", "Datos del emisor", "Vendedor", "Emitida por"],
               "ca": ["Emissor", "Proveïdor", "Dades de l'emissor"],
               "en": ["From", "Supplier", "Seller"]},
    "base": {"es": ["Base imponible", "B.I.", "Subtotal", "Neto", "Importe neto", "Base", "Total base imponible",
                    "BASE IMPONIBLE", "Total HT", "Suma neta"],
             "ca": ["Base imposable", "Subtotal", "B.I.", "Import net"],
             "en": ["Subtotal", "Net amount", "Tax base", "Total excl. VAT"]},
    "iva": {"es": ["IVA", "Cuota IVA", "I.V.A.", "Impuesto IVA", "IVA repercutido"],
            "ca": ["IVA", "Quota IVA", "I.V.A."],
            "en": ["VAT", "Tax", "VAT (IVA)"]},
    "total": {"es": ["TOTAL FACTURA", "Total a pagar", "Importe total", "TOTAL EUR", "TOTAL", "Total factura",
                     "TOTAL (EUR)", "Total documento", "IMPORTE TOTAL"],
              "ca": ["Total factura", "Total a pagar", "TOTAL", "Import total"],
              "en": ["Total", "Total due", "Amount due", "Total (EUR)", "Invoice total"]},
    "total_np": {"es": ["TOTAL FACTURA", "Importe total", "Total factura", "TOTAL", "Total documento"],
                 "ca": ["Total factura", "Import total", "TOTAL"],
                 "en": ["Invoice total", "Total"]},
    "irpf": {"es": ["Retención IRPF", "IRPF", "Ret. IRPF", "Retención I.R.P.F.", "Retención a cuenta IRPF", "(-) IRPF"],
             "ca": ["Retenció IRPF", "IRPF", "Ret. IRPF"],
             "en": ["Withholding (IRPF)", "IRPF withholding"]},
    "re": {"es": ["Recargo equivalencia", "R.E.", "Rec. Equiv.", "Recargo de equivalencia"],
           "ca": ["Recàrrec d'equivalència", "R.E."], "en": ["Equivalence surcharge (RE)"]},
    "desc": {"es": ["Concepto", "Descripción", "Artículo", "Detalle", "Producto/Servicio", "Descripcion"],
             "ca": ["Concepte", "Descripció", "Article"], "en": ["Description", "Item", "Service"]},
    "qty": {"es": ["Cant.", "Uds.", "Cantidad", "Unid.", "Ud."], "ca": ["Quant.", "Unitats", "Quantitat"],
            "en": ["Qty", "Quantity", "Units"]},
    "price": {"es": ["Precio", "P. Unit.", "Precio unit.", "€/ud", "Pr. unitario"], "ca": ["Preu", "Preu unit."],
              "en": ["Unit price", "Price", "Rate"]},
    "dto": {"es": ["Dto.", "% Dto", "Desc."], "ca": ["Dte.", "% Dte"], "en": ["Disc.", "Disc. %"]},
    "tipo": {"es": ["% IVA", "IVA", "Tipo"], "ca": ["% IVA", "IVA"], "en": ["VAT %", "Tax"]},
    "importe": {"es": ["Importe", "Total", "Subtotal", "Neto", "Importe €"], "ca": ["Import", "Total"],
                "en": ["Amount", "Total", "Line total"]},
    "nif": {"es": ["NIF", "CIF", "N.I.F.", "C.I.F.", "NIF/CIF", "DNI", "Id. fiscal"], "ca": ["NIF", "CIF", "N.I.F."],
            "en": ["VAT ID", "Tax ID", "VAT No.", "NIF"]},
    "ref": {"es": ["Ref.", "Código", "Cód."], "ca": ["Ref.", "Codi"], "en": ["SKU", "Code"]},
}
TITLE = {"es": ["FACTURA", "Factura", "FACTURA ORDINARIA", "FACTURA COMPLETA", "F A C T U R A"],
         "ca": ["FACTURA", "Factura"], "en": ["INVOICE", "Invoice", "TAX INVOICE"]}
TITLE_RECT = {"es": ["FACTURA RECTIFICATIVA", "Factura rectificativa (abono)", "ABONO - FACTURA RECTIFICATIVA",
                     "FACTURA DE ABONO (RECTIFICATIVA)"],
              "ca": ["FACTURA RECTIFICATIVA", "Factura rectificativa (abonament)"],
              "en": ["CREDIT NOTE", "Corrective invoice / Credit note"]}


def lab(rng, lang, key):
    if lang == "bi":
        return f"{rng.choice(LBL[key]['es'])} / {rng.choice(LBL[key]['en'])}"
    return rng.choice(LBL[key][lang])


# ------------------------------------------------------------------ entities
FOREIGN = [  # (country prefix, legal suffix, city line)
    ("IE", "Ltd", "Dublin 2, Ireland"), ("IE", "Limited", "Cork, Ireland"), ("DE", "GmbH", "10115 Berlin, Deutschland"),
    ("NL", "B.V.", "1012 AB Amsterdam, Nederland"), ("FR", "SAS", "75011 Paris, France"),
    ("LU", "S.à r.l.", "L-1855 Luxembourg"), ("IT", "S.r.l.", "20121 Milano, Italia"),
    ("PT", "Lda.", "1100-148 Lisboa, Portugal")]
FOREIGN_WORDS = ["Northwind", "Bluepeak", "Cloudnest", "Tidalwave", "Brightloop", "Quillstack", "Paperkite",
                 "Orbitly", "Datafjord", "Lumenra", "Stackhaven", "Pixelmoor", "Veloxio", "Kestrel Labs", "Finchly"]


def _eu_vat(rng, cc):
    dg = lambda k: "".join(str(rng.randint(0, 9)) for _ in range(k))  # noqa: E731
    if cc == "IE":
        return f"IE{dg(7)}{rng.choice('ABCDEFGHW')}{rng.choice(['', 'A', 'H'])}"
    if cc == "NL":
        return f"NL{dg(9)}B0{rng.randint(1, 9)}"
    if cc == "FR":
        return f"FR{dg(2)}{dg(9)}"
    if cc == "IT":
        return f"IT{dg(11)}"
    if cc == "LU":
        return f"LU{dg(8)}"
    return f"{cc}{dg(9)}"


def foreign_company(rng):
    cc, suf, city = rng.choice(FOREIGN)
    return {"nombre": f"{rng.choice(FOREIGN_WORDS)} {suf}", "nif": _eu_vat(rng, cc),
            "direccion": f"{rng.randint(1, 120)} {rng.choice(['Harbour Road', 'Main Street', 'Keizersgracht', 'Rue Oberkampf', 'Via Torino', 'Avenue de la Gare', 'Rua Augusta', 'Friedrichstraße'])}, {city}",
            "persona": False, "foreign": True}


def _own(rng, persona=None):
    persona = rng.random() < 0.4 if persona is None else persona
    if rng.random() < 0.1:
        return dict(E.OWN[1 if persona else 0])
    return E.company(rng, "@person" if persona else None)


def _supplier(rng, cat):
    return E.company(rng, rng.choice(E.CATALOG[cat]["names"]))


def _show_id(rng, p):
    return p["nif"] if p.get("foreign") else show_nif(rng, p["nif"])


def _phone(rng):
    return rng.choice([f"9{rng.randint(10, 99)} {rng.randint(100, 999)} {rng.randint(100, 999)}",
                       f"+34 6{rng.randint(10, 99)} {rng.randint(10, 99)} {rng.randint(10, 99)} {rng.randint(10, 99)}",
                       f"9{rng.randint(10000000, 99999999)}"])


def _iban(rng):
    s = "ES" + "".join(str(rng.randint(0, 9)) for _ in range(22))
    return " ".join(s[i:i + 4] for i in range(0, 24, 4)) if rng.random() < 0.7 else s


# ------------------------------------------------------------------ numbering
def _numero(rng, d, kind="std"):
    y, yy, n = d.year, d.year % 100, rng.randint(1, 4800)
    if kind == "ticket":
        return rng.choice([f"T{rng.randint(1, 9)}-{rng.randint(100000, 999999)}", f"{rng.randint(1, 99):03d}-{rng.randint(1, 999):03d}-{rng.randint(1000, 999999):06d}",
                           f"FS{yy}/{n:06d}", f"{rng.randint(1000, 9999)}/{rng.randint(10000, 99999)}", f"S{y}{n:06d}",
                           f"{rng.randint(10, 99)}{rng.randint(100000000, 999999999)}"])
    if kind == "rect":
        return rng.choice([f"R-{y}/{n:04d}", f"RECT-{y}-{n:03d}", f"A{yy}/{n:04d}", f"AB-{n:05d}", f"FR{yy}-{n:04d}",
                           f"R{y}{n:05d}"])
    if kind == "saas":
        return rng.choice([f"INV-{y}-{n:04d}", f"{''.join(rng.choice('0123456789ABCDEF') for _ in range(8))}-{n:04d}",
                           f"ES-{y}-{n:06d}", f"{y}{n:06d}", f"IE{yy}{n:07d}"])
    if kind == "market":
        return rng.choice([f"ES{rng.randint(10, 99)}{''.join(rng.choice('ABCDEFGHJKLMNPQRSTUVWXYZ0123456789') for _ in range(8))}",
                           f"INV-ES-{rng.randint(100000000, 999999999)}", f"FV/{y}/{n:07d}", f"{y}-ES-{n:06d}"])
    if kind == "util":
        return rng.choice([f"{rng.choice('ABCDEFP')}{rng.choice('ABCDEFGHJKLMN')}{yy}{rng.randint(100, 999)}N{rng.randint(10000000, 99999999)}",
                           f"{rng.randint(10**11, 10**12 - 1)}", f"FE{yy}{rng.randint(1000000, 9999999)}",
                           f"{y}/{rng.randint(1, 99):02d}/{rng.randint(100000, 999999)}", f"TF{rng.randint(10**8, 10**9 - 1)}"])
    return rng.choice([f"{y}/{n:04d}", f"F-{y}-{n:04d}", f"A-{n:04d}", f"FAC{yy}-{n:05d}", f"{yy}/{n:03d}", f"{n:06d}",
                       f"FV{y}{n:05d}", f"{y}-{n}", f"{y}-A-{n:06d}", f"FRA/{yy}/{n:04d}", f"A/{n}", f"F{yy}{n:04d}",
                       f"{n:04d}/{yy}", f"{rng.choice('ABCDEFG')}{yy}-{n:03d}", f"INV-{y}-{n:04d}"])


def _serie_split(rng, d):
    serie = rng.choice(["A", "B", "F", "FV", "S1", f"{d.year}", f"A{d.year % 100}", "G"])
    num = rng.choice([f"{rng.randint(1, 4800):04d}", f"{rng.randint(1, 999)}", f"{rng.randint(1, 99999):06d}"])
    return serie, num, f"{serie}-{num}"


# ------------------------------------------------------------------ model building
def _line(rng, item, d, rate=None, sign=1, dto_p=0.12, frac_qty=False):
    desc, lo, hi, t = item
    desc = desc.format(mes=E.MESES[d.month - 1], litros=rng.randint(20, 60))
    if frac_qty and rng.random() < 0.3:
        qty = rng.choice([0.5, 1.5, 2.5, 3.5, 7.5, 12.25])
    else:
        qty = rng.choice([1, 1, 1, 1, 2, 3, 4, 5, 6, 10, 12, 24]) if hi < 200 else rng.choice([1, 1, 1, 2])
    price = max(0.05, r2(rng.uniform(lo, hi) / (qty if qty > 3 else 1)))
    dto = rng.choice([5, 10, 15, 20]) if rng.random() < dto_p else 0
    imp = r2(r2(qty * price) * (1 - dto / 100))
    return {"desc": desc, "qty": qty, "price": sign * price, "dto": dto, "importe": sign * imp,
            "tipo": t if rate is None else rate}


def _lines(rng, items, d, n, sign=1, rate=None, **kw):
    return [_line(rng, rng.choice(items), d, rate, sign, **kw) for _ in range(n)]


def _new_model(rng, species, lang="es"):
    d = _rand_date(rng)
    return {"species": species, "lang": lang, "d": d, "sign": 1, "tipo_doc": "factura", "lines": [],
            "irpf_rate": None, "re_on": False, "pp_pct": None, "suplidos": [], "anticipo": None, "legend": None,
            "rect_ref": None, "serie": None, "base_impresa": True, "show_receiver": True, "extra": {}}


def _finalize(M):
    groups: dict[int, float] = {}
    for li in M["lines"]:
        groups[li["tipo"]] = r2(groups.get(li["tipo"], 0) + li["importe"])
    if M["pp_pct"]:
        M["pp"] = {}
        for t in list(groups):
            sub = groups[t]
            dto = r2(sub * M["pp_pct"] / 100)
            M["pp"][t] = (sub, dto)
            groups[t] = r2(sub - dto)
    rows = []
    for t in sorted(groups, reverse=True):
        b = groups[t]
        row = {"tipo": float(t), "base": b, "cuota": r2(b * t / 100)}
        if M["re_on"] and t:
            row["re_tipo"] = RE_RATES[t]
            row["re"] = r2(b * RE_RATES[t] / 100)
        rows.append(row)
    _totals_from_rows(M, rows)


def _finalize_incl(M):
    """IVA-included lines (li['gross']): choose per-rate base with base + r2(base*t/100) == gross."""
    for _ in range(50):
        groups: dict[int, float] = {}
        for li in M["lines"]:
            groups[li["tipo"]] = r2(groups.get(li["tipo"], 0) + li["gross"])
        rows, bad = [], None
        for t in sorted(groups, reverse=True):
            g = groups[t]
            b = _base_from_gross(g, t)
            if b is None:
                bad = t
                break
            rows.append({"tipo": float(t), "base": b, "cuota": r2(b * t / 100)})
        if bad is None:
            _totals_from_rows(M, rows)
            return
        li = [x for x in M["lines"] if x["tipo"] == bad][-1]
        li["gross"] = r2(li["gross"] + 0.01)
        if li.get("unit") is not None:
            li["unit"] = None
    raise RuntimeError("no base for gross")


def _base_from_gross(g, t):
    if t == 0:
        return g
    b0 = r2(g / (1 + t / 100))
    for db in (0, -0.01, 0.01, -0.02, 0.02):
        b = r2(b0 + db)
        if r2(b + r2(b * t / 100)) == g:
            return b
    return None


def _totals_from_rows(M, rows):
    M["rows"] = rows
    M["base"] = r2(sum(x["base"] for x in rows))
    M["cuota"] = r2(sum(x["cuota"] for x in rows))
    M["re"] = r2(sum(x.get("re", 0) for x in rows))
    M["irpf"] = None
    if M["irpf_rate"]:
        M["irpf"] = {"tipo": float(M["irpf_rate"]), "importe": r2(abs(M["base"]) * M["irpf_rate"] / 100) * M["sign"]}
    M["supl"] = r2(sum(a for _, a in M["suplidos"]))
    M["total"] = r2(M["base"] + M["cuota"] + M["re"] - (M["irpf"]["importe"] if M["irpf"] else 0) + M["supl"])
    M["a_pagar"] = r2(M["total"] - M["anticipo"]) if M["anticipo"] else None


def _truth(M, layout_style):
    em, rc = M["issuer"], M["receiver"]
    rec = {"nombre": rc["nombre"], "nif": rc["nif"]} if (rc and M["show_receiver"]) else {"nombre": None, "nif": None}
    lang = {"bi": "es-en"}.get(M["lang"], M["lang"])
    return {
        "es_factura": True,
        "tipo_documento": M["tipo_doc"],
        "emisor": {"nombre": em["nombre"], "nif": em["nif"]},
        "receptor": rec,
        "numero": M["numero"],
        "fecha": M["d"].isoformat(),
        "base_imponible": M["base"],
        "desglose_iva": [{"tipo": x["tipo"], "base": x["base"], "cuota": x["cuota"]} for x in M["rows"]],
        "cuota_iva": M["cuota"],
        "recargo_equivalencia": M["re"],
        "retencion_irpf": M["irpf"],
        "total": M["total"],
        "moneda": "EUR",
        "direccion": M["direction"],
        "categoria": M["cat"],
        "_meta": {"layout": "var_" + M["species"], "idioma": lang, "descuadre": False, "mis_nifs": [M["own"]["nif"]],
                  "ocr_noise": False, "especie": M["species"], "estilo": layout_style, "rectifica": M["rect_ref"],
                  "exento_txt": M["legend"], "suplidos": M["supl"], "a_pagar": M["a_pagar"],
                  "base_impresa": M["base_impresa"]},
    }


def _parties(M, issuer, own, direction, receiver=None):
    M["own"], M["direction"] = own, direction
    if direction == "gasto":
        M["issuer"], M["receiver"] = issuer, own
    else:
        M["issuer"], M["receiver"] = own, receiver


GASTO_CATS = [c for c in E.CATALOG if c not in ("seguros", "servicios_bancarios", "tributos_tasas")]


def _general_case(rng, M, allow_ingreso=True, cats=None, n_lines=(1, 5)):
    """Ordinary B2B invoice content (gasto or ingreso)."""
    d = M["d"]
    if allow_ingreso and rng.random() < 0.3:
        own = _own(rng)
        client = E.company(rng, "@person" if rng.random() < 0.15 else None)
        _parties(M, own, own, "ingreso", client)
        M["cat"] = "ingreso"
        M["lines"] = _lines(rng, E.INCOME_ITEMS, d, rng.randint(*n_lines), frac_qty=True)
        if own.get("persona") and not client.get("persona") and rng.random() < 0.6:
            M["irpf_rate"] = rng.choice([15, 15, 7])
    else:
        cat = rng.choice(cats or GASTO_CATS)
        spec = E.CATALOG[cat]
        issuer = _supplier(rng, cat)
        _parties(M, issuer, _own(rng), "gasto")
        M["cat"] = cat
        M["lines"] = _lines(rng, spec["items"], d, rng.randint(*n_lines),
                            frac_qty=cat in ("servicios_profesionales", "reparaciones_mantenimiento", "publicidad_marketing"))
        if cat not in ("compras_mercaderias", "formacion", "viajes_dietas"):
            for li in M["lines"]:
                li["tipo"] = M["lines"][0]["tipo"]
        if issuer.get("persona") and spec.get("irpf"):
            M["irpf_rate"] = spec["irpf"] if cat == "alquiler" else rng.choice([15, 15, 15, 7])
        elif cat == "alquiler" and rng.random() < 0.7:
            M["irpf_rate"] = 19
        if spec.get("exento") and all(li["tipo"] == 0 for li in M["lines"]):
            M["legend"] = spec["exento"]


# ---- species builders (fill M; renderer chosen in build_variado)
def sp_b2b(rng, M):
    _general_case(rng, M)


def sp_catalan(rng, M):
    M["lang"] = "ca"
    k = rng.random()
    if k < 0.2:
        sp_minuta(rng, M)
    elif k < 0.3:
        _general_case(rng, M)
        _make_rect(rng, M)
    else:
        _general_case(rng, M)


def sp_minuta(rng, M):
    d = M["d"]
    cat = rng.choice(["servicios_profesionales", "servicios_profesionales", "publicidad_marketing",
                      "reparaciones_mantenimiento", "formacion"])
    if rng.random() < 0.35:  # own autónomo bills a company
        own = _own(rng, persona=True)
        _parties(M, own, own, "ingreso", E.company(rng))
        M["cat"] = "ingreso"
        items = [x for x in E.INCOME_ITEMS if x[3] == 21]
    else:
        issuer = E.company(rng, "@person")
        _parties(M, issuer, _own(rng, persona=rng.random() < 0.2), "gasto")
        M["cat"] = cat
        items = [x for x in E.CATALOG[cat]["items"] if x[3] == 21] or E.CATALOG[cat]["items"]
    M["lines"] = _lines(rng, items, d, rng.randint(1, 3), rate=21, dto_p=0, frac_qty=True)
    M["irpf_rate"] = rng.choice([15, 15, 15, 7])
    M["extra"]["profesion"] = rng.choice(["Abogado/a", "Asesor fiscal", "Arquitecto técnico", "Diseñadora gráfica",
                                          "Consultor", "Psicóloga (servicios a empresa)", "Traductor", "Ingeniero"])


def _make_rect(rng, M):
    M["sign"] = -1
    M["tipo_doc"] = "rectificativa"
    for li in M["lines"]:
        li["importe"], li["price"] = -li["importe"], -li["price"]
    M["rect_ref"] = _numero(rng, M["d"])
    M["extra"]["rect_date"] = M["d"] - dt.timedelta(days=rng.randint(5, 90))
    M["extra"]["motivo"] = rng.choice(["Devolución de mercancía", "Error en el precio facturado", "Descuento por volumen",
                                       "Anulación de la factura", "Servicio no prestado", "Bonificación acordada"])


def sp_rectificativa(rng, M):
    if rng.random() < 0.25:
        sp_minuta(rng, M)
    else:
        _general_case(rng, M, n_lines=(1, 3))
    _make_rect(rng, M)


def sp_mayorista_re(rng, M):
    d = M["d"]
    issuer = _supplier(rng, "compras_mercaderias")
    _parties(M, issuer, _own(rng, persona=rng.random() < 0.6), "gasto")
    M["cat"] = "compras_mercaderias"
    M["lines"] = _lines(rng, E.CATALOG["compras_mercaderias"]["items"], d, rng.randint(2, 7), dto_p=0.25)
    if len({li["tipo"] for li in M["lines"]}) < 2 and rng.random() < 0.6:
        M["lines"][-1]["tipo"] = rng.choice([t for t in (4, 10, 21) if t != M["lines"][0]["tipo"]])
    M["re_on"] = True
    M["legend"] = rng.choice(["Cliente acogido al régimen especial del recargo de equivalencia.",
                              "Operación sujeta a recargo de equivalencia (art. 154 LIVA)", None])


EXENTAS = [
    ("formacion", ["Academia {w}", "Centro de Formación {w}"],
     [("Curso de formación profesional para el empleo", 150, 900), ("Matrícula curso oficial idiomas", 120, 600)],
     "Exenta de IVA según art. 20.Uno.9º de la Ley 37/1992"),
    ("otros_gastos", ["Clínica {w}", "Centro Médico {w}"],
     [("Reconocimiento médico laboral", 40, 120), ("Sesión de fisioterapia", 35, 60)],
     "Operación exenta de IVA (art. 20.Uno.3º LIVA)"),
    ("seguros", ["{w} Seguros S.A.", "Mutua {w}"],
     [("Prima seguro responsabilidad civil anual", 120, 600), ("Seguro multirriesgo comercio", 150, 700)],
     "Operación exenta de IVA (art. 20.Uno.16º LIVA)"),
    ("servicios_bancarios", ["Banco {w}", "Caixa {w}"],
     [("Comisión de mantenimiento", 5, 40), ("Comisión de gestión de cobro", 3, 30)],
     "Operación exenta de IVA (art. 20.Uno.18º LIVA)"),
    ("alquiler", ["@person", "Gestión Patrimonial {w}"],
     [("Alquiler vivienda trabajador desplazado - {mes}", 450, 1100)],
     "Arrendamiento de vivienda exento de IVA (art. 20.Uno.23º LIVA)"),
]


def sp_exenta(rng, M):
    d = M["d"]
    if rng.random() < 0.2:
        own = _own(rng, persona=False)
        _parties(M, own, own, "ingreso", E.company(rng))
        M["cat"] = "ingreso"
        items = [("Curso de formación bonificada", 300, 2500, 0), ("Formación in company (horas)", 40, 90, 0)]
        M["legend"] = "Exenta de IVA según art. 20.Uno.9º de la Ley 37/1992"
    else:
        cat, names, its, leg = rng.choice(EXENTAS)
        issuer = E.company(rng, rng.choice(names))
        _parties(M, issuer, _own(rng), "gasto")
        M["cat"] = cat
        items = [(a, b, c, 0) for a, b, c in its]
        M["legend"] = leg
        if cat == "alquiler" and rng.random() < 0.5:
            M["irpf_rate"] = 19
    M["lines"] = _lines(rng, items, d, rng.randint(1, 3), rate=0, dto_p=0)


ISP_ITEMS = [("Ejecución de obra: alicatado y solado", 900, 6000, 0), ("Instalación de fontanería en obra", 600, 4500, 0),
             ("Trabajos de albañilería - certificación nº {litros}", 1500, 9000, 0),
             ("Instalación eléctrica en edificio en construcción", 800, 7000, 0), ("Pintura de obra nueva", 500, 3500, 0)]


def sp_isp(rng, M):
    d = M["d"]
    if rng.random() < 0.35:
        own = _own(rng, persona=False)
        _parties(M, own, own, "ingreso", E.company(rng))
        M["cat"] = "ingreso"
    else:
        issuer = _supplier(rng, "reparaciones_mantenimiento")
        _parties(M, issuer, _own(rng, persona=False), "gasto")
        M["cat"] = "reparaciones_mantenimiento"
    M["lines"] = _lines(rng, ISP_ITEMS, d, rng.randint(1, 3), rate=0, dto_p=0)
    M["legend"] = rng.choice(["Inversión del sujeto pasivo (art. 84.Uno.2º f) LIVA)",
                              "Operación con inversión del sujeto pasivo conforme al art. 84.Uno.2º.f) de la Ley 37/1992. IVA a cargo del destinatario.",
                              "ISP - IVA autoliquidado por el destinatario (art. 84.Uno.2.f LIVA)"])


INTRA_ITEMS = {"software_suscripciones": [("Software licence - annual plan", 120, 2400, 0), ("Cloud hosting - monthly", 20, 400, 0)],
               "publicidad_marketing": [("Online advertising campaign", 100, 3000, 0), ("Sponsored listing - {mes}", 50, 600, 0)],
               "equipos_informaticos": [("Laptop docking station", 120, 350, 0), ("Wireless barcode scanner", 80, 260, 0)],
               "compras_mercaderias": [("Organic olive soap (box 48)", 60, 240, 0), ("Ceramic mugs 12 pcs", 30, 120, 0)]}


def sp_intracom(rng, M):
    d = M["d"]
    M["lang"] = rng.choice(["es", "en", "en", "bi"])
    if rng.random() < 0.3:
        own = _own(rng, persona=False)
        client = foreign_company(rng)
        _parties(M, own, own, "ingreso", client)
        M["cat"] = "ingreso"
        items = [(a, b, c, 0) for a, b, c, _ in E.INCOME_ITEMS]
        M["legend"] = rng.choice(["Entrega intracomunitaria exenta (art. 25 LIVA)",
                                  "Prestación de servicios no sujeta (art. 69 LIVA). Inversión del sujeto pasivo / Reverse charge.",
                                  "Exempt intra-Community supply - art. 138 Directive 2006/112/EC"])
    else:
        cat = rng.choice(list(INTRA_ITEMS))
        _parties(M, foreign_company(rng), _own(rng, persona=rng.random() < 0.2), "gasto")
        M["cat"] = cat
        items = INTRA_ITEMS[cat]
        M["legend"] = rng.choice(["Reverse charge - VAT to be accounted for by the recipient (Art. 196 Directive 2006/112/EC)",
                                  "Inversión del sujeto pasivo / Reverse charge",
                                  "Autoliquidación: operación intracomunitaria, IVA a cargo del destinatario"])
    M["lines"] = _lines(rng, items, d, rng.randint(1, 3), rate=0, dto_p=0)


SUPLIDOS = [("Tasas Registro Mercantil", 15, 90), ("Honorarios notaría (suplido)", 40, 250), ("Tasa DGT", 20, 100),
            ("Tasa judicial", 100, 300), ("Gastos de correo certificado", 4, 15), ("Aranceles registrales", 9, 60),
            ("Impuesto AJD (suplido)", 30, 400)]


def sp_suplidos(rng, M):
    d = M["d"]
    persona = rng.random() < 0.4
    issuer = E.company(rng, "@person" if persona else rng.choice(E.CATALOG["servicios_profesionales"]["names"][:4]))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = "servicios_profesionales"
    M["lines"] = _lines(rng, E.CATALOG["servicios_profesionales"]["items"], d, rng.randint(1, 3), rate=21, dto_p=0)
    if persona:
        M["irpf_rate"] = rng.choice([15, 15, 7])
    M["suplidos"] = [(desc, r2(rng.uniform(lo, hi))) for desc, lo, hi in rng.sample(SUPLIDOS, rng.randint(1, 3))]


def sp_pronto_pago(rng, M):
    _general_case(rng, M, cats=["compras_mercaderias", "material_oficina", "equipos_informaticos", "publicidad_marketing",
                                "transporte_mensajeria"], n_lines=(2, 6))
    t0 = M["lines"][0]["tipo"]
    for li in M["lines"]:
        li["tipo"] = t0
    M["pp_pct"] = rng.choice([1, 2, 2, 3, 5])


def sp_anticipo(rng, M):
    _general_case(rng, M, cats=["reparaciones_mantenimiento", "equipos_informaticos", "publicidad_marketing",
                                "servicios_profesionales", "formacion"])
    M["anticipo_frac"] = rng.choice([0.2, 0.3, 0.5, 0.4])


def sp_multipagina(rng, M):
    _general_case(rng, M, cats=["compras_mercaderias", "material_oficina", "reparaciones_mantenimiento"], n_lines=(12, 20))


# ---- IVA-included species
TICKET_ITEMS = {
    "super": ("compras_mercaderias", ["Supermercado {w}", "Alimentación {w}", "Mercado {w}"],
              [("LECHE ENTERA 1L", 0.8, 1.2, 4), ("PAN BARRA", 0.6, 1.4, 4), ("HUEVOS DOCENA", 2, 3.5, 4),
               ("ACEITE OLIVA 1L", 6, 11, 4), ("YOGUR NATURAL PACK4", 1.2, 2.4, 10), ("AGUA MINERAL 6x1,5L", 1.8, 3.5, 10),
               ("CAFE MOLIDO 250G", 2.5, 4.5, 10), ("DETERGENTE 3L", 4, 9, 21), ("PAPEL COCINA 2R", 1.5, 3, 21),
               ("BOLSA", 0.1, 0.15, 21), ("JAMON COCIDO 200G", 2, 4, 10), ("FRUTA KG", 1.5, 3.5, 4)]),
    "bar": ("viajes_dietas", ["Bar {w}", "Restaurante {w}", "Cafetería {w}"],
            [("CAFE CON LECHE", 1.3, 2.2, 10), ("MENU DIA", 11, 18, 10), ("BOCADILLO", 3, 6, 10), ("AGUA 50CL", 1, 2, 10),
             ("CAÑA", 1.8, 3, 10), ("TOSTADA", 1.8, 3.5, 10), ("RACION CALAMARES", 8, 14, 10)]),
    "tienda": ("material_oficina", ["Papelería {w}", "Ofimática {w}", "Ferretería {w}"],
               [("FOLIOS A4 500H", 3, 7, 21), ("TONER NEGRO", 25, 90, 21), ("CINTA ADHESIVA", 1, 3, 21),
                ("PILAS AA PACK4", 3, 6, 21), ("CARPETA", 1.5, 4, 21), ("BOLIGRAFO AZUL", 0.5, 1.5, 21)]),
}


def _gross_lines(rng, items, n, rate=None):
    out = []
    for _ in range(n):
        desc, lo, hi, t = rng.choice(items)
        qty = rng.choice([1, 1, 1, 1, 2, 2, 3])
        unit = r2(rng.uniform(lo, hi))
        out.append({"desc": desc, "qty": qty, "unit": unit, "gross": r2(qty * unit), "tipo": t if rate is None else rate})
    return out


def _ticket_parties(rng, M, cat, names):
    issuer = E.company(rng, rng.choice(names))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = cat
    M["tipo_doc"] = "factura_simplificada"
    M["show_receiver"] = rng.random() < 0.15


def sp_ticket(rng, M):
    kind = rng.choice(list(TICKET_ITEMS))
    cat, names, items = TICKET_ITEMS[kind]
    if kind == "super" and rng.random() < 0.5:
        cat = "otros_gastos"
    _ticket_parties(rng, M, cat, names)
    M["extra"]["tkind"] = kind
    M["lines"] = _gross_lines(rng, items, rng.randint(1, 8 if kind == "super" else 5))


def sp_combustible(rng, M):
    kind = rng.choice(["fuel", "fuel", "peaje", "parking"])
    names = {"fuel": ["Estación de Servicio {w}", "Carburantes {w}", "Gasolinera {w}"], "peaje": ["Autopistas {w}", "Autopista {w} Concesionaria"],
             "parking": ["Parking {w}", "Aparcamientos {w}"]}[kind]
    _ticket_parties(rng, M, "combustible_vehiculo", names)
    M["extra"]["tkind"] = kind
    if kind == "fuel":
        prod = rng.choice(["GASOLEO A", "GASOLINA 95", "SP 98", "Diésel e+"])
        ppl = round(rng.uniform(1.329, 1.799), 3)
        litros = round(rng.uniform(15, 65), 2)
        M["lines"] = [{"desc": prod, "qty": 1, "unit": None, "gross": r2(litros * ppl), "tipo": 21, "litros": litros, "ppl": ppl}]
        if rng.random() < 0.2:
            M["lines"].append({"desc": rng.choice(["LAVADO PROGRAMA 2", "AGUA 1,5L", "LIMPIAPARABRISAS"]), "qty": 1,
                               "unit": None, "gross": r2(rng.uniform(1.2, 12)), "tipo": 21})
    elif kind == "peaje":
        M["lines"] = [{"desc": f"Peaje {rng.choice(['AP-7', 'AP-2', 'AP-6', 'AP-68', 'C-32'])} {rng.choice(E.WORDS)}",
                       "qty": 1, "unit": None, "gross": r2(rng.uniform(1.8, 24)), "tipo": 21}]
    else:
        mins = rng.randint(20, 600)
        M["extra"]["mins"] = mins
        M["lines"] = [{"desc": "Estacionamiento", "qty": 1, "unit": None, "gross": r2(max(0.9, mins * rng.uniform(0.02, 0.05))),
                       "tipo": 21}]


MARKET_ITEMS = [("Auriculares inalámbricos con cancelación de ruido", 25, 180, 21), ("Cable USB-C 2 m (pack de 2)", 6, 15, 21),
                ("Libro: Contabilidad para autónomos", 15, 35, 4), ("Soporte para monitor ajustable", 20, 60, 21),
                ("Cartuchos de tinta XL pack", 20, 70, 21), ("Silla de oficina ergonómica", 90, 260, 21),
                ("Gastos de envío", 2.99, 6.99, 21), ("Organizador de escritorio bambú", 12, 30, 21)]


def sp_marketplace(rng, M):
    issuer = E.company(rng, rng.choice(["{w} Store", "Tienda {w}", "{w} Online", "Comercial {w}"]))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = rng.choice(["material_oficina", "equipos_informaticos", "otros_gastos"])
    M["lines"] = _gross_lines(rng, MARKET_ITEMS, rng.randint(1, 4))
    M["numero_kind"] = "market"


SAAS_ITEMS = [("Pro plan (monthly)", 9, 99, 21), ("Team plan - 5 seats", 40, 300, 21), ("Additional storage 1 TB", 5, 20, 21),
              ("API usage overage", 3, 80, 21), ("Business subscription, annual", 120, 1500, 21), ("Domain renewal .es", 8, 20, 21)]


def sp_saas(rng, M):
    d = M["d"]
    M["lang"] = rng.choice(["en", "en", "bi", "es"])
    foreign = rng.random() < 0.5
    issuer = foreign_company(rng) if foreign else E.company(rng, rng.choice(E.CATALOG["software_suscripciones"]["names"]))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = rng.choice(["software_suscripciones", "software_suscripciones", "telefonia_internet"])
    rate = 0 if foreign else 21
    M["lines"] = _lines(rng, SAAS_ITEMS, d, rng.randint(1, 3), rate=rate, dto_p=0.1)
    if foreign:
        M["legend"] = rng.choice(["Tax to be paid on reverse charge basis", "Reverse charge - Art. 196 VAT Directive",
                                  "VAT reverse charged. Inversión del sujeto pasivo."])
    M["numero_kind"] = "saas"


# ---- utilities
def sp_luz(rng, M):
    issuer = E.company(rng, rng.choice(["{w} Energía S.A.", "Eléctrica {w}", "Comercializadora Eléctrica {w}", "{w} Luz y Gas"]))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = "suministros"
    days = rng.randint(28, 33)
    kw = rng.choice([3.3, 4.6, 5.75, 6.9, 9.2, 10.392, 15.0])
    p_pot = round(rng.uniform(0.07, 0.115), 6)
    kwh = rng.randint(90, 2600)
    p_e = round(rng.uniform(0.09, 0.21), 6)
    pot, ene = r2(kw * days * p_pot), r2(kwh * p_e)
    ie = r2((pot + ene) * 0.0511269632)
    alq = r2(days * rng.choice([0.026630, 0.044712, 0.81 / 30]))
    t = 21 if rng.random() < 0.85 else 10
    L = [{"desc": f"Potencia contratada {fpct(kw)} kW x {days} días x {p_pot:.6f} €/kW día".replace(".", ","), "qty": 1,
          "price": pot, "dto": 0, "importe": pot, "tipo": t},
         {"desc": f"Energía consumida {kwh} kWh x {p_e:.6f} €/kWh".replace(".", ","), "qty": 1, "price": ene, "dto": 0,
          "importe": ene, "tipo": t},
         {"desc": "Impuesto sobre la electricidad 5,11269632 %", "qty": 1, "price": ie, "dto": 0, "importe": ie, "tipo": t},
         {"desc": f"Alquiler de equipos de medida {days} días", "qty": 1, "price": alq, "dto": 0, "importe": alq, "tipo": t}]
    if rng.random() < 0.5:
        b = r2(days * 0.012742)
        L.insert(2, {"desc": "Financiación bono social", "qty": 1, "price": b, "dto": 0, "importe": b, "tipo": t})
    if rng.random() < 0.3:
        desc = r2(-ene * rng.choice([0.05, 0.1, 0.15]))
        L.insert(2, {"desc": "Descuento sobre consumo", "qty": 1, "price": desc, "dto": 0, "importe": desc, "tipo": t})
    M["lines"] = L
    M["extra"].update(days=days, kw=kw, kwh=kwh, util="luz")
    M["numero_kind"] = "util"


def sp_agua(rng, M):
    issuer = E.company(rng, rng.choice(["Aigües de {city}", "Aguas de {city}", "Servicio Municipal de Aguas {w}"]))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = "suministros"
    m3 = rng.randint(6, 90)
    b1 = min(m3, rng.choice([10, 12, 18]))
    b2 = m3 - b1
    p1, p2 = round(rng.uniform(0.4, 0.9), 4), round(rng.uniform(0.9, 1.9), 4)
    L = [{"desc": "Cuota de servicio bimestral", "qty": 1, "price": r2(rng.uniform(6, 20)), "dto": 0, "tipo": 10}]
    L[0]["importe"] = L[0]["price"]
    L.append({"desc": f"Consumo 1er bloque {b1} m3 x {p1:.4f}".replace(".", ","), "qty": 1, "dto": 0, "tipo": 10,
              "importe": r2(b1 * p1)})
    if b2:
        L.append({"desc": f"Consumo 2º bloque {b2} m3 x {p2:.4f}".replace(".", ","), "qty": 1, "dto": 0, "tipo": 10,
                  "importe": r2(b2 * p2)})
    for li in L:
        li["price"] = li["importe"]
    M["lines"] = L
    sup = [("Tasa de alcantarillado (Ayuntamiento)", r2(m3 * rng.uniform(0.2, 0.6))),
           ("Canon del agua", r2(m3 * rng.uniform(0.3, 0.7))), ("Tasa de residuos urbanos", r2(rng.uniform(8, 40)))]
    M["suplidos"] = rng.sample(sup, rng.randint(1, 3))
    M["extra"].update(m3=m3, util="agua")
    M["numero_kind"] = "util"


def sp_telecom(rng, M):
    d = M["d"]
    issuer = _supplier(rng, "telefonia_internet")
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = "telefonia_internet"
    L = _lines(rng, E.CATALOG["telefonia_internet"]["items"], d, rng.randint(2, 4), rate=21, dto_p=0)
    for li in L:
        li["qty"] = 1
        li["price"] = li["importe"]
    if rng.random() < 0.6:
        v = -r2(rng.uniform(3, min(15, sum(li["importe"] for li in L) * 0.5)))
        L.append({"desc": rng.choice(["Descuento promoción fibra", "Dto. permanencia 12 meses", "Bonificación cliente"]),
                  "qty": 1, "price": v, "dto": 0, "importe": v, "tipo": 21})
    M["lines"] = L
    M["extra"].update(util="telecom")
    M["numero_kind"] = "util"


def sp_seguro(rng, M):
    d = M["d"]
    issuer = E.company(rng, rng.choice(E.CATALOG["seguros"]["names"]))
    _parties(M, issuer, _own(rng), "gasto")
    M["cat"] = "seguros"
    M["lines"] = _lines(rng, [(a, b, c, 0) for a, b, c, _ in E.CATALOG["seguros"]["items"]], d, 1, rate=0, dto_p=0)
    M["legend"] = E.CATALOG["seguros"]["exento"]
    if rng.random() < 0.5:
        prima = M["lines"][0]["importe"]
        M["suplidos"] = [("Impuesto sobre primas de seguros 8 %", r2(prima * 0.08)),
                         ("Recargo Consorcio de Compensación de Seguros", r2(prima * rng.choice([0.0015, 0.005, 0.0018])))]
    M["extra"]["poliza"] = f"{rng.randint(10, 99)}-{rng.randint(1000000, 9999999)}"


BUILDERS = {"b2b": sp_b2b, "minuta": sp_minuta, "ticket": sp_ticket, "combustible": sp_combustible, "luz": sp_luz,
            "agua": sp_agua, "telecom": sp_telecom, "seguro": sp_seguro, "mayorista_re": sp_mayorista_re,
            "rectificativa": sp_rectificativa, "exenta": sp_exenta, "isp": sp_isp, "intracom": sp_intracom,
            "suplidos": sp_suplidos, "pronto_pago": sp_pronto_pago, "anticipo": sp_anticipo,
            "multipagina": sp_multipagina, "marketplace": sp_marketplace, "saas": sp_saas, "catalan": sp_catalan}
INCL_SPECIES = {"ticket", "combustible", "marketplace"}


def _pick_lang(rng, species):
    if species == "catalan":
        return "ca"
    if species in ("ticket", "combustible", "luz", "agua", "telecom", "seguro"):
        return "ca" if rng.random() < 0.1 else "es"
    r = rng.random()
    return "es" if r < 0.8 else ("ca" if r < 0.88 else ("bi" if r < 0.95 else "en"))


# ------------------------------------------------------------------ rendering helpers
class R:
    """Per-document rendering context: rng, language, width, money/date styles, style record."""

    def __init__(self, rng, M):
        self.rng, self.M, self.lang = rng, M, M["lang"]
        self.W = rng.choice([48, 60, 64, 72, 80, 80, 96])
        self.S = _money_style(rng, self.lang)
        self.Sn = dict(self.S, cur=None) if rng.random() < 0.7 else self.S  # table amounts
        self.ds = _date_style(rng, self.lang)
        self.style: dict[str, str] = {}

    def lab(self, key):
        return lab(self.rng, self.lang, key)

    def m(self, v, cur=True):
        return fm(v, self.S if cur else self.Sn, cur)

    def date(self, d, other=False):
        st = _date_style(self.rng, self.lang) if other else self.ds
        return fdate(d, st, "en" if self.lang == "en" else ("ca" if self.lang == "ca" else ("en" if self.lang == "bi" and st == "us_txt" else "es")))

    def pick(self, key, opts):
        v = self.rng.choice(opts)
        self.style[key] = v
        return v


def _party_lines(r: R, p, issuer=True):
    rng = r.rng
    lg = r.lang if not p.get("foreign") else ("en" if r.lang in ("en", "bi") else r.lang)
    nl = "VAT" if p.get("foreign") and rng.random() < 0.5 else lab(rng, lg, "nif")
    nid = _show_id(rng, p)
    sep = rng.choice([": ", " ", ": ", " nº "])
    st = rng.choice(["stack", "stack", "inline", "split_addr"])
    addr = p["direccion"]
    if st == "inline":
        out = [f"{p['nombre']} - {nl}{sep}{nid}"]
        if rng.random() < 0.8:
            out.append(addr)
    else:
        out = [p["nombre"].upper() if issuer and rng.random() < 0.25 else p["nombre"]]
        if rng.random() < 0.85:
            if st == "split_addr" and ", " in addr:
                a, b = addr.rsplit(", ", 1)
                out += [a, b]
            else:
                out.append(addr)
        out.append(f"{nl}{sep}{nid}")
    if issuer and rng.random() < 0.4:
        out.append(rng.choice([f"Tel. {_phone(rng)}", f"Tlf: {_phone(rng)} - info@{p['nombre'].split()[0].lower()}.example",
                               f"www.{p['nombre'].split()[0].lower()}.example"]))
    return out


def _client_block(r: R, p):
    rng = r.rng
    st = rng.choice(["label_line", "label_inline", "sr", "boxed"]) if r.lang != "en" else rng.choice(["label_line", "label_inline"])
    body = _party_lines(r, p, issuer=False)
    if st == "sr" and r.lang in ("es", "bi"):
        body[0] = ("Sr./Sra. " if p.get("persona") else "Sres. ") + body[0]
        return body
    lbl = r.lab("client")
    if st == "label_inline":
        return [f"{lbl}: {body[0]}"] + body[1:]
    if st == "boxed":
        w = max(len(x) for x in body + [lbl]) + 2
        return ["+" + "-" * w + "+", f"| {lbl.upper():<{w - 1}}|"] + [f"| {x:<{w - 1}}|" for x in body] + ["+" + "-" * w + "+"]
    return [lbl.upper() if rng.random() < 0.4 else lbl + ":"] + body


def _title(r: R):
    M = r.M
    if M["tipo_doc"] == "rectificativa":
        lg = "es" if r.lang == "bi" else r.lang
        return r.rng.choice(TITLE_RECT[lg])
    if M["species"] == "minuta" and r.lang in ("es", "bi") and r.rng.random() < 0.6:
        return r.rng.choice(["MINUTA DE HONORARIOS", "FACTURA DE HONORARIOS", "Minuta"])
    if r.lang == "bi":
        return r.rng.choice(["FACTURA / INVOICE", "Factura - Invoice"])
    return r.rng.choice(TITLE[r.lang])


def _meta_items(r: R):
    M, rng = r.M, r.rng
    items = []
    if M["serie"] and rng.random() < 0.6:
        s, n, _ = M["serie"]
        items += [("Serie" if r.lang != "en" else "Series", s), (r.rng.choice(["Número", "Nº", "Núm."]) if r.lang != "en" else "Number", n)]
        M["extra"]["split_printed"] = True
        r.style["num"] = "split"
    else:
        items.append((r.lab("num"), M["numero"]))
    items.append((r.lab("date"), r.date(M["d"])))
    if rng.random() < 0.35:
        items.append((r.lab("op"), r.date(M["d"] - dt.timedelta(days=rng.randint(1, 25)), other=True)))
    if rng.random() < 0.45:
        items.append((r.lab("venc"), r.date(M["d"] + dt.timedelta(days=rng.choice([15, 30, 45, 60])), other=True)))
    if rng.random() < 0.3:
        items.append((rng.choice(["Pedido", "Su pedido nº", "Nº pedido", "Albarán", "Cód. cliente", "Ref. cliente"])
                      if r.lang != "en" else rng.choice(["PO number", "Customer ID", "Order"]), f"{rng.randint(1000, 4500999)}"))
    if rng.random() < 0.2:
        items.append(("Forma de pago" if r.lang != "en" else "Payment terms",
                      rng.choice(["Transferencia 30 días", "Recibo domiciliado", "Contado", "Confirming 60 días", "Net 30"])))
    rng.shuffle(items) if rng.random() < 0.25 else None
    return items


def _meta_block(r: R, items):
    rng = r.rng
    st = r.pick("meta", ["lines", "lines", "inline", "table", "box", "dots", "right"])
    if st == "inline":
        sep = rng.choice(["   ", " | ", "  ·  "])
        return [sep.join(f"{k}: {v}" for k, v in items)]
    if st == "table":
        ws = [max(len(k), len(v)) + 3 for k, v in items]
        return ["".join(f"{k:<{w}}" for (k, _), w in zip(items, ws)).rstrip(), "".join(f"{v:<{w}}" for (_, v), w in zip(items, ws)).rstrip()]
    if st == "box":
        w = max(len(k) for k, _ in items) + 2
        inner = [f"{k + ':':<{w}} {v}" for k, v in items]
        bw = max(len(x) for x in inner) + 2
        return ["+" + "-" * bw + "+"] + [f"| {x:<{bw - 1}}|" for x in inner] + ["+" + "-" * bw + "+"]
    if st == "dots":
        return [_dots(k, v, min(r.W, 60)) for k, v in items]
    if st == "right":
        return [f"{k + ':':>{r.W - 24}} {v}" for k, v in items]
    w = max(len(k) for k, _ in items) + 2
    return [f"{k + ':':<{w}}{v}" if rng.random() < 0.8 else f"{k} {v}" for k, v in items]


def _rect_lines(r: R):
    M = r.M
    if not M["rect_ref"]:
        return []
    rd = r.date(M["extra"]["rect_date"], other=True)
    if r.lang == "ca":
        out = [f"Rectifica la factura núm. {M['rect_ref']} de data {rd}"]
    elif r.lang == "en":
        out = [f"Credit note for invoice {M['rect_ref']} dated {rd}"]
    else:
        out = [r.rng.choice([f"Rectifica a la factura nº {M['rect_ref']} de fecha {rd}", f"Factura rectificada: {M['rect_ref']} ({rd})",
                             f"Abono de la factura {M['rect_ref']} de {rd}"])]
    out.append(("Motiu: " if r.lang == "ca" else "Motivo: ") + M["extra"]["motivo"])
    return out


def _table(r: R, lines=None):
    """Line-item table; the column layout is chosen once per document (shared by all pages)."""
    M, rng = r.M, r.rng
    lines = M["lines"] if lines is None else lines
    multi = len({li["tipo"] for li in M["lines"]}) > 1
    if getattr(r, "_tspec", None) is None:
        r._tspec = _table_spec(r, multi)
    cols, st, hdr = r._tspec
    return _table_rows(r, lines, cols, st, hdr, multi)


def _table_spec(r: R, multi):
    rng, M = r.rng, r.M
    has_dto = any(li.get("dto") for li in M["lines"])
    cols = ["desc"]
    if rng.random() < 0.85:
        cols.append("qty")
        if rng.random() < 0.8:
            cols.append("price")
    if has_dto and rng.random() < 0.85:
        cols.append("dto")
    if multi or rng.random() < 0.25:
        cols.append("tipo")
    if rng.random() < 0.15:
        cols.append("ref")
    rest = cols[1:]
    rng.shuffle(rest)
    order = rng.choice(["std", "std", "importe_mid", "ref_first"])
    cols = ["desc"] + rest + ["importe"]
    if order == "importe_mid" and len(cols) > 3:
        cols.remove("importe")
        cols.insert(rng.randint(1, len(cols) - 1), "importe")
    if "ref" in cols:
        cols.remove("ref")
        cols.insert(0, "ref")
    st = r.pick("table", ["fixed", "fixed", "pipe", "list", "dash", "semicolon"])
    r.style["cols"] = "-".join(c[0] for c in cols)
    hdr = {c: r.lab(c) for c in cols}
    return cols, st, hdr


def _table_rows(r: R, lines, cols, st, hdr, multi):
    rng = r.rng

    def val(li, c):
        if c == "desc":
            return li["desc"]
        if c == "qty":
            return fq(li["qty"], r.Sn)
        if c == "price":
            return fm(li["price"], r.Sn, False)
        if c == "dto":
            return f"{li['dto']}%" if li.get("dto") else ""
        if c == "tipo":
            return f"{li['tipo']}%"
        if c == "ref":
            return f"{rng.randint(10000, 99999)}"
        return fm(li["importe"], r.Sn, r.Sn is r.S)

    out = []
    if st == "list":
        for li in lines:
            q = f"{fq(li['qty'], r.Sn)} x {fm(li['price'], r.Sn, False)}" if li["qty"] != 1 or rng.random() < 0.5 else ""
            out.append(li["desc"])
            extra = f" ({li['tipo']}% IVA)" if multi else ""
            out.append(f"    {q}{' = ' if q else ''}{val(li, 'importe')}{extra}")
        return out
    if st == "dash":
        for li in lines:
            extra = f" [{li['tipo']}%]" if multi else ""
            out.append(f"- {li['desc']}{extra}  {'x' + fq(li['qty'], r.Sn) + '  ' if li['qty'] != 1 else ''}{val(li, 'importe')}")
        return out
    if st == "semicolon":
        out.append(";".join(hdr[c] for c in cols))
        for li in lines:
            out.append(";".join(val(li, c) for c in cols))
        return out
    widths = {"qty": 7, "price": 12, "dto": 6, "tipo": 6, "importe": 13, "ref": 7}
    for c in cols:
        if c in widths:
            widths[c] = max(widths[c], len(hdr[c]) + 1)
    dw = max(26, r.W - sum(widths[c] for c in cols if c != "desc") - (3 * len(cols) if st == "pipe" else 0))
    widths["desc"] = dw

    def fmt_row(vals):
        cells = []
        for c, v in zip(cols, vals):
            w = widths[c]
            v = v[: w - 1] if c == "desc" else v
            cells.append(f"{v:<{w}}" if c in ("desc", "ref") else f"{v:>{w}}")
        return ("| " + " | ".join(cells) + " |") if st == "pipe" else "".join(cells).rstrip()

    out.append(fmt_row([hdr[c] for c in cols]))
    out.append(("-" if rng.random() < 0.7 else "=") * min(r.W, len(out[0])))
    for li in lines:
        out.append(fmt_row([val(li, c) for c in cols]))
    return out


def _totals(r: R):
    """Totals block in one of several orders / styles. Returns list of lines."""
    M, rng = r.M, r.rng
    multi = len(M["rows"]) > 1 or M["re"]
    pairs = []
    if M.get("pp"):
        (t, (sub, dto)), = M["pp"].items()
        pairs.append(("Subtotal" if r.lang != "ca" else "Subtotal", r.m(sub)))
        pairs.append((f"Dto. pronto pago {M['pp_pct']}%" if r.lang != "en" else f"Early payment discount {M['pp_pct']}%", r.m(-dto)))
    base_lbl = r.lab("base")
    if M.get("pp") and base_lbl in ("Subtotal", "Subtotal / Subtotal"):
        base_lbl = "Base imponible"
    table = []
    if multi:
        ts = rng.choice(["rows", "table"])
        r.style["iva_multi"] = ts
        if ts == "table":
            hd = ["% IVA", "Base", "Cuota"] + (["% RE", "R.E."] if M["re"] else [])
            ws = [8, 14, 12] + ([7, 10] if M["re"] else [])
            table.append("".join(f"{h:>{w}}" for h, w in zip(hd, ws)))
            for x in M["rows"]:
                v = [fpct(x["tipo"]), fm(x["base"], r.Sn, False), fm(x["cuota"], r.Sn, False)]
                if M["re"]:
                    v += [fpct(x.get("re_tipo", 0)), fm(x.get("re", 0), r.Sn, False)]
                table.append("".join(f"{a:>{w}}" for a, w in zip(v, ws)))
            pairs.append((base_lbl, r.m(M["base"])))
            pairs.append((f"Total {r.lab('iva')}", r.m(M["cuota"])))
            if M["re"]:
                pairs.append((f"Total {r.lab('re')}", r.m(M["re"])))
        else:
            pairs.append((base_lbl, r.m(M["base"])))
            for x in M["rows"]:
                pairs.append((f"{r.lab('iva')} {fpct(x['tipo'])}% s/ {fm(x['base'], r.Sn, False)}", r.m(x["cuota"])))
                if x.get("re"):
                    pairs.append((f"{r.lab('re')} {fpct(x['re_tipo'])}% s/ {fm(x['base'], r.Sn, False)}", r.m(x["re"])))
    else:
        x = M["rows"][0]
        pairs.append((base_lbl, r.m(M["base"])))
        if x["tipo"] == 0:
            pairs.append((rng.choice([f"{r.lab('iva')} 0%", f"{r.lab('iva')} (exento)", f"{r.lab('iva')}"]), r.m(0.0)))
        else:
            pairs.append((rng.choice([f"{r.lab('iva')} {fpct(x['tipo'])}%", f"{r.lab('iva')} ({fpct(x['tipo'])} %)", f"{r.lab('iva')}"]),
                          r.m(x["cuota"])))
            if rng.random() < 0.2 and r.lang in ("es", "bi"):
                pairs.insert(len(pairs) - 1, ("Tipo IVA", f"{fpct(x['tipo'])} %"))
    if M["irpf"]:
        pairs.append((f"{r.lab('irpf')} {fpct(M['irpf']['tipo'])}%", r.m(-M["irpf"]["importe"])))
    supl_pairs = []
    if M["suplidos"]:
        lead = rng.choice(["Suplidos (no sujetos a IVA):", "Gastos suplidos por cuenta del cliente:", "Otros conceptos no sujetos a IVA:",
                           "Tributos y cánones (fuera de base imponible):"])
        supl_pairs.append((lead, None))
        for dsc, a in M["suplidos"]:
            supl_pairs.append(("  " + dsc, r.m(a)))
        if len(M["suplidos"]) > 1 and rng.random() < 0.6:
            supl_pairs.append(("Total suplidos", r.m(M["supl"])))
    tot_lbl = lab(rng, r.lang, "total_np" if M["anticipo"] else "total")
    total_pair = (tot_lbl, fm(M["total"], dict(r.S, cur=r.S["cur"] or rng.choice([None, "€", "EUR"]))))
    tail = []
    if M["anticipo"]:
        tail.append((rng.choice(["Anticipo recibido", "A cuenta (fra. anticipo)", "Entregado a cuenta", "Pagos a cuenta"])
                     if r.lang != "en" else "Deposit received", r.m(-M["anticipo"])))
        tail.append((rng.choice(["Importe pendiente", "A pagar", "Total a pagar", "Líquido a pagar", "Pendiente de pago"])
                     if r.lang != "en" else "Balance due", r.m(M["a_pagar"])))
    order = r.pick("tot_order", ["std", "std", "std", "total_first", "iva_first"])
    if order == "total_first":
        seq = [total_pair] + [("  " + k if not k.startswith(" ") else k, v) for k, v in pairs] + supl_pairs + tail
        table_pos = len(seq)
    elif order == "iva_first" and len(pairs) >= 2 and not M.get("pp"):
        seq = pairs[1:2] + pairs[:1] + pairs[2:] + supl_pairs + [total_pair] + tail
        table_pos = 0
    else:
        seq = pairs + supl_pairs + [total_pair] + tail
        table_pos = 0
    st = r.pick("tot_style", ["right", "right", "left", "dots", "pipe", "tab", "horiz"])
    if st == "horiz" and (multi or M["suplidos"] or M.get("pp") or M["anticipo"] or M["irpf"]):
        st = r.style["tot_style"] = "right"
    if st == "horiz":
        hd = [k for k, _ in seq]
        vs = [v for _, v in seq]
        ws = [max(len(h), len(v)) + 3 for h, v in zip(hd, vs)]
        out = ["".join(f"{h:>{w}}" for h, w in zip(hd, ws)), "".join(f"{v:>{w}}" for v, w in zip(vs, ws))]
        return out
    out = []
    W = r.W
    for k, v in seq:
        if v is None:
            out.append(k)
        elif st == "right":
            out.append(f"{k + ':':>{max(len(k) + 1, W - 18)}}{v:>18}")
        elif st == "left":
            out.append(f"{k}: {v}")
        elif st == "dots":
            out.append(_dots(k, v, min(W, 64)))
        elif st == "pipe":
            out.append(f"| {k:<40} | {v:>16} |")
        else:
            out.append(f"{k:<44}{v}")
    if st == "pipe":
        out = ["+" + "-" * 42 + "+" + "-" * 18 + "+"] + out + ["+" + "-" * 42 + "+" + "-" * 18 + "+"]
    if table:
        out[table_pos:table_pos] = table
    return out


def _distractors(r: R, n=None):
    rng, M = r.rng, r.M
    pool = [lambda: f"IBAN: {_iban(rng)}", lambda: f"Tel. atención al cliente {_phone(rng)}",
            lambda: f"Saldo anterior: {r.m(r2(rng.uniform(0, 900)))}", lambda: f"Pendiente de cobro: {r.m(0.0)}",
            lambda: f"Su pedido nº {rng.randint(4500000000, 4509999999)} de {r.date(M['d'] - dt.timedelta(days=rng.randint(3, 40)), True)}",
            lambda: f"Albarán nº {rng.randint(1000, 99999)}", lambda: f"Código cliente: {rng.randint(1000, 999999):06d}",
            lambda: "Inscrita en el Registro Mercantil de " + rng.choice(["Girona", "Madrid", "Barcelona", "Valencia"]) +
            f", Tomo {rng.randint(1000, 9999)}, Folio {rng.randint(1, 200)}, Hoja {rng.choice('BGMV')}-{rng.randint(10000, 99999)}",
            lambda: "Sus datos se tratarán conforme al RGPD (UE) 2016/679.",
            lambda: f"Pagado con tarjeta ****{rng.randint(1000, 9999)} el {r.date(M['d'], True)}",
            lambda: rng.choice(["Forma de pago: transferencia bancaria", "Recibo domiciliado", "Pago al contado",
                                f"Plazo de pago: {rng.choice([15, 30, 60])} días fecha factura"]),
            lambda: "Gracias por su confianza.", lambda: "Página 1 de 1"]
    if M["cat"] in ("combustible_vehiculo", "reparaciones_mantenimiento", "transporte_mensajeria"):
        pool.append(lambda: f"Matrícula: {rng.randint(1000, 9999)} {''.join(rng.choice('BCDFGHJKLMNPRSTVWXYZ') for _ in range(3))}")
    k = rng.randint(0, 4) if n is None else n
    return [rng.choice(pool)() for _ in range(k)]


def _legend_lines(r: R):
    M = r.M
    out = []
    if M["legend"]:
        out.append(M["legend"])
    if M["serie"] and M["extra"].get("split_printed"):
        out.append(r.rng.choice([f"Indique la referencia {M['numero']} en su transferencia.",
                                 f"Factura {M['numero']} - Página 1 de 1", f"Ref. pago: {M['numero']}"]))
    return out


def _two_col(left, right, W):
    half = max(W // 2, max((len(x) for x in left), default=0) + 3)
    n = max(len(left), len(right))
    left = left + [""] * (n - len(left))
    right = right + [""] * (n - len(right))
    return [f"{a:<{half}}{b}".rstrip() for a, b in zip(left, right)]


def render_general(r: R):
    M, rng = r.M, r.rng
    em_lines = _party_lines(r, M["issuer"])
    cl_lines = _client_block(r, M["receiver"])
    title = _title(r)
    if M["species"] == "minuta" and rng.random() < 0.6:
        em_lines.insert(1, M["extra"]["profesion"])
    items = _meta_items(r)
    tpos = r.pick("title", ["center", "left", "right", "with_num"])
    if tpos == "with_num" and not M["extra"].get("split_printed"):
        tline = f"{title} {rng.choice(['Nº ', 'nº ', '', 'núm. '])}{M['numero']}" if r.lang != "en" else f"{title} #{M['numero']}"
        items = [it for it in items if it[1] != M["numero"]]  # the number is in the title line now
    meta = _meta_block(r, items)
    rect = _rect_lines(r)
    if tpos != "with_num" or M["extra"].get("split_printed"):
        r.style["title"] = tpos = tpos if tpos != "with_num" else "left"
        tline = title.center(r.W).rstrip() if tpos == "center" else (title.rjust(r.W) if tpos == "right" else title)
    hdr = r.pick("header", ["issuer_first", "issuer_first", "title_first", "client_first", "two_col", "issuer_footer", "meta_first"])
    L = []
    issuer_at_end = False
    if hdr == "issuer_first":
        L += em_lines + ["", tline] + meta + rect + [""] + cl_lines
    elif hdr == "title_first":
        L += [tline, ""] + em_lines + [""] + meta + rect + [""] + cl_lines
    elif hdr == "client_first":
        L += cl_lines + [""] + em_lines + ["", tline] + meta + rect
    elif hdr == "two_col":
        lh = [r.lab("issuer").upper()] + em_lines if rng.random() < 0.5 else em_lines
        L += _two_col(lh, cl_lines, r.W) + ["", tline] + meta + rect
    elif hdr == "meta_first":
        L += [tline] + meta + rect + [""] + em_lines + [""] + cl_lines
    else:  # issuer_footer: brand on top, fiscal data of issuer at the bottom
        brand = M["issuer"]["nombre"].split()[0].upper()
        L += [brand, "", tline] + meta + rect + [""] + cl_lines
        issuer_at_end = True
    L.append("")
    totals = _totals(r)
    tp = r.pick("tot_pos", ["bottom", "bottom", "bottom", "top", "top_box"])
    if tp == "top":
        L += totals + [""]
    elif tp == "top_box":
        lbl = lab(rng, r.lang, "total_np" if M["anticipo"] else "total")
        box = [f"{lbl}: {fm(M['total'], dict(r.S, cur=r.S['cur'] or '€'))}"]
        if M["anticipo"]:
            box.append(f"{'Pendiente' if r.lang != 'en' else 'Balance due'}: {r.m(M['a_pagar'])}")
        if rng.random() < 0.5:
            box.append(f"{r.lab('venc')}: {r.date(M['d'] + dt.timedelta(days=30), True)}")
        w = max(len(x) for x in box) + 2
        L += ["+" + "=" * w + "+"] + [f"| {x:<{w - 1}}|" for x in box] + ["+" + "=" * w + "+", ""]
    if M["species"] == "multipagina":
        L += _paged_table(r, em_lines[0])
    else:
        L += _table(r)
    L.append("")
    if tp != "top":
        L += totals
    L += _legend_lines(r)
    L += [""] + _distractors(r)
    if issuer_at_end:
        L += ["", rng.choice(["Emitida por:", "Datos fiscales del emisor:", ""]) or "-" * 20] + em_lines
    return L


def _paged_table(r: R, head):
    M, rng = r.M, r.rng
    lines = M["lines"]
    k = rng.randint(6, max(7, len(lines) - 4))
    pages = [lines[:k], lines[k:]]
    if len(lines) - k >= 8 and rng.random() < 0.5:
        k2 = rng.randint(k + 4, len(lines) - 2)
        pages = [lines[:k], lines[k:k2], lines[k2:]]
    npg = len(pages)
    out, run = [], 0.0
    for i, pg in enumerate(pages):
        if i:
            out += ["\f" if rng.random() < 0.3 else "", f"{head}", f"{'Factura' if r.lang != 'en' else 'Invoice'} {M['numero']}  -  "
                    f"{'Página' if r.lang != 'en' else 'Page'} {i + 1} {'de' if r.lang != 'en' else 'of'} {npg}",
                    f"{rng.choice(['Suma anterior', 'Viene de la página anterior', 'Suma y sigue (anterior)'])}: {fm(run, r.Sn, False)}", ""]
        out += _table(r, pg)
        run = r2(run + sum(li["importe"] for li in pg))
        if i < npg - 1:
            out += [f"{rng.choice(['Suma y sigue', 'SUMA Y SIGUE', 'Suma i segueix' if r.lang == 'ca' else 'Suma y sigue'])} ...... {fm(run, r.Sn, False)}",
                    f"{'Página' if r.lang != 'en' else 'Page'} {i + 1} {'de' if r.lang != 'en' else 'of'} {npg}"]
    return out


# ---- ticket renderer (narrow)
def render_ticket(r: R):
    M, rng = r.M, r.rng
    w = r.W = rng.choice([32, 36, 40, 42, 48])
    r.style["width"] = str(w)
    S = dict(r.S, thou="" if rng.random() < 0.6 else r.S["thou"], dec=",")
    r.S = S
    em = M["issuer"]
    ctr = rng.random() < 0.7
    c = (lambda s: s[:w].center(w).rstrip()) if ctr else (lambda s: s[:w])
    name = em["nombre"].upper() if rng.random() < 0.6 else em["nombre"]
    if len(name) <= w:
        L = [c(name)]
    else:  # wrap the trade name over two lines (never truncate: the truth name must stay readable)
        cut = name.rfind(" ", 0, w)
        L = [c(name[:cut]), c(name[cut + 1:])]
    addr = em["direccion"]
    if len(addr) > w:
        a, b = addr.rsplit(", ", 1)
        L += [c(a), c(b)]
    else:
        L.append(c(addr))
    L.append(c(f"{rng.choice(['NIF', 'CIF', 'N.I.F.', 'C.I.F.'])}{rng.choice([': ', ' '])}{show_nif(rng, em['nif'])}"))
    if rng.random() < 0.4:
        L.append(c(f"Tel {_phone(rng)}"))
    L.append("")
    tk = M["extra"]["tkind"]
    title = rng.choice(["FACTURA SIMPLIFICADA", "TICKET", "F. SIMPLIFICADA", "FRA. SIMPLIFICADA", "Factura simplificada",
                        "TIQUET" if r.lang == "ca" else "TIQUE", "FACTURA SIMPLIFICADA / TICKET"])
    L.append(c(title))
    nl = rng.choice(["Nº:", "N:", "Ticket:", "Fra.Simpl.:", "Doc:", "Tique nº", "Num:", "Factura:"])
    hm = f"{rng.randint(7, 22):02d}:{rng.randint(0, 59):02d}"
    ds = fdate(M["d"], rng.choice(["dmy", "dmy", "dmy_short", "dmy_short2", "dmy_dash", "iso", "dmy_dot"]), "es")
    st = r.pick("tk_meta", ["two_lines", "one_line", "date_first"])
    if st == "one_line" and len(f"{nl} {M['numero']} {ds} {hm}") <= w:
        L.append(f"{nl} {M['numero']} {ds} {hm}")
    elif st == "date_first":
        L += [f"{rng.choice(['Fecha:', 'Data:', ''])} {ds} {hm}".strip(), f"{nl} {M['numero']}"]
    else:
        r.style["tk_meta"] = "two_lines"
        L += [f"{nl} {M['numero']}", f"{rng.choice(['Fecha:', 'Fecha', 'F.', ''])} {ds}  {hm}".strip()]
    if rng.random() < 0.5:
        L.append(f"{rng.choice(['Caja', 'TPV', 'Terminal'])} {rng.randint(1, 12)}  {rng.choice(['Atendido por', 'Cajero/a', 'Op.'])} {rng.choice(E.FIRST)}")
    if tk == "fuel" and rng.random() < 0.7:
        L.append(f"Surtidor {rng.randint(1, 12)}  Matrícula {rng.randint(1000, 9999)} {''.join(rng.choice('BCDFGHJKLMNPRSTVWXYZ') for _ in range(3))}")
    L.append("-" * w)
    multi = len(M["rows"]) > 1
    for li in M["lines"]:
        amt = fm(li["gross"], S, False)
        if "litros" in li:
            L.append(li["desc"])
            L.append(f"{fq(li['litros'], S)} L x {li['ppl']:.3f}".replace(".", ",") + f" €/L{amt:>{max(1, w - 22)}}")
            continue
        tag = f" {['A', 'B', 'C', 'D'][[21, 10, 4, 0].index(li['tipo'])]}" if multi else ""
        q = f"{li['qty']} " if rng.random() < 0.7 else ""
        left = f"{q}{li['desc']}"[: w - len(amt) - len(tag) - 1]
        L.append(f"{left:<{w - len(amt) - len(tag)}}{amt}{tag}")
        if li["qty"] > 1 and li.get("unit") and rng.random() < 0.6:
            L.append(f"   {li['qty']} x {fm(li['unit'], S, False)}")
    if tk == "parking":
        mins = M["extra"]["mins"]
        L.append(f"Entrada {rng.randint(7, 12):02d}:{rng.randint(0, 59):02d}  Tiempo {mins // 60}h{mins % 60:02d}m")
    if tk == "peaje":
        L.append(rng.choice(["Clase vehículo: LIGEROS", "Categoría: Ligeros", "Vía 3 - Tarjeta"]))
    L.append("-" * w)
    tot_lbl = rng.choice(["TOTAL", "TOTAL EUR", "TOTAL €", "IMPORTE", "A PAGAR", "TOTAL A PAGAR", "Total"])
    tv = fm(M["total"], S, rng.random() < 0.5)
    L.append(f"{tot_lbl:<{w - len(tv)}}{tv}")
    pay = rng.choice(["card", "cash", "none"])
    if pay == "cash":
        ent = r2(M["total"] + rng.choice([0, 0.5, 1, 5, 10, 20]) + (5 - M["total"] % 5 if rng.random() < 0.5 else 0))
        L += [f"{'ENTREGADO':<{w - 10}}{fm(ent, S, False):>10}", f"{'CAMBIO':<{w - 10}}{fm(r2(ent - M['total']), S, False):>10}"]
    elif pay == "card":
        L += [f"{rng.choice(['TARJETA', 'VISA', 'MASTERCARD', 'CONTACTLESS'])} ****{rng.randint(1000, 9999)}",
              f"AUT: {rng.randint(100000, 999999)}  {rng.choice(['OPERACION APROBADA', 'Aprobada', ''])}".rstrip()]
    bst = r.pick("tk_iva", ["table", "table", "lines", "incl_only", "none_top"] if not multi else ["table", "table", "lines"])
    if bst == "incl_only":  # base not printed
        M["base_impresa"] = False
        x = M["rows"][0]
        L.append(rng.choice([f"IVA INCLUIDO {fpct(x['tipo'])}%: {fm(x['cuota'], S, False)}",
                             f"(IVA {fpct(x['tipo'])}% incluido: {fm(x['cuota'], S, False)})",
                             f"Cuota IVA {fpct(x['tipo'])}% incl. {fm(x['cuota'], S, False)}"]))
    elif bst == "lines":
        L.append(rng.choice(["IVA INCLUIDO", "Precios con IVA incluido", "(IVA incluido)"]))
        for x in M["rows"]:
            L.append(f"IVA {fpct(x['tipo'])}% Base {fm(x['base'], S, False)} Cuota {fm(x['cuota'], S, False)}")
        if multi:
            L.append(f"{rng.choice(['Total base', 'Base total', 'Suma bases'])} {fm(M['base'], S, False)} "
                     f"{rng.choice(['Total IVA', 'Cuota total'])} {fm(M['cuota'], S, False)}")
    elif bst == "none_top":
        x = M["rows"][0]
        L.insert(L.index("-" * w), f"Base imponible {fm(x['base'], S, False)}  IVA {fpct(x['tipo'])}% {fm(x['cuota'], S, False)}")
    else:
        cw = (w - 6) // 3
        L.append(f"{'%IVA':<6}{'BASE':>{cw}}{'CUOTA':>{cw}}{'TOTAL':>{cw}}")
        for x in M["rows"]:
            tag = f"{['A', 'B', 'C', 'D'][[21, 10, 4, 0].index(int(x['tipo']))]}" if multi else ""
            L.append(f"{tag + fpct(x['tipo']) + '%':<6}{fm(x['base'], S, False):>{cw}}{fm(x['cuota'], S, False):>{cw}}"
                     f"{fm(r2(x['base'] + x['cuota']), S, False):>{cw}}")
        if multi:
            L.append(f"{'TOT':<6}{fm(M['base'], S, False):>{cw}}{fm(M['cuota'], S, False):>{cw}}{fm(M['total'], S, False):>{cw}}")
    if M["show_receiver"]:
        rc = M["receiver"]
        L += ["", f"Cliente: {rc['nombre']}"[:w], f"NIF: {show_nif(rng, rc['nif'])}"]
    L.append("")
    L.append(c(rng.choice(["GRACIAS POR SU VISITA", "Conserve este ticket", "*** GRACIAS ***", "Gràcies per la seva visita",
                           "No se admiten devoluciones sin ticket", "Hasta pronto"])))
    return L


# ---- marketplace order invoice
def render_marketplace(r: R):
    M, rng = r.M, r.rng
    em, rc = M["issuer"], M["receiver"]
    d = M["d"]
    order = f"{rng.randint(100, 999)}-{rng.randint(1000000, 9999999)}-{rng.randint(1000000, 9999999)}"
    W = r.W
    L = [rng.choice(["Factura", "Factura / Invoice", "FACTURA"]) + (" - Pagada" if rng.random() < 0.3 else ""), ""]
    sold = [f"{rng.choice(['Vendido por', 'Vendedor', 'Vendido y enviado por'])}: {em['nombre']}",
            f"{rng.choice(['NIF', 'CIF', 'Número de IVA'])}: {'ES' if rng.random() < 0.5 else ''}{em['nif']}", em["direccion"]]
    meta = [f"{rng.choice(['Número de pedido', 'Pedido nº', 'Nº de pedido'])}: {order}",
            f"{rng.choice(['Fecha del pedido', 'Pedido realizado el'])}: {r.date(d - dt.timedelta(days=rng.randint(0, 5)), True)}",
            f"{rng.choice(['Número de factura', 'Nº de factura', 'Factura nº'])}: {M['numero']}",
            f"{rng.choice(['Fecha de factura', 'Fecha de la factura/Fecha de entrega', 'Fecha de emisión'])}: {r.date(d)}"]
    bill = [rng.choice(["Dirección de facturación", "Facturar a", "Datos de facturación"]), rc["nombre"], rc["direccion"],
            f"NIF: {show_nif(rng, rc['nif'])}"]
    ship = [rng.choice(["Dirección de envío", "Enviar a"]), rc["nombre"], E.address(rng)]
    st = r.pick("mk_head", ["stack", "two_col", "meta_first"])
    if st == "two_col":
        L += _two_col(sold, meta, W) + [""] + _two_col(bill, ship, W)
    elif st == "meta_first":
        L += meta + [""] + sold + [""] + bill
    else:
        L += sold + [""] + meta + [""] + bill + [""] + ship
    L.append("")
    show_net = rng.random() < 0.5
    hdr = f"{'Artículo':<36}{'Uds.':>5}" + (f"{'Precio (sin IVA)':>17}" if show_net else "") + f"{'Tipo IVA':>9}{'Total (IVA incl.)':>19}"
    L.append(hdr)
    for li in M["lines"]:
        net = ""
        if show_net:
            net = f"{fm(_base_from_gross(li['gross'], li['tipo']) or r2(li['gross'] / (1 + li['tipo'] / 100)), r.Sn, False):>17}"
        L.append(f"{li['desc'][:35]:<36}{li['qty']:>5}{net}{str(li['tipo']) + '%':>9}{fm(li['gross'], r.Sn, False):>19}")
    L.append("")
    if len(M["rows"]) == 1 and rng.random() < 0.4:
        M["base_impresa"] = False
        x = M["rows"][0]
        L += [f"{'Total (IVA incluido)':<50}{r.m(M['total']):>18}", f"{'  de los cuales IVA ' + fpct(x['tipo']) + '%':<50}{r.m(x['cuota']):>18}"]
    else:
        L.append(f"{rng.choice(['Total sin IVA', 'Subtotal (sin IVA)', 'Base imponible'])}: {r.m(M['base'])}")
        for x in M["rows"]:
            L.append(f"IVA {fpct(x['tipo'])}% {rng.choice(['sobre', 's/', 'base'])} {fm(x['base'], r.Sn, False)}: {r.m(x['cuota'])}")
        L.append(f"{rng.choice(['Total', 'Importe total', 'Total (IVA incluido)', 'Total pagado'])}: {r.m(M['total'])}")
    L += ["", rng.choice([f"Pagado con tarjeta terminada en {rng.randint(1000, 9999)}", "Forma de pago: tarjeta de crédito",
                          f"Saldo de la cuenta aplicado: {r.m(0.0)}", ""])]
    if rng.random() < 0.5:
        L.append("Esta factura ha sido emitida por el vendedor a través del marketplace en nombre del vendedor.")
    return L


# ---- SaaS (English / bilingual)
def render_saas(r: R):
    M, rng = r.M, r.rng
    em, rc = M["issuer"], M["receiver"]
    en = r.lang in ("en", "bi")
    W = r.W
    ttl = {"en": rng.choice(["Invoice", "INVOICE", "Receipt / Invoice"]), "bi": "Invoice / Factura", "es": "Factura", "ca": "Factura"}[r.lang]
    meta = [(rng.choice(["Invoice number", "Invoice #", "Invoice no."]) if en else "Número de factura", M["numero"]),
            (rng.choice(["Date of issue", "Invoice date", "Date"]) if en else "Fecha de emisión", r.date(M["d"])),
            (rng.choice(["Date due", "Due date"]) if en else "Fecha de vencimiento", r.date(M["d"] + dt.timedelta(days=rng.choice([0, 14, 30])), True))]
    if rng.random() < 0.5:
        meta.append(("Billing period" if en else "Periodo", f"{r.date(M['d'], True)} - {r.date(M['d'] + dt.timedelta(days=30), True)}"))
    kw = max(len(k) for k, _ in meta) + 3
    L = [ttl, ""] + [f"{k:<{kw}}{v}" for k, v in meta] + [""]
    vat = "VAT" if en else "NIF"
    me = [em["nombre"], em["direccion"], f"{vat} {_show_id(rng, em)}"]
    if rng.random() < 0.5:
        me.append(f"billing@{em['nombre'].split()[0].lower()}.example")
    bt = ["Bill to" if en else "Facturado a", rc["nombre"], rc["direccion"], f"{'VAT/NIF' if en else 'NIF'} {'ES' if rng.random() < 0.6 else ''}{rc['nif']}"]
    L += (_two_col(me, bt, W) if r.pick("saas_head", ["two_col", "stack"]) == "two_col" else me + [""] + bt)
    due_paid = rng.random() < 0.4
    L += ["", f"{r.m(M['total'])} {'due' if not due_paid else 'paid'} {r.date(M['d'], True)}" if en else
          f"{r.m(M['total'])} {'a pagar' if not due_paid else 'pagado'}", ""]
    L.append(f"{'Description' if en else 'Descripción':<40}{'Qty':>5}{'Unit price' if en else 'Precio':>14}{'Amount' if en else 'Importe':>14}")
    for li in M["lines"]:
        L.append(f"{li['desc'][:39]:<40}{fq(li['qty'], r.S):>5}{fm(li['price'], r.S):>14}{fm(li['importe'], r.S):>14}")
        if li.get("dto"):
            L.append(f"  {li['dto']}% off" if en else f"  Descuento {li['dto']}%")
    L.append("")
    x = M["rows"][0]
    rows = [("Subtotal", r.m(M["base"]))]
    if en and rng.random() < 0.5:
        rows.append(("Total excluding tax", r.m(M["base"])))
    if x["tipo"]:
        rows.append((f"{'VAT - Spain' if en else 'IVA'} ({fpct(x['tipo'])}% on {fm(x['base'], r.S)})" if en else f"IVA ({fpct(x['tipo'])}%)", r.m(x["cuota"])))
    else:
        rows.append(("VAT (0%)" if en else "IVA (0%)", r.m(0.0)))
    rows.append(("Total", r.m(M["total"])))
    if due_paid:
        rows += [("Amount paid" if en else "Importe pagado", r.m(M["total"])), ("Amount due" if en else "Importe pendiente", r.m(0.0))]
    else:
        rows.append(("Amount due" if en else "Importe a pagar", r.m(M["total"])))
    L += [f"{'':<20}{k:<38}{v:>16}" for k, v in rows]
    L += _legend_lines(r)
    if rng.random() < 0.5:
        L += ["", f"Questions? Contact support@{em['nombre'].split()[0].lower()}.example" if en else "Gracias por confiar en nosotros."]
    return L


# ---- utility bills
def render_util(r: R):
    M, rng = r.M, r.rng
    em, rc = M["issuer"], M["receiver"]
    u = M["extra"].get("util", "seguro")
    d = M["d"]
    W = r.W = rng.choice([64, 72, 80, 96])
    ttl = {"luz": ["FACTURA DE ELECTRICIDAD", "Factura de luz", "FACTURA - SUMINISTRO ELÉCTRICO"],
           "agua": ["FACTURA DE AGUA", "Factura del servicio de agua", "FACTURA SERVEI D'AIGUA"],
           "telecom": ["FACTURA", "Tu factura", "FACTURA DE SERVICIOS DE TELECOMUNICACIONES"],
           "seguro": ["FACTURA - RECIBO DE PRIMA", "FACTURA", "Factura de prima de seguro"]}[u]
    head = [em["nombre"].upper() if rng.random() < 0.5 else em["nombre"], f"{rng.choice(['CIF', 'NIF', 'C.I.F.'])}: {show_nif(rng, em['nif'])}"]
    if rng.random() < 0.6:
        head.append(em["direccion"])
    summary = [rng.choice(ttl), f"{rng.choice(['Nº factura', 'Número de factura', 'Nº de factura', 'Factura nº'])}: {M['numero']}",
               f"{rng.choice(['Fecha de emisión', 'Fecha factura', 'Fecha de expedición'])}: {r.date(d)}"]
    per0 = d - dt.timedelta(days=M["extra"].get("days", 30) + rng.randint(1, 5))
    if u != "seguro":
        summary.append(f"{rng.choice(['Periodo de facturación', 'Periodo', 'Periodo de consumo'])}: {r.date(per0, True)} - {r.date(d - dt.timedelta(days=rng.randint(1, 5)), True)}")
    else:
        summary.append(f"Póliza nº {M['extra']['poliza']}  Efecto: {r.date(d, True)}  Vencimiento: {r.date(d.replace(year=d.year + 1) if not (d.month == 2 and d.day == 29) else d + dt.timedelta(days=365), True)}")
    tot_lbl = rng.choice(["TOTAL IMPORTE FACTURA", "Total a pagar", "IMPORTE TOTAL", "Total factura", "TOTAL"])
    total_line = f"{tot_lbl}: {fm(M['total'], dict(r.S, cur='€'))}"
    who = ["Tomador", "Tomador del seguro", "Asegurado"] if u == "seguro" else ["Titular", "Titular del contrato", "Cliente"]
    where = ["Domicilio", "Dirección"] if u in ("seguro", "telecom") else ["Dirección de suministro", "Dirección", "Domicilio"]
    titular = [f"{rng.choice(who)}: {rc['nombre']}", f"{rng.choice(['NIF', 'NIF/CIF', 'DNI/CIF'])}: {show_nif(rng, rc['nif'])}",
               f"{rng.choice(where)}: {rc['direccion']}"]
    dist = []
    if u == "luz":
        dist += [f"CUPS: ES{rng.randint(10**15, 10**16 - 1)}{rng.choice(['AB', 'JN', 'QR', 'ZF'])}{rng.choice(['', '0F'])}",
                 f"Potencia contratada: {fpct(M['extra']['kw'])} kW", f"Consumo del periodo: {M['extra']['kwh']} kWh",
                 f"Lectura anterior: {rng.randint(10000, 60000)}  Lectura actual: real", f"Contrato nº {rng.randint(10**9, 10**10 - 1)}",
                 f"Consumo medio diario: {fpct(round(M['extra']['kwh'] / M['extra']['days'], 2))} kWh"]
    elif u == "agua":
        dist += [f"Contador nº {rng.randint(10**7, 10**8 - 1)}", f"Consumo: {M['extra']['m3']} m3",
                 f"Lectura anterior {rng.randint(100, 3000)} m3", f"Póliza de abono {rng.randint(100000, 999999)}"]
    elif u == "telecom":
        dist += [f"Línea {_phone(rng)}", f"Datos consumidos: {fpct(round(rng.uniform(0.5, 60), 1))} GB",
                 f"Nº de cliente: {rng.randint(10**7, 10**8 - 1)}", f"Importe pendiente de facturas anteriores: {r.m(0.0)}"]
    else:
        dist += [f"Ramo: {rng.choice(['Responsabilidad civil', 'Multirriesgo', 'Automóvil'])}", f"Mediador: {rng.randint(1000, 9999)}"]
    if rng.random() < 0.5:
        dist.append(f"Saldo anterior: {r.m(r2(rng.uniform(0, 300)))}")
    rng.shuffle(dist)
    dist = dist[: rng.randint(2, len(dist))]
    det = []
    det.append(rng.choice(["DETALLE DE LA FACTURA", "Detalle de conceptos", "DESGLOSE", "Conceptos facturados"]))
    for li in M["lines"]:
        det.append(f"  {li['desc']:<{max(W - 20, len(li['desc']) + 1)}}{fm(li['importe'], r.Sn, r.Sn is r.S):>16}")
    x = M["rows"][0]
    det.append(f"  {rng.choice(['Base imponible', 'Base IVA', 'Total base imponible', 'Subtotal'])}{'':<{max(1, W - 34)}}{r.m(M['base']):>16}")
    if x["tipo"]:
        det.append(f"  IVA {fpct(x['tipo'])}% {'s/ ' + fm(x['base'], r.Sn, False) if rng.random() < 0.5 else ''}".ljust(W - 18) + f"{r.m(x['cuota']):>16}")
    else:
        det.append(f"  {rng.choice(['Exento de IVA', 'IVA 0%'])}".ljust(W - 18) + f"{r.m(0.0):>16}")
    if M["suplidos"]:
        det.append(rng.choice(["  Otros conceptos (no sujetos a IVA):", "  Tributos por cuenta de terceros:", "  Tasas e impuestos no sujetos:"]))
        for dsc, a in M["suplidos"]:
            det.append(f"    {dsc:<{W - 22}}{r.m(a):>16}")
    det.append(f"  {tot_lbl}".ljust(W - 18) + f"{fm(M['total'], dict(r.S, cur='€')):>16}")
    if M["legend"]:
        det.append(M["legend"])
    pay = [f"{rng.choice(['Fecha de cargo', 'Se cargará en su cuenta el', 'Fecha prevista de cobro'])}: {r.date(d + dt.timedelta(days=rng.randint(3, 20)), True)}",
           f"{rng.choice(['Cuenta de cargo', 'IBAN', 'Domiciliado en'])}: {_iban(rng)[:-4]}****"]
    order = r.pick("util_order", ["summary_first", "summary_first", "titular_first", "two_col"])
    L = head + [""]
    if order == "titular_first":
        L += titular + [""] + summary + [total_line] + [""] + dist + [""] + det + [""] + pay
    elif order == "two_col":
        L += _two_col(summary + [total_line], titular, W) + [""] + _two_col(dist[:3], dist[3:], W) + [""] + det + [""] + pay
    else:
        box = summary + [total_line]
        bw = max(len(s) for s in box) + 2
        L += ["+" + "-" * bw + "+"] + [f"| {s:<{bw - 1}}|" for s in box] + ["+" + "-" * bw + "+", ""] + titular + [""] + dist + [""] + det + [""] + pay
    if u == "luz" and rng.random() < 0.5:
        L += ["", "Historial de consumo (kWh): " + "  ".join(f"{MES3['es'][(d.month - k) % 12]} {rng.randint(80, 2600)}" for k in range(2, 7))]
    return L


RENDERERS = {"ticket": render_ticket, "combustible": render_ticket, "marketplace": render_marketplace, "saas": render_saas,
             "luz": render_util, "agua": render_util, "telecom": render_util, "seguro": render_util}


# ------------------------------------------------------------------ build one invoice
def build_variado(rng: random.Random, species: str) -> tuple[dict, list[str]]:
    M = _new_model(rng, species, _pick_lang(rng, species))
    BUILDERS[species](rng, M)
    kind = M.get("numero_kind") or ("ticket" if species in ("ticket", "combustible") else ("rect" if M["tipo_doc"] == "rectificativa" else "std"))
    if kind == "std" and rng.random() < 0.15 and species not in ("saas",):
        M["serie"] = _serie_split(rng, M["d"])
        M["numero"] = M["serie"][2]
    else:
        M["numero"] = _numero(rng, M["d"], kind)
    if species in INCL_SPECIES:
        _finalize_incl(M)
    else:
        _finalize(M)
        if species == "anticipo":
            M["anticipo"] = r2(M["total"] * M["anticipo_frac"])
            M["a_pagar"] = r2(M["total"] - M["anticipo"])
    r = R(rng, M)
    lines = RENDERERS.get(species, render_general)(r)
    S = r.S
    r.style.update(date=r.ds, money=f"{S['dec']}{S['thou'] or '_'}{S['cur'] or '-'}{S['pos'][:2]}", w=str(r.W))
    style = "|".join([species, M["lang"]] + [f"{k}={v}" for k, v in sorted(r.style.items())])
    return _truth(M, style), lines


# ------------------------------------------------------------------ negatives
def _neg_truth(kind, own, lang, L):
    return {"es_factura": False, "tipo_documento": "no_factura", "emisor": None, "receptor": None, "numero": None,
            "fecha": None, "base_imponible": None, "desglose_iva": [], "cuota_iva": None, "recargo_equivalencia": None,
            "retencion_irpf": None, "total": None, "moneda": None, "direccion": None, "categoria": None,
            "_meta": {"layout": "var_neg_" + kind, "idioma": lang, "descuadre": False, "mis_nifs": [own["nif"]],
                      "ocr_noise": False, "especie": "neg_" + kind, "estilo": "neg_" + kind}}


def build_negativo(rng: random.Random, kind: str) -> tuple[dict, list[str]]:
    own = _own(rng, persona=True if kind == "recibo_autonomos" else None)
    cat = rng.choice(GASTO_CATS)
    other = _supplier(rng, cat)
    d = _rand_date(rng)
    S = _money_style(rng, "es")
    ds = fdate(d, _date_style(rng, "es"), "es")
    m = lambda v: fm(v, S)  # noqa: E731
    n = rng.randint(1, 9999)
    items = E.CATALOG[cat]["items"]
    lines = _lines(rng, items, d, rng.randint(1, 4), rate=21, dto_p=0)
    base = r2(sum(li["importe"] for li in lines))
    iva = r2(base * 0.21)
    tot = r2(base + iva)
    tbl = [f"{li['desc'][:44]:<46}{fq(li['qty'], S):>5}{fm(li['importe'], S, False):>14}" for li in lines]
    nl = lambda: rng.choice(["NIF", "CIF", "N.I.F."])  # noqa: E731
    if kind == "presupuesto":
        L = [other["nombre"], f"{nl()}: {other['nif']}", other["direccion"], "",
             f"{rng.choice(['PRESUPUESTO', 'Presupuesto', 'OFERTA COMERCIAL', 'PRESSUPOST'])} {rng.choice(['Nº', 'núm.', 'Ref.'])} P-{d.year}-{n:04d}",
             f"Fecha: {ds}", f"Cliente: {own['nombre']}  {nl()}: {own['nif']}", ""] + tbl + [
            "", f"Base imponible: {m(base)}", f"IVA 21%: {m(iva)}", f"TOTAL PRESUPUESTO: {m(tot)}", "",
            rng.choice(["Validez de la oferta: 30 días.", "Presupuesto válido 15 días. No incluye trabajos no especificados.",
                        "Para aceptar el presupuesto, devuélvalo firmado."])]
    elif kind == "proforma":
        L = [other["nombre"], f"{nl()}: {other['nif']}", "", f"{rng.choice(['FACTURA PROFORMA', 'PROFORMA', 'Factura pro forma'])} {n}/{d.year}",
             f"Fecha: {ds}", f"Cliente: {own['nombre']}  NIF: {own['nif']}", ""] + tbl + [
            "", f"Base imponible: {m(base)}", f"IVA 21%: {m(iva)}", f"Total: {m(tot)}", "",
            rng.choice(["Documento sin validez fiscal. La factura definitiva se emitirá tras el pago.",
                        "Este documento no es una factura. Pago por adelantado mediante transferencia."])]
    elif kind == "albaran":
        L = [other["nombre"], f"CIF {other['nif']}", "", f"{rng.choice(['ALBARÁN DE ENTREGA', 'ALBARÁN', 'Nota de entrega', 'ALBARÀ'])} Nº {n:05d}",
             f"Fecha de entrega: {ds}", f"Destinatario: {own['nombre']}", "", "Ref.   Descripción                         Cantidad"]
        for li in lines:
            L.append(f"{rng.randint(1000, 9999)}   {li['desc'][:34]:<34}{fq(li['qty'], S):>10}")
        L += ["", "Recibí conforme: ______________", rng.choice(["Mercancía sin valorar. Se facturará a fin de mes.", "Bultos: 3   Peso: 24 kg"])]
    elif kind == "albaran_valorado":
        L = [other["nombre"], f"{nl()}: {other['nif']}", "", f"ALBARÁN VALORADO Nº A{d.year % 100}-{n:05d}", f"Fecha: {ds}",
             f"Cliente: {own['nombre']}  {nl()} {own['nif']}", ""] + tbl + ["", f"Importe neto: {m(base)}", f"IVA 21%: {m(iva)}",
                                                                            f"Total albarán: {m(tot)}", "",
                                                                            "Este albarán no es factura. Se incluirá en la factura mensual."]
    elif kind == "pedido":
        L = [own["nombre"], f"NIF {own['nif']}", "", f"{rng.choice(['HOJA DE PEDIDO', 'PEDIDO DE COMPRA', 'ORDEN DE COMPRA', 'Purchase order'])} Nº {n}",
             f"Fecha: {ds}", f"Proveedor: {other['nombre']} ({other['nif']})", ""] + tbl + ["",
             f"Importe estimado: {m(base)} + IVA ({m(tot)})", "Plazo de entrega: 7 días. Indiquen el nº de pedido en la factura."]
    elif kind == "recibo_pago":
        inv = _numero(rng, d)
        L = [other["nombre"], f"{nl()}: {other['nif']}", "", rng.choice(["RECIBO", "JUSTIFICANTE DE PAGO", "Recibí", "CARTA DE PAGO"]),
             f"Nº recibo: {n}", f"Fecha: {ds}", "",
             f"Hemos recibido de {own['nombre']} (NIF {own['nif']}) la cantidad de {m(tot)}",
             f"en concepto de pago de la factura nº {inv} (base {fm(base, S, False)} + IVA {fm(iva, S, False)}).",
             f"Forma de pago: {rng.choice(['transferencia', 'efectivo', 'tarjeta', 'Bizum'])}", "", "Firma y sello:"]
    elif kind == "extracto":
        L = [f"Banco {rng.choice(E.WORDS)}", rng.choice(["EXTRACTO DE CUENTA", "Movimientos de la cuenta", "EXTRACTE DE COMPTE"]),
             f"Titular: {own['nombre']}  NIF: {own['nif']}", f"IBAN {_iban(rng)}", f"Periodo: {E.MESES[d.month - 1]} {d.year}", "",
             "Fecha       Concepto                               Importe       Saldo"]
        bal = r2(rng.uniform(500, 9000))
        for i in range(rng.randint(4, 10)):
            mv = r2(rng.uniform(-600, 900))
            bal = r2(bal + mv)
            dd = d + dt.timedelta(days=i * 3)
            L.append(f"{dd.strftime('%d/%m/%Y')}  {rng.choice(['Recibo ', 'Transf. ', 'Pago tarjeta ', 'Comisión ', 'Fra. '])}{rng.choice(E.WORDS)[:22]:<28}{fm(mv, S, False):>12}{fm(bal, S, False):>12}")
    elif kind == "nomina":
        bruto = r2(rng.uniform(1200, 3600))
        irpf, ss = r2(bruto * 0.12), r2(bruto * 0.0635)
        L = [other["nombre"], f"CIF: {other['nif']}", rng.choice(["RECIBO INDIVIDUAL JUSTIFICATIVO DEL PAGO DE SALARIOS", "NÓMINA", "Hoja de salario"]),
             f"Trabajador: {E.person(rng)}   NIF: {N.fake_dni(rng)}", f"Periodo: {E.MESES[d.month - 1]} {d.year}", "",
             f"Salario base {fm(bruto, S, False):>20}", f"Total devengado {fm(bruto, S, False):>17}",
             f"Retención IRPF 12% {fm(irpf, S, False):>14}", f"Cotización S.S. 6,35% {fm(ss, S, False):>11}",
             f"LÍQUIDO A PERCIBIR {fm(r2(bruto - irpf - ss), S, False):>14}"]
    elif kind == "recordatorio":
        L = [other["nombre"], "", rng.choice(["Asunto: recordatorio de pago", "AVISO DE IMPAGO", "Recordatorio: factura vencida"]), "",
             f"Estimado/a {own['nombre']}:",
             f"Le recordamos que la factura nº {_numero(rng, d)} de fecha {ds}, por importe de {m(tot)} (base {fm(base, S, False)} + IVA {fm(iva, S, False)}),",
             "se encuentra pendiente de pago. Si ya ha realizado el pago, ignore este mensaje.", f"IBAN: {_iban(rng)}", "", "Atentamente,", other["nombre"]]
    elif kind == "carta":
        L = [other["nombre"], other["direccion"], "", own["nombre"], ds, "", "Estimado cliente:",
             "Nos complace informarle de nuestras nuevas tarifas para el próximo año.",
             f"A partir del día 1 el precio de '{lines[0]['desc']}' será de {m(lines[0]['importe'])} más IVA.",
             "Quedamos a su disposición para cualquier consulta.", "", "Atentamente,", other["nombre"]]
    elif kind == "contrato":
        L = [rng.choice(["CONTRATO DE PRESTACIÓN DE SERVICIOS", "CONTRATO DE ARRENDAMIENTO DE LOCAL", "CONTRACTE DE SERVEIS"]), "",
             f"En {rng.choice(E.CITIES)[0]}, a {ds}", "", "REUNIDOS", f"De una parte, {own['nombre']}, con NIF {own['nif']}.",
             f"De otra parte, {other['nombre']}, con NIF {other['nif']}.", "", "CLÁUSULAS",
             f"Primera.- El prestador realizará el servicio de {lines[0]['desc'].lower()}.",
             f"Segunda.- El precio será de {m(base)} más IVA ({m(iva)}), total {m(tot)}, pagaderos mediante factura mensual.",
             "Tercera.- El contrato tendrá una duración de un año."]
    elif kind == "certificado_retenciones":
        b = r2(rng.uniform(2000, 30000))
        L = [other["nombre"], f"NIF: {other['nif']}", "", "CERTIFICADO DE RETENCIONES E INGRESOS A CUENTA DEL IRPF", f"Ejercicio {d.year - 1}", "",
             f"Perceptor: {own['nombre']}  NIF: {own['nif']}", f"Clave de percepción: G (actividades profesionales)",
             f"Importe íntegro satisfecho: {m(b)}", f"Retenciones practicadas (15%): {m(r2(b * 0.15))}", "",
             f"Y para que conste, se expide el presente certificado en {rng.choice(E.CITIES)[0]}, a {ds}."]
    elif kind == "aviso_seguro":
        prima = r2(rng.uniform(150, 1200))
        ips = r2(prima * 0.08)
        L = [E.company(rng, rng.choice(E.CATALOG["seguros"]["names"]))["nombre"], "", "AVISO DE RENOVACIÓN DE PÓLIZA", f"Póliza nº {rng.randint(10**7, 10**8)}",
             f"Tomador: {own['nombre']}  NIF: {own['nif']}", f"Fecha de efecto de la renovación: {ds}", "",
             f"Prima neta: {m(prima)}", f"Impuestos y recargos: {m(ips)}", f"Prima total anual: {m(r2(prima + ips))}", "",
             "El recibo se cargará en su cuenta en la fecha de efecto. Este aviso no es un recibo ni una factura."]
    elif kind == "recibo_autonomos":
        base_c = r2(rng.choice([950.98, 1000.0, 1200.0, 1500.0, 1700.0]))
        cuota = r2(base_c * 0.314)
        L = ["TESORERÍA GENERAL DE LA SEGURIDAD SOCIAL", "RECIBO DE LIQUIDACIÓN DE COTIZACIONES - RÉGIMEN ESPECIAL TRABAJADORES AUTÓNOMOS",
             f"Titular: {own['nombre']}  DNI/NIE: {own['nif']}", f"Nº afiliación: {rng.randint(10**10, 10**11)}",
             f"Periodo de liquidación: {MES['es'][d.month - 1]} {d.year}", f"Base de cotización: {m(base_c)}",
             f"Tipo: 31,40%", f"Cuota a ingresar: {m(cuota)}", f"Fecha de cargo: {ds}", f"Entidad: Banco {rng.choice(E.WORDS)}  IBAN {_iban(rng)}"]
    else:  # recibo_app: payment receipt from an invoicing app referencing an invoice
        inv = _numero(rng, d)
        app = rng.choice(["Factulandia", "Cobralo", "QuickFactu", "InvoiceNow"])
        L = [f"{app} - Recibo de pago", "", f"Pago recibido de {own['nombre']}", f"para {other['nombre']} (NIF {other['nif']})", "",
             f"Factura: {inv}", f"Importe de la factura: {m(tot)}", f"Importe pagado: {m(tot)}", f"Fecha de pago: {ds}",
             f"Método: {rng.choice(['Tarjeta Visa ****' + str(rng.randint(1000, 9999)), 'SEPA', 'PayPal'])}", f"ID transacción: {rng.randint(10**9, 10**10)}",
             "", "Este recibo confirma el pago. La factura se adjunta por separado."]
    lang = "es"
    return _neg_truth(kind, own, lang, L), L


# ------------------------------------------------------------------ public API
def generate_variado(n: int, seed: int, neg_p: float = 0.2, noise_p: float = 0.0) -> list[dict]:
    """n varied documents, deterministic for a seed. noise_p > 0 applies generate.py's OCR noise."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        while True:
            if rng.random() < neg_p:
                truth, lines = build_negativo(rng, rng.choice(NEG_KINDS))
            else:
                truth, lines = build_variado(rng, rng.choices(SPECIES, weights=SPECIES_W)[0])
            text = "\n".join(x.rstrip() for x in lines).strip("\n") + "\n"
            if len(text) <= MAX_CHARS:  # the SFT prompt truncates longer texts (llm.user_prompt): totals would be cut
                break
        if noise_p and rng.random() < noise_p:
            text = ocr_noise(rng, text)
            truth["_meta"]["ocr_noise"] = True
        out.append({"id": f"var-{seed}-{i:05d}", "text": text, "truth": truth})
    return out


if __name__ == "__main__":  # quick look: python -m facturalocal.synth.variado [n] [seed]
    import sys
    for row in generate_variado(int(sys.argv[1]) if len(sys.argv) > 1 else 3, int(sys.argv[2]) if len(sys.argv) > 2 else 0):
        print("=" * 30, row["id"], row["truth"]["_meta"]["layout"])
        print(row["text"])
