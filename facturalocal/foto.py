"""Phone-photo clean-up before OCR (pure Pillow, no numpy).

A page photographed on a desk has a darker background around it and uneven light (a gradient across the page,
the shadow of the hand or the phone). Tesseract binarises with one global threshold, so the shaded half of the
page turns into black blotches. When — and only when — a darker frame around a brighter page is detected, this
module crops to the page and divides the image by an estimate of the light falling on the paper. Scans and
screenshots (white or near-white borders) are returned untouched, so their OCR text does not change.
"""
from __future__ import annotations

from PIL import Image, ImageFilter, ImageMath, ImageStat

THUMB = 240  # px, long side of the analysis thumbnail


def _median(im: Image.Image, box) -> float:
    return ImageStat.Stat(im.crop(box)).median[0]


def fondo_detectado(gray: Image.Image) -> tuple[bool, Image.Image, float, float]:
    """(page-on-background?, thumbnail, border median, centre median)."""
    s = THUMB / max(gray.size)
    th = gray.resize((max(8, int(gray.width * s)), max(8, int(gray.height * s))), Image.BILINEAR)
    w, h = th.size
    b = max(2, int(min(w, h) * 0.025))
    borde = [_median(th, bx) for bx in ((0, 0, w, b), (0, h - b, w, h), (0, 0, b, h), (w - b, 0, w, h))]
    centro = _median(th, (int(w * 0.25), int(h * 0.25), int(w * 0.75), int(h * 0.75)))
    # at least three of the four borders clearly darker than the page centre; a white scan border never is
    oscuros = sum(1 for m in borde if m < centro - 45 and m < 170)
    return oscuros >= 3, th, sorted(borde)[1], centro


def _recorte(th: Image.Image, umbral: float) -> tuple[int, int, int, int] | None:
    """Bounding box (thumbnail coords) of the bright page: rows/columns mostly above the threshold."""
    w, h = th.size
    px = th.load()
    mask = [[px[x, y] > umbral for x in range(w)] for y in range(h)]
    filas = [y for y in range(h) if sum(mask[y]) > 0.35 * w]
    cols = [x for x in range(w) if sum(mask[y][x] for y in range(h)) > 0.35 * h]
    if not filas or not cols:
        return None
    x0, x1, y0, y1 = cols[0], cols[-1] + 1, filas[0], filas[-1] + 1
    if (x1 - x0) < 0.3 * w or (y1 - y0) < 0.3 * h:
        return None
    return x0, y0, x1, y1


def aplanar_luz(gray: Image.Image) -> Image.Image:
    """Divide by a smooth estimate of the paper brightness (max filter removes the text, blur smooths)."""
    k = max(1, max(gray.size) // 160)
    small = gray.resize((max(4, gray.width // k), max(4, gray.height // k)), Image.BILINEAR)
    small = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(4))
    fondo = small.resize(gray.size, Image.BILINEAR)
    out = ImageMath.lambda_eval(lambda a: a["min"](a["float"](a["g"]) * 250.0 / (a["float"](a["f"]) + 1.0), 255.0),
                                g=gray, f=fondo)
    return out.convert("L")


def angulo_texto(gray: Image.Image, maximo: float = 5.0, paso: float = 0.25) -> float:
    """Skew angle (degrees, for Image.rotate) maximising the variance of the row profile of the dark pixels."""
    w0, h0 = gray.size  # inner region only: table strips left at the page edges would dominate the profile
    gray = gray.crop((int(w0 * 0.08), int(h0 * 0.06), int(w0 * 0.92), int(h0 * 0.94)))
    s = 800 / max(gray.size)
    th = gray.resize((max(8, int(gray.width * s)), max(8, int(gray.height * s))), Image.BILINEAR)
    tinta = th.point(lambda v: 255 if v < 150 else 0)  # text pixels = 255
    mejor, mejor_v = 0.0, -1.0
    n = int(maximo / paso)
    for k in range(-n, n + 1):
        a = k * paso
        r = tinta.rotate(a, resample=Image.NEAREST, fillcolor=0) if a else tinta
        w, h = r.size
        filas = [sum(r.crop((0, y, w, y + 1)).getdata()) / 255 for y in range(h)]
        m = sum(filas) / h
        v = sum((f - m) ** 2 for f in filas) / h
        if v > mejor_v * 1.002 or (v >= mejor_v * 0.998 and abs(a) < abs(mejor)):  # near-ties → closest to 0
            mejor, mejor_v = a, v
    return mejor


def limpiar_foto(gray: Image.Image) -> tuple[Image.Image, bool]:
    """Return (image for OCR, True if the photo clean-up was applied). `gray` must be mode L."""
    ok, th, borde, centro = fondo_detectado(gray)
    if not ok:
        return gray, False
    caja = _recorte(th, (borde + centro) / 2)
    if caja is not None:
        sx, sy = gray.width / th.width, gray.height / th.height
        x0, y0, x1, y1 = caja
        gray = gray.crop((int(x0 * sx), int(y0 * sy), int(x1 * sx), int(y1 * sy)))
    # Tried and measured worse on photo set 1: whitening the table left outside the page mask (78 → 50 % all-key)
    # and clipping the paper to pure white (78 → 76 %).
    gray = aplanar_luz(gray)
    a = angulo_texto(gray)
    if abs(a) >= 0.5:
        gray = gray.rotate(a, resample=Image.BICUBIC, expand=True, fillcolor=255)
    return gray, True
