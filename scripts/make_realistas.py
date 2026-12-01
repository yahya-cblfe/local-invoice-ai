#!/usr/bin/env python3
"""Hand-written 'realistic' eval set: formats modelled on common real-world Spanish documents
(utility bills, marketplace, restaurant/fuel tickets, gestoría, rent with IRPF, wholesaler with
recargo, foreign SaaS reverse charge, bank direct-debit notice, order confirmation, Catalan).
Every company, person and tax id is FAKE (valid checksums, random digits). Written without
running the extractor first, so the first score is blind (recorded in eval/realistas-ciego-*.json).

  .venv/bin/python scripts/make_realistas.py   → eval/realistas.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.nif import DNI_LETTERS, cif_control  # noqa: E402


def cif(org, digits):
    d, l = cif_control(org, digits)
    return f"{org}{digits}{l if org in 'KPQRSNW' else d}"


def dni(n):
    return f"{n:08d}{DNI_LETTERS[n % 23]}"


OWN = cif("B", "1756342")          # "Taller Gràfic Empordà, S.L." (the client)
OWN_NAME = "Taller Gràfic Empordà, S.L."
MIS = [OWN]


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=OWN_NAME, rnif=OWN, tipo="factura",
          re_=0.0, irpf=None, direccion="gasto", layout=""):
    base = round(sum(r[1] for r in desglose), 2)
    cuota = round(sum(r[2] for r in desglose), 2)
    return {"es_factura": True, "tipo_documento": tipo, "emisor": {"nombre": emisor, "nif": enif},
            "receptor": {"nombre": receptor, "nif": rnif}, "numero": numero, "fecha": fecha, "base_imponible": base,
            "desglose_iva": [{"tipo": t, "base": b, "cuota": c} for t, b, c in desglose], "cuota_iva": cuota,
            "recargo_equivalencia": re_, "retencion_irpf": irpf, "total": total, "moneda": "EUR",
            "direccion": direccion, "categoria": categoria if direccion == "gasto" else "ingreso",
            "_meta": {"layout": layout, "mis_nifs": MIS, "descuadre": False}}


def no_factura(tipo_layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": tipo_layout, "mis_nifs": MIS}}


ELEC = cif("A", "2894411")
MARKET = cif("B", "8817265")
REST = cif("B", "1799031")
FUEL = cif("B", "1763318")
GEST = cif("B", "1712093")
LANDLORD = dni(40336172)
WHOLE = cif("A", "1720458")
PRINTER = cif("B", "0846620")
CLIENT = cif("B", "1788416")
BAKERY = cif("B", "1730195")
TELCO = cif("A", "2867590")
COURIER = cif("B", "6641187")

DOCS = []

# 1. electricity bill: lots of lines, impuesto eléctrico inside the base, totals at the end
DOCS.append(("luz_comercializadora", f"""ELECTRA MEDITERRÁNEA COMERCIALIZADORA, S.A.U.   CIF: {ELEC}
Avda. Diagonal 999, 08019 Barcelona

FACTURA DE ELECTRICIDAD
Nº factura: EM2610/00482213           Fecha de emisión: 05/10/2026
Periodo de facturación: del 01/09/2026 al 30/09/2026 (30 días)
Titular del contrato: {OWN_NAME}   NIF: {OWN}
CUPS: ES0031400000000000XX0F   Potencia contratada P1: 5,750 kW

RESUMEN DE LA FACTURA
Por potencia contratada .......................... 12,35 €
Por energía consumida ............................ 45,20 €
Impuesto sobre la electricidad (5,11%) ...........  2,92 €
Alquiler del equipo de medida ....................  0,81 €
IVA (21% s/ 61,28) ............................... 12,87 €
TOTAL IMPORTE FACTURA ............................ 74,15 €

Se cargará en su cuenta ES** **** **** **** **** 1234 el 12/10/2026.
""", truth("Electra Mediterránea Comercializadora, S.A.U.", ELEC, "EM2610/00482213", "2026-10-05",
           [(21.0, 61.28, 12.87)], 74.15, "suministros", layout="luz_comercializadora")))

# 2. marketplace invoice, per-line VAT table, IVA excluded / included columns
DOCS.append(("marketplace_tabla", f"""Factura
Pagado
Fecha de la factura / Fecha de la entrega   14 octubre 2026
Número de la factura   ES-MKT-2026-11833201
Total pendiente   0,00 €

