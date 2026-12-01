#!/usr/bin/env python3
"""Eighteenth hand-written realistic set, written 26/11 as a BLIND final set (no extractor run on it before it was
committed). Theme: a delicatessen in Reus run by an autónoma under recargo de equivalencia (customer = a person
with a DNI, trade name 'Queviures La Rebotiga'). Five narrow till tickets with different layouts: a bakery with an
IVA table keyed by letters (A 4 % / B 10 %), a pharmacy with medicines 4 % + parapharmacy 21 % (IVA INCL., table
without letters), a bike-rental kiosk that prints only 'IVA 21% INCLÒS' (no base), a motorway service-area café
with a 2-digit-year date and terminal/operation numbers as distractors, and a DIY chain with a loyalty-club 5 %
discount line before the IVA summary. Seven invoices: an electrician autónomo (materials + labour sections, no
IRPF: an electrician is not a professional activity), a Catalan print shop with a 3 % prompt-payment discount
before IVA, a gestor administrativo's quarterly fee with IRPF 15 % and suplidos outside the base, an olive-oil
cooperative (F-CIF) selling to the shop with recargo de equivalencia on two rates (4 % + 0,5 / 10 % + 1,4), a
Portuguese canned-fish supplier invoice in Portuguese (intra-EU supply exempt, art. 14.º RITI; ATCUD code as a
distractor; ISO date), a two-page shop-fitting invoice with 'Suma y sigue' / 'Suma anterior', and a cleaning
company whose number and date sit in a boxed grid header. Negatives: a priced delivery note (albarà valorat) and
an order confirmation from an online packaging wholesaler.
All companies, people and tax ids are FAKE (valid checksums, random digits).
  .venv/bin/python scripts/make_realistas18.py → eval/ciego3/realistas18.jsonl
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


def pt_nif(first8: str) -> str:
    """Portuguese NIF: 8 digits + mod-11 check digit (weights 9..2; 10 or 11 → 0)."""
    s = sum(int(d) * (9 - i) for i, d in enumerate(first8))
    c = 11 - s % 11
    return first8 + str(0 if c >= 10 else c)


OWN = dni(39874215)
OWN_NAME = "Marta Soler Fictícia"
MIS = [OWN]

FORN = cif("B", "4381902")
FARMA = dni(39561248)
BICIS = cif("B", "4307715")
AREA = cif("A", "0861294")
BRICO = cif("A", "6243870")
ELECTR = dni(39720431)
IMPREMTA = cif("B", "4365018")
GESTOR = dni(39408627)
COOP = cif("F", "4300917")
PT = "PT" + pt_nif("51834076")
FRED = cif("B", "4392650")
NETEGES = cif("B", "4318274")
CAVES = cif("B", "4359103")
EMBAL = cif("B", "8664031")

assert PT == "PT518340767"


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=OWN_NAME, rnif=OWN, **k):
    t = _truth(emisor, enif, numero, fecha, desglose, total, categoria, receptor=receptor, rnif=rnif, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


DOCS = []
# amounts on the document but outside the IVA base and outside the desglose (suplidos), per layout
FUERA_BASE = {"gestor_trimestral_suplidos": 30.55}

DOCS.append(("ticket_forn_lletres_iva", f"""    FORN DE PA CAL ROS
  Forn de Pa Cal Ros Fictici SL
     C/ de Monterols 14
       43201 REUS
     NIF: {FORN}
 ----------------------------
 TIQUET: 3-0048213
 DATA: 13/11/2026  HORA: 08:14
 CAIXA 3   ATÈN: NÚRIA
 ----------------------------
 2 PA PAGÈS 1KG   2,90  5,80 A
 1 BARRA RÚSTICA        1,30 A
 1 COCA DE RECAPTE      6,50 B
 6 CROISSANT MANT 1,15  6,90 B
 ----------------------------
 TOTAL                 20,50
 EFECTIU               50,00
 CANVI                 29,50
 ----------------------------
 IVA   %    BASE   QUOTA
 A    4,00   6,83   0,27
 B   10,00  12,18   1,22
 ----------------------------
   IVA INCLÒS. GRÀCIES!
   FACTURA SIMPLIFICADA
