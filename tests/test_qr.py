"""Fiscal QR (VeriFactu / TicketBAI): parsing, cross-check and real decoding of an image."""
import datetime as dt
import shutil
import subprocess

import pytest

from facturalocal import qr as QR
from facturalocal.config import Config
from facturalocal.pipeline import Pipeline

TODAY = dt.date(2026, 11, 25)


def _url(nif, num, fecha, importe):
    from urllib.parse import quote
    return (f"https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR?nif={nif}&numserie={quote(num, safe='')}"
            f"&fecha={fecha}&importe={importe}")


def test_parse_verifactu_and_ticketbai():
    q = QR.parse(_url("B66123459", "F-2026/0042", "14-03-2026", "278.30"))
    assert {k: q[k] for k in ("sistema", "nif", "numero", "fecha", "total")} == {
        "sistema": "verifactu", "nif": "B66123459", "numero": "F-2026/0042", "fecha": "2026-03-14", "total": 278.3}
    t = QR.parse("https://batuz.eus/QRTBAI/?id=TBAI-B66123459-140326-btFpwP8dcLGAF-237&s=A&nf=0042&i=278.30&cr=007")
    assert t["sistema"] == "ticketbai" and t["nif"] == "B66123459" and t["fecha"] == "2026-03-14" and t["total"] == 278.3
    assert t["numero"] == "A0042"
    assert QR.parse("https://example.com/?nif=B66123459&importe=1") is None


def _pipe():
    return Pipeline(Config(modo="reglas"))


def test_qr_confirms_fills_and_flags(factura_txt):
    text, em, own = factura_txt
    ok = _pipe().process_text(text, [own], TODAY, qr_codes=[_url(em, "F-2026-0042", "14-03-2026", "278.30")])
    chk = next(c for c in ok["validaciones"] if c["regla"] == "qr_fiscal")
    assert chk["ok"] and ok["confianza_campos"]["total"] == 0.99 and not ok["requiere_revision"]
    # the printed number is unreadable: the QR fills it
    nonum = text.replace("Nº Factura: F-2026-0042", "")
    d = _pipe().process_text(nonum, [own], TODAY, qr_codes=[_url(em, "F-2026-0042", "14-03-2026", "278.30")])
    assert d["numero"] == "F-2026-0042" and "completado desde el QR" in next(
        c for c in d["validaciones"] if c["regla"] == "qr_fiscal")["detalle"]
    # QR total differs from what was read → review
    bad = _pipe().process_text(text, [own], TODAY, qr_codes=[_url(em, "F-2026-0042", "14-03-2026", "287.30")])
    assert bad["requiere_revision"] and "qr_fiscal" in bad["motivos_revision"]


@pytest.mark.skipif(not (shutil.which("zbarimg") and shutil.which("qrencode")), reason="zbar / qrencode no instalados")
def test_qr_decoded_from_image(tmp_path, factura_txt):
    import random

    from PIL import Image

    from facturalocal.service import Service
    from facturalocal.synth.render import render_pdf, render_png

    text, em, own = factura_txt
    url = _url(em, "F-2026-0042", "14-03-2026", "278.30")
    subprocess.run(["qrencode", "-o", str(tmp_path / "qr.png"), "-s", "6", url], check=True)
    render_pdf(text, tmp_path / "f.pdf", random.Random(1))
    render_png(tmp_path / "f.pdf", tmp_path / "f.png", random.Random(1), dpi=150)
    page, code = Image.open(tmp_path / "f.png").convert("RGB"), Image.open(tmp_path / "qr.png").convert("RGBA").convert("RGB")
    page.paste(code, (page.width - code.width - 60, page.height - code.height - 60))
    page.save(tmp_path / "con_qr.png")
    out = Service(Config(mis_nifs=[own], datos_dir=tmp_path / "d")).process_path(tmp_path / "con_qr.png")
    assert out["resultado"]["qr_fiscal"]["sistema"] == "verifactu"
    assert next(c for c in out["resultado"]["validaciones"] if c["regla"] == "qr_fiscal")["ok"]
