#!/usr/bin/env python3
"""Twelfth hand-written realistic set, written 25/11 ~21:00 after all tuning and measured once (blind).
Theme: everyday bills that carry charges which are not IVA — electricity with the electricity tax and the bono social
levy (total in a summary box printed first), Catalan water bill with the water levy (subject to 10 % IVA) and two
municipal fees collected for the town hall (outside the base, like the ITV fee of set 11), an insurance premium receipt
(exempt: base = total, as for bank fees), a telecom bill with a promotional discount, a marketplace invoice with
IVA-included prices and shipping, a full fuel invoice with a club discount, a motorway toll and a municipal car park
ticket; negatives: the autónomo Social Security receipt and an insurance renewal notice.
All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas12.py → eval/realistas12.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, no_factura, truth  # noqa: E402

LUZ = cif("A", "1733120")
AIGUA = cif("A", "1700820")
ASSEG = cif("A", "0863312")
TEL = cif("A", "1755432")
MKT = cif("B", "6698120")
GASOL = cif("B", "1741187")
AUTO = cif("A", "0811455")
PARK = cif("A", "1766001")

DOCS = []

DOCS.append(("luz_resumen_primero", f"""ENERGIA TRAMUNTANA COMERCIALIZADORA FICTICIA, S.A.
CIF {LUZ} · Atención al cliente 900 000 000

        ┌─────────────────────────────────────────┐
        │  IMPORTE FACTURA:          147,58 €     │
        │  Fecha de cargo:           02/12/2026   │
        └─────────────────────────────────────────┘

Nº de factura: ETF-26-0099812        Fecha de emisión: 24/11/2026
Periodo: 21/10/2026 a 20/11/2026
Titular: {OWN_NAME}   NIF {OWN}
CUPS ES0031 4000 0000 0000 AB1C

DETALLE DE LA FACTURA
Término de potencia   5,75 kW x 31 días x 0,103211 €/kW día        18,40 €
Término de energía    598 kWh x 0,161120 €/kWh                     96,35 €
Financiación del bono social  31 días x 0,016774 €/día              0,52 €
Impuesto sobre la electricidad  5,11269632 % s/ 115,27              5,89 €
Alquiler de equipos de medida                                       0,81 €
IVA 21 %  s/ 121,97                                                25,61 €
TOTAL                                                             147,58 €
""", truth("Energia Tramuntana Comercializadora Ficticia, S.A.", LUZ, "ETF-26-0099812", "2026-11-24",
           [(21.0, 121.97, 25.61)], 147.58, "suministros", layout="luz_resumen_primero")))

DOCS.append(("aigua_canon_taxes", f"""AIGÜES DE L'ALT EMPORDÀ FICTÍCIES, S.A.
NIF {AIGUA}
FACTURA Núm. 2026-4-0031877                     Data factura: 18/11/2026
Abonat: {OWN_NAME}  NIF {OWN}
Període: 3r trimestre 2026 (lectura 30/09/2026: 1.245 m3)

CONCEPTES                                              IMPORT
Quota de servei                                          8,10
Consum d'aigua 18 m3                                    14,30
Cànon de l'aigua (Agència Catalana de l'Aigua)          14,30
  Base imposable IVA 10 %                               36,70
  IVA 10 %                                               3,67
Taxa de clavegueram (Ajuntament)                         9,80
Taxa de recollida de residus (Ajuntament)               12,50
TOTAL FACTURA                                           62,67 €
Les taxes municipals no estan subjectes a IVA.
""", truth("Aigües de l'Alt Empordà Fictícies, S.A.", AIGUA, "2026-4-0031877", "2026-11-18", [(10.0, 36.7, 3.67)], 62.67,
           "suministros", layout="aigua_canon_taxes")))

DOCS.append(("recibo_prima_seguro", f"""ASSEGURANCES MEDITERRÀNIA FICTÍCIA, S.A. DE SEGUROS
CIF {ASSEG}
RECIBO DE PRIMA Nº 26-0055871-R
Póliza: Responsabilidad Civil General nº RC-77120
Tomador: {OWN_NAME}   NIF {OWN}
Periodo de cobertura: 01/12/2026 a 30/11/2027
Fecha de emisión: 20/11/2026

Prima neta                                           285,00
Recargo Consorcio de Compensación de Seguros           0,43
Impuesto sobre Primas de Seguros (8 %)                22,80
Recargo CLEA (0,15 %)                                  0,43
TOTAL RECIBO                                         308,66 €
Operación exenta de IVA (art. 20.Uno.16º Ley 37/1992)
""", truth("Assegurances Mediterrània Fictícia, S.A. de Seguros", ASSEG, "26-0055871-R", "2026-11-20",
           [(0.0, 308.66, 0.0)], 308.66, "seguros", layout="recibo_prima_seguro")))

DOCS.append(("telefonia_descuento", f"""TELECOMUNICACIONS DE L'EMPORDÀ FICTÍCIES, S.A.
CIF {TEL}
Factura Nº TE/2611/00456621        Fecha: 01/11/2026
Cliente: {OWN_NAME}  CIF {OWN}

