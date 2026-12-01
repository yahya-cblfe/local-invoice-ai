#!/usr/bin/env python3
"""Fourth hand-written realistic set, written 25/11 ~13:55 after all tuning and measured once (blind).
Formats not in sets 1–3: two-column issuer/client header, marketplace with an order number distractor,
inversión del sujeto pasivo, issued invoice with IBAN, IVA-included parking ticket, payment reminder and
municipal payment letter (negatives), Catalan long date, OCR-noisy workshop invoice, € before amounts.
All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas4.py → eval/realistas4.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

DIS = dni(45120987)
MKT = cif("B", "8640217")
OBRA = cif("B", "1773025")
CLI = cif("B", "1709548")
PARK = cif("A", "1745002")
FUS = cif("B", "1722671")
TALL = cif("B", "1781134")
INFO = cif("B", "0871359")
ACRE = cif("B", "1790064")

DOCS = []

DOCS.append(("dos_columnas", f"""FACTURA

EMISOR                                   CLIENTE
Laia Vidal Ferrer                        {OWN_NAME}
NIF: {DIS}                         CIF: {OWN}
C/ Sant Pere 14, 17600 Figueres          C/ Nou 3, 17600 Figueres

Número de factura: LV-2026-041           Fecha de emisión: 12/11/2026
                                         Vencimiento: 12/12/2026

DESCRIPCIÓN                                         IMPORTE
Diseño de identidad visual (logotipo y manual)      850,00 €

Base imponible                                      850,00 €
IVA (21%)                                           178,50 €
IRPF (-15%)                                        -127,50 €
TOTAL                                               901,00 €
""", truth("Laia Vidal Ferrer", DIS, "LV-2026-041", "2026-11-12", [(21.0, 850.0, 178.5)], 901.0,
           "servicios_profesionales", irpf={"tipo": 15.0, "importe": 127.5}, layout="dos_columnas")))

DOCS.append(("marketplace_pedido", f"""Factura
Pagado

Número de pedido: 402-7781923-5512047
Fecha del pedido: 08/11/2026
Número de factura: ES6KQ1AB2026
Fecha de factura/Fecha de entrega: 10/11/2026

Vendido por: Mercat Online Oficina, S.L.
NIF/IVA: ES{MKT}

Dirección de facturación: {OWN_NAME}, C/ Nou 3, 17600 Figueres
NIF: {OWN}

Descripción                         Cant.  Precio (sin IVA)  IVA %  Total (IVA incl.)
Tóner compatible negro               1       24,79 €         21 %      30,00 €
Cuadernos A4 pack 5                  2        6,20 €         21 %      15,00 €
Bolígrafos azul caja 50              1        8,26 €         21 %       9,99 €

Total sin IVA        45,45 €
IVA 21 %              9,54 €
Total                54,99 €
""", truth("Mercat Online Oficina, S.L.", MKT, "ES6KQ1AB2026", "2026-11-10", [(21.0, 45.45, 9.54)], 54.99,
           "material_oficina", layout="marketplace_pedido")))

DOCS.append(("inversion_sujeto_pasivo", f"""CONSTRUCCIONS I REFORMES L'ESTANY, S.L.
CIF {OBRA}

FACTURA: 26-0213
FECHA: 14/11/2026
CLIENTE: {OWN_NAME} — CIF {OWN}
OBRA: Reforma nave C/ Nou 3 (certificación nº 2)

Albañilería y alicatado zona taller                       1.650,00
Instalación de falso techo                                  750,00
BASE IMPONIBLE                                            2.400,00
IVA: Operación con inversión del sujeto pasivo
(art. 84.Uno.2º.f Ley 37/1992)                                0,00
TOTAL FACTURA                                             2.400,00
""", truth("Construccions i Reformes l'Estany, S.L.", OBRA, "26-0213", "2026-11-14", [(0.0, 2400.0, 0.0)], 2400.0,
           "reparaciones_mantenimiento", layout="inversion_sujeto_pasivo")))

DOCS.append(("emitida_iban", f"""{OWN_NAME.upper()}
CIF {OWN} · C/ Nou 3 · 17600 Figueres · hola@tallergrafic.example

FACTURA 2026-A-0187                          Figueres, 16/11/2026
Pedido cliente: PO-77120

Facturar a:
Celler Fictici de l'Albera, S.L.
NIF {CLI}

Impresión etiquetas vino 5.000 uds                  950,00
Troquel personalizado                               300,00

Base imponible                                    1.250,00
IVA 21%                                             262,50
Total                                             1.512,50 EUR

