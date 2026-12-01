#!/usr/bin/env python3
"""Fourteenth hand-written realistic set, written 26/11 as a BLIND final set (no extractor run on it before it was
committed). Theme: hospitality suppliers of a small bar with a grocery corner run by an autónoma registered in
recargo de equivalencia (so goods suppliers add R.E.): fruit and vegetable wholesaler with 4 % + 10 % and R.E.,
drinks distributor with R.E. per rate, linen laundry service, a cash-and-carry till ticket (narrow, IVA codes
A/B/C, prices with IVA), a Catalan coffee-roaster invoice (R.E. only on the coffee, not on the machine rental),
a credit note from the drinks distributor (broken case), an invoice she ISSUES for a company lunch, and a fire
extinguisher service; negatives: a delivery note without prices marked "no es factura" and a purchase order.
All companies, people and tax ids are FAKE (valid checksums, random digits).
  .venv/bin/python scripts/make_realistas14.py → eval/ciego/realistas14.jsonl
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

YO = dni(39187452)
YO_NAME = "Anna Roca Ficticia"
MIS = [YO]

FRUITES = cif("B", "1774208")
BEGUDES = cif("A", "1749963")
BUGADA = cif("B", "1758134")
CASH = cif("A", "0872391")
CAFE = cif("B", "1769540")
VINS = cif("B", "1715827")
EXTINT = cif("B", "1730876")


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=YO_NAME, rnif=YO, **k):
    t = _truth(emisor, enif, numero, fecha, desglose, total, categoria, receptor=receptor, rnif=rnif, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


DOCS = []

DOCS.append(("fruteria_mayorista_re", f"""FRUITES I VERDURES DEL FLUVIÀ FICTÍCIES, S.L.
Mercat de Majoristes, nau 14 - 17600 Figueres
NIF: {FRUITES}    Tel. 972 000 000

Cliente: 0318  BAR-BOTIGA CA L'ANNA
         {YO_NAME.upper()}  NIF {YO}
         Pl. de l'Església 2, 17490 Llançà
         Régimen: recargo de equivalencia

FACTURA        Serie A   Nº 26/08841        Fecha 13-11-2026

Artículo                         Kg/Ud   Precio  %IVA   Importe
Tomate pera                      15,00     1,80     4     27,00
Lechuga romana                   24,00     0,65     4     15,60
Patata agria saco                25,00     0,90     4     22,50
Jamón serrano loncheado           2,00    18,50    10     37,00
Aceituna manzanilla bote 2 kg     2,00     3,20    10      6,40

 Base       %IVA   IVA     %RE    RE
  65,10     4,00   2,60    0,50   0,33
  43,40    10,00   4,34    1,40   0,61

                                     TOTAL FACTURA     116,38 EUR
Vencimiento: 13-12-2026 (recibo domiciliado)
""", truth("Fruites i Verdures del Fluvià Fictícies, S.L.", FRUITES, "26/08841", "2026-11-13",
           [(4.0, 65.1, 2.6), (10.0, 43.4, 4.34)], 116.38, "compras_mercaderias", re_=0.94,
           layout="fruteria_mayorista_re")))

DOCS.append(("distribuidor_bebidas_re", f"""BEGUDES I DISTRIBUCIONS COSTA BRAVA FICTÍCIES, S.A.
C.I.F. {BEGUDES}  -  Pol. Ind. Vilamalla, parc. 8 - 17469 Vilamalla
Inscrita en el R.M. de Girona, tomo 0000, folio 00, hoja GI-00000

