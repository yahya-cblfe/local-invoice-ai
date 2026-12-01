"""Hardware levels (hardware.elegir) and second-reader agreement (segundo.aplicar) — DECISIONS.md D7."""
from facturalocal import segundo as S
from facturalocal.hardware import Equipo, elegir

NIV = {"oficina": (("qwen3:4b", 6.0, "gpu"), ("facturalocal-v3", 8.0, "ram"), ("qwen3:4b", 16.0, "ram"))}


def test_sin_modelo_solo_reglas():
    n = elegir(Equipo(32, 16, [("RTX", 16.0)]), set(), NIV)
    assert n.nivel == "reglas" and n.modo == "reglas"
    assert "no está instalado" in n.motivo


def test_portatil_basico_sin_grafica():
    n = elegir(Equipo(8, 4), {"facturalocal", "qwen3:4b"}, NIV)
    assert (n.nivel, n.modo, n.segundo_lector) == ("basico", "hibrido", "")
    assert "procesador" in n.linea


def test_poca_memoria_solo_reglas():
    assert elegir(Equipo(4, 2), {"facturalocal"}, NIV).nivel == "reglas"


def test_oficina_con_grafica_usa_qwen3_4b():
    n = elegir(Equipo(16, 8, [("GTX", 8.0)]), {"facturalocal", "qwen3:4b", "facturalocal-v3"}, NIV)
    assert (n.nivel, n.segundo_lector) == ("oficina", "qwen3:4b")
    assert "revisión" in n.linea and "8 GB" in n.linea


def test_oficina_sin_grafica_usa_v3_en_el_procesador():
    n = elegir(Equipo(16, 8), {"facturalocal", "qwen3:4b", "facturalocal-v3"}, NIV)
    assert (n.nivel, n.segundo_lector) == ("oficina", "facturalocal-v3")
    assert "procesador" in n.linea and "segundos" in n.linea


def test_oficina_sin_grafica_ni_v3_necesita_16_gb_para_4b():
    assert elegir(Equipo(12, 8), {"facturalocal", "qwen3:4b"}, NIV).nivel == "basico"
    assert elegir(Equipo(32, 8), {"facturalocal", "qwen3:4b"}, NIV).segundo_lector == "qwen3:4b"


def test_grafica_pequena_no_basta_para_4b():
    assert elegir(Equipo(8, 4, [("MX", 2.0)]), {"facturalocal", "qwen3:4b"}, NIV).nivel == "basico"


def test_apple_usa_memoria_unificada():
    n = elegir(Equipo(16, 8, apple=True), {"facturalocal", "qwen3:4b"}, NIV)
    assert n.nivel == "oficina" and "Apple" in n.linea


def test_niveles_vacios_no_suben_de_basico():
    assert elegir(Equipo(64, 16, [("RTX", 24.0)]), {"facturalocal", "qwen3:8b"}, {}).nivel == "basico"


def test_aplicar_forzado_y_config(monkeypatch):
    from facturalocal import hardware as H
    from facturalocal.config import Config
    monkeypatch.setattr(H, "detectar", lambda: Equipo(16, 8, [("GTX", 8.0)]))
    monkeypatch.setattr(H, "modelos_instalados", lambda host: {"facturalocal", "qwen3:4b"})
    cfg = Config(nivel="auto")
    n = H.aplicar(cfg)
    assert n.nivel == "oficina" and (cfg.modo, cfg.segundo_lector, cfg.veto) == ("hibrido", "qwen3:4b", "creible")
    cfg = Config(nivel="basico")
    assert H.aplicar(cfg).nivel == "basico" and cfg.segundo_lector == ""
    cfg = Config(nivel="reglas")
    assert H.aplicar(cfg).nivel == "reglas" and cfg.modo == "reglas"


def _doc(**kw):
    d = {"es_factura": True, "emisor": {"nif": "B17345674"}, "numero": "F-2026-0042", "fecha": "2026-03-14",
         "base_imponible": 230.0, "cuota_iva": 48.3, "total": 278.3, "requiere_revision": False, "motivos_revision": [],
         "validaciones": [{"regla": "cuadre_total", "ok": True}]}
    d.update(kw)
    return d


def test_coinciden_con_formato_distinto():
    lect = {"es_factura": True, "emisor": {"nif": "ES-B17345674"}, "numero": "F 2026/0042", "fecha": "2026-03-14",
            "base_imponible": 230, "cuota_iva": 48.30, "total": 278.3}
    assert S.discrepancias(_doc(), lect) == []


