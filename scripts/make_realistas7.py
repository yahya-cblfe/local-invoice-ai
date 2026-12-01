#!/usr/bin/env python3
"""Seventh hand-written realistic set, written 25/11 ~14:15 after all tuning and measured once (blind).
Structural traps: issuer tax id only in the legal footer, client block printed before the supplier, several
'Nº' fields (customer / order / delivery note / invoice), due date printed before the issue date, a negative
return line, three IVA rates with recargo, Catalan gas bill, chain-store POS ticket, per-line totals with a
TOTALES row, and a 'RECIBÍ' note as a negative. All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas7.py → eval/realistas7.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, no_factura, truth  # noqa: E402

ENV = cif("A", "1733805")
NET = cif("B", "1761249")
PAPT = cif("B", "1704486")
ASC = cif("B", "1795518")
PGD = cif("B", "1712377")
MAY3 = cif("A", "1758840")
GAS = cif("A", "0855661")
BRI = cif("A", "1790213")
EST = cif("B", "1766902")

DOCS = []

DOCS.append(("cif_en_pie", f"""ENVASOS GIRONA
packaging per a la indústria gràfica

Factura FA-2026-1182                Data factura 10/11/2026
Client: {OWN_NAME}
NIF client: {OWN}

Caixes cartró ondulat 40x30x30 (500 u.)                  400,00
Separadors cartró (1.000 u.)                             240,00
Base imposable                                           640,00
IVA 21%                                                  134,40
Total                                                    774,40 €

Envasos Girona, S.A. - Inscrita en el Registre Mercantil de Girona, Tom 1234, Foli 56, Full GI-7890 - CIF {ENV}
""", truth("Envasos Girona, S.A.", ENV, "FA-2026-1182", "2026-11-10", [(21.0, 640.0, 134.4)], 774.40,
           "compras_mercaderias", layout="cif_en_pie")))

DOCS.append(("cliente_primero", f"""Sr./Sra.: {OWN_NAME}
CIF: {OWN}
C/ Nou 3
17600 Figueres
                                         NETEGES PROFESSIONALS ALT EMPORDÀ SL
                                         CIF: {NET}
                                         C/ Muralla 9, 17600 Figueres
FACTURA
Número: NP-1187        Fecha: 11/11/2026

Servicio de limpieza de oficinas y taller - noviembre        210,00
Base imponible                                              210,00
IVA 21%                                                      44,10
Total                                                       254,10
""", truth("Neteges Professionals Alt Empordà SL", NET, "NP-1187", "2026-11-11", [(21.0, 210.0, 44.1)], 254.10,
           "otros_gastos", layout="cliente_primero")))

DOCS.append(("muchos_numeros", f"""PAPELERÍA TÉCNICA GIRONA, S.L.  -  CIF {PAPT}

Nº cliente: 004512
Nº pedido: PED-7781
Nº albarán: ALB-2026-3310
Nº factura: FV26-00417
Fecha: 12/11/2026

Cliente: {OWN_NAME}  CIF {OWN}

Papel couché 135 g SRA3 (2 paquetes)                   89,90
Base imponible                                          89,90
IVA 21%                                                 18,88
Total factura                                          108,78
""", truth("Papelería Técnica Girona, S.L.", PAPT, "FV26-00417", "2026-11-12", [(21.0, 89.9, 18.88)], 108.78,
           "material_oficina", layout="muchos_numeros")))

DOCS.append(("vencimiento_primero", f"""ASCENSORS COSTA BRAVA, S.L.
CIF {ASC}

Vencimiento: 15/12/2026
Fecha pedido: 02/11/2026
Factura ACB/26/1102
Fecha factura: 15/11/2026
Cliente: {OWN_NAME} ({OWN})

Mantenimiento trimestral montacargas (oct-dic 2026)    1.000,00
Base imponible                                         1.000,00
IVA 21%                                                  210,00
TOTAL                                                  1.210,00
""", truth("Ascensors Costa Brava, S.L.", ASC, "ACB/26/1102", "2026-11-15", [(21.0, 1000.0, 210.0)], 1210.0,
           "reparaciones_mantenimiento", layout="vencimiento_primero")))

DOCS.append(("devolucion_en_linea", f"""PAPER GIRONA DISTRIBUCIONS, S.L.     NIF {PGD}
FACTURA PGD-26-2290     17/11/2026
Cliente: {OWN_NAME}     NIF {OWN}

