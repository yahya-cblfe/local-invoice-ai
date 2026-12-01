"""Scanned batch PDFs: one registry entry per invoice."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from facturalocal.api import create_app
from facturalocal.config import Config
from facturalocal.segment import segment_pages

ROOT = Path(__file__).resolve().parent.parent


def _realistas(*ids):
    rows = {json.loads(x)["id"]: json.loads(x) for x in (ROOT / "eval" / "realistas2.jsonl").read_text().splitlines()}
    return [rows[i] for i in ids]


def _pdf(pages: list[str], path: Path) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    for text in pages:
        y = A4[1] - 50
        for ln in text.splitlines():
            c.setFont("Courier", 8)
            c.drawString(40, y, ln)
            y -= 11
        c.showPage()
    c.save()
    return path


A, B, C = _realistas("real2-03-saas_es", "real2-07-materiales_descuento", "real2-10-catalan_ferreteria")
CONDICIONES = "Condiciones generales de venta\nLos productos viajan por cuenta del cliente.\nPágina 2 de 2"


def test_segment_groups_continuation_pages():
    pages = [A["text"], B["text"], CONDICIONES, C["text"]]
    assert segment_pages(pages) == [[0], [1, 2], [3]]


def test_single_multipage_invoice_not_split():
    assert segment_pages([B["text"], CONDICIONES]) == [[0, 1]]


def test_api_dividir_batch_pdf(tmp_path, factura_txt):
    pdf = _pdf([A["text"], B["text"], CONDICIONES, C["text"]], tmp_path / "lote.pdf")
    c = TestClient(create_app(Config(mis_nifs=A["truth"]["_meta"]["mis_nifs"], datos_dir=tmp_path / "d")), base_url="http://127.0.0.1:8765")
    r = c.post("/v1/documentos?dividir=true", files={"archivo": ("lote.pdf", pdf.read_bytes(), "application/pdf")})
    assert r.status_code == 200
    docs = r.json()["documentos"]
    assert [d["resultado"]["numero"] for d in docs] == ["GC-2026-118734", "MC-26-07781", "F-26/0441"]
    assert [d["resultado"]["total"] for d in docs] == [35.09, 544.5, 102.85]
    assert docs[1]["archivo"] == "lote.pdf (pág. 2-3)" and docs[1]["lote"]["documentos"] == 3
    assert not any("duplicado" in d["resultado"]["motivos_revision"] for d in docs)
    # the original batch file is kept once and every split document points to it with its pages
    o = c.get(f"/v1/documentos/{docs[1]['id']}/original")
    assert o.status_code == 200 and o.content == pdf.read_bytes() and o.headers["content-type"] == "application/pdf"
    assert docs[1]["resultado"]["procesado"]["original"]["paginas"] == "2-3"
    assert c.get("/v1/documentos/9999/original").status_code == 404
    # without dividir: one document, as before
    r = c.post("/v1/documentos", files={"archivo": ("lote2.pdf", pdf.read_bytes(), "application/pdf")})
    assert "resultado" in r.json()


def test_watch_folder_dividir(tmp_path):
    from facturalocal.cli import main

    base = tmp_path / "buzon"
    (base / "entrada").mkdir(parents=True)
    _pdf([A["text"], C["text"]], base / "entrada" / "escaneo.pdf")
    own = A["truth"]["_meta"]["mis_nifs"][0]
    assert main(["--datos", str(tmp_path / "d"), "--mis-nifs", own, "vigilar", str(base), "--una-vez", "--dividir"]) == 0
    out = json.loads((base / "salida" / "escaneo.pdf.json").read_text())
    assert len(out["documentos"]) == 2
    reg = (base / "salida" / "registro.csv").read_text(encoding="utf-8")
    assert "GC-2026-118734" in reg and "F-26/0441" in reg


def test_second_total_starts_new_invoice_unless_continuation():
    from facturalocal.nif import cif_control
    from facturalocal.segment import segment_pages

    d, _ = cif_control("B", "1734567")
    nif = f"B1734567{d}"

    def page(num: str) -> str:
        return (f"ASSESSORIA X, S.L.\nNIF {nif}\nFACTURA\nNÚMERO {num}\nFECHA 31/10/2026\n"
                "Base imponible 90,00\nIVA 21% 18,90\nTOTAL 108,90\n")

    # same supplier twice in a row; OCR could not read the first number
    assert segment_pages([page("......:.:.."), page("26/1044"), page("26/1045")]) == [[0], [1], [2]]
    # a real two-page invoice: page 2 continues ('Suma anterior') and carries the final total
    p1 = (f"DISTRIBUCIONES X, S.L. CIF {nif}\nFACTURA Nº D-1 FECHA 06/11/2026\nArtículo A 120,00\n"
          "SUMA Y SIGUE 450,00\nTotal página 450,00\nPágina 1/2\n")
    p2 = "FACTURA Nº D-1 (continuación) Página 2/2\nSUMA ANTERIOR 450,00\nBase imponible 612,40\nIVA 21% 128,60\nTOTAL 741,00\n"
    assert segment_pages([p1, p2, page("26/2000")]) == [[0, 1], [2]]


def test_segmentation_review_scenarios():
    from facturalocal.nif import cif_control
    from facturalocal.segment import segment_pages

    d, _ = cif_control("B", "1734567")
    nif = f"B1734567{d}"

    def page(num: str, extra: str = "") -> str:
        return (f"ASSESSORIA X, S.L.\nNIF {nif}\nFACTURA\nNÚMERO {num}\nFECHA 31/10/2026\n"
                f"Base imponible 90,00\nIVA 21% 18,90\nTOTAL 108,90\n{extra}")

    # 'Página 1 de 1' on single-page invoices is not a continuation mark
    assert segment_pages([page("......", "Página 1 de 1\n"), page("26/1044", "Página 1 de 1\n"),
                          page("26/1045", "Página 1 de 1\n")]) == [[0], [1], [2]]
    # original + copy of the same invoice (number unread on both) stay together
    assert segment_pages([page("......"), page("......", "COPIA\n"), page("26/1046"), page("26/1047")]) == [[0, 1], [2], [3]]
    # 'Total página' on page 1 is not a final total
    p1 = f"DISTRIBUCIONES X, S.L. CIF {nif}\nFACTURA Nº D-9 FECHA 06/11/2026\nArtículo A 450,00\nTotal página 450,00\n"
    p2 = f"DISTRIBUCIONES X, S.L. CIF {nif}\nFACTURA\nBase imponible 612,40\nIVA 21% 128,60\nTOTAL 741,00\n"
    assert segment_pages([p1, p2, page("26/3000")]) == [[0, 1], [2]]
