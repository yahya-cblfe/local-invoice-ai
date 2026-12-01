#!/usr/bin/env python3
"""Sixteenth hand-written realistic set, written 26/11 as a BLIND final set (no extractor run on it before it was
committed). Theme: a small health and beauty centre (physiotherapy, hairdressing and a cosmetics shelf, an S.L.):
an exempt physiotherapy invoice it ISSUES to a patient (art. 20.Uno.3º), a hairdresser till ticket it issues
(factura simplificada, IVA included), a marketplace invoice with per-line IVA-excluded / IVA-included columns and a
dotted date, a Spanish booking-software subscription, a cosmetics laboratory invoice dated in words
("3 de noviembre de 2026"), a premises refit with thousand separators everywhere, and a narrow supermarket ticket
with two IVA rates; negatives: a bank account statement, a letter claiming an unpaid invoice and a marketplace
shipping-confirmation e-mail.
All companies, people and tax ids are FAKE (valid checksums, random digits).
  .venv/bin/python scripts/make_realistas16.py → eval/ciego/realistas16.jsonl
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

OWN = cif("B", "1754720")
OWN_NAME = "Espai Salut i Bellesa Fictici, S.L."
MIS = [OWN]

PACIENT = dni(40517786)
VENDOR = cif("B", "7735102")
SOFT = cif("B", "1609847")
COSM = cif("B", "6687931")
REFORMA = cif("B", "1727465")
SUPER = cif("A", "1781054")


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=OWN_NAME, rnif=OWN, **k):
    t = _truth(emisor, enif, numero, fecha, desglose, total, categoria, receptor=receptor, rnif=rnif, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


DOCS = []

DOCS.append(("fisio_exenta_emitida", f"""ESPAI SALUT I BELLESA
Fisioteràpia · Perruqueria · Cosmètica
{OWN_NAME} — NIF {OWN}
C/ Anselm Clavé 15, baixos · 17300 Blanes
Fisioterapeuta responsable: col. nº 0000 CFC

FACTURA Nº FIS-2026-0611
Fecha: 10/11/2026

Paciente: Núria Soler Ficticia
DNI: {PACIENT}
C/ de la Muralla 7, 17300 Blanes

Fecha sesión   Tratamiento                               Importe
13/10/2026     Fisioterapia lumbar (45 min)                40,00
20/10/2026     Fisioterapia lumbar (45 min)                40,00
27/10/2026     Fisioterapia lumbar + punción seca          40,00
03/11/2026     Fisioterapia lumbar (45 min)                40,00
10/11/2026     Fisioterapia lumbar (45 min)                40,00

Total sesiones: 5                         Base imponible  200,00 €
Operación exenta de IVA (art. 20.Uno.3º Ley 37/1992)          0,00 €
                                          TOTAL           200,00 €
Pagado con tarjeta.
""", truth(OWN_NAME, OWN, "FIS-2026-0611", "2026-11-10", [(0.0, 200.0, 0.0)], 200.0, "ingreso",
           receptor="Núria Soler Ficticia", rnif=PACIENT, direccion="ingreso", layout="fisio_exenta_emitida")))

DOCS.append(("ticket_peluqueria_emitido", f"""    ESPAI SALUT I BELLESA
 Espai Salut i Bellesa Fictici SL
       NIF: {OWN}
 C/ Anselm Clavé 15 - BLANES
 ------------------------------
 FACTURA SIMPLIFICADA
 Num: P26-003318
 15/11/2026  17:46   Caixa 1
 Atès per: MIREIA
 ------------------------------
 TALL + RENTAT          18,00
 TINT ARREL             35,00
 ------------------------------
 TOTAL                  53,00
 TARGETA                53,00
 B.IMP 43,80 IVA 21% 9,20
    IVA INCLÒS. GRÀCIES!
""", truth(OWN_NAME, OWN, "P26-003318", "2026-11-15", [(21.0, 43.8, 9.2)], 53.0, "ingreso",
           receptor=None, rnif=None, tipo="factura_simplificada", direccion="ingreso",
           layout="ticket_peluqueria_emitido")))

DOCS.append(("marketplace_columnas", f"""FICTIMARKET.es                                         Factura
                                                       Pagado

Vendido por:  Informàtica Ràpida Maresme Fictícia, S.L.
              C/ del Mar 40, 08300 Mataró
              NIF ES{VENDOR}

Fecha de factura / Fecha de entrega    07.11.2026
Nº de factura                          FMK-ES-26-4471903
Nº de pedido                           405-1189203-7712045

