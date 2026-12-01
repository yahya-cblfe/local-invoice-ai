"""Pilot report: how well FacturaLocal works on *this client's* documents, measured from the
human review itself (no synthetic data involved).

Two sources of truth, both produced during normal use:
- Review queue: documents sent to review and then corrected/approved → which fields people fix.
- Spot-check audit: a random sample of documents that passed automatically is checked by a human
  (`facturalocal verificar ID` or a correction). Corrections there are *silent errors*: the number that
  matters, because nobody would have looked at those documents.
"""
from __future__ import annotations

import math
import random
from collections import Counter

NO_CAMPO = {"nota", "verificado", "descartar"}


def _get(d: dict, dotted: str):
    cur = d
    for part in dotted.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) < 0.005
    norm = lambda v: str(v).strip().upper() if v is not None else ""  # noqa: E731
    return norm(a) == norm(b)


def campos_cambiados(doc: dict) -> list[str]:
    """Fields whose corrected value differs from what the pipeline produced (approving with the same value is not a fix)."""
    corr = doc.get("correccion") or {}
    return sorted(k for k, v in corr.items() if k not in NO_CAMPO and not _same(_get(doc["resultado"], k), v))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def informe(docs: list[dict]) -> dict:
    facturas = [d for d in docs if d["resultado"].get("es_factura")]
    no_fact = len(docs) - len(facturas)
    auto = [d for d in facturas if not d["resultado"].get("requiere_revision")]
    a_revision = [d for d in facturas if d["resultado"].get("requiere_revision")]
    revisadas = [d for d in a_revision if d["estado"] in ("corregido", "descartado")]
    pendientes = [d for d in a_revision if d["estado"] == "revision"]
    motivos = Counter(m.split(":")[0] for d in a_revision for m in d["resultado"].get("motivos_revision") or [])
    fix_rev = Counter(k for d in revisadas if d["estado"] == "corregido" for k in campos_cambiados(d))
    rev_sin_cambios = sum(1 for d in revisadas if d["estado"] == "corregido" and not campos_cambiados(d))
    # audit of documents that passed automatically
    auditadas = [d for d in auto if d.get("correccion")]
    con_error = [d for d in auditadas if campos_cambiados(d)]
    lo, hi = wilson(len(con_error), len(auditadas))
    fix_aud = Counter(k for d in con_error for k in campos_cambiados(d))
    n = len(facturas)
    por_fuente = {}
    for f in sorted({d.get("fuente") or "?" for d in facturas}):
        g = [d for d in facturas if (d.get("fuente") or "?") == f]
        g_auto = [d for d in g if not d["resultado"].get("requiere_revision")]
        g_aud = [d for d in g_auto if d.get("correccion")]
        por_fuente[f] = {"facturas": len(g), "automaticas": len(g_auto), "tasa_automatica": round(len(g_auto) / len(g), 3),
                         "auditadas": len(g_aud), "con_error": sum(1 for d in g_aud if campos_cambiados(d))}
    return {
        "documentos": len(docs), "facturas": n, "no_facturas": no_fact,
        "automaticas": len(auto), "tasa_automatica": round(len(auto) / n, 3) if n else None,
        "enviadas_a_revision": len(a_revision), "revisadas": len(revisadas), "pendientes_revision": len(pendientes),
        "motivos_revision": dict(motivos.most_common()),
        "por_fuente": por_fuente,
        "revision": {"aprobadas_sin_cambios": rev_sin_cambios, "campos_corregidos": dict(fix_rev.most_common())},
        "auditoria": {
            "auditadas": len(auditadas), "con_error": len(con_error),
            "tasa_error_silencioso": round(len(con_error) / len(auditadas), 3) if auditadas else None,
            "intervalo_95": [round(lo, 3), round(hi, 3)] if auditadas else None,
            "campos_corregidos": dict(fix_aud.most_common()),
            "ids_con_error": [d["id"] for d in con_error],
        },
    }


def muestra(docs: list[dict], n: int, semilla: int | None = None) -> list[dict]:
    """Random sample of automatically accepted invoices not audited yet."""
    pool = [d for d in docs if d["resultado"].get("es_factura") and not d["resultado"].get("requiere_revision")
            and not d.get("correccion") and d["estado"] == "ok"]
    return random.Random(semilla).sample(pool, min(n, len(pool)))


FUENTES = {"pdf_texto": "PDF digital", "pdf_ocr": "PDF escaneado", "imagen_ocr": "foto o imagen", "texto": "texto",
           "correo": "correo", "facturae": "factura electrónica (XML)",
           "pdf_facturx": "PDF con XML (Factur-X / ZUGFeRD)"}


def texto(r: dict) -> str:
    pct = lambda v: "—" if v is None else f"{v * 100:.1f} %".replace(".", ",")  # noqa: E731
    L = ["Informe de piloto (documentos de este equipo; nada sale del ordenador)", "",
         f"Documentos: {r['documentos']}  ·  facturas: {r['facturas']}  ·  no facturas: {r['no_facturas']}",
         f"Aceptadas automáticamente: {r['automaticas']} ({pct(r['tasa_automatica'])})",
         f"Enviadas a revisión: {r['enviadas_a_revision']}  ·  revisadas: {r['revisadas']}  ·  pendientes: {r['pendientes_revision']}"]
    if len(r.get("por_fuente") or {}) > 1:
        L.append("Por tipo de documento: " + "  ·  ".join(
            f"{FUENTES.get(k, k)} {v['facturas']} ({pct(v['tasa_automatica'])} automáticas"
            + (f", auditadas {v['auditadas']} con error {v['con_error']}" if v["auditadas"] else "") + ")"
            for k, v in r["por_fuente"].items()))
    if r["motivos_revision"]:
        L.append("Motivos de revisión: " + ", ".join(f"{k} {v}" for k, v in r["motivos_revision"].items()))
    rv = r["revision"]
    L.append(f"En revisión: {rv['aprobadas_sin_cambios']} aprobadas sin cambios; campos corregidos: "
             + (", ".join(f"{k} {v}" for k, v in rv["campos_corregidos"].items()) or "ninguno"))
    a = r["auditoria"]
    L += ["", "Auditoría por muestreo de las aceptadas automáticamente (el riesgo real):"]
    if not a["auditadas"]:
        L.append("  aún no hay auditoría. Saca una muestra con `facturalocal piloto --muestra 20`, compárala con los"
                 " originales y marca cada una con `facturalocal verificar ID` o corrígela con `facturalocal corregir`.")
    else:
        lo, hi = a["intervalo_95"]
        L.append(f"  auditadas {a['auditadas']}, con algún campo mal {a['con_error']} → error silencioso "
                 f"{pct(a['tasa_error_silencioso'])} (intervalo 95 %: {pct(lo)} – {pct(hi)})")
        if a["campos_corregidos"]:
            L.append("  campos: " + ", ".join(f"{k} {v}" for k, v in a["campos_corregidos"].items())
                     + f"  ·  ids: {', '.join(map(str, a['ids_con_error']))}")
        if a["auditadas"] < 30:
            L.append("  (muestra pequeña: el intervalo es ancho; con 30–50 auditadas la cifra ya orienta)")
    return "\n".join(L)
