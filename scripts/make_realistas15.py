#!/usr/bin/env python3
"""Fifteenth hand-written realistic set, written 26/11 as a BLIND final set (no extractor run on it before it was
committed). Theme: construction and trades, seen from a small plumbing/heating installer (an S.L.): a building
materials merchant with many lines, per-line discounts, a wrapped description and carriage; an electrician
subcontractor in módulos (DNI) invoicing with inversión del sujeto pasivo and the 1 % IRPF retention; plant hire
(mini-digger, breaker, transport, damage waiver); a monthly fuel-card summary invoice listing every refuelling with
IVA only in the summary; a hardware-store till ticket; and two invoices the installer ISSUES: a bathroom repair for
a private home at 10 % IVA (reformas de vivienda) and a work certificate invoiced to a developer with inversión del
sujeto pasivo; negatives: an accepted quote, a certificación de obra (relación valorada) and a priced delivery note.
All companies, people and tax ids are FAKE (valid checksums, random digits).
  .venv/bin/python scripts/make_realistas15.py → eval/ciego/realistas15.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import cif, dni  # noqa: E402
from make_realistas import truth as _truth  # noqa: E402

OWN = cif("B", "1786315")
OWN_NAME = "Instal·lacions Garrotxa Fictícies, S.L."
MIS = [OWN]

MATER = cif("A", "1708842")
ELECT = dni(40922713)
LLOG = cif("B", "1762049")
CARB = cif("A", "2851376")
FERR = cif("B", "1793418")
PART = dni(77401938)
PROMO = cif("B", "6603521")


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=OWN_NAME, rnif=OWN, **k):
    t = _truth(emisor, enif, numero, fecha, desglose, total, categoria, receptor=receptor, rnif=rnif, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


DOCS = []

DOCS.append(("almacen_materiales_dto", f"""MATERIALS DE CONSTRUCCIÓ OLOT FICTICIS, S.A.
NIF {MATER} · Ctra. de Santa Pau 120 · 17800 Olot · www.matolot.example

FACTURA Nº: FV26-0104577          FECHA: 12/11/2026         PÁG. 1/1
CLIENTE: 4410 {OWN_NAME.upper()}
         NIF {OWN}  Av. de Girona 77, 17800 Olot
OBRA:    Rehabilitació Mas Fictici (St. Joan les Fonts)
ALBARANES: A-77812, A-77840

CÓDIGO   DESCRIPCIÓN                          CANT.   PRECIO  DTO%   IMPORTE
MC2016   Tubo multicapa PERT-AL-PERT 20x2        2   145,00  15,0    246,50
         rollo 100 m
MC2090   Codo 90º multicapa press 20 mm         40     2,35  15,0     79,90
VE3412   Válvula esfera latón 3/4" H-H          12     6,80  10,0     73,44
CC0225   Cemento cola C2TE gris saco 25 kg      20     9,40   5,0    178,60
MO0775   Mortero M-7,5 saco 25 kg               30     3,15            94,50
TT0100   Caja taco nylon 8 mm + tornillo        5     7,90            39,50
         (100 u)
SI0310   Silicona sanitaria blanca 300 ml       12     4,25  10,0     45,90
PORTES   Portes camión grúa                     1    25,00            25,00

                       BASE IMPONIBLE     % IVA      CUOTA IVA        TOTAL
                              783,34      21,00         164,50       947,84
FORMA DE PAGO: Recibo 60 días F.F.        VENCIMIENTO: 11/01/2027
""", truth("Materials de Construcció Olot Ficticis, S.A.", MATER, "FV26-0104577", "2026-11-12",
           [(21.0, 783.34, 164.5)], 947.84, "compras_mercaderias", layout="almacen_materiales_dto")))

DOCS.append(("subcontrata_isp_modulos", f"""JOAN BATLLE FICTICI
Instal·lacions elèctriques
DNI/NIF {ELECT}  ·  C/ del Firal 5, 17820 Banyoles

Factura n.º 2026/57
Data / Fecha: 09/11/2026

Cliente: {OWN_NAME}
NIF:     {OWN}

Obra: Rehabilitació Mas Fictici - instalación eléctrica completa
      (subcontrata según contrato de 02/10/2026)

Mano de obra y pequeño material instalación eléctrica      3.250,00

Base imponible                                             3.250,00
IVA: inversión del sujeto pasivo, art. 84.Uno.2º.f LIVA        0,00
Retención IRPF 1 % (actividad en estimación objetiva)        -32,50
Total a percibir                                           3.217,50
""", truth("Joan Batlle Fictici", ELECT, "2026/57", "2026-11-09", [(0.0, 3250.0, 0.0)], 3217.5,
           "servicios_profesionales", irpf={"tipo": 1.0, "importe": 32.5}, layout="subcontrata_isp_modulos")))

DOCS.append(("alquiler_maquinaria", f"""LLOGUERS DE MAQUINÀRIA LA GARROTXA FICTICIS, S.L.
CIF: {LLOG}
Pol. Ind. Les Mates, c/ B nau 3 · 17800 Olot

