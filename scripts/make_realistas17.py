#!/usr/bin/env python3
"""Seventeenth hand-written realistic set, written 26/11 as a BLIND final set (no extractor run on it before it was
committed). Theme: a small outdoor-tourism company (an S.L. in the Garrotxa: a rural house, horse routes and a boat
on the coast): a marina mooring invoice with electricity and water (dotted date, Catalan labels), a driving-school
course for an employee with the DGT exam fee as a suplido outside the base and the student's DNI as a distractor,
a sworn translator (DNI) with IRPF 15 % and a '26-oct-2026' date, a rural-house stay it ISSUES in Catalan (10 % IVA
+ tourist tax not subject, a deposit already received), an Irish channel-manager SaaS invoice in English with
reverse charge and US-style dates, an occupational-health service with an exempt medical line and a taxed technical
line, a narrow photocopy-shop ticket, a narrow Basque hardware ticket with bilingual labels and a TicketBAI code
(which embeds the NIF and a date), a vet invoice whose totals block is a 2-rate table (21 % + 10 %), and a
pre-printed invoice book filled in by hand (Roman-numeral month, apostrophe decimals); negatives: a Catalan quote
(pressupost) and a SEPA direct-debit notice for the mooring invoice.
All companies, people and tax ids are FAKE (valid checksums, random digits).
  .venv/bin/python scripts/make_realistas17.py → eval/ciego2/realistas17.jsonl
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

OWN = cif("B", "1739265")
OWN_NAME = "Turisme Actiu Garrotxa Fictici, S.L."
MIS = [OWN]

PORT = cif("A", "1708346")
AUTOESC = cif("B", "1726934")
ALUMNE = dni(40632819)
TRAD = dni(41286307)
CLIENT_CR = cif("B", "0874126")
IRL = "IE7341982I"
PREV = cif("B", "1762097")
COPIS = cif("B", "1795402")
TBAI = cif("B", "2081537")
VET = cif("B", "1714693")
LLENYA = dni(40957164)
FUSTER = cif("B", "1748350")


def truth(emisor, enif, numero, fecha, desglose, total, categoria, *, receptor=OWN_NAME, rnif=OWN, **k):
    t = _truth(emisor, enif, numero, fecha, desglose, total, categoria, receptor=receptor, rnif=rnif, **k)
    t["_meta"]["mis_nifs"] = MIS
    return t


def no_factura(layout):
    return {"es_factura": False, "tipo_documento": "no_factura", "_meta": {"layout": layout, "mis_nifs": MIS}}


DOCS = []
# amounts on the document but outside the IVA base and outside the desglose (suplidos), per layout
FUERA_BASE = {"autoescuela_tasa_dgt": 94.05}

DOCS.append(("amarre_puerto_deportivo", f"""PORT ESPORTIU FICTICI DE L'ESCALA, S.A.
Moll de Ponent s/n · 17130 L'Escala (Girona) · NIF {PORT}
Tel. 972 000 000 · capitania@portficticiescala.example

                                                        FACTURA
Núm. factura:  PE/26/1187                Data factura:  02.11.2026
Núm. client:   C-00412                   Venciment:     02.11.2026 (rebut domiciliat)

Client:  {OWN_NAME}
         NIF {OWN}
         Ctra. de Santa Pau km 4, 17800 Olot
Embarcació: "Fluvià II"  ·  Matrícula 7ª-GI-0-00-26  ·  Eslora 8,00 m

Concepte                                         Quantitat    Preu       Import
Amarratge plaça E-14, novembre 2026                 1 mes     285,00      285,00
Consum elèctric pantalà (lectura 1.204 → 1.250)    46 kWh       0,32       14,72
Consum d'aigua                                      3 m3        2,15        6,45

                                          Base imposable                  306,17
                                          IVA 21%                          64,30
                                          TOTAL FACTURA (EUR)             370,47
Inscrit al Registre Mercantil de Girona, tom 0000, foli 00, full GI-00000.
""", truth("Port Esportiu Fictici de l'Escala, S.A.", PORT, "PE/26/1187", "2026-11-02", [(21.0, 306.17, 64.3)], 370.47,
           "alquiler", layout="amarre_puerto_deportivo")))

DOCS.append(("autoescuela_tasa_dgt", f"""AUTOESCOLA FICTÍCIA DEL FLUVIÀ, S.L.          C/ Mulleras 22 · 17800 Olot
CIF {AUTOESC}                               Centre reconegut DGT nº GI-0000

FACTURA                     Nº AE-2026/0934                 Fecha: 18/11/2026

Cliente:   {OWN_NAME}
           CIF {OWN} · Ctra. de Santa Pau km 4, 17800 Olot
Alumno:    Jordi Vila Fictici  ·  DNI {ALUMNE}
Curso:     Permiso de conducción clase C (camión) — formación para la empresa