Vendido por   Ofimàtica Ràpida SL
              C/ Indústria 7, 08840 Viladecans
              NIF ES{MARKET}

Dirección de facturación     {OWN_NAME}, C/ Nou 3, 17600 Figueres. NIF {OWN}

Descripción                        Cant.  Precio unitario   Tipo IVA  Precio unitario  Total
                                          (IVA excluido)              (IVA incluido)   (IVA incluido)
Tóner compatible XL negro             1      24,79 €          21%        30,00 €         30,00 €
Paquete folios A4 500 h               2       8,26 €          21%        10,00 €         19,99 €

                                   Total (IVA excluido)  IVA      Total (IVA incluido)
Total                              41,31 €               8,68 €   49,99 €
""", truth("Ofimàtica Ràpida SL", MARKET, "ES-MKT-2026-11833201", "2026-10-14", [(21.0, 41.31, 8.68)], 49.99,
           "material_oficina", layout="marketplace_tabla")))

# 3. restaurant simplified invoice, IVA 10% included
DOCS.append(("ticket_restaurante", f"""      RESTAURANT CAN TRAMUNTANA
       Rambla 12 - 17600 FIGUERES
          NIF: {REST}
  FACTURA SIMPLIFICADA
  Nº: T001-004512
  Fecha: 25/10/2026  Hora: 14:32
  Mesa: 7   Camarero: Jordi
------------------------------------
  2 MENU DIA            14,50   29,00
  1 AGUA 1L              2,50    2,50
  2 CAFE SOLO            1,40    2,80
------------------------------------
  TOTAL (IVA INCL.)             34,30
  Base Imp.  %IVA   Cuota
    31,18    10,00   3,12
  Pago: TARJETA
     GRACIAS POR SU VISITA
""", truth("Restaurant Can Tramuntana", REST, "T001-004512", "2026-10-25", [(10.0, 31.18, 3.12)], 34.30,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_restaurante")))

# 4. our own issued invoice with IRPF (income)
DOCS.append(("emitida_irpf", f"""{OWN_NAME}
C/ Nou 3, 17600 Figueres (Girona) · NIF {OWN} · hola@tallergrafic.example

FACTURA  2026-A-0087
Fecha: 30 de septiembre de 2026

Cliente:
Agència Costa Brava Viatges, S.L.
NIF: {CLIENT}
Pg. del Mar 22, 17480 Roses

Concepto                                                   Importe
Diseño de catálogo temporada 2027 (48 páginas)          1.500,00 €

Base imponible                                          1.500,00 €
IVA 21 %                                                  315,00 €
Retención IRPF 15 %                                      -225,00 €
TOTAL A PAGAR                                           1.590,00 €

Forma de pago: transferencia a ES00 0000 0000 0000 0000 0000 a 30 días.
""", truth(OWN_NAME, OWN, "2026-A-0087", "2026-09-30", [(21.0, 1500.0, 315.0)], 1590.0, "ingreso",
           receptor="Agència Costa Brava Viatges, S.L.", rnif=CLIENT, irpf={"tipo": 15.0, "importe": 225.0},
           direccion="ingreso", layout="emitida_irpf")))

# 5. foreign SaaS, English, reverse charge (no Spanish VAT)
DOCS.append(("saas_extranjero", f"""INVOICE
CloudCanvas Software Ltd
1 Grand Canal Quay, Dublin 2, Ireland
VAT: IE6388047V

Bill to: {OWN_NAME}
C/ Nou 3, 17600 Figueres, Spain
VAT number: ES{OWN}

Invoice number: CC-INV-0049213
Invoice date: Oct 3, 2026
Service period: Oct 3, 2026 – Nov 2, 2026

Description                         Qty     Unit price     Amount
Team plan (3 seats)                   3      €16.33        €49.00

Subtotal                                                   €49.00
VAT (0%) Reverse charge                                     €0.00
Total                                                      €49.00
Amount paid                                                €49.00