Forma de pago: transferencia a ES12 0000 0000 0000 0000 0187 en 30 días
""", truth(OWN_NAME, OWN, "2026-A-0187", "2026-11-16", [(21.0, 1250.0, 262.5)], 1512.5, "ingreso",
           receptor="Celler Fictici de l'Albera, S.L.", rnif=CLI, direccion="ingreso", layout="emitida_iban")))

DOCS.append(("ticket_parking", f"""APARCAMENTS MUNICIPALS EMPORDA SA
CIF {PARK}
Parking Rambla - Figueres
Factura simplificada T-17-2611-004512
Entrada 17/11/2026 09:12
Salida  17/11/2026 10:47
Tiempo  1h 35m
IMPORTE           3,20 EUR
(IVA 21% incluido: 0,56)
Gracias por su visita
""", truth("Aparcaments Municipals Emporda SA", PARK, "T-17-2611-004512", "2026-11-17", [(21.0, 2.64, 0.56)], 3.20,
           "combustible_vehiculo", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_parking")))

DOCS.append(("recordatorio_pago", f"""Gràfiques Proveïdora, S.L. — CIF {ACRE}
Figueres, 18/11/2026

Asunto: Recordatorio de pago

Estimados señores de {OWN_NAME}:
Según nuestros registros, la factura nº GP-2026-0911 de fecha 15/10/2026,
por importe de 726,00 € (base 600,00 € + IVA 21% 126,00 €), venció el 14/11/2026
y sigue pendiente de pago. Les rogamos que realicen la transferencia a la mayor
brevedad. Si ya la han abonado, ignoren este mensaje.

Atentamente, Departamento de Administración
""", no_factura("recordatorio_pago")))

DOCS.append(("carta_pago_tasa", f"""AJUNTAMENT DE FIGUERES — ORGANISME DE GESTIÓ TRIBUTÀRIA
CARTA DE PAGAMENT / DOCUMENT DE COBRAMENT
Concepte: Taxa de recollida d'escombraries comercials 2026
Subjecte passiu: {OWN_NAME}   NIF: {OWN}
Referència: 2026-TRC-0045671
Període voluntari: fins al 20/12/2026
Import a ingressar: 312,40 €
Aquest document no és una factura.
""", no_factura("carta_pago_tasa")))

DOCS.append(("catalan_data_llarga", f"""FUSTERIA CAN SOLER, S.L.
NIF {FUS} · Ctra. de Roses 45 · 17600 Figueres

Factura núm.: 26/0031
Data: 19 de novembre de 2026

Client: {OWN_NAME}
NIF: {OWN}

Reparació porta magatzem i canvi de frontisses           380,00
Base imposable                                           380,00
IVA 21%                                                   79,80
Total a pagar                                            459,80 €
""", truth("Fusteria Can Soler, S.L.", FUS, "26/0031", "2026-11-19", [(21.0, 380.0, 79.8)], 459.80,
           "reparaciones_mantenimiento", layout="catalan_data_llarga")))

DOCS.append(("ocr_taller", f"""TALLERS MECANICS LA JONQUERA S.L
C.l.F. {TALL}
FACTURA N° TM-26/1452      Fecha: 2O/11/2O26
Cliente: {OWN_NAME}  C.I.F {OWN}
Vehiculo: furgoneta 0000-XXX  Km 84.512

Mano de obra 2,5 h ........ 120,00
Recambios (pastillas, discos)  125,30
8ASE IMPONIBLE .............. 245,30
l.V.A. 21% s/ 245,30 .......... 51,51
T0TAL FACTURA ............... 296,81
""", truth("Tallers Mecanics La Jonquera S.L", TALL, "TM-26/1452", "2026-11-20", [(21.0, 245.3, 51.51)], 296.81,
           "reparaciones_mantenimiento", layout="ocr_taller")))

DOCS.append(("euro_prefijo", f"""INFORMÀTICA BADALONA PRO, S.L.
CIF: {INFO}

FACTURA Nº: IBP-2026-30554
FECHA: 21-11-2026
CLIENTE: {OWN_NAME} (CIF {OWN})

Ref.        Descripción                         Uds.    Importe
NB-1450     Portátil 14" 16GB/512GB              1     € 1.299,00
MS-0021     Ratón inalámbrico                    1        € 19,90
            Portes                                         € 0,00

Subtotal:        € 1.318,90
IVA 21%:           € 276,97
TOTAL:           € 1.595,87
""", truth("Informàtica Badalona Pro, S.L.", INFO, "IBP-2026-30554", "2026-11-21", [(21.0, 1318.9, 276.97)], 1595.87,
           "equipos_informaticos", layout="euro_prefijo")))


def main():
    out = ROOT / "eval" / "realistas4.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real4-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
