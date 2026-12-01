#!/usr/bin/env python3
"""Fifth hand-written realistic set, written 25/11 ~14:00 after all tuning and measured once (blind).
Formats not in sets 1–4: English invoice with 1,234.56 amounts, two-page 'Suma y sigue', wholesaler with
prompt-payment discount + recargo, rectificativa por diferencias, invoice grouping several delivery notes,
Catalan autònom with IRPF 7 %, hardware-store ticket with base printed after the total, billing period vs
issue date, and two negatives (commercial quotation called 'cotización', card statement).
All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas5.py → eval/realistas5.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

TRAD = cif("B", "6602318")
DHO = cif("B", "1739904")
MAY = cif("A", "1714420")
PAP = cif("B", "1785516")
MAT = cif("B", "1797302")
JUR = dni(40998123)
FER = cif("B", "1700941")
SUB = cif("B", "8711090")
COT = cif("B", "1769027")

DOCS = []

DOCS.append(("ingles_punto_decimal", f"""INVOICE

LinguaPro Translations S.L.
Tax ID (CIF): {TRAD}
Calle Balmes 200, 08006 Barcelona, Spain

Invoice No.: LP-INV-2026-0456
Invoice date: Nov 3, 2026
Customer: {OWN_NAME}   VAT ID: ES{OWN}

Description                                   Qty     Amount (EUR)
Translation ES>EN product catalogue (12,400 words)   1   1,240.00

Subtotal                                               1,240.00
VAT (21%)                                                260.40
TOTAL DUE (EUR)                                        1,500.40
Payment terms: 30 days
""", truth("LinguaPro Translations S.L.", TRAD, "LP-INV-2026-0456", "2026-11-03", [(21.0, 1240.0, 260.4)], 1500.40,
           "servicios_profesionales", layout="ingles_punto_decimal")))

DOCS.append(("suma_y_sigue", f"""DISTRIBUCIONES HOSTELERÍA GARROTXA, S.L.          CIF {DHO}
Pol. Ind. Les Preses, nave 4 · 17800 Olot

FACTURA Nº DHG-26-04417                     FECHA 06/11/2026
CLIENTE {OWN_NAME}                          CIF {OWN}

Código  Descripción                        Uds   Precio    Importe
V-220   Vasos compostables 220 ml (caja)     4    30,00     120,00
S-010   Servilletas 2 capas (fardo)          5    19,10      95,50
B-033   Bolsas kraft asa plana (caja)        2    67,25     134,50
T-100   Tapas vaso 220 (caja)                4    25,00     100,00
                                     SUMA Y SIGUE ........ 450,00
------------------------------------------------------------------- Página 1/2
FACTURA Nº DHG-26-04417 (continuación)                         Página 2/2
                                     SUMA ANTERIOR ....... 450,00
P-500   Pajitas papel (caja 500)             3    20,80      62,40
E-001   Etiquetas adhesivas personalizadas    1   100,00     100,00

BASE IMPONIBLE            612,40
IVA 21%                   128,60
TOTAL FACTURA             741,00 €
""", truth("Distribuciones Hostelería Garrotxa, S.L.", DHO, "DHG-26-04417", "2026-11-06", [(21.0, 612.4, 128.6)], 741.0,
           "compras_mercaderias", layout="suma_y_sigue")))

DOCS.append(("mayorista_pronto_pago", f"""MAGATZEMS MAYORISTAS DEL TER, S.A.   N.I.F. {MAY}
FACTURA: MT/2026/22871     FECHA: 09/11/2026
CLIENTE: {OWN_NAME}  N.I.F. {OWN}  (Recargo de equivalencia)

Importe bruto                           500,00
Dto. pronto pago 2%                     -10,00
Base imponible                          490,00
IVA 21%                                 102,90
R.E. 5,2%                                25,48
TOTAL                                   618,38
""", truth("Magatzems Mayoristas del Ter, S.A.", MAY, "MT/2026/22871", "2026-11-09", [(21.0, 490.0, 102.9)], 618.38,
           "compras_mercaderias", re_=25.48, layout="mayorista_pronto_pago")))

DOCS.append(("rectificativa_diferencias", f"""PAPERERIA LA RAMBLA, S.L.
NIF {PAP}

FACTURA RECTIFICATIVA Nº R-2026-007
Fecha: 10/11/2026
Rectifica la factura F-2026-311 de fecha 02/10/2026
Motivo: devolución de 8 cajas de folios A4 (error en el pedido)

Cliente: {OWN_NAME}  NIF {OWN}

