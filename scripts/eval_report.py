#!/usr/bin/env python3
"""Reproducible evaluation → eval/*.json + docs/eval.md (CPU only).

Datasets (synthetic, fixed seeds):
  test     600 docs, training layouts, unseen entities            (seed 3)
  holdout  300 docs, two layouts never used for training          (seed 4)
  pdf      40 rendered PDFs → pdftotext                           (seed 22)
  png      60 rendered + scan-noised PNGs → tesseract OCR         (seed 21)
  jpg      80 JPEG scans (seed 23, used for OCR tuning) and 80 more (seed 29, blind)
LLM rows are added from eval/<name>-summary.json when a fine-tune was evaluated.
"""
from __future__ import annotations

import datetime as dt
import json
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import evaluate, save  # noqa: E402
from facturalocal.ingest import ingest_path  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import generate, write_jsonl  # noqa: E402
from facturalocal.synth.render import render_example  # noqa: E402

DATA = ROOT / "data"
EVAL = ROOT / "eval"


def file_rows(fmt: str, n: int, seed: int, tess, name: str | None = None):
    name = name or fmt
    d = DATA / f"eval_{name}"
    rng = random.Random(seed)
    rows, t_ing = [], []
    exs = generate(n, seed, "test", noise_p=0.0)
    d.mkdir(parents=True, exist_ok=True)
    for ex in exs:
        p = render_example(ex, d, fmt, rng)
        t0 = time.perf_counter()
        text = ingest_path(p, tess).text
        t_ing.append((time.perf_counter() - t0) * 1000)
        rows.append({"id": p.name, "text": text, "truth": ex["truth"]})
    write_jsonl(rows, DATA / f"eval_{name}.jsonl")  # reused by scripts/eval_llm.py --extra
    return rows, {"p50": round(statistics.median(t_ing), 1), "p95": round(sorted(t_ing)[int(.95 * (len(t_ing) - 1))], 1)}


def pct(x):
    return f"{100 * x:.1f} %"