Concepto                                             Uds.    Precio      Importe
Matrícula y material didáctico                          1    120,00       120,00
Clases prácticas de circulación (45 min)               10     48,00       480,00
Presentación y acompañamiento a examen práctico         1     60,00        60,00

Base imponible                                                            660,00
IVA 21%                                                                   138,60
Suplidos (no sujetos a IVA):
  Tasa DGT permiso clase C — abonada por cuenta del cliente                94,05
TOTAL A PAGAR                                                             892,65
Pago: transferencia a ES00 0000 0000 0000 0000 0000
""", truth("Autoescola Fictícia del Fluvià, S.L.", AUTOESC, "AE-2026/0934", "2026-11-18", [(21.0, 660.0, 138.6)], 892.65,
           "formacion", layout="autoescuela_tasa_dgt")))

DOCS.append(("traductora_jurada_irpf", f"""Laura Méndez Ficticia
Traductora-Intérprete Jurada de inglés y francés (MAEC nº 0000)
NIF: {TRAD}  |  Passeig de Blay 9, 3º 2ª, 17800 Olot  |  laura.mendez@correo.example

Factura n.º LM-2026/047
Fecha de factura: 26-oct-2026
Fecha de entrega: 24-oct-2026

Datos del cliente
  {OWN_NAME}
  NIF {OWN}
  Ctra. de Santa Pau km 4, 17800 Olot

Descripción                                                  Cantidad   Tarifa    Importe
Traducción EN/FR de la web (rutas, casa rural, reservas)   4.850 pal.    0,08 €   388,00 €
Traducción jurada de póliza de seguro y licencia náutica    3 págs.    35,00 €   105,00 €

                                                   Base imponible             493,00 €
                                                   IVA (21 %)                 103,53 €
                                                   Retención IRPF (15 %)     - 73,95 €
                                                   Total factura              522,58 €
Forma de pago: transferencia bancaria a 15 días.
""", truth("Laura Méndez Ficticia", TRAD, "LM-2026/047", "2026-10-26", [(21.0, 493.0, 103.53)], 522.58,
           "servicios_profesionales", irpf={"tipo": 15.0, "importe": 73.95}, layout="traductora_jurada_irpf")))

DOCS.append(("casa_rural_emitida_tasa", f"""MAS FICTICI · CASA DE TURISME RURAL
{OWN_NAME}  ·  NIF {OWN}
Ctra. de Santa Pau km 4 · 17800 Olot (Girona) · Registre de Turisme PG-000000

FACTURA núm. MF-2026-0215                         Data: 23 de novembre de 2026

Client: Consultoria Bages Fictícia, S.L.
        NIF {CLIENT_CR}
        C/ Guimerà 31, 08241 Manresa
Estada: del 20/11/2026 al 23/11/2026 · 8 persones · 3 nits

Concepte                                              Quantitat     Preu      Import
Lloguer íntegre de la casa (allotjament)                3 nits     240,00     720,00
Esmorzar (8 persones x 2 dies)                         16 serv.      9,00     144,00
                                          Base imposable (IVA 10%)            864,00
                                          IVA 10%                              86,40
Impost sobre les estades en establiments turístics
(8 persones x 3 nits x 0,60 €; no subjecte a IVA)                              14,40
                                          TOTAL FACTURA                       964,80
                                          Paga i senyal rebuda el 02/10/2026  -200,00
                                          PENDENT DE PAGAMENT                 764,80
""", truth(OWN_NAME, OWN, "MF-2026-0215", "2026-11-23", [(10.0, 864.0, 86.4), (0.0, 14.4, 0.0)], 964.8, "ingreso",
           receptor="Consultoria Bages Fictícia, S.L.", rnif=CLIENT_CR, direccion="ingreso",
           layout="casa_rural_emitida_tasa")))

DOCS.append(("saas_irlanda_reverse_charge", f"""                                                            INVOICE
Fictional Channel Systems Ireland Ltd
Unit 4, Grand Canal Quay, Dublin 2, D02 X000, Ireland
VAT Reg. No. {IRL}

Invoice No.        INV-2026-118842
Date of issue      November 3, 2026
Due date           November 3, 2026
Account            ACC-77120

Bill to
{OWN_NAME}
Ctra. de Santa Pau km 4, 17800 Olot, Girona, Spain
VAT ID: ES{OWN}

Description                                        Qty     Unit price      Amount
Channel Manager - Growth plan                       1        €79.00        €79.00
  Nov 3, 2026 - Dec 2, 2026
Additional property (Mas Fictici)                   1        €15.00        €15.00

                                                   Subtotal               €94.00
                                                   VAT 0% (reverse charge) €0.00
                                                   Total                  €94.00
                                                   Amount paid           -€94.00
                                                   Amount due              €0.00
