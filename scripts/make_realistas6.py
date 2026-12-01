#!/usr/bin/env python3
"""Sixth hand-written realistic set, written 25/11 ~14:10 after all tuning and measured once (blind).
Formats not in sets 1–5: bookshop ticket with 4 % + 21 % IVA included, French supplier with reverse charge
(bilingual FACTURE / FACTURA), global discount before the base, haulier with IRPF 1 %, invoice issued to a
private person, whole-euro amounts with the total in words, machinery hire with a deposit outside IVA, and three
negatives (community-fee receipt, bank-transfer receipt, covering e-mail that mentions an invoice).
All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas6.py → eval/realistas6.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

LLIB = cif("B", "1760338")
FRVAT = "FR40303265045"
SIND = cif("B", "1749027")
TRANS = dni(40112876)
PART = dni(77123456)
CONS = cif("B", "1777413")
MAQ = cif("B", "1724580")

DOCS = []

DOCS.append(("llibreria_4_21", f"""LLIBRERIA DEL CARRER AMPLE, S.L.
NIF {LLIB}
C/ Ample 12 - 17600 Figueres
Factura simplificada: LCA-26-009871
Data: 13/11/2026 17:22

1 Manual de comptabilitat pràctica     18,00 A
1 Llibreta A4 quadres                   4,50 B
2 Bolígrafs gel blau                    3,00 B
TOTAL                                  25,50
Targeta                                25,50

     Base imposable   IVA
A 4%      17,31       0,69
B 21%      6,20       1,30
""", truth("Llibreria del Carrer Ample, S.L.", LLIB, "LCA-26-009871", "2026-11-13",
           [(4.0, 17.31, 0.69), (21.0, 6.2, 1.3)], 25.50, "formacion", receptor=None, rnif=None,
           tipo="factura_simplificada", layout="llibreria_4_21")))

DOCS.append(("proveedor_frances", f"""ENCRES LUMIÈRE SAS
12 rue des Imprimeurs, 66000 Perpignan, France
N° TVA intracommunautaire : {FRVAT}

FACTURE / FACTURA
N° facture / Nº factura : EL-2026-1187
Date / Fecha : 12/11/2026

Client / Cliente : {OWN_NAME}
NIF-IVA : ES{OWN}

Encre offset noire 2,5 kg (x 8)                       560,00
Encre offset cyan 2,5 kg (x 4)                        300,00
Total HT / Base imponible                             860,00
TVA / IVA                                               0,00
Total TTC / Total                                     860,00 EUR
Autoliquidation — Inversión del sujeto pasivo (art. 84.Uno.2º LIVA, entrega intracomunitaria)
""", truth("Encres Lumière SAS", FRVAT, "EL-2026-1187", "2026-11-12", [(0.0, 860.0, 0.0)], 860.0,
           "compras_mercaderias", layout="proveedor_frances")))

DOCS.append(("recibo_comunidad", f"""COMUNIDAD DE PROPIETARIOS C/ NOU 3 - FIGUERES
CIF H17000000 (administrador: Finques Fictícies)
RECIBO Nº 2026/11-04
Propietario: {OWN_NAME} - Local bajos
Concepto: cuota ordinaria noviembre 2026
Importe: 85,00 EUR
Domiciliado en ES00 0000 0000 0000 0000 0000
""", no_factura("recibo_comunidad")))

DOCS.append(("descuento_global", f"""SUMINISTROS INDUSTRIALES FLUVIÀ, S.L.
CIF {SIND} · Pol. Ind. Vilamalla, 17469

FACTURA SIF-26-3312
Fecha 16/11/2026
Cliente {OWN_NAME} — CIF {OWN}

Guantes nitrilo talla L (caja 100) x 10          260,00
Cinta de embalar marrón 48 mm x 36 rollos        140,00
Subtotal                                          400,00
Descuento comercial 5%                            -20,00
Base imponible                                    380,00
IVA 21%                                            79,80
Total                                             459,80
""", truth("Suministros Industriales Fluvià, S.L.", SIND, "SIF-26-3312", "2026-11-16", [(21.0, 380.0, 79.8)], 459.80,
           "compras_mercaderias", layout="descuento_global")))

DOCS.append(("transportista_irpf1", f"""TRANSPORTS MARC ROCA
Marc Roca Batlle · NIF {TRANS}
Camí de la Riera 3, 17740 Vilafant

