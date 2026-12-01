"""Varied synthetic generator (facturalocal/synth/variado.py): schema, arithmetic, recoverability, determinism."""
import random
import re

import pytest

from facturalocal.nif import is_valid
from facturalocal.synth import entities as E
from facturalocal.synth.generate import build_invoice, build_negative
from facturalocal.synth.variado import NEG_KINDS, SPECIES, generate_variado

N_DOCS = 500
TIPOS = {"factura", "factura_simplificada", "rectificativa", "no_factura"}
CATS = set(E.CATALOG) | {"ingreso"}


@pytest.fixture(scope="module")
def rows():
    return generate_variado(N_DOCS, seed=2024)


def _r2(x):
    return round(x + 1e-9, 2) if x >= 0 else -round(-x + 1e-9, 2)


def _close(a, b):
    return abs(a - b) < 0.005


# ---------------------------------------------------------------- printed-form helpers (independent of the generator)
def amount_forms(v):
    s = f"{abs(v):,.2f}"
    ip, fp = s.split(".")
    return {ip.replace(",", t) + d + fp for d, t in ((",", "."), (",", ""), (",", " "), (".", ","), (".", ""))}


def amount_in(text, v):
    return any(re.search(r"(?<![\d.,])" + re.escape(f) + r"(?!\d)", text) for f in amount_forms(v))


MES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MES_CA = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"]
MES_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
ABBR = [["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
        ["gen", "feb", "mar", "abr", "mai", "jun", "jul", "ago", "set", "oct", "nov", "des"],
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]]


