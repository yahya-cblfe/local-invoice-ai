import datetime as dt

from facturalocal.config import Config
from facturalocal.pipeline import Pipeline
from facturalocal.synth.generate import HOLDOUT_LAYOUTS, TRAIN_LAYOUTS, generate

TODAY = dt.date(2026, 11, 25)


def test_handwritten_invoice(factura_txt):
    text, em, own = factura_txt
    d = Pipeline(Config(modo="reglas")).process_text(text, mis_nifs=[own], today=TODAY)
    assert d["es_factura"] and d["tipo_documento"] == "factura"
    assert d["emisor"]["nif"] == em and d["receptor"]["nif"] == own
    assert d["emisor"]["nombre"].startswith("Fontanería Mistral")
    assert d["numero"] == "F-2026-0042" and d["fecha"] == "2026-03-14"
    assert (d["base_imponible"], d["cuota_iva"], d["total"]) == (230.0, 48.3, 278.3)
    assert d["direccion"] == "gasto" and d["categoria"] == "reparaciones_mantenimiento"
    assert not d["requiere_revision"], d["motivos_revision"]
    assert d["aviso"].startswith("Estimación")


def test_tampered_total_goes_to_review(factura_txt):
    text, em, own = factura_txt
    d = Pipeline(Config(modo="reglas")).process_text(text.replace("278,30", "288,30"), mis_nifs=[own], today=TODAY)
    assert d["requiere_revision"] and "cuadre_total" in d["motivos_revision"]


def test_income_direction(factura_txt):
    text, em, own = factura_txt
    d = Pipeline(Config(modo="reglas")).process_text(text, mis_nifs=[em], today=TODAY)
    assert d["direccion"] == "ingreso" and d["categoria"] == "ingreso"


def test_not_an_invoice():
    t = "PRESUPUESTO Nº P-2026-001\nFecha: 01/02/2026\nTotal presupuesto: 1.210,00 €\nValidez 30 días. Este documento no es una factura."
    d = Pipeline(Config(modo="reglas")).process_text(t, today=TODAY)
    assert d["es_factura"] is False and d["tipo_documento"] == "no_factura"


def _acc(rows):
    p = Pipeline(Config(modo="reglas"))
    ok = n = 0
    for r in rows:
        t = r["truth"]
        if not t["es_factura"]:
            continue
        d = p.process_text(r["text"], mis_nifs=t["_meta"]["mis_nifs"], today=TODAY)
        n += 1
        ok += d["es_factura"] and d["total"] == t["total"] and d["emisor"]["nif"] == t["emisor"]["nif"]
    return ok / n


def test_synthetic_regression_floor():
    assert _acc(generate(150, 99, "test")) >= 0.93


def test_holdout_regression_floor():
    assert _acc(generate(80, 98, "holdout")) >= 0.85


def test_generator_deterministic_and_layout_split():
    a, b = generate(5, 5), generate(5, 5)
    assert [x["text"] for x in a] == [x["text"] for x in b]
    lays = {r["truth"]["_meta"]["layout"] for r in generate(200, 6, "train") if r["truth"]["es_factura"]}
    assert lays <= set(TRAIN_LAYOUTS) and not lays & set(HOLDOUT_LAYOUTS)
