"""Command line: `facturalocal <orden> ...` (o `python -m facturalocal`)."""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path

from .config import ROOT, Config


def _cfg(a) -> Config:
    over = {}
    if getattr(a, "modo", None):
        over["modo"] = a.modo
    if getattr(a, "mis_nifs", None):
        over["mis_nifs"] = [x.strip() for x in a.mis_nifs.split(",") if x.strip()]
    if getattr(a, "datos", None):
        over["datos_dir"] = Path(a.datos)
    cfg = Config.from_env(**over)
    if getattr(a, "cliente", None):
        from .clientes import config_for
        cfg = config_for(cfg, a.cliente)
    return cfg


def _summary(out: dict) -> str:
    r = out["resultado"]
    if not r["es_factura"]:
        return f"{out['archivo']}: NO ES FACTURA (confianza {r['confianza']:.2f})"
    em = r.get("emisor") or {}
    estado = "REVISAR: " + ", ".join(r["motivos_revision"]) if r["requiere_revision"] else "OK"
    def m(v):
        return "—" if v is None else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    irpf = r.get("retencion_irpf")
    return (f"{out['archivo']}  [{estado}]  #{out.get('id') or '-'}\n"
            f"  {r['tipo_documento']} {r.get('numero') or '?'}  fecha {r.get('fecha') or '?'}  {r.get('direccion')}\n"
            f"  emisor: {em.get('nombre') or '?'} ({em.get('nif') or '?'})\n"
            f"  base {m(r.get('base_imponible'))}  IVA {m(r.get('cuota_iva'))}"
            + (f"  RE {m(r.get('recargo_equivalencia'))}" if r.get("recargo_equivalencia") else "")
            + (f"  IRPF -{m(irpf.get('importe'))}" if irpf else "")
            + f"  TOTAL {m(r.get('total'))}\n"
            f"  categoría: {r.get('categoria')} (cuenta {r.get('cuenta_pgc_sugerida')})  confianza {r['confianza']:.2f}")


def cmd_procesar(a):
    from .ingest import IngestError
    from .service import Service

    svc = Service(_cfg(a))
    paths = []
    for p in a.archivos:
        p = Path(p)
        if p.is_dir():
            from .ingest import SUPPORTED
            paths += sorted(x for x in p.iterdir() if x.is_file() and x.suffix.lower() in SUPPORTED)
        else:
            paths.append(p)
    results, rc = [], 0
    for p in paths:
        try:
            outs = svc.process_any(p.read_bytes(), p.name, guardar=not a.no_guardar, dividir=a.dividir)
        except (IngestError, OSError) as e:
            print(f"{p}: ERROR {e}", file=sys.stderr)
            rc = 2
            continue
        for out in outs:
            results.append({k: v for k, v in out.items() if k != "texto_extraido" or a.texto})
            if not a.json:
                print(_summary(out))
    if a.json:
        print(json.dumps(results if len(results) != 1 else results[0], ensure_ascii=False, indent=2))
    if not a.json and results:
        print("\nEstimación, confírmalo con tu gestor.")
    return rc


def cmd_texto(a):
    from .service import Service

    text = Path(a.archivo).read_text(encoding="utf-8") if a.archivo else sys.stdin.read()
    out = Service(_cfg(a)).process_text(text, guardar=not a.no_guardar)
    out.pop("texto_extraido", None)
    print(json.dumps(out, ensure_ascii=False, indent=2) if a.json else _summary(out))
    return 0


def cmd_exportar(a):
    from .export import to_csv, to_json, to_libro_csv
    from .store import Store

    cfg = _cfg(a)
    st = Store(cfg.db_path)
    docs = [d for d in st.list(a.estado, a.desde, a.hasta, solo_facturas=True) if d["estado"] != "descartado"]
    if not a.incluir_revision and not a.estado:
        docs = [d for d in docs if d["estado"] in ("ok", "corregido")]
    if a.plantilla:
        from .export import PlantillaError, to_template
        try:
            data = to_template(docs, json.loads(Path(a.plantilla).read_text(encoding="utf-8")))
        except (PlantillaError, ValueError, OSError) as e:
            print(f"plantilla no válida: {e}", file=sys.stderr)
            return 2
    elif a.formato == "csv":
        data = to_csv(docs, decimal_comma=a.decimal == "coma")
    elif a.formato == "terceros":
        from .export import to_terceros_csv
        data = to_terceros_csv(docs, decimal_comma=a.decimal == "coma")
    elif a.formato.startswith("libro-"):
        data = to_libro_csv(docs, a.formato.removeprefix("libro-"), decimal_comma=a.decimal == "coma")
    else:
        data = to_json(docs)
    if a.salida:
        Path(a.salida).write_text(data, encoding="utf-8")
        print(f"{len(docs)} documentos exportados a {a.salida}")
    else:
        sys.stdout.write(data)
    return 0