def test_veto_manda_a_revision():
    lect = dict(_doc(), total=287.3)
    d = S.aplicar(_doc(), lect, "qwen3:4b")
    assert d["requiere_revision"] and d["motivos_revision"] == ["segundo_lector"]
    assert d["segundo_lector"]["difiere"] == ["total"]


def test_un_dato_frente_a_nada_tambien_difiere():
    assert S.discrepancias(_doc(), dict(_doc(), numero=None)) == ["numero"]


def test_no_factura_frente_a_factura():
    assert S.discrepancias(_doc(), {"es_factura": False}) == ["es_factura"]
    assert S.discrepancias(_doc(es_factura=False), {"es_factura": False, "total": 5}) == []


def test_sin_respuesta_no_cambia_nada():
    d = S.aplicar(_doc(), None, "qwen3:4b")
    assert not d["requiere_revision"] and d["segundo_lector"]["estado"] == "sin_respuesta"


def test_rescate_solo_con_motivos_blandos_y_cuadre():
    blando = _doc(requiere_revision=True, motivos_revision=["baja_confianza:numero", "ocr_discrepante"])
    assert not S.aplicar(blando, _doc(), "m", rescate=True)["requiere_revision"]
    duro = _doc(requiere_revision=True, motivos_revision=["cuadre_total"],
                validaciones=[{"regla": "cuadre_total", "ok": False}])
    assert S.aplicar(duro, _doc(), "m", rescate=True)["requiere_revision"]
    sin_cuadre = _doc(requiere_revision=True, motivos_revision=["ocr_discrepante"], validaciones=[])
    assert S.aplicar(sin_cuadre, _doc(), "m", rescate=True)["requiere_revision"]
    # without rescate, agreement never clears a review
    assert S.aplicar(_doc(requiere_revision=True, motivos_revision=["ocr_discrepante"]), _doc(), "m")["requiere_revision"]


def test_pipeline_con_segundo_lector(factura_txt):
    """End to end in hybrid mode with stub readers: rules + model agree, the second reader disagrees → review."""
    import datetime as dt

    from facturalocal.config import Config
    from facturalocal.pipeline import Pipeline
    texto, em, own = factura_txt
    hoy = dt.date(2026, 11, 25)

    class Stub:
        def __init__(self, total):
            self.total = total

        def available(self):
            return True

        def extract(self, text, mis_nifs=None, text_alt=None):
            return {"es_factura": True, "tipo_documento": "factura", "emisor": {"nombre": "Fontanería Mistral S.L.", "nif": em},
                    "receptor": {"nombre": "Serveis Digitals Tramuntana S.L.", "nif": own}, "numero": "F-2026-0042", "fecha": "2026-03-14",
                    "base_imponible": 230.0, "desglose_iva": [{"tipo": 21, "base": 230.0, "cuota": 48.3}], "cuota_iva": 48.3,
                    "recargo_equivalencia": None, "retencion_irpf": None, "total": self.total, "categoria": None}

    p = Pipeline(Config(modo="hibrido", segundo_lector="qwen3:4b"))
    p.llm = Stub(278.3)
    base = Pipeline(Config(modo="hibrido"))
    base.llm = Stub(278.3)
    sin = base.process_text(texto, today=hoy, mis_nifs=[own])
    p.segundo = Stub(278.3)
    igual = p.process_text(texto, today=hoy, mis_nifs=[own])
    assert igual["requiere_revision"] == sin["requiere_revision"] and igual["segundo_lector"]["estado"] == "coincide"
    p.segundo = Stub(999.0)
    distinto = p.process_text(texto, today=hoy, mis_nifs=[own])
    assert distinto["requiere_revision"] and "segundo_lector" in distinto["motivos_revision"]


def test_veto_creible_ignora_lo_que_el_lector_no_sostiene():
    texto = "FACTURA F-2026-0042 ... Base 230,00 IVA 48,30 Total 278,30"
    # the reader's amounts do not add up among themselves → they cannot veto
    raro = dict(_doc(), base_imponible=169.06)
    assert S.discrepancias(_doc(), raro) == ["base_imponible"]
    assert S.discrepancias(_doc(), raro, texto, creible=True) == []
    # a consistent different reading still vetoes
    otro = dict(_doc(), base_imponible=240.0, cuota_iva=50.4, total=290.4)
    assert S.discrepancias(_doc(), otro, texto, creible=True) == ["base_imponible", "cuota_iva", "total"]
    # NIF with a wrong check digit, number not in the text → not credible
    malo = dict(_doc(), emisor={"nif": "B17345670"}, numero="F-2026-9999")
    assert S.discrepancias(_doc(), malo, texto, creible=True) == []
    # invoice-or-not is always counted
    assert S.discrepancias(_doc(), {"es_factura": False}, texto, creible=True) == ["es_factura"]
