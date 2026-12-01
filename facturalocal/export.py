"""CSV / JSON export for gestorías and accounting software. Mapping: docs/exportacion.md."""
from __future__ import annotations

import csv
import io
import json

from .parse import fmt_eur

CSV_COLUMNS = [
    "id", "estado", "fecha", "numero", "tipo_documento", "direccion",
    "emisor_nif", "emisor_nombre", "receptor_nif", "receptor_nombre",
    "base_imponible", "base_21", "cuota_21", "base_10", "cuota_10", "base_4", "cuota_4", "base_0",
    "base_otros", "cuota_otros", "cuota_iva", "recargo_equivalencia", "suplidos", "tipo_irpf", "retencion_irpf", "total",
    "categoria", "cuenta_pgc", "confianza", "requiere_revision", "motivos", "archivo", "sha256",
]


def row_for(doc: dict, decimal_comma: bool = True) -> dict:
    f = doc.get("final") or doc.get("resultado") or doc
    m = lambda v: fmt_eur(v, decimal_comma)  # noqa: E731
    by = {21.0: [0.0, 0.0], 10.0: [0.0, 0.0], 4.0: [0.0, 0.0], 0.0: [0.0, 0.0]}
    other = [0.0, 0.0]
    for r in f.get("desglose_iva") or []:
        t = float(r.get("tipo") or 0)
        tgt = by.get(t, other)
        tgt[0] += r.get("base") or 0.0
        tgt[1] += r.get("cuota") or 0.0
    irpf = f.get("retencion_irpf") or {}
    has_rows = bool(f.get("desglose_iva"))
    em, rc = f.get("emisor") or {}, f.get("receptor") or {}
    return {
        "id": doc.get("id", ""), "estado": doc.get("estado", ""), "fecha": f.get("fecha") or "",
        "numero": f.get("numero") or "", "tipo_documento": f.get("tipo_documento") or "",
        "direccion": f.get("direccion") or "", "emisor_nif": em.get("nif") or "", "emisor_nombre": em.get("nombre") or "",
        "receptor_nif": rc.get("nif") or "", "receptor_nombre": rc.get("nombre") or "",
        "base_imponible": m(f.get("base_imponible")),
        "base_21": m(round(by[21.0][0], 2)) if has_rows else "", "cuota_21": m(round(by[21.0][1], 2)) if has_rows else "",
        "base_10": m(round(by[10.0][0], 2)) if has_rows else "", "cuota_10": m(round(by[10.0][1], 2)) if has_rows else "",
        "base_4": m(round(by[4.0][0], 2)) if has_rows else "", "cuota_4": m(round(by[4.0][1], 2)) if has_rows else "",
        "base_0": m(round(by[0.0][0], 2)) if has_rows else "",
        "base_otros": m(round(other[0], 2)) if other[0] else "", "cuota_otros": m(round(other[1], 2)) if other[1] else "",
        "cuota_iva": m(f.get("cuota_iva")), "recargo_equivalencia": m(f.get("recargo_equivalencia") or 0.0) if f.get("es_factura") else "",
        "suplidos": m(f.get("suplidos")) if f.get("suplidos") else "",
        "tipo_irpf": (f"{irpf.get('tipo'):g}" if irpf.get("tipo") is not None else ""),
        "retencion_irpf": m(irpf.get("importe")) if irpf else "",
        "total": m(f.get("total")), "categoria": f.get("categoria") or "", "cuenta_pgc": f.get("cuenta_pgc_sugerida") or "",
        "confianza": (f"{f.get('confianza', 0):.2f}".replace(".", ",") if decimal_comma else f"{f.get('confianza', 0):.2f}"),
        "requiere_revision": "si" if f.get("requiere_revision") else "no",
        "motivos": "|".join(f.get("motivos_revision") or []),
        "archivo": doc.get("archivo") or "", "sha256": doc.get("sha256") or "",
    }


def to_csv(docs: list[dict], decimal_comma: bool = True, sep: str = ";", bom: bool = True) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, delimiter=sep, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    w.writeheader()
    for d in docs:
        w.writerow(row_for(d, decimal_comma))
    return ("﻿" if bom else "") + buf.getvalue()


