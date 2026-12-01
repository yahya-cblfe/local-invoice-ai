#!/usr/bin/env python3
"""Latency + accuracy of the exported model through Ollama (hybrid pipeline), e.g. CPU-only laptop simulation.

Run under the GPU lock (it starts an Ollama model):
  flock …/gpu.lock .venv/bin/python scripts/bench_ollama.py --cpu --threads 4 --n 20
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import evaluate  # noqa: E402
from facturalocal.llm import OllamaExtractor  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modelo", default="facturalocal")
ap.add_argument("--cpu", action="store_true")
ap.add_argument("--threads", type=int, default=None)
ap.add_argument("--n", type=int, default=20)
ap.add_argument("--split", default="holdout2")
ap.add_argument("--url", default="http://127.0.0.1:11434")
ap.add_argument("--ref", default="eval/preds-lora.jsonl,eval/preds-lora-jpg.jsonl",
                help="bf16 predictions of the SAME adapter (eval_llm.py), comma-separated")
ap.add_argument("--etiqueta", default="", help="suffix for the output file (e.g. -v3)")
a = ap.parse_args()

rows = []
for sp in a.split.split(","):
    rows += read_jsonl(ROOT / "data" / f"{sp}.jsonl")[: a.n]
ext = OllamaExtractor(a.url, a.modelo, timeout=600, cpu_only=a.cpu, num_thread=a.threads)
assert ext.available(), "modelo no disponible en Ollama"
try:  # warm-up / load (a degenerate text may give a non-JSON reply: only the load matters)
    ext.extract("Factura 1\nTotal 1,00")
except Exception:  # noqa: BLE001
    pass
lat, cache = [], {}
for i, r in enumerate(rows):  # one model call per document, reused by both modes
    t0 = time.perf_counter()
    try:
        cache[r["text"]] = ext.extract(r["text"])
    except Exception as e:  # noqa: BLE001
        cache[r["text"]] = e
    lat.append(time.perf_counter() - t0)
    if i % 10 == 9:
        print(f"{i + 1}/{len(rows)}  p50 {statistics.median(lat):.2f}s", flush=True)


class Cached:
    def available(self):
        return True

    def extract(self, text, mis_nifs=None):
        from facturalocal.llm import LLMUnavailable
        v = cache.get(text)
        if v is None or isinstance(v, Exception):
            raise LLMUnavailable(str(v))
        return v


res = {}
for modo in ("hibrido", "llm"):
    p = Pipeline(Config(modo="reglas"))
    p.cfg.modo = modo
    p.llm = Cached()
    r = evaluate(p, rows, label=f"ollama-{modo}")
    r.pop("_errores")
    res[modo] = {"todos_clave": r["campos"]["_todos_clave"], "errores_sin_revision": r["revision"]["errores_sin_revision"],
                 "revision": r["revision"]["tasa"]}
# agreement with the bf16 (unquantized) predictions of the same adapter, key fields
agree, tot = 0, 0
ref = {}
for ref_p in (ROOT / x for x in a.ref.split(",")):
    if ref_p.is_file():
        ref |= {json.loads(x)["id"]: json.loads(x)["pred"] for x in ref_p.read_text().splitlines()}
if ref:
    for r in rows:
        q, b = cache.get(r["text"]), ref.get(r["id"])
        if not isinstance(q, dict) or not isinstance(b, dict):
            continue
        for k in ("numero", "fecha", "base_imponible", "cuota_iva", "total"):
            tot += 1
            agree += str(q.get(k)) == str(b.get(k))
        tot += 1
        agree += str((q.get("emisor") or {}).get("nif")) == str((b.get("emisor") or {}).get("nif"))
out = {"modelo": a.modelo, "cpu_only": a.cpu, "threads": a.threads, "split": a.split, "n": len(rows),
       "s_por_doc_p50": round(statistics.median(lat), 2), "s_por_doc_max": round(max(lat), 2),
       "coincidencia_campos_con_bf16": round(agree / tot, 4) if tot else None, **res}
print(json.dumps(out, indent=1))
(ROOT / "eval" / f"ollama-{'cpu' if a.cpu else 'gpu'}-{a.split.replace(',', '+')}{a.etiqueta}.json").write_text(json.dumps(out, indent=1))
