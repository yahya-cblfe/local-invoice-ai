#!/usr/bin/env python3
"""Third hand-written realistic set, written at the END of the tuning work (25/11 ~09:30) and measured once:
it is NOT used to fix anything, so its score stays blind. All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas3.py → eval/realistas3.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

ELEC = dni(38804512)
SUPER = cif("A", "1734901")
VTC = cif("B", "8890321")
POST = cif("A", "8320001")
LAB = cif("B", "1711840")
RENT = cif("A", "2899812")
DIST = cif("B", "1766213")
TGSS_CCC = "17/1234567/89"
TABLE = cif("B", "1758831")
ISO = cif("B", "6610457")

DOCS = []

DOCS.append(("electricista", f"""ELECTRICITAT PONT DEL REI
Marc Serra Puig - NIF {ELEC}
C/ Girona 8, 17600 Figueres - Tel. 600 000 000

FACTURA Nº 2026-118
FECHA: 19/10/2026

CLIENTE: {OWN_NAME}
NIF: {OWN}
DIRECCIÓN: C/ Nou 3, 17600 Figueres

Mano de obra (3 h)                               105,00
Material: diferencial 40A y cableado              64,50
                                       ----------------
BASE IMPONIBLE                                   169,50
I.V.A. 21%                                        35,60
TOTAL ...........................................205,10
""", truth("Marc Serra Puig", ELEC, "2026-118", "2026-10-19", [(21.0, 169.5, 35.6)], 205.10,
           "reparaciones_mantenimiento", layout="electricista")))

DOCS.append(("super_multi_iva", f"""SUPERMERCATS EMPORDÀ, S.A.
NIF {SUPER}
Pl. Catalunya 4 - Figueres
FRA. SIMPLIFICADA: 0412-000883271
21/10/2026 18:04  CAJA 4

LLET SENCERA 1L x6               6,24  A
PA DE MOTLLO                     2,10  A
OLI OLIVA VERGE 1L               8,95  B
PAPER CUINA x4                   3,40  C
DETERGENT 3L                     7,90  C
-----------------------------------------
TOTAL                           28,59
TARJETA                         28,59

  TIPO     BASE      CUOTA
A  4%      8,02       0,32
B 10%      8,14       0,81
C 21%      9,34       1,96
""", truth("Supermercats Empordà, S.A.", SUPER, "0412-000883271", "2026-10-21",
           [(4.0, 8.02, 0.32), (10.0, 8.14, 0.81), (21.0, 9.34, 1.96)], 28.59, "otros_gastos",
           receptor=None, rnif=None, tipo="factura_simplificada", layout="super_multi_iva")))

DOCS.append(("vtc", f"""Factura / Invoice
Movilitat Urbana VTC, S.L.   CIF {VTC}
Invoice number: MUV-ES-2026-7781204
Date: 23/10/2026
Trip: Figueres → Girona Aeroport

Billed to: {OWN_NAME} — VAT ES{OWN}

Fare                       38,18 €
IVA (10%)                   3,82 €
Total                      42,00 €
Paid by card ****4421
""", truth("Movilitat Urbana VTC, S.L.", VTC, "MUV-ES-2026-7781204", "2026-10-23", [(10.0, 38.18, 3.82)], 42.0,
           "viajes_dietas", layout="vtc")))

DOCS.append(("correos", f"""CORREUS I TELÈGRAFS DEL NORD, S.A.
NIF: {POST}
Oficina 1760001 FIGUERES
FACTURA SIMPLIFICADA Nº 1760001-26-0019934
Fecha: 27/10/2026 Hora: 11:20

Paquete nacional 2 kg                     9,40
Certificado con acuse                     5,25
Importe sin IVA                          12,11
IVA 21%                                   2,54
Importe total                            14,65 EUR
""", truth("Correus i Telègrafs del Nord, S.A.", POST, "1760001-26-0019934", "2026-10-27", [(21.0, 12.11, 2.54)], 14.65,
           "transporte_mensajeria", receptor=None, rnif=None, tipo="factura_simplificada", layout="correos")))

DOCS.append(("asesoria_laboral_irpf7", f"""GABINET LABORAL ALT EMPORDÀ, S.L.
CIF {LAB}
Factura 2026/0455                                 Data: 31/10/2026
Client: {OWN_NAME} ({OWN})