Dirección de facturación               Dirección de envío
Espai Salut i Bellesa Fictici, S.L.    Espai Salut i Bellesa
C/ Anselm Clavé 15, 17300 Blanes       C/ Anselm Clavé 15, 17300 Blanes
NIF {OWN}

Descripción                    Ud.  Precio ud.   IVA   Total       IVA     Total
                                    (sin IVA)          (sin IVA)           (con IVA)
Monitor 24" Full HD IPS,        1    107,43     21%   107,43      22,56   129,99
  HDMI, 75 Hz
Teclado inalámbrico ES          1     24,79     21%    24,79       5,21    30,00

Envío                                                   0,00        0,00     0,00
                                     Subtotal (sin IVA)                   132,22 €
                                     IVA 21 %                              27,77 €
                                     Total                                159,99 €
""", truth("Informàtica Ràpida Maresme Fictícia, S.L.", VENDOR, "FMK-ES-26-4471903", "2026-11-07",
           [(21.0, 132.22, 27.77)], 159.99, "equipos_informaticos", layout="marketplace_columnas")))

DOCS.append(("saas_citas_espanol", f"""AgendaFàcil
AGENDAFÀCIL SOFTWARE FICTICI, S.L.  ·  CIF {SOFT}
C/ Pere IV 300, 08005 Barcelona  ·  factures@agendafacil.example

Factura #AF-2026-11-00731
Fecha: 2026-11-01
Estado: PAGADA (tarjeta •••• 0912)

Facturado a: {OWN_NAME}
NIF: {OWN}

Suscripción                         Periodo                  Importe
Plan Pro (agenda + recordatorios)   01/11/2026-30/11/2026      39,00 €
Usuarios adicionales x 2            01/11/2026-30/11/2026      12,00 €

Subtotal                                                      51,00 €
IVA (21%)                                                     10,71 €
Total                                                         61,71 €
""", truth("AgendaFàcil Software Fictici, S.L.", SOFT, "AF-2026-11-00731", "2026-11-01", [(21.0, 51.0, 10.71)], 61.71,
           "software_suscripciones", layout="saas_citas_espanol")))

DOCS.append(("cosmetica_fecha_texto", f"""LABORATORIS COSMÈTICS DEL BESÒS FICTICIS, S.L.
NIF {COSM}
Rambla Prim 200 · 08019 Barcelona

                                    Barcelona, 3 de noviembre de 2026

Sres. {OWN_NAME}
NIF {OWN}
C/ Anselm Clavé 15, 17300 Blanes

FACTURA número 2026-LC-1452

Producto                                Cantidad   Precio     Importe
Crema hidratante profesional 500 ml          6      18,40      110,40
Aceite de masaje neutro 1 L                  4      12,75       51,00

Importe bruto: 161,40 €. I.V.A. al 21 por ciento: 33,89 €.
Importe total de la factura: ciento noventa y cinco euros con veintinueve céntimos (195,29 €).
Pago: recibo domiciliado a la vista.
""", truth("Laboratoris Cosmètics del Besòs Ficticis, S.L.", COSM, "2026-LC-1452", "2026-11-03",
           [(21.0, 161.4, 33.89)], 195.29, "compras_mercaderias", layout="cosmetica_fecha_texto")))

DOCS.append(("reforma_miles", f"""REFORMES INTEGRALS LA SELVA FICTÍCIES, S.L.
CIF {REFORMA}     Av. Catalunya 55, 17300 Blanes

FACTURA                                     Nº 0187/26
Fecha: 14-11-2026
Cliente: {OWN_NAME} (CIF {OWN})
Obra: adecuación cabina de tratamiento nº 2

Concepto                                        Medición      Precio        Importe
Tabique de placa de yeso laminado 15+48+15       18,50 m2      42,00         777,00
Pintura plástica lisa blanca, 2 manos            96,00 m2       8,60         825,60
Instalación eléctrica cabina (6 puntos de luz,
  8 enchufes, cuadro secundario)                  1 ud      1.120,00       1.120,00
Puerta corredera lacada con kit empotrado         1 ud        696,00         696,00

                                              Base imponible              3.418,60 €
                                              IVA 21 %                      717,91 €
                                              TOTAL FACTURA               4.136,51 €
