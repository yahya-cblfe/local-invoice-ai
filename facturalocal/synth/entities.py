"""Fake Spanish entities and per-category catalogues. All names are invented."""
from __future__ import annotations

import random

from .. import nif

FIRST = ["Laura", "Jordi", "Marta", "Pau", "Núria", "Carlos", "Lucía", "Javier", "Elena", "Sergi",
         "Ana", "David", "Clara", "Pablo", "Montse", "Álex", "Irene", "Marc", "Sofía", "Raúl",
         "Aina", "Hugo", "Carmen", "Iván", "Rosa", "Oriol", "Julia", "Andrés", "Berta", "Tomás"]
LAST = ["García", "Puig", "Martínez", "Ferrer", "López", "Vidal", "Sánchez", "Serra", "Romero",
        "Soler", "Navarro", "Font", "Torres", "Roca", "Gil", "Pujol", "Molina", "Costa", "Ortega",
        "Vila", "Castro", "Riera", "Delgado", "Casals", "Iglesias", "Bosch", "Ramos", "Mas"]
WORDS = ["Alba", "Mistral", "Tramuntana", "Olivera", "Cap de Creus", "Montgrí", "Fluvià", "Roses",
         "Garbí", "Sol Naixent", "Ribera", "Llevant", "Brisa", "Nord", "Horitzó", "Canigó",
         "Muga", "Ter", "Pirineu", "Mediterrània", "Albera", "Empordà", "Costa Brava", "Penyes",
         "Sant Pere", "Castell", "Les Salines", "Ponent", "Miramar", "Turó", "Riu Verd", "Arenal",
         "Pinar", "Atalaya", "Guadalquivir", "Moncayo", "Sierra Alta", "Valle Verde", "Duero",
         "Rías", "Bahía", "Navarra Sur", "Campos", "Altamira", "Faro", "Delta", "Iberia Norte"]
CITIES = [("Figueres", "17600", "Girona"), ("Girona", "17001", "Girona"), ("Roses", "17480", "Girona"),
          ("Barcelona", "08013", "Barcelona"), ("Sabadell", "08201", "Barcelona"),
          ("Madrid", "28010", "Madrid"), ("Getafe", "28901", "Madrid"), ("Valencia", "46002", "Valencia"),
          ("Sevilla", "41003", "Sevilla"), ("Zaragoza", "50001", "Zaragoza"), ("Málaga", "29001", "Málaga"),
          ("Bilbao", "48001", "Bizkaia"), ("Murcia", "30001", "Murcia"), ("Lleida", "25002", "Lleida"),
          ("Tarragona", "43001", "Tarragona"), ("Palma", "07001", "Illes Balears"),
          ("Valladolid", "47001", "Valladolid"), ("A Coruña", "15001", "A Coruña"),
          ("Alicante", "03001", "Alicante"), ("Pamplona", "31001", "Navarra")]
STREETS = ["C/ Major", "Av. Catalunya", "C/ de la Muralla", "Pl. de l'Ajuntament", "C/ Nou",
           "Av. de la Constitución", "C/ Sant Pau", "Ronda Sud", "C/ Industria", "Pol. Ind. Els Pla",
           "C/ Gran Vía", "Paseo del Prado", "C/ Real", "Av. Diagonal", "C/ Mayor", "C/ del Mar"]
FORMS = ["S.L.", "S.L.", "S.L.", "SL", "S.A.", "S.L.U.", "S.Coop."]