def cmd_resumen(a):
    from .resumen import resumen, texto
    from .store import Store

    st = Store(_cfg(a).db_path)
    r = resumen(st.list(None, a.desde, a.hasta, solo_facturas=True))
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else texto(r, a.desde, a.hasta))
    return 0


def cmd_revision(a):
    from .store import Store

    st = Store(_cfg(a).db_path)
    rows = st.list("revision")
    if not rows:
        print("La cola de revisión está vacía.")
    for d in rows:
        r = d["resultado"]
        print(f"#{d['id']:<5} {d['archivo'] or '':<34} {', '.join(r.get('motivos_revision') or [])}")
        for v in r.get("validaciones", []):
            if v.get("ok") is False:
                print(f"        - {v['regla']}: {v['detalle']}")
    return 0


def _parse_value(v: str):
    try:
        return json.loads(v)
    except ValueError:
        return v


def cmd_corregir(a):
    from .store import Store

    st = Store(_cfg(a).db_path)
    fields = {}
    for kv in a.campos:
        if "=" not in kv:
            print(f"formato campo=valor: {kv}", file=sys.stderr)
            return 2
        k, v = kv.split("=", 1)
        fields[k] = _parse_value(v)
    d = st.correct(a.id, fields, aprobar=not a.sin_aprobar)
    if not d:
        print(f"no existe el documento #{a.id}", file=sys.stderr)
        return 1
    print(json.dumps(d["final"], ensure_ascii=False, indent=2) if a.json else f"#{a.id} corregido → estado {d['estado']}")
    return 0


def cmd_piloto(a):
    from .piloto import informe, muestra, texto
    from .store import Store

    st = Store(_cfg(a).db_path)
    docs = st.list(None, a.desde, a.hasta)
    if a.muestra:
        sel = muestra(docs, a.muestra, a.semilla)
        print(f"Muestra de {len(sel)} facturas aceptadas automáticamente. Compara cada una con su original y marca:")
        print("  facturalocal verificar ID        (todo bien)")
        print("  facturalocal corregir ID campo=valor ...   (algo mal)\n")
        for d in sel:
            f = d["final"]
            print(f"#{d['id']:<5} {f.get('fecha') or '':<11} {f.get('numero') or '':<16} {(f.get('emisor') or {}).get('nif') or '':<11} "
                  f"base {f.get('base_imponible')}  IVA {f.get('cuota_iva')}  total {f.get('total')}  ← {d.get('archivo') or ''}")
        return 0
    r = informe(docs)
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else texto(r))
    return 0


def cmd_verificar(a):
    from .store import Store

    st = Store(_cfg(a).db_path)
    for i in a.ids:
        d = st.get(i)
        if not d:
            print(f"no existe el documento #{i}", file=sys.stderr)
            return 1
        st.correct(i, {"verificado": True}, aprobar=False)
        print(f"#{i} verificado (estado {d['estado']})")
    return 0


def cmd_vigilar(a):
    from .service import Service
    from .watch import Watcher

    if a.clientes:
        # one inbox per client: <carpeta>/<cliente>/entrada → that client's own registry
        import time as _t

        from .clientes import config_for, lista
        base_cfg = _cfg(a)
        ws = [Watcher(Service(config_for(base_cfg, c["cliente"])), Path(a.carpeta) / c["cliente"], dividir=a.dividir)
              for c in lista(base_cfg)]
        if not ws:
            print("no hay clientes: `facturalocal clientes alta <id> --nombre ... --nifs ...`", file=sys.stderr)
            return 2
        print(f"Vigilando {len(ws)} buzones en {a.carpeta}/<cliente>/entrada (Ctrl+C para salir)")
        try:
            while True:
                for w in ws:
                    w.scan_once(wait_stable=not a.una_vez)
                if a.una_vez:
                    return 0
                _t.sleep(a.intervalo)
        except KeyboardInterrupt:
            return 0
    w = Watcher(Service(_cfg(a)), Path(a.carpeta), dividir=a.dividir)
    if a.una_vez:
        w.scan_once(wait_stable=False)
        return 0
    w.run(a.intervalo)
    return 0


