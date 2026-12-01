"""Synthetic Spanish invoice generator: (text, ground truth) pairs.

Every entity is invented. Tax ids are checksum-valid but random.
"""
from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path

from ..parse import fmt_es
from . import entities as E
from .noise import ocr_noise

TRAIN_LAYOUTS = ["clasica", "compacta", "ticket", "minuta", "multi_iva", "catalan", "saas", "suministro"]
HOLDOUT_LAYOUTS = ["tabla_resumen", "email_texto"]
# Written after the rules engine was tuned; never used to tune rules nor to train (blind check).
HOLDOUT2_LAYOUTS = ["moderna", "marketplace"]
NEGATIVE_KINDS = ["presupuesto", "albaran", "pedido", "carta", "extracto", "nomina", "contrato",
                  "proforma", "recordatorio"]

RE_RATES = {21: 5.2, 10: 1.4, 4: 0.5, 0: 0.0}


# ------------------------------------------------------------------ helpers
def r2(x: float) -> float:
    return round(x + 1e-9, 2) if x >= 0 else -round(-x + 1e-9, 2)


def money(rng: random.Random, v: float, style: str | None = None) -> str:
    style = style or rng.choice(["es", "es", "es", "es_eur", "es_eur", "eur_word", "plain"])
    if style == "plain":
        return f"{v:.2f}"
    s = fmt_es(v)
    if style == "es_eur":
        return f"{s} €"
    if style == "eur_word":
        return f"{s} EUR"
    return s


def fmt_date(rng: random.Random, d: dt.date, lang: str = "es") -> str:
    style = rng.choice(["dmy", "dmy", "dmy", "dmy-", "dmy2", "txt", "iso"])
    if style == "dmy":
        return d.strftime("%d/%m/%Y")
    if style == "dmy-":
        return d.strftime("%d-%m-%Y")
    if style == "dmy2":
        return d.strftime("%d/%m/%y")
    if style == "iso":
        return d.isoformat()
    if lang == "ca":
        mes = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre",
               "octubre", "novembre", "desembre"][d.month - 1]
        prep = "d'" if mes[0] in "aeiou" else "de "
        return f"{d.day} {prep}{mes} de {d.year}"
    return f"{d.day} de {E.MESES[d.month - 1]} de {d.year}"


def inv_number(rng: random.Random, d: dt.date, rect: bool = False, ticket: bool = False) -> str:
    y = d.year
    n = rng.randint(1, 2400)
    if ticket:
        return rng.choice([f"T{rng.randint(1, 9)}-{rng.randint(100000, 999999)}",
                           f"{rng.randint(1000, 9999)}/{rng.randint(100000, 999999)}",
                           f"FS-{y}-{n:05d}"])
    if rect:
        return rng.choice([f"R-{y}/{n:04d}", f"RECT-{y}-{n:03d}", f"A{y % 100}/{n:04d}"])
    return rng.choice([f"{y}/{n:04d}", f"F-{y}-{n:04d}", f"A-{n:04d}", f"FAC{y % 100}-{n:05d}",
                       f"{y % 100}/{n:03d}", f"{n:06d}", f"FV{y}{n:05d}", f"{y}-{n}"])


def nif_label(rng, lang="es"):
    if lang == "ca":
        return rng.choice(["NIF:", "NIF", "CIF:"])
    return rng.choice(["NIF:", "CIF:", "C.I.F.:", "N.I.F.:", "NIF/CIF:", "CIF"])


def show_nif(rng, v: str) -> str:
    s = rng.random()
    if s < 0.1:
        return "ES" + v
    if s < 0.18:
        return f"{v[:-1]}-{v[-1]}"
    if s < 0.24 and v[0].isalpha() and not v[0] in "XYZ":
        return f"{v[0]}-{v[1:]}"
    return v


# ------------------------------------------------------------------ document model
def _rand_date(rng: random.Random) -> dt.date:
    start = dt.date(2025, 1, 1)
    return start + dt.timedelta(days=rng.randint(0, 690))  # up to ~Nov 2026


