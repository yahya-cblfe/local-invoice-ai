"""Second reader: an independent model reads the same document; its agreement decides what is accepted unattended.

Policy (DECISIONS.md D7):
  veto     a document the pipeline would accept automatically is accepted only if the second reader agrees on every
           key field; any disagreement sends it to review (reason `segundo_lector`). Can only add reviews.
  rescate  additionally, a document in review only for "soft" reasons (low confidence, two OCR readings differ,
           rules/model differ) is accepted when the second reader agrees on every key field and the arithmetic
           check passes.
"""
from __future__ import annotations

import re

CLAVE = ("emisor.nif", "numero", "fecha", "base_imponible", "cuota_iva", "total")
IMPORTES = ("base_imponible", "cuota_iva", "total")
BLANDOS = ("ocr_discrepante", "discrepancia_modelo", "confianza_global_baja")


def _nif(v) -> str | None:
    if not v:
        return None
    s = re.sub(r"[^0-9A-Z]", "", str(v).upper())
    return s[2:] if s.startswith("ES") and len(s) > 9 else s or None


def _num(v) -> str | None:
    if v in (None, ""):
        return None
    return re.sub(r"[^0-9A-Z]", "", str(v).upper()) or None


def _importe(v) -> float | None:
    try:
        return None if v is None else round(float(v), 2)
    except (TypeError, ValueError):
        return None


def _valor(d: dict, k: str):
    if k == "emisor.nif":
        return _nif((d.get("emisor") or {}).get("nif"))
    if k == "numero":
        return _num(d.get("numero"))
    if k == "fecha":
        return str(d["fecha"])[:10] if d.get("fecha") else None
    return _importe(d.get(k))


def no_creibles(lectura: dict, texto: str | None) -> set[str]:
    """Fields of the second reading that are not credible on their own, so they cannot veto (policy 'creible'):
    amounts that do not add up among themselves, an issuer NIF with a wrong check digit, a number not in the text."""
    from . import nif as N
    fuera = set()
    b, c, t = (_importe(lectura.get(k)) for k in IMPORTES)
    re_ = _importe(lectura.get("recargo_equivalencia")) or 0.0
    irpf = _importe((lectura.get("retencion_irpf") or {}).get("importe")) or 0.0
    if None in (b, c, t) or min(abs(b + c + re_ - abs(irpf) - t), abs(b + c + re_ - t)) > 0.02:
        fuera |= set(IMPORTES)
    n = (lectura.get("emisor") or {}).get("nif")
    if n and not N.is_valid(_nif(n)):
        fuera.add("emisor.nif")
    num = _num(lectura.get("numero"))
    if num and texto is not None and num not in re.sub(r"[^0-9A-Z]", "", texto.upper()):
        fuera.add("numero")
    return fuera


def discrepancias(doc: dict, lectura: dict, texto: str | None = None, creible: bool = False) -> list[str]:
    """Key fields where the second reading differs from the document (a value against nothing also differs).
    With `creible`, fields the reader itself cannot back up (see no_creibles) are not counted."""
    if bool(doc.get("es_factura")) != bool(lectura.get("es_factura")):
        return ["es_factura"]
    if not doc.get("es_factura"):
        return []
    ignorar = no_creibles(lectura, texto) if creible else set()
    dif = []
    for k in CLAVE:
        if k in ignorar:
            continue
        a, b = _valor(doc, k), _valor(lectura, k)
        if k in IMPORTES and a is not None and b is not None:
            if abs(a - b) > 0.011:
                dif.append(k)
        elif a != b:
            dif.append(k)
    return dif


def _blando(motivo: str) -> bool:
    return motivo.startswith("baja_confianza:") or motivo in BLANDOS


def aplicar(doc: dict, lectura: dict | None, modelo: str, rescate: bool = False, texto: str | None = None,
            creible: bool = False) -> dict:
    """Apply the agreement policy in place and return the document. `lectura` None (model failed) changes nothing."""
    if lectura is None:
        doc["segundo_lector"] = {"modelo": modelo, "estado": "sin_respuesta"}
        return doc
    dif = discrepancias(doc, lectura, texto, creible)
    doc["segundo_lector"] = {"modelo": modelo, "estado": "coincide" if not dif else "difiere", "difiere": dif}
    motivos = doc.setdefault("motivos_revision", [])
    checks = doc.setdefault("validaciones", [])
    if dif and not doc.get("requiere_revision"):
        doc["requiere_revision"] = True
        motivos.append("segundo_lector")
        checks.append({"regla": "segundo_lector", "ok": False,
                       "detalle": "un segundo modelo lee distinto: " + ", ".join(dif).replace("_", " ")})
    elif (rescate and not dif and doc.get("requiere_revision") and motivos and all(_blando(m) for m in motivos)
          and (not doc.get("es_factura") or any(c.get("regla") == "cuadre_total" and c.get("ok") for c in checks))):
        doc["requiere_revision"] = False
        doc["motivos_revision"] = []
        doc["motivos_rescatados"] = motivos
        checks.append({"regla": "segundo_lector", "ok": True,
                       "detalle": "dos lectores independientes coinciden en todos los datos clave y los importes cuadran"})
    return doc
