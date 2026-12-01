#!/usr/bin/env python3
"""Second hand-written realistic set, written AFTER tuning the rules on set 1 → its first score is blind.
All companies, people and tax ids are FAKE.   .venv/bin/python scripts/make_realistas2.py → eval/realistas2.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

WATER = cif("A", "1744102")
HOTEL = cif("B", "1709873")
SAAS = cif("B", "6655019")
LAWYER = dni(77219034)
SHOP = cif("B", "8842271")
TAXI = dni(40551288)
BUILD = cif("B", "1777452")
FERR = cif("B", "1725506")
ACAD = cif("B", "1790214")
ENG = cif("B", "1747385")
PROF = cif("B", "1700918")

DOCS = []

DOCS.append(("agua", f"""AIGÜES DE L'EMPORDÀ, S.A.
NIF {WATER}
Factura nº: AE/2026/0193377        Data d'emissió: 04/11/2026
Període: 01/08/2026 - 31/10/2026
Titular: {OWN_NAME}  NIF {OWN}

Quota de servei .......................... 9,80
Consum 18 m3 ............................. 15,60
Cànon de l'aigua (no subjecte) ........... 8,12

Base IVA 10% ............................. 25,40
IVA 10% .................................. 2,54
Import no subjecte ....................... 8,12
TOTAL FACTURA ............................ 36,06 €
""", truth("Aigües de l'Empordà, S.A.", WATER, "AE/2026/0193377", "2026-11-04", [(10.0, 25.40, 2.54), (0.0, 8.12, 0.0)],
           36.06, "suministros", layout="agua")))

DOCS.append(("hotel", f"""HOTEL PORT LLIGAT ***
Explotacions Turístiques Cap de Creus, S.L. - CIF {HOTEL}
Platja de Port Lligat s/n, 17488 Cadaqués

FACTURA Nº H26-02215
Fecha: 08/11/2026
Huésped: Pere Vidal · Empresa: {OWN_NAME} · CIF {OWN}
Llegada 06/11/2026 · Salida 08/11/2026

Alojamiento habitación doble (2 noches)        180,00
Parking (2 días)                                 20,00

Desglose de impuestos
Tipo       Base      Cuota
10 %     180,00      18,00
21 %      20,00       4,20

Total factura                                  222,20 EUR
""", truth("Explotacions Turístiques Cap de Creus, S.L.", HOTEL, "H26-02215", "2026-11-08",
           [(10.0, 180.0, 18.0), (21.0, 20.0, 4.2)], 222.20, "viajes_dietas", layout="hotel")))

DOCS.append(("saas_es", f"""Factura
Gestiona Cloud, S.L.
CIF {SAAS} · C/ Colón 1, 46004 Valencia

Facturado a: {OWN_NAME} ({OWN})
Factura: GC-2026-118734
Fecha de factura: 01/11/2026
Plan Profesional — noviembre 2026

Importe neto        29,00 €
IVA (21%)            6,09 €
Total               35,09 €
Pagado con tarjeta terminada en 4421.
""", truth("Gestiona Cloud, S.L.", SAAS, "GC-2026-118734", "2026-11-01", [(21.0, 29.0, 6.09)], 35.09,
           "software_suscripciones", layout="saas_es")))

DOCS.append(("abogado_suplidos", f"""Lluïsa Ferrer Soler — Advocada
NIF {LAWYER} · Col·legiada ICAFIGUERES nº 1234

MINUTA DE HONORARIOS / FACTURA nº 2026-041
Fecha: 10/11/2026
Cliente: {OWN_NAME}, CIF {OWN}

Honorarios procedimiento monitorio 312/2026 ...... 600,00
IVA 21% ........................................... 126,00
Retención IRPF 15% ................................ -90,00
Suplidos: tasas judiciales ........................ 150,00
TOTAL A PAGAR ..................................... 786,00 €
""", truth("Lluïsa Ferrer Soler", LAWYER, "2026-041", "2026-11-10", [(21.0, 600.0, 126.0)], 786.0,
           "servicios_profesionales", irpf={"tipo": 15.0, "importe": 90.0}, layout="abogado_suplidos")))

DOCS.append(("tienda_online", f"""Electrònica Garrotxa SL
NIF: ES{SHOP}
www.electronica-garrotxa.example

Número de factura: INV-ES-2026-55120
Fecha de factura: 2 nov 2026
Pedido: 403-99812

Enviar a / Facturar a: {OWN_NAME}, NIF {OWN}

Artículo                         Cant.   Precio neto    IVA      Total
Monitor 27" QHD                    1       206,61       43,39   250,00
Cable HDMI 2 m                     2         6,61        2,78    16,00

