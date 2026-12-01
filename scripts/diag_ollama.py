#!/usr/bin/env python3
"""Why does the exported (Ollama, Q4) model score below the bf16 adapter? Compare decoding options on
the same documents against the bf16 predictions, field by field. Run under the GPU lock (starts Ollama).
  flock …/gpu.lock .venv/bin/python scripts/diag_ollama.py --n 20
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.llm import JSON_SCHEMA, SYSTEM_PROMPT, user_prompt  # noqa: E402
from facturalocal.pipeline import normalise  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=20)
ap.add_argument("--modelo", default="facturalocal")
ap.add_argument("--gpu", action="store_true")
a = ap.parse_args()

rows = read_jsonl(ROOT / "data" / "holdout.jsonl")[: a.n] + read_jsonl(ROOT / "data" / "holdout2.jsonl")[: a.n]
ref = {json.loads(x)["id"]: json.loads(x)["pred"] for x in (ROOT / "eval" / "preds-lora.jsonl").read_text().splitlines()}
KEYS = ["numero", "fecha", "base_imponible", "cuota_iva", "total"]


def call(text, opts, fmt):
    body = {"model": a.modelo, "stream": False, "think": False, "keep_alive": "2m",
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt(text)}],
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 600, **({} if a.gpu else {"num_gpu": 0}), **opts}}
    if fmt:
        body["format"] = JSON_SCHEMA
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        c = json.loads(r.read())["message"]["content"]
    try:
        return json.loads(c[c.find("{"): c.rfind("}") + 1]), c
    except ValueError:
        return None, c


def agree(p, b):
    if not isinstance(p, dict) or not isinstance(b, dict):
        return 0, 0
    p, b = normalise(p), normalise(b)
    ok = sum(1 for k in KEYS if p.get(k) == b.get(k)) + (p["emisor"]["nif"] == b["emisor"]["nif"])
    return ok, len(KEYS) + 1


variants = {
    "actual (format + repeat_penalty por defecto)": ({}, True),
    "repeat_penalty=1": ({"repeat_penalty": 1.0}, True),
    "repeat_penalty=1, sin format": ({"repeat_penalty": 1.0}, False),
}
out = {}
for name, (opts, fmt) in variants.items():
    ok = tot = 0
    t0 = time.time()
    ejemplo = None
    for r in rows:
        if r["id"] not in ref:
            continue
        p, raw = call(r["text"], opts, fmt)
        o, t = agree(p, ref[r["id"]])
        ok += o
        tot += t
        if o < t and ejemplo is None:
            ejemplo = {"id": r["id"], "ollama": raw[:400], "bf16": json.dumps(ref[r["id"]], ensure_ascii=False)[:400]}
    out[name] = {"coincidencia_bf16": round(ok / max(1, tot), 4), "s_por_doc": round((time.time() - t0) / len(rows), 2),
                 "ejemplo_diferencia": ejemplo}
    print(name, json.dumps(out[name], ensure_ascii=False, indent=1), flush=True)
(ROOT / "eval" / "diag-ollama.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