Forma de pago: 50 % a la firma (ya abonado: 2.068,26 €), resto a la entrega.
""", truth("Reformes Integrals la Selva Fictícies, S.L.", REFORMA, "0187/26", "2026-11-14",
           [(21.0, 3418.6, 717.91)], 4136.51, "reparaciones_mantenimiento", layout="reforma_miles")))

DOCS.append(("ticket_super_dos_tipos", f"""SUPERMERCATS FICTICIS DEL MARESME SA
CIF {SUPER}
Av. Vila de Madrid 3 - Blanes
FRA.SIMPL. 0233-0094-551208
22/11/26 09:31  TPV 3
--------------------------------------
AGUA MINERAL 1,5L X6       2,34  B
CAFE CAPSULAS X20          5,49  B
GALLETAS MARIA 800G        1,89  B
LIMPIACRISTALES 750ML      2,15  A
PAPEL HIGIENICO X12        4,99  A
BAYETAS MICROFIBRA X3      1,79  A
--------------------------------------
6 ARTICULOS          TOTAL     18,65
VISA CONTACTLESS               18,65
--------------------------------------
IVA   BASE IMP.   CUOTA
A 21%      7,38    1,55
B 10%      8,84    0,88
--------------------------------------
""", truth("Supermercats Ficticis del Maresme SA", SUPER, "0233-0094-551208", "2026-11-22",
           [(21.0, 7.38, 1.55), (10.0, 8.84, 0.88)], 18.65, "otros_gastos", receptor=None, rnif=None,
           tipo="factura_simplificada", layout="ticket_super_dos_tipos")))

DOCS.append(("extracto_bancario", f"""CAIXA DEL LITORAL FICTÍCIA
Extracto de cuenta corriente
Titular: {OWN_NAME}   NIF {OWN}
IBAN: ES00 0000 0000 0000 0000 0000
Periodo: 01/11/2026 - 24/11/2026

F. oper.   F. valor   Concepto                                    Importe       Saldo
01/11/26   01/11/26   CARGO TARJETA AGENDAFACIL SOFTWARE           -61,71    5.412,38
03/11/26   03/11/26   ABONO TPV 02/11 (12 OPERACIONES)            612,00    6.024,38
07/11/26   07/11/26   COMPRA FICTIMARKET.ES                       -159,99    5.864,39
10/11/26   10/11/26   ABONO TPV 09/11 (8 OPERACIONES)             355,50    6.219,89
14/11/26   14/11/26   TRANSF. REFORMES INTEGRALS LA SELVA         -2.068,26  4.151,63
18/11/26   18/11/26   COMISION MANTENIMIENTO                       -12,00    4.139,63
22/11/26   22/11/26   CARGO TARJETA SUPERMERCATS                   -18,65    4.120,98

Saldo inicial: 5.474,09   Total cargos: 2.320,61   Total abonos: 967,50   Saldo final: 4.120,98
Este documento es meramente informativo.
""", no_factura("extracto_bancario")))

DOCS.append(("reclamacion_impago", f"""LABORATORIS COSMÈTICS DEL BESÒS FICTICIS, S.L.
NIF {COSM} · Rambla Prim 200 · 08019 Barcelona
Departamento de Administración

                                              Barcelona, 24 de noviembre de 2026
{OWN_NAME}
A/A Administración
C/ Anselm Clavé 15, 17300 Blanes

Asunto: RECLAMACIÓN DE PAGO - Factura 2026-LC-1452

Muy Sres. nuestros:
Según nuestros registros, a fecha de hoy figura pendiente de pago la factura nº 2026-LC-1452
de fecha 3 de noviembre de 2026, por importe de 195,29 € (base 161,40 € + IVA 33,89 €),
cuyo recibo domiciliado nos ha sido devuelto por su banco.
Les rogamos que procedan a su abono mediante transferencia a la cuenta ES00 0000 0000 0000 0000 0000
en un plazo de diez días. Si ya han realizado el pago, rogamos ignoren esta comunicación.

Atentamente,
Dpto. de Cobros
""", no_factura("reclamacion_impago")))

DOCS.append(("email_envio_marketplace", f"""De: FICTIMARKET.es <envios@fictimarket.example>
Asunto: Tu pedido 405-1189203-7712045 se ha enviado

Hola, Espai Salut i Bellesa:
Tu paquete está en camino. Entrega prevista: lunes 9 de noviembre.

  Monitor 24" Full HD IPS              1    129,99 €
  Teclado inalámbrico ES               1     30,00 €
  Envío                                       0,00 €
  Total del pedido (IVA incluido)           159,99 €

Vendido por Informàtica Ràpida Maresme Fictícia, S.L.
Puedes descargar la factura desde «Mis pedidos». Este correo no es una factura.
""", no_factura("email_envio_marketplace")))


def main():
    out = ROOT / "eval" / "ciego" / "realistas16.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real16-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
