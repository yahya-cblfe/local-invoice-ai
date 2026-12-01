"""Build one realistic invoice and its gold JSON. Rendering is separate."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from scripts.catalog import (
    CATEGORIES,
    GOODS,
    ITEMS,
    LEGAL,
    MONTHS,
    NAME_LANG,
    PLACES,
    PROFESSIONAL,
    RECARGO,
    ROOTS,
    ACTIVITIES,
    STREETS,
    TAX,
    FIRST,
    LAST,
)
from scripts.money import money_str, q2
from scripts.schema_tools import canonical_dumps
from scripts.tax_ids import es_cif, es_iban, es_nie, es_nif, issuer_id, pt_nif

RECARGO_CANON = {money_str(Decimal(rate)): Decimal(extra) for rate, extra in RECARGO.items()}

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
SYSTEM_PROMPT = (ROOT / "prompts" / "system_es.txt").read_text(encoding="utf-8").strip()
USER_TEMPLATE = (ROOT / "prompts" / "user_es.txt").read_text(encoding="utf-8")


@dataclass
class Party:
    nombre: str
    nif: str
    direccion: str
    persona: bool


@dataclass
class Line:
    descripcion: str
    cantidad: Decimal
    precio_unitario: Decimal
    descuento_pct: Decimal
    tipo_iva: Decimal

    @property
    def base(self) -> Decimal:
        factor = (Decimal(100) - self.descuento_pct) / Decimal(100)
        return q2(self.cantidad * self.precio_unitario * factor)


@dataclass
class Invoice:
    language: str
    country: str
    currency: str
    layout: str
    emisor: Party
    receptor: Party | None
    fecha: date
    numero: str
    lineas: list[Line]
    irpf_impuesto: str | None
    irpf_tipo: Decimal
    categoria: str
    rectificativa: bool
    simplified: bool
    apply_recargo: bool
    category_printed: bool
    iban: str | None
    date_printed: str
    issuer_tax_printed: str
    client_tax_printed: str | None


def make_faker(language: str, seed: int):
    try:
        from faker import Faker
    except ImportError:
        return None
    preferred = {
        "es": "es_ES",
        "ca": "es_CA",
        "pt": "pt_PT",
        "fr": "fr_FR",
        "it": "it_IT",
        "de": "de_DE",
        "en_GB": "en_GB",
        "en_IE": "en_IE",
    }[language]
    try:
        fake = Faker(preferred)
    except Exception:
        fake = Faker("es_ES")
    fake.seed_instance(seed)
    return fake


_LEGAL_TOKENS = {
    "sl", "sa", "slu", "ltd", "limited", "gmbh", "gbr", "ohg", "kg", "ag", "ev",
    "lda", "sarl", "sas", "srl", "spa", "ug", "dac", "llp", "ek", "bv", "nv",
    "snc", "sasu", "coop", "scs", "sae",
}


def _legal_form_present(name: str) -> bool:
    tokens = []
    for raw in name.replace("&", " ").replace("/", " ").split():
        token = "".join(char for char in raw if char.isalnum()).lower()
        if token:
            tokens.append(token)
    # "S.Coop." collapses to "scoop", which is not the token "coop".
    # A second suffix would print "S.Coop. S.L.U.".
    return any(token in _LEGAL_TOKENS or "coop" in token for token in tokens)


def company_name(rng: random.Random, language: str, faker) -> str:
    suffix = rng.choice(LEGAL[language])
    if faker is not None:
        try:
            raw = faker.company()
        except Exception:
            raw = ""
        if raw:
            if _legal_form_present(raw):
                return raw
            return f"{raw} {suffix}"
    key = NAME_LANG[language]
    return f"{rng.choice(ACTIVITIES[language])} {rng.choice(ROOTS[key])} {suffix}"


def person_name(rng: random.Random, language: str, faker) -> str:
    if faker is not None:
        try:
            return faker.name()
        except Exception:
            pass
    key = NAME_LANG[language]
    return f"{rng.choice(FIRST[key])} {rng.choice(LAST[key])} {rng.choice(LAST[key])}"


def street_line(rng: random.Random, language: str) -> str:
    street = rng.choice(STREETS[language])
    number = rng.randint(1, 140)
    post, city, _region = rng.choice(PLACES[language])
    if language in ("en_GB", "en_IE"):
        return f"{number} {street}, {city} {post}"
    if language == "de":
        return f"{street} {number}, {post} {city}"
    if language == "fr":
        return f"{number} {street}, {post} {city}"
    floors = {
        "es": ["", ", bajos", ", 1º", ", 2º 1ª", ", entresuelo"],
        "ca": ["", ", baixos", ", 1r", ", 2n 1a"],
        "pt": ["", ", r/c", ", 1º", ", 2º"],
        "it": ["", ", int. 2", ", scala A"],
    }
    floor = rng.choice(floors.get(language, [""]))
    return f"{street} {number}{floor}, {post} {city}"


def _tax_id(rng: random.Random, language: str, persona: bool) -> str:
    country = TAX[language][0]
    if country == "ES":
        if persona:
            raw = es_nie(rng) if rng.random() < 0.12 else es_nif(rng)
        else:
            raw = es_cif(rng)
        return "ES" + raw
    if country == "PT":
        return pt_nif(rng, rng.choice("123") if persona else "5")
    return issuer_id(rng, country)


def make_party(rng: random.Random, language: str, persona: bool, faker) -> Party:
    nombre = person_name(rng, language, faker) if persona else company_name(rng, language, faker)
    return Party(
        nombre=nombre,
        nif=_tax_id(rng, language, persona),
        direccion=street_line(rng, language),
        persona=persona,
    )


def build_issuer_pool(master_seed: int, languages: list[str], per_language: int) -> dict[str, list[Party]]:
    pools: dict[str, list[Party]] = {}
    for language in languages:
        parties = []
        for index in range(per_language):
            rng = random.Random(f"{master_seed}:issuer:{language}:{index}")
            faker = make_faker(language, rng.randrange(2**31))
            persona = language in ("es", "ca") and rng.random() < 0.4
            parties.append(make_party(rng, language, persona, faker))
        pools[language] = parties
    return pools


def _rate(text: str) -> Decimal:
    return q2(Decimal(text))


def _print_date(fecha: date, language: str, rng: random.Random) -> str:
    month = MONTHS[language][fecha.month - 1]
    # Never print the ISO date. The gold fecha is ISO, so a page that already
    # shows 2026-03-15 would let the model copy it.
    if language in ("en_GB", "en_IE"):
        choices = [
            f"{fecha.day:02d}/{fecha.month:02d}/{fecha.year}",
            f"{fecha.day} {month} {fecha.year}",
        ]
    elif language == "de":
        choices = [
            f"{fecha.day:02d}.{fecha.month:02d}.{fecha.year}",
            f"{fecha.day}. {month} {fecha.year}",
        ]
    elif language == "pt":
        choices = [
            f"{fecha.day:02d}/{fecha.month:02d}/{fecha.year}",
            f"{fecha.day} de {month} de {fecha.year}",
        ]
    elif language == "ca":
        choices = [
            f"{fecha.day:02d}/{fecha.month:02d}/{fecha.year}",
            f"{fecha.day} de {month} de {fecha.year}",
        ]
    elif language in ("fr", "it"):
        choices = [
            f"{fecha.day:02d}/{fecha.month:02d}/{fecha.year}",
            f"{fecha.day} {month} {fecha.year}",
        ]
    else:
        choices = [
            f"{fecha.day:02d}/{fecha.month:02d}/{fecha.year}",
            f"{fecha.day:02d}-{fecha.month:02d}-{fecha.year}",
            f"{fecha.day} de {month} de {fecha.year}",
        ]
    return rng.choice(choices)


def _print_tax(nif: str, language: str, rng: random.Random) -> str:
    shown = nif
    if language in ("es", "ca") and nif.startswith("ES") and rng.random() < 0.75:
        shown = nif[2:]
    if rng.random() < 0.25:
        return " ".join(shown[i : i + 4] for i in range(0, len(shown), 4))
    return shown


def _invoice_number(rng: random.Random, year: int, seq: int, rectificativa: bool) -> str:
    patterns = [
        f"{year}-{seq:04d}",
        f"F{year}/{seq:04d}",
        f"FAC-{year % 100:02d}-{seq:05d}",
        f"A/{year}/{seq}",
    ]
    number = rng.choice(patterns)
    return f"R-{number}" if rectificativa else number


def _choose_rates(rng: random.Random, language: str, simplified: bool) -> list[Decimal]:
    standard, *rest = TAX[language][2]
    if simplified or rng.random() < 0.72 or not rest:
        return [_rate(standard)]
    if rng.random() < 0.75:
        return [_rate(rng.choice(rest))]
    return [_rate(standard), _rate(rng.choice(rest))]


def _withholding(rng: random.Random, language: str, categoria: str, emisor: Party, receptor: Party | None, simplified: bool):
    if simplified or receptor is None or not emisor.persona or categoria not in PROFESSIONAL:
        return None, Decimal(0)
    if receptor.persona:
        return None, Decimal(0)
    if language in ("es", "ca"):
        roll = rng.random()
        if roll < 0.8:
            return "IRPF", Decimal(15)
        if roll < 0.95:
            return "IRPF", Decimal(7)
        return None, Decimal(0)
    if language == "pt" and rng.random() < 0.35:
        return "IRS", Decimal(25)
    if language == "it" and rng.random() < 0.3:
        return "ritenuta", Decimal(20)
    return None, Decimal(0)


def build_invoice(
    rng: random.Random,
    language: str,
    emisor: Party,
    *,
    layout: str | None = None,
    seq: int = 1,
) -> Invoice:
    _country, currency, _rates = TAX[language]
    simplified = layout == "simplificada" or (layout is None and rng.random() < 0.12)
    if simplified:
        layout = "simplificada"
    elif layout is None:
        from scripts.catalog import LAYOUTS

        layout = rng.choice([name for name in LAYOUTS[language] if name != "simplificada"])
    rectificativa = (not simplified) and rng.random() < 0.07
    categoria = rng.choice(CATEGORIES)
    start = date(2023, 1, 1)
    # Inclusive of the plan date. randrange's stop is exclusive.
    fecha = start + timedelta(days=rng.randrange((date(2026, 11, 24) - start).days + 1))
    faker = make_faker(language, rng.randrange(2**31))
    receptor = None
    if not simplified:
        receptor = make_party(rng, language, rng.random() < 0.28, faker)
        for _ in range(6):
            if receptor.nif != emisor.nif:
                break
            receptor = make_party(rng, language, rng.random() < 0.28, faker)
    rates = _choose_rates(rng, language, simplified)
    # Spanish factura simplificada is normally at most €400 including VAT.
    # Keep those tickets short and cheap so the layout matches the legal name.
    count = rng.randint(1, 2) if simplified else rng.randint(1, 6)
    if layout == "tabla" and not simplified:
        count = rng.randint(4, 12)
    sign = Decimal(-1) if rectificativa else Decimal(1)
    lineas: list[Line] = []
    catalog = ITEMS[language][categoria]
    for _ in range(count):
        if simplified:
            qty = Decimal(str(rng.choice([1, 1, 1, 2, "0.50", "1.50"])))
            # German Kleinbetragsrechnung is €250 including VAT (§33 UStDV).
            # Two lines at qty 2 and €39.99 stay under that after 19% VAT.
            # Other languages keep the Spanish €400 simplified-invoice band.
            price_hi = 4000 if language == "de" else 8000
            price = Decimal(rng.randrange(150, price_hi)) / Decimal(100)
        else:
            qty = Decimal(str(rng.choice([1, 1, 1, 2, 3, 4, 5, 10, "0.50", "1.50"])))
            if categoria in GOODS:
                price = Decimal(rng.randrange(200, 4000)) / Decimal(100)
            else:
                price = Decimal(rng.randrange(1500, 80000)) / Decimal(100)
        discount = Decimal(0) if rng.random() < 0.8 else Decimal(rng.choice([5, 10]))
        lineas.append(
            Line(
                descripcion=rng.choice(catalog),
                cantidad=q2(qty),
                precio_unitario=q2(price * sign),
                descuento_pct=q2(discount),
                tipo_iva=rng.choice(rates),
            )
        )
    impuesto, irpf_tipo = _withholding(rng, language, categoria, emisor, receptor, simplified)
    apply_recargo = (
        language in ("es", "ca")
        and categoria in GOODS
        and not simplified
        and not rectificativa
        and receptor is not None
        and not receptor.persona
        and all(money_str(rate) in RECARGO_CANON for rate in rates)
        and rng.random() < 0.45
    )
    iban = es_iban(rng) if language in ("es", "ca") and not simplified and rng.random() < 0.4 else None
    return Invoice(
        language=language,
        country=TAX[language][0],
        currency=currency,
        layout=layout,
        emisor=emisor,
        receptor=receptor,
        fecha=fecha,
        numero=_invoice_number(rng, fecha.year, seq, rectificativa),
        lineas=lineas,
        irpf_impuesto=impuesto,
        irpf_tipo=q2(irpf_tipo),
        categoria=categoria,
        rectificativa=rectificativa,
        simplified=simplified,
        apply_recargo=apply_recargo,
        category_printed=(not simplified) and rng.random() < 0.1,
        iban=iban,
        date_printed=_print_date(fecha, language, rng),
        issuer_tax_printed=_print_tax(emisor.nif, language, rng),
        client_tax_printed=None if receptor is None else _print_tax(receptor.nif, language, rng),
    )


def gold_from_invoice(invoice: Invoice) -> dict:
    grouped: dict[str, Decimal] = {}
    for line in invoice.lineas:
        key = money_str(line.tipo_iva)
        grouped[key] = grouped.get(key, Decimal(0)) + line.base
    rows = []
    for tipo in sorted(grouped, key=lambda item: Decimal(item), reverse=True):
        base = q2(grouped[tipo])
        cuota = q2(base * Decimal(tipo) / Decimal(100))
        recargo_tipo = RECARGO_CANON[tipo] if invoice.apply_recargo else Decimal(0)
        rows.append(
            {
                "tipo": money_str(Decimal(tipo)),
                "base": money_str(base),
                "cuota": money_str(cuota),
                "recargo_tipo": money_str(recargo_tipo),
                "recargo_cuota": money_str(q2(base * recargo_tipo / Decimal(100))),
            }
        )
    base_total = q2(sum((Decimal(row["base"]) for row in rows), Decimal(0)))
    cuota_total = q2(sum((Decimal(row["cuota"]) for row in rows), Decimal(0)))
    recargo_total = q2(sum((Decimal(row["recargo_cuota"]) for row in rows), Decimal(0)))
    irpf_cuota = q2(base_total * invoice.irpf_tipo / Decimal(100))
    total = q2(base_total + cuota_total + recargo_total - irpf_cuota)
    distinct = {row["tipo"] for row in rows}
    if invoice.receptor is None:
        receptor = {"nombre": None, "nif": None, "direccion": None}
    else:
        receptor = {
            "nombre": invoice.receptor.nombre,
            "nif": invoice.receptor.nif,
            "direccion": invoice.receptor.direccion,
        }
    return {
        "emisor": {"nombre": invoice.emisor.nombre, "direccion": invoice.emisor.direccion},
        "nif": invoice.emisor.nif,
        "receptor": receptor,
        "fecha": invoice.fecha.isoformat(),
        "numero": invoice.numero,
        "base_imponible": money_str(base_total),
        "tipo_iva": None if len(distinct) > 1 else next(iter(distinct)),
        "cuota_iva": money_str(cuota_total),
        "desglose_iva": rows,
        "recargo_equivalencia": money_str(recargo_total),
        "irpf": {
            "impuesto": invoice.irpf_impuesto,
            "tipo": money_str(invoice.irpf_tipo),
            "cuota": money_str(irpf_cuota),
        },
        "total": money_str(total),
        "moneda": invoice.currency,
        "lineas": [
            {
                "descripcion": line.descripcion,
                "cantidad": money_str(line.cantidad),
                "precio_unitario": money_str(line.precio_unitario),
                "descuento_pct": money_str(line.descuento_pct),
                "tipo_iva": money_str(line.tipo_iva),
                "base": money_str(line.base),
            }
            for line in invoice.lineas
        ],
        "categoria_gasto": invoice.categoria,
    }


def messages_for(text: str, gold: dict) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_TEMPLATE.replace("{document}", text)},
        {"role": "assistant", "content": canonical_dumps(gold)},
    ]