VAT reverse charge applies - Article 196 of Council Directive 2006/112/EC.
Paid by Visa ending 4410 on November 3, 2026.
""", truth("Fictional Channel Systems Ireland Ltd", IRL, "INV-2026-118842", "2026-11-03", [(0.0, 94.0, 0.0)], 94.0,
           "software_suscripciones", layout="saas_irlanda_reverse_charge")))

DOCS.append(("prevencion_exenta_mixta", f"""SERVEI DE PREVENCIÓ ALIÈ FICTICI, S.L.
Acreditado como SPA por la autoridad laboral (ref. 00/000)
CIF {PREV}  ·  Av. Països Catalans 140, 17820 Banyoles

FACTURA
Número ................ SPA-26-04412
Fecha de emisión ...... 15/11/2026
Contrato .............. 2026/0388 (4 trabajadores)
Cliente ............... {OWN_NAME}  ·  CIF {OWN}

Concepto                                                           Importe    IVA
Especialidades técnicas (Seguridad en el Trabajo, Higiene
  Industrial, Ergonomía y Psicosociología) - cuota anual            320,00    21%
Vigilancia de la salud: reconocimientos médicos (4 x 48,00)         192,00    Exento

Base imponible sujeta al 21%                                        320,00
Cuota IVA 21%                                                        67,20
Base exenta (art. 20.Uno.3º Ley 37/1992)                            192,00
TOTAL FACTURA                                                       579,20
Recibo domiciliado el 30/11/2026.
""", truth("Servei de Prevenció Aliè Fictici, S.L.", PREV, "SPA-26-04412", "2026-11-15",
           [(21.0, 320.0, 67.2), (0.0, 192.0, 0.0)], 579.2, "servicios_profesionales", layout="prevencion_exenta_mixta")))

DOCS.append(("ticket_copisteria", f"""   COPISTERIA L'ARC FICTÍCIA
   Reprografia l'Arc Fictícia SL
   NIF {COPIS}
   C/ Sant Rafel 3 - 17800 OLOT
  -----------------------------
   FRA. SIMPLIFICADA C-26-18842
   19/11/2026          11:02
  -----------------------------
  120 COPIES B/N A4  0,05  6,00
   40 COPIES COLOR   0,35 14,00
    2 ENQUAD.ESPIRAL 2,50  5,00
    4 PLASTIFICAT A4 1,20  4,80
  -----------------------------
  TOTAL EUR            29,80
  EFECTIU              30,00
  CANVI                 0,20
  -----------------------------
  BASE IMP.  IVA 21%   QUOTA
    24,63              5,17
     IVA INCLÒS - GRÀCIES
""", truth("Reprografia l'Arc Fictícia SL", COPIS, "C-26-18842", "2026-11-19", [(21.0, 24.63, 5.17)], 29.8,
           "material_oficina", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_copisteria")))

DOCS.append(("ticket_ticketbai_vasco", f"""  BURDINDEGIA FICTICIA S.L.
  Ferretería - Mendi materiala
  IFZ/NIF: {TBAI}
  Nafarroa etorbidea 12, TOLOSA
 ------------------------------
 Faktura erraztua
 Factura simplificada
 Zk./Nº: T2-2026-008812
 Data/Fecha: 2026/11/12 10:47
 ------------------------------
 SOKA NYLON 10MM 25M     18,90
 MOSKETOIA ALTZAIRUA
   4 x 3,25              13,00
 LINTERNA FRONTAL LED    24,50
 ------------------------------
 GUZTIRA / TOTAL         56,40
 TXARTELA / TARJETA      56,40
 BEZ/IVA 21%
 Oinarria/Base           46,61
 Kuota/Cuota              9,79
 ------------------------------
 TBAI-{TBAI}-121126-
   Gk3pX9aQ2mLzR-117
     [ kode QR / código QR ]
   Eskerrik asko! Gracias!
""", truth("Burdindegia Ficticia S.L.", TBAI, "T2-2026-008812", "2026-11-12", [(21.0, 46.61, 9.79)], 56.4,
           "otros_gastos", receptor=None, rnif=None, tipo="factura_simplificada", layout="ticket_ticketbai_vasco")))

DOCS.append(("veterinaria_tabla_dos_tipos", f"""CLÍNICA VETERINÀRIA FICTÍCIA DE LA GARROTXA, S.L.
Equins i animals de granja · Urgències 24 h
CIF {VET} · C/ dels Valls 7, 17800 Olot

Factura / Factura nº: VET-1129                           Olot, 09/11/2026
Client / Cliente:  {OWN_NAME} (CIF {OWN})
Explotació: Mas Fictici · REGA ES000000000000 · 3 cavalls de ruta