""", truth("Forn de Pa Cal Ros Fictici SL", FORN, "3-0048213", "2026-11-13", [(4.0, 6.83, 0.27), (10.0, 12.18, 1.22)],
           20.5, "otros_gastos", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_forn_lletres_iva")))

DOCS.append(("ticket_farmacia_parafarmacia", f"""   FARMÀCIA FICTÍCIA PRIM
  Lda. Elena Prim Fictícia
   NIF {FARMA}
  Raval de Santa Anna 31
  43201 Reus  T.977 000 000
==============================
Fra. simplificada: F1/26/77120
Fecha: 18-11-2026     17:42
------------------------------
IBUPROFENO 400MG 30C    2,50
PARACETAMOL 1G 40C      2,97
CREMA SOLAR SPF50 50ML 16,95
GEL HIDROALC. 500ML     4,95
------------------------------
TOTAL (IVA INCL.)      27,37
TARJETA                27,37
------------------------------
%IVA    BASE    CUOTA   TOTAL
 4%     5,26     0,21    5,47
21%    18,10     3,80   21,90
------------------------------
Conserve este ticket.
""", truth("Elena Prim Fictícia", FARMA, "F1/26/77120", "2026-11-18", [(4.0, 5.26, 0.21), (21.0, 18.1, 3.8)], 27.37,
           "otros_gastos", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_farmacia_parafarmacia")))

DOCS.append(("ticket_lloguer_bicis_sense_base", f"""  *** BICIS DEL PASSEIG ***
  Lloguer de bicicletes
  Bicis Passeig Fictícies, S.L.
  CIF {BICIS}
  Passeig Marítim, quiosc 3
  43840 Salou
 ............................
 Factura simplificada
 Núm. BP-2026-1904
 07/11/2026        16:05
 ............................
 Bici urbana 4h  2x12,00 24,00
 Casc            2x 2,00  4,00
 Cadenat         1x 3,00  3,00
 ............................
 TOTAL EUR              31,00
   (IVA 21% INCLÒS:  5,38)
 Pagat amb targeta  **** 7731
 ............................
 Fiança retornada:      50,00
 Gràcies i bona ruta!
""", truth("Bicis Passeig Fictícies, S.L.", BICIS, "BP-2026-1904", "2026-11-07", [(21.0, 25.62, 5.38)], 31.0,
           "alquiler", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_lloguer_bicis_sense_base")))

DOCS.append(("ticket_area_servicio_autopista", f"""ÀREA DE SERVEI FICTÍCIA
     EL PENEDÈS SUD
Restauració Autopista Fictícia SA
  A-7 / AP-7 km 214  sentit sud
  CIF: {AREA}

TERM:04  OP:0127  TORN:2
FACT.SIMPL.: 0412-26-0093317
14/11/26  09:47

2 CAFE AMB LLET    1,90   3,80
1 ENTREPA PERNIL          6,50
1 CROISSANT               2,20
1 AIGUA 50CL              1,80

TOTAL                    14,30
VISA                     14,30

BASE IMPONIBLE           13,00
IVA 10%                   1,30
*** GRÀCIES PER LA VISITA ***
""", truth("Restauració Autopista Fictícia SA", AREA, "0412-26-0093317", "2026-11-14", [(10.0, 13.0, 1.3)], 14.3,
           "viajes_dietas", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_area_servicio_autopista")))

DOCS.append(("ticket_brico_club_descuento", f"""     BRICOFICTICI
  Bricofictici Bricolatge, S.A.
   Botiga 112 - REUS (C.C.)
    N.I.F.: {BRICO}
--------------------------------
FRA.SIMPLIFICADA 112/2026/038815
20.11.2026 12:31   CAIXA 05
--------------------------------
CINTA AÏLLANT NEGRA
   3 x 1,49              4,47 C
BOMBETA LED E27 9W
   4 x 3,99             15,96 C
