#!/usr/bin/env python3
"""Nineteenth hand-written realistic set, written 27/11 as a BLIND final set (no extractor run on it before it was
committed). Theme: a pottery workshop in Manises (València) run by an autónoma in the general IVA regime (customer =
a person with a DNI, trade name 'Terrisseria Llopis'). Six narrow till tickets with new layouts: a petrol station in
Valencian whose IVA summary is a one-row 'BASE IMP. / IVA 21% / TOTAL' table, followed by a contactless card slip
(AID, ARC, AUT, terminal numbers, a second date-time); a supermarket with three rates (4/10/21) in a
'BASE IMPONIBLE / CUOTA' table with no per-line rate marks; a hardware shop with per-line discounts and an 'AHORRO'
line; a Barcelona restaurant in Catalan (table/diners/waiter, a single-line 'B.I. 10% … Q. …' summary); a
stationery shop run by a person (DNI) with prices before IVA and the simplified-invoice number and date only in the
footer; and an airport car park with entry/exit timestamps and a pipe-separated summary. Eight invoices: a clay
supplier in Valencian whose number and date appear only in the page footer, a German kiln-parts maker (bilingual
German/English, DE USt-IdNr, intra-EU supply exempt, dotted dates, delivery date as a distractor), a Mallorcan
photographer in Balearic Catalan (textual date, IRPF 7 % for a new professional, a horizontal four-column totals
box), a packaging supplier's credit note (factura rectificativa / abono, negative quantities and amounts, original
invoice total as a distractor), a pottery fair organiser (association, G-CIF) with stand 21 % + meal vouchers 10 %
and the number/date in a left sidebar, a workshop rent invoice in Valencian with IRPF 19 % and landlord/tenant
blocks side by side, a courier's monthly statement-style invoice with many shipment dates and a fuel surcharge
inside the base, and a Catalan glaze supplier with a right-aligned boxed totals block and two split due dates.
Negatives: a courier payment reminder for an overdue invoice and a bank transfer receipt (Valencian) paying the
clay invoice.
All companies, people and tax ids are FAKE (valid checksums, random digits).
  .venv/bin/python scripts/make_realistas19.py → eval/ciego4/realistas19.jsonl
"""
from __future__ import annotations

import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from make_realistas import cif, dni  # noqa: E402
from make_realistas import truth as _truth  # noqa: E402


def de_ust(first8: str) -> str:
    """German USt-IdNr: 'DE' + 8 digits + ISO 7064 MOD 11,10 check digit."""
    p = 10
    for d in first8:
        s = (int(d) + p) % 10 or 10
        p = (2 * s) % 11
    c = 11 - p
    return "DE" + first8 + str(0 if c == 10 else c)


OWN = dni(20517384)
OWN_NAME = "Amparo Llopis Fictícia"
MIS = [OWN]

