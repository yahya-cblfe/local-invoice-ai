"""Render synthetic examples to .txt / .pdf / .png (+ ground-truth .json next to each file)."""
from __future__ import annotations

import json
import random
import subprocess
import tempfile
from pathlib import Path


def render_pdf(text: str, path: Path, rng: random.Random | None = None) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    rng = rng or random.Random(0)
    font = "Courier"
    for cand in ("/usr/share/fonts/TTF/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSansMono.ttf"):
        if Path(cand).is_file():
            try:
                pdfmetrics.registerFont(TTFont("DejaVuMono", cand))
                font = "DejaVuMono"
            except Exception:  # noqa: BLE001
                pass
            break
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Documento sintético FacturaLocal")
    w, h = A4
    lines = text.splitlines()
    size = 8.5 if max((len(x) for x in lines), default=0) <= 80 else 7.5
    y = h - 50
    x0 = 40 + rng.randint(0, 20)
    for i, ln in enumerate(lines):
        bold = i < 2 or ln.strip().upper().startswith(("FACTURA", "TOTAL", "TICKET"))
        c.setFont(font, size + (1.5 if bold and i < 2 else 0))
        c.drawString(x0, y, ln.replace("€", "€"))
        y -= size * 1.45
        if y < 40:
            c.showPage()
            y = h - 50
    c.save()


def render_png(pdf_path: Path, png_path: Path, rng: random.Random, dpi: int = 150) -> None:
    from PIL import Image, ImageFilter

    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", "-singlefile", "-gray", str(pdf_path), f"{td}/p"], check=True,
                       capture_output=True)
        im = Image.open(f"{td}/p.png").convert("L")
        # scan-like: small rotation, slight blur, speckle
        im = im.rotate(rng.uniform(-1.2, 1.2), expand=True, fillcolor=255, resample=Image.BICUBIC)
        if rng.random() < 0.5:
            im = im.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.7)))
        px = im.load()
        for _ in range(int(im.width * im.height * 0.0008)):
            x, y = rng.randrange(im.width), rng.randrange(im.height)
            px[x, y] = rng.choice([0, 90, 160])
        bbox = Image.eval(im, lambda v: 255 - v).getbbox()
        if bbox:  # keep the page area with text (smaller file)
            m = 30
            im = im.crop((max(0, bbox[0] - m), max(0, bbox[1] - m), min(im.width, bbox[2] + m), min(im.height, bbox[3] + m)))
        if png_path.suffix.lower() in (".jpg", ".jpeg"):
            im.save(png_path, quality=rng.randint(60, 85))
        else:
            im.save(png_path, optimize=True)


def render_example(ex: dict, out_dir: Path, fmt: str, rng: random.Random, name: str | None = None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = name or ex["id"]
    truth = dict(ex["truth"])
    clean_text = ex.get("clean_text") or ex["text"]
    if fmt == "txt":
        p = out_dir / f"{name}.txt"
        p.write_text(ex["text"], encoding="utf-8")
    elif fmt == "pdf":
        p = out_dir / f"{name}.pdf"
        render_pdf(clean_text, p, rng)
    elif fmt in ("png", "jpg"):
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "x.pdf"
            render_pdf(clean_text, pdf, rng)
            p = out_dir / f"{name}.{fmt}"
            render_png(pdf, p, rng)
    else:
        raise ValueError(fmt)
    (out_dir / f"{name}.verdad.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    return p