REGLETA 5 ENDOLLS        12,95 C
SILICONA TRANSPARENT      5,49 C
--------------------------------
SUBTOTAL                 38,87
DTE. CLUB BRICO 5%       -1,94
TOTAL A PAGAR            36,93
TARGETA                  36,93
--------------------------------
C=21%  BASE 30,52  IVA 6,41
--------------------------------
CLUB BRICO nº 2009-114-5531
Punts acumulats avui:   36
Saldo de punts:        412
""", truth("Bricofictici Bricolatge, S.A.", BRICO, "112/2026/038815", "2026-11-20", [(21.0, 30.52, 6.41)], 36.93,
           "reparaciones_mantenimiento", receptor=None, rnif=None, tipo="factura_simplificada",
           layout="ticket_brico_club_descuento")))

DOCS.append(("electricista_materiales_mano_obra", f"""INSTAL·LACIONS ELÈCTRIQUES JORDI CASTELLS
Jordi Castells Fictici  -  Instalador autorizado nº 0000-T
NIF {ELECTR}   ·   C/ Sant Elies 8, baixos  ·  43205 Reus   ·   Tel. 600 000 000

FACTURA Nº:  2026-0141
FECHA:       05-11-2026
OBRA:        Reforma iluminación y cuadro eléctrico — Queviures La Rebotiga, C/ Major 22, Reus

CLIENTE:     {OWN_NAME} (Queviures La Rebotiga)
             NIF {OWN}
             C/ Major 22, 43201 Reus

MATERIALES                                     Cant.     Precio       Importe
  Cable H07V-K 2,5 mm² (m)                       50        0,62         31,00
  Interruptor diferencial 40A 30mA               1        38,50         38,50
  Magnetotérmico 16A                              3         7,20         21,60
  Panel LED 60x60 40W                             4        24,90         99,60
                                              Subtotal materiales       190,70
MANO DE OBRA
  Oficial 1ª (horas)                              6        32,00        192,00
  Ayudante (horas)                                6        22,00        132,00
  Desplazamiento                                  1        15,00         15,00
                                              Subtotal mano de obra     339,00

                                              BASE IMPONIBLE            529,70
                                              I.V.A. 21 %               111,24
                                              TOTAL FACTURA             640,94 €
Garantía de la instalación: 1 año.  Pago: transferencia a ES00 0000 0000 0000 0000 0000
""", truth("Jordi Castells Fictici", ELECTR, "2026-0141", "2026-11-05", [(21.0, 529.7, 111.24)], 640.94,
           "reparaciones_mantenimiento", layout="electricista_materiales_mano_obra")))

DOCS.append(("impremta_pronto_pago", f"""IMPREMTA DIGITAL FICTÍCIA DEL BAIX CAMP, S.L.
Pol. Ind. Agro-Reus, c/ Tecnologia 5 · 43206 Reus · NIF {IMPREMTA}
comandes@impremtaficticia.example

                                         FACTURA
                                         Núm.:   IMP-2026-00731
                                         Data:   10/11/2026
                                         Venciment: 10/12/2026

Facturar a:                              Enviar a:
{OWN_NAME}                     Queviures La Rebotiga
NIF {OWN}                               C/ Major 22
C/ Major 22, 43201 Reus                  43201 Reus

Ref.     Descripció                                    Unitats    Preu u.     Import
ET-50    Etiquetes adhesives 50x30 mm, 4 tintes          5.000      0,045      225,00
FL-A5    Flyers A5 couché 135 g, doble cara              2.000      0,055      110,00
BK-S     Bosses kraft amb nansa, impressió 1 tinta         500      0,380      190,00

                                     Suma imports                            525,00
                                     Dte. pronto pago 3 %                    -15,75
                                     Base imposable                          509,25
                                     IVA 21 %                                106,94
                                     TOTAL                                   616,19 EUR
Descompte per pagament anticipat aplicat: pagament dins dels 10 dies següents a la data de factura.
""", truth("Impremta Digital Fictícia del Baix Camp, S.L.", IMPREMTA, "IMP-2026-00731", "2026-11-10",
           [(21.0, 509.25, 106.94)], 616.19, "publicidad_marketing", layout="impremta_pronto_pago")))

DOCS.append(("gestor_trimestral_suplidos", f"""GESTORIA ROVIRA
Albert Rovira Fictici — Gestor Administratiu col·legiat nº 0000
NIF {GESTOR} · Pl. del Prim 4, 2n · 43201 Reus

Factura n.º  GR 26/0388
Fecha        7 nov. 2026
Periodo      3.er trimestre 2026 (julio - septiembre)