def build_invoice(rng: random.Random, layout: str, own: dict | None = None,
                  force_dir: str | None = None, mismatch_p: float = 0.08) -> dict:
    own = own or E.company(rng, "@person" if rng.random() < 0.4 else None)
    lang = "ca" if layout == "catalan" else "es"
    direction = force_dir or ("ingreso" if rng.random() < 0.25 else "gasto")
    if layout in ("ticket", "suministro", "saas", "marketplace") and direction == "ingreso":
        direction = "gasto"
    if layout == "minuta" and direction == "gasto" and rng.random() < 0.5:
        pass

    # category + parties
    if direction == "gasto":
        if layout == "ticket":
            cat = rng.choice(["combustible_vehiculo", "viajes_dietas", "material_oficina", "compras_mercaderias",
                              "otros_gastos"])
        elif layout == "suministro":
            cat = rng.choice(["suministros", "telefonia_internet"])
        elif layout == "saas":
            cat = rng.choice(["software_suscripciones", "software_suscripciones", "telefonia_internet", "formacion"])
        elif layout == "minuta":
            cat = rng.choice(["servicios_profesionales", "servicios_profesionales", "alquiler", "publicidad_marketing",
                              "reparaciones_mantenimiento"])
        elif layout == "multi_iva":
            cat = rng.choice(["compras_mercaderias", "compras_mercaderias", "viajes_dietas", "formacion"])
        else:
            cat = rng.choice(list(E.CATALOG))
        spec = E.CATALOG[cat]
        tmpl = rng.choice(spec["names"])
        if layout == "minuta":
            tmpl = "@person"
        issuer = E.company(rng, tmpl)
        receiver = own
        items = spec["items"]
    else:
        cat = "ingreso"
        spec = {}
        issuer = own
        receiver = E.company(rng, "@person" if rng.random() < 0.15 else None)
        items = E.INCOME_ITEMS

    d = _rand_date(rng)
    rect = layout in ("clasica", "compacta", "catalan", "tabla_resumen", "email_texto", "moderna", "compuesta") and rng.random() < 0.06
    ticket = layout == "ticket"

    # lines
    n_lines = 1 if layout in ("suministro",) and rng.random() < 0.3 else rng.randint(1, 4 if not ticket else 5)
    if layout == "multi_iva":
        n_lines = rng.randint(2, 5)
    lines = []
    for _ in range(n_lines):
        desc, lo, hi, rate = rng.choice(items)
        desc = desc.format(mes=E.MESES[d.month - 1], litros=rng.randint(20, 60))
        qty = rng.choice([1, 1, 1, 1, 2, 3, 5, 10]) if hi < 200 else 1
        price = r2(rng.uniform(lo, hi) / (qty if qty > 3 else 1))
        lines.append({"descripcion": desc, "cantidad": qty, "precio": price, "importe": r2(qty * price), "tipo": rate})
    if layout == "multi_iva" and len({li["tipo"] for li in lines}) < 2:
        lines[-1]["tipo"] = rng.choice([t for t in (4, 10, 21) if t != lines[0]["tipo"]])
    if (layout != "multi_iva" and cat not in ("compras_mercaderias", "formacion", "viajes_dietas")) or \
            layout in ("saas", "suministro", "minuta", "ticket"):
        rate0 = lines[0]["tipo"]
        for li in lines:
            li["tipo"] = rate0
    if ticket:  # tickets: single rate, simplified
        for li in lines:
            li["tipo"] = lines[0]["tipo"]
    if direction == "ingreso" and rng.random() < 0.05:
        for li in lines:  # intracomunitaria / exenta sale
            li["tipo"] = 0

    sign = -1 if rect else 1
    for li in lines:
        li["importe"] = sign * li["importe"]
        li["precio"] = sign * li["precio"]

    # desglose
    by_rate: dict[int, float] = {}
    for li in lines:
        by_rate[li["tipo"]] = r2(by_rate.get(li["tipo"], 0) + li["importe"])
    recargo_on = (layout != "marketplace" and direction == "gasto" and cat == "compras_mercaderias" and layout in ("clasica", "multi_iva", "compacta")
                  and rng.random() < 0.3)
    desglose = []
    for t in sorted(by_rate, reverse=True):
        b = by_rate[t]
        row = {"tipo": float(t), "base": b, "cuota": r2(b * t / 100)}
        if recargo_on and t:
            row["recargo_tipo"] = RE_RATES[t]
            row["recargo"] = r2(b * RE_RATES[t] / 100)
        desglose.append(row)
    if ticket:  # price incl. IVA, base derived from total
        t = lines[0]["tipo"]
        for li in lines:
            li["importe_iva_incl"] = r2(li["importe"] * (1 + t / 100))
        tot = r2(sum(li["importe_iva_incl"] for li in lines))
        b = r2(tot / (1 + t / 100))
        desglose = [{"tipo": float(t), "base": b, "cuota": r2(tot - b)}]

    base = r2(sum(x["base"] for x in desglose))
    cuota = r2(sum(x["cuota"] for x in desglose))
    recargo = r2(sum(x.get("recargo", 0) for x in desglose))

    irpf = None
    irpf_rate = None
    if not ticket and layout != "marketplace":
        if direction == "gasto" and issuer.get("persona") and spec.get("irpf"):
            irpf_rate = spec["irpf"] if cat == "alquiler" else rng.choice([15, 15, 15, 7])
        elif direction == "gasto" and cat == "alquiler" and rng.random() < 0.7:
            irpf_rate = 19
        elif direction == "ingreso" and own.get("persona") and not receiver.get("persona") and rng.random() < 0.7:
            irpf_rate = rng.choice([15, 15, 7])
        if layout == "minuta" and irpf_rate is None:
            irpf_rate = 15
    if irpf_rate:
        irpf = {"tipo": float(irpf_rate), "importe": r2(abs(base) * irpf_rate / 100) * sign}
    total = r2(base + cuota + recargo - (irpf["importe"] if irpf else 0))

    # optional arithmetic tampering (printed values do not add up)
    descuadre = False
    if rng.random() < mismatch_p:
        descuadre = True
        delta = rng.choice([1, -1]) * rng.choice([0.5, 1.0, 3.0, 10.0, 21.0, 100.0, round(rng.uniform(2, 60), 2)])
        total = r2(total + delta)

    exento_txt = spec.get("exento") if all(x["tipo"] == 0 for x in desglose) else None
    if exento_txt is None and all(x["tipo"] == 0 for x in desglose):
        exento_txt = rng.choice(["Operación exenta de IVA", "Inversión del sujeto pasivo (art. 84.Uno.2º LIVA)",
                                 "Entrega intracomunitaria exenta (art. 25 LIVA)"])

    doc = {
        "es_factura": True,
        "tipo_documento": "rectificativa" if rect else ("factura_simplificada" if ticket else "factura"),
        "emisor": {"nombre": issuer["nombre"], "nif": issuer["nif"]},
        "receptor": ({"nombre": receiver["nombre"], "nif": receiver["nif"]} if not ticket or rng.random() < 0.15
                     else {"nombre": None, "nif": None}),
        "numero": inv_number(rng, d, rect, ticket),
        "fecha": d.isoformat(),
        "base_imponible": base,
        "desglose_iva": [{"tipo": x["tipo"], "base": x["base"], "cuota": x["cuota"]} for x in desglose],
        "cuota_iva": cuota,
        "recargo_equivalencia": recargo,
        "retencion_irpf": irpf,
        "total": total,
        "moneda": "EUR",
        "direccion": direction,
        "categoria": cat,
        # meta (not model targets)
        "_meta": {
            "layout": layout, "idioma": lang, "descuadre": descuadre, "mis_nifs": [own["nif"]],
            "rectifica": inv_number(rng, d - dt.timedelta(days=rng.randint(5, 60))) if rect else None,
            "exento_txt": exento_txt, "desglose_full": desglose,
            "emisor_dir": issuer["direccion"], "receptor_dir": receiver["direccion"],
            "lineas": lines, "vencimiento": (d + dt.timedelta(days=rng.choice([0, 15, 30, 60]))).isoformat(),
        },
    }
    return doc


