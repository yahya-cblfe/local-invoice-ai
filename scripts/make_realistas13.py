#!/usr/bin/env python3
"""Thirteenth hand-written realistic set, written 25/11 ~21:50 after all tuning and measured once (blind).
Theme: a freelance translator-designer (an autónoma with a DNI, not the usual S.L.) and the invoices she ISSUES from
invoicing apps: IRPF 15 % and 7 %, line discounts, EU B2B reverse charge (bilingual), a service to a UK client not
subject to Spanish IVA, an invoice to a private person, a partial credit note with IRPF; one expense (coworking);
negatives made with the same app: a quote, a proforma and a payment receipt for an invoice.
All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas13.py → eval/realistas13.jsonl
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

YO = dni(40661234)
YO_NAME = "Marta Puig Ficticia"
MIS = [YO]

ESTUDI = cif("B", "1782234")
AGENCY = "DE287654321"
UKCLI = "GB123456789"
EDIT = cif("B", "0899412")
PART = dni(77123456)
COWORK = cif("B", "1790021")


def truth(*a, **k):
    t = _truth(*a, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


HEAD = f"""{YO_NAME}
Traducción y diseño editorial
NIF: {YO}
C/ Peralada 14, 2º 1ª · 17600 Figueres (Girona)
marta.puig@example.com
"""

DOCS = []

DOCS.append(("app_irpf15", HEAD + f"""
                                                              FACTURA
                                                    Nº factura   F2026-031
                                                    Fecha        03/11/2026
                                                    Vencimiento  03/12/2026
FACTURAR A
Estudi Gràfic Fictici, S.L.
CIF {ESTUDI}
Rambla Nova 22, 43001 Tarragona

CONCEPTO                                        CANT.     PRECIO      TOTAL
Traducción ES>EN catálogo (12.000 palabras)       1     1.080,00   1.080,00
Revisión de pruebas de imprenta                   4        30,00     120,00

                                        Base imponible            1.200,00 €
                                        IVA 21%                     252,00 €
                                        IRPF 15%                   -180,00 €
                                        TOTAL                     1.272,00 €

Forma de pago: transferencia a ES00 0000 0000 0000 0000 0000
""", truth("Marta Puig Ficticia", YO, "F2026-031", "2026-11-03", [(21.0, 1200.0, 252.0)], 1272.0, "ingreso",
           receptor="Estudi Gràfic Fictici, S.L.", rnif=ESTUDI, irpf={"tipo": 15.0, "importe": 180.0},
           direccion="ingreso", layout="app_irpf15")))

DOCS.append(("ue_inversion_bilingue", HEAD + f"""
INVOICE / FACTURA   No. F2026-032
Date / Fecha: 2026-11-06

Bill to / Cliente:
Fiktiv Kommunikation GmbH
VAT ID / NIF-IVA: {AGENCY}
Torstraße 5, 10119 Berlin, Germany

Description / Concepto                                   Amount (EUR)
Localisation of website into Spanish and Catalan               900.00

Subtotal / Base imponible                                      900.00
VAT / IVA 0% - Reverse charge / Inversión del sujeto pasivo      0.00
Total                                                          900.00

Reverse charge: VAT to be accounted for by the recipient (Art. 196 Directive 2006/112/EC).
""", truth("Marta Puig Ficticia", YO, "F2026-032", "2026-11-06", [(0.0, 900.0, 0.0)], 900.0, "ingreso",
           receptor="Fiktiv Kommunikation GmbH", rnif=AGENCY, direccion="ingreso", layout="ue_inversion_bilingue")))

DOCS.append(("reino_unido_no_sujeta", HEAD + f"""
FACTURA Nº F2026-033                                   Fecha: 10/11/2026
Cliente: Fictional Books Ltd · 3 Mill Lane, Oxford OX1 1AA, United Kingdom · VAT {UKCLI}

Diseño de cubierta y maquetación (novela, 320 págs.)                650,00 €
Base imponible                                                       650,00 €
IVA: operación no sujeta (art. 69.Uno.1º Ley 37/1992)                  0,00 €
Total factura                                                        650,00 €
""", truth("Marta Puig Ficticia", YO, "F2026-033", "2026-11-10", [(0.0, 650.0, 0.0)], 650.0, "ingreso",
           receptor="Fictional Books Ltd", rnif=UKCLI, direccion="ingreso", layout="reino_unido_no_sujeta")))

DOCS.append(("irpf7_descuento_linea", HEAD + f"""
FACTURA
Número: F2026-034
Fecha de expedición: 14/11/2026
Cliente: Edicions de la Badia Fictícies, S.L. — CIF {EDIT}

Concepto                         Uds.   Precio    Dto.    Importe
Maquetación revista nº 18          1    800,00    10%     720,00
Retoque fotográfico (imágenes)    15      8,00     0%     120,00

