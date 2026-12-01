"""Document-type detection, income/expense direction and expense category."""
from __future__ import annotations

import re
from functools import lru_cache

from . import nif as N
from .config import PKG_DIR
from .parse import strip_accents
from .textclf import NaiveBayes

MODELS_DIR = PKG_DIR / "models"

CATEGORIAS = [
    "compras_mercaderias", "alquiler", "reparaciones_mantenimiento", "servicios_profesionales",
    "transporte_mensajeria", "seguros", "servicios_bancarios", "publicidad_marketing", "suministros",
    "telefonia_internet", "combustible_vehiculo", "software_suscripciones", "material_oficina",
    "viajes_dietas", "formacion", "equipos_informaticos", "tributos_tasas", "otros_gastos",
]
CUENTA_PGC = {
    "compras_mercaderias": "600", "alquiler": "621", "reparaciones_mantenimiento": "622",
    "servicios_profesionales": "623", "transporte_mensajeria": "624", "seguros": "625",
    "servicios_bancarios": "626", "publicidad_marketing": "627", "suministros": "628",
    "telefonia_internet": "629", "combustible_vehiculo": "629", "software_suscripciones": "629",
    "material_oficina": "629", "viajes_dietas": "629", "formacion": "629",
    "equipos_informaticos": "217", "tributos_tasas": "631", "otros_gastos": "629", "ingreso": "705",
}

# High-precision keyword rules (checked on the issuer name first, then whole text).
KEYWORDS = [
    # a wholesaler sells merchandise whatever its trade ("Majorista Llibreria …"). Not "distribuidora": electricity and
    # fuel distributors carry it too (and every electricity bill prints "empresa distribuidora")
    ("compras_mercaderias", r"\b(majorista|mayorista)\b"),
    ("combustible_vehiculo", r"\bitv\b|inspeccion tecnica de vehiculos|gasolin|gasoleo|carburante|diesel|estacion de servicio|parking|aparcamiento|aparcament|parquing|peaje|autopista"),
    ("suministros", r"energia|\belectrica\b|comercializadora|\bkwh\b|\bcups\b|aigues|aguas de|consumo agua|gas natural|endesa|iberdrola"),
    ("telefonia_internet", r"telecom|fibra|linea movil|comunicaciones|telefon"),
    ("seguros", r"seguro|mutua|poliza|correduria"),
    ("servicios_bancarios", r"\bbanco\b|caixabank|\bla caixa\b|caixa d.estalvis|comision (mantenimiento|tpv|transferencia)"),
    ("viajes_dietas", r"\bhotel\b|hostal|restaurante|\brestaurant\b|\bbar\b|menu del dia|billete tren|\btaxi\b|desayuno|\bvtc\b|trayecto|\btrip\b|alojamiento|billete de avion|\bvuelo\b|dietas?\b"),
    ("tributos_tasas", r"ajuntament|ayuntamiento|\btasa\b|consorci"),
    ("software_suscripciones", r"software|suscripcion|licencia anual|hosting|\bcloud\b|\bapps?\b|almacenamiento en la nube"),
    ("alquiler", r"alquiler|arrendamiento|\blloguer|coworking|\bcowork\b|\brenta\b|inmobiliaria|lloguers|patrimonial|renting|leasing"),
    ("servicios_profesionales", r"gestoria|psicolog|col.?legiad|colegiad|asesoria|assessoria|abogad|advocad|honorarios|consultoria|traduccion jurada|traduccio jurada|traductor|interpret jurat|translation|translations|ingenieria|enginyeria|arquitectura|notaria|gabinet laboral|nominas|nomines|seguros sociales|assegurances socials"),
    ("transporte_mensajeria", r"transportes|\btransports\b|mensajeria|missatgeria|envios urgentes|logistica|\bportes\b|envio paquete|paquete nacional|paqueteria|\bcorreos\b|correus|certificado con acuse|burofax"),
    ("publicidad_marketing", r"grafica|rotulos|rotols|rotulacio|estudi creatiu|estudio creativo|maquetacion|folleto|triptico|publicidad|imprenta|flyers|\bcampana\b|\bseo\b|agencia .* digital|roll-?up|catalogos|tarjetas de visita|\blonas?\b|vinilos"),
    ("material_oficina", r"papeleria|ofimatica|material de oficina|folios|toner"),
    ("equipos_informaticos", r"informatica|portatil|monitor|impresora|\bssd\b|tecnologia|electronica"),
    ("formacion", r"academia|formacion|libreria|\bcurso\b|escola"),
    ("reparaciones_mantenimiento", r"talleres|instal.?lacions|instalaciones|instalador|lampisteria|electricistas?\b|mantenimiento|manteniment|ascensor|montacargas|bricolatge|\bbrico\b|pintura plastica|fontaneria|climatizacion|reparacio|averia|reformas?\b|reformes|\bconstrucci(?:o|on|ons|ones)\b|albanileria|alicatado|fusteria|carpinteria|electricidad|ferreteria|bricolaj|materiales de construccion|materials de construccio|cerrajeria"),
    ("compras_mercaderias", r"distribuciones|distribucions|distribuidora|envases|envasos|packaging|embalajes?\b|bobina|magatzem|majorista|mayoristas|alimentacion|suministros industriales"),
    ("otros_gastos", r"floristeria|limpiezas?\b|netej|neteg|lavanderia|seguridad"),
]