Confecció nòmines i assegurances socials octubre (2 treballadors)     60,00
Base imposable                                                        60,00
IVA 21%                                                               12,60
Retenció IRPF 7%                                                      -4,20
Total                                                                 68,40
""", truth("Gabinet Laboral Alt Empordà, S.L.", LAB, "2026/0455", "2026-10-31", [(21.0, 60.0, 12.6)], 68.40,
           "servicios_profesionales", irpf={"tipo": 7.0, "importe": 4.2}, layout="asesoria_laboral_irpf7")))

DOCS.append(("renting", f"""RENTING MEDITERRANI, S.A.
C.I.F.: {RENT}
FACTURA Nº RM/26/0098812
FECHA EMISIÓN: 01/11/2026
CONTRATO: 55-001223  VEHÍCULO: 0000-XXX (furgoneta)
ARRENDATARIO: {OWN_NAME}  C.I.F.: {OWN}

Cuota renting noviembre 2026 ................. 310,00
Seguro incluido en cuota (exento) ............  22,00
Base imponible IVA 21% ....................... 310,00
Cuota IVA 21% ................................  65,10
TOTAL A PAGAR ................................ 397,10 €
""", truth("Renting Mediterrani, S.A.", RENT, "RM/26/0098812", "2026-11-01", [(21.0, 310.0, 65.1), (0.0, 22.0, 0.0)], 397.10,
           "alquiler", layout="renting")))

DOCS.append(("albaran", f"""DISTRIBUCIONS PAPERERES GIRONA, S.L.  NIF {DIST}
ALBARÁN DE ENTREGA Nº AE-55120
Fecha entrega: 03/11/2026
Cliente: {OWN_NAME}
Papel offset 90 g (5 cajas)                 145,00
IVA 21%                                      30,45
Total valorado                              175,45
Mercancía recibida conforme. La factura se emitirá a final de mes.
""", no_factura("albaran")))

DOCS.append(("recibo_tgss", f"""TESORERÍA GENERAL DE LA SEGURIDAD SOCIAL
RECIBO DE LIQUIDACIÓN DE COTIZACIONES
Código de cuenta de cotización: {TGSS_CCC}
Razón social: {OWN_NAME}   NIF {OWN}
Período de liquidación: 10/2026
Total cuotas a ingresar: 1.234,56
Fecha de cargo: 30/11/2026
Justificante del pago realizado mediante domiciliación bancaria.
""", no_factura("recibo_tgss")))

DOCS.append(("tabla_horizontal", f"""Imprès Digital Roses SL · CIF {TABLE}
Av. de Rhode 120 · 17480 Roses

FACTURA F26-1207 · 05/11/2026
Para: {OWN_NAME}, CIF {OWN}

Concepto                    Cant.   Precio   Dto.   IVA    Importe
Roll-up 85x200                 1    100,00    0%    21%     100,00
Catálogos grapados A5        100      0,50    0%    10%      50,00

Base 21%: 100,00   IVA 21%: 21,00   Base 10%: 50,00   IVA 10%: 5,00
Total factura: 176,00 €
""", truth("Imprès Digital Roses SL", TABLE, "F26-1207", "2026-11-05", [(21.0, 100.0, 21.0), (10.0, 50.0, 5.0)], 176.0,
           "publicidad_marketing", layout="tabla_horizontal")))

DOCS.append(("fecha_iso_puntos", f"""HostingNord Serveis Web, S.L.
NIF {ISO}

Factura núm. HN-2026-00871
Fecha factura 2026.10.07
Cliente {OWN_NAME} - NIF {OWN}

Alojamiento web anual plan Pro            120,00
Dominio .cat (1 año)                       18,00
Subtotal                                  138,00
IVA 21 %                                   28,98
Total                                     166,98
""", truth("HostingNord Serveis Web, S.L.", ISO, "HN-2026-00871", "2026-10-07", [(21.0, 138.0, 28.98)], 166.98,
           "software_suscripciones", layout="fecha_iso_puntos")))


def main():
    out = ROOT / "eval" / "realistas3.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real3-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