Reverse charge: VAT to be accounted for by the recipient (Art. 196 Directive 2006/112/EC).
""", truth("CloudCanvas Software Ltd", "IE6388047V", "CC-INV-0049213", "2026-10-03", [(0.0, 49.0, 0.0)], 49.0,
           "software_suscripciones", layout="saas_extranjero")))

# 6. gestoría monthly fee with IRPF
DOCS.append(("gestoria", f"""ASSESSORIA FISCAL I COMPTABLE ALT EMPORDÀ, S.L.
NIF {GEST} - C/ Peralada 40, 2n - 17600 Figueres

                                   FACTURA
FECHA ............ 31/10/2026
NÚMERO ........... 26/1043
CLIENTE .......... {OWN_NAME}
N.I.F. ........... {OWN}

CONCEPTO                                                      IMPORTE
Honorarios asesoramiento fiscal, laboral y contable
correspondientes al mes de octubre de 2026                     90,00

                                           SUMA ...........    90,00
                                      21% I.V.A. ..........    18,90
                                     -15% I.R.P.F. ........   -13,50
                                           TOTAL ..........    95,40
""", truth("Assessoria Fiscal i Comptable Alt Empordà, S.L.", GEST, "26/1043", "2026-10-31", [(21.0, 90.0, 18.9)], 95.40,
           "servicios_profesionales", irpf={"tipo": 15.0, "importe": 13.5}, layout="gestoria")))

# 7. fuel ticket, uppercase thermal printer, 2-digit year
DOCS.append(("ticket_gasolinera", f"""   E.S. LA JONQUERA NORD S.L.
   CTRA N-II KM 772  17700 LA JONQUERA
   C.I.F. {FUEL}
   TICKET: 0034567  TERM: 02
   FECHA: 12-10-26   HORA: 08:14
   ------------------------------
   SURT: 04  GASOLEO A
   45,23 L X 1,489 EUR/L
   IMPORTE              67,35 EUR
   ------------------------------
   BASE IMPONIBLE       55,66
   IVA 21%              11,69
   TOTAL                67,35
   VISA ************4421
   FACTURA SIMPLIFICADA
""", truth("E.S. La Jonquera Nord S.L.", FUEL, "0034567", "2026-10-12", [(21.0, 55.66, 11.69)], 67.35,
           "combustible_vehiculo", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_gasolinera")))

# 8. rent of business premises, landlord is a person (DNI), IRPF 19 %
DOCS.append(("alquiler_local", f"""RECIBO-FACTURA DE ALQUILER
Nº 10/2026                                   Figueres, a 1 de octubre de 2026

ARRENDADOR: Montserrat Puig Casals   DNI {LANDLORD}
C/ Sant Pere 18, 17600 Figueres
ARRENDATARIO: {OWN_NAME}   CIF {OWN}

Renta del local comercial sito en C/ Nou 3, bajos, mes de OCTUBRE 2026

  Renta mensual ........................ 800,00 €
  IVA 21% .............................. 168,00 €
  Retención IRPF 19% ................... -152,00 €
  LÍQUIDO A PERCIBIR ................... 816,00 €
""", truth("Montserrat Puig Casals", LANDLORD, "10/2026", "2026-10-01", [(21.0, 800.0, 168.0)], 816.0, "alquiler",
           irpf={"tipo": 19.0, "importe": 152.0}, layout="alquiler_local")))

# 9. wholesaler with recargo de equivalencia, two VAT rates, summary table
DOCS.append(("mayorista_re", f"""DISTRIBUCIONES GIRONA CASH, S.A.            FACTURA
C.I.F.: {WHOLE}                             Nº Fra.: G-118204
Pol. Ind. Mas Xirgu, 17005 Girona            Fecha: 20/10/2026
                                              Cliente: 004417
                                              {OWN_NAME}  {OWN}
Cód.   Descripción                    Cant.   Precio   Dto.   Importe
10022  Rollo papel kraft 50 m          10     12,00    0%     120,00
10431  Cinta adhesiva pack 6            8     10,00    0%      80,00
22010  Galletas surtido 1 kg           20      5,00    0%     100,00

 B.IMPONIBLE   %IVA   CUOTA IVA   %R.E.   CUOTA R.E.
     200,00   21,00       42,00    5,20        10,40
     100,00   10,00       10,00    1,40         1,40
                                          TOTAL FACTURA:   363,80
