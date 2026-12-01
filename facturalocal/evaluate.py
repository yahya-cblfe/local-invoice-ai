"""Eval harness: score the pipeline against synthetic ground truth."""
from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import nif as N
from .parse import norm_text

KEY_FIELDS = ["emisor.nif", "numero", "fecha", "base_imponible", "cuota_iva", "total"]
FIELDS = ["emisor.nif", "emisor.nombre", "receptor.nif", "numero", "fecha", "base_imponible", "cuota_iva",
          "total", "retencion_irpf", "recargo_equivalencia"]


def _get(d, path):
    for p in path.split("."):
        d = (d or {}).get(p) if isinstance(d, dict) else None
    return d


def norm_name(s):
    if not s:
        return None
    s = norm_text(s)
    s = re.sub(r"[^a-z0-9 ]", "", s)
    s = re.sub(r"\b(sl|slu|sa|scoop|s l|s a)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def field_ok(field: str, pred: dict, truth: dict) -> bool:
    if field == "retencion_irpf":
        a, b = (pred.get("retencion_irpf") or {}).get("importe"), (truth.get("retencion_irpf") or {}).get("importe")
        if a is None or b is None:
            return a is None and b is None
        return abs(abs(a) - abs(b)) <= 0.011
    if field == "recargo_equivalencia":
        return abs((pred.get(field) or 0) - (truth.get(field) or 0)) <= 0.011
    a, b = _get(pred, field), _get(truth, field)
    if field.endswith(".nif"):
        return N.normalize(a) == N.normalize(b)
    if field.endswith(".nombre"):
        return norm_name(a) == norm_name(b)
    if field == "numero":
        return (a or "").strip().upper() == (b or "").strip().upper() if (a or b) else True
    if field in ("base_imponible", "cuota_iva", "total"):
        if a is None or b is None:
            return a is None and b is None
        return abs(a - b) <= 0.011
    return a == b


def evaluate(pipeline, rows: list[dict], today: dt.date | None = None, label: str = "") -> dict:
    today = today or dt.date(2026, 11, 25)
    fld_ok = Counter()
    fld_n = Counter()
    per_layout = defaultdict(lambda: Counter())
    det = Counter()
    tipo_ok = 0
    dir_ok = dir_n = 0
    cat_ok = cat_n = 0
    cat_conf = Counter()
    mism = Counter()
    review = Counter()
    lat = []
    errors = []
    for r in rows:
        truth = r["truth"]
        meta = truth.get("_meta", {})
        t0 = time.perf_counter()
        # text came from OCR: scanned files, or synthetic text with simulated OCR noise (the product knows this from ingest)
        ocr = str(r.get("id", "")).lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff")) or bool(meta.get("ocr_noise"))
        kw = dict(mis_nifs=meta.get("mis_nifs"), today=today, meta={"ocr": True} if ocr else None)
        if r.get("text_alt") is not None and hasattr(pipeline, "process_dual") and getattr(pipeline, "usar_ocr2", True):
            pred = pipeline.process_dual(r["text"], r["text_alt"], **kw)  # second OCR reading (ocr2.py)
        else:
            pred = pipeline.process_text(r["text"], **kw)
        lat.append((time.perf_counter() - t0) * 1000)
        te, pe = truth["es_factura"], pred["es_factura"]
        det[("tp" if te and pe else "fn" if te else "fp" if pe else "tn")] += 1
        tipo_ok += pred["tipo_documento"] == truth["tipo_documento"]
        if not te:
            continue
        lay = meta.get("layout", "?")
        all_ok = True
        for f in FIELDS:
            ok = pe and field_ok(f, pred, truth)
            fld_ok[f] += ok
            fld_n[f] += 1
            if f in KEY_FIELDS:
                all_ok &= ok
                per_layout[lay]["n_field"] += 1
                per_layout[lay]["ok_field"] += ok
            if not ok and len(errors) < 400:
                errors.append({"id": r.get("id"), "layout": lay, "campo": f, "pred": _get(pred, f) if f not in ("retencion_irpf",) else pred.get(f),
                               "real": _get(truth, f) if f not in ("retencion_irpf",) else truth.get(f)})
        fld_ok["_todos_clave"] += all_ok
        fld_n["_todos_clave"] += 1
        per_layout[lay]["docs"] += 1
        per_layout[lay]["all_ok"] += all_ok
        if pe:
            dir_n += 1
            dir_ok += pred.get("direccion") == truth["direccion"]
            if truth["direccion"] == "gasto":
                cat_n += 1
                cat_ok += pred.get("categoria") == truth["categoria"]
                cat_conf[(truth["categoria"], pred.get("categoria"))] += 1
            flagged = any(c["regla"] in ("cuadre_total", "cuota_por_tipo", "suma_bases", "importe_deducido") and c.get("ok") is False
                          for c in pred.get("validaciones", []))
            if meta.get("descuadre"):
                mism["tampered"] += 1
                mism["tampered_flagged"] += flagged
            else:
                mism["clean"] += 1
                mism["clean_flagged"] += flagged
        review["n"] += 1
        review["revision"] += bool(pred.get("requiere_revision"))
        if pred.get("requiere_revision") and all_ok and not meta.get("descuadre"):
            review["revision_innecesaria"] += 1
        if not pred.get("requiere_revision") and not all_ok:
            review["error_sin_revision"] += 1

    n_det = sum(det.values())
    prec = det["tp"] / max(1, det["tp"] + det["fp"])
    rec = det["tp"] / max(1, det["tp"] + det["fn"])
    res = {
        "label": label,
        "fecha_eval": dt.datetime.now().isoformat(timespec="seconds"),
        "n_docs": len(rows),
        "n_facturas": fld_n["_todos_clave"],
        "deteccion": {"accuracy": round((det["tp"] + det["tn"]) / max(1, n_det), 4), "precision": round(prec, 4),
                      "recall": round(rec, 4), "matriz": dict(det)},
        "tipo_documento_accuracy": round(tipo_ok / max(1, n_det), 4),
        "campos": {f: round(fld_ok[f] / max(1, fld_n[f]), 4) for f in [*FIELDS, "_todos_clave"]},
        "direccion_accuracy": round(dir_ok / max(1, dir_n), 4),
        "categoria_accuracy": round(cat_ok / max(1, cat_n), 4),
        "descuadre": {
            "recall_manipuladas": round(mism["tampered_flagged"] / max(1, mism["tampered"]), 4),
            "falsas_alarmas_limpias": round(mism["clean_flagged"] / max(1, mism["clean"]), 4),
            "n_manipuladas": mism["tampered"], "n_limpias": mism["clean"],
        },
        "revision": {"tasa": round(review["revision"] / max(1, review["n"]), 4),
                     "errores_sin_revision": round(review["error_sin_revision"] / max(1, review["n"]), 4),
                     "revision_innecesaria": round(review["revision_innecesaria"] / max(1, review["n"]), 4)},
        "latencia_ms": {"p50": round(statistics.median(lat), 2) if lat else None,
                        "p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 2) if lat else None},
        "por_layout": {k: {"docs": v["docs"], "todos_clave": round(v["all_ok"] / max(1, v["docs"]), 4),
                           "campos_clave": round(v["ok_field"] / max(1, v["n_field"]), 4)} for k, v in sorted(per_layout.items())},
        "confusion_categoria_top": [{"real": a, "pred": b, "n": n} for (a, b), n in cat_conf.most_common(60) if a != b][:15],
        "_errores": errors,
    }
    return res


def save(res: dict, out_dir: Path, name: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{name}.json"
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return p