Folios A4 80 g (caja 2.500 h)   -8 x 5,00          -40,00
Base imponible                                     -40,00
IVA 21%                                             -8,40
Total                                              -48,40
""", truth("Papereria La Rambla, S.L.", PAP, "R-2026-007", "2026-11-10",
           [(21.0, -40.0, -8.4)], -48.40, "material_oficina", tipo="rectificativa", layout="rectificativa_diferencias")))

DOCS.append(("agrupada_albaranes", f"""MATERIALS CONSTRUCCIÓ VILAFANT, S.L.
CIF {MAT} - Ctra. de Besalú km 2 - Vilafant

Cliente: {OWN_NAME} ({OWN})

Albarán 3341 del 02/11/2026
   Sacos cemento cola (20 u.)                       300,00
Albarán 3360 del 09/11/2026
   Placas pladur 13 mm (12 u.)                      180,00

Factura número: MCV-2611-0093
Fecha factura: 15/11/2026

Base imponible                                      480,00
IVA 21%                                             100,80
Total factura                                       580,80
""", truth("Materials Construcció Vilafant, S.L.", MAT, "MCV-2611-0093", "2026-11-15", [(21.0, 480.0, 100.8)], 580.80,
           "reparaciones_mantenimiento", layout="agrupada_albaranes")))

DOCS.append(("catala_autonom_irpf7", f"""Jordi Puigvert Casals
Traductor-intèrpret jurat · NIF {JUR}
C/ Major 22, 17820 Banyoles

FACTURA
Núm. factura: 2026-12
Data: 22/11/2026

Client: {OWN_NAME}
NIF: {OWN}

Concepte                                              Import
Traducció jurada contracte de distribució (FR>CA)      400,00 €

Base imposable                                         400,00 €
IVA 21 %                                                84,00 €
Retenció IRPF 7 %                                      -28,00 €
Total                                                  456,00 €
""", truth("Jordi Puigvert Casals", JUR, "2026-12", "2026-11-22", [(21.0, 400.0, 84.0)], 456.0,
           "servicios_profesionales", irpf={"tipo": 7.0, "importe": 28.0}, layout="catala_autonom_irpf7")))

DOCS.append(("ticket_ferreteria_base_despues", f"""FERRETERIA CAN PAU SL
CIF {FER}
C/ Sant Llàtzer 9 Figueres
Ticket 0003-118204       23/11/2026 12:41
1 x Broca HSS 8mm               4,95
2 x Cinta americana            11,00
1 x Tacos nylon 6mm (100)       7,50
--------------------------------
TOTAL (IVA incl.)       23,45 EUR
Efectivo                30,00
Cambio                   6,55
Base imponible 19,38   IVA 21% 4,07
""", truth("Ferreteria Can Pau SL", FER, "0003-118204", "2026-11-23", [(21.0, 19.38, 4.07)], 23.45,
           "reparaciones_mantenimiento", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_ferreteria_base_despues")))

DOCS.append(("suscripcion_periodo", f"""NubeGestor Software, S.L. · NIF {SUB}
Factura

Nº de factura: SUB-2026-10-88412
Periodo de facturación: 01/10/2026 - 31/10/2026
Fecha de emisión: 03/11/2026
Cliente: {OWN_NAME} · NIF {OWN}

Plan Equipo (5 usuarios) - octubre 2026            49,00 €
Base imponible                                     49,00 €
IVA 21%                                            10,29 €
Total cobrado con tarjeta                          59,29 €
""", truth("NubeGestor Software, S.L.", SUB, "SUB-2026-10-88412", "2026-11-03", [(21.0, 49.0, 10.29)], 59.29,
           "software_suscripciones", layout="suscripcion_periodo")))

DOCS.append(("cotizacion", f"""ROTULACIÓ COSTA BRAVA, S.L. — CIF {COT}
COTIZACIÓN Nº C-2026-0311
Fecha: 24/11/2026
Cliente: {OWN_NAME}

Rótulo luminoso fachada 300x60 cm, instalación incluida      1.150,00
Base imponible                                               1.150,00
IVA 21%                                                        241,50
Total                                                        1.391,50
Validez de la oferta: 30 días. Para aceptarla, firme y devuelva este documento.
""", no_factura("cotizacion")))

DOCS.append(("extracto_tarjeta", f"""BANC FICTICI DE L'EMPORDÀ
EXTRACTO TARJETA EMPRESA ****4421 — {OWN_NAME}
Periodo: 01/11/2026 - 24/11/2026

Fecha       Comercio                         Importe
03/11/2026  NUBEGESTOR SOFTWARE              59,29
17/11/2026  APARCAMENTS MUNICIPALS            3,20
23/11/2026  FERRETERIA CAN PAU               23,45
Total cargos del periodo                     85,94
Se cargará en su cuenta el 05/12/2026.
""", no_factura("extracto_tarjeta")))


def main():
    out = ROOT / "eval" / "realistas5.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real5-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
