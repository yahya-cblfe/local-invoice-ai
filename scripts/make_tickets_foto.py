#!/usr/bin/env python3
"""Thermal tickets photographed with a phone. Most expenses an autónomo photographs are narrow till receipts, not
A4 pages: a strip 58–80 mm wide, faded grey print, the paper curling (light across the width), lying on a table that
fills most of the frame, seen at an angle, with a shadow. Picks the ticket-like documents (factura simplificada or
≤ 52 characters wide) of the hand-written realistic sets; two photos per document with different conditions.
Images → data/<nombre>/ (not committed); OCR text + truth → eval/<nombre>.jsonl.
  nice -n 10 .venv/bin/python scripts/make_tickets_foto.py --nombre tickets_foto --semilla 61
  nice -n 10 .venv/bin/python scripts/make_tickets_foto.py --conjuntos ciego/realistas14,ciego/realistas15 \
      --nombre ciego/tickets --semilla 85
"""
import argparse
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont  # noqa: E402

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.synth.generate import read_jsonl, write_jsonl  # noqa: E402
from make_fotos_movil import perspective_coeffs  # noqa: E402

FUENTES = ["/usr/share/fonts/TTF/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
           "/usr/share/fonts/dejavu/DejaVuSansMono.ttf"]


def es_ticket(r) -> bool:
    w = max(len(x) for x in r["text"].splitlines())
    return r["truth"]["tipo_documento"] == "factura_simplificada" or "ticket" in r["id"] or w <= 52