Precio neto total: 219,83 €
IVA 21%: 46,17 €
Importe total: 266,00 €
""", truth("Electrònica Garrotxa SL", SHOP, "INV-ES-2026-55120", "2026-11-02", [(21.0, 219.83, 46.17)], 266.0,
           "equipos_informaticos", layout="tienda_online")))

DOCS.append(("taxi", f"""TAXI FIGUERES
Llicència 017 - Jordi Bosch Mas
NIF {TAXI}
Matrícula 0000-XXX
Recorregut: Estació AVE - Pol. Ind. Vilatenim
Data: 05/11/2026  Hora 07:52
Núm. tiquet: 017-26-1188
IMPORT: 18,70 €   (IVA 10% inclòs)
Factura simplificada
""", truth("Jordi Bosch Mas", TAXI, "017-26-1188", "2026-11-05", [(10.0, 17.0, 1.7)], 18.70, "viajes_dietas",
           receptor=None, rnif=None, tipo="factura_simplificada", layout="taxi")))

DOCS.append(("materiales_descuento", f"""MATERIALS DE CONSTRUCCIÓ ROSES, S.L.
CIF: {BUILD}   Tel. 972 00 00 00
Ctra. de Figueres km 3, 17480 Roses

FACTURA                     Núm.: MC-26-07781
                            Fecha: 12/11/2026
Cliente: {OWN_NAME}
CIF: {OWN}

Ref.     Descripción                      Uds.   Precio    Importe
CEM25    Saco cemento gris 25 kg           40      6,25     250,00
YES15    Saco yeso 15 kg                   50      5,00     250,00

                                    Subtotal:              500,00
                                    Descuento 10%:         -50,00
                                    Base imponible:        450,00
                                    IVA 21%:                94,50
                                    TOTAL:                 544,50
""", truth("Materials de Construcció Roses, S.L.", BUILD, "MC-26-07781", "2026-11-12", [(21.0, 450.0, 94.5)], 544.50,
           "reparaciones_mantenimiento", layout="materiales_descuento")))

DOCS.append(("proforma", f"""FACTURA PROFORMA Nº PF-2026-033
Fecha: 13/11/2026
Emisor: Cristalleria Empordanesa S.L. · CIF {cif("B", "1799876")}
Cliente: {OWN_NAME} · CIF {OWN}
Mampara de cristal templado a medida            820,00
Base imponible                                   820,00
IVA 21%                                          172,20
Total                                            992,20
Documento sin validez fiscal. Se emitirá la factura definitiva tras el pago.
""", no_factura("proforma")))

DOCS.append(("nomina", f"""RECIBO INDIVIDUAL DE SALARIOS
Empresa: {OWN_NAME}   CIF: {OWN}
Trabajador: Marta Soler Pujol   NIF: {dni(41662093)}
Periodo de liquidación: 01/10/2026 a 31/10/2026

I. DEVENGOS
Salario base ................................ 1.500,00
Plus convenio ...............................   120,00
A. TOTAL DEVENGADO ........................... 1.620,00
II. DEDUCCIONES
Contingencias comunes 4,70% .................    76,14
Desempleo 1,55% .............................    25,11
IRPF 12% ....................................   194,40
B. TOTAL A DEDUCIR ...........................   295,65
LÍQUIDO TOTAL A PERCIBIR (A-B) ............... 1.324,35
""", no_factura("nomina")))

DOCS.append(("catalan_ferreteria", f"""FERRETERIA LA BISBAL, S.L.
C/ de l'Aigüeta 3 · 17100 La Bisbal d'Empordà · NIF {FERR}

FACTURA
Núm. factura: F-26/0441
Data factura: 3/11/2026
Client: {OWN_NAME} · NIF {OWN}

Concepte                                    Quantitat   Preu    Import
Joc de claus allen                              1      25,00    25,00
Cargol inox M6 (caixa 100)                      3      20,00    60,00

Base imposable                                               85,00
IVA 21%                                                      17,85
TOTAL                                                       102,85 €
""", truth("Ferreteria La Bisbal, S.L.", FERR, "F-26/0441", "2026-11-03", [(21.0, 85.0, 17.85)], 102.85,
           "reparaciones_mantenimiento", layout="catalan_ferreteria")))

DOCS.append(("formacion_exenta", f"""ACADÈMIA DIGITAL ALT EMPORDÀ, S.L.
CIF {ACAD}
FACTURA 2026/0912 — Fecha 14/11/2026
Alumno/empresa: {OWN_NAME} · CIF {OWN}

Curso "Contabilidad para autónomos" (20 h)              300,00 €
Operación exenta de IVA (art. 20.Uno.9º Ley 37/1992)

TOTAL                                                    300,00 €
""", truth("Acadèmia Digital Alt Empordà, S.L.", ACAD, "2026/0912", "2026-11-14", [(0.0, 300.0, 0.0)], 300.0,
           "formacion", layout="formacion_exenta")))

DOCS.append(("ingenieria_pipes", f"""ENGINYERIA TÈCNICA COSTA, S.L. | CIF {ENG} | Av. Salvador Dalí 50, 17600 Figueres
FACTURA Nº 26-0277 | FECHA 16/11/2026
CLIENTE: {OWN_NAME} | CIF {OWN}
CONCEPTO: Proyecto de instalación eléctrica del local

BASE IMPONIBLE | IVA 21% | TOTAL
1.234,56 | 259,26 | 1.493,82
""", truth("Enginyeria Tècnica Costa, S.L.", ENG, "26-0277", "2026-11-16", [(21.0, 1234.56, 259.26)], 1493.82,
           "servicios_profesionales", layout="ingenieria_pipes")))


def main():
    out = ROOT / "eval" / "realistas2.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real2-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
