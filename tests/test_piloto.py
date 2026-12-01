"""Pilot report from the client's own review and spot-check audit."""
from fastapi.testclient import TestClient

from facturalocal.api import create_app
from facturalocal.cli import main
from facturalocal.config import Config
from facturalocal.piloto import campos_cambiados, wilson


def test_wilson_bounds():
    lo, hi = wilson(0, 30)
    assert lo == 0.0 and 0.10 < hi < 0.12
    lo, hi = wilson(5, 50)
    assert lo < 0.1 < hi


def test_approve_with_same_value_is_not_a_fix():
    d = {"resultado": {"total": 278.3, "emisor": {"nif": "B66123459"}},
         "correccion": {"total": 278.30, "emisor.nif": "b66123459", "nota": "ok"}}
    assert campos_cambiados(d) == []
    d["correccion"]["total"] = 280.0
    assert campos_cambiados(d) == ["total"]


def test_piloto_flow_api_and_cli(tmp_path, factura_txt, capsys):
    text, em, own = factura_txt
    datos = tmp_path / "d"
    c = TestClient(create_app(Config(mis_nifs=[own], datos_dir=datos)), base_url="http://127.0.0.1:8765")
    ids = []
    for i in range(4):
        r = c.post("/v1/texto", json={"texto": text.replace("F-2026-0042", f"F-2026-01{i}")}).json()
        assert r["estado"] == "ok"
        ids.append(r["id"])
    sample = c.get("/v1/piloto/muestra?n=10&semilla=1").json()
    assert sorted(d["id"] for d in sample) == ids
    assert "Piloto" in c.get("/").text
    bad = c.post("/v1/texto", json={"texto": text.replace("278,30", "280,30").replace("F-2026-0042", "F-9")}).json()
    assert bad["estado"] == "revision"
    c.post(f"/v1/documentos/{bad['id']}/correccion", json={"campos": {"total": 278.3}})
    # audit: three verified, one had a wrong date
    for i in ids[:3]:
        assert c.post(f"/v1/documentos/{i}/verificar").json()["estado"] == "ok"
    c.post(f"/v1/documentos/{ids[3]}/correccion", json={"campos": {"fecha": "2026-03-15"}})
    r = c.get("/v1/piloto").json()
    assert r["facturas"] == 5 and r["automaticas"] == 4 and r["revisadas"] == 1
    assert r["revision"]["campos_corregidos"] == {"total": 1}
    a = r["auditoria"]
    assert a["auditadas"] == 4 and a["con_error"] == 1 and a["campos_corregidos"] == {"fecha": 1}
    assert a["ids_con_error"] == [ids[3]]
    assert main(["--datos", str(datos), "piloto"]) == 0
    out = capsys.readouterr().out
    assert "error silencioso 25,0 %" in out
    assert main(["--datos", str(datos), "piloto", "--muestra", "5"]) == 0
    assert "Muestra de 0 facturas" in capsys.readouterr().out  # all audited already


def test_pilot_report_breaks_down_by_source():
    from facturalocal.piloto import informe, texto

    def doc(i, fuente, rev, corr=None):
        return {"id": i, "fuente": fuente, "estado": "ok" if not rev else "revision", "correccion": corr,
                "resultado": {"es_factura": True, "requiere_revision": rev, "motivos_revision": ["cuadre_total"] if rev else [],
                              "total": 10.0}, "final": {"es_factura": True, "total": 10.0 if not corr else corr.get("total", 10.0)}}
    docs = [doc(1, "pdf_texto", False), doc(2, "pdf_texto", False), doc(3, "imagen_ocr", True), doc(4, "imagen_ocr", False),
            doc(5, "facturae", False)]
    r = informe(docs)
    assert r["por_fuente"]["pdf_texto"]["tasa_automatica"] == 1.0 and r["por_fuente"]["imagen_ocr"]["tasa_automatica"] == 0.5
    t = texto(r)
    assert "Por tipo de documento" in t and "foto o imagen 2 (50,0 % automáticas)" in t and "factura electrónica (XML) 1" in t