FACTURA DE ALQUILER
  Número ........ LM-0026-01893
  Fecha ......... 06/11/2026
  Contrato ...... CT-4471   Salida 02/11/2026 - Retorno 04/11/2026

  Cliente: {OWN_NAME}, CIF {OWN}

  Concepto                                   Días/Ud   Tarifa    Importe
  Miniexcavadora 1,8 t (con operario no)         3      95,00     285,00
  Martillo hidráulico para mini                  3      30,00      90,00
  Transporte góndola ida / vuelta                2      60,00     120,00
  Exención de daños (seguro franquicia)          3       9,00      27,00
  ------------------------------------------------------------------------
  Total neto                                                      522,00
  I.V.A. 21%                                                      109,62
  TOTAL FACTURA EUR                                               631,62
""", truth("Lloguers de Maquinària la Garrotxa Ficticis, S.L.", LLOG, "LM-0026-01893", "2026-11-06",
           [(21.0, 522.0, 109.62)], 631.62, "alquiler", layout="alquiler_maquinaria")))

DOCS.append(("tarjeta_carburante_mensual", f"""CARBURANTS FICTICIS DE CATALUNYA, S.A.  - Programa FLOTA PRO -
NIF {CARB}
Domicilio social: Gran Via 1000, 08000 Barcelona

FACTURA RESUMEN MENSUAL DE TARJETA
Factura: TF/2026/10/0088213
Fecha factura: 31/10/2026          Periodo: 01/10/2026 - 31/10/2026
Titular: {OWN_NAME}    CIF: {OWN}
Tarjeta: 7078 **** **** 4410  Matrícula 0000-KLM

Fecha     Estación              Producto     Litros   €/L     Importe
03/10/26  E.S. Olot Est         Gasóleo A     52,10  1,500     78,15
09/10/26  E.S. Besalú           Gasóleo A     48,73  1,490     72,61
16/10/26  E.S. Olot Est         AdBlue        10,00  0,990      9,90
21/10/26  E.S. Banyoles Nord    Gasóleo A     60,02  1,480     88,83
28/10/26  E.S. Olot Est         Gasóleo A     45,50  1,480     67,34
                                Importes con IVA incluido     316,83

RESUMEN FISCAL
Base imponible (21%)       261,84
Cuota IVA (21%)             54,99
Total factura              316,83 €
Se cargará en la cuenta domiciliada el 10/11/2026.
""", truth("Carburants Ficticis de Catalunya, S.A.", CARB, "TF/2026/10/0088213", "2026-10-31",
           [(21.0, 261.84, 54.99)], 316.83, "combustible_vehiculo", layout="tarjeta_carburante_mensual")))

DOCS.append(("ticket_ferreteria", f"""   FERRETERIA CAN FICTICI, S.L.
   NIF {FERR}
   C/ Sant Rafel 21  OLOT
   Tel 972 000 002
 Fra. Simplificada: 2026/T2/014471
 Data: 17/11/2026   12:08
--------------------------------
BROCA SDS 8X160
  2 u x 3,95             7,90
CINTA AMERICANA 50M      6,50
GUANTE NITRILO C/100     9,95
--------------------------------
TOTAL EUR               24,35
EFECTIU                 30,00
CANVI                    5,65
 IVA 21%  BASE 20,12  QUOTA 4,23
     IVA INCLOS - GRACIES
""", truth("Ferreteria Can Fictici, S.L.", FERR, "2026/T2/014471", "2026-11-17", [(21.0, 20.12, 4.23)], 24.35,
           "compras_mercaderias", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_ferreteria")))

DOCS.append(("emitida_particular_iva10", f"""INSTAL·LACIONS GARROTXA FICTÍCIES, S.L.
Fontanería · Calefacción · Gas          NIF {OWN}
Av. de Girona 77 · 17800 Olot · Empresa instaladora RITE nº 0000

                                                 FACTURA
Número de factura:  IG-2026-0318
Fecha:              19/11/2026

Datos del cliente:  Rosa Vidal Ficticia
                    DNI {PART}
                    C/ dels Valls 12, 1r, 17800 Olot (vivienda habitual)

Reparación baño: sustitución bajantes y desagües, cambio grifería
Oficial fontanero              14 h x 32,00              448,00
Ayudante                       14 h x 24,00              336,00
Materiales (tubería PVC, sifones, grifería monomando)     260,00