def main():
    cfg = Config.from_env(modo="reglas")
    tess = cfg.tessdata
    sets = {}
    test = generate(600, 3, "test")
    hold = generate(300, 4, "holdout")
    write_jsonl(test, DATA / "test.jsonl")
    write_jsonl(hold, DATA / "holdout.jsonl")
    hold2 = generate(200, 5, "holdout2")
    write_jsonl(hold2, DATA / "holdout2.jsonl")
    sets["test"] = (test, None)
    sets["holdout"] = (hold, None)
    sets["holdout2"] = (hold2, None)
    sets["pdf"] = file_rows("pdf", 40, 22, tess)
    sets["png_ocr"] = file_rows("png", 60, 21, tess)
    sets["png_ocr_fresco"] = file_rows("jpg", 80, 23, tess)  # used for OCR tuning on 25/11 ~09:20
    sets["jpg_ciego"] = file_rows("jpg", 80, 29, tess, name="jpg2")  # created after that tuning: blind
    results = {}
    for name, (rows, ing) in sets.items():
        res = evaluate(Pipeline(Config(modo="reglas")), rows, label=f"reglas-{name}")
        if ing:
            res["latencia_ingesta_ms"] = ing
        save(res, EVAL, f"reglas-{name}")
        res.pop("_errores")
        results[name] = res
        print(f"{name:8} todos_clave={res['campos']['_todos_clave']:.4f} det={res['deteccion']['accuracy']:.4f}")
    (EVAL / "reglas-resumen.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    write_md(results)


def write_md(results):
    L = ["# Evaluación", "",
         f"Generado por `scripts/eval_report.py` el {dt.date.today().isoformat()}. Todos los documentos son "
         "**sintéticos** (empresas y NIF inventados); no hay facturas reales. Las cifras indican el "
         "comportamiento en estos formatos, no garantizan el mismo acierto con facturas reales: eso se mide "
         "en el piloto con documentos del cliente, en su equipo.", "",
         "## Motor de reglas (sin modelo, CPU)", "",
         "| conjunto | docs | facturas | detección | todos los campos clave | NIF emisor | nº | fecha | base | IVA | total | categoría | revisión | errores sin revisión | latencia extracción p50 | ingesta p50 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    desc = {"test": "test (maquetas de entrenamiento, entidades nuevas)", "holdout": "holdout (2 maquetas nunca vistas)",
            "holdout2": "holdout2 (2 maquetas posteriores; ciego = 20,8 %, ver notas)",
            "pdf": "PDF → pdftotext", "png_ocr": "PNG escaneado → OCR tesseract",
            "png_ocr_fresco": "JPG escaneado → OCR (semilla 23; usado para ajustar el 25/11)",
            "jpg_ciego": "JPG escaneado → OCR (semilla 29, creado después: **ciego**)"}
    for k, r in results.items():
        c = r["campos"]
        ing = r.get("latencia_ingesta_ms", {}).get("p50")
        L.append(f"| {desc[k]} | {r['n_docs']} | {r['n_facturas']} | {pct(r['deteccion']['accuracy'])} | **{pct(c['_todos_clave'])}** | "
                 f"{pct(c['emisor.nif'])} | {pct(c['numero'])} | {pct(c['fecha'])} | {pct(c['base_imponible'])} | {pct(c['cuota_iva'])} | "
                 f"{pct(c['total'])} | {pct(r['categoria_accuracy'])} | {pct(r['revision']['tasa'])} | {pct(r['revision']['errores_sin_revision'])} | "
                 f"{r['latencia_ms']['p50']} ms | {str(ing) + ' ms' if ing else '—'} |")
    L += ["", "*Todos los campos clave* = NIF emisor, número, fecha, base, cuota IVA y total correctos a la vez. "
          "*Errores sin revisión* = facturas con algún campo clave mal que **no** se enviaron a revisión (el riesgo real).", "",
          "### Validador de descuadres (base + IVA − IRPF ≠ total)", "",
          "| conjunto | facturas manipuladas detectadas | falsas alarmas en facturas correctas |", "|---|---|---|"]
    for k, r in results.items():
        d = r["descuadre"]
        L.append(f"| {desc[k]} | {pct(d['recall_manipuladas'])} ({d['n_manipuladas']}) | {pct(d['falsas_alarmas_limpias'])} ({d['n_limpias']}) |")
    L += ["", "### Por maqueta (todos los campos clave)", "", "| maqueta | docs | todos clave | campos clave |", "|---|---|---|---|"]
    for k in ("test", "holdout", "holdout2"):
        for lay, v in results[k]["por_layout"].items():
            L.append(f"| {lay} ({k}) | {v['docs']} | {pct(v['todos_clave'])} | {pct(v['campos_clave'])} |")
    L += ["", "Nota honesta sobre el *holdout*: el generador nunca usa esas dos maquetas para entrenar los clasificadores "
          "ni el modelo LoRA, pero las reglas se escribieron a mano por la misma persona que diseñó el generador, así que "
          "para el motor de reglas el holdout es una aproximación optimista a \"formato desconocido\".", ""]
    # LLM section
    llm_files = sorted(EVAL.glob("*-summary.json"))
    if llm_files:
        L += ["## Modelo ajustado (LoRA) y modo híbrido", ""]
        for f in llm_files:
            s = json.loads(f.read_text())
            meta_p = EVAL / f"preds-{f.name.replace('-summary.json', '')}.meta.json"
            meta = json.loads(meta_p.read_text()) if meta_p.is_file() else {}
            nombre = f.name.replace('-summary.json', '')
            nombre = {"lora": "lora (v1, el modelo exportado)", "lora-jpg": "lora v1 sobre JPG nuevos",
                      "lora-v2": "lora-v2 (comparación, no exportado)",
                      "base-zeroshot": "base-zeroshot (Qwen3-1.7B sin ajustar)"}.get(nombre, nombre)
            L += [f"**{nombre}** — {meta.get('n', '?')} documentos, "
                  f"JSON válido {meta.get('json_ok', '?')}/{meta.get('n', '?')}, GPU por lotes {meta.get('s_per_doc_gpu_batched', '?')} s/doc", "",
                  "| modo / conjunto | docs | detección | todos los campos clave | NIF emisor | nº | fecha | total | categoría | revisión | errores sin revisión |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
            for k, v in s.items():
                c = v["campos"]
                L.append(f"| {k} | {v['n']} | {pct(v['deteccion_acc'])} | **{pct(v['todos_clave'])}** | {pct(c['emisor.nif'])} | {pct(c['numero'])} | "
                         f"{pct(c['fecha'])} | {pct(c['total'])} | {pct(v['categoria'])} | {pct(v['revision']['tasa'])} | {pct(v['revision']['errores_sin_revision'])} |")
            L.append("")
    extra = ROOT / "docs" / "eval-notas.md"
    if extra.is_file():
        L += [extra.read_text(encoding="utf-8")]
    L += ["", "Estimación, confírmalo con tu gestor."]
    (ROOT / "docs" / "eval.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("→ docs/eval.md")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--solo-md":
        write_md(json.loads((EVAL / "reglas-resumen.json").read_text()))
    else:
        main()