Bobina papel kraft 70 g                     1    150,00     150,00
Bobina papel kraft 90 g                     1    150,00     150,00
Devolución bobina defectuosa (alb. 3301)   -1     45,00     -45,00
                                         Base imponible     255,00
                                         IVA 21%             53,55
                                         Total              308,55
""", truth("Paper Girona Distribucions, S.L.", PGD, "PGD-26-2290", "2026-11-17", [(21.0, 255.0, 53.55)], 308.55,
           "compras_mercaderias", layout="devolucion_en_linea")))

DOCS.append(("tres_tipos_re", f"""MAGATZEM CENTRAL DE L'ALT EMPORDÀ, S.A.
N.I.F. {MAY3}
FACTURA Nº MC-26-77120   FECHA 18/11/2026
CLIENTE: {OWN_NAME}  N.I.F. {OWN}   (en recargo de equivalencia)

BASE      %IVA   CUOTA IVA   %R.E.   CUOTA R.E.
100,00     4,00      4,00     0,50       0,50
200,00    10,00     20,00     1,40       2,80
300,00    21,00     63,00     5,20      15,60
TOTAL FACTURA                          705,90
""", truth("Magatzem Central de l'Alt Empordà, S.A.", MAY3, "MC-26-77120", "2026-11-18",
           [(4.0, 100.0, 4.0), (10.0, 200.0, 20.0), (21.0, 300.0, 63.0)], 705.90, "compras_mercaderias",
           re_=18.9, layout="tres_tipos_re")))

DOCS.append(("gas_catala", f"""GAS NATURAL EMPORDÀ COMERCIALITZADORA, S.A.U.
NIF {GAS}

FACTURA DE GAS NATURAL
Número de factura: GNE2611-00018833
Data d'emissió: 19/11/2026
Període de facturació: 15/09/2026 - 14/11/2026
Titular: {OWN_NAME}  NIF {OWN}

Terme fix                                     12,40 €
Terme variable (412 kWh)                      48,20 €
Impost sobre hidrocarburs                      3,10 €
Lloguer de comptador                           1,50 €
Base imposable                                65,20 €
IVA 21%                                       13,69 €
IMPORT TOTAL A PAGAR                          78,89 €
""", truth("Gas Natural Empordà Comercialitzadora, S.A.U.", GAS, "GNE2611-00018833", "2026-11-19",
           [(21.0, 65.2, 13.69)], 78.89, "suministros", layout="gas_catala")))

DOCS.append(("ticket_cadena_tpv", f"""BRICOLATGE TOTAL EMPORDÀ, S.A.
NIF {BRI}
Botiga 034 - Figueres

N.TICKET: 2611-034-118-9921    OP: 34
20/11/2026 18:02

PINTURA PLASTICA BLANCA 15L           38,90
RODILLO ANTIGOTA 22CM                  6,50
CINTA CARROCERO 36MM X2                4,60
------------------------------------------
TOTAL COMPRA                          50,00
ENTREGADO                             50,00
CAMBIO                                 0,00
Puntos tarjeta cliente acumulados: 50

IVA     BASE     CUOTA
21%     41,32     8,68
FACTURA SIMPLIFICADA
""", truth("Bricolatge Total Empordà, S.A.", BRI, "2611-034-118-9921", "2026-11-20", [(21.0, 41.32, 8.68)], 50.0,
           "reparaciones_mantenimiento", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_cadena_tpv")))

DOCS.append(("recibi", f"""RECIBÍ

He recibido de {OWN_NAME} la cantidad de CIENTO CINCUENTA EUROS (150,00 €)
en concepto de señal para la reserva del stand en la Fira de Figueres 2027.

Figueres, 21 de noviembre de 2026
Firmado: Josep Mas
""", no_factura("recibi")))

DOCS.append(("totales_por_linea", f"""ESTUDI CREATIU ROSES, S.L.
CIF {EST}
Factura n.º: ECR-2026-061
Fecha: 22/11/2026
Cliente: {OWN_NAME} - CIF {OWN}

Concepto                         Neto    IVA %   Importe IVA     Total
Diseño folleto tríptico        300,00     21%         63,00     363,00
Maquetación catálogo           220,00     21%         46,20     266,20
TOTALES                        520,00                109,20     629,20
""", truth("Estudi Creatiu Roses, S.L.", EST, "ECR-2026-061", "2026-11-22", [(21.0, 520.0, 109.2)], 629.20,
           "publicidad_marketing", layout="totales_por_linea")))


def main():
    out = ROOT / "eval" / "realistas7.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real7-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
