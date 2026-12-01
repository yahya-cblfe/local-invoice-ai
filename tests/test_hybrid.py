"""Hybrid merge: validators and grounding decide between rules and LLM values."""
import datetime as dt

from facturalocal.config import Config
from facturalocal.llm import LLMUnavailable
from facturalocal.pipeline import Pipeline

TODAY = dt.date(2026, 11, 25)


class StubLLM:
    def __init__(self, out):
        self.out = out

    def available(self):
        return True

    def extract(self, text, mis_nifs=None):
        if self.out is None:
            raise LLMUnavailable("apagado")
        return self.out


def pipe(out, modo="hibrido"):
    p = Pipeline(Config(modo="reglas"))
    p.cfg.modo = modo
    p.llm = StubLLM(out)
    return p


def llm_out(text_em, own, **kw):
    d = {"es_factura": True, "tipo_documento": "factura", "emisor": {"nombre": "Fontanería Mistral S.L.", "nif": text_em},
         "receptor": {"nombre": "Serveis Digitals Tramuntana S.L.", "nif": own}, "numero": "F-2026-0042",
         "fecha": "2026-03-14", "base_imponible": 230.0, "desglose_iva": [{"tipo": 21, "base": 230.0, "cuota": 48.3}],
         "cuota_iva": 48.3, "recargo_equivalencia": 0, "retencion_irpf": None, "total": 278.3,
         "categoria": "reparaciones_mantenimiento"}
    d.update(kw)
    return d


def test_hybrid_agreement_keeps_values(factura_txt):
    text, em, own = factura_txt
    d = pipe(llm_out(em, own)).process_text(text, mis_nifs=[own], today=TODAY)
    assert d["total"] == 278.3 and not d["requiere_revision"] and d["procesado"]["modo"] == "hibrido"


def test_hybrid_rejects_ungrounded_llm_amounts(factura_txt):
    text, em, own = factura_txt
    # LLM invents amounts that add up but are not printed anywhere → rules values stay
    bad = llm_out(em, own, base_imponible=1000.0, cuota_iva=210.0, total=1210.0)
    d = pipe(bad).process_text(text, mis_nifs=[own], today=TODAY)
    assert d["total"] == 278.3 and d["fuentes"]["total"] == "reglas"


def test_hybrid_uses_llm_when_rules_miss_total(factura_txt):
    text, em, own = factura_txt
    broken = text.replace("TOTAL FACTURA:     278,30 €", "A PAGAR:   278,30 €")  # label rules don't know
    d = pipe(llm_out(em, own)).process_text(broken, mis_nifs=[own], today=TODAY)
    assert d["total"] == 278.3 and d["fuentes"]["total"] == "llm"
    assert not any(v["regla"] == "importe_deducido" and v["ok"] is False for v in d["validaciones"])


def test_hybrid_rejects_invalid_llm_nif(factura_txt):
    text, em, own = factura_txt
    d = pipe(llm_out("B12345678", own)).process_text(text, mis_nifs=[own], today=TODAY)
    assert d["emisor"]["nif"] == em


def test_llm_down_falls_back_to_rules(factura_txt):
    text, em, own = factura_txt
    d = pipe(None).process_text(text, mis_nifs=[own], today=TODAY)
    assert d["total"] == 278.3 and d["procesado"]["modo"] == "reglas" and "aviso_llm" in d


def test_llm_mode_takes_model_values_but_validators_still_run(factura_txt):
    text, em, own = factura_txt
    d = pipe(llm_out(em, own, total=290.0), modo="llm").process_text(text, mis_nifs=[own], today=TODAY)
    assert d["total"] == 290.0 and d["requiere_revision"] and "cuadre_total" in d["motivos_revision"]


def test_llm_says_not_invoice_low_confidence_detection():
    text = "Hola, te paso el resumen de la reunión del martes. Total asistentes: 12."
    d = pipe({"es_factura": False, "tipo_documento": "no_factura"}).process_text(text, today=TODAY)
    assert d["es_factura"] is False


def test_hybrid_disagreement_goes_to_review(factura_txt):
    text, em, own = factura_txt
    # model reads a different (but printed) date → human decides, rules value kept
    d = pipe(llm_out(em, own, fecha="2026-03-15")).process_text(text, mis_nifs=[own], today=TODAY)
    assert d["fecha"] == "2026-03-14"
    assert d["requiere_revision"] and "discrepancia_modelo" in d["motivos_revision"]


IVA_INCL = """Vendido por Imprenta Ficticia S.A. · NIF A81446460
Factura nº 2026/0961
Fecha de factura: 13/03/2026
Total (IVA incluido)          349,39 €
  de los cuales IVA 21%        60,64 €
"""