GASOL = cif("B", "4683157")
SUPER = cif("A", "4627093")
FERRE = cif("B", "4615829")
REST = cif("B", "6298374")
PAPER = dni(24480719)
PARK = cif("B", "4671042")
ARGIL = cif("B", "1257390")
KILN = de_ust("81462307")
FOTO = dni(43186205)
EMBAL = cif("B", "4639918")
FIRA = cif("G", "0384216")
LLOG = dni(19734056)
TRANSP = cif("A", "4602775")
ESMALT = cif("B", "0871463")


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=OWN_NAME, rnif=OWN, **k):
    t = _truth(emisor, enif, numero, fecha, desglose, total, categoria, receptor=receptor, rnif=rnif, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


DOCS = []
FUERA_BASE: dict[str, float] = {}

DOCS.append(("ticket_gasolinera_valencia_datafon", f"""  ESTACIÓ DE SERVEI L'HORTA
 Carburants Horta Fictícia, S.L.
 Ctra. de Riba-roja km 4
 46940 MANISES (València)
 CIF {GASOL}
--------------------------------
FACTURA SIMPLIFICADA
Núm.: E2-26-0187342
Data: 12/11/2026   Hora: 19:22
--------------------------------
Sortidor: 06
Producte: GASÒLEO A
Litres:            34,21
Preu/litre:        1,459 €
Import:            49,91 €
--------------------------------
BASE IMP.  IVA 21%    TOTAL
  41,25      8,66     49,91
--------------------------------
Pagat amb targeta
     ---- COPIA CLIENT ----
COMERÇ: 000034718   TERM: 00004567
VISA DEBIT        ************4410
AID: A0000000031010
ARC: 00          AUT: 384712
OPER: 000981     12/11/26 19:23
IMPORT:                49,91 EUR
CONTACTLESS  -  VERIFICAT PER PIN
  Conserve aquest comprovant
""", truth("Carburants Horta Fictícia, S.L.", GASOL, "E2-26-0187342", "2026-11-12", [(21.0, 41.25, 8.66)], 49.91,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_gasolinera_valencia_datafon")))

DOCS.append(("ticket_supermercado_tres_tipos", f"""SUPERMERCADOS FICTICIOS DEL TURIA, S.A.
Av. del Mediterrani 61 - 46940 Manises
         CIF: {SUPER}
     TELÉFONO: 960 000 000
15/11/2026 10:48   OP: 104598
FACTURA SIMPLIFICADA: 2391-017-458210
Descripción          P.Unit  Importe
6 LECHE ENTERA 1L      0,89     5,34
  PAN MOLDE INTEGRAL            1,65
  ACEITE GIRASOL 1L             2,10
6 AGUA MINERAL 1,5L    0,41     2,46
  CAFÉ MOLIDO 250G              3,80
  DETERGENTE LÍQ. 3L            7,95
  BOLSA BASURA 30U              1,89
  ESTROPAJO VERDE 3U            1,20
TOTAL (€)                      26,39
TARJETA BANCARIA               26,39
IVA   BASE IMPONIBLE (€)  CUOTA (€)
4%            6,72           0,27
10%           7,60           0,76
21%           9,12           1,92
TOTAL        23,44           2,95
   SE ADMITEN DEVOLUCIONES CON TICKET
""", truth("Supermercados Ficticios del Turia, S.A.", SUPER, "2391-017-458210", "2026-11-15",
           [(4.0, 6.72, 0.27), (10.0, 7.6, 0.76), (21.0, 9.12, 1.92)], 26.39, "otros_gastos", receptor=None,
           rnif=None, tipo="factura_simplificada", layout="ticket_supermercado_tres_tipos")))

DOCS.append(("ticket_ferreteria_descuentos_linea", f"""   FERRETERÍA EL RAJOLAR
 Ferretería Ficticia El Rajolar SL
 C/ Valencia 87  46940 Manises
 C.I.F. {FERRE}
==================================
Factura simplificada T1-26-004417
Fecha 17/11/2026  13:05  Vend.: 02
==================================
GUANTES NITRILO CAJA 100     8,90
  Dto. 10%                  -0,89
LIJA GRANO 120
  10 x 0,45                  4,50
PINCEL PLANO 25MM
  2 x 3,20                   6,40
  Dto. 15%                  -0,96
ESPÁTULA INOX 60MM           4,75
----------------------------------
TOTAL                       22,70
EFECTIVO                    25,00
CAMBIO                       2,30
----------------------------------
USTED AHORRA HOY:            1,85
----------------------------------
Base imponible              18,76
Cuota IVA 21%                3,94
IVA incluido en el precio
""", truth("Ferretería Ficticia El Rajolar SL", FERRE, "T1-26-004417", "2026-11-17", [(21.0, 18.76, 3.94)], 22.70,
           "otros_gastos", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_ferreteria_descuentos_linea")))

DOCS.append(("ticket_restaurant_born_catala", f"""      RESTAURANT CAN FICTICI
          DEL BORN
 Can Fictici del Born, S.L.
 C/ de l'Argenteria 00, 08003 BCN
 NIF {REST}
- - - - - - - - - - - - - - - - -
Taula: 12   Comensals: 2
Cambrer: PERE
FRA. SIMPLIFICADA Nº: R-04417
Data: 06/11/2026      14:52
- - - - - - - - - - - - - - - - -
2 MENÚ MIGDIA    15,50    31,00
1 AIGUA 1L                 2,40
2 CAFÈ SOL        1,40     2,80
- - - - - - - - - - - - - - - - -
TOTAL                     36,20 €
B.I. 10%: 32,91   Q.: 3,29
- - - - - - - - - - - - - - - - -
Servei no inclòs. Moltes gràcies!
""", truth("Can Fictici del Born, S.L.", REST, "R-04417", "2026-11-06", [(10.0, 32.91, 3.29)], 36.20,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_restaurant_born_catala")))

DOCS.append(("ticket_papeleria_numero_al_pie", f"""     PAPELERÍA COLOM
  Rosa Colom Fictícia
  NIF {PAPER}
  Pl. de l'Església 3, Manises
.................................
Art.               Uds  P.s/IVA  Imp.
CUADERNO A4 CUAD.   3    2,10   6,30
ROTUL. PERMANENTE   1    5,80   5,80
ETIQ. ADHESIVAS     2    3,45   6,90
.................................
TOTAL SIN IVA                  19,00
TOTAL IVA (21%)                 3,99
TOTAL                          22,99
Entregado                      30,00
Cambio                          7,01
.................................
Gracias por su compra
Fact. simplificada nº PC-2026/03381
Fecha 18/11/2026 - 11:37
""", truth("Rosa Colom Fictícia", PAPER, "PC-2026/03381", "2026-11-18", [(21.0, 19.0, 3.99)], 22.99,
           "material_oficina", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_papeleria_numero_al_pie")))

DOCS.append(("ticket_parking_aeropuerto", f"""APARCAMIENTO FICTICIO AEROPUERTO
  Parking Aeropuerto Fict. S.L.
  CIF {PARK}
  Camí de la Pista s/n, Manises
--------------------------------
Nº FS: AP2-2611-08812
Fecha: 05/11/2026
Matrícula: 0000-XXX
Entrada: 03/11/2026 06:12
Salida:  05/11/2026 22:47
Estancia: 2d 16h 35m
Tarifa: LARGA ESTANCIA
--------------------------------
Base  31,82 | IVA(21%) 6,68 | Total 38,50
--------------------------------
Pago: TARJETA  ****9921
Buen viaje
""", truth("Parking Aeropuerto Fict. S.L.", PARK, "AP2-2611-08812", "2026-11-05", [(21.0, 31.82, 6.68)], 38.50,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_parking_aeropuerto")))

DOCS.append(("argiles_numero_en_peu", f"""ARGILES I PASTES CERÀMIQUES FICTÍCIES, S.L.
Pol. Ind. El Colador, c/ del Fang 9 · 12200 Onda (Castelló) · CIF {ARGIL}
Tel. 964 000 000 · comandes@argilesficticies.example

                                FACTURA

Client:   {OWN_NAME} — Terrisseria Llopis
          NIF {OWN}
          C/ dels Obradors 14, 46940 Manises (València)
Comanda: CV-2026-1188          Albarà: AL-26-4471          Forma de pagament: rebut 30 dies

Codi     Descripció                                   Quantitat     Preu       Import
PG-25    Pasta de gres blanc (sac 12,5 kg)               20        14,80       296,00
PR-10    Pasta refractària amb xamota (sac 10 kg)         8        16,50       132,00
ES-TR    Esmalt transparent brillant 5 kg                 2        18,75        37,50
PT       Ports (palet)                                    1        35,00        35,00

                                              Base imposable                  500,50
                                              IVA 21 %                        105,11
                                              Total factura                   605,61 €

______________________________________________________________________________________
Factura A-2026/0912 · Data de factura 03/11/2026 · Venciment 03/12/2026 · Pàgina 1/1
Inscrita en el Registre Mercantil de Castelló, Tom 0000, Foli 00, Full CS-00000
""", truth("Argiles i Pastes Ceràmiques Fictícies, S.L.", ARGIL, "A-2026/0912", "2026-11-03",
           [(21.0, 500.5, 105.11)], 605.61, "compras_mercaderias", layout="argiles_numero_en_peu")))

DOCS.append(("brennofen_alemania_intracom", f"""Brennofenbau Fiktiv GmbH · Industriestraße 12 · 95100 Selb · Deutschland
USt-IdNr. / VAT ID: {KILN} · Amtsgericht Hof HRB 0000

Terrisseria Llopis
{OWN_NAME}
C/ dels Obradors 14
46940 Manises (València)
SPANIEN / SPAIN
VAT ID customer: ES{OWN}

RECHNUNG / INVOICE
Rechnungs-Nr. / Invoice no.:     RE-2026-30417
Datum / Date:                    10.11.2026
Kunden-Nr. / Customer no.:       40221
Lieferdatum / Delivery date:     06.11.2026

Pos.  Artikel / Item                                     Menge / Qty   Preis / Price    Betrag / Amount
1     Heizspirale 400 V / Heating element 400 V                2           86,00            172,00
2     Thermoelement Typ S / Thermocouple type S               1           64,50             64,50
3     Ofenplatte 40x40 cm / Kiln shelf 40x40 cm               4           27,25            109,00
4     Versand / Shipping (DHL)                                1           29,00             29,00

                                            Nettobetrag / Net amount               374,50 EUR
                                            USt. / VAT 0 %                           0,00 EUR
                                            Gesamtbetrag / Total                   374,50 EUR

Steuerfreie innergemeinschaftliche Lieferung gemäß § 4 Nr. 1b UStG.
Intra-community supply, VAT exempt; reverse charge — VAT to be accounted for by the recipient.
Zahlbar innerhalb von 14 Tagen ohne Abzug / Payable within 14 days. IBAN DE00 0000 0000 0000 0000 00
""", truth("Brennofenbau Fiktiv GmbH", KILN, "RE-2026-30417", "2026-11-10", [(0.0, 374.5, 0.0)], 374.50,
           "reparaciones_mantenimiento", layout="brennofen_alemania_intracom")))

DOCS.append(("fotograf_mallorca_irpf7_caixa_horitzontal", f"""MIQUEL BONET FICTICI · FOTOGRAFIA DE PRODUCTE
C/ de sa Fàbrica 00, 07013 Palma (Illes Balears) · NIF {FOTO} · hola@bonetfoto.example

Factura núm. MB 31/2026
Palma, 9 de novembre de 2026

Facturat a:  {OWN_NAME} (Terrisseria Llopis)
             NIF {OWN} · C/ dels Obradors 14, 46940 Manises

Concepte                                                         Quantitat    Preu      Import
Sessió de fotografia de producte, catàleg 2027 (una jornada)            1    280,00     280,00
Edició i retoc de fotografies                                          45      4,00     180,00
Cessió de drets d'ús (web i xarxes socials, 2 anys)                     1    120,00     120,00

        +----------------+----------------+----------------+------------------+
        |  BASE          |  IVA 21 %      |  IRPF -7 %     |  TOTAL           |
        +----------------+----------------+----------------+------------------+
        |  580,00        |  121,80        |  -40,60        |  661,20 €        |
        +----------------+----------------+----------------+------------------+

Retenció del 7 % per inici d'activitat professional (art. 101.5 LIRPF).
Pagament per transferència a ES00 0000 0000 0000 0000 0000 abans del 9 de desembre. Moltes gràcies!
""", truth("Miquel Bonet Fictici", FOTO, "MB 31/2026", "2026-11-09", [(21.0, 580.0, 121.8)], 661.20,
           "publicidad_marketing", irpf={"tipo": 7.0, "importe": 40.6},
           layout="fotograf_mallorca_irpf7_caixa_horitzontal")))

DOCS.append(("abono_embalajes_rectificativa", f"""EMBALAJES Y CARTONAJES FICTICIOS DE LEVANTE, S.L.
Pol. Ind. Fuente del Jarro, c/ Ciudad de Sevilla 00 · 46988 Paterna · CIF {EMBAL}

FACTURA RECTIFICATIVA (ABONO)              Nº:     AB-26/0042
                                           Fecha:  19/11/2026
Factura rectificada: FV-26/1873 de fecha 21/10/2026 (importe 847,00 €)
Motivo: devolución de cajas aplastadas en el transporte (art. 15 RD 1619/2012)

Cliente: {OWN_NAME} · Terrisseria Llopis · NIF {OWN}
         C/ dels Obradors 14, 46940 Manises

Referencia   Descripción                                   Cant.     Precio     Importe
CDC-403030   Caja doble canal 40x30x30                       -40       1,85      -74,00
CSP-06       Caja con separadores para 6 botes               -15       2,40      -36,00

                                         Base imponible                        -110,00
                                         IVA 21%                                -23,10
                                         TOTAL ABONO                           -133,10 €
El importe se compensará en la próxima factura.
""", truth("Embalajes y Cartonajes Ficticios de Levante, S.L.", EMBAL, "AB-26/0042", "2026-11-19",
           [(21.0, -110.0, -23.1)], -133.10, "compras_mercaderias", tipo="rectificativa",
           layout="abono_embalajes_rectificativa")))

DOCS.append(("feria_alfareria_barra_lateral", f"""ASOCIACIÓN FICTICIA FERIA DE ALFARERÍA DE AGOST                     CIF {FIRA}
C/ del Botijo 1 · 03698 Agost (Alicante) · feria@alfareriaficticia.example

 FACTURA          | Expositor:  {OWN_NAME}
                  |             Terrisseria Llopis · NIF {OWN}
 Número           |             C/ dels Obradors 14, 46940 Manises
 FA-26/0331       |
                  | Concepto                                   Uds.    Precio    Importe
 Fecha            | Stand 3x3 m, pabellón B (IVA 21%)            1     240,00     240,00
 14/11/2026       | Iluminación adicional de stand (IVA 21%)     1      35,00      35,00
                  | Tique comida expositor (IVA 10%)             4      12,00      48,00
 Stand nº         |
 B-17             | Base imponible 21%     275,00      IVA 21%      57,75
                  | Base imponible 10%      48,00      IVA 10%       4,80
 Edición          |
 XXI · 2026       | TOTAL FACTURA                                          385,55 €
                  |
 Pago             | Abonado por transferencia el 30/09/2026 (reserva de stand).
 Transferencia    |
""", truth("Asociación Ficticia Feria de Alfarería de Agost", FIRA, "FA-26/0331", "2026-11-14",
           [(21.0, 275.0, 57.75), (10.0, 48.0, 4.8)], 385.55, "publicidad_marketing",
           layout="feria_alfareria_barra_lateral")))

DOCS.append(("lloguer_taller_irpf19_valencia", f"""                       FACTURA DE LLOGUER DE LOCAL

ARRENDADOR                                    ARRENDATÀRIA
Josep Vicent Garcia Fictici                   {OWN_NAME}
NIF {LLOG}                                 NIF {OWN}
C/ de la Séquia 5, 3a                         C/ dels Obradors 14
46940 Manises                                 46940 Manises

Factura núm.: LL-11/2026                      Data: 01/11/2026

En concepte de renda del mes de novembre de 2026 del local destinat a taller de ceràmica situat
al carrer dels Obradors 14, baix, de Manises, segons el contracte d'arrendament de 01/03/2024.

    Renda mensual del local .................................................   650,00 €
    IVA (21 %) ...............................................................   136,50 €
    Retenció IRPF (19 %) .....................................................  -123,50 €
                                                                               ----------
    TOTAL A PAGAR ............................................................   663,00 €

Domiciliació bancària el dia 5 del mes en curs. Fiança dipositada: 1.300,00 € (no es factura).
""", truth("Josep Vicent Garcia Fictici", LLOG, "LL-11/2026", "2026-11-01", [(21.0, 650.0, 136.5)], 663.00,
           "alquiler", irpf={"tipo": 19.0, "importe": 123.5}, layout="lloguer_taller_irpf19_valencia")))

DOCS.append(("transporte_mensual_envios", f"""TRANSPORTES URGENTES FICTICIOS DEL MEDITERRÁNEO, S.A.     CIF {TRANSP}
Ctra. Real de Madrid km 0 · 46470 Catarroja (Valencia) · atencion@turgficticios.example

FACTURA                Nº factura: 2611-004418          Fecha factura: 30/11/2026
Periodo facturado: 01/11/2026 - 30/11/2026              Código cliente: 77120
Cliente: {OWN_NAME} (Terrisseria Llopis) · NIF {OWN} · C/ dels Obradors 14, 46940 Manises

Fecha        Albarán       Destino              Bultos    Kg     Servicio      Importe
02/11/2026   4410028811    MADRID                  1     12,0    24H              9,85
04/11/2026   4410029374    BARCELONA               2     21,5    24H             14,20
06/11/2026   4410030102    ALICANTE                1      8,0    24H              9,85
09/11/2026   4410031866    PALMA                   2     18,0    48H ISLAS       22,40
12/11/2026   4410032519    ZARAGOZA                1     14,5    24H             11,30
17/11/2026   4410034007    MURCIA                  1      6,5    24H              9,85
20/11/2026   4410035240    BILBAO                  3     40,0    24H + SEGURO    31,60
26/11/2026   4410037318    SEVILLA                 2     19,0    24H             14,20

                                              Total portes                     123,25
                                              Recargo combustible 4,5 %          5,55
                                              Base imponible                   128,80
                                              IVA 21 %                          27,05
                                              Total factura                    155,85 €
Vencimiento: 15/12/2026 · Domiciliación ES00 **** **** **** **** 0000
""", truth("Transportes Urgentes Ficticios del Mediterráneo, S.A.", TRANSP, "2611-004418", "2026-11-30",
           [(21.0, 128.8, 27.05)], 155.85, "otros_gastos", layout="transporte_mensual_envios")))

DOCS.append(("esmalts_caixa_totals_dreta_venciments", f"""ESMALTS I PIGMENTS FICTICIS DE L'ANOIA, S.L.
Pol. Ind. Les Comes, c/ de la Ceràmica 00 · 08700 Igualada (Barcelona) · NIF {ESMALT}

FACTURA  Núm. EP/26/02219                                   Data  20/11/2026
Client: {OWN_NAME} (Terrisseria Llopis) — NIF {OWN}
        C/ dels Obradors 14, 46940 Manises (València)

Ref.     Descripció                               Quant.     Preu u.     Import
OX-CO    Òxid de cobalt, 1 kg                        1        62,40       62,40
OX-CU    Òxid de coure, 1 kg                         2        18,90       37,80
ES-BL    Esmalt blanc mat, 10 kg                     1        54,00       54,00
EN-03    Engalba vermella, 5 kg                      2        21,30       42,60

                                              +------------------------------+
                                              | Total línies          196,80 |
                                              | Ports                  12,00 |
                                              | Base imposable        208,80 |
                                              | IVA 21 %               43,85 |
                                              | TOTAL EUR             252,65 |
                                              +------------------------------+
Venciments:   20/12/2026  ......  126,33 €        20/01/2027  ......  126,32 €
""", truth("Esmalts i Pigments Ficticis de l'Anoia, S.L.", ESMALT, "EP/26/02219", "2026-11-20",
           [(21.0, 208.8, 43.85)], 252.65, "compras_mercaderias", layout="esmalts_caixa_totals_dreta_venciments")))

DOCS.append(("recordatorio_pago_transporte", f"""TRANSPORTES URGENTES FICTICIOS DEL MEDITERRÁNEO, S.A. · CIF {TRANSP}
Departamento de Cobros · cobros@turgficticios.example

Catarroja, 24 de noviembre de 2026

Sra. {OWN_NAME}
Terrisseria Llopis · NIF {OWN}
C/ dels Obradors 14, 46940 Manises

Asunto: RECORDATORIO DE PAGO — factura vencida

Estimada clienta:

Según nuestros registros, el recibo domiciliado de la siguiente factura ha sido devuelto por su entidad:

    Factura nº       Fecha factura    Vencimiento     Importe pendiente
    2610-003977      31/10/2026       15/11/2026      142,18 €

Le rogamos que realice el pago por transferencia antes del 05/12/2026 a la cuenta
ES00 0000 0000 0000 0000 0000, indicando el número de factura en el concepto.
Si ya ha efectuado el pago, por favor ignore este aviso. Este escrito no es una factura.

Atentamente,
Departamento de Cobros
""", no_factura("recordatorio_pago_transporte")))

DOCS.append(("justificante_transferencia_valencia", f"""CAIXA RURAL FICTÍCIA DE L'HORTA                       JUSTIFICANT D'OPERACIÓ
Oficina 0042 · Manises

TRANSFERÈNCIA SEPA EMESA

Data d'operació:        24/11/2026          Data valor:      24/11/2026
Referència operació:    2611240042000318771

Ordenant:               {OWN_NAME}
NIF ordenant:           {OWN}
Compte de càrrec:       ES00 0000 0000 0000 0000 0000

Beneficiari:            ARGILES I PASTES CERAMIQUES FICTICIES SL
Compte beneficiari:     ES00 0000 0000 0000 0000 0000
Entitat beneficiària:   BANC FICTICI DE CASTELLÓ

Concepte:               FRA A-2026/0912 03/11/2026

Import:                                         605,61 EUR
Comissions:                                       0,00 EUR
Total carregat:                                 605,61 EUR

Aquest document té caràcter merament informatiu i no substitueix la factura del beneficiari.
""", no_factura("justificante_transferencia_valencia")))


def _r2(x: float) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def check(lay: str, t: dict) -> None:
    """Arithmetic of the ground truth: cuota per row, sums, total = base + IVA + RE − IRPF + amounts outside base."""
    if not t["es_factura"]:
        return
    for row in t["desglose_iva"]:
        assert _r2(row["base"] * row["tipo"] / 100) == row["cuota"], (lay, row)
    irpf = (t["retencion_irpf"] or {}).get("importe", 0.0)
    if t["retencion_irpf"]:
        assert _r2(t["base_imponible"] * t["retencion_irpf"]["tipo"] / 100) == irpf, (lay, "irpf")
    tot = _r2(t["base_imponible"] + t["cuota_iva"] + t["recargo_equivalencia"] - irpf + FUERA_BASE.get(lay, 0.0))
    assert tot == t["total"], (lay, tot, t["total"])


def check_extra() -> None:
    """Printed numbers that are not in the truth schema but must be consistent on the page."""
    r2 = _r2
    assert r2(34.21 * 1.459) == 49.91 and r2(41.25 + 8.66) == 49.91
    assert r2(5.34 + 1.65) == 6.99 and r2(6.72 + 0.27) == 6.99 and r2(6 * 0.89) == 5.34 and r2(6 * 0.41) == 2.46
    assert r2(2.10 + 2.46 + 3.80) == 8.36 and r2(7.60 + 0.76) == 8.36
    assert r2(7.95 + 1.89 + 1.20) == 11.04 and r2(9.12 + 1.92) == 11.04 and r2(6.99 + 8.36 + 11.04) == 26.39
    assert r2(6.72 + 7.60 + 9.12) == 23.44 and r2(0.27 + 0.76 + 1.92) == 2.95
    assert r2(8.90 * 0.10) == 0.89 and r2(6.40 * 0.15) == 0.96 and r2(10 * 0.45) == 4.50
    assert r2(8.90 - 0.89 + 4.50 + 6.40 - 0.96 + 4.75) == 22.70 and r2(0.89 + 0.96) == 1.85
    assert r2(25 - 22.70) == 2.30 and r2(18.76 + 3.94) == 22.70
    assert r2(2 * 15.5 + 2.4 + 2 * 1.4) == 36.20 and r2(32.91 + 3.29) == 36.20
    assert r2(3 * 2.10 + 5.80 + 2 * 3.45) == 19.00 and r2(19 + 3.99) == 22.99 and r2(30 - 22.99) == 7.01
    assert r2(31.82 + 6.68) == 38.50
    assert r2(20 * 14.80 + 8 * 16.50 + 2 * 18.75 + 35) == 500.50 and r2(500.5 + 105.11) == 605.61
    assert r2(2 * 86 + 64.5 + 4 * 27.25 + 29) == 374.50
    assert r2(280 + 45 * 4 + 120) == 580.0 and r2(580 * 0.07) == 40.60
    assert r2(40 * 1.85) == 74.0 and r2(15 * 2.40) == 36.0
    assert r2(240 + 35) == 275.0 and r2(4 * 12) == 48.0 and r2(275 + 57.75 + 48 + 4.80) == 385.55
    assert r2(650 + 136.5 - 123.5) == 663.0
    ship = [9.85, 14.20, 9.85, 22.40, 11.30, 9.85, 31.60, 14.20]
    assert r2(sum(ship)) == 123.25 and r2(123.25 * 0.045) == 5.55 and r2(123.25 + 5.55) == 128.80
    assert r2(62.40 + 2 * 18.90 + 54 + 2 * 21.30) == 196.80 and r2(196.8 + 12) == 208.80
    assert r2(126.33 + 126.32) == 252.65


def main():
    check_extra()
    out = ROOT / "eval" / "ciego4" / "realistas19.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    n_tickets = 0
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            check(lay, t)
            rid = f"real19-{i:02d}-{lay}"
            w = max(len(x) for x in text.splitlines())
            es_ticket = t["tipo_documento"] == "factura_simplificada" or "ticket" in rid or w <= 52
            assert es_ticket == lay.startswith("ticket_"), (lay, w)  # scripts/make_tickets_foto.py picks exactly these
            n_tickets += es_ticket
            f.write(json.dumps({"id": rid, "text": text, "truth": t}, ensure_ascii=False) + "\n")
    assert len(DOCS) == 16 and n_tickets == 6
    print(f"{len(DOCS)} documentos ({n_tickets} tickets) → {out}  [KILN {KILN}]")


if __name__ == "__main__":
    main()
