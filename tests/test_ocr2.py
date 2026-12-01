import datetime as dt

from facturalocal import ocr2
from facturalocal.config import Config
from facturalocal.pipeline import Pipeline

TODAY = dt.date(2026, 11, 25)


def test_two_readings_agree(factura_txt):
    text, em, own = factura_txt
    p = Pipeline(Config(modo="reglas"))
    d = p.process_dual(text, text.replace("Fontanería", "Fontaneria"), mis_nifs=[own], today=TODAY)
    assert d["segunda_lectura_ocr"] == "coincide"
    assert not d["requiere_revision"], d["motivos_revision"]
    assert d["total"] == 278.3


def test_two_readings_disagree_goes_to_review(factura_txt):
    text, em, own = factura_txt
    p = Pipeline(Config(modo="reglas"))
    # the second engine reads another (self-consistent) total: neither value is trusted silently
    alt = text.replace("278,30", "288,30").replace("230,00", "238,26").replace("48,30", "50,04")
    d = p.process_dual(text, alt, mis_nifs=[own], today=TODAY)
    assert d["segunda_lectura_ocr"] == "distinta"
    assert d["requiere_revision"] and "ocr_discrepante" in d["motivos_revision"]
    assert any(v["regla"] == "ocr_discrepante" and not v["ok"] for v in d["validaciones"])


def test_no_second_reading_is_unchanged(factura_txt):
    text, em, own = factura_txt
    p = Pipeline(Config(modo="reglas"))
    a = p.process_text(text, mis_nifs=[own], today=TODAY)
    b = p.process_dual(text, None, mis_nifs=[own], today=TODAY)
    assert "segunda_lectura_ocr" not in b
    assert {k: v for k, v in a.items() if k != "procesado"} == {k: v for k, v in b.items() if k != "procesado"}


def test_invoice_vs_not_invoice_disagreement():
    a = {"es_factura": True, "total": 10.0}
    b = {"es_factura": False}
    assert Pipeline.discrepancias(a, b) == ["es_factura"]
    assert Pipeline.discrepancias({"es_factura": False}, {"es_factura": False}) == []


def test_boxes_to_lines():
    boxes = [[[200, 10], [260, 10], [260, 30], [200, 30]], [[10, 12], [80, 12], [80, 31], [10, 31]],
             [[10, 50], [90, 50], [90, 70], [10, 70]]]
    assert ocr2.lineas(boxes, ["34,30", "TOTAL", "Gracias"]) == "TOTAL   34,30\nGracias"


def test_engine_can_be_disabled(monkeypatch):
    monkeypatch.setenv("FACTURALOCAL_OCR2", "0")
    assert not ocr2.disponible()
