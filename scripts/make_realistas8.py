#!/usr/bin/env python3
"""Eighth hand-written realistic set, written 25/11 ~14:30 after all tuning and measured once (blind).
Aimed at silent errors: amounts that look like 'the total' but are not (advance payment deducted, previous balance
added, second currency, tip, part-payment), an eco-fee inside the base, per-line totals, total printed at the top;
negatives: gift receipt and IRPF withholding certificate. All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas8.py → eval/realistas8.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, no_factura, truth  # noqa: E402

FEB = cif("B", "1718867")
TEL = cif("A", "0870031")
SAAS = cif("B", "6690214")
REST = cif("B", "1755120")
VID = cif("B", "1743309")
INF = cif("B", "1709733")
SEO = cif("B", "1786650")
MANT = cif("B", "1730848")
BOT = cif("B", "1772264")

DOCS = []

DOCS.append(("anticipo_descontado", f"""FUSTERIA EBENISTA PALS, S.L.
CIF {FEB}
FACTURA Nº FEP-26-077          FECHA 03/11/2026
CLIENTE: {OWN_NAME} - CIF {OWN}

Mostrador de atención a medida, roble macizo           1.000,00
Base imponible                                          1.000,00
IVA 21%                                                   210,00
Total factura                                           1.210,00
A deducir: anticipo recibido el 01/10/2026               -500,00
TOTAL A PAGAR                                             710,00
""", truth("Fusteria Ebenista Pals, S.L.", FEB, "FEP-26-077", "2026-11-03", [(21.0, 1000.0, 210.0)], 1210.0,
           "reparaciones_mantenimiento", layout="anticipo_descontado")))

DOCS.append(("saldo_anterior", f"""TELECOM NORD, S.A.   NIF {TEL}
Factura nº TN-2611-554120     Fecha de emisión 05/11/2026
Titular: {OWN_NAME}  NIF {OWN}

Cuota fibra 1 Gb + línea fija (noviembre)          50,00
Base imponible                                      50,00
IVA 21%                                             10,50
Importe de esta factura                             60,50
Saldo pendiente de facturas anteriores              30,00
TOTAL A PAGAR                                       90,50
""", truth("Telecom Nord, S.A.", TEL, "TN-2611-554120", "2026-11-05", [(21.0, 50.0, 10.5)], 60.50,
           "telefonia_internet", layout="saldo_anterior")))

DOCS.append(("dos_monedas", f"""Planifica Cloud, S.L. · NIF {SAAS}
Factura PC-2026-11-0931 · Fecha 06/11/2026
Cliente: {OWN_NAME} · NIF {OWN}

Suscripción Planifica Pro (noviembre)                100,00 EUR
Base imponible                                        100,00 EUR
IVA 21%                                                21,00 EUR
Total                                                 121,00 EUR
Equivalent amount for reference: USD 130.68 (rate 1.08)
""", truth("Planifica Cloud, S.L.", SAAS, "PC-2026-11-0931", "2026-11-06", [(21.0, 100.0, 21.0)], 121.0,
           "software_suscripciones", layout="dos_monedas")))

DOCS.append(("ticket_propina", f"""RESTAURANT EL PORT DE LA SELVA, S.L.
NIF {REST}
Factura simplificada R-26-118833
07/11/2026 14:52   Mesa 6   4 comensales

4 Menú del día                         40,00
---------------------------------------
Base imponible 10%                     40,00
IVA 10%                                 4,00
TOTAL                                  44,00
Propina                                 5,00
Total cobrado con tarjeta              49,00
""", truth("Restaurant El Port de la Selva, S.L.", REST, "R-26-118833", "2026-11-07", [(10.0, 40.0, 4.0)], 44.0,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_propina")))

DOCS.append(("pago_parcial", f"""VIDRES I MIRALLS FIGUERES, S.L.
CIF {VID}
Factura: VMF/26/0412
Fecha: 09/11/2026
Cliente: {OWN_NAME} (CIF {OWN})

Sustitución cristal escaparate laminado 6+6            300,00
Base imponible                                          300,00
IVA 21%                                                  63,00
Total factura                                           363,00
Entregado a cuenta                                      200,00
Pendiente de pago                                       163,00
""", truth("Vidres i Miralls Figueres, S.L.", VID, "VMF/26/0412", "2026-11-09", [(21.0, 300.0, 63.0)], 363.0,
           "reparaciones_mantenimiento", layout="pago_parcial")))

DOCS.append(("ecotasa", f"""INFORMÀTICA ROSES, S.L.
NIF {INF}
FACTURA IR-26-1190   10/11/2026
Cliente: {OWN_NAME}   NIF {OWN}

Impresora láser color A4                                249,00
Ecotasa RAEE (gestión de residuos)                        1,20
Base imponible                                          250,20
IVA 21%                                                  52,54
Total                                                   302,74
""", truth("Informàtica Roses, S.L.", INF, "IR-26-1190", "2026-11-10", [(21.0, 250.2, 52.54)], 302.74,
           "equipos_informaticos", layout="ecotasa")))

DOCS.append(("ticket_regalo", f"""BOTIGA DE REGALS EL PORT
NIF {BOT}
*** TICKET REGALO ***
11/11/2026  Caja 1
1 x Taza cerámica personalizada
1 x Libreta artesanal
Cambios hasta el 11/12/2026 presentando este ticket.
Este ticket no muestra precios.
""", no_factura("ticket_regalo")))

DOCS.append(("totales_por_linea_iva_incl", f"""AGÈNCIA SEO COSTA BRAVA, S.L. — CIF {SEO}
Factura ASC-2026-0219 — Fecha 12/11/2026
Cliente: {OWN_NAME} — CIF {OWN}

Descripción                    Cant.   Precio   IVA     Total
Auditoría SEO técnica            1     100,00   21%    121,00
Optimización fichas producto     2      50,00   21%    121,00

Base imponible                                          200,00
IVA 21%                                                  42,00
Total                                                   242,00
""", truth("Agència SEO Costa Brava, S.L.", SEO, "ASC-2026-0219", "2026-11-12", [(21.0, 200.0, 42.0)], 242.0,
           "publicidad_marketing", layout="totales_por_linea_iva_incl")))

DOCS.append(("total_arriba", f"""TOTAL A PAGAR: 847,00 €

MANTENIMENTS INFORMÀTICS DE L'EMPORDÀ, S.L.
CIF {MANT}
Factura MIE-26-0088 · Fecha 13/11/2026 · Vencimiento 13/12/2026
Cliente: {OWN_NAME} · CIF {OWN}

Contrato de mantenimiento informático anual (2027)
Base imponible                                          700,00
IVA 21%                                                 147,00
""", truth("Manteniments Informàtics de l'Empordà, S.L.", MANT, "MIE-26-0088", "2026-11-13", [(21.0, 700.0, 147.0)], 847.0,
           "reparaciones_mantenimiento", layout="total_arriba")))

DOCS.append(("certificado_retenciones", f"""CERTIFICADO DE RETENCIONES E INGRESOS A CUENTA DEL IRPF
Ejercicio 2026 (modelo 190)
Pagador: Gabinet Laboral Alt Empordà, S.L. — CIF B17118400
Perceptor: {OWN_NAME} — NIF {OWN}

Rendimientos de actividades profesionales
Base de retención                                  3.600,00
Retención practicada (15%)                           540,00
Fecha de emisión: 14/11/2026
""", no_factura("certificado_retenciones")))


def main():
    out = ROOT / "eval" / "realistas8.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real8-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
