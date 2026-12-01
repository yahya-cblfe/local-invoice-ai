"""Phone-photo clean-up: gated on a darker background (scans untouched), crop, light flattening, deskew."""
import random
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from facturalocal.foto import angulo_texto, fondo_detectado, limpiar_foto  # noqa: E402

LINEAS = ["TALLER FICTICIO, S.L.   NIF B17563420", "FACTURA Nº F-2026-0042", "Fecha: 12/11/2026",
          "Base imponible        100,00", "IVA 21%                21,00", "TOTAL                 121,00"] * 4


def _pagina(w=850, h=1100) -> Image.Image:
    im = Image.new("L", (w, h), 245)
    d = ImageDraw.Draw(im)
    for i, t in enumerate(LINEAS):
        d.text((70, 80 + i * 38), t, fill=20, font_size=22)
    return im


def test_escaneo_blanco_no_se_toca():
    pag = _pagina()
    out, aplicado = limpiar_foto(pag)
    assert aplicado is False and out is pag


def test_foto_en_mesa_se_detecta_y_recorta():
    from make_fotos_movil import photo
    foto = photo(_pagina().convert("RGB"), random.Random(3)).convert("L")
    assert fondo_detectado(foto)[0]
    out, aplicado = limpiar_foto(foto)
    assert aplicado
    assert out.width < foto.width  # table cropped away (deskew may add a thin white margin, never the full table)


def test_foto_con_sombra_queda_clara():
    """After flattening, the paper under a shadow is light again (median of the page close to white)."""
    from PIL import ImageStat
    from make_fotos_movil import photo
    foto = photo(_pagina().convert("RGB"), random.Random(11)).convert("L")
    out, _ = limpiar_foto(foto)
    w, h = out.size
    assert ImageStat.Stat(out.crop((w // 4, h // 2, 3 * w // 4, 3 * h // 4))).median[0] > 200


@pytest.mark.parametrize("grados", [-3.0, 2.0])
def test_angulo_recupera_rotacion(grados):
    girada = _pagina().rotate(grados, expand=True, fillcolor=245)
    assert abs(angulo_texto(girada) + grados) <= 0.5


def test_pagina_recta_no_gira():
    assert angulo_texto(_pagina()) == 0.0


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract no instalado")
def test_ocr_avisa_de_foto(tmp_path):
    from make_fotos_movil import photo

    from facturalocal.ingest import ocr_image
    p = tmp_path / "foto.jpg"
    photo(_pagina().convert("RGB"), random.Random(5)).save(p, quality=85)
    _, avisos = ocr_image(p)
    assert any("foto de móvil" in a for a in avisos)
    q = tmp_path / "escaneo.png"
    _pagina().save(q)
    _, avisos = ocr_image(q)
    assert not any("foto de móvil" in a for a in avisos)