Resumen de cuotas
Fibra 1 Gb empresa                         45,00
2 líneas móviles ilimitadas                 30,00
Centralita virtual                          12,00
Descuento promoción (12 meses)             -15,00
Consumo fuera de tarifa (roaming)            1,24
Total sin impuestos                         73,24
IVA (21%)                                   15,38
TOTAL A PAGAR                               88,62 €
""", truth("Telecomunicacions de l'Empordà Fictícies, S.A.", TEL, "TE/2611/00456621", "2026-11-01",
           [(21.0, 73.24, 15.38)], 88.62, "telefonia_internet", layout="telefonia_descuento")))

DOCS.append(("marketplace_iva_incluido", f"""Mercat Online Fictici Spain, S.L.U.
NIF {MKT}
Factura
Número de factura: ES6-2026-1187762
Fecha de la factura / fecha de entrega: 19 noviembre 2026
Facturar a: {OWN_NAME}, NIF {OWN}

Descripción                               Cant.   Precio (IVA incl.)   Total (IVA incl.)
Cinta adhesiva embalaje 48 mm x 66 m (36)   1         29,99                29,99
Cúter profesional con cuchillas              2          7,50                15,00
Envío                                                                       5,01
                                                    Subtotal (sin IVA)     41,32
                                                    IVA 21 %                8,68
                                                    Total                  50,00 €
""", truth("Mercat Online Fictici Spain, S.L.U.", MKT, "ES6-2026-1187762", "2026-11-19", [(21.0, 41.32, 8.68)], 50.0,
           "material_oficina", layout="marketplace_iva_incluido")))

DOCS.append(("gasolinera_factura_completa", f"""ESTACIÓ DE SERVEI VILAMALLA FICTÍCIA, S.L.
CIF {GASOL}   Ctra. N-II km 758
FACTURA Nº FV-26-118223      21/11/2026 08:41
Cliente: {OWN_NAME}   CIF {OWN}   Matrícula 0000 XXX

GASÓLEO A   45,32 L x 1,489 €/L                67,48
Descuento Club Fictici                          -1,36
TOTAL                                           66,12 €
Base imponible 21%   54,64     Cuota IVA   11,48
Forma de pago: tarjeta
""", truth("Estació de Servei Vilamalla Fictícia, S.L.", GASOL, "FV-26-118223", "2026-11-21", [(21.0, 54.64, 11.48)], 66.12,
           "combustible_vehiculo", layout="gasolinera_factura_completa")))

DOCS.append(("peaje_autopista", f"""AUTOPISTES DEL NORD FICTÍCIES, S.A.
CIF {AUTO}
FACTURA SIMPLIFICADA Nº 0458-2611-0077123
Estación: La Jonquera  Vía 4   20/11/2026 17:12
Entrada: Maçanet   Categoría: Ligeros
IMPORTE                    11,25 €
IVA incluido (21 %)         1,95 €
Pago con tarjeta ****4421
""", truth("Autopistes del Nord Fictícies, S.A.", AUTO, "0458-2611-0077123", "2026-11-20", [(21.0, 9.3, 1.95)], 11.25,
           "combustible_vehiculo", tipo="factura_simplificada", receptor=None, rnif=None, layout="peaje_autopista")))

DOCS.append(("parking_municipal", f"""PÀRQUINGS MUNICIPALS DE FIGUERES FICTICIS, S.A.
NIF {PARK}
Aparcament Plaça del Gra
Tiquet-factura simplificada T-26-552091
Entrada 22/11/2026 09:58   Sortida 22/11/2026 12:31
Temps: 2 h 33 min
Total                      4,80 €
Base 3,97   IVA 21% 0,83
""", truth("Pàrquings Municipals de Figueres Ficticis, S.A.", PARK, "T-26-552091", "2026-11-22", [(21.0, 3.97, 0.83)], 4.80,
           "combustible_vehiculo", tipo="factura_simplificada", receptor=None, rnif=None, layout="parking_municipal")))

DOCS.append(("recibo_cuota_autonomos", f"""TESORERÍA GENERAL DE LA SEGURIDAD SOCIAL
RECIBO DE LIQUIDACIÓN DE COTIZACIONES
Régimen Especial de Trabajadores Autónomos
Titular: Jordi Ficticio Vidal   NIF 40999999X   (administrador de {OWN_NAME})
Periodo de liquidación: 11/2026
Base de cotización                                 1.150,00
Cuota                                                 294,00
Fecha de cargo: 30/11/2026
Entidad: Banc Fictici de l'Empordà
""", no_factura("recibo_cuota_autonomos")))

DOCS.append(("aviso_renovacion_seguro", f"""ASSEGURANCES MEDITERRÀNIA FICTÍCIA, S.A. DE SEGUROS
CIF {ASSEG}
AVISO DE RENOVACIÓN DE SU PÓLIZA RC-77120
Estimado cliente: el 01/12/2026 se renovará su póliza de Responsabilidad Civil.
Prima neta prevista                                  285,00
Impuestos y recargos (estimados)                      23,66
Importe previsto del recibo                          308,66 €
Este aviso no es un recibo. El recibo se emitirá en la fecha de renovación.
Tomador: {OWN_NAME}   NIF {OWN}
""", no_factura("aviso_renovacion_seguro")))


def main():
    out = ROOT / "eval" / "realistas12.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real12-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