def date_forms(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    yy = y % 100
    out = {f"{d:02d}/{m:02d}/{y}", f"{d:02d}-{m:02d}-{y}", f"{d:02d}-{m:02d}-{yy:02d}", f"{d:02d}/{m:02d}/{yy:02d}",
           f"{d:02d}.{m:02d}.{y}", iso, f"{d}/{m}/{y}", f"{d} de {MES_ES[m - 1]} de {y}", f"{d} {MES_EN[m - 1]} {y}",
           f"{MES_EN[m - 1]} {d}, {y}"}
    ca = MES_CA[m - 1]
    out.add(f"{d} d'{ca} de {y}" if ca[0] in "aeiou" else f"{d} de {ca} de {y}")
    for ab in ABBR:
        out |= {f"{d}-{ab[m - 1]}-{y}", f"{d:02d} {ab[m - 1]} {y}"}
    return out


def nif_forms(v):
    return {v, "ES" + v, f"{v[:-1]}-{v[-1]}", f"{v[0]}-{v[1:]}"}


# ---------------------------------------------------------------- tests
def test_schema_matches_build_invoice(rows):
    rng = random.Random(0)
    inv_keys = list(build_invoice(rng, "clasica").keys())
    neg_keys = list(build_negative(rng, "presupuesto").keys())
    for r in rows:
        t = r["truth"]
        assert list(t.keys()) == (inv_keys if t["es_factura"] else neg_keys), r["id"]
        assert t["tipo_documento"] in TIPOS
        m = t["_meta"]
        assert m["layout"].startswith("var_") and m["descuadre"] is False and m["mis_nifs"] and "idioma" in m
        assert re.fullmatch(r"var-2024-\d{5}", r["id"])
        if not t["es_factura"]:
            assert t["tipo_documento"] == "no_factura" and t["total"] is None and t["desglose_iva"] == []
            continue
        assert t["tipo_documento"] != "no_factura"
        assert t["categoria"] in CATS
        assert (t["categoria"] == "ingreso") == (t["direccion"] == "ingreso")
        assert t["moneda"] == "EUR"
        assert set(t["emisor"]) == {"nombre", "nif"} and set(t["receptor"]) == {"nombre", "nif"}
        assert is_valid(t["emisor"]["nif"]), (r["id"], t["emisor"])
        assert t["receptor"]["nif"] is None or is_valid(t["receptor"]["nif"])
        mine = t["emisor"]["nif"] if t["direccion"] == "ingreso" else t["receptor"]["nif"]
        assert mine is None or mine in m["mis_nifs"]
        for x in t["desglose_iva"]:
            assert set(x) == {"tipo", "base", "cuota"} and isinstance(x["tipo"], float) and x["tipo"] in (0.0, 4.0, 10.0, 21.0)


def test_arithmetic(rows):
    for r in rows:
        t = r["truth"]
        if not t["es_factura"]:
            continue
        rows_ = t["desglose_iva"]
        assert rows_, r["id"]
        assert [x["tipo"] for x in rows_] == sorted((x["tipo"] for x in rows_), reverse=True)
        for x in rows_:
            assert _close(x["cuota"], _r2(x["base"] * x["tipo"] / 100)), (r["id"], x)
        assert _close(t["base_imponible"], _r2(sum(x["base"] for x in rows_))), r["id"]
        assert _close(t["cuota_iva"], _r2(sum(x["cuota"] for x in rows_))), r["id"]
        sign = -1 if t["tipo_documento"] == "rectificativa" else 1
        irpf = 0.0
        if t["retencion_irpf"]:
            ir = t["retencion_irpf"]
            assert ir["tipo"] in (7.0, 15.0, 19.0)
            assert _close(ir["importe"], _r2(abs(t["base_imponible"]) * ir["tipo"] / 100) * sign), r["id"]
            irpf = ir["importe"]
        re_ = t["recargo_equivalencia"]
        assert re_ * sign >= 0
        if re_:
            assert _close(re_, _r2(sum(_r2(x["base"] * {21.0: 5.2, 10.0: 1.4, 4.0: 0.5, 0.0: 0}[x["tipo"]] / 100) for x in rows_)))
        supl = t["_meta"]["suplidos"]
        assert _close(t["total"], _r2(t["base_imponible"] + t["cuota_iva"] + re_ - irpf + supl)), r["id"]
        if t["_meta"]["a_pagar"] is not None:
            assert 0 < t["_meta"]["a_pagar"] < t["total"]
        if sign < 0:
            assert t["total"] < 0 and t["base_imponible"] < 0
        else:
            assert t["total"] > 0


def test_truth_recoverable_from_text(rows):
    for r in rows:
        t, text = r["truth"], r["text"]
        if not t["es_factura"]:
            continue
        ctx = (r["id"], t["_meta"]["layout"])
        assert amount_in(text, t["total"]), ctx
        if t["_meta"]["base_impresa"]:
            assert amount_in(text, t["base_imponible"]), ctx
        else:  # IVA-included document without printed base: base = total - cuota
            assert _close(t["base_imponible"], _r2(t["total"] - t["cuota_iva"])) and amount_in(text, t["cuota_iva"]), ctx
        assert t["numero"] in text, ctx
        assert any(f in text for f in date_forms(t["fecha"])), (ctx, t["fecha"])
        assert any(f in text for f in nif_forms(t["emisor"]["nif"])), ctx
        flat = " ".join(text.split())  # names may wrap over two lines on narrow tickets
        assert t["emisor"]["nombre"] in flat or t["emisor"]["nombre"].upper() in flat, ctx
        if t["receptor"]["nif"]:
            assert any(f in text for f in nif_forms(t["receptor"]["nif"])), ctx
        for x in t["desglose_iva"]:
            if x["cuota"]:
                assert amount_in(text, x["cuota"]), ctx
        if t["_meta"]["a_pagar"] is not None:
            assert amount_in(text, t["_meta"]["a_pagar"]), ctx


def test_deterministic():
    a = generate_variado(60, seed=11)
    b = generate_variado(60, seed=11)
    c = generate_variado(60, seed=12)
    assert a == b
    assert [x["text"] for x in a] != [x["text"] for x in c]


def test_all_layouts_and_negatives():
    rows = generate_variado(1500, seed=5)
    layouts = {r["truth"]["_meta"]["layout"] for r in rows}
    assert layouts == {f"var_{s}" for s in SPECIES} | {f"var_neg_{k}" for k in NEG_KINDS}
    negs = sum(not r["truth"]["es_factura"] for r in rows)
    assert 0.15 < negs / len(rows) < 0.25
    tipos = {r["truth"]["tipo_documento"] for r in rows}
    assert tipos == TIPOS
    assert len({r["truth"]["_meta"]["estilo"] for r in rows}) > 1000  # combinations rarely repeat
    assert not any(r["truth"]["_meta"]["ocr_noise"] for r in rows)


def test_rows_in_500(rows):
    assert len(rows) == N_DOCS
    assert {r["truth"]["_meta"]["layout"] for r in rows} >= {f"var_{s}" for s in SPECIES}


def test_noise_option():
    rows = generate_variado(40, seed=3, noise_p=1.0)
    assert all(r["truth"]["_meta"]["ocr_noise"] for r in rows)
