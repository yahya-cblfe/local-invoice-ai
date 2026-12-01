#!/usr/bin/env python3
"""Build the LoRA SFT dataset (chat format) from the synthetic generator.

Output: data/sft/{train,val}.jsonl with {"id", "messages": [system, user, assistant]}.
Optionally mixes in real tesseract OCR text of rendered PNGs (--ocr-n) so the model
sees genuine OCR noise, not only simulated noise. Synthetic data only.

  .venv/bin/python scripts/build_sft.py --n-train 5000 --n-val 200 --ocr-n 300
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.llm import SYSTEM_PROMPT, target_json, user_prompt  # noqa: E402
from facturalocal.synth.generate import generate  # noqa: E402
from facturalocal.synth.render import render_example  # noqa: E402


def to_msg(ex: dict) -> dict:
    return {"id": ex["id"], "layout": ex["truth"]["_meta"]["layout"], "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt(ex["text"])},
        {"role": "assistant", "content": target_json(ex["truth"])},
    ]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-train", type=int, default=5000)
    ap.add_argument("--n-val", type=int, default=200)
    ap.add_argument("--ocr-n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--out", default=str(ROOT / "data" / "sft"))
    ap.add_argument("--split", default="train", help="train | train_v2 (adds the combinatorial 'compuesta' layouts)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    train = generate(a.n_train, a.seed, a.split)
    val = generate(a.n_val, a.seed + 1, a.split)  # same layouts, unseen entities
    # real OCR text for a slice of the training docs (clean render → tesseract)
    if a.ocr_n:
        tess = Config.from_env().tessdata
        rng = random.Random(a.seed)
        extra = generate(a.ocr_n, a.seed + 2, a.split, noise_p=0.0)
        with tempfile.TemporaryDirectory() as td:
            for ex in extra:
                p = render_example(ex, Path(td), "png", rng)
                ex["text"] = ingest_path(p, tess).text
                ex["id"] = ex["id"].replace("train-", "train-ocr-")
        train += extra
    random.Random(a.seed).shuffle(train)
    for name, rows in (("train", train), ("val", val)):
        with (out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for ex in rows:
                f.write(json.dumps(to_msg(ex), ensure_ascii=False) + "\n")
    chars = [sum(len(m["content"]) for m in to_msg(ex)["messages"]) for ex in train]
    print(json.dumps({"train": len(train), "val": len(val), "chars_p50": sorted(chars)[len(chars) // 2],
                      "chars_max": max(chars), "out": str(out)}, indent=1))


if __name__ == "__main__":
    main()
