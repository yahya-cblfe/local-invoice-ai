#!/usr/bin/env python3
"""Score the rules engine (or hybrid via Ollama with --modo hibrido) on eval/realistas.jsonl.
  .venv/bin/python scripts/eval_realistas.py --etiqueta ciego-reglas
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import evaluate, save  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modo", default="reglas")
ap.add_argument("--etiqueta", default="reglas")
ap.add_argument("--conjunto", default="realistas", help="realistas | realistas2")
ap.add_argument("--cpu", action="store_true", help="Ollama sin GPU (portátil)")
a = ap.parse_args()
rows = read_jsonl(ROOT / "eval" / f"{a.conjunto}.jsonl")
p = Pipeline(Config(modo="reglas"))
if a.modo != "reglas":
    from facturalocal.llm import OllamaExtractor
    p.cfg.modo = a.modo
    p.llm = OllamaExtractor("http://127.0.0.1:11434", "facturalocal", timeout=600, cpu_only=a.cpu)
res = evaluate(p, rows, label=f"{a.conjunto}-{a.etiqueta}")
save(res, ROOT / "eval", f"{a.conjunto}-{a.etiqueta}")
print(json.dumps({"det": res["deteccion"]["accuracy"], "tipo": res["tipo_documento_accuracy"], "todos_clave": res["campos"]["_todos_clave"],
                  "campos": res["campos"], "categoria": res["categoria_accuracy"], "direccion": res["direccion_accuracy"],
                  "revision": res["revision"]}, ensure_ascii=False, indent=1))
for e in res["_errores"]:
    print(f"  {e['id']:<32} {e['campo']:<16} pred={e['pred']!r}  real={e['real']!r}")
