#!/usr/bin/env python3
"""Batch segmentation on the hand-written realistic invoices: random batches of 3–6 invoices (half of them with a second invoice from the same supplier right after the first) (one page each, plus the
two-page 'Suma y sigue' invoice split at its page break, plus an occasional blank/separator page) are cut back into
invoices with facturalocal.segment, then every group is extracted. Reports exact-split rate and all-key accuracy.
  .venv/bin/python scripts/eval_lotes_realistas.py [--lotes 40] [--semilla 5]
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.segment import segment_pages  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--lotes", type=int, default=40)
ap.add_argument("--semilla", type=int, default=5)
ap.add_argument("--escaneados", action="store_true", help="use the OCR text of the scanned realistic sets")
a = ap.parse_args()
rng = random.Random(a.semilla)

docs = []
files = [ROOT / "eval" / n for n in ("realistas_jpg.jsonl", "realistas_jpg2.jsonl", "realistas_jpg3.jsonl")] if a.escaneados else \
    [ROOT / "eval" / (f"realistas{i}.jsonl" if i > 1 else "realistas.jsonl") for i in range(1, 11)]
for f in files:
    for r in read_jsonl(f):
        t = r["truth"]
        if not t.get("es_factura") or t.get("_meta", {}).get("mis_nifs") is None:
            continue
        pages = [r["text"]]
        cut = r["text"].find("(continuación)")
        if "suma_y_sigue" in r["id"] and cut > 0:  # the 'Suma y sigue' invoice really has two pages
            cut = r["text"].rfind("\n", 0, cut) + 1
            pages = [r["text"][:cut], r["text"][cut:]]
        docs.append({"id": r["id"], "pages": pages, "truth": t})

p = Pipeline(Config(modo="reglas"))
KEYS = ["numero", "fecha", "base_imponible", "cuota_iva", "total"]
exact = n_inv = ok_inv = 0
fails = []
split_fails = []
for b in range(a.lotes):
    chosen = rng.sample(docs, rng.randint(3, 6))
    if rng.random() < 0.5:  # next month's invoice from the same supplier right after it (same layout and NIF)
        k = rng.randrange(len(chosen))
        d0 = chosen[k]
        num = d0["truth"]["numero"]
        if num and len(num) >= 4 and d0["pages"][0].count(num) == 1:  # only the number line changes
            new = num[:-1] + str((int(num[-1]) + 1) % 10) if num[-1].isdigit() else num + "2"
            twin = {"id": d0["id"] + "+gemela", "pages": [pg.replace(num, new) for pg in d0["pages"]],
                    "truth": dict(d0["truth"], numero=new)}
            chosen.insert(k + 1, twin)
    pages, owner = [], []
    for j, d in enumerate(chosen):
        for pg in d["pages"]:
            pages.append(pg)
            owner.append(j)
        if rng.random() < 0.15:  # blank separator sheet scanned with the batch
            pages.append("   \n")
            owner.append(j)
    groups = segment_pages(pages)
    expected = [[k for k, o in enumerate(owner) if o == j] for j in range(len(chosen))]
    got_sets = [set(g) for g in groups]
    ok_split = len(groups) == len(chosen) and all(
        set(e) in got_sets or set(e) - {k for k in e if not pages[k].strip()} in got_sets for e in expected)
    exact += int(ok_split)
    if not ok_split:
        split_fails.append({"lote": b, "esperado": [[chosen[owner[k]]["id"] for k in e][:1] + [len(e)] for e in expected],
                            "obtenido": [[chosen[owner[g[0]]]["id"], len(g)] for g in groups]})
    for j, d in enumerate(chosen):
        n_inv += 1
        g = next((g for g in groups if set(expected[j]) & set(g) and owner[g[0]] == j), None)
        if g is None:
            fails.append((b, d["id"], "sin grupo propio"))
            continue
        res = p.process_text("\n\f\n".join(pages[k] for k in g), mis_nifs=d["truth"]["_meta"]["mis_nifs"],
                             meta={"ocr": True} if a.escaneados else None)
        t = d["truth"]
        good = all(res.get(k) == t.get(k) for k in KEYS) and (res.get("emisor") or {}).get("nif") == t["emisor"]["nif"]
        ok_inv += good
        if not good:
            fails.append((b, d["id"], {k: (res.get(k), t.get(k)) for k in KEYS if res.get(k) != t.get(k)}))
out = {"lotes": a.lotes, "facturas": n_inv, "lotes_partidos_exactamente": round(exact / a.lotes, 4),
       "facturas_todos_clave": round(ok_inv / n_inv, 4), "lotes_mal_partidos": split_fails[:10],
       "fallos": [str(f) for f in fails[:20]]}
(ROOT / "eval" / ("lotes-realistas-escaneados.json" if a.escaneados else "lotes-realistas.json")).write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