Cliente      {OWN_NAME}
             NIF {OWN} · C/ Major 22, 43201 Reus

HONORARIOS                                                        Importe
  Asesoría fiscal y contable, cuota trimestral (3 x 65,00)         195,00
  Presentación modelos 303 y 130 del 3T                             30,00
                                              Base imponible      225,00
                                              IVA 21%              47,25
                                              Retención IRPF 15%  -33,75
                                              Total honorarios    238,50
SUPLIDOS (pagados por cuenta del cliente, no sujetos a IVA)
  Burofax a proveedor                                               26,35
  Copias compulsadas                                                 4,20
                                              Total suplidos       30,55

                                              TOTAL A PAGAR       269,05
Se cargará en la cuenta del cliente el 15/11/2026.
""", truth("Albert Rovira Fictici", GESTOR, "GR 26/0388", "2026-11-07", [(21.0, 225.0, 47.25)], 269.05,
           "servicios_profesionales", irpf={"tipo": 15.0, "importe": 33.75}, layout="gestor_trimestral_suplidos")))

DOCS.append(("cooperativa_oli_recargo", f"""COOPERATIVA AGRÍCOLA FICTÍCIA DE CORNUDELLA, SCCL
Molí d'oli · DOP Siurana
Ctra. de Prades s/n · 43360 Cornudella de Montsant · CIF {COOP}

FACTURA                                          Data factura: 16/11/2026
Núm. factura: V26-01277                          Albarà: AV-26-03310
Client: {OWN_NAME}  —  Queviures La Rebotiga
        DNI/NIF {OWN}   ·   C/ Major 22, 43201 Reus
        Règim especial de recàrrec d'equivalència

Article                                  Quant.     Preu      Import   %IVA   %R.E.
Oli verge extra Arbequina garrafa 5 L      12      38,00      456,00    4     0,5
Oli verge extra Arbequina 500 ml           24       7,20      172,80    4     0,5
Olives arbequines pot 350 g                36       2,95      106,20   10     1,4

  %IVA    Base imposable    Quota IVA   %R.E.   Recàrrec
    4          628,80          25,15     0,5        3,14
   10          106,20          10,62     1,4        1,49

  Total base 735,00   Total IVA 35,77   Total recàrrec 4,63
                                              TOTAL FACTURA      775,40 €
Pagament: rebut a 30 dies.
""", truth("Cooperativa Agrícola Fictícia de Cornudella, SCCL", COOP, "V26-01277", "2026-11-16",
           [(4.0, 628.8, 25.15), (10.0, 106.2, 10.62)], 775.4, "compras_mercaderias", re_=4.63,
           layout="cooperativa_oli_recargo")))

DOCS.append(("conservas_portugal_intracom", f"""CONSERVAS FICTÍCIAS DO NORTE, LDA.
Rua do Porto de Leixões 77, 4450-000 Matosinhos, Portugal
NIF / VAT: {PT}   ·   Capital social 50.000,00 €

FATURA  FT 2026/1452                                  ORIGINAL
Data: 2026-11-09                 Vencimento: 2026-12-09
ATCUD: JFX7K2M9-1452

Cliente / Customer:
{OWN_NAME} (Queviures La Rebotiga)
C/ Major 22, 43201 Reus, Espanha
NIF: ES{OWN}

Descrição                                     Qtd.    Preço unit.    Valor
Sardinhas em azeite 120 g                       48        3,10       148,80
Filetes de cavala em azeite 125 g               24        4,25       102,00
Transporte                                       1       18,00        18,00

                                       Total ilíquido               268,80
                                       IVA 0%                         0,00
                                       Total documento (EUR)        268,80
Isento — artigo 14.º do RITI (transmissão intracomunitária de bens).
Autoliquidação pelo adquirente / Inversión del sujeto pasivo.
Processado por programa certificado n.º 0000/AT
""", truth("Conservas Fictícias do Norte, Lda.", PT, "FT 2026/1452", "2026-11-09", [(0.0, 268.8, 0.0)], 268.8,
           "compras_mercaderias", layout="conservas_portugal_intracom")))

DOCS.append(("dos_paginas_suma_sigue", f"""FRED I EQUIPAMENT COMERCIAL FICTICI, S.L.
Av. de Falset 120 · 43206 Reus · CIF {FRED} · Tel. 977 000 000