""", truth("Distribuciones Girona Cash, S.A.", WHOLE, "G-118204", "2026-10-20", [(21.0, 200.0, 42.0), (10.0, 100.0, 10.0)],
           363.80, "compras_mercaderias", re_=11.8, layout="mayorista_re")))

# 10. credit note from a printing supplier
DOCS.append(("rectificativa", f"""IMPRESSIONS DEL VALLÈS, S.L. · CIF {PRINTER}
C/ Sabadell 44, 08201 Sabadell

FACTURA RECTIFICATIVA Nº R-2026-0007
Fecha: 15/10/2026
Rectifica a la factura nº 2026-0153 de fecha 03/09/2026
Motivo: devolución de 500 flyers defectuosos

Cliente: {OWN_NAME} — NIF {OWN}

Descripción                                     Importe
Abono 500 flyers A5 (defectuosos)               -50,00

Base imponible                                  -50,00 €
IVA 21%                                         -10,50 €
Total                                           -60,50 €
""", truth("Impressions del Vallès, S.L.", PRINTER, "R-2026-0007", "2026-10-15", [(21.0, -50.0, -10.5)], -60.50,
           "compras_mercaderias", tipo="rectificativa", layout="rectificativa")))

# 11. NOT an invoice: bank direct-debit notice for a telco bill
DOCS.append(("adeudo_bancario", f"""BANC DEL NORD
Aviso de adeudo por domiciliación SEPA

Titular: {OWN_NAME}
Cuenta: ES** **** **** **** **** 5512
Fecha valor: 08/10/2026

Acreedor: NORDLINK TELECOM S.A.   Identificador acreedor: ES55000{TELCO}
Referencia del mandato: NL-00981234
Concepto: FACTURA NL26-0918822 SEPTIEMBRE
Importe adeudado: 48,40 EUR
Comisiones: 0,00 EUR
Este documento no es una factura. Para cualquier consulta, contacte con el acreedor.
""", no_factura("adeudo_bancario")))

# 12. NOT an invoice: order confirmation e-mail with totals
DOCS.append(("confirmacion_pedido", f"""De: pedidos@paqueteria-express.example
Asunto: Confirmación de tu pedido nº 7781-2201

Hola,
Hemos recibido tu pedido. Te enviaremos la factura cuando se entregue el envío.

Envío nacional 24h (5 bultos)        42,35 €
IVA (21%)                             8,89 €
Total pedido                         51,24 €

Paquetería Exprés Empordà S.L. · CIF {COURIER}
Este correo no es una factura.
""", no_factura("confirmacion_pedido")))

# 13. Catalan invoice from a bakery (IVA 10 %), label 'Data', 'Base imposable'
DOCS.append(("catalan_forn", f"""FORN DE PA SANT LLÀTZER, S.L.
NIF: {BAKERY}
Carrer Major 5 · 17600 Figueres

FACTURA núm. 2026/312
Data: 22/10/2026

Client: {OWN_NAME}
NIF client: {OWN}

Descripció                                   Import
Coca de recapte (30 u.) – inauguració botiga  120,00

Base imposable                               120,00 €
IVA 10 %                                      12,00 €
Total a pagar                                132,00 €
""", truth("Forn de Pa Sant Llàtzer, S.L.", BAKERY, "2026/312", "2026-10-22", [(10.0, 120.0, 12.0)], 132.0,
           "otros_gastos", layout="catalan_forn")))

# 14. telco bill: totals summary first, breakdown later, IVA on the base after discount
DOCS.append(("telco_resumen", f"""NORDLINK TELECOM S.A.
CIF {TELCO}

Tu factura de septiembre
Importe total: 48,40 €
Número de factura: NL26-0918822
Fecha de emisión: 01/10/2026
Cliente: {OWN_NAME} · NIF {OWN}

Detalle
Fibra 1 Gb + móvil ilimitado             50,00 €
Descuento fidelidad                     -10,00 €
Subtotal                                 40,00 €
IVA 21% sobre 40,00 €                     8,40 €
Total                                    48,40 €
""", truth("Nordlink Telecom S.A.", TELCO, "NL26-0918822", "2026-10-01", [(21.0, 40.0, 8.4)], 48.40,
           "telefonia_internet", layout="telco_resumen")))


def main():
    out = ROOT / "eval" / "realistas.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
