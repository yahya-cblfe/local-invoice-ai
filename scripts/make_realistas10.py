#!/usr/bin/env python3
"""Tenth hand-written realistic set, written 25/11 ~14:40 after all tuning and measured once (blind).
Gestoría mix: income invoices made with the client's own tools (modern SaaS layout, intra-EU exempt sale,
spreadsheet-made, own shop ticket) and new expense kinds (lawyer with provisión de fondos, Irish ads platform with
reverse charge, training with IVA, summary printed before the details); negatives: lease contract and a newsletter
about e-invoicing. All companies, people and tax ids are FAKE.
  .venv/bin/python scripts/make_realistas10.py → eval/realistas10.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import OWN, OWN_NAME, cif, dni, no_factura, truth  # noqa: E402

REST = cif("B", "1700672")
FRC = "FR83512345678"
HOT = cif("B", "1769381")
ADV = dni(40778810)
ADS = "IE9876543W"
ACA = cif("B", "1714985")
NETS = cif("B", "1738264")

DOCS = []

DOCS.append(("emitida_saas", f"""Factura #2026-0412

De
{OWN_NAME}
NIF {OWN}
C/ Nou 3, 17600 Figueres

Para
Restaurant Can Fabes Fictici, S.L.
NIF {REST}

Emitida: 01/11/2026      Vence: 01/12/2026

Concepto                                   Cantidad     Precio       Total
Cartas de menú plastificadas A3                  40     18,75 €    750,00 €
Manteles individuales impresos (pack 500)         2    250,00 €    500,00 €

Subtotal                                                       1.250,00 €
IVA 21 %                                                         262,50 €
Total                                                          1.512,50 €
""", truth(OWN_NAME, OWN, "2026-0412", "2026-11-01", [(21.0, 1250.0, 262.5)], 1512.5, "ingreso",
           receptor="Restaurant Can Fabes Fictici, S.L.", rnif=REST, direccion="ingreso", layout="emitida_saas")))

DOCS.append(("emitida_intracomunitaria", f"""{OWN_NAME.upper()}
NIF/VAT ES{OWN} · C/ Nou 3 · 17600 Figueres · Spain

FACTURA / INVOICE Nº 2026-E-007
Fecha / Date: 04/11/2026

Cliente / Customer: Imprimerie du Roussillon SARL
TVA / VAT: {FRC}
12 av. de la Gare, 66000 Perpignan, France

Impresión catálogos 48 p. (2.000 ejemplares)                2.000,00
Base imponible / Taxable base                               2.000,00
IVA 0 % — Entrega intracomunitaria exenta (art. 25 LIVA)        0,00
Total EUR                                                   2.000,00
""", truth(OWN_NAME, OWN, "2026-E-007", "2026-11-04", [(0.0, 2000.0, 0.0)], 2000.0, "ingreso",
           receptor="Imprimerie du Roussillon SARL", rnif=FRC, direccion="ingreso", layout="emitida_intracomunitaria")))

DOCS.append(("emitida_hoja_calculo", f"""| {OWN_NAME} | CIF: {OWN} |
| Factura nº: 45/2026 | Fecha: 06/11/2026 |
| Cliente: Hotel Mar Fictici de Roses, S.L. | CIF: {HOT} |
| Descripción | Unidades | Precio | Importe |
| Tarjetas de visita 350 g | 4 | 45,00 | 180,00 |
| Flyers A5 a color | 1 | 200,00 | 200,00 |
| SUBTOTAL | | | 380,00 |
| IVA (21%) | | | 79,80 |
| TOTAL FACTURA | | | 459,80 |
""", truth(OWN_NAME, OWN, "45/2026", "2026-11-06", [(21.0, 380.0, 79.8)], 459.80, "ingreso",
           receptor="Hotel Mar Fictici de Roses, S.L.", rnif=HOT, direccion="ingreso", layout="emitida_hoja_calculo")))

DOCS.append(("emitida_ticket_tienda", f"""{OWN_NAME}
NIF {OWN}
Botiga: C/ Nou 3 - Figueres
Factura simplificada nº T-0001-2026-08812
07/11/2026 12:15

Fotocopias color A4 (x60)            18,00
Encuadernación espiral (x3)          18,30
TOTAL (IVA 21% incluido)             36,30
Base 30,00  Cuota IVA 6,30
Gracias por su visita
""", truth(OWN_NAME, OWN, "T-0001-2026-08812", "2026-11-07", [(21.0, 30.0, 6.3)], 36.30, "ingreso",
           receptor=None, rnif=None, tipo="factura_simplificada", direccion="ingreso", layout="emitida_ticket_tienda")))

DOCS.append(("abogado_provision_fondos", f"""Marc Ferrer Puig — Abogado
NIF {ADV} · Colegiado ICAG nº 4567
C/ Rutlla 20, 17002 Girona