FACTURA Nº  FE-26/0219                                        Fecha: 19/11/2026
Cliente: {OWN_NAME} — Queviures La Rebotiga        NIF: {OWN}
Dirección: C/ Major 22, 43201 Reus
Pedido: PC-2026-071

Código     Descripción                                  Cant.   Precio      Importe
VR-125     Vitrina refrigerada mural 1,25 m                1    2.180,00    2.180,00
KI-01      Kit de instalación (desagüe y soportes)         1      145,00      145,00
MN-150     Mostrador neutro inox 1,50 m                    1      640,00      640,00
BC-15      Balanza comercial homologada 15 kg              1      395,00      395,00
                                                         Suma y sigue ...   3.360,00
-------------------------------------------------------------------------- Página 1/2

FRED I EQUIPAMENT COMERCIAL FICTICI, S.L.               FACTURA Nº FE-26/0219 (cont.)
                                                                           Página 2/2
Código     Descripción                                  Cant.   Precio      Importe
                                                         Suma anterior      3.360,00
MO-TEC     Montaje, 2 técnicos (horas)                    10       38,00      380,00
GR-290     Carga de gas refrigerante R-290                 1       42,00       42,00
TR-01      Transporte y retirada de embalajes              1       60,00       60,00

                                         Base imponible                    3.842,00
                                         IVA 21%                             806,82
                                         TOTAL FACTURA                     4.648,82 €
Forma de pago: 50 % transferencia a la entrega, 50 % a 30 días.
""", truth("Fred i Equipament Comercial Fictici, S.L.", FRED, "FE-26/0219", "2026-11-19", [(21.0, 3842.0, 806.82)],
           4648.82, "otros_gastos", layout="dos_paginas_suma_sigue")))

DOCS.append(("neteja_cabecera_rejilla", f"""NETEGES FICTÍCIES DEL CAMP, S.L.
Servicios de limpieza para comercios y oficinas
C/ Josep Sardà 3, 43204 Reus  ·  CIF {NETEGES}

+-----------------+---------------+------------------+-------------+
| FACTURA Nº      | FECHA         | CÓDIGO CLIENTE   | PÁGINA      |
+-----------------+---------------+------------------+-------------+
| NC-2026/0388    | 21.11.2026    | 00217            | 1 / 1       |
+-----------------+---------------+------------------+-------------+

Cliente:  {OWN_NAME}  (Queviures La Rebotiga)
          NIF {OWN}  ·  C/ Major 22, 43201 Reus

+---------------------------------------------------+------+--------+---------+
| Concepto                                          | Uds. | Precio | Importe |
+---------------------------------------------------+------+--------+---------+
| Limpieza integral del local, noviembre (semanal)  |   4  |  45,00 |  180,00 |
| Limpieza de escaparate exterior                   |   2  |  30,00 |   60,00 |
| Productos y consumibles                           |   1  |  12,50 |   12,50 |
+---------------------------------------------------+------+--------+---------+
|                                        BASE IMPONIBLE         |    252,50 |
|                                        IVA 21%                |     53,03 |
|                                        TOTAL                  |    305,53 |
+---------------------------------------------------------------+-----------+
Pago por domiciliación bancaria al vencimiento (05/12/2026).
""", truth("Neteges Fictícies del Camp, S.L.", NETEGES, "NC-2026/0388", "2026-11-21", [(21.0, 252.5, 53.03)], 305.53,
           "otros_gastos", layout="neteja_cabecera_rejilla")))

DOCS.append(("albara_valorat_caves", f"""CAVES I VINS FICTICIS DEL PRIORAT, S.L.
Distribució de vins i caves · C/ Raval de Robuster 40 · 43204 Reus · NIF {CAVES}

ALBARÀ DE LLIURAMENT  (VALORAT)
Núm. albarà: ALB-26-05521                       Data lliurament: 17/11/2026
Client: {OWN_NAME} — Queviures La Rebotiga · NIF {OWN}
Repartidor: ruta 3 · Matrícula 0000-XXX

