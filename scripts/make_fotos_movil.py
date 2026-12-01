#!/usr/bin/env python3
"""Hand-written realistic sets photographed 'with a phone' (not scanned): the page lies on a darker table, seen at an
angle (perspective), with uneven light (a gradient plus a soft shadow), slight blur and sensor noise, saved as JPEG.
The existing scan simulation only rotates, blurs and speckles a white page; real tickets photographed on a desk
also have shadows and background. Images → data/<nombre>/ (not committed); OCR text + truth → eval/<nombre>.jsonl.
  nice -n 10 .venv/bin/python scripts/make_fotos_movil.py --conjuntos realistas,realistas2,realistas3,realistas4,realistas5 \
      --nombre fotos_movil --semilla 51
"""
import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.synth.generate import read_jsonl, write_jsonl  # noqa: E402
from facturalocal.synth.render import render_pdf  # noqa: E402


def _solve(a, b):
    """Gaussian elimination for the 8x8 perspective system (no numpy in the runtime venv)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def perspective_coeffs(dst, src):
    """Coefficients for Image.transform(PERSPECTIVE): maps output points `dst` to input points `src`."""
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return _solve(a, b)


def photo(page: Image.Image, rng: random.Random) -> Image.Image:
    page = page.convert("RGB")
    w, h = page.size
    # warm paper tint
    page = Image.eval(page, lambda v: int(v * 0.96))
    mx, my = int(w * rng.uniform(0.06, 0.14)), int(h * rng.uniform(0.05, 0.10))
    W, H = w + 2 * mx, h + 2 * my
    base = (rng.randint(60, 120), rng.randint(45, 90), rng.randint(30, 70))  # table
    canvas = Image.new("RGB", (W, H), base)
    noise = Image.effect_noise((W, H), 25).convert("RGB")
    canvas = Image.blend(canvas, noise, 0.15)
    # the page corners land somewhere around the centre, seen at an angle
    j = lambda s: rng.uniform(-s, s)  # noqa: E731
    k = 0.045
    quad = [(mx + j(w * k), my + j(h * k)), (mx + w + j(w * k), my + j(h * k)),
            (mx + w + j(w * k), my + h + j(h * k)), (mx + j(w * k), my + h + j(h * k))]
    coeffs = perspective_coeffs(quad, [(0, 0), (w, 0), (w, h), (0, h)])
    warped = page.transform((W, H), Image.PERSPECTIVE, coeffs, Image.BICUBIC, fillcolor=(0, 0, 0))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(quad, fill=255)
    canvas.paste(warped, (0, 0), mask)
    # uneven light: linear gradient at a random angle (built small, then resized) + a soft shadow (hand / phone)
    ang, lo = rng.uniform(0, 2 * math.pi), rng.uniform(0.45, 0.72)
    dx, dy = math.cos(ang), math.sin(ang)
    g = Image.new("L", (64, 64))
    span = abs(dx) * 63 + abs(dy) * 63 or 1
    g.putdata([int(255 * (lo + (1 - lo) * ((x * dx + y * dy - min(0, dx * 63) - min(0, dy * 63)) / span)))
               for y in range(64) for x in range(64)])
    g = g.resize((W, H), Image.BILINEAR)
    sh = Image.new("L", (W, H), 255)
    cx, cy, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.15, 0.35) * W
    ImageDraw.Draw(sh).ellipse((cx - r, cy - r * 0.7, cx + r, cy + r * 0.7), fill=int(255 * rng.uniform(0.55, 0.8)))
    sh = sh.filter(ImageFilter.GaussianBlur(r * 0.35))
    from PIL import ImageChops
    lit = ImageChops.multiply(canvas, Image.merge("RGB", [g] * 3))
    lit = ImageChops.multiply(lit, Image.merge("RGB", [sh] * 3))
    lit = lit.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.1)))
    lit = Image.blend(lit, Image.effect_noise((W, H), 40).convert("RGB"), 0.04)
    return lit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conjuntos", default="realistas,realistas2,realistas3,realistas4,realistas5")
    ap.add_argument("--nombre", default="fotos_movil")
    ap.add_argument("--semilla", type=int, default=51)
    ap.add_argument("--dpi", type=int, default=170)
    a = ap.parse_args()
    out = ROOT / "data" / a.nombre
    out.mkdir(parents=True, exist_ok=True)
    tess = Config.from_env(modo="reglas").tessdata
    rng = random.Random(a.semilla)
    rows = []
    for f in [ROOT / "eval" / f"{c}.jsonl" for c in a.conjuntos.split(",")]:
        for r in read_jsonl(f):
            texts = []
            with tempfile.TemporaryDirectory() as td:  # one photo per page, as a person would take them
                pdf = Path(td) / "p.pdf"
                render_pdf(r["text"], pdf, rng)
                subprocess.run(["pdftoppm", "-r", str(a.dpi), "-png", str(pdf), f"{td}/p"], check=True, capture_output=True)
                for k, pg in enumerate(sorted(Path(td).glob("p-*.png")), 1):
                    p = out / f"{r['id']}_p{k}.jpg"
                    photo(Image.open(pg), rng).save(p, quality=rng.randint(70, 90))
                    texts.append(ingest_path(p, tess).text)
                    print(p.name, flush=True)
            rows.append({"id": r["id"] + ".jpg", "text": "\n".join(texts), "truth": r["truth"]})
    write_jsonl(rows, ROOT / "eval" / f"{a.nombre}.jsonl")
    print(f"{len(rows)} documentos → eval/{a.nombre}.jsonl")


if __name__ == "__main__":
    main()