# ------------------------------------------------------------------ layouts (text)
def _hdr_party(rng, p_name, p_nif, p_dir, lang="es", label=None):
    out = []
    if label:
        out.append(label)
    out.append(p_name)
    if rng.random() < 0.85:
        out.append(p_dir)
    out.append(f"{nif_label(rng, lang)} {show_nif(rng, p_nif)}")
    return out


def _lines_table(rng, doc, lang="es", show_rate=False):
    L = []
    if lang == "ca":
        L.append(f"{'Descripció':<46}{'Quant.':>7}{'Preu':>12}{'Import':>13}")
    else:
        L.append(rng.choice([f"{'Concepto':<46}{'Cant.':>7}{'Precio':>12}{'Importe':>13}",
                             f"{'Descripción':<46}{'Uds':>7}{'P.Unit.':>12}{'Total':>13}"]))
    for li in doc["_meta"]["lineas"]:
        rate = f" ({li['tipo']:g}%)" if show_rate else ""
        L.append(f"{(li['descripcion'] + rate)[:45]:<46}{li['cantidad']:>7}{fmt_es(li['precio']):>12}{fmt_es(li['importe']):>13}")
    return L


def _totals_block(rng, doc, lang="es", width=78):
    m = doc["_meta"]
    L = []
    pad = lambda label, val: f"{label:>{width - 18}}{val:>18}"  # noqa: E731
    if lang == "ca":
        lb_base, lb_iva, lb_tot = "Base imposable", "IVA", rng.choice(["Total factura", "Total a pagar", "TOTAL"])
    else:
        lb_base = rng.choice(["Base imponible", "Base Imponible", "BASE IMPONIBLE", "Subtotal", "B. Imponible", "Importe neto"])
        lb_iva = rng.choice(["IVA", "I.V.A.", "Cuota IVA", "IVA"])
        lb_tot = rng.choice(["TOTAL", "Total factura", "TOTAL FACTURA", "Total a pagar", "Importe total", "TOTAL EUROS"])
    full = m["desglose_full"]
    if len(full) == 1:
        L.append(pad(lb_base + ":", money(rng, doc["base_imponible"])))
        x = full[0]
        L.append(pad(f"{lb_iva} {x['tipo']:g}%:", money(rng, x["cuota"])))
        if x.get("recargo") is not None and x.get("recargo_tipo"):
            L.append(pad(f"Recargo equivalencia {x['recargo_tipo']:g}%:", money(rng, x["recargo"])))
    else:
        L.append(f"{'Tipo':>20}{'Base':>16}{'Cuota':>14}" + ("{:>14}".format("R.E.") if doc["recargo_equivalencia"] else ""))
        for x in full:
            row = f"{(lb_iva + ' ' + format(x['tipo'], 'g') + '%'):>20}{fmt_es(x['base']):>16}{fmt_es(x['cuota']):>14}"
            if doc["recargo_equivalencia"]:
                row += f"{fmt_es(x.get('recargo', 0)):>14}"
            L.append(row)
        L.append(pad(lb_base + ":", money(rng, doc["base_imponible"])))
        L.append(pad(f"Total {lb_iva}:", money(rng, doc["cuota_iva"])))
        if doc["recargo_equivalencia"]:
            L.append(pad("Total recargo equivalencia:", money(rng, doc["recargo_equivalencia"])))
    if doc["retencion_irpf"]:
        r = doc["retencion_irpf"]
        lab = "Retenció IRPF" if lang == "ca" else rng.choice(["Retención IRPF", "IRPF", "Ret. IRPF", "Retención I.R.P.F."])
        L.append(pad(f"{lab} {r['tipo']:g}%:", money(rng, -r["importe"])))
    L.append(pad(lb_tot + ":", money(rng, doc["total"], rng.choice(["es_eur", "es", "eur_word"]))))
    if m["exento_txt"]:
        L.append(m["exento_txt"])
    return L


def _footer(rng, doc, lang="es"):
    L = []
    if rng.random() < 0.6:
        iban = "ES" + "".join(str(rng.randint(0, 9)) for _ in range(22))
        iban = " ".join(iban[i:i + 4] for i in range(0, 24, 4))
        L.append(("Forma de pagament: transferència  IBAN " if lang == "ca" else
                  rng.choice(["Forma de pago: transferencia  IBAN ", "Pago por transferencia a ", "Domiciliación bancaria "])) + iban)
    if rng.random() < 0.5:
        L.append(rng.choice(["Inscrita en el Registro Mercantil de Girona, Tomo 2.345, Folio 12, Hoja GI-45678",
                             "Sus datos se tratarán conforme al RGPD (UE) 2016/679.",
                             "Gracias por su confianza.", "Vencimiento: " + doc["_meta"]["vencimiento"]]))
    return L