Descripció                                         Quant.   Preu    IVA    Import
Visita a l'explotació (desplaçament inclòs)           1    45,00    21%     45,00
Vacuna equina grip + tètanus                          3    32,00    21%     96,00
Desparasitant oral equí (xeringa)                     3    14,90    21%     44,70
Pinso complementari equí, sac 25 kg                   2    27,80    10%     55,60

     Tipus IVA     Base imposable     Quota IVA        Total
       21 %            185,70            39,00        224,70
       10 %             55,60             5,56         61,16
     -------------------------------------------------------
     TOTAL             241,30            44,56        285,86 €
Forma de pagament: targeta.
""", truth("Clínica Veterinària Fictícia de la Garrotxa, S.L.", VET, "VET-1129", "2026-11-09",
           [(21.0, 185.7, 39.0), (10.0, 55.6, 5.56)], 285.86, "otros_gastos", layout="veterinaria_tabla_dos_tipos")))

DOCS.append(("talonario_manuscrito_lena", f"""LLENYES I CARBONS FICTICIS
Josep Puigdemunt Fictici   ·   N.I.F. {LLENYA}
Veïnat de la Canya s/n  -  17811 Les Preses  -  Tel. 600 000 000
-------------------------------------------------------------------
FACTURA  Nº   0347                    Fecha   12 - XI - 2026

Sr./Sra.   Mas fictici  (Turisme actiu garrotxa fictici SL)
N.I.F.     {OWN}
Domicilio  ctra Santa Pau km 4   Olot

 CANT.  |  CONCEPTO                          |  PRECIO  |  IMPORTE
--------+------------------------------------+----------+-----------
  3 Tn  |  leña encina seca  33cm            |  155'00  |   465'00
  1     |  porte  y  descarga                |   40'00  |    40'00
        |                                    |          |
--------+------------------------------------+----------+-----------
                                    SUMA ...............    505'00
                                    I.V.A.  21 % .......    106'05
                                    TOTAL  €  ..........    611'05
               Pagado  en  efectivo    J.P.
""", truth("Josep Puigdemunt Fictici", LLENYA, "0347", "2026-11-12", [(21.0, 505.0, 106.05)], 611.05,
           "suministros", layout="talonario_manuscrito_lena")))

DOCS.append(("pressupost_catala", f"""FUSTERIA ARTESANA DEL TURÓ FICTÍCIA, S.L.
NIF {FUSTER} · Pol. Ind. Pla de Baix, nau 6 · 17800 Olot · fusteria@turo.example

PRESSUPOST núm. P-2026-112                          Data: 20/11/2026
Client: {OWN_NAME} · NIF {OWN}
Obra: porxo de fusta per a la casa rural (5 x 3 m)

Partida                                                    Quantitat   Preu      Import
Estructura de pi tractat autoclau, bigues i pilars          15 m2      96,00   1.440,00
Coberta de teula àrab sobre tauler hidròfug                  15 m2      58,00     870,00
Muntatge i transport                                          1 u     390,00     390,00

                                                         Base imposable      2.700,00
                                                         IVA 21%               567,00
                                                         TOTAL PRESSUPOST    3.267,00
Validesa del pressupost: 30 dies. Forma de pagament: 40 % a l'acceptació, resta a l'acabament.
Aquest document no és una factura. Acceptat (signatura i segell del client): ______________
""", no_factura("pressupost_catala")))

DOCS.append(("aviso_adeudo_sepa", f"""CAIXA RURAL FICTÍCIA DE LA GARROTXA
Oficina 0012 · Pl. Major 1 · 17800 Olot

NOTIFICACIÓN DE ADEUDO POR DOMICILIACIÓN (SEPA CORE)       Fecha: 04/11/2026
Titular:   {OWN_NAME}            NIF {OWN}
Cuenta de cargo: ES00 0000 0000 0000 0000 0000

Acreedor:              PORT ESPORTIU FICTICI DE L'ESCALA, S.A.
Identificador acreedor: ES00000{PORT}
Referencia del mandato: PE-C00412-2019
Referencia del adeudo:  PE/26/1187
Concepto:               AMARRATGE NOV 2026 - FRA PE/26/1187 (BASE 306,17 + IVA 64,30)

Importe adeudado:                   370,47 EUR
Comisión:                             0,00 EUR
Fecha valor:                        04/11/2026

Puede solicitar la devolución de este adeudo en un plazo de ocho semanas desde la fecha de cargo.
Este documento no tiene validez como factura.
""", no_factura("aviso_adeudo_sepa")))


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


def main():
    out = ROOT / "eval" / "ciego2" / "realistas17.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, (lay, text, t) in enumerate(DOCS, 1):
            check(lay, t)
            f.write(json.dumps({"id": f"real17-{i:02d}-{lay}", "text": text, "truth": t}, ensure_ascii=False) + "\n")
    print(f"{len(DOCS)} documentos → {out}")


if __name__ == "__main__":
    main()
