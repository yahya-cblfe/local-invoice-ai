"""Gestorías: several clients, each with its own registry and NIFs."""
import json

from fastapi.testclient import TestClient

from facturalocal.api import create_app
from facturalocal.cli import main
from facturalocal.config import Config


def test_clientes_cli_and_watch(tmp_path, factura_txt, capsys):
    text, em, own = factura_txt
    d = str(tmp_path / "d")
    assert main(["--datos", d, "clientes", "alta", "serveis-tramuntana", "--nombre", "Serveis Tramuntana", "--nifs", own]) == 0
    assert main(["--datos", d, "clientes", "alta", "Mal ID", "--nombre", "x"]) == 2
    assert main(["--datos", d, "clientes", "alta", "otro", "--nombre", "Otro", "--nifs", "B12345678"]) == 2  # bad checksum
    capsys.readouterr()
    assert main(["--datos", d, "clientes"]) == 0
    assert "serveis-tramuntana" in capsys.readouterr().out
    f = tmp_path / "f.txt"
    f.write_text(text, encoding="utf-8")
    # the client's NIF comes from its profile: the invoice is an expense without passing --mis-nifs
    assert main(["--datos", d, "--cliente", "serveis-tramuntana", "procesar", str(f), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["resultado"]["direccion"] == "gasto" and out["resultado"]["receptor"]["nif"] == own
    assert (tmp_path / "d" / "clientes" / "serveis-tramuntana" / "registro.sqlite").is_file()
    assert main(["--datos", d, "--cliente", "nadie", "revision"]) == 2
    # per-client inboxes
    inbox = tmp_path / "buzones" / "serveis-tramuntana" / "entrada"
    inbox.mkdir(parents=True)
    (inbox / "g.txt").write_text(text.replace("F-2026-0042", "F-2026-0050"), encoding="utf-8")
    assert main(["--datos", d, "vigilar", str(tmp_path / "buzones"), "--clientes", "--una-vez"]) == 0
    assert (tmp_path / "buzones" / "serveis-tramuntana" / "salida" / "g.txt.json").is_file()


def test_clientes_api_isolation(tmp_path, factura_txt):
    text, em, own = factura_txt
    c = TestClient(create_app(Config(datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    assert c.post("/v1/clientes", json={"cliente": "a", "nombre": "A", "nifs": [own]}).status_code == 200
    assert c.post("/v1/clientes", json={"cliente": "b", "nombre": "B", "nifs": []}).status_code == 200
    assert c.post("/v1/clientes", json={"cliente": "../x", "nombre": "X"}).status_code == 422
    r = c.post("/v1/texto", json={"texto": text}, headers={"X-Cliente": "a"}).json()
    assert r["resultado"]["direccion"] == "gasto"
    assert len(c.get("/v1/documentos", headers={"X-Cliente": "a"}).json()) == 1
    assert c.get("/v1/documentos", headers={"X-Cliente": "b"}).json() == []
    assert c.get("/v1/documentos").json() == []  # default registry untouched
    assert c.get("/v1/exportar.csv?cliente=a").text.count("\r\n") == 2
    assert c.get("/v1/documentos", headers={"X-Cliente": "zzz"}).status_code == 404
    assert [x["cliente"] for x in c.get("/v1/clientes").json()] == ["a", "b"]


def test_backup_zip_restores(tmp_path, factura_txt, capsys):
    import zipfile

    text, em, own = factura_txt
    d = tmp_path / "d"
    f = tmp_path / "f.txt"
    f.write_text(text, encoding="utf-8")
    assert main(["--datos", str(d), "clientes", "alta", "c1", "--nombre", "C1", "--nifs", own]) == 0
    assert main(["--datos", str(d), "--cliente", "c1", "procesar", str(f)]) == 0
    assert main(["--datos", str(d), "procesar", str(f)]) == 0
    z = tmp_path / "copia.zip"
    assert main(["--datos", str(d), "copia", "--salida", str(z)]) == 0
    names = zipfile.ZipFile(z).namelist()
    assert "registro.sqlite" in names and "clientes/c1/registro.sqlite" in names and "clientes/c1/cliente.json" in names
    r = tmp_path / "restaurado"
    zipfile.ZipFile(z).extractall(r)
    capsys.readouterr()
    assert main(["--datos", str(r), "--cliente", "c1", "exportar"]) == 0
    assert "278,30" in capsys.readouterr().out


def test_role_contradiction_flags_swapped_parties(tmp_path, factura_txt):
    from facturalocal.config import Config
    from facturalocal.service import Service

    text, em, own = factura_txt
    svc = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d"))
    first = svc.process_text(text, "proveedor.txt")["resultado"]
    assert first["direccion"] == "gasto" and "rol_contradictorio" not in first["motivos_revision"]
    # same two companies, but now read as an invoice WE issued to that supplier (what a swap looks like)
    swapped = text.replace(em, "TMPNIF").replace(own, em).replace("TMPNIF", own).replace("F-2026", "Z-2026")
    res = svc.process_text(swapped, "intercambiada.txt")["resultado"]
    assert res["direccion"] == "ingreso"
    assert "rol_contradictorio" in res["motivos_revision"] and res["requiere_revision"]


def test_role_check_uses_corrected_values(tmp_path, factura_txt):
    from facturalocal.config import Config
    from facturalocal.service import Service

    text, em, own = factura_txt
    svc = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d"))
    swapped = text.replace(em, "TMPNIF").replace(own, em).replace("TMPNIF", own)
    first = svc.process_text(swapped, "leida_al_reves.txt")  # misread: our expense booked as income to `em`
    assert first["resultado"]["direccion"] == "ingreso"
    svc.store.correct(first["id"], {"direccion": "gasto", "emisor.nif": em, "receptor.nif": own})
    res = svc.process_text(text.replace("F-2026", "N-2026"), "nueva.txt")["resultado"]
    assert res["direccion"] == "gasto" and "rol_contradictorio" not in res["motivos_revision"]