Base imponible                                             840,00
IVA (21%)                                                  176,40
Retención IRPF (7%) — inicio de actividad                  -58,80
Total a pagar                                              957,60
""", truth("Marta Puig Ficticia", YO, "F2026-034", "2026-11-14", [(21.0, 840.0, 176.4)], 957.6, "ingreso",
           receptor="Edicions de la Badia Fictícies, S.L.", rnif=EDIT, irpf={"tipo": 7.0, "importe": 58.8},
           direccion="ingreso", layout="irpf7_descuento_linea")))

DOCS.append(("cliente_particular", HEAD + f"""
FACTURA F2026-035 · 17/11/2026
Cliente: Pere Vilanova Ficticio · DNI {PART} · C/ Nou 3, 17480 Roses

Traducción jurada de partida de nacimiento (EN>ES)              60,00
Envío certificado                                                5,00
Base imponible                                                  65,00
IVA 21 %                                                        13,65
TOTAL                                                           78,65 €
""", truth("Marta Puig Ficticia", YO, "F2026-035", "2026-11-17", [(21.0, 65.0, 13.65)], 78.65, "ingreso",
           receptor="Pere Vilanova Ficticio", rnif=PART, direccion="ingreso", layout="cliente_particular")))

DOCS.append(("rectificativa_irpf", HEAD + f"""
FACTURA RECTIFICATIVA Nº R2026-002
Fecha: 20/11/2026
Rectifica la factura F2026-031 de 03/11/2026 (abono parcial: 4 revisiones no realizadas → descuento acordado)
Cliente: Estudi Gràfic Fictici, S.L. · CIF {ESTUDI}

Abono por servicios no prestados                              -200,00
Base imponible                                                -200,00
IVA 21%                                                        -42,00
IRPF 15%                                                        30,00
Total                                                         -212,00
""", truth("Marta Puig Ficticia", YO, "R2026-002", "2026-11-20", [(21.0, -200.0, -42.0)], -212.0, "ingreso",
           receptor="Estudi Gràfic Fictici, S.L.", rnif=ESTUDI, irpf={"tipo": 15.0, "importe": -30.0}, tipo="rectificativa",
           direccion="ingreso", layout="rectificativa_irpf")))

DOCS.append(("gasto_coworking", f"""ESPAI COWORK FIGUERES FICTICI, S.L.
CIF {COWORK} · Pujada del Castell 8, Figueres
FACTURA C-26/1188                     Fecha: 01/11/2026
Cliente: {YO_NAME} · NIF {YO}

Puesto fijo coworking — noviembre 2026                  150,00
Taquilla                                                  10,00
Base imponible                                           160,00
IVA 21%                                                   33,60
Total                                                    193,60 €
""", truth("Espai Cowork Figueres Fictici, S.L.", COWORK, "C-26/1188", "2026-11-01", [(21.0, 160.0, 33.6)], 193.6,
           "alquiler", receptor=YO_NAME, rnif=YO, layout="gasto_coworking")))

DOCS.append(("presupuesto_misma_app", HEAD + f"""
                                                              PRESUPUESTO
                                                    Nº           P2026-014
                                                    Fecha        18/11/2026
                                                    Válido hasta 18/12/2026
CLIENTE
Edicions de la Badia Fictícies, S.L.
CIF {EDIT}

CONCEPTO                                        CANT.     PRECIO      TOTAL
Maquetación anuario 2027 (96 págs.)               1     1.900,00   1.900,00

                                        Base imponible            1.900,00 €
                                        IVA 21%                     399,00 €
                                        IRPF 15%                   -285,00 €
                                        TOTAL                     2.014,00 €
""", no_factura("presupuesto_misma_app")))

DOCS.append(("proforma_misma_app", HEAD + f"""
                                                     FACTURA PROFORMA
                                                    Nº           PF2026-006
                                                    Fecha        19/11/2026
FACTURAR A
Fiktiv Kommunikation GmbH · VAT ID {AGENCY}

CONCEPTO                                        CANT.     PRECIO      TOTAL
Anticipo 50 % localización app móvil               1       750,00     750,00

                                        Base imponible              750,00 €
                                        IVA 0% (inversión del sujeto pasivo)  0,00 €
                                        TOTAL                       750,00 €
Documento sin validez fiscal. La factura se emitirá al recibir el pago.
""", no_factura("proforma_misma_app")))

DOCS.append(("recibo_pago_factura", HEAD + f"""
RECIBO
Recibí de Estudi Gràfic Fictici, S.L. (CIF {ESTUDI}) la cantidad de 1.060,00 euros
(mil sesenta euros) en concepto de pago de la factura F2026-031 de 03/11/2026, una vez
descontado el abono R2026-002.
Figueres, 24 de noviembre de 2026
Firmado: {YO_NAME}
""", no_factura("recibo_pago_factura")))


def main():
    out = ROOT / "eval" / "realistas13.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real13-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
