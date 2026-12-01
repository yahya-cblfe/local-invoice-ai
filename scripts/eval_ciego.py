#!/usr/bin/env python3
"""Score the frozen BLIND sets in eval/ciego/ (written before any of the 26/11 tuning, commit a547807).

Run ONCE with the final product; the output is committed as eval/ciego-resultados.json and quoted as the final
number. Re-running after looking at failures and fixing them would make the sets no longer blind — any later run
must be labelled "after fixes" in the docs.

Per set: all-key accuracy (value correct, review or not), detection, review rate, silent errors (an invoice with a
wrong key field and no review, or a negative accepted as an invoice without review), and the outcome a client sees:
  auto_ok      invoice/negative handled correctly with no human action
  revision     sent to the review queue (whatever its values)
  error_mudo   wrong and not sent to review

  .venv/bin/python scripts/eval_ciego.py [--modo reglas|hibrido] [--sin-ocr2] [--salida eval/ciego-resultados.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import KEY_FIELDS, evaluate, field_ok  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

SETS = ["realistas14", "realistas15", "realistas16", "escaneado", "fotos", "tickets", "../tickets_foto"]

ap = argparse.ArgumentParser()
ap.add_argument("--modo", default="reglas")
ap.add_argument("--sin-ocr2", action="store_true", help="ignore text_alt (tesseract only)")
ap.add_argument("--salida", default=None)
ap.add_argument("--dir", default="ciego", help="eval/<dir>/ (ciego = sets 14-16, ciego2 = set 17)")
ap.add_argument("--cpu", action="store_true", help="hibrido: run the model on CPU only")
ap.add_argument("--host", default="http://127.0.0.1:11434", help="Ollama (hibrido)")
ap.add_argument("--modelo", default="facturalocal", help="Ollama model name (hibrido), e.g. facturalocal-v3")
a = ap.parse_args()

p = Pipeline(Config(modo=a.modo, ollama_host=a.host, modelo=a.modelo))
if p.llm is not None and a.cpu:  # model on CPU threads only (keeps the shared GPU free)
    from facturalocal.llm import OllamaExtractor
    p.llm = OllamaExtractor(a.host, p.cfg.modelo, p.cfg.llm_timeout, cpu_only=True, num_thread=4)
p.usar_ocr2 = not a.sin_ocr2
out = {"modo": a.modo, "modelo": a.modelo if a.modo != "reglas" else None, "ocr2": not a.sin_ocr2, "conjuntos": {}}
tot = {"n": 0, "auto_ok": 0, "revision": 0, "error_mudo": 0}
if a.dir != "ciego":
    SETS = sorted(x.stem for x in (ROOT / "eval" / a.dir).glob("*.jsonl") if "resultados" not in x.stem)
for s in SETS:
    f = (ROOT / "eval" / a.dir / f"{s}.jsonl").resolve()
    rows = read_jsonl(f)
    r = evaluate(p, rows, label=f.stem)
    res = {"auto_ok": 0, "revision": 0, "error_mudo": 0}
    for row in rows:
        t = row["truth"]
        kw = dict(today=dt.date(2026, 11, 25), mis_nifs=(t.get("_meta") or {}).get("mis_nifs"), meta={"ocr": True} if row["id"].endswith(".jpg") else None)
        d = p.process_dual(row["text"], row.get("text_alt"), **kw) if p.usar_ocr2 else p.process_text(row["text"], **kw)
        ok = d["es_factura"] == t["es_factura"] and (not t["es_factura"] or all(field_ok(k, d, t) for k in KEY_FIELDS))
        res["revision" if d["requiere_revision"] else "auto_ok" if ok else "error_mudo"] += 1
    n = len(rows)
    out["conjuntos"][f.stem] = {"n": n, "todos_clave": r["campos"]["_todos_clave"], "deteccion": r["deteccion"]["accuracy"],
                                "revision": r["revision"]["tasa"], "errores_sin_revision": r["revision"]["errores_sin_revision"],
                                "categoria": r["categoria_accuracy"], **res}
    for k in tot:
        tot[k] += n if k == "n" else res[k]
    print(f"{f.stem:14} n={n:3}  todos_clave={r['campos']['_todos_clave']:.1%}  deteccion={r['deteccion']['accuracy']:.1%}  "
          f"auto_ok={res['auto_ok']}  revision={res['revision']}  error_mudo={res['error_mudo']}", flush=True)
out["total"] = tot
print(f"TOTAL n={tot['n']}  auto_ok={tot['auto_ok']}  revision={tot['revision']}  error_mudo={tot['error_mudo']}")
if a.salida:
    Path(a.salida).write_text(json.dumps(out, ensure_ascii=False, indent=1))