def lay_clasica(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    L = _hdr_party(rng, em["nombre"], em["nif"], m["emisor_dir"])
    if rng.random() < 0.5:
        L.append(f"Tel. 9{rng.randint(10000000, 99999999)}  info@{em['nombre'].split()[0].lower()}.example")
    L.append("")
    title = "FACTURA RECTIFICATIVA" if doc["tipo_documento"] == "rectificativa" else rng.choice(["FACTURA", "Factura", "FACTURA ORDINARIA"])
    L.append(f"{title:^78}")
    L.append("")
    numlab = rng.choice(["Nº Factura:", "Factura nº:", "Núm. factura:", "Número:", "Nº de factura:", "Fra. nº"])
    datelab = rng.choice(["Fecha:", "Fecha factura:", "Fecha de expedición:", "Fecha emisión:"])
    L.append(f"{numlab} {doc['numero']:<20}   {datelab} {fmt_date(rng, dt.date.fromisoformat(doc['fecha']))}")
    if m["rectifica"]:
        L.append(f"Rectifica a la factura nº {m['rectifica']} (devolución / abono)")
    L.append("")
    if rc["nombre"]:
        L += _hdr_party(rng, rc["nombre"], rc["nif"], m["receptor_dir"], label=rng.choice(["Cliente:", "Facturar a:", "DATOS DEL CLIENTE"]))
    L.append("")
    L += _lines_table(rng, doc, show_rate=len(m["desglose_full"]) > 1)
    L.append("-" * 78)
    L += _totals_block(rng, doc)
    L.append("")
    L += _footer(rng, doc)
    return L


def lay_compacta(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    title = "Factura rectificativa" if doc["tipo_documento"] == "rectificativa" else "Factura"
    L = [f"{em['nombre']} - {nif_label(rng)} {show_nif(rng, em['nif'])} - {m['emisor_dir']}", "",
         f"{title} {doc['numero']}  |  {fmt_date(rng, dt.date.fromisoformat(doc['fecha']))}"]
    if m["rectifica"]:
        L.append(f"Factura rectificada: {m['rectifica']}")
    if rc["nombre"]:
        L.append(f"Cliente: {rc['nombre']}  {nif_label(rng)} {show_nif(rng, rc['nif'])}")
    L.append("")
    for li in m["lineas"]:
        L.append(f"- {li['descripcion']}  x{li['cantidad']}  {money(rng, li['importe'])}")
    L.append("")
    L += [s.strip() for s in _totals_block(rng, doc, width=40)]
    L += _footer(rng, doc)
    return L


def lay_ticket(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    w = 40
    L = [em["nombre"].upper().center(w), m["emisor_dir"][:w].center(w), f"{nif_label(rng)} {show_nif(rng, em['nif'])}".center(w), ""]
    L.append(rng.choice(["FACTURA SIMPLIFICADA", "TICKET", "FRA. SIMPLIFICADA", "Factura simplificada"]))
    d = dt.date.fromisoformat(doc["fecha"])
    L.append(f"N: {doc['numero']}")
    L.append(f"{fmt_date(rng, d)}  {rng.randint(8, 21):02d}:{rng.randint(0, 59):02d}")
    L.append("-" * w)
    for li in m["lineas"]:
        L.append(f"{li['cantidad']} {li['descripcion'][:26]:<26}{fmt_es(li['importe_iva_incl']):>11}")
    L.append("-" * w)
    x = doc["desglose_iva"][0]
    L.append(f"{'TOTAL':<20}{money(rng, doc['total'], 'es_eur'):>20}")
    L.append(rng.choice(["IVA INCLUIDO", "(IVA incluido)", ""]))
    L.append(f"{'Tipo':<8}{'Base':>12}{'Cuota':>12}")
    L.append(f"{x['tipo']:g}%".ljust(8) + f"{fmt_es(x['base']):>12}{fmt_es(x['cuota']):>12}")
    if rc.get("nombre"):
        L.append(f"Cliente: {rc['nombre']} {rc['nif']}")
    L.append(rng.choice(["TARJETA ****" + str(rng.randint(1000, 9999)), "EFECTIVO", "Pago con tarjeta"]))
    L.append(rng.choice(["Gracias por su visita", "Conserve este ticket", "*** GRACIAS ***"]))
    return L


def lay_minuta(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    L = [em["nombre"], rng.choice(["Abogado", "Asesor fiscal", "Arquitecto técnico", "Diseñador gráfico", "Consultor", "Profesional"]),
         f"{rng.choice(['NIF', 'DNI', 'N.I.F.'])}: {show_nif(rng, em['nif'])}", m["emisor_dir"], ""]
    L.append(rng.choice(["MINUTA DE HONORARIOS", "FACTURA DE HONORARIOS", "FACTURA"]) +
             f"  Nº {doc['numero']}")
    L.append(f"{rng.choice(['Fecha', 'Lugar y fecha'])}: {fmt_date(rng, dt.date.fromisoformat(doc['fecha']))}")
    L.append("")
    if rc["nombre"]:
        L.append(f"A la atención de: {rc['nombre']}")
        L.append(f"{nif_label(rng)} {show_nif(rng, rc['nif'])}")
    L.append("")
    L.append("Por los servicios profesionales prestados:")
    for li in m["lineas"]:
        L.append(f"  {li['descripcion']:<55}{money(rng, li['importe']):>16}")
    L.append("")
    L += _totals_block(rng, doc, width=71)
    return L


def lay_multi(rng, doc):
    return lay_clasica(rng, doc)


def lay_catalan(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    L = _hdr_party(rng, em["nombre"], em["nif"], m["emisor_dir"], "ca")
    L.append("")
    title = "FACTURA RECTIFICATIVA" if doc["tipo_documento"] == "rectificativa" else "FACTURA"
    L.append(f"{title:^78}")
    L.append(f"Núm. factura: {doc['numero']}     Data: {fmt_date(rng, dt.date.fromisoformat(doc['fecha']), 'ca')}")
    if m["rectifica"]:
        L.append(f"Rectifica la factura núm. {m['rectifica']}")
    L.append("")
    if rc["nombre"]:
        L += _hdr_party(rng, rc["nombre"], rc["nif"], m["receptor_dir"], "ca", label="Client:")
    L.append("")
    L += _lines_table(rng, doc, "ca")
    L.append("-" * 78)
    L += _totals_block(rng, doc, "ca")
    L += _footer(rng, doc, "ca")
    return L


def lay_saas(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    L = [em["nombre"], rng.choice(["Recibo / Factura", "Factura", "Invoice / Factura"]), "",
         f"Número de factura   {doc['numero']}", f"Fecha de emisión    {fmt_date(rng, dt.date.fromisoformat(doc['fecha']))}",
         f"Fecha de pago       {fmt_date(rng, dt.date.fromisoformat(m['vencimiento']))}", "",
         f"{em['nombre']}", m["emisor_dir"], f"VAT / NIF: {show_nif(rng, em['nif'])}", "",
         "Facturado a", rc["nombre"] or "", f"NIF: {rc['nif'] or ''}", "",
         f"{'Descripción':<50}{'Importe':>14}"]
    for li in m["lineas"]:
        L.append(f"{li['descripcion']:<50}{money(rng, li['importe'], 'es_eur'):>14}")
    x = doc["desglose_iva"][0]
    L += ["", f"{'Subtotal':<50}{money(rng, doc['base_imponible'], 'es_eur'):>14}",
          f"{'IVA (' + format(x['tipo'], 'g') + '%)':<50}{money(rng, doc['cuota_iva'], 'es_eur'):>14}",
          f"{'Total':<50}{money(rng, doc['total'], 'es_eur'):>14}",
          f"{'Importe pagado':<50}{money(rng, doc['total'], 'es_eur'):>14}"]
    return L


def lay_suministro(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    d = dt.date.fromisoformat(doc["fecha"])
    L = [em["nombre"].upper(), f"{nif_label(rng)} {show_nif(rng, em['nif'])}", "",
         "FACTURA DE " + rng.choice(["ELECTRICIDAD", "SUMINISTRO", "SERVICIOS"]),
         f"Nº factura: {doc['numero']}", f"Fecha de emisión: {fmt_date(rng, d)}",
         f"Periodo de facturación: del {(d - dt.timedelta(days=30)).strftime('%d/%m/%Y')} al {(d - dt.timedelta(days=1)).strftime('%d/%m/%Y')}",
         f"Titular: {rc['nombre']}   NIF titular: {show_nif(rng, rc['nif'])}",
         f"CUPS: ES{rng.randint(10**15, 10**16 - 1)}AB", "", "RESUMEN DE LA FACTURA"]
    for li in m["lineas"]:
        L.append(f"  {li['descripcion']:<50}{money(rng, li['importe']):>16}")
    if rng.random() < 0.5:
        L.append(f"  {'Impuesto eléctrico (incluido en base)':<50}{'':>16}")
    L.append("")
    L += _totals_block(rng, doc, width=68)
    L.append(f"Fecha de cargo: {fmt_date(rng, dt.date.fromisoformat(m['vencimiento']))}")
    return L


# --- holdout layouts (never used for training) ---
def lay_tabla_resumen(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    d = dt.date.fromisoformat(doc["fecha"])
    title = "FACTURA RECTIFICATIVA" if doc["tipo_documento"] == "rectificativa" else "FACTURA"
    L = [f"{title:<40}{em['nombre']:>38}", f"{'':<40}{('NIF ' + em['nif']):>38}", f"{'':<40}{m['emisor_dir'][:38]:>38}", "",
         f"{'NÚMERO':<20}{'FECHA':<20}{'CLIENTE':<38}",
         f"{doc['numero']:<20}{d.strftime('%d.%m.%Y'):<20}{(rc['nombre'] or '')[:38]:<38}",
         f"{'':<40}{('NIF ' + (rc['nif'] or '')):<38}", ""]
    for li in m["lineas"]:
        L.append(f"{li['descripcion'][:60]:<60}{fmt_es(li['importe']):>18}")
    L.append("")
    has_irpf = doc["retencion_irpf"] is not None
    hdr = f"{'BASE':>14}{'% IVA':>8}{'IVA':>12}" + (f"{'RE':>10}" if doc["recargo_equivalencia"] else "") + (f"{'IRPF':>12}" if has_irpf else "") + f"{'TOTAL':>16}"
    L.append(hdr)
    rates = "+".join(format(x["tipo"], "g") for x in doc["desglose_iva"])
    row = f"{fmt_es(doc['base_imponible']):>14}{rates:>8}{fmt_es(doc['cuota_iva']):>12}"
    if doc["recargo_equivalencia"]:
        row += f"{fmt_es(doc['recargo_equivalencia']):>10}"
    if has_irpf:
        row += f"{fmt_es(-doc['retencion_irpf']['importe']):>12}"
    row += f"{fmt_es(doc['total']):>16}"
    L.append(row)
    if m["exento_txt"]:
        L.append(m["exento_txt"])
    return L


def lay_email_texto(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    d = dt.date.fromisoformat(doc["fecha"])
    kind = "factura rectificativa" if doc["tipo_documento"] == "rectificativa" else "factura"
    x = doc["desglose_iva"][0]
    iva_txt = (f"IVA al {x['tipo']:g}% de {fmt_es(doc['cuota_iva'])} euros" if len(doc["desglose_iva"]) == 1
               else f"IVA de {fmt_es(doc['cuota_iva'])} euros (varios tipos)")
    L = [f"Asunto: {kind.capitalize()} {doc['numero']}", "",
         f"Estimado cliente, {rc['nombre'] or ''}:", "",
         f"Le remitimos la {kind} número {doc['numero']} con fecha {fmt_date(rng, d)}, emitida por "
         f"{em['nombre']} (NIF {em['nif']}) a nombre de {rc['nombre'] or ''} (NIF {rc['nif'] or ''}).",
         f"Concepto: {m['lineas'][0]['descripcion']}.",
         f"Base imponible de {fmt_es(doc['base_imponible'])} euros, {iva_txt}"
         + (f", retención de IRPF del {doc['retencion_irpf']['tipo']:g}% por {fmt_es(doc['retencion_irpf']['importe'])} euros" if doc["retencion_irpf"] else "")
         + (f", recargo de equivalencia de {fmt_es(doc['recargo_equivalencia'])} euros" if doc["recargo_equivalencia"] else "")
         + f". Importe total: {fmt_es(doc['total'])} euros.", "",
         "Un saludo,", em["nombre"]]
    return L


def _dots(label: str, value: str, width: int = 60) -> str:
    return f"{label} " + "." * max(3, width - len(label) - len(value) - 2) + f" {value}"


def lay_moderna(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    d = dt.date.fromisoformat(doc["fecha"])
    mes = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][d.month - 1]
    eur = lambda v: f"EUR {fmt_es(v)}"  # noqa: E731
    title = "FACTURA RECTIFICATIVA / CREDIT NOTE" if doc["tipo_documento"] == "rectificativa" else "INVOICE / FACTURA"
    L = [title, "", em["nombre"], m["emisor_dir"], f"N.I.F./VAT: ES{em['nif']}", "",
         _dots("Factura", doc["numero"]), _dots("Emitida el", f"{d.day:02d}-{mes}-{d.year}"),
         _dots("Vence el", dt.date.fromisoformat(m["vencimiento"]).strftime("%d/%m/%Y")), ""]
    if m["rectifica"]:
        L.append(_dots("Corrige la factura", m["rectifica"]))
    if rc["nombre"]:
        L += ["Datos de facturación", f"  {rc['nombre']}", f"  N.I.F./VAT: ES{rc['nif']}", ""]
    for li in m["lineas"]:
        L.append(_dots(f"{li['cantidad']} × {li['descripcion']}", eur(li["importe"]), 70))
    L.append("")
    L.append(_dots("Importe neto", eur(doc["base_imponible"])))
    for x in doc["desglose_iva"]:
        L.append(_dots(f"IVA ({x['tipo']:g} %) sobre {fmt_es(x['base'])}", eur(x["cuota"])))
    if doc["recargo_equivalencia"]:
        L.append(_dots("Recargo de equivalencia", eur(doc["recargo_equivalencia"])))
    if doc["retencion_irpf"]:
        L.append(_dots(f"Retención IRPF ({doc['retencion_irpf']['tipo']:g} %)", eur(-doc["retencion_irpf"]["importe"])))
    L.append(_dots("Total a pagar", eur(doc["total"])))
    if m["exento_txt"]:
        L.append(m["exento_txt"])
    return L


def lay_marketplace(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    d = dt.date.fromisoformat(doc["fecha"])
    L = [f"Vendido por {em['nombre']} · NIF {em['nif']}", m["emisor_dir"], "",
         f"Pedido nº {rng.randint(100, 999)}-{rng.randint(1000000, 9999999)}-{rng.randint(1000000, 9999999)}",
         f"Fecha del pedido: {(d - dt.timedelta(days=rng.randint(0, 4))).strftime('%d/%m/%Y')}", "",
         ("Factura rectificativa" if doc["tipo_documento"] == "rectificativa" else "Factura") + f" nº de factura: {doc['numero']}",
         f"Fecha de factura / fecha de entrega: {d.strftime('%d/%m/%Y')}"]
    if rc["nombre"]:
        L += [f"Dirección de facturación: {rc['nombre']}, NIF {rc['nif']}"]
    L += ["", f"{'Artículo':<44}{'Uds.':>5}{'Precio (IVA incl.)':>20}"]
    for li in m["lineas"]:
        incl = r2(li["importe"] * (1 + li["tipo"] / 100))
        L.append(f"{li['descripcion'][:43]:<44}{li['cantidad']:>5}{fmt_es(incl):>20}")
    L += ["", f"{'Total (IVA incluido)':<49}{fmt_es(doc['total']) + ' €':>20}"]
    for x in doc["desglose_iva"]:
        L.append(f"{'  de los cuales IVA ' + format(x['tipo'], 'g') + '%':<49}{fmt_es(x['cuota']) + ' €':>20}")
    return L


# ---- combinatorial layout family (used only for SFT v2: more format diversity) ----
_LBL = {
    "num": ["Nº factura", "Factura nº", "Número de factura", "Núm. factura", "Invoice no.", "Ref. factura", "Factura",
            "Nº doc.", "Serie/Número", "Fra."],
    "date": ["Fecha", "Fecha factura", "Fecha de emisión", "F. emisión", "Date", "Data", "Fecha expedición", "Emitida"],
    "base": ["Base imponible", "Subtotal", "Neto", "Importe neto", "Base", "Total base", "Suma", "B.I."],
    "iva": ["IVA", "I.V.A.", "Cuota IVA", "Impuesto (IVA)", "VAT", "Imp. IVA"],
    "total": ["Total", "TOTAL", "Total factura", "Importe total", "Total a pagar", "Total EUR", "A pagar", "Total documento"],
    "irpf": ["Retención IRPF", "IRPF", "Ret. IRPF", "Retención"],
    "client": ["Cliente", "Facturar a", "Datos cliente", "Destinatario", "Para", "Comprador", "Bill to"],
    "nif": ["NIF", "CIF", "N.I.F.", "NIF/CIF", "DNI", "VAT", "Id. fiscal"],
}


def lay_compuesta(rng, doc):
    m = doc["_meta"]
    em, rc = doc["emisor"], doc["receptor"]
    d = dt.date.fromisoformat(doc["fecha"])
    pick = lambda k: rng.choice(_LBL[k])  # noqa: E731
    up = rng.random() < 0.25
    sep = rng.choice([": ", " ", ":  ", " - ", " | "])
    kv = rng.choice(["inline", "dots", "right"])
    W = rng.choice([60, 72, 80])

    def line(label, val):
        label = label.upper() if up else label
        if kv == "dots":
            return _dots(label, val, W)
        if kv == "right":
            return f"{label + ':':<{W - 18}}{val:>18}"
        return f"{label}{sep}{val}"

    def eur(v):
        st = rng.choice(["es", "es_eur", "eur_pre", "eur_word"])
        return f"EUR {fmt_es(v)}" if st == "eur_pre" else money(rng, v, st if st != "eur_pre" else "es")

    nif_lab = pick("nif")
    header = [em["nombre"].upper() if rng.random() < 0.3 else em["nombre"]]
    if rng.random() < 0.7:
        header.append(m["emisor_dir"])
    header.append(f"{nif_lab}{rng.choice([': ', ' ', ' nº '])}{show_nif(rng, em['nif'])}")
    if rng.random() < 0.3:
        header.append(f"Tel. 9{rng.randint(10000000, 99999999)}")
    title = ("FACTURA RECTIFICATIVA" if doc["tipo_documento"] == "rectificativa" else rng.choice(["FACTURA", "Factura", "FACTURA", "INVOICE"]))
    meta = [line(pick("num"), doc["numero"]), line(pick("date"), fmt_date(rng, d))]
    if rng.random() < 0.4:
        meta.append(line(rng.choice(["Vencimiento", "Fecha de pago", "Vence"]), dt.date.fromisoformat(m["vencimiento"]).strftime("%d/%m/%Y")))
    if rng.random() < 0.3:
        meta.append(line(rng.choice(["Pedido", "Su referencia", "Albarán nº"]), f"{rng.randint(1000, 99999)}"))
    if m["rectifica"]:
        meta.append(line("Rectifica a la factura", m["rectifica"]))
    client = []
    if rc["nombre"]:
        cl = pick("client")
        client = [f"{cl}:", rc["nombre"], f"{pick('nif')}: {show_nif(rng, rc['nif'])}"] if rng.random() < 0.6 else \
                 [f"{cl}: {rc['nombre']} ({pick('nif')} {rc['nif']})"]
    blocks = [header, [title] + meta, client] if rng.random() < 0.6 else [[title], header, client, meta]
    L = []
    for b in blocks:
        if b:
            L += b + [""]
    for li in m["lineas"]:
        if rng.random() < 0.5:
            L.append(f"{li['descripcion'][:44]:<46}{li['cantidad']:>4}{fmt_es(li['precio']):>12}{fmt_es(li['importe']):>12}")
        else:
            L.append(f"{li['descripcion']}  {li['cantidad']} x {fmt_es(li['precio'])} = {fmt_es(li['importe'])}")
    L.append("")
    if not doc["retencion_irpf"] and not doc["recargo_equivalencia"] and rng.random() < 0.18:
        # IVA-included receipt: base not printed (target base = total − IVA)
        L.append(line(rng.choice(["Total (IVA incluido)", "Importe total IVA incl.", "TOTAL con IVA"]), eur(doc["total"])))
        for x in doc["desglose_iva"]:
            L.append(line(rng.choice([f"de los cuales IVA {x['tipo']:g}%", f"IVA incluido ({x['tipo']:g}%)",
                                      f"Cuota IVA {x['tipo']:g}% incluida"]), eur(x["cuota"])))
        L += _footer(rng, doc)
        return L
    tot = [line(pick("base"), eur(doc["base_imponible"]))]
    for x in doc["desglose_iva"]:
        if len(doc["desglose_iva"]) > 1 or rng.random() < 0.5:
            tot.append(line(f"{pick('iva')} {x['tipo']:g}% s/ {fmt_es(x['base'])}", eur(x["cuota"])))
        else:
            tot.append(line(f"{pick('iva')} ({x['tipo']:g}%)", eur(x["cuota"])))
    if doc["recargo_equivalencia"]:
        tot.append(line("Recargo de equivalencia", eur(doc["recargo_equivalencia"])))
    if doc["retencion_irpf"]:
        tot.append(line(f"{pick('irpf')} {doc['retencion_irpf']['tipo']:g}%", eur(-doc["retencion_irpf"]["importe"])))
    tot.append(line(pick("total"), eur(doc["total"])))
    L += tot
    if m["exento_txt"]:
        L.append(m["exento_txt"])
    L += _footer(rng, doc)
    return L


LAYOUTS = {"clasica": lay_clasica, "compacta": lay_compacta, "ticket": lay_ticket, "minuta": lay_minuta,
           "multi_iva": lay_multi, "catalan": lay_catalan, "saas": lay_saas, "suministro": lay_suministro,
           "tabla_resumen": lay_tabla_resumen, "email_texto": lay_email_texto,
           "moderna": lay_moderna, "marketplace": lay_marketplace, "compuesta": lay_compuesta}
TRAIN_LAYOUTS_V2 = TRAIN_LAYOUTS + ["compuesta"] * 4  # SFT v2: ~1/3 of invoices from the combinatorial family


# ------------------------------------------------------------------ negatives
def build_negative(rng: random.Random, kind: str, own: dict | None = None) -> dict:
    own = own or E.company(rng, "@person" if rng.random() < 0.4 else None)
    other = E.company(rng, rng.choice(E.CATALOG[rng.choice(list(E.CATALOG))]["names"]))
    d = _rand_date(rng)
    ds = fmt_date(rng, d)
    amt = r2(rng.uniform(50, 3000))
    n = rng.randint(1, 999)
    desc = rng.choice(rng.choice(list(E.CATALOG.values()))["items"])[0].format(mes=E.MESES[d.month - 1], litros=40)
    if kind == "presupuesto":
        L = [other["nombre"], f"CIF: {other['nif']}", "", f"PRESUPUESTO Nº P-{d.year}-{n:03d}", f"Fecha: {ds}",
             f"Cliente: {own['nombre']}", "", f"{desc:<50}{fmt_es(amt):>14}", "",
             f"Base imponible: {fmt_es(amt)}", f"IVA 21%: {fmt_es(r2(amt * .21))}", f"Total presupuesto: {fmt_es(r2(amt * 1.21))} €",
             "Validez de la oferta: 30 días. Este documento no es una factura."]
    elif kind == "proforma":
        L = [other["nombre"], f"NIF: {other['nif']}", "", f"FACTURA PROFORMA {n}/{d.year}", f"Fecha: {ds}",
             f"Cliente: {own['nombre']}  NIF: {own['nif']}", f"{desc:<50}{fmt_es(amt):>14}",
             f"Base imponible: {fmt_es(amt)}", f"IVA 21%: {fmt_es(r2(amt * .21))}", f"Total: {fmt_es(r2(amt * 1.21))} €",
             "Documento sin validez fiscal. La factura definitiva se emitirá tras el pago."]
    elif kind == "albaran":
        L = [other["nombre"], f"CIF {other['nif']}", "", f"ALBARÁN DE ENTREGA Nº {n:05d}", f"Fecha de entrega: {ds}",
             f"Destinatario: {own['nombre']}", "", "Ref.   Descripción                         Cantidad"]
        for i in range(rng.randint(1, 4)):
            L.append(f"{rng.randint(1000, 9999)}   {desc[:34]:<34}{rng.randint(1, 20):>10}")
        L += ["", "Recibí conforme: ______________", "Mercancía sin valorar. Se facturará a fin de mes."]
    elif kind == "pedido":
        L = [own["nombre"], f"NIF {own['nif']}", "", f"HOJA DE PEDIDO Nº {n}", f"Fecha: {ds}", f"Proveedor: {other['nombre']}",
             f"{desc:<50}{rng.randint(1, 30):>6} uds", f"Importe estimado: {fmt_es(amt)} € + IVA", "Plazo de entrega: 7 días"]
    elif kind == "carta":
        L = [other["nombre"], other["direccion"], "", f"{own['nombre']}", ds, "",
             "Estimado cliente:", "Nos complace informarle de nuestras nuevas tarifas para el próximo año. ",
             f"A partir del día 1 el precio de '{desc}' será de {fmt_es(amt)} € más IVA.",
             "Quedamos a su disposición para cualquier consulta.", "", "Atentamente,", other["nombre"]]
    elif kind == "extracto":
        L = [f"Banco {rng.choice(E.WORDS)}", "EXTRACTO DE CUENTA", f"Titular: {own['nombre']}  NIF: {own['nif']}",
             f"IBAN ES{rng.randint(10**21, 10**22 - 1)}", f"Periodo: {E.MESES[d.month - 1]} {d.year}", "",
             "Fecha       Concepto                               Importe       Saldo"]
        bal = r2(rng.uniform(500, 9000))
        for i in range(rng.randint(4, 9)):
            mv = r2(rng.uniform(-600, 900))
            bal = r2(bal + mv)
            dd = d + dt.timedelta(days=i * 3)
            L.append(f"{dd.strftime('%d/%m/%Y')}  {rng.choice(['Recibo ', 'Transf. ', 'Pago tarjeta ', 'Comisión '])}{rng.choice(E.WORDS)[:22]:<28}{fmt_es(mv):>12}{fmt_es(bal):>12}")
    elif kind == "nomina":
        bruto = r2(rng.uniform(1200, 3200))
        L = [other["nombre"], f"CIF: {other['nif']}", "RECIBO INDIVIDUAL JUSTIFICATIVO DEL PAGO DE SALARIOS",
             f"Trabajador: {E.person(rng)}   NIF: {E.nif.fake_dni(rng)}", f"Periodo: {E.MESES[d.month - 1]} {d.year}", "",
             f"Salario base {fmt_es(bruto):>20}", f"Total devengado {fmt_es(bruto):>17}",
             f"Retención IRPF 12% {fmt_es(r2(bruto * .12)):>14}", f"Contingencias comunes 4,70% {fmt_es(r2(bruto * .047)):>8}",
             f"LÍQUIDO A PERCIBIR {fmt_es(r2(bruto * .833)):>14}"]
    elif kind == "contrato":
        L = ["CONTRATO DE PRESTACIÓN DE SERVICIOS", "", f"En Figueres, a {ds}", "", "REUNIDOS",
             f"De una parte, {own['nombre']}, con NIF {own['nif']}.", f"De otra parte, {other['nombre']}, con NIF {other['nif']}.",
             "", "CLÁUSULAS", f"Primera.- El prestador realizará el servicio de {desc.lower()}.",
             f"Segunda.- El precio será de {fmt_es(amt)} euros más IVA, pagaderos mediante factura mensual.",
             "Tercera.- El contrato tendrá una duración de un año."]
    else:  # recordatorio
        L = [other["nombre"], "", f"Asunto: recordatorio de pago", "", f"Estimado/a {own['nombre']}:",
             f"Le recordamos que la factura nº {inv_number(rng, d)} de fecha {ds}, por importe de {fmt_es(amt)} €,",
             "se encuentra pendiente de pago. Si ya ha realizado el pago, ignore este mensaje.", "", "Atentamente,", other["nombre"]]
    return {"es_factura": False, "tipo_documento": "no_factura", "emisor": None, "receptor": None, "numero": None,
            "fecha": None, "base_imponible": None, "desglose_iva": [], "cuota_iva": None, "recargo_equivalencia": None,
            "retencion_irpf": None, "total": None, "moneda": None, "direccion": None, "categoria": None,
            "_meta": {"layout": "neg_" + kind, "idioma": "es", "descuadre": False, "mis_nifs": [own["nif"]], "lines_text": L}}


# ------------------------------------------------------------------ public API
def render_text(rng: random.Random, doc: dict) -> str:
    if not doc["es_factura"]:
        lines = doc["_meta"]["lines_text"]
    else:
        lines = LAYOUTS[doc["_meta"]["layout"]](rng, doc)
    return "\n".join(lines).rstrip() + "\n"


def make_example(rng: random.Random, layouts: list[str], neg_p: float = 0.18, noise_p: float = 0.3,
                 own: dict | None = None, mismatch_p: float = 0.08) -> dict:
    if rng.random() < neg_p:
        doc = build_negative(rng, rng.choice(NEGATIVE_KINDS), own=own)
    else:
        doc = build_invoice(rng, rng.choice(layouts), own=own, mismatch_p=mismatch_p)
    text = render_text(rng, doc)
    noisy = rng.random() < noise_p
    if noisy:
        text = ocr_noise(rng, text)
    doc["_meta"]["ocr_noise"] = noisy
    doc["_meta"].pop("lines_text", None)
    return {"text": text, "truth": doc}


def generate(n: int, seed: int, split: str = "train", **kw) -> list[dict]:
    rng = random.Random(seed)
    layouts = {"holdout": HOLDOUT_LAYOUTS, "holdout2": HOLDOUT2_LAYOUTS, "train_v2": TRAIN_LAYOUTS_V2}.get(split, TRAIN_LAYOUTS)
    out = []
    for i in range(n):
        ex = make_example(rng, layouts, **kw)
        ex["id"] = f"{split}-{seed}-{i:05d}"
        out.append(ex)
    return out


def write_jsonl(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
