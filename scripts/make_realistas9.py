#!/usr/bin/env python3
"""Ninth hand-written realistic set, written 25/11 ~14:35 after all tuning and measured once (blind).
Fully Catalan invoice, IVA-exempt psychologist with IRPF, 'ABONO' credit note, motorway toll, fuel with a 3-decimal
price per litre, 3-decimal unit prices, taxi receipt, per-line discounts; negatives: work report and an internal
expense claim. All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas9.py → eval/realistas9.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

IEV = cif("B", "1781457")
PSI = dni(40556218)
SGO = cif("B", "1727736")
AUT = cif("A", "1704903")
EST = cif("B", "1719952")
ETI = cif("B", "1756618")
TAX = dni(40871234)
OFI = cif("B", "1741183")
FONT = cif("B", "1790771")

DOCS = []

DOCS.append(("catala_complet", f"""INSTAL·LACIONS ELÈCTRIQUES VILABERTRAN, S.L.
NIF {IEV} · Carrer Major 4 · 17760 Vilabertran

FACTURA
Núm.: 26/118                  Data: 02/11/2026
Data de venciment: 02/12/2026
Client: {OWN_NAME}
NIF: {OWN}

Concepte                                              Import
Revisió del quadre elèctric i canvi de magnetotèrmics  415,00

Base imposable                                        415,00
Quota IVA 21%                                          87,15
Total factura                                         502,15 €
""", truth("Instal·lacions Elèctriques Vilabertran, S.L.", IEV, "26/118", "2026-11-02", [(21.0, 415.0, 87.15)], 502.15,
           "reparaciones_mantenimiento", layout="catala_complet")))

DOCS.append(("psicologa_exempta", f"""Clara Bosch Vidal
Psicòloga col·legiada núm. 12345 · NIF {PSI}

FACTURA 2026-031
Data: 03/11/2026
Client: {OWN_NAME} · NIF {OWN}

Sessions de suport psicològic a l'equip (4 sessions)     300,00 €
IVA: exempt (art. 20.U.3r Llei 37/1992)                    0,00 €
Retenció IRPF 15%                                         -45,00 €
Total                                                     255,00 €
""", truth("Clara Bosch Vidal", PSI, "2026-031", "2026-11-03", [(0.0, 300.0, 0.0)], 255.0, "servicios_profesionales",
           irpf={"tipo": 15.0, "importe": 45.0}, layout="psicologa_exempta")))

DOCS.append(("abono_titulo", f"""SUBMINISTRAMENTS GRÀFICS OLOT, S.L.
CIF {SGO}

ABONO Nº AB-2026-004
Fecha: 05/11/2026
Referencia: factura F-2026-0388 de 20/10/2026
Cliente: {OWN_NAME}  CIF {OWN}

Devolución de 2 cajas de tinta (defecto de fabricación)       -60,00
Base imponible                                                -60,00
IVA 21%                                                       -12,60
Total abono                                                   -72,60
""", truth("Subministraments Gràfics Olot, S.L.", SGO, "AB-2026-004", "2026-11-05", [(21.0, -60.0, -12.6)], -72.60,
           "compras_mercaderias", tipo="rectificativa", layout="abono_titulo")))

DOCS.append(("peaje", f"""AUTOPISTES DE L'EMPORDÀ, S.A.
NIF {AUT}
FACTURA SIMPLIFICADA Nº 0071-261106-00893
06/11/2026 10:31   Vía 3   Clase vehículo 1
Recorrido: La Jonquera - Girona Nord
IMPORTE                7,35 EUR
IVA 21% incluido:      1,28
Pago con tarjeta
""", truth("Autopistes de l'Empordà, S.A.", AUT, "0071-261106-00893", "2026-11-06", [(21.0, 6.07, 1.28)], 7.35,
           "combustible_vehiculo", receptor=None, rnif=None, tipo="factura_simplificada", layout="peaje")))

DOCS.append(("gasolina_3_decimales", f"""ESTACIÓ DE SERVEI LA JONQUERA, S.L.
NIF {EST}
Factura simplificada 0004-118827
07/11/2026 08:12   Surtidor 5
Producto: Gasóleo A
Litros: 40,25
Precio/L: 1,559 €
Importe: 62,75 €
Base imponible: 51,86   IVA 21%: 10,89
""", truth("Estació de Servei La Jonquera, S.L.", EST, "0004-118827", "2026-11-07", [(21.0, 51.86, 10.89)], 62.75,
           "combustible_vehiculo", receptor=None, rnif=None, tipo="factura_simplificada", layout="gasolina_3_decimales")))

DOCS.append(("precios_3_decimales", f"""ETIQUETES I ADHESIUS DEL TER, S.L.  —  CIF {ETI}
FACTURA EAT-26-00731     Fecha 08/11/2026
Cliente: {OWN_NAME}     CIF {OWN}

Descripción                          Cantidad     Precio     Importe
Etiquetas adhesivas 50x30 mm        5.000 uds     0,045       225,00
Rollo ribbon cera 110 mm               2 uds     12,500        25,00

Base imponible                                                250,00
IVA 21%                                                        52,50
Total                                                         302,50
""", truth("Etiquetes i Adhesius del Ter, S.L.", ETI, "EAT-26-00731", "2026-11-08", [(21.0, 250.0, 52.5)], 302.50,
           "compras_mercaderias", layout="precios_3_decimales")))

DOCS.append(("taxi_iva_incl", f"""TAXI - Llicència 17 - Figueres
Joan Pujol Mas · NIF {TAX}
Rebut-factura nº 2026-1187
Data: 08/11/2026  19:40
Trajecte: Figueres - Girona Aeroport
Import total: 18,50 € (IVA 10% inclòs)
""", truth("Joan Pujol Mas", TAX, "2026-1187", "2026-11-08", [(10.0, 16.82, 1.68)], 18.50,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada", layout="taxi_iva_incl")))

DOCS.append(("descuento_por_linea", f"""OFIMÀTICA FIGUERES, S.L.
CIF {OFI}
Factura OF-26-2231 · 09/11/2026
Cliente: {OWN_NAME} · CIF {OWN}

Artículo              Cant.   Precio   Dto.   Importe
Tóner negro XL           2     25,00    10%     45,00
Papel A4 80 g (caja)     5      5,00     0%     25,00

Base imponible                                  70,00
IVA 21%                                         14,70
Total factura                                   84,70
""", truth("Ofimàtica Figueres, S.L.", OFI, "OF-26-2231", "2026-11-09", [(21.0, 70.0, 14.7)], 84.70,
           "material_oficina", layout="descuento_por_linea")))

DOCS.append(("parte_trabajo", f"""FONTANERIA RIBES, S.L. — CIF {FONT}
PARTE DE TRABAJO Nº 3312
Fecha: 10/11/2026
Cliente: {OWN_NAME}
Trabajo realizado: reparación de fuga en lavabo de la planta baja
Horas: 2,5          Material: sifón y latiguillo
Importe estimado: 95,00 € + IVA
Firma del cliente: ____________
La factura se enviará a final de mes.
""", no_factura("parte_trabajo")))

DOCS.append(("nota_gastos", f"""{OWN_NAME}
NOTA DE GASTOS — noviembre 2026
Empleado: Pere Vidal
Kilometraje: 120 km x 0,26 €/km              31,20
Dietas (2 medias dietas)                      26,67
Total a reembolsar al empleado                57,87
Adjuntar justificantes. Aprobado por: Dirección
""", no_factura("nota_gastos")))


def main():
    out = ROOT / "eval" / "realistas9.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real9-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
