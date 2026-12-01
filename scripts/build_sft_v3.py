#!/usr/bin/env python3
"""SFT v3: varied generator + the old layouts, a large share passed through REAL OCR of simulated scans,
page photos and ticket photos (tesseract via the product's ingest, or RapidOCR), so the model learns to
repair genuine OCR damage with the arithmetic. Synthetic data only; no eval document is ever used.

Channels per document: digital text (as generated, 30 % with simulated noise) · scan JPG · page photo ·
ticket photo (narrow documents only; strip scaled ×1–2 so resolutions range from WhatsApp-like to camera).

Run in the OCR venv (it has the product deps + rapidocr):
  nice -n 10 .venv-ocr/bin/python scripts/build_sft_v3.py --n-var 4000 --n-old 1500 --n-val 300 --workers 10
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from PIL import Image  # noqa: E402

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.llm import SYSTEM_PROMPT, target_json, user_prompt  # noqa: E402

_RAPID = None


def rapid():
    global _RAPID
    if _RAPID is None:
        from exp_ocr import Rapid
        _RAPID = Rapid("v6", "ch", "small", threads=2)
    return _RAPID


def ocr(p: Path, engine: str) -> str:
    if engine == "rapid":
        return rapid()(p, True)
    return ingest_path(p, Config.from_env(modo="reglas").tessdata).text


def is_narrow(text: str) -> bool:
    lines = [x for x in text.splitlines() if x.strip()]
    return bool(lines) and max(len(x) for x in lines) <= 50


def process(job):
    ex, channel, engine, seed = job
    rng = random.Random(seed)
    if channel == "digital":
        return ex, channel, engine
    from make_fotos_movil import photo
    from make_tickets_foto import foto, tira

    from facturalocal.synth.render import render_example, render_pdf
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        try:
            if channel == "scan":
                p = render_example(ex, td, "jpg", rng, name="doc")
                ex = dict(ex, text=ocr(p, engine))
            elif channel == "foto":
                import subprocess
                pdf = td / "p.pdf"
                render_pdf(ex["text"], pdf, rng)
                subprocess.run(["pdftoppm", "-r", str(rng.choice([150, 170, 200])), "-png", str(pdf), f"{td}/p"],
                               check=True, capture_output=True)
                texts = []
                for k, pg in enumerate(sorted(td.glob("p-*.png")), 1):
                    q = td / f"f{k}.jpg"
                    photo(Image.open(pg), rng).save(q, quality=rng.randint(70, 90))
                    texts.append(ocr(q, engine))
                ex = dict(ex, text="\n".join(texts))
            else:  # ticket
                s = tira(ex["text"], rng)
                k = rng.uniform(1.0, 2.0)
                s = s.resize((int(s.width * k), int(s.height * k)), Image.BICUBIC)
                q = td / "t.jpg"
                foto(s, rng).save(q, quality=rng.randint(70, 90))
                ex = dict(ex, text=ocr(q, engine))
        except Exception as e:  # noqa: BLE001
            print("render/ocr failed:", e, file=sys.stderr)
            return None
    return ex, channel, engine


def to_msg(ex, channel, engine):
    return {"id": ex["id"], "layout": ex["truth"]["_meta"]["layout"], "canal": channel, "ocr": engine, "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt(ex["text"])},
        {"role": "assistant", "content": target_json(ex["truth"])},
    ]}


def build(n_var, n_old, seed, workers, p_img):
    from facturalocal.synth.generate import generate
    from facturalocal.synth.variado import generate_variado
    rows = generate_variado(n_var, seed) + generate(n_old, seed + 7, "train_v2")
    rng = random.Random(seed)
    jobs = []
    for i, ex in enumerate(rows):
        u = rng.random()
        if u > p_img:
            ch = "digital"
        elif is_narrow(ex["text"]) and rng.random() < 0.6:
            ch = "ticket"
        else:
            ch = rng.choice(["scan", "foto"])
        eng = "tess" if ch == "digital" else rng.choice(["tess", "rapid"])
        jobs.append((ex, ch, eng, seed * 100003 + i))
    with Pool(workers) as pool:
        out = [r for r in pool.imap(process, jobs, chunksize=4) if r]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-var", type=int, default=4000)
    ap.add_argument("--n-old", type=int, default=1500)
    ap.add_argument("--n-val", type=int, default=300)
    ap.add_argument("--p-img", type=float, default=0.6, help="share of documents passed through image + OCR")
    ap.add_argument("--seed", type=int, default=303)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "data" / "sft_v3"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    train = build(a.n_var, a.n_old, a.seed, a.workers, a.p_img)
    val = build(a.n_val, a.n_val // 3, a.seed + 1, a.workers, a.p_img)
    random.Random(a.seed).shuffle(train)
    stats = {}
    for name, rows in (("train", train), ("val", val)):
        with (out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for ex, ch, eng in rows:
                f.write(json.dumps(to_msg(ex, ch, eng), ensure_ascii=False) + "\n")
                stats[f"{name}/{ch}/{eng}"] = stats.get(f"{name}/{ch}/{eng}", 0) + 1
    print(json.dumps({"train": len(train), "val": len(val), "canales": dict(sorted(stats.items()))}, indent=1))


if __name__ == "__main__":
    main()