def cmd_copia(a):
    """Backup: consistent snapshot of the registry (and of every client's) plus the originals, in one zip."""
    import datetime as _dt
    import sqlite3
    import tempfile
    import zipfile

    cfg = Config.from_env(**({"datos_dir": Path(a.datos)} if a.datos else {}))
    base = cfg.datos_dir
    if not base.is_dir():
        print(f"no existe la carpeta de datos: {base}", file=sys.stderr)
        return 2
    dst = Path(a.salida or f"facturalocal-copia-{_dt.datetime.now():%Y%m%d-%H%M}.zip")
    n_db = n_files = 0
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.resolve() == dst.resolve():
                continue
            rel = p.relative_to(base)
            if p.suffix == ".sqlite":
                snap = Path(td) / f"{n_db}.sqlite"
                src = sqlite3.connect(str(p))
                out = sqlite3.connect(str(snap))
                src.backup(out)  # consistent even while the API is running
                out.close()
                src.close()
                z.write(snap, str(rel))
                n_db += 1
            elif p.suffix not in (".sqlite-wal", ".sqlite-shm", ".sqlite-journal"):
                z.write(p, str(rel))
                n_files += 1
    print(f"copia: {dst} ({n_db} registros, {n_files} archivos). Guárdala fuera de este equipo (disco externo). "
          f"Para restaurar: descomprímela en una carpeta vacía y usa --datos <carpeta>.")
    return 0


def cmd_clientes(a):
    from .clientes import ClienteError, alta, lista

    cfg = Config.from_env(**({"datos_dir": Path(a.datos)} if a.datos else {}))
    if a.accion == "alta":
        if not a.id or not a.nombre:
            print("uso: facturalocal clientes alta <id> --nombre 'Nombre' --nifs B12345678", file=sys.stderr)
            return 2
        try:
            info = alta(cfg, a.id, a.nombre, (a.nifs or "").split(","))
        except ClienteError as e:
            print(str(e), file=sys.stderr)
            return 2
        print(f"cliente '{info['cliente']}' listo: {info['nombre']} {', '.join(info['nifs'])}")
        return 0
    for c in lista(cfg):
        print(f"{c['cliente']:<24} {c['nombre']:<40} {', '.join(c.get('nifs') or [])}")
    return 0


def cmd_servir(a):
    try:
        loop = ipaddress.ip_address(a.host).is_loopback
    except ValueError:
        loop = a.host == "localhost"
    if not loop:
        print("Por seguridad la API solo escucha en 127.0.0.1 / localhost.", file=sys.stderr)
        return 2
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(_cfg(a)), host=a.host, port=a.puerto, log_level="info")
    return 0


def cmd_generar(a):
    import random

    from .synth.generate import HOLDOUT_LAYOUTS, TRAIN_LAYOUTS, generate, write_jsonl

    rows = generate(a.n, a.semilla, a.split, neg_p=a.negativos, noise_p=a.ruido)
    out = Path(a.salida)
    if a.formato == "jsonl":
        write_jsonl(rows, out)
        print(f"{len(rows)} ejemplos → {out}")
        return 0
    from .synth.render import render_example

    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.semilla)
    for r in rows:
        render_example(r, out, a.formato, rng)
    print(f"{len(rows)} documentos ({a.formato}) → {out}  (layouts: {', '.join(HOLDOUT_LAYOUTS if a.split == 'holdout' else TRAIN_LAYOUTS)})")
    return 0


def cmd_evaluar(a):
    import datetime as dt

    from .evaluate import evaluate, save
    from .pipeline import Pipeline
    from .synth.generate import generate, read_jsonl

    ingest_ms = None
    if a.carpeta:
        import statistics
        import time

        from .ingest import SUPPORTED, ingest_path
        rows, t_ing = [], []
        cfg0 = _cfg(a)
        for f in sorted(Path(a.carpeta).iterdir()):
            if f.suffix.lower() in SUPPORTED and f.with_name(f.stem + ".verdad.json").is_file():
                t0 = time.perf_counter()
                text = ingest_path(f, cfg0.tessdata).text
                t_ing.append((time.perf_counter() - t0) * 1000)
                rows.append({"id": f.name, "text": text, "truth": json.loads(f.with_name(f.stem + ".verdad.json").read_text())})
        ingest_ms = {"p50": round(statistics.median(t_ing), 1), "max": round(max(t_ing), 1)} if t_ing else None
        a.split = Path(a.carpeta).name
    elif a.datos_jsonl:
        rows = read_jsonl(Path(a.datos_jsonl))
    else:
        rows = generate(a.n, a.semilla, a.split)
    if a.n and a.datos_jsonl:
        rows = rows[: a.n]
    cfg = _cfg(a)
    res = evaluate(Pipeline(cfg), rows, label=f"{cfg.modo}-{a.split}")
    if ingest_ms:
        res["latencia_ingesta_ms"] = ingest_ms
    name = f"{cfg.modo}-{a.split}-{dt.date.today().isoformat()}"
    p = save(res, Path(a.salida), name)
    res.pop("_errores", None)
    print(json.dumps({k: res[k] for k in ("n_docs", "deteccion", "campos", "categoria_accuracy", "direccion_accuracy",
                                          "descuadre", "revision", "latencia_ms") if k in res} | (
        {"latencia_ingesta_ms": ingest_ms} if ingest_ms else {}), ensure_ascii=False, indent=1))
    print(f"→ {p}")
    return 0


