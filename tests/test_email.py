"""Saved e-mails (.eml): each PDF/image attachment is a document; body when there is none."""
import json
from email.message import EmailMessage
from pathlib import Path

from fastapi.testclient import TestClient

from facturalocal.api import create_app
from facturalocal.cli import main
from facturalocal.config import Config

ROOT = Path(__file__).resolve().parent.parent


def _eml(body: str, attachments: list[tuple[str, bytes, str]]) -> bytes:
    m = EmailMessage()
    m["From"] = "facturacion@proveedor.example"
    m["To"] = "admin@cliente.example"
    m["Subject"] = "Su factura"
    m.set_content(body)
    for name, data, mime in attachments:
        maintype, subtype = mime.split("/")
        m.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return m.as_bytes()


def test_eml_attachments_and_body(tmp_path, factura_txt, capsys):
    text, em, own = factura_txt
    pdf = (ROOT / "samples" / "01_factura_fontaneria.pdf").read_bytes()
    logo = b"\x89PNG\r\n\x1a\n" + b"0" * 100  # tiny signature image: ignored
    eml = _eml("Adjuntamos la factura.\nSaludos", [("factura.pdf", pdf, "application/pdf"), ("logo.png", logo, "image/png")])
    c = TestClient(create_app(Config(mis_nifs=[own], datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    r = c.post("/v1/documentos", files={"archivo": ("correo.eml", eml, "message/rfc822")}).json()
    assert r["archivo"] == "correo.eml › factura.pdf" and r["resultado"]["es_factura"]
    # two attachments → list
    eml2 = _eml("x", [("a.pdf", pdf, "application/pdf"), ("b.txt", text.encode(), "text/plain")])
    r = c.post("/v1/documentos", files={"archivo": ("dos.eml", eml2, "message/rfc822")}).json()
    assert [d["archivo"] for d in r["documentos"]] == ["dos.eml › a.pdf", "dos.eml › b.txt"]
    # invoice in the body, no attachment
    f = tmp_path / "cuerpo.eml"
    f.write_bytes(_eml(text, []))
    assert main(["--datos", str(tmp_path / "d2"), "--mis-nifs", own, "procesar", str(f), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["resultado"]["total"] == 278.3
