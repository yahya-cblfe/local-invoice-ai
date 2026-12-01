"""Period summary for the gestor: sums only, no tax computation. Estimación, confírmalo con tu gestor."""
from __future__ import annotations

from collections import defaultdict

AVISO = ("Estimación, confírmalo con tu gestor. Son sumas de las facturas registradas; "
         "no es una liquidación de impuestos ni calcula la cuota de autónomos.")


def resumen(docs: list[dict]) -> dict:
    tot = {d: defaultdict(float) for d in ("ingreso", "gasto")}
    por_cat: dict[str, dict] = defaultdict(lambda: {"n": 0, "base": 0.0, "iva": 0.0, "total": 0.0})
    por_tipo = {d: defaultdict(lambda: {"base": 0.0, "cuota": 0.0}) for d in ("ingreso", "gasto")}
    terceros = {d: defaultdict(lambda: {"nombre": None, "n": 0, "base": 0.0, "iva": 0.0, "total": 0.0}) for d in ("ingreso", "gasto")}
    n = {"ingreso": 0, "gasto": 0}
    pendientes = 0
    for doc in docs:
        f = doc.get("final") or doc.get("resultado") or {}
        if not f.get("es_factura") or doc.get("estado") == "descartado":
            continue
        if doc.get("estado") == "revision":
            pendientes += 1
            continue
        d = f.get("direccion") if f.get("direccion") in ("ingreso", "gasto") else "gasto"
        n[d] += 1
        t = tot[d]
        t["base"] += f.get("base_imponible") or 0
        t["iva"] += f.get("cuota_iva") or 0
        t["recargo"] += f.get("recargo_equivalencia") or 0
        t["irpf"] += ((f.get("retencion_irpf") or {}).get("importe") or 0)
        t["total"] += f.get("total") or 0
        for r in f.get("desglose_iva") or []:
            k = f"{float(r.get('tipo') or 0):g}%"
            por_tipo[d][k]["base"] += r.get("base") or 0
            por_tipo[d][k]["cuota"] += r.get("cuota") or 0
        p = (f.get("emisor") if d == "gasto" else f.get("receptor")) or {}
        tp = terceros[d][p.get("nif") or (p.get("nombre") or "sin identificar")]
        tp["nombre"] = tp["nombre"] or p.get("nombre")
        tp["n"] += 1
        tp["base"] += f.get("base_imponible") or 0
        tp["iva"] += f.get("cuota_iva") or 0
        tp["total"] += f.get("total") or 0
        if d == "gasto":
            c = por_cat[f.get("categoria") or "otros_gastos"]
            c["n"] += 1
            c["base"] += f.get("base_imponible") or 0
            c["iva"] += f.get("cuota_iva") or 0
            c["total"] += f.get("total") or 0
    r2 = lambda x: round(x + 0.0, 2)  # noqa: E731
    return {
        "facturas": n, "pendientes_de_revision": pendientes,
        "ingresos": {k: r2(v) for k, v in tot["ingreso"].items()},
        "gastos": {k: r2(v) for k, v in tot["gasto"].items()},
        "iva_por_tipo": {d: {k: {"base": r2(v["base"]), "cuota": r2(v["cuota"])} for k, v in sorted(por_tipo[d].items(), key=lambda kv: -float(kv[0].rstrip("%")))}
                         for d in por_tipo},
        "gastos_por_categoria": {k: {kk: (r2(vv) if isinstance(vv, float) else vv) for kk, vv in v.items()}
                                 for k, v in sorted(por_cat.items(), key=lambda kv: -kv[1]["total"])},
        "proveedores": _top(terceros["gasto"]),
        "clientes": _top(terceros["ingreso"]),
        "aviso": AVISO,
    }


def _top(d: dict, n: int = 10) -> list[dict]:
    rows = [{"nif": k, "nombre": v["nombre"], "facturas": v["n"], "base": round(v["base"], 2), "iva": round(v["iva"], 2),
             "total": round(v["total"], 2)} for k, v in d.items()]
    return sorted(rows, key=lambda r: -abs(r["total"]))[:n]


def texto(r: dict, desde: str | None, hasta: str | None) -> str:
    m = lambda v: f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")  # noqa: E731
    L = [f"Resumen {desde or 'inicio'} → {hasta or 'hoy'}",
         f"Facturas: {r['facturas']['ingreso']} emitidas, {r['facturas']['gasto']} recibidas"
         + (f"  ({r['pendientes_de_revision']} pendientes de revisión, NO incluidas)" if r["pendientes_de_revision"] else ""), ""]
    for d, lab in (("ingresos", "Emitidas (ingresos)"), ("gastos", "Recibidas (gastos)")):
        t = r[d]
        if t:
            L.append(f"{lab:<22} base {m(t.get('base', 0)):>12}  IVA {m(t.get('iva', 0)):>10}  "
                     f"IRPF {m(t.get('irpf', 0)):>9}  total {m(t.get('total', 0)):>12}")
    for d, lab in (("ingreso", "IVA repercutido por tipo"), ("gasto", "IVA soportado por tipo")):
        if r["iva_por_tipo"][d]:
            L.append(f"\n{lab}:")
            for k, v in r["iva_por_tipo"][d].items():
                L.append(f"  {k:>5}  base {m(v['base']):>12}  cuota {m(v['cuota']):>10}")
    if r["gastos_por_categoria"]:
        L.append("\nGastos por categoría:")
        for k, v in r["gastos_por_categoria"].items():
            L.append(f"  {k:<28} {v['n']:>3}  total {m(v['total']):>12}")
    for key, lab in (("proveedores", "Principales proveedores"), ("clientes", "Principales clientes")):
        if r.get(key):
            L.append(f"\n{lab}:")
            for v in r[key]:
                L.append(f"  {(v['nombre'] or '')[:30]:<31}{v['nif'] or '':<12}{v['facturas']:>3}  total {m(v['total']):>12}")
    L += ["", r["aviso"]]
    return "\n".join(L)