def cmd_entrenar_clf(a):
    from .classify import MODELS_DIR
    from .synth.generate import generate
    from .textclf import NaiveBayes

    rows = generate(a.n, a.semilla, "train")
    nb = NaiveBayes().fit([r["text"] for r in rows], [r["truth"]["tipo_documento"] for r in rows])
    nb.prune(3)
    nb.save(MODELS_DIR / "tipo_documento.json")
    g = [r for r in rows if r["truth"]["es_factura"] and r["truth"]["direccion"] == "gasto"]
    nb = NaiveBayes().fit([r["text"] for r in g], [r["truth"]["categoria"] for r in g])
    nb.prune(3)
    nb.save(MODELS_DIR / "categoria.json")
    print(f"clasificadores entrenados con {len(rows)} documentos sintéticos → {MODELS_DIR}")
    return 0


def _which(cmd: str) -> bool:
    import shutil
    return shutil.which(cmd) is not None


def _qr_ok() -> bool:
    from .qr import available
    return available()


def cmd_estado(a):
    from .pipeline import Pipeline
    from .store import Store

    cfg = _cfg(a)
    if cfg.nivel:
        from .hardware import aplicar
        aplicar(cfg)
    print(json.dumps({"modo": cfg.modo, "nivel": cfg.nivel_info or None, "segundo_lector": cfg.segundo_lector or None,
                      "mis_nifs": cfg.mis_nifs, "registro": str(cfg.db_path),
                      "documentos": Store(cfg.db_path).stats(), "llm": Pipeline(cfg).llm_status(),
                      "tessdata": str(cfg.tessdata) if cfg.tessdata else None, "qr_verifactu": _qr_ok(),
                      "ocr": _which("tesseract"), "pdf": _which("pdftotext")}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="facturalocal", description="Lectura local de facturas españolas (sin nube).")
    ap.add_argument("--modo", choices=["reglas", "hibrido", "llm"], help="reglas (por defecto) o hibrido con modelo local")
    ap.add_argument("--mis-nifs", help="NIF/CIF propios separados por comas (para distinguir ingresos y gastos)")
    ap.add_argument("--datos", help="carpeta del registro local (por defecto ./data)")
    ap.add_argument("--cliente", help="gestorías: trabaja con el registro de este cliente (ver `clientes`)")
    sp = ap.add_subparsers(dest="orden", required=True)

    p = sp.add_parser("copia", help="copia de seguridad (registro + originales) en un .zip")
    p.add_argument("--salida", help="archivo .zip (por defecto facturalocal-copia-<fecha>.zip)")
    p.set_defaults(fn=cmd_copia)

    p = sp.add_parser("clientes", help="gestorías: alta y lista de clientes (registro y NIF separados por cliente)")
    p.add_argument("accion", choices=["lista", "alta"], nargs="?", default="lista")
    p.add_argument("id", nargs="?", help="identificador corto, p. ej. fontaneria-pons")
    p.add_argument("--nombre")
    p.add_argument("--nifs", help="NIF/CIF del cliente separados por comas")
    p.set_defaults(fn=cmd_clientes)

    p = sp.add_parser("procesar", help="procesa PDF / imágenes / .txt (o carpetas)")
    p.add_argument("archivos", nargs="+")
    p.add_argument("--json", action="store_true")
    p.add_argument("--texto", action="store_true", help="incluye el texto extraído en la salida JSON")
    p.add_argument("--no-guardar", action="store_true", help="no guarda en el registro")
    p.add_argument("--dividir", action="store_true", help="PDF con varias facturas (lote escaneado): una entrada por factura")
    p.set_defaults(fn=cmd_procesar)

    p = sp.add_parser("texto", help="procesa texto ya extraído (fichero o stdin)")
    p.add_argument("archivo", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--no-guardar", action="store_true")
    p.set_defaults(fn=cmd_texto)

    p = sp.add_parser("exportar", help="exporta el registro a CSV / JSON para la gestoría")
    p.add_argument("--formato", choices=["csv", "json", "libro-recibidas", "libro-expedidas", "terceros"], default="csv",
                   help="libro-recibidas / libro-expedidas: una fila por tipo de IVA, con ejercicio y trimestre")
    p.add_argument("--plantilla", help="JSON con las columnas que pide tu programa contable (ver export/plantillas/)")
    p.add_argument("--salida")
    p.add_argument("--estado", choices=["ok", "revision", "corregido"])
    p.add_argument("--desde")
    p.add_argument("--hasta")
    p.add_argument("--decimal", choices=["coma", "punto"], default="coma")
    p.add_argument("--incluir-revision", action="store_true")
    p.set_defaults(fn=cmd_exportar)

    p = sp.add_parser("resumen", help="sumas por periodo (ingresos/gastos, IVA por tipo, categorías) para el gestor")
    p.add_argument("--desde")
    p.add_argument("--hasta")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_resumen)

    p = sp.add_parser("revision", help="lista la cola de revisión")
    p.set_defaults(fn=cmd_revision)

    p = sp.add_parser("corregir", help="corrige campos: corregir 12 total=121.0 emisor.nif=B12345674 categoria=suministros")
    p.add_argument("id", type=int)
    p.add_argument("campos", nargs="+")
    p.add_argument("--sin-aprobar", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_corregir)

    p = sp.add_parser("piloto", help="informe del piloto con TUS documentos: revisión y auditoría por muestreo")
    p.add_argument("--muestra", type=int, default=0, help="lista N facturas aceptadas para auditarlas a mano")
    p.add_argument("--semilla", type=int)
    p.add_argument("--desde")
    p.add_argument("--hasta")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_piloto)

    p = sp.add_parser("verificar", help="marca facturas auditadas como correctas (para el informe de piloto)")
    p.add_argument("ids", type=int, nargs="+")
    p.set_defaults(fn=cmd_verificar)

    p = sp.add_parser("vigilar", help="vigila <carpeta>/entrada y procesa lo que llegue")
    p.add_argument("carpeta")
    p.add_argument("--intervalo", type=float, default=3.0)
    p.add_argument("--una-vez", action="store_true")
    p.add_argument("--dividir", action="store_true", help="separa PDFs con varias facturas (lotes escaneados)")
    p.add_argument("--clientes", action="store_true", help="gestorías: un buzón por cliente en <carpeta>/<cliente>/entrada")
    p.set_defaults(fn=cmd_vigilar)

    p = sp.add_parser("servir", help="arranca la API REST local")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--puerto", type=int, default=8765)
    p.set_defaults(fn=cmd_servir)

    p = sp.add_parser("generar", help="genera documentos sintéticos (empresas ficticias)")
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--semilla", type=int, default=7)
    p.add_argument("--split", choices=["train", "test", "holdout", "holdout2"], default="test")
    p.add_argument("--formato", choices=["jsonl", "txt", "pdf", "png"], default="jsonl")
    p.add_argument("--negativos", type=float, default=0.18)
    p.add_argument("--ruido", type=float, default=0.3)
    p.add_argument("--salida", required=True)
    p.set_defaults(fn=cmd_generar)

    p = sp.add_parser("evaluar", help="evalúa contra datos sintéticos con verdad conocida")
    p.add_argument("--split", choices=["test", "holdout", "holdout2"], default="test")
    p.add_argument("--n", type=int, default=600)
    p.add_argument("--semilla", type=int, default=3)
    p.add_argument("--datos-jsonl")
    p.add_argument("--carpeta", help="carpeta con PDF/imágenes y sus .verdad.json (evaluación con OCR)")
    p.add_argument("--salida", default=str(ROOT / "eval"))
    p.set_defaults(fn=cmd_evaluar)

    p = sp.add_parser("entrenar-clasificador", help="re-entrena el detector y el categorizador (naive Bayes)")
    p.add_argument("--n", type=int, default=4000)
    p.add_argument("--semilla", type=int, default=1)
    p.set_defaults(fn=cmd_entrenar_clf)

    p = sp.add_parser("estado", help="configuración y estado")
    p.set_defaults(fn=cmd_estado)

    a = ap.parse_args(argv)
    from .clientes import ClienteError
    try:
        return a.fn(a) or 0
    except ClienteError as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