# category -> (name templates, items[(desc, min, max, iva)], iva default, irpf_possible)
CATALOG: dict[str, dict] = {
    "compras_mercaderias": {
        "names": ["Distribuciones {w}", "Comercial {w}", "Mayoristas {w}", "Alimentación {w}", "Suministros Industriales {w}"],
        "items": [("Caja aceite de oliva virgen extra 6x1L", 25, 60, 10), ("Saco harina de trigo 25 kg", 12, 30, 4),
                  ("Pack refrescos 24 latas", 9, 18, 10), ("Detergente industrial 20L", 30, 80, 21),
                  ("Tornillería surtida caja 500 uds", 15, 45, 21), ("Cable eléctrico 2,5mm rollo 100m", 40, 95, 21),
                  ("Queso curado pieza 3 kg", 25, 55, 4), ("Vino tinto DO Empordà caja 6", 30, 90, 21),
                  ("Fruta de temporada caja 10 kg", 12, 28, 4), ("Pan de molde 12 uds", 15, 25, 4)],
    },
    "alquiler": {
        "names": ["Inmobiliaria {w}", "Gestión Patrimonial {w}", "Lloguers {w}", "@person"],
        "items": [("Alquiler local comercial mes de {mes}", 450, 1800, 21), ("Renta oficina {mes}", 350, 1200, 21),
                  ("Alquiler nave industrial {mes}", 900, 3000, 21), ("Plaza de garaje {mes}", 60, 140, 21)],
        "irpf": 19,
    },
    "reparaciones_mantenimiento": {
        "names": ["Talleres {w}", "Fontanería {w}", "Climatización {w}", "Reparaciones {w}", "Electricidad {w}", "@person"],
        "items": [("Reparación avería aire acondicionado", 80, 450, 21), ("Mano de obra fontanero (horas)", 35, 60, 21),
                  ("Sustitución grifo y latiguillos", 40, 120, 21), ("Revisión anual extintores", 50, 150, 21),
                  ("Cambio de aceite y filtros", 70, 180, 21), ("Desplazamiento técnico", 20, 45, 21)],
    },
    "servicios_profesionales": {
        "names": ["Gestoría {w}", "Asesoría {w}", "{l} & {l2} Abogados", "Consultoría {w}", "@person"],
        "items": [("Honorarios asesoría fiscal y contable {mes}", 60, 250, 21), ("Gestión laboral nóminas {mes}", 30, 120, 21),
                  ("Redacción de contrato mercantil", 200, 900, 21), ("Diseño de logotipo e identidad", 250, 1200, 21),
                  ("Consultoría protección de datos", 150, 600, 21), ("Traducción jurada documentos", 60, 300, 21)],
        "irpf": 15,
    },
    "transporte_mensajeria": {
        "names": ["Transportes {w}", "Mensajería {w} Express", "Logística {w}", "Portes {w}"],
        "items": [("Envío paquete urgente 24h", 6, 25, 21), ("Portes palet Barcelona-Figueres", 45, 140, 21),
                  ("Servicio mensajería mensual {mes}", 40, 220, 21), ("Recogida y entrega devolución", 8, 30, 21)],
    },
    "seguros": {
        "names": ["{w} Seguros S.A.", "Mutua {w}", "Correduría de Seguros {w}"],
        "items": [("Prima seguro responsabilidad civil anual", 120, 600, 0), ("Seguro multirriesgo comercio", 150, 700, 0),
                  ("Seguro vehículo comercial trimestre", 90, 350, 0)],
        "exento": "Operación exenta de IVA (art. 20.Uno.16º LIVA)",
    },
    "servicios_bancarios": {
        "names": ["Banco {w}", "Caixa {w}", "Pagos {w} TPV S.A."],
        "items": [("Comisión mantenimiento cuenta {mes}", 5, 30, 0), ("Comisión TPV {mes}", 8, 90, 0),
                  ("Comisión transferencia", 1, 6, 0)],
        "exento": "Operación exenta de IVA (art. 20.Uno.18º LIVA)",
    },
    "publicidad_marketing": {
        "names": ["Gráficas {w}", "Agencia {w} Digital", "Publicidad {w}", "Imprenta {w}", "@person"],
        "items": [("Impresión 1000 flyers A5", 40, 140, 21), ("Campaña redes sociales {mes}", 150, 800, 21),
                  ("Lona publicitaria 3x1 m", 60, 180, 21), ("Gestión SEO mensual", 120, 450, 21),
                  ("Tarjetas de visita 500 uds", 20, 60, 21)],
    },
    "suministros": {
        "names": ["{w} Energía S.A.", "Eléctrica {w}", "Aigües de {city}", "Gas {w} Comercializadora"],
        "items": [("Término de energía consumo {mes}", 40, 380, 21), ("Término de potencia {mes}", 10, 60, 21),
                  ("Consumo agua bimestre", 20, 90, 10), ("Consumo gas natural {mes}", 30, 200, 21)],
    },
    "telefonia_internet": {
        "names": ["{w} Telecom", "Fibra {w}", "{w} Comunicaciones S.A."],
        "items": [("Cuota fibra 600Mb + fijo {mes}", 30, 60, 21), ("Línea móvil empresa {mes}", 10, 35, 21),
                  ("Consumo llamadas internacionales", 2, 20, 21), ("Alquiler router", 3, 8, 21)],
    },
    "combustible_vehiculo": {
        "names": ["Estación de Servicio {w}", "Carburantes {w}", "Parking {w}", "Autopistas {w}"],
        "items": [("Gasóleo A {litros} L", 40, 110, 21), ("Gasolina 95 {litros} L", 35, 95, 21),
                  ("Estacionamiento 3h", 4, 12, 21), ("Lavado exterior", 8, 15, 21), ("Peaje AP-7", 3, 20, 21)],
    },
    "software_suscripciones": {
        "names": ["{w} Software S.L.", "Cloud {w}", "Hosting {w}", "{w} Apps"],
        "items": [("Suscripción plan Pro mensual", 9, 79, 21), ("Licencia anual software de diseño", 120, 700, 21),
                  ("Hosting web y dominio anual", 40, 180, 21), ("Almacenamiento en la nube 2TB", 5, 25, 21),
                  ("Programa de facturación - cuota {mes}", 15, 45, 21)],
    },
    "material_oficina": {
        "names": ["Papelería {w}", "Ofimática {w}", "Material de Oficina {w}"],
        "items": [("Paquete folios A4 500 hojas", 3, 7, 21), ("Tóner impresora negro", 25, 90, 21),
                  ("Archivadores AZ pack 10", 12, 30, 21), ("Bolígrafos caja 50", 8, 20, 21), ("Agenda 2026", 6, 18, 21)],
    },
    "viajes_dietas": {
        "names": ["Hotel {w}", "Restaurante {w}", "Bar {w}", "Viajes {w}", "Hostal {w}"],
        "items": [("Habitación doble 1 noche", 60, 160, 10), ("Menú del día", 11, 18, 10), ("Comida de trabajo 2 pax", 30, 90, 10),
                  ("Billete tren ida y vuelta", 25, 120, 10), ("Desayuno", 3, 9, 10), ("Taxi aeropuerto", 20, 55, 10)],
    },
    "formacion": {
        "names": ["Academia {w}", "Librería {w}", "Centro de Formación {w}", "Escola {w}"],
        "items": [("Curso online marketing digital", 90, 400, 21), ("Libro técnico contabilidad", 20, 45, 4),
                  ("Taller presencial ciberseguridad", 120, 350, 21), ("Manual normativa REBT", 25, 50, 4)],
    },
    "equipos_informaticos": {
        "names": ["Informática {w}", "Tecnología {w}", "PC {w} Store"],
        "items": [("Portátil 15\" 16GB RAM 512GB SSD", 550, 1300, 21), ("Monitor 27\" QHD", 180, 380, 21),
                  ("Impresora multifunción láser", 150, 420, 21), ("Disco SSD externo 1TB", 60, 130, 21),
                  ("Teclado y ratón inalámbricos", 25, 70, 21)],
    },
    "tributos_tasas": {
        "names": ["Ajuntament de {city}", "Ayuntamiento de {city}", "Consorci de Residus {w}"],
        "items": [("Tasa de recogida de basuras comercial", 60, 300, 0), ("Tasa ocupación vía pública terraza", 80, 600, 0),
                  ("Licencia de actividad - tasa", 100, 500, 0)],
        "exento": "Operación no sujeta a IVA",
    },
    "otros_gastos": {
        "names": ["Floristería {w}", "Limpiezas {w}", "Lavandería {w}", "Seguridad {w}"],
        "items": [("Servicio limpieza oficina {mes}", 80, 350, 21), ("Centro de flores", 25, 70, 21),
                  ("Lavado mantelería", 15, 60, 21), ("Cuota alarma {mes}", 25, 60, 21)],
    },
}