NEGATIVE_RULES = [
    r"\bpresupuesto\b", r"\bproforma\b", r"\balbaran\b", r"\balbara (de lliurament|valorat)\b", r"hoja de pedido", r"extracto de cuenta",
    r"recibo individual justificativo", r"\bcontrato de\b", r"recordatorio de pago", r"no es una factura",
    r"sin validez fiscal",
]


@lru_cache(maxsize=4)
def _model(name: str) -> NaiveBayes | None:
    p = MODELS_DIR / f"{name}.json"
    return NaiveBayes.load(p) if p.is_file() else None


def detect(text: str) -> tuple[str, float]:
    """Return (tipo_documento, confidence). tipo ∈ factura|factura_simplificada|rectificativa|no_factura."""
    t = strip_accents(text.lower())
    neg_hits = sum(bool(re.search(r, t)) for r in NEGATIVE_RULES)
    head = "\n".join(t.splitlines()[:12])
    strong_title = re.search(r"^\s*(factura|fra\.|minuta|ticket|recibo\s*[-/]\s*factura|invoice)", head, re.M)
    pos = sum(bool(re.search(r, t)) for r in [r"\bfactura\b|\bfra\.|\bticket\b|simplificada|minuta", r"\biva\b|i\.v\.a|\bcuota\b",
                                               r"base imponible|base imposable|subtotal|\bbase\b",
                                               r"\btotal\b|liquido a (percibir|pagar)", r"\b(nif|cif|dni)\b|n\.i\.f|c\.i\.f"])
    nb = _model("tipo_documento")
    if nb is not None:
        label, p = nb.predict(text)
    else:
        label, p = ("factura" if pos >= 3 else "no_factura"), 0.6
    # documents ABOUT an invoice, never the invoice itself
    invoice_head = re.search(r"^\s*(factura|fra\.|ticket|invoice)", head, re.M)
    if re.search(r"justificante de (la )?transferencia|comprobante de (la )?transferencia|orden de transferencia", t) \
            and not re.search(r"base imponible|base imposable", t) and not invoice_head:
        return "no_factura", 0.88
    if re.search(r"adjunt\w*\W+(la|su|nuestra)\W+factura|(enviamos|remitimos)\W+(adjunta\W+)?(la|su)\W+factura|adjunta\W+(le|les)\W+(enviamos|remitimos)", t) \
            and not re.search(r"base imponible|base imposable|subtotal|\b(nif|cif)\b", t) and not invoice_head:
        return "no_factura", 0.85
    title = "\n".join(t.splitlines()[:4])  # these words only decide when they are the document's title
    title = re.sub(r"(?<=\s)[\-–'\"“”*]+(?=\w)", "", title)  # OCR: "LIQUIDACIÓN DE -PRÉSTAMO"
    if re.search(r"ticket regalo|tiquet regal|certificado de retenciones|certificat de retencions|liquidacion de prestamo|"
                 r"liquidacion de intereses|cuadro de amortizacion|aviso de cargo|liquidacion de cotizaciones|"
                 r"tesoreria general de la seguridad social|albaran de entrega|albaran valorado|albara de lliurament|albara valorat|"
                 r"confirmacion de(l| su| tu)? pedido|confirmacio de (la |la seva )?comanda|order confirmation", title) and not invoice_head:
        return "no_factura", 0.88
    # an order e-mail ("Asunto: COMANDA / PEDIDO para el viernes") that mentions how to invoice it, with no IVA
    if re.search(r"^\s*(asunto|subject|assumpte)\s*:.*\b(pedido|comanda|encargo|order)\b", head, re.M) and not invoice_head \
            and not re.search(r"base imponible|base imposable|\biva\b|i\.v\.a|\bcuota\b", t):
        return "no_factura", 0.85
    if re.search(r"^\s*(boletin|newsletter|butlleti)\b", head, re.M) and not invoice_head:
        return "no_factura", 0.85
    if re.search(r"comunidad de propietarios|comunitat de propietaris", head) and re.search(r"^\s*rebut|^\s*recibo", head, re.M) \
            and not re.search(r"^\s*factura", head, re.M):
        return "no_factura", 0.85
    if neg_hits and not (strong_title and label != "no_factura" and neg_hits == 1 and p > 0.95):
        if re.search(r"proforma|sin validez fiscal|no es una factura|presupuesto", t) or label == "no_factura":
            return "no_factura", max(p, 0.9) if label == "no_factura" else 0.85
    if label == "no_factura" and pos >= 4 and strong_title and not neg_hits:
        return "factura", 0.6
    if label != "no_factura" and pos < 2:
        return "no_factura", 0.6
    if label != "no_factura":
        # subtype only from explicit wording; NB decides invoice vs not-invoice
        p = sum(v for k, v in nb.predict_proba(text).items() if k != "no_factura") if nb is not None else p
        if re.search(r"rectificativa|rectifica (a )?la factura|factura rectificada|\babono\b", t):
            label = "rectificativa"
        elif re.search(r"factura simplificada|fra\. simplificada|\bticket\b|^\s*tique", t, re.M):
            label = "factura_simplificada"
        else:
            label = "factura"
    return label, p


