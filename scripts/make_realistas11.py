#!/usr/bin/env python3
"""Eleventh hand-written realistic set, written 25/11 ~14:55 after all tuning and measured once (blind).
Bank fee invoice exempt from IVA, vehicle inspection with a DGT fee outside the base, courier with fuel surcharge,
hotel with the Catalan tourist tax (not subject to IVA), SaaS with a plan-change credit, space as thousands
separator, rectificativa por sustitución with positive amounts, abbreviated Catalan date; negatives: loan interest
settlement and a card-charge notice. All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas11.py → eval/realistas11.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, no_factura, truth  # noqa: E402

BANK = cif("A", "1700013")
ITV = cif("B", "1747720")
MSG = cif("B", "0866412")
HOT = cif("B", "1712298")
SAAS = cif("B", "6655087")
PLOT = cif("B", "1785239")
ROT = cif("B", "1720864")
FOTO = cif("B", "1793345")

DOCS = []

DOCS.append(("banco_comisiones", f"""BANC FICTICI DE L'EMPORDÀ, S.A.
NIF {BANK}
FACTURA DE COMISIONES Nº 2026/11/000456
Fecha: 20/11/2026
Titular: {OWN_NAME}   NIF {OWN}
Cuenta: ES00 0000 0000 00 0000000000

Comisión mantenimiento de cuenta (noviembre)        15,00
Comisión transferencias (3 x 1,50)                   4,50
Base exenta                                         19,50
IVA: operación exenta (art. 20.Uno.18º LIVA)         0,00
Total                                               19,50
""", truth("Banc Fictici de l'Empordà, S.A.", BANK, "2026/11/000456", "2026-11-20", [(0.0, 19.5, 0.0)], 19.50,
           "servicios_bancarios", layout="banco_comisiones")))

DOCS.append(("itv_tasa", f"""ITV EMPORDÀ, S.L.
CIF {ITV}
Factura ITV-26-118204      Fecha 17/11/2026
Cliente: {OWN_NAME}   CIF {OWN}
Vehículo: furgoneta 0000-XXX

Inspección técnica periódica                        40,00
IVA 21%                                              8,40
Tasa de Tráfico DGT (no sujeta a IVA, suplido)       4,18
TOTAL                                               52,58
""", truth("ITV Empordà, S.L.", ITV, "ITV-26-118204", "2026-11-17", [(21.0, 40.0, 8.4)], 52.58,
           "combustible_vehiculo", layout="itv_tasa")))

DOCS.append(("mensajeria_recargos", f"""TRANSPORTES URGENTES FICTICIOS, S.L.
CIF {MSG}
Factura TUF-2611-77812   Fecha 18/11/2026
Cliente: {OWN_NAME}   CIF {OWN}

Envío 24 h Figueres > Barcelona (1 bulto, 8 kg)     12,00
Recargo combustible 6 %                              0,72
Seguro de mercancía                                  1,50
Base imponible                                      14,22
IVA 21%                                              2,99
Total                                               17,21
""", truth("Transportes Urgentes Ficticios, S.L.", MSG, "TUF-2611-77812", "2026-11-18", [(21.0, 14.22, 2.99)], 17.21,
           "transporte_mensajeria", layout="mensajeria_recargos")))

DOCS.append(("hotel_tasa_turistica", f"""HOTEL PLATJA FICTÍCIA ***
Hotels Fictícia Costa, S.L. - CIF {HOT}
Factura H-26-03390        Data 19/11/2026
Client: {OWN_NAME} - CIF {OWN}

Allotjament habitació individual (2 nits)             160,00
IVA 10%                                                16,00
Impost sobre estades en establiments turístics
(2 nits x 1,00 €, no subjecte a IVA)                    2,00
Total factura                                         178,00
""", truth("Hotels Fictícia Costa, S.L.", HOT, "H-26-03390", "2026-11-19", [(10.0, 160.0, 16.0), (0.0, 2.0, 0.0)], 178.0,
           "viajes_dietas", layout="hotel_tasa_turistica")))

DOCS.append(("credito_cambio_plan", f"""Gestiona Cloud Fictici, S.L. · NIF {SAAS}
Factura GCF-2026-5531 · Fecha 20/11/2026
Cliente: {OWN_NAME} · NIF {OWN}

