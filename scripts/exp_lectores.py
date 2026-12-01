#!/usr/bin/env python3
"""Tiers by hardware (DECISIONS D7): fine-tuned and general Ollama models as sole extractor or as second reader.

Two steps, so the expensive model calls run once and every policy is scored from the same answers:

  llamar   call one model on every document and cache the raw answer + latency (eval/lectores/<modelo>.jsonl).
           GPU runs go under the shared lock, e.g.
             flock …/gpu.lock .venv/bin/python scripts/exp_lectores.py llamar --modelo qwen3:4b
           CPU-only latency figure (num_gpu 0, a few documents, outside the lock):
             .venv/bin/python scripts/exp_lectores.py llamar --modelo qwen3:4b --cpu --n 8
  puntuar  score every configuration from the caches (CPU, no model calls) → eval/lectores-resultados.json

Documents: 120-doc bench (holdout, holdout2, eval_jpg; first 40 each), sets 17–19 (eval/ciego2..4) per type, and
tuning sets tickets_foto_ajuste + fotos_movil (policy choices are made on bench + tuning, never on sets 17–19).
Fine-tuned models (facturalocal*) read the primary OCR text, as in the product; general models read both OCR readings.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.config import Config  # noqa: E402
from facturalocal.evaluate import KEY_FIELDS, field_ok  # noqa: E402
from facturalocal.llm import GeneralExtractor, LLMUnavailable, OllamaExtractor  # noqa: E402
from facturalocal.pipeline import Pipeline  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402

CACHE = ROOT / "eval" / "lectores"
HOST_FT = "http://127.0.0.1:11435"  # this repo's Ollama (fine-tuned models)
HOST_GEN = "http://127.0.0.1:11434"  # shared Ollama (general models)

# (group, path, first n, type)
CONJUNTOS = [("banco", "data/holdout.jsonl", 40, "digital"), ("banco", "data/holdout2.jsonl", 40, "digital"),
             ("banco", "data/eval_jpg.jsonl", 40, "escaneado")]
for _s, _d in ((17, "ciego2"), (18, "ciego3"), (19, "ciego4")):
    CONJUNTOS += [(f"set{_s}", f"eval/{_d}/realistas{_s}.jsonl", 0, "digital"),
                  (f"set{_s}", f"eval/{_d}/escaneado.jsonl", 0, "escaneado"),
                  (f"set{_s}", f"eval/{_d}/fotos.jsonl", 0, "foto"),
                  (f"set{_s}", f"eval/{_d}/tickets.jsonl", 0, "ticket")]
CONJUNTOS += [("ajuste", "eval/tickets_foto_ajuste.jsonl", 0, "ticket"), ("ajuste", "eval/fotos_movil.jsonl", 0, "foto")]


def filas():
    for grupo, path, n, tipo in CONJUNTOS:
        rows = read_jsonl(ROOT / path)
        for r in rows[:n] if n else rows:
            yield grupo, tipo, Path(path).stem, r


def es_ft(modelo: str) -> bool:
    return modelo.startswith("facturalocal")


def clave(modelo: str, text: str, alt: str | None) -> str:
    entrada = text if es_ft(modelo) else text + "\x00" + (alt or "")
    return hashlib.sha1(entrada.encode()).hexdigest()


def cargar(modelo: str, cpu: bool = False) -> dict:
    f = CACHE / f"{modelo.replace(':', '_').replace('/', '_')}{'-cpu' if cpu else ''}.jsonl"
    return {(d := json.loads(x))["k"]: d for x in f.read_text().splitlines()} if f.is_file() else {}


def ps(host: str) -> list:
    try:
        with urllib.request.urlopen(f"{host}/api/ps", timeout=3) as r:
            return [{"modelo": m["name"], "ram_total_gb": round(m["size"] / 2**30, 2), "vram_gb": round(m.get("size_vram", 0) / 2**30, 2)}
                    for m in json.loads(r.read()).get("models", [])]
    except OSError:
        return []


def llamar(a):
    host = a.host or (HOST_FT if es_ft(a.modelo) else HOST_GEN)
    cls = OllamaExtractor if es_ft(a.modelo) else GeneralExtractor
    ext = cls(host, a.modelo, timeout=900, cpu_only=a.cpu, num_thread=a.hilos)
    assert ext.available(), f"{a.modelo} no está en {host}"
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{a.modelo.replace(':', '_').replace('/', '_')}{'-cpu' if a.cpu else ''}.jsonl"
    hecho = cargar(a.modelo, a.cpu)
    todo = [(g, t, s, r) for g, t, s, r in filas() if not a.grupos or g in a.grupos.split(",")]
    if a.n:
        todo = todo[:: max(1, len(todo) // a.n)][: a.n]
    try:  # load
        ext.extract("Factura 1\nTotal 1,00") if es_ft(a.modelo) else ext.extract("Factura 1\nTotal 1,00", text_alt=None)
    except LLMUnavailable:
        pass
    mem = ps(host)
    lat = []
    with f.open("a", encoding="utf-8") as out:
        for i, (g, t, s, r) in enumerate(todo):
            k = clave(a.modelo, r["text"], r.get("text_alt"))
            if k in hecho:
                continue
            t0 = time.perf_counter()
            rec = {"k": k, "id": r["id"], "conjunto": s}
            try:
                rec["raw"] = ext.extract(r["text"]) if es_ft(a.modelo) else ext.extract(r["text"], text_alt=r.get("text_alt"))
            except LLMUnavailable as e:
                rec["err"] = str(e)[:200]
            rec["ms"] = round((time.perf_counter() - t0) * 1000)
            lat.append(rec["ms"])
            hecho[k] = rec
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            if i % 25 == 24:
                print(f"{i + 1}/{len(todo)} p50 {statistics.median(lat) / 1000:.2f}s", flush=True)
    mem = ps(host) or mem
    meta = {"modelo": a.modelo, "cpu": a.cpu, "n": len(lat), "s_p50": round(statistics.median(lat) / 1000, 2) if lat else None,
            "s_media": round(statistics.mean(lat) / 1000, 2) if lat else None, "memoria": mem}
    (CACHE / f"{f.stem}.meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


class Cacheado:
    """Stands in for an Ollama extractor: answers from the cache of `llamar`."""

    def __init__(self, modelo: str):
        self.modelo, self.cache, self.alt, self.fallos = modelo, cargar(modelo), None, 0

    def available(self):
        return True

    def extract(self, text, mis_nifs=None, text_alt=None):
        rec = self.cache.get(clave(self.modelo, text, text_alt if text_alt is not None else self.alt))
        if rec is None or "raw" not in rec:
            self.fallos += rec is None
            raise LLMUnavailable("sin respuesta en caché")
        return json.loads(json.dumps(rec["raw"]))


def pipeline(modo: str, modelo: str | None = None, segundo: str | None = None, rescate: bool = False,
             veto: str = "estricto") -> Pipeline:
    p = Pipeline(Config(modo="reglas"))
    p.cfg.modo = modo
    p.cfg.rescate = rescate
    p.cfg.veto = veto
    if modelo:
        p.llm = Cacheado(modelo)
    if segundo:
        p.cfg.segundo_lector = segundo
        p.segundo = Cacheado(segundo)
        if not es_ft(segundo):  # make _segundo_lector pass both readings
            p.segundo.__class__ = type("CacheadoGeneral", (Cacheado, GeneralExtractor), {})
    p.usar_ocr2 = True
    return p


def puntuar_config(nombre, p, sola_lectura=False):
    res = {}
    for g, t, s, r in filas():
        tr = r["truth"]
        meta = tr.get("_meta") or {}
        ocr = str(r["id"]).lower().endswith((".jpg", ".jpeg", ".png")) or bool(meta.get("ocr_noise"))
        kw = dict(mis_nifs=meta.get("mis_nifs"), today=dt.date(2026, 11, 25), meta={"ocr": True} if ocr else None)
        if isinstance(p.llm, Cacheado):
            p.llm.alt = r.get("text_alt")
        if sola_lectura or not r.get("text_alt"):
            d = p.process_text(r["text"], **kw)
        else:
            d = p.process_dual(r["text"], r.get("text_alt"), **kw)
        ok = d["es_factura"] == tr["es_factura"] and (not tr["es_factura"] or all(field_ok(k, d, tr) for k in KEY_FIELDS))
        c = res.setdefault(f"{g}/{t}", {"n": 0, "facturas": 0, "todos_clave": 0, "auto_ok": 0, "revision": 0, "error_mudo": 0})
        c["n"] += 1
        if tr["es_factura"]:
            c["facturas"] += 1
            c["todos_clave"] += d["es_factura"] and all(field_ok(k, d, tr) for k in KEY_FIELDS)
        c["revision" if d["requiere_revision"] else "auto_ok" if ok else "error_mudo"] += 1
    return res


def puntuar(a):
    modelos_ft = [m for m in ("facturalocal", "facturalocal-v3") if cargar(m)]
    generales = [m for m in a.generales.split(",") if cargar(m)]
    configs = [("reglas", lambda: pipeline("reglas"))]
    if "facturalocal" in modelos_ft:
        configs.append(("hibrido_v1", lambda: pipeline("hibrido", "facturalocal")))
        if "facturalocal-v3" in modelos_ft:
            configs.append(("hibrido_v1+v3_veto", lambda: pipeline("hibrido", "facturalocal", "facturalocal-v3")))
            configs.append(("hibrido_v1+v3_creible", lambda: pipeline("hibrido", "facturalocal", "facturalocal-v3", veto="creible")))
            configs.append(("hibrido_v1+v3_rescate", lambda: pipeline("hibrido", "facturalocal", "facturalocal-v3", True)))
    for m in generales:
        configs.append((f"solo_{m}", lambda m=m: pipeline("llm", m)))
        if "facturalocal" in modelos_ft:
            configs.append((f"hibrido_v1+{m}_veto", lambda m=m: pipeline("hibrido", "facturalocal", m)))
            configs.append((f"hibrido_v1+{m}_creible", lambda m=m: pipeline("hibrido", "facturalocal", m, veto="creible")))
            configs.append((f"hibrido_v1+{m}_rescate", lambda m=m: pipeline("hibrido", "facturalocal", m, True)))
    out = {}
    for nombre, mk in configs:
        if a.solo and nombre not in a.solo.split(","):
            continue
        p = mk()
        out[nombre] = puntuar_config(nombre, p, sola_lectura=nombre.startswith("solo_"))
        fallos = sum(x.fallos for x in (p.llm, p.segundo) if isinstance(x, Cacheado))
        tot = {k: sum(v[k] for v in out[nombre].values()) for k in ("n", "auto_ok", "revision", "error_mudo")}
        print(f"{nombre:34} {tot}  sin caché: {fallos}", flush=True)
    meta = {f.stem: json.loads(f.read_text()) for f in sorted(CACHE.glob("*.meta.json"))}
    salida = "lectores-resultados.json" if not a.solo else "lectores-resultados-parcial.json"  # never overwrite the full run
    (ROOT / "eval" / salida).write_text(json.dumps({"configs": out, "modelos": meta}, ensure_ascii=False, indent=1))


def tabla(a):
    """Markdown tables from eval/lectores-resultados.json: per group, all-key % per type and auto / review / silent."""
    d = json.loads((ROOT / "eval" / "lectores-resultados.json").read_text())
    grupos = a.grupos.split(",") if a.grupos else ["banco", "set17", "set18", "set19", "set17-19", "ajuste"]
    for g in grupos:
        miembros = ["set17", "set18", "set19"] if g == "set17-19" else [g]
        print(f"\n### {g}\n\n| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |\n|---|---|---|---|---|---|---|---|")
        for nombre, res in d["configs"].items():
            sel = {k: v for k, v in res.items() if k.split("/")[0] in miembros}
            if not sel:
                continue
            cel = []
            for t in ("digital", "escaneado", "foto", "ticket"):
                vs = [v for k, v in sel.items() if k.endswith("/" + t)]
                f, ok = sum(v["facturas"] for v in vs), sum(v["todos_clave"] for v in vs)
                cel.append(f"{100 * ok / f:.1f} %" if f else "—")
            n = sum(v["n"] for v in sel.values())
            au, rv, mu = (sum(v[k] for v in sel.values()) for k in ("auto_ok", "revision", "error_mudo"))
            print(f"| {nombre} | " + " | ".join(cel) + f" | {au}/{n} | {100 * rv / n:.0f} % | **{mu}** |")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("llamar")
    l.add_argument("--modelo", required=True)
    l.add_argument("--host", default=None)
    l.add_argument("--cpu", action="store_true")
    l.add_argument("--hilos", type=int, default=None)
    l.add_argument("--n", type=int, default=0)
    l.add_argument("--grupos", default="")
    s = sub.add_parser("puntuar")
    s.add_argument("--generales", default="qwen3:1.7b,qwen3:4b,qwen3:8b,qwen3:14b")
    s.add_argument("--solo", default="")
    t = sub.add_parser("tabla")
    t.add_argument("--grupos", default="")
    a = ap.parse_args()
    {"llamar": llamar, "puntuar": puntuar, "tabla": tabla}[a.cmd](a)


if __name__ == "__main__":
    main()