DATOS DEL CLIENTE                     DATOS DE LA FACTURA
Anna Roca Ficticia                    Factura núm.:  BD-2026-031177
(Bar-Botiga Ca l'Anna)                Fecha factura: 16/11/2026
NIF: {YO}                       Ruta: 07 - Repartidor: Xavi
Pl. de l'Església 2, Llançà           Forma de pago: Contado

Ref.    Descripción                         Uds.   P.Unit.  %IVA  %RE    Neto
CB30    Cerveza rubia barril 30 L             2    58,00    21   5,20  116,00
VE06    Vino DO Empordà negre caja 6 bot.     3    33,00    21   5,20   99,00
RC24    Refresco cola lata 33 cl caja 24      2    15,60    21   5,20   31,20
AM15    Agua mineral 1,5 L pack 6            10     2,10    10   1,40   21,00

Desglose          Base     Cuota IVA    Cuota RE
IVA 21%         246,20         51,70       12,80
IVA 10%          21,00          2,10        0,29
Totales         267,20         53,80       13,09

                                   TOTAL A PAGAR:   334,09 €
Los envases retornables viajan en depósito y no se facturan.
""", truth("Begudes i Distribucions Costa Brava Fictícies, S.A.", BEGUDES, "BD-2026-031177", "2026-11-16",
           [(21.0, 246.2, 51.7), (10.0, 21.0, 2.1)], 334.09, "compras_mercaderias", re_=13.09,
           layout="distribuidor_bebidas_re")))

DOCS.append(("bugaderia_servicio", f"""BUGADERIA INDUSTRIAL DE L'EMPORDÀ FICTÍCIA, S.L.
NIF {BUGADA}
Servei de rentat i lloguer de tèxtil per a hostaleria

Factura: BUG/26/1450
Fecha:   31.10.2026
Periodo: octubre 2026 (4 recogidas)

Facturar a:
Anna Roca Ficticia - NIF {YO}
Bar-Botiga Ca l'Anna, Pl. de l'Església 2, 17490 Llançà

Servicio                           Unidades   Precio    Importe
Lavado y planchado mantel 140x140     120     0,85      102,00
Lavado servilleta tela                400     0,18       72,00
Lavado uniforme cocina (chaqueta       30     1,90       57,00
  + pantalón)
                                 Base imponible:       231,00 €
                                 IVA 21%:               48,51 €
                                 Total factura:        279,51 €
""", truth("Bugaderia Industrial de l'Empordà Fictícia, S.L.", BUGADA, "BUG/26/1450", "2026-10-31",
           [(21.0, 231.0, 48.51)], 279.51, "otros_gastos", layout="bugaderia_servicio")))

DOCS.append(("ticket_cash_carry", f"""  MAKRO-FICTICI CASH & CARRY, S.A.
  NIF {CASH}
  Ctra. de Roses km 3 - 17600 Figueres
  FACTURA SIMPLIFICADA 0412-026-118734
  14/11/2026 10:42  CAJA 04  OP 117
  TARJETA CLIENTE 00418831
----------------------------------------
SERVILLETA PAPEL 40X40 1200U  A   18,15
LEJIA 5L
   2 x 2,90                   A    5,80
ACEITE GIRASOL 5L
   2 x 9,95                   B   19,90
LECHE ENTERA 6X1L             C    6,54
HUEVOS L 30 UD                C    6,20
----------------------------------------
TOTAL                    56,59 EUR
ARTICULOS: 7
TARJETA DEBITO           56,59
----------------------------------------
     %IVA     BASE     CUOTA     TOTAL
A   21,00    19,79      4,16     23,95
B   10,00    18,09      1,81     19,90
C    4,00    12,25      0,49     12,74
----------------------------------------
  PRECIOS CON IVA INCLUIDO
  GRACIAS POR SU COMPRA
""", truth("Makro-Fictici Cash & Carry, S.A.", CASH, "0412-026-118734", "2026-11-14",
           [(21.0, 19.79, 4.16), (10.0, 18.09, 1.81), (4.0, 12.25, 0.49)], 56.59, "compras_mercaderias",
           receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_cash_carry")))

DOCS.append(("catala_torrefactora", f"""CAFÈS TORRATS DE L'ALBERA FICTICIS, S.L.
Carrer del Molí 9 · 17700 La Jonquera · NIF {CAFE}

FACTURA                               Núm.: CT 2026/0977
                                      Data: 18/11/2026
Client: Anna Roca Ficticia (Bar-Botiga Ca l'Anna)
NIF:    {YO}
Adreça: Pl. de l'Església 2, 17490 Llançà

Concepte                                  Quant.   Preu   Import
Cafè en gra barreja 70/30 (bossa 1 kg)      12    16,50   198,00
Sucre en sobres (caixa 1.000 u.)             2    11,00    22,00
Lloguer màquina espresso 2 grups - nov.      1    45,00    45,00

                   Base imposable  IVA      Quota IVA  R.E.    Quota R.E.
                         220,00    10 %       22,00    1,4 %        3,08
                          45,00    21 %        9,45      -             -
                                              Total factura:   299,53 €
Pagament: rebut domiciliat a 30 dies.
""", truth("Cafès Torrats de l'Albera Ficticis, S.L.", CAFE, "CT 2026/0977", "2026-11-18",
           [(10.0, 220.0, 22.0), (21.0, 45.0, 9.45)], 299.53, "compras_mercaderias", re_=3.08,
           layout="catala_torrefactora")))

DOCS.append(("abono_bebidas", f"""BEGUDES I DISTRIBUCIONS COSTA BRAVA FICTÍCIES, S.A.
C.I.F. {BEGUDES}  -  Pol. Ind. Vilamalla, parc. 8 - 17469 Vilamalla

                 ** FACTURA DE ABONO (RECTIFICATIVA) **
Nº abono:      AB-2026-000412
Fecha:         20/11/2026
Factura que rectifica: BD-2026-031177 de 16/11/2026
Motivo: 1 caja de vino recibida con botellas rotas

Cliente: Anna Roca Ficticia — NIF {YO}

VE06  Vino DO Empordà negre caja 6 bot.   -1   33,00   -33,00

Base imponible 21%                             -33,00
Cuota IVA 21%                                   -6,93
Recargo equivalencia 5,2%                       -1,72
IMPORTE ABONO                                  -41,65 €
Se descontará en su próxima factura.
""", truth("Begudes i Distribucions Costa Brava Fictícies, S.A.", BEGUDES, "AB-2026-000412", "2026-11-20",
           [(21.0, -33.0, -6.93)], -41.65, "compras_mercaderias", tipo="rectificativa", re_=-1.72,
           layout="abono_bebidas")))

DOCS.append(("emitida_dinar_empresa", f"""BAR-BOTIGA CA L'ANNA
Anna Roca Ficticia · NIF {YO}
Pl. de l'Església 2 · 17490 Llançà · 972 000 001

Factura n.º 2026-0042
Llançà, 21/11/2026

Cliente
Vins i Caves Fictícies del Montgrí, S.L.
CIF {VINS}
Av. de Grècia 31, 17258 L'Estartit

Descripción                                         Importe
Comida de empresa 20/11/2026 - menú cerrado
  25 cubiertos x 32,00 €                             800,00

Base imponible                                      800,00
IVA 10%                                              80,00
Total                                               880,00 €
Pago por transferencia en 15 días.
""", truth(YO_NAME, YO, "2026-0042", "2026-11-21", [(10.0, 800.0, 80.0)], 880.0, "ingreso",
           receptor="Vins i Caves Fictícies del Montgrí, S.L.", rnif=VINS, direccion="ingreso",
           layout="emitida_dinar_empresa")))

DOCS.append(("extintores_revision", f"""TOTAL       118,46 EUR       Vto. 05/12/2026
---------------------------------------------------------------
PROTECCIÓ CONTRA INCENDIS GIRONA FICTÍCIA, S.L.   NIF {EXTINT}
Empresa mantenedora autorizada nº 0000-MI

FACTURA  F26-02214    fecha 05/11/2026
Titular: Anna Roca Ficticia   NIF {YO}
Instalación: Bar-Botiga Ca l'Anna, Pl. de l'Església 2, Llançà

Revisión anual extintor polvo ABC 6 kg   4 ud x 12,50     50,00
Retimbrado extintor CO2 5 kg             1 ud x 28,40     28,40
Sustitución carga polvo ABC 6 kg         1 ud x 19,50     19,50
                                         ------------------------
                                         Suma            97,90
                                         I.V.A. 21 %     20,56
                                         TOTAL          118,46
""", truth("Protecció contra Incendis Girona Fictícia, S.L.", EXTINT, "F26-02214", "2026-11-05",
           [(21.0, 97.9, 20.56)], 118.46, "reparaciones_mantenimiento", layout="extintores_revision")))

DOCS.append(("albaran_sin_precios", f"""BEGUDES I DISTRIBUCIONS COSTA BRAVA FICTÍCIES, S.A.
C.I.F. {BEGUDES}

ALBARÁN DE ENTREGA  Nº  ALB-26-118204       Fecha: 23/11/2026
Cliente: Bar-Botiga Ca l'Anna (Anna Roca Ficticia) NIF {YO}

Ref.   Descripción                            Uds.
CB30   Cerveza rubia barril 30 L                2
RC24   Refresco cola lata 33 cl caja 24         3
AM15   Agua mineral 1,5 L pack 6                8
       Barriles vacíos recogidos                2

Recibí conforme: ______________
ESTE DOCUMENTO NO ES UNA FACTURA. La mercancía se facturará a fin de semana.
""", no_factura("albaran_sin_precios")))

DOCS.append(("pedido_fruteria", f"""De: Bar-Botiga Ca l'Anna <calanna@example.com>
Para: comandes@fruitesfluvia.example
Asunto: COMANDA / PEDIDO para el viernes 27/11

Bon dia,
Os paso el pedido para el viernes, como siempre antes de las 9 h:

  Tomate pera ............ 15 kg   (aprox. 1,80 €/kg)
  Lechuga romana ......... 24 u
  Patata agria ........... 1 saco 25 kg
  Limones ................  5 kg
  Jamón serrano lonchas ..  2 kg   (18,50 €/kg)

Total aprox. 120 €. Factura a nombre de Anna Roca Ficticia, NIF {YO}, como siempre.
Gràcies!
Anna
""", no_factura("pedido_fruteria")))


def main():
    out = ROOT / "eval" / "ciego" / "realistas14.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            f.write(json.dumps({"id": f"real14-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