Codi     Article                                 Caixes   Ampolles   Preu      Import
PR-14    Negre DOQ Priorat criança 2022            2        12       11,40     136,80
MS-07    Blanc DO Montsant 2025                    1         6        6,90      41,40
CV-03    Cava brut nature reserva                  2        12        8,25      99,00

                                         Import brut                          277,20
                                         IVA 21 %                              58,21
                                         Recàrrec equiv. 5,2 %                 14,41
                                         Total albarà                         349,82
Mercaderia rebuda en bon estat (signatura): ____________
Aquest albarà no és factura. Es facturarà a final de mes amb la resta d'albarans.
""", no_factura("albara_valorat_caves")))

DOCS.append(("confirmacion_pedido_embalajes", f"""De: pedidos@embalajesficticios.example
Para: larebotiga@correo.example
Asunto: Confirmación de su pedido nº 7700418-ES

Hola Marta,

Gracias por su compra en Embalajes Ficticios Online, S.L. (CIF {EMBAL}).
Hemos recibido su pedido y lo estamos preparando.

Pedido nº:        7700418-ES
Fecha del pedido: 22/11/2026
Envío previsto:   25/11/2026 (agencia, 24/48 h)

Producto                                      Cant.    Precio      Total
Caja cartón regalo 3 botellas                   50      1,35       67,50
Papel de seda kraft 50x75 (pack 480)             1     29,90       29,90
Cinta adhesiva impresa "Fràgil" 66 m            12      1,85       22,20

Subtotal                                                          119,60
Gastos de envío                                                     0,00
IVA (21%)                                                          25,12
Total pedido                                                      144,72 EUR

Forma de pago: tarjeta (cargo al enviar el pedido).
La factura se emitirá y se enviará a este correo en el momento del envío.
Esto no es una factura.
""", no_factura("confirmacion_pedido_embalajes")))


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
    r2 = lambda x: _r2(x)  # noqa: E731
    assert r2(2 * 2.90 + 1.30) == 7.10 and r2(6.83 + 0.27) == 7.10 and r2(6.50 + 6 * 1.15) == 13.40
    assert r2(12.18 + 1.22) == 13.40 and r2(7.10 + 13.40) == 20.50
    assert r2(2.50 + 2.97) == 5.47 and r2(16.95 + 4.95) == 21.90 and r2(5.47 + 21.90) == 27.37
    assert r2(25.62 + 5.38) == 31.00 and r2(31 / 1.21) == 25.62
    assert r2(3.80 + 6.50 + 2.20 + 1.80) == 14.30
    assert r2(4.47 + 15.96 + 12.95 + 5.49) == 38.87 and r2(38.87 * 0.05) == 1.94 and r2(38.87 - 1.94) == 36.93
    assert r2(30.52 + 6.41) == 36.93
    assert r2(31 + 38.5 + 21.6 + 99.6) == 190.70 and r2(192 + 132 + 15) == 339.0 and r2(190.7 + 339) == 529.70
    assert r2(225 + 110 + 190) == 525.0 and r2(525 * 0.03) == 15.75 and r2(525 - 15.75) == 509.25
    assert r2(225 + 47.25 - 33.75) == 238.50 and r2(26.35 + 4.20) == 30.55 and r2(238.5 + 30.55) == 269.05
    assert r2(456 + 172.8) == 628.80 and r2(628.8 * 0.005) == 3.14 and r2(106.2 * 0.014) == 1.49
    assert r2(3.14 + 1.49) == 4.63 and r2(25.15 + 10.62) == 35.77
    assert r2(148.8 + 102 + 18) == 268.80
    assert r2(2180 + 145 + 640 + 395) == 3360.0 and r2(3360 + 380 + 42 + 60) == 3842.0
    assert r2(180 + 60 + 12.5) == 252.50
    assert r2(136.8 + 41.4 + 99) == 277.20 and r2(277.2 * 0.21) == 58.21 and r2(277.2 * 0.052) == 14.41
    assert r2(277.2 + 58.21 + 14.41) == 349.82
    assert r2(67.5 + 29.9 + 22.2) == 119.60 and r2(119.6 * 0.21) == 25.12 and r2(119.6 + 25.12) == 144.72


def main():
    check_extra()
    out = ROOT / "eval" / "ciego3" / "realistas18.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            check(lay, t)
            f.write(json.dumps({"id": f"real18-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