Base imponible                                           1.044,00
IVA 10% (art. 91.Uno.2.10º LIVA, renovación de vivienda)   104,40
TOTAL FACTURA                                            1.148,40
El cliente declara que la vivienda es de uso particular y que la obra no es para actividad empresarial.
""", truth(OWN_NAME, OWN, "IG-2026-0318", "2026-11-19", [(10.0, 1044.0, 104.4)], 1148.4, "ingreso",
           receptor="Rosa Vidal Ficticia", rnif=PART, direccion="ingreso", layout="emitida_particular_iva10")))

DOCS.append(("emitida_isp_promotora", f"""{OWN_NAME}  ·  NIF {OWN}
Av. de Girona 77 · 17800 Olot

FACTURA  IG-2026-0319        Fecha de expedición  20/11/2026

Destinatario:  Promocions Immobiliàries del Ter Fictícies, S.L.
               NIF {PROMO}
               Passeig de la Devesa 4, 17001 Girona
Obra:          Edifici 12 habitatges, C/ del Riu 8, Olot
Referencia:    Certificación nº 3 (octubre 2026)

Instalación de fontanería 12 viviendas - 40 % ejecutado       5.760,00
Ayudas de albañilería a instalaciones                           720,00
                                                            -----------
Base imponible                                                6.480,00
Cuota IVA                                                         0,00
Total factura                                                 6.480,00
Inversión del sujeto pasivo (art. 84.Uno.2º.f Ley 37/1992): el IVA lo
declara el destinatario.
""", truth(OWN_NAME, OWN, "IG-2026-0319", "2026-11-20", [(0.0, 6480.0, 0.0)], 6480.0, "ingreso",
           receptor="Promocions Immobiliàries del Ter Fictícies, S.L.", rnif=PROMO, direccion="ingreso",
           layout="emitida_isp_promotora")))

DOCS.append(("presupuesto_aceptado", f"""{OWN_NAME.upper()}
NIF {OWN} · Av. de Girona 77 · 17800 Olot

PRESUPUESTO Nº P-26-0211                         Fecha: 28/10/2026
Cliente: Rosa Vidal Ficticia · DNI {PART}
Obra: reparación baño, C/ dels Valls 12, Olot

Oficial fontanero              14 h x 32,00              448,00
Ayudante                       14 h x 24,00              336,00
Materiales                                               260,00
Base imponible                                         1.044,00
IVA 10%                                                  104,40
TOTAL PRESUPUESTO                                      1.148,40

Validez: 30 días.  Forma de pago: a la finalización.
ACEPTADO. Conforme el cliente:  (firma)  Rosa Vidal      Fecha: 30/10/2026
""", no_factura("presupuesto_aceptado")))

DOCS.append(("certificacion_obra", f"""CERTIFICACIÓN DE OBRA Nº 3 - RELACIÓN VALORADA
Obra: Edifici 12 habitatges, C/ del Riu 8, Olot
Promotor: Promocions Immobiliàries del Ter Fictícies, S.L. (NIF {PROMO})
Contratista instalaciones: {OWN_NAME} (NIF {OWN})
Periodo: octubre 2026

Capítulo                         Presupuesto   % origen   A origen   Anterior   Esta cert.
05 Fontanería                      14.400,00      40 %    5.760,00       0,00    5.760,00
06 Ayudas albañilería               1.800,00      40 %      720,00       0,00      720,00
TOTAL                              16.200,00              6.480,00       0,00    6.480,00

La dirección facultativa certifica la obra ejecutada. Este documento no tiene carácter
de factura; el contratista emitirá la factura correspondiente.
Olot, 31 de octubre de 2026      Fdo.: el arquitecto técnico
""", no_factura("certificacion_obra")))

DOCS.append(("albaran_valorado", f"""MATERIALS DE CONSTRUCCIÓ OLOT FICTICIS, S.A.   NIF {MATER}
ALBARÁN VALORADO   A-77840                 Fecha entrega: 10/11/2026
Cliente: 4410 {OWN_NAME}
Obra: Rehabilitació Mas Fictici      Transportista: grúa 3

Código   Descripción                        Cant.   Precio  Dto%   Importe
CC0225   Cemento cola C2TE gris 25 kg         20     9,40    5,0    178,60
MO0775   Mortero M-7,5 saco 25 kg             30     3,15            94,50
                                                         Neto       273,10
Valoración orientativa sin IVA. Se incluirá en la factura mensual.
Firma conforme receptor: ________
""", no_factura("albaran_valorado")))


def main():
    out = ROOT / "eval" / "ciego" / "realistas15.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real15-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
