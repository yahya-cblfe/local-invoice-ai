import json

from fastapi.testclient import TestClient

from facturalocal.api import create_app
from facturalocal.cli import main
from facturalocal.config import Config


def test_cli_procesar_texto_and_export(tmp_path, factura_txt, capsys):
    text, em, own = factura_txt
    f = tmp_path / "f1.txt"
    f.write_text(text, encoding="utf-8")
    datos = str(tmp_path / "d")
    assert main(["--datos", datos, "--mis-nifs", own, "procesar", str(f), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["resultado"]["total"] == 278.3 and out["estado"] == "ok"
    # same file again → duplicate → review
    assert main(["--datos", datos, "--mis-nifs", own, "procesar", str(f)]) == 0
    assert "duplicado" in capsys.readouterr().out
    csvp = tmp_path / "x.csv"
    assert main(["--datos", datos, "exportar", "--salida", str(csvp)]) == 0
    lines = csvp.read_text(encoding="utf-8").lstrip("﻿").splitlines()
    assert lines[0].startswith("id;estado;fecha;numero") and len(lines) == 2
    assert ";278,30;" in lines[1] and ";230,00;" in lines[1]
    assert main(["--datos", datos, "revision"]) == 0
    assert "duplicado" in capsys.readouterr().out
    assert main(["--datos", datos, "corregir", "2", "descartar=true"]) == 0


def test_cli_refuses_public_bind():
    assert main(["servir", "--host", "0.0.0.0"]) == 2


def test_cli_watch_once(tmp_path, factura_txt):
    text, em, own = factura_txt
    base = tmp_path / "buzon"
    (base / "entrada").mkdir(parents=True)
    (base / "entrada" / "a.txt").write_text(text, encoding="utf-8")
    (base / "entrada" / "b.docx").write_bytes(b"x")
    assert main(["--datos", str(tmp_path / "d"), "--mis-nifs", own, "vigilar", str(base), "--una-vez"]) == 0
    assert (base / "salida" / "a.txt.json").is_file()
    assert (base / "procesados" / "a.txt").is_file()
    assert (base / "errores" / "b.docx").is_file()
    assert "278,30" in (base / "salida" / "registro.csv").read_text(encoding="utf-8")


def test_api_happy_path(tmp_path, factura_txt):
    text, em, own = factura_txt
    app = create_app(Config(mis_nifs=[own], datos_dir=tmp_path / "d"))
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    s = c.get("/v1/salud").json()
    assert s["estado"] == "ok" and ".pdf" in s["formatos"]
    r = c.post("/v1/texto", json={"texto": text, "nombre": "fra.txt"})
    assert r.status_code == 200
    body = r.json()
    assert body["resultado"]["total"] == 278.3 and body["estado"] == "ok"
    r = c.post("/v1/documentos", files={"archivo": ("tampered.txt", text.replace("278,30", "280,30").encode(), "text/plain")})
    assert r.status_code == 200 and r.json()["estado"] == "revision"
    doc_id = r.json()["id"]
    assert [x["id"] for x in c.get("/v1/revision").json()] == [doc_id]
    r = c.post(f"/v1/documentos/{doc_id}/correccion", json={"campos": {"total": 278.3, "categoria": "suministros"}})
    assert r.status_code == 200 and r.json()["estado"] == "corregido"
    assert r.json()["final"]["categoria"] == "suministros"
    csv = c.get("/v1/exportar.csv").text
    assert csv.count("\r\n") == 3  # header + 2 docs (ok + corregido)
    libro = c.get("/v1/exportar/libro-recibidas.csv").text.lstrip("\ufeff").splitlines()
    assert libro[0].startswith("ejercicio;periodo;fecha_expedicion") and len(libro) == 3
    assert libro[1].startswith("2026;1T;2026-03-14;F-2026-0042;completa;ES;" + em)
    assert c.get("/v1/exportar/libro-expedidas.csv").text.lstrip("\ufeff").count("\r\n") == 1  # header only
    assert c.get("/v1/exportar/libro-otro.csv").status_code == 404
    tpl = {"filas": "factura", "formato_fecha": "%d/%m/%Y", "columnas": [{"nombre": "F", "campo": "fecha"}, {"nombre": "T", "campo": "total"}]}
    assert c.post("/v1/exportar/plantilla.csv", json=tpl).text.lstrip("\ufeff").splitlines()[1] == "14/03/2026;278,30"
    assert c.post("/v1/exportar/plantilla.csv", json={"columnas": []}).status_code == 422
    js = c.get("/v1/exportar.json").json()
    assert len(js["documentos"]) == 2
    # supplier memory: next invoice from same NIF gets the corrected category
    r = c.post("/v1/texto", json={"texto": text.replace("F-2026-0042", "F-2026-0043")})
    assert r.json()["resultado"]["categoria"] == "suministros"
    assert r.json()["resultado"]["fuente_categoria"] == "memoria_proveedor"
    assert c.post("/v1/documentos", files={"archivo": ("x.docx", b"abc", "application/octet-stream")}).status_code == 422


def test_api_key_required_when_configured(tmp_path):
    app = create_app(Config(datos_dir=tmp_path / "d", api_key="secreto-de-prueba"))
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    assert c.post("/v1/texto", json={"texto": "hola"}).status_code == 401
    assert c.post("/v1/texto", json={"texto": "hola"}, headers={"X-Api-Key": "secreto-de-prueba"}).status_code == 200


def test_home_page_and_categories(tmp_path):
    c = TestClient(create_app(Config(datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    r = c.get("/")
    assert r.status_code == 200 and "FacturaLocal" in r.text and "Revisión" in r.text
    cats = c.get("/v1/categorias").json()
    assert {"categoria": "suministros", "cuenta_pgc_sugerida": "628"} in cats


def test_resumen(tmp_path, factura_txt, capsys):
    text, em, own = factura_txt
    datos = str(tmp_path / "d")
    f = tmp_path / "f.txt"
    f.write_text(text, encoding="utf-8")
    assert main(["--datos", datos, "--mis-nifs", own, "procesar", str(f)]) == 0
    capsys.readouterr()
    assert main(["--datos", datos, "resumen", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["gastos"]["base"] == 230.0 and r["gastos"]["iva"] == 48.3
    assert r["iva_por_tipo"]["gasto"]["21%"]["cuota"] == 48.3
    assert "gestor" in r["aviso"]


def test_supplier_name_memory_and_terceros(tmp_path, factura_txt):
    text, em, own = factura_txt
    c = TestClient(create_app(Config(mis_nifs=[own], datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    r = c.post("/v1/texto", json={"texto": text}).json()
    c.post(f"/v1/documentos/{r['id']}/correccion", json={"campos": {"emisor.nombre": "Fontanería Mistral, S.L."}})
    r2 = c.post("/v1/texto", json={"texto": text.replace("F-2026-0042", "F-2026-0077")}).json()
    assert r2["resultado"]["emisor"]["nombre"] == "Fontanería Mistral, S.L."
    assert r2["resultado"]["nombre_emisor_fuente"] == "memoria_proveedor"
    t = c.get("/v1/exportar/terceros.csv").text.lstrip("﻿").splitlines()
    assert t[0] == "tipo;nif;nif_pais;nombre;facturas;total;categoria_habitual;cuenta_grupo"
    assert t[1].startswith(f"proveedor;{em};ES;Fontanería Mistral, S.L.;2;556,60;") and t[1].endswith(";400")


def test_api_rejects_foreign_host_and_origin(tmp_path):
    from fastapi.testclient import TestClient

    from facturalocal.api import create_app
    from facturalocal.config import Config

    app = create_app(Config(datos_dir=tmp_path / "d"))
    ok = TestClient(app, base_url="http://127.0.0.1:8765")
    assert ok.get("/v1/salud").status_code == 200
    assert TestClient(app, base_url="http://localhost:8765").get("/v1/salud").status_code == 200
    assert TestClient(app, base_url="http://[::1]:8765").get("/v1/salud").status_code == 200
    # DNS rebinding: the browser sends the attacker's host name
    assert TestClient(app, base_url="http://evil.example:8765").get("/v1/documentos").status_code == 403
    # another website posting from the user's browser
    r = ok.post("/v1/texto", json={"texto": "FACTURA 1"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert ok.post("/v1/texto", json={"texto": "  \n "}).status_code == 400
    assert ok.get("/v1/salud", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 200
    assert ok.get("/v1/salud", headers={"Origin": "null"}).status_code == 403


def test_watch_skips_downloads_in_progress_and_survives_bad_files(tmp_path, factura_txt):
    from facturalocal.service import Service
    from facturalocal.watch import Watcher

    text, em, own = factura_txt
    base = tmp_path / "buzon"
    (base / "entrada").mkdir(parents=True)
    for n in ("factura.pdf.crdownload", "factura.pdf.part", "~$nota.docx", "copia.tmp"):
        (base / "entrada" / n).write_bytes(b"%PDF-1.4 a medias")
    (base / "entrada" / "a.txt").write_text(text, encoding="utf-8")
    (base / "entrada" / "b.txt").write_text(text.replace("F-2026", "G-2026"), encoding="utf-8")
    svc = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d"))
    real = svc.process_any

    def flaky(data, name, *a, **k):
        if name == "a.txt":
            raise ValueError("fallo inesperado")
        return real(data, name, *a, **k)

    svc.process_any = flaky
    w = Watcher(svc, base, log=lambda *_: None)
    w.scan_once(wait_stable=False)
    left = sorted(p.name for p in (base / "entrada").iterdir())
    assert left == sorted(["factura.pdf.crdownload", "factura.pdf.part", "~$nota.docx", "copia.tmp"])
    assert (base / "errores" / "a.txt").is_file() and "inesperado" in (base / "errores" / "a.txt.error.txt").read_text()
    assert (base / "salida" / "b.txt.json").is_file()


def test_rejected_but_invoice_like_can_be_confirmed_and_exported(tmp_path):
    from fastapi.testclient import TestClient

    from facturalocal.api import create_app
    from facturalocal.nif import cif_control

    d, _ = cif_control("B", "1734567")
    nif = f"B1734567{d}"
    text = (f"PRESUPUESTO\nEMPRESA X SL  NIF {nif}\nNº: P-2026-14\nFecha 01/11/2026\n"
            "Base imponible 100,00\nIVA 21% 21,00\nTotal 121,00\n")
    c = TestClient(create_app(Config(datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    r = c.post("/v1/texto", json={"texto": text}).json()
    res = r["resultado"]
    assert res["es_factura"] is False and "parece_factura" in res["motivos_revision"]
    sug = res["sugerencia_factura"]
    assert sug["total"] == 121.0 and sug["emisor"]["nif"] == nif
    assert any(x["id"] == r["id"] for x in c.get("/v1/revision").json())
    assert "P-2026-14" not in c.get("/v1/exportar.csv").text
    campos = {"emisor.nombre": sug["emisor"]["nombre"], "emisor.nif": nif, "numero": sug["numero"], "fecha": sug["fecha"],
              "base_imponible": 100.0, "cuota_iva": 21.0, "total": 121.0, "es_factura": True, "tipo_documento": "factura",
              "direccion": sug["direccion"], "categoria": sug["categoria"], "desglose_iva": sug["desglose_iva"]}
    assert c.post(f"/v1/documentos/{r['id']}/correccion", json={"campos": campos}).status_code == 200
    assert "P-2026-14" in c.get("/v1/exportar.csv").text
    assert not any(x["id"] == r["id"] for x in c.get("/v1/revision").json())


def test_correction_es_factura_must_be_boolean(tmp_path, factura_txt):
    from fastapi.testclient import TestClient

    from facturalocal.api import create_app

    text, em, own = factura_txt
    c = TestClient(create_app(Config(mis_nifs=[own], datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    doc_id = c.post("/v1/texto", json={"texto": text}).json()["id"]
    assert c.post(f"/v1/documentos/{doc_id}/correccion", json={"campos": {"es_factura": "no"}}).status_code == 422
    assert c.post(f"/v1/documentos/{doc_id}/correccion", json={"campos": {"total": 278.3}}).status_code == 200
    assert "278,30" in c.get("/v1/exportar.csv").text  # still an invoice: es_factura untouched by other corrections
