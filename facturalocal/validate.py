"""Validators: arithmetic, tax ids, dates, IVA rates. Pure functions."""
from __future__ import annotations

import datetime as dt

from . import nif as N

VALID_IVA = {0.0, 4.0, 10.0, 21.0, 5.0, 2.0, 7.5}  # 5/2/7.5: temporary reduced rates 2022-2024


def tolerance(n_rows: int) -> float:
    return max(0.02, 0.01 * (n_rows + 1))


def check_total(doc: dict) -> dict:
    """base + IVA + RE − IRPF = total, within rounding tolerance."""
    base, cuota, total = doc.get("base_imponible"), doc.get("cuota_iva"), doc.get("total")
    if base is None or cuota is None or total is None:
        return {"regla": "cuadre_total", "ok": None, "detalle": "faltan importes para comprobar"}
    re_ = doc.get("recargo_equivalencia") or 0.0
    sup = doc.get("suplidos") or 0.0
    irpf = (doc.get("retencion_irpf") or {}).get("importe") or 0.0
    expected = round(base + cuota + re_ + sup - irpf, 2)
    diff = round(total - expected, 2)
    tol = tolerance(len(doc.get("desglose_iva") or []))
    ok = abs(diff) <= tol
    det = (f"base {base:.2f} + IVA {cuota:.2f}" + (f" + RE {re_:.2f}" if re_ else "") + (f" + suplidos {sup:.2f}" if sup else "") +
           (f" − IRPF {irpf:.2f}" if irpf else "") + f" = {expected:.2f}; total impreso {total:.2f}")
    if not ok:
        det += f" (diferencia {diff:+.2f})"
    return {"regla": "cuadre_total", "ok": ok, "detalle": det, "diferencia": diff}


def check_rows(doc: dict) -> list[dict]:
    out = []
    rows = doc.get("desglose_iva") or []
    for r in rows:
        t, b, c = r.get("tipo"), r.get("base"), r.get("cuota")
        if t is None:
            continue
        if t not in VALID_IVA:
            out.append({"regla": "tipo_iva", "ok": False, "detalle": f"tipo de IVA {t:g}% no habitual en España"})
            continue
        if b is None or c is None:
            continue
        exp = round(b * t / 100, 2)
        ok = abs(exp - c) <= 0.02 + abs(b) * 0.0001
        out.append({"regla": "cuota_por_tipo", "ok": ok,
                    "detalle": f"{b:.2f} × {t:g}% = {exp:.2f}; cuota impresa {c:.2f}"})
    if len(rows) > 1 and doc.get("base_imponible") is not None:
        s = round(sum((r.get("base") or 0) for r in rows), 2)
        ok = abs(s - doc["base_imponible"]) <= tolerance(len(rows))
        out.append({"regla": "suma_bases", "ok": ok, "detalle": f"suma de bases {s:.2f} vs base {doc['base_imponible']:.2f}"})
    return out


def check_nifs(doc: dict) -> list[dict]:
    out = []
    for side in ("emisor", "receptor"):
        v = (doc.get(side) or {}).get("nif")
        if not v:
            if side == "emisor":
                out.append({"regla": "nif_emisor", "ok": False, "detalle": "no se encontró NIF/CIF del emisor"})
            continue
        k = N.kind(v)
        out.append({"regla": f"nif_{side}", "ok": k is not None,
                    "detalle": (f"{v}: NIF-IVA europeo (formato correcto; dígito de control no verificado)" if k == "VAT_UE" else
                                f"{v}: número de IVA del Reino Unido (formato correcto; no verificado)" if k == "VAT_GB" else
                                f"{v}: {k} con dígito de control correcto") if k else f"{v}: dígito de control incorrecto o formato no español"})
    return out


def check_date(doc: dict, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    f = doc.get("fecha")
    if not f:
        return {"regla": "fecha", "ok": False, "detalle": "fecha no encontrada"}
    try:
        d = dt.date.fromisoformat(f)
    except ValueError:
        return {"regla": "fecha", "ok": False, "detalle": f"fecha ilegible: {f}"}
    if d > today + dt.timedelta(days=7):
        return {"regla": "fecha", "ok": False, "detalle": f"fecha futura ({f})"}
    if d < today - dt.timedelta(days=365 * 5):
        return {"regla": "fecha", "ok": False, "detalle": f"fecha muy antigua ({f}), fuera del plazo habitual"}
    return {"regla": "fecha", "ok": True, "detalle": f"{f}"}


def validate(doc: dict, today: dt.date | None = None) -> list[dict]:
    if not doc.get("es_factura"):
        return []
    checks = [check_total(doc)] + check_rows(doc) + check_nifs(doc) + [check_date(doc, today)]
    if not doc.get("numero"):
        checks.append({"regla": "numero", "ok": False, "detalle": "número de factura no encontrado"})
    if doc.get("total") is not None and doc.get("tipo_documento") != "rectificativa" and doc["total"] < 0:
        checks.append({"regla": "signo", "ok": False, "detalle": "importe negativo en una factura no rectificativa"})
    return checks