Plan Pro anual (dic 2026 - nov 2027)                  240,00 €
Crédito por cambio de plan (saldo plan anterior)      -40,00 €
Base imponible                                        200,00 €
IVA 21%                                                42,00 €
Total                                                 242,00 €
""", truth("Gestiona Cloud Fictici, S.L.", SAAS, "GCF-2026-5531", "2026-11-20", [(21.0, 200.0, 42.0)], 242.0,
           "software_suscripciones", layout="credito_cambio_plan")))

DOCS.append(("miles_con_espacio", f"""TECNOLOGIA D'IMPRESSIÓ FICTÍCIA, S.L.
CIF {PLOT}
FACTURA TIF/2026/0311
Data: 21/11/2026
Client: {OWN_NAME}  CIF {OWN}

Impresora de gran formato 64" (instalación incluida)     1 250,00
Base imponible                                           1 250,00
IVA 21 %                                                   262,50
Total                                                    1 512,50 €
""", truth("Tecnologia d'Impressió Fictícia, S.L.", PLOT, "TIF/2026/0311", "2026-11-21", [(21.0, 1250.0, 262.5)], 1512.5,
           "equipos_informaticos", layout="miles_con_espacio")))

DOCS.append(("rectificativa_sustitucion", f"""RÒTOLS EMPORDÀ FICTICIS, S.L.
CIF {ROT}
FACTURA RECTIFICATIVA (por sustitución) Nº R-2026-011
Fecha: 22/11/2026
Sustituye íntegramente a la factura F-2026-0420 de 10/11/2026 (error en el CIF del cliente)
Cliente: {OWN_NAME}  CIF {OWN}

Rótulo vinilo escaparate 200x80                     500,00
Base imponible                                       500,00
IVA 21%                                              105,00
Total                                                605,00
""", truth("Ròtols Empordà Ficticis, S.L.", ROT, "R-2026-011", "2026-11-22", [(21.0, 500.0, 105.0)], 605.0,
           "publicidad_marketing", tipo="rectificativa", layout="rectificativa_sustitucion")))

DOCS.append(("fecha_abreviada", f"""FOTOGRAFIA PALS FICTÍCIA, S.L.
NIF {FOTO}
Factura núm. F/26/0087
Data: 20 nov. 2026
Client: {OWN_NAME}, NIF {OWN}

Sessió fotogràfica de producte per al catàleg web     300,00
Base imposable                                        300,00
IVA 21%                                                63,00
Total                                                 363,00
""", truth("Fotografia Pals Fictícia, S.L.", FOTO, "F/26/0087", "2026-11-20", [(21.0, 300.0, 63.0)], 363.0,
           "publicidad_marketing", layout="fecha_abreviada")))

DOCS.append(("liquidacion_prestamo", f"""BANC FICTICI DE L'EMPORDÀ, S.A.
LIQUIDACIÓN DE PRÉSTAMO Nº 0000-123456
Titular: {OWN_NAME}   NIF {OWN}
Fecha de liquidación: 15/11/2026
Capital pendiente                                  18.400,00
Amortización de capital                               350,00
Intereses (tipo 4,25 %)                                65,17
Total cargo en cuenta                                 415,17
""", no_factura("liquidacion_prestamo")))

DOCS.append(("aviso_cargo_tarjeta", f"""Aviso de cargo en su tarjeta ****4421
Comercio: TRANSPORTES URGENTES FICTICIOS
Fecha: 18/11/2026 10:02
Importe: 17,21 EUR
Si no reconoce esta operación, llame al 900 000 000.
Titular: {OWN_NAME}
""", no_factura("aviso_cargo_tarjeta")))


def main():
    out = ROOT / "eval" / "realistas11.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real11-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