def tira(text: str, rng: random.Random) -> Image.Image:
    """The ticket as printed: a narrow white strip, grey thermal ink, sometimes lighter print on one side."""
    fuente = next((f for f in FUENTES if Path(f).is_file()), None)
    size = rng.randint(22, 26)
    font = ImageFont.truetype(fuente, size) if fuente else ImageFont.load_default()
    lines = text.splitlines()
    cw = font.getbbox("M")[2]
    w = int(max(len(x) for x in lines) * cw + 2 * rng.randint(18, 40))
    lh = int(size * 1.35)
    h = len(lines) * lh + rng.randint(120, 260)
    im = Image.new("L", (w, h), rng.randint(238, 250))
    d = ImageDraw.Draw(im)
    ink = rng.randint(40, 115)  # thermal print fades
    y = rng.randint(50, 110)
    for ln in lines:
        d.text(((w - len(ln) * cw) // 2 if len(ln) < 30 else rng.randint(16, 24), y), ln, fill=ink, font=font)
        y += lh
    if rng.random() < 0.5:  # print head lighter on one side
        g = Image.linear_gradient("L").rotate(90 * rng.choice([1, -1]), expand=True).resize((w, h))
        g = g.point(lambda v: int(v * rng.uniform(0.25, 0.45)))
        im = ImageChops.add(im, g)
    return im


def foto(strip: Image.Image, rng: random.Random) -> Image.Image:
    strip = strip.convert("RGB")
    w, h = strip.size
    frac = rng.uniform(0.35, 0.6)  # share of the frame width taken by the ticket
    W = int(w / frac)
    H = max(int(h * rng.uniform(1.12, 1.3)), int(W * 1.33))
    base = rng.choice([(rng.randint(60, 120), rng.randint(45, 90), rng.randint(30, 70)),  # wood
                       (rng.randint(40, 70),) * 3,  # dark desk
                       (rng.randint(110, 150), rng.randint(115, 150), rng.randint(120, 160))])  # grey counter
    canvas = Image.blend(Image.new("RGB", (W, H), base), Image.effect_noise((W, H), 25).convert("RGB"), 0.15)
    ox, oy = (W - w) / 2 + rng.uniform(-0.12, 0.12) * W, (H - h) / 2 + rng.uniform(-0.04, 0.04) * H
    j = lambda s: rng.uniform(-s, s)  # noqa: E731
    k = 0.05
    quad = [(ox + j(w * k), oy + j(h * k * 0.4)), (ox + w + j(w * k), oy + j(h * k * 0.4)),
            (ox + w + j(w * k), oy + h + j(h * k * 0.4)), (ox + j(w * k), oy + h + j(h * k * 0.4))]
    rot = math.radians(rng.uniform(-6, 6))  # the ticket rarely lies straight
    cx, cy = W / 2, H / 2
    quad = [(cx + (x - cx) * math.cos(rot) - (y - cy) * math.sin(rot), cy + (x - cx) * math.sin(rot) + (y - cy) * math.cos(rot))
            for x, y in quad]
    # curl: thermal paper bends along its length → shading across the width
    curl = Image.new("L", (64, 1))
    a, ph = rng.uniform(0.08, 0.2), rng.uniform(0, math.pi)
    curl.putdata([int(255 * (1 - a * (0.5 + 0.5 * math.sin(math.pi * x / 63 * 1.5 + ph)))) for x in range(64)])
    strip = ImageChops.multiply(strip, Image.merge("RGB", [curl.resize((w, h), Image.BILINEAR)] * 3))
    coeffs = perspective_coeffs(quad, [(0, 0), (w, 0), (w, h), (0, h)])
    warped = strip.transform((W, H), Image.PERSPECTIVE, coeffs, Image.BICUBIC, fillcolor=(0, 0, 0))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(quad, fill=255)
    canvas.paste(warped, (0, 0), mask)
    ang, lo = rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 0.8)
    dx, dy = math.cos(ang), math.sin(ang)
    g = Image.new("L", (64, 64))
    span = abs(dx) * 63 + abs(dy) * 63 or 1
    g.putdata([int(255 * (lo + (1 - lo) * ((x * dx + y * dy - min(0, dx * 63) - min(0, dy * 63)) / span)))
               for y in range(64) for x in range(64)])
    g = g.resize((W, H), Image.BILINEAR)
    sh = Image.new("L", (W, H), 255)
    sx, sy, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.2, 0.4) * W
    ImageDraw.Draw(sh).ellipse((sx - r, sy - r * 0.7, sx + r, sy + r * 0.7), fill=int(255 * rng.uniform(0.6, 0.85)))
    sh = sh.filter(ImageFilter.GaussianBlur(r * 0.35))
    lit = ImageChops.multiply(canvas, Image.merge("RGB", [g] * 3))
    lit = ImageChops.multiply(lit, Image.merge("RGB", [sh] * 3))
    lit = lit.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.0)))
    return Image.blend(lit, Image.effect_noise((W, H), 40).convert("RGB"), 0.04)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nombre", default="tickets_foto")
    ap.add_argument("--semilla", type=int, default=61)
    ap.add_argument("--fotos", type=int, default=2, help="fotos por ticket")
    ap.add_argument("--conjuntos", default=None,
                    help="sets under eval/ without .jsonl, comma-separated (default: realistas + realistas2..N)")
    a = ap.parse_args()
    out = ROOT / "data" / a.nombre
    out.mkdir(parents=True, exist_ok=True)
    tess = Config.from_env(modo="reglas").tessdata
    rng = random.Random(a.semilla)
    if a.conjuntos:
        files = [ROOT / "eval" / f"{c}.jsonl" for c in a.conjuntos.split(",")]
    else:
        files = [ROOT / "eval" / "realistas.jsonl"] + sorted((ROOT / "eval").glob("realistas[0-9]*.jsonl"),
                                                              key=lambda p: int(p.stem[9:]))
    rows = []
    for f in files:
        for r in read_jsonl(f):
            if not es_ticket(r):
                continue
            for n in range(1, a.fotos + 1):
                p = out / f"{r['id']}_f{n}.jpg"
                foto(tira(r["text"], rng), rng).save(p, quality=rng.randint(70, 90))
                rows.append({"id": p.name, "text": ingest_path(p, tess).text, "truth": r["truth"]})
                print(p.name, flush=True)
    write_jsonl(rows, ROOT / "eval" / f"{a.nombre}.jsonl")
    print(f"{len(rows)} fotos → eval/{a.nombre}.jsonl")


if __name__ == "__main__":
    main()