Factura: 2026/0093
Data: 18/11/2026
Client: {OWN_NAME}  NIF {OWN}

Ports Figueres - Barcelona (6 palets), 12/11 i 17/11      1.200,00
Base imposable                                            1.200,00
IVA 21%                                                     252,00
Retenció IRPF 1% (activitat en mòduls)                      -12,00
Total factura                                             1.440,00
""", truth("Marc Roca Batlle", TRANS, "2026/0093", "2026-11-18", [(21.0, 1200.0, 252.0)], 1440.0,
           "transporte_mensajeria", irpf={"tipo": 1.0, "importe": 12.0}, layout="transportista_irpf1")))

DOCS.append(("justificante_transferencia", f"""BANC FICTICI DE L'EMPORDÀ
JUSTIFICANTE DE TRANSFERENCIA
Fecha de la operación: 19/11/2026
Ordenante: {OWN_NAME}   NIF {OWN}
Beneficiario: Gràfiques Proveïdora, S.L.
IBAN beneficiario: ES00 0000 0000 0000 0000 0911
Concepto: Pago factura GP-2026-0911
Importe: 726,00 EUR
Comisión: 0,00 EUR
""", no_factura("justificante_transferencia")))

DOCS.append(("emitida_particular", f"""{OWN_NAME}
CIF {OWN} · C/ Nou 3 · 17600 Figueres

Fra. núm.: 2026-B-0042
Fecha: 25-nov-2026

Cliente: Marta Soler Pujol
DNI: {PART}
C/ Rambla 5, 17600 Figueres

Invitaciones de boda impresas (120 u.) y sobres       150,00
Base imponible                                         150,00
IVA 21%                                                 31,50
TOTAL                                                  181,50 €
""", truth(OWN_NAME, OWN, "2026-B-0042", "2026-11-25", [(21.0, 150.0, 31.5)], 181.5, "ingreso",
           receptor="Marta Soler Pujol", rnif=PART, direccion="ingreso", layout="emitida_particular")))

DOCS.append(("euros_enteros_letras", f"""CONSULTORIA WEB ALT EMPORDÀ SL
NIF {CONS}

Figueres, 24 de noviembre de 2026
FACTURA CW-26-118

Cliente: {OWN_NAME}   NIF: {OWN}

Rediseño de la tienda online y formación al personal (precio cerrado)

Base imponible:   1.200 €
IVA (21%):          252 €
Total:            1.452 €
Son: MIL CUATROCIENTOS CINCUENTA Y DOS EUROS
""", truth("Consultoria Web Alt Empordà SL", CONS, "CW-26-118", "2026-11-24", [(21.0, 1200.0, 252.0)], 1452.0,
           "servicios_profesionales", layout="euros_enteros_letras")))

DOCS.append(("alquiler_maquinaria_fianza", f"""LLOGUERS DE MAQUINÀRIA EMPORDÀ, S.L.
CIF {MAQ}

FACTURA Nº LM-2611-0457          FECHA: 20/11/2026
CLIENTE: {OWN_NAME} · CIF {OWN}

Alquiler plataforma elevadora 12 m (3 días)          300,00
BASE IMPONIBLE                                        300,00
IVA 21%                                                63,00
Fianza (no sujeta a IVA, se devuelve a la entrega)    200,00
TOTAL A PAGAR                                         563,00
""", truth("Lloguers de Maquinària Empordà, S.L.", MAQ, "LM-2611-0457", "2026-11-20", [(21.0, 300.0, 63.0)], 563.0,
           "alquiler", layout="alquiler_maquinaria_fianza")))

DOCS.append(("email_adjunto", f"""De: administracion@proveedor-ficticio.example
Para: {OWN_NAME}
Asunto: Factura octubre

Buenos días,

Les adjuntamos la factura F-2026-0456 correspondiente a los servicios de octubre,
por un importe total de 242,00 € (IVA incluido). El vencimiento es el 30/11/2026.

Un saludo,
Administración
""", no_factura("email_adjunto")))


def main():
    out = ROOT / "eval" / "realistas6.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real6-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