FACTURA 2026/0158
Fecha: 09/11/2026
Cliente: {OWN_NAME}  CIF {OWN}

Honorarios reclamación de impago a cliente                 400,00
IVA 21%                                                     84,00
Retención IRPF 15%                                         -60,00
Provisión de fondos para procurador y tasas                100,00
TOTAL                                                      524,00
""", truth("Marc Ferrer Puig", ADV, "2026/0158", "2026-11-09", [(21.0, 400.0, 84.0)], 524.0, "servicios_profesionales",
           irpf={"tipo": 15.0, "importe": 60.0}, layout="abogado_provision_fondos")))

DOCS.append(("ads_irlanda", f"""Fictional Ads Ireland Limited
1 Harbour Square, Dublin 2, Ireland
VAT number: {ADS}

Invoice
Invoice number: 5512098834
Invoice date: 10 Nov 2026
Billing period: 1 Oct 2026 - 31 Oct 2026

Bill to: {OWN_NAME}
VAT: ES{OWN}

Description                                   Amount (EUR)
Advertising campaign "Imprenta Figueres"            150.00
Subtotal                                            150.00
VAT (0%)                                              0.00
Total in EUR                                        150.00
Reverse charge: VAT to be accounted for by the recipient (Art. 196, Council Directive 2006/112/EC).
""", truth("Fictional Ads Ireland Limited", ADS, "5512098834", "2026-11-10", [(0.0, 150.0, 0.0)], 150.0,
           "publicidad_marketing", layout="ads_irlanda")))

DOCS.append(("formacion_con_iva", f"""ACADÈMIA DIGITAL ALT EMPORDÀ, S.L.
CIF {ACA}
Factura AD-26-0390 · Data 12/11/2026
Alumne / empresa: {OWN_NAME} · CIF {OWN}

Curs d'Excel avançat per a l'empresa (16 h, 3 persones)       240,00
Base imposable                                                240,00
IVA 21%                                                        50,40
Total                                                         290,40
""", truth("Acadèmia Digital Alt Empordà, S.L.", ACA, "AD-26-0390", "2026-11-12", [(21.0, 240.0, 50.4)], 290.40,
           "formacion", layout="formacion_con_iva")))

DOCS.append(("resumen_antes_detalle", f"""NETEJES I SERVEIS COSTA BRAVA, S.L. · CIF {NETS}
FACTURA NSC-26-1104 · FECHA 14/11/2026
CLIENTE: {OWN_NAME} · CIF {OWN}

RESUMEN
Base imponible        1.000,00
IVA 21%                 210,00
Total factura         1.210,00

DETALLE DE SERVICIOS
Limpieza oficinas (20 servicios x 30,00)        600,00
Limpieza cristales escaparate (4 x 50,00)       200,00
Limpieza fin de obra taller                     200,00
""", truth("Netejes i Serveis Costa Brava, S.L.", NETS, "NSC-26-1104", "2026-11-14", [(21.0, 1000.0, 210.0)], 1210.0,
           "otros_gastos", layout="resumen_antes_detalle")))

DOCS.append(("contrato_arrendamiento", f"""CONTRATO DE ARRENDAMIENTO DE LOCAL DE NEGOCIO

En Figueres, a 15 de noviembre de 2026.
De una parte, Montserrat Puig Casals, con DNI 40336172Z (arrendadora), y de otra {OWN_NAME},
con CIF {OWN} (arrendataria).
TERCERA.- Renta. La renta mensual será de 800,00 € más el IVA correspondiente (21 %), es decir
968,00 €, a la que se aplicará la retención de IRPF que proceda, pagadera los cinco primeros días de cada mes.
""", no_factura("contrato_arrendamiento")))

DOCS.append(("boletin_verifactu", """Boletín de la gestoría — noviembre 2026
Novedades VeriFactu: la factura con QR será obligatoria para sociedades desde 2026.
Recuerde: cada factura debe incluir número, fecha, NIF del emisor y del cliente, base imponible,
tipo de IVA y cuota. Las sanciones por software no adaptado pueden llegar a 50.000,00 € por ejercicio.
Si tiene dudas, pida cita en el 972 000 000.
""", no_factura("boletin_verifactu")))


def main():
    out = ROOT / "eval" / "realistas10.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real10-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