def direction(emisor_nif: str | None, receptor_nif: str | None, mis_nifs: list[str]) -> tuple[str, float]:
    mis = {N.normalize(x) for x in mis_nifs if x}
    e, r = N.normalize(emisor_nif), N.normalize(receptor_nif)
    if not mis:
        return "desconocido", 0.0
    if e and e in mis:
        return "ingreso", 0.98
    if r and r in mis:
        return "gasto", 0.98
    return "gasto", 0.6  # receipts addressed to nobody (tickets) are almost always expenses


def category(text: str, emisor_nombre: str | None = None) -> tuple[str, float, str]:
    """Return (categoria, confianza, fuente)."""
    name = strip_accents((emisor_nombre or "").lower())
    for cat, rx in KEYWORDS:
        if name and re.search(rx, name):
            return cat, 0.93, "regla_emisor"
    # the business type is usually printed in the first lines ("TAXI FIGUERES", "HOTEL …", "FERRETERIA …")
    first = next((x for x in text.lower().splitlines() if x.strip()), "")
    head = strip_accents(re.split(r"\d|\||\b(?:nif|cif|n\.i\.f)\b", first)[0])
    for cat, rx in KEYWORDS:
        if re.search(rx, head):
            return cat, 0.88, "regla_cabecera"
    # item / concept lines (a description followed by an amount) say what was bought
    concept = []
    for ln in strip_accents(text.lower()).splitlines():
        if re.search(r"\d+[,\.]\d{2}", ln) and re.search(r"[a-z]{4,}", ln) and not re.search(
                r"total|base|iva|i\.v\.a|irpf|retenc|cuota|subtotal|importe|pagado|tarjeta|cambio|entregado|c/|calle|avda|nif|cif", ln):
            concept.append(ln)
    ctext = "\n".join(concept)
    if ctext:
        hits = [cat for cat, rx in KEYWORDS if re.search(rx, ctext)]
        if len(set(hits)) == 1:
            return hits[0], 0.8, "regla_concepto"
    nb = _model("categoria")
    if nb is not None:
        cat, p = nb.predict(text)
        if p >= 0.6:
            return cat, round(p, 3), "clasificador"
    t = strip_accents(text.lower())
    for cat, rx in KEYWORDS:
        if re.search(rx, t):
            return cat, 0.7, "regla_texto"
    if nb is not None:
        return cat, round(p, 3), "clasificador"
    return "otros_gastos", 0.3, "defecto"