def to_json(docs: list[dict]) -> str:
    out = []
    for d in docs:
        f = d.get("final") or d.get("resultado") or d
        out.append({"id": d.get("id"), "estado": d.get("estado"), "archivo": d.get("archivo"), "sha256": d.get("sha256"),
                    "factura": f})
    return json.dumps({"documentos": out, "aviso": "Estimación, confírmalo con tu gestor."}, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Libro registro (facturas recibidas / expedidas): one row per IVA rate, as the
# libros registro de IVA are kept. Column layout is orientative (inspired by the
# AEAT libro registro structure), not an official import file. See docs/exportacion.md.
LIBRO_COLUMNS = [
    "ejercicio", "periodo", "fecha_expedicion", "serie_numero", "tipo_factura",
    "nif_pais", "nif_tercero", "nombre_tercero", "base_imponible", "tipo_iva", "cuota_iva",
    "tipo_recargo", "cuota_recargo", "retencion_irpf", "total_factura",
    "categoria", "cuenta_pgc", "estado", "id_registro",
]
# Recargo de equivalencia general rates by IVA rate (orientative; transitional rates vary by year)
RE_POR_TIPO = {21.0: 5.2, 10.0: 1.4, 4.0: 0.5, 5.0: 0.62, 2.0: 0.26, 0.0: 0.0}
TIPO_FACTURA = {"factura": "completa", "factura_simplificada": "simplificada", "rectificativa": "rectificativa"}


def _periodo(fecha: str | None) -> tuple[str, str]:
    if not fecha or len(fecha) < 7:
        return "", ""
    try:
        mes = int(fecha[5:7])
    except ValueError:
        return fecha[:4], ""
    return fecha[:4], f"{(mes - 1) // 3 + 1}T"


def libro_rows(doc: dict, decimal_comma: bool = True) -> list[dict]:
    f = doc.get("final") or doc.get("resultado") or doc
    m = lambda v: fmt_eur(v, decimal_comma)  # noqa: E731
    tercero = (f.get("emisor") if f.get("direccion") != "ingreso" else f.get("receptor")) or {}
    nif = tercero.get("nif") or ""
    pais = nif[:2] if nif[:2].isalpha() and nif[2:3].isalnum() and len(nif) > 9 else ("ES" if nif else "")
    ejercicio, periodo = _periodo(f.get("fecha"))
    rows = [dict(r) for r in (f.get("desglose_iva") or [])] or \
        [{"tipo": None, "base": f.get("base_imponible"), "cuota": f.get("cuota_iva")}]
    # spread the recargo over rows using the standard RE rates when they add up; otherwise first row only
    re_total = f.get("recargo_equivalencia") or 0.0
    if re_total:
        calc = [round((r.get("base") or 0) * RE_POR_TIPO.get(float(r.get("tipo") or 0), 0) / 100, 2) for r in rows]
        if abs(sum(calc) - re_total) <= 0.02 * len(rows):
            for r, c in zip(rows, calc):
                r["re_tipo"], r["re_cuota"] = RE_POR_TIPO.get(float(r.get("tipo") or 0)), c
        else:
            rows[0]["re_cuota"] = re_total
    irpf = (f.get("retencion_irpf") or {}).get("importe")
    out = []
    for i, r in enumerate(rows):
        out.append({
            "ejercicio": ejercicio, "periodo": periodo, "fecha_expedicion": f.get("fecha") or "",
            "serie_numero": f.get("numero") or "", "tipo_factura": TIPO_FACTURA.get(f.get("tipo_documento"), ""),
            "nif_pais": pais, "nif_tercero": nif, "nombre_tercero": tercero.get("nombre") or "",
            "base_imponible": m(r.get("base")),
            "tipo_iva": (f"{r['tipo']:g}".replace(".", ",") if decimal_comma else f"{r['tipo']:g}") if r.get("tipo") is not None else "",
            "cuota_iva": m(r.get("cuota")),
            "tipo_recargo": (f"{r['re_tipo']:g}".replace(".", ",") if decimal_comma else f"{r['re_tipo']:g}") if r.get("re_tipo") else "",
            "cuota_recargo": m(r.get("re_cuota")) if r.get("re_cuota") else "",
            # invoice-level amounts only on the first row so column sums stay correct
            "retencion_irpf": m(irpf) if irpf and i == 0 else "",
            "total_factura": m(f.get("total")) if i == 0 else "",
            "categoria": f.get("categoria") or "", "cuenta_pgc": f.get("cuenta_pgc_sugerida") or "",
            "estado": doc.get("estado", ""), "id_registro": doc.get("id", ""),
        })
    return out


def to_libro_csv(docs: list[dict], libro: str = "recibidas", decimal_comma: bool = True, sep: str = ";",
                 bom: bool = True) -> str:
    """libro = 'recibidas' (gastos) | 'expedidas' (ingresos). Sorted by date."""
    want = "gasto" if libro == "recibidas" else "ingreso"
    sel = [d for d in docs if ((d.get("final") or d.get("resultado") or d).get("direccion")) == want]
    sel.sort(key=lambda d: ((d.get("final") or d.get("resultado") or d).get("fecha") or "", d.get("id") or 0))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=LIBRO_COLUMNS, delimiter=sep, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    w.writeheader()
    for d in sel:
        for r in libro_rows(d, decimal_comma):
            w.writerow(r)
    return ("﻿" if bom else "") + buf.getvalue()


# ---------------------------------------------------------------------------
# Export templates: the gestoría describes its program's import columns in a small JSON file.
#   {"separador": ";", "decimal": "coma", "formato_fecha": "%d/%m/%Y", "filas": "factura" | "tipo_iva",
#    "libro": null | "recibidas" | "expedidas", "cabecera": true,
#    "columnas": [{"nombre": "Fecha", "campo": "fecha"}, {"nombre": "Cuenta", "valor": "400"}, ...]}
# "campo" is any column of the standard CSV (filas=factura) or of the libro registro (filas=tipo_iva).
class PlantillaError(ValueError):
    pass


def _fmt_fecha(v: str, fmt: str | None) -> str:
    if not v or not fmt:
        return v or ""
    import datetime as dt

    try:
        return dt.date.fromisoformat(v).strftime(fmt)
    except ValueError:
        return v


def to_template(docs: list[dict], tpl: dict) -> str:
    filas = tpl.get("filas", "factura")
    if filas not in ("factura", "tipo_iva"):
        raise PlantillaError("'filas' debe ser 'factura' o 'tipo_iva'")
    cols = tpl.get("columnas") or []
    if not cols:
        raise PlantillaError("la plantilla no tiene 'columnas'")
    valid = set(CSV_COLUMNS if filas == "factura" else LIBRO_COLUMNS)
    for c in cols:
        if "campo" in c and c["campo"] not in valid:
            raise PlantillaError(f"campo desconocido '{c['campo']}' (válidos: {', '.join(sorted(valid))})")
        if "campo" not in c and "valor" not in c:
            raise PlantillaError(f"columna sin 'campo' ni 'valor': {c}")
    comma = tpl.get("decimal", "coma") == "coma"
    fecha_cols = {"fecha", "fecha_expedicion"}
    libro = tpl.get("libro")
    sel = docs
    if libro:
        want = "gasto" if libro == "recibidas" else "ingreso"
        sel = [d for d in docs if ((d.get("final") or d.get("resultado") or d).get("direccion")) == want]
    rows: list[dict] = []
    for d in sel:
        rows += libro_rows(d, comma) if filas == "tipo_iva" else [row_for(d, comma)]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=tpl.get("separador", ";"), lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    if tpl.get("cabecera", True):
        w.writerow([c.get("nombre", c.get("campo", "")) for c in cols])
    for r in rows:
        w.writerow([(_fmt_fecha(r.get(c["campo"], ""), tpl.get("formato_fecha")) if c.get("campo") in fecha_cols
                     else r.get(c["campo"], "")) if "campo" in c else c["valor"] for c in cols])
    return ("﻿" if tpl.get("bom", True) else "") + buf.getvalue()


# ---------------------------------------------------------------------------
# Third parties (suppliers / clients) master list, to create the accounts in the accounting program
# before importing the invoices. Account numbers are left to the gestoría (only the group is suggested).
TERCEROS_COLUMNS = ["tipo", "nif", "nif_pais", "nombre", "facturas", "total", "categoria_habitual", "cuenta_grupo"]


def to_terceros_csv(docs: list[dict], decimal_comma: bool = True, sep: str = ";", bom: bool = True) -> str:
    from collections import Counter, defaultdict

    acc: dict = defaultdict(lambda: {"nombre": None, "n": 0, "total": 0.0, "cats": Counter()})
    for d in docs:
        f = d.get("final") or d.get("resultado") or d
        if not f.get("es_factura") or d.get("estado") == "descartado":
            continue
        tipo = "proveedor" if f.get("direccion") != "ingreso" else "cliente"
        p = (f.get("emisor") if tipo == "proveedor" else f.get("receptor")) or {}
        if not p.get("nif"):
            continue
        a = acc[(tipo, p["nif"])]
        a["nombre"] = a["nombre"] or p.get("nombre")
        a["n"] += 1
        a["total"] += f.get("total") or 0.0
        if tipo == "proveedor" and f.get("categoria"):
            a["cats"][f["categoria"]] += 1
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=TERCEROS_COLUMNS, delimiter=sep, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    w.writeheader()
    for (tipo, nif), a in sorted(acc.items(), key=lambda kv: (kv[0][0], (kv[1]["nombre"] or "").lower())):
        pais = nif[:2] if nif[:2].isalpha() and len(nif) > 9 else "ES"
        w.writerow({"tipo": tipo, "nif": nif, "nif_pais": pais, "nombre": a["nombre"] or "", "facturas": a["n"],
                    "total": fmt_eur(round(a["total"], 2), decimal_comma),
                    "categoria_habitual": a["cats"].most_common(1)[0][0] if a["cats"] else "",
                    "cuenta_grupo": "400" if tipo == "proveedor" else "430"})
    return ("\ufeff" if bom else "") + buf.getvalue()