INCOME_ITEMS = [("Desarrollo página web corporativa", 600, 3500, 21), ("Mantenimiento web {mes}", 50, 200, 21),
                ("Instalación eléctrica local", 300, 2500, 21), ("Servicio de consultoría (horas)", 40, 90, 21),
                ("Venta producto artesanal", 10, 80, 21), ("Reforma baño completa", 1500, 6000, 10),
                ("Clases particulares {mes}", 80, 300, 21), ("Catering evento empresa", 300, 2000, 10),
                ("Fotografía producto (sesión)", 150, 600, 21), ("Traducción técnica", 80, 600, 21)]

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def person(rng: random.Random) -> str:
    return f"{rng.choice(FIRST)} {rng.choice(LAST)} {rng.choice(LAST)}"


def address(rng: random.Random) -> str:
    city, cp, prov = rng.choice(CITIES)
    return f"{rng.choice(STREETS)}, {rng.randint(1, 140)}, {cp} {city} ({prov})"


def company(rng: random.Random, template: str | None = None) -> dict:
    """Return {nombre, nif, direccion, persona} for a fake business."""
    template = template or "{w} " + rng.choice(["Serveis", "Servicios", "Solutions", "Grup", "Comercial"])
    if template == "@person":
        return {"nombre": person(rng), "nif": nif.fake_dni(rng) if rng.random() < 0.85 else nif.fake_nie(rng),
                "direccion": address(rng), "persona": True}
    city = rng.choice(CITIES)[0]
    name = template.format(w=rng.choice(WORDS), l=rng.choice(LAST), l2=rng.choice(LAST), city=city)
    if not name.endswith(("S.A.", "S.L.", "Coop.")) and not name.startswith(("Ajuntament", "Ayuntamiento", "Consorci")):
        name = f"{name} {rng.choice(FORMS)}"
    org = "P" if name.startswith(("Ajuntament", "Ayuntamiento")) else ("Q" if name.startswith("Consorci") else
          ("A" if "S.A." in name else ("F" if "Coop" in name else "B")))
    return {"nombre": name, "nif": nif.fake_cif(rng, org), "direccion": address(rng), "persona": False}


# Two fixed "own businesses" used by synthetic data and the demo (both fake).
OWN = [
    {"nombre": "Serveis Digitals Tramuntana S.L.", "nif": "B17345678", "direccion": "C/ Nou, 12, 17600 Figueres (Girona)", "persona": False},
    {"nombre": "Laura Puig Ferrer", "nif": "40567891K", "direccion": "C/ Major, 3, 17480 Roses (Girona)", "persona": True},
]


def _fix_own():
    # make sure the fixed ids are checksum-valid (computed once, deterministic)
    from ..nif import DNI_LETTERS, cif_control
    d, _ = cif_control("B", "1734567")
    OWN[0]["nif"] = f"B1734567{d}"
    OWN[1]["nif"] = f"40567891{DNI_LETTERS[40567891 % 23]}"


_fix_own()
OWN_NIFS = [o["nif"] for o in OWN]