def _llm_copia_total(cuota=60.64):
    return {"es_factura": True, "tipo_documento": "factura", "emisor": {"nombre": "Imprenta Ficticia S.A.", "nif": "A81446460"},
            "receptor": {"nombre": None, "nif": None}, "numero": "2026/0961", "fecha": "2026-03-13",
            "base_imponible": 349.39, "desglose_iva": [{"tipo": 21, "base": 349.39, "cuota": cuota}], "cuota_iva": cuota,
            "recargo_equivalencia": 0, "retencion_irpf": None, "total": 349.39, "categoria": "publicidad_marketing"}


def test_llm_base_copied_from_iva_included_total_is_repaired():
    d = pipe(_llm_copia_total(), modo="llm").process_text(IVA_INCL, [], TODAY)
    assert d["base_imponible"] == 288.75
    assert d["desglose_iva"][0]["base"] == 288.75
    cuadre = next(c for c in d["validaciones"] if c["regla"] == "cuadre_total")
    assert cuadre["ok"] and "no impresa" in cuadre["detalle"]


def test_llm_base_not_repaired_when_rate_disagrees():
    # cuota inconsistent with 21 % of (total − cuota): leave it, validators flag it
    d = pipe(_llm_copia_total(cuota=50.00), modo="llm").process_text(IVA_INCL, [], TODAY)
    assert d["base_imponible"] == 349.39
    assert d["requiere_revision"]


def test_ollama_request_has_no_grammar_and_parses_wrapped_json(monkeypatch):
    import io
    import json as _json

    import pytest

    from facturalocal import llm

    sent = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        sent["body"] = _json.loads(req.data)
        reply = 'Aquí está:\n```json\n{"es_factura": true, "total": 12.1}\n```'
        return Resp(_json.dumps({"message": {"content": reply}}).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    out = llm.OllamaExtractor("http://127.0.0.1:11434", "facturalocal").extract("FACTURA")
    assert out == {"es_factura": True, "total": 12.1}
    assert "format" not in sent["body"]
    assert sent["body"]["options"]["repeat_penalty"] == 1.0
    for bad in ("sin json", "[1, 2]", "{roto"):
        with pytest.raises(llm.LLMUnavailable):
            llm.parse_json_reply(bad)


def test_malformed_model_replies_never_crash_or_flip_the_verdict(factura_txt):
    factura_txt, _, own = factura_txt
    weird = [{}, [1, 2], {"es_factura": "sí", "emisor": "Foo SL", "receptor": [], "total": "278,30", "retencion_irpf": 15},
             {"es_factura": True, "emisor": {"nif": 12345}, "desglose_iva": [{"tipo": "21%"}, "x", None], "cuota_iva": [1]},
             {"es_factura": True, "retencion_irpf": {"tipo": "15", "importe": "x"}, "categoria": 123, "numero": {"a": 1}},
             {"tipo_documento": "factura", "emisor": {"nombre": ["x"], "nif": None}}]
    base = pipe(None).process_text(factura_txt, mis_nifs=[own], today=TODAY)
    for modo in ("hibrido", "llm"):
        for w in weird:
            d = pipe(w, modo).process_text(factura_txt, mis_nifs=[own], today=TODAY)
            assert d["es_factura"] is True, (modo, w)
            assert d["total"] == base["total"], (modo, w)
    d = pipe({}, "llm").process_text(factura_txt, mis_nifs=[own], today=TODAY)
    assert "sin veredicto" in d["aviso_llm"]


def test_llm_mode_never_overrides_an_einvoice(factura_txt):
    from facturalocal.facturae import build_xml
    from facturalocal.ingest import ingest_bytes

    _, em, own = factura_txt
    t = {"tipo_documento": "factura", "emisor": {"nombre": "Proveedor, S.L.", "nif": em}, "receptor": {"nombre": "C", "nif": own},
         "numero": "X-1", "fecha": "2026-11-10", "base_imponible": 100.0, "desglose_iva": [{"tipo": 21.0, "base": 100.0, "cuota": 21.0}],
         "cuota_iva": 21.0, "total": 121.0}
    calls = []

    class Spy(StubLLM):
        def extract(self, text, mis_nifs=None):
            calls.append(1)
            return {"es_factura": False, "tipo_documento": "no_factura"}

    p = pipe(None, "llm")
    p.llm = Spy(None)
    ing = ingest_bytes(build_xml(t), "f.xml")
    d = p.process_text(ing.text, mis_nifs=[own], today=TODAY, estructurado=ing.estructurado[0])
    assert d["es_factura"] and d["total"] == 121.0 and not calls
