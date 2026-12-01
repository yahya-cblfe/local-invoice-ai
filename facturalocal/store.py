"""Local SQLite registry: processed documents, review queue, supplier memory."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
from pathlib import Path

from . import nif as N

SCHEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creado TEXT NOT NULL,
    archivo TEXT,
    sha256 TEXT,
    fuente TEXT,
    estado TEXT NOT NULL,           -- ok | revision | corregido | descartado
    es_factura INTEGER,
    emisor_nif TEXT,
    numero TEXT,
    fecha TEXT,
    total REAL,
    resultado TEXT NOT NULL,        -- JSON as produced by the pipeline
    correccion TEXT                 -- JSON with fields fixed by a human
);
CREATE INDEX IF NOT EXISTS ix_doc_sha ON documentos(sha256);
CREATE INDEX IF NOT EXISTS ix_doc_num ON documentos(emisor_nif, numero);
CREATE INDEX IF NOT EXISTS ix_doc_estado ON documentos(estado);
CREATE TABLE IF NOT EXISTS proveedores (
    nif TEXT PRIMARY KEY,
    nombre TEXT,
    categoria TEXT,
    actualizado TEXT
);
"""


def _norm_num(n: str | None) -> str | None:
    return "".join(ch for ch in (n or "").upper() if ch.isalnum()) or None


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(proveedores)")}
        if "nombre_corregido" not in cols:  # registries created before this column existed
            self.db.execute("ALTER TABLE proveedores ADD COLUMN nombre_corregido TEXT")
        self.db.commit()

    # ------------------------------------------------------------ duplicates
    def find_duplicates(self, sha256: str | None, emisor_nif: str | None, numero: str | None) -> list[dict]:
        out = []
        with self._lock:
            if sha256:
                for r in self.db.execute("SELECT id, archivo FROM documentos WHERE sha256=? AND estado!='descartado'", (sha256,)):
                    out.append({"id": r["id"], "archivo": r["archivo"], "tipo": "mismo_archivo"})
            if emisor_nif and numero:
                nn = _norm_num(numero)
                for r in self.db.execute("SELECT id, archivo, numero FROM documentos WHERE emisor_nif=? AND estado!='descartado'",
                                         (N.normalize(emisor_nif),)):
                    if _norm_num(r["numero"]) == nn and r["id"] not in {o["id"] for o in out}:
                        out.append({"id": r["id"], "archivo": r["archivo"], "tipo": "mismo_emisor_y_numero"})
        return out

    def seen_in_role(self, nif: str | None, rol: str) -> list[int]:
        """Earlier invoices where `nif` was the counterpart in the other direction, using the human-corrected values:
        rol='proveedor' → it issued an expense invoice to us; rol='cliente' → it received an income invoice from us."""
        nif = N.normalize(nif)
        if not nif:
            return []
        with self._lock:
            rows = self.db.execute("SELECT id, resultado, correccion FROM documentos WHERE es_factura=1 AND estado!='descartado' "
                                   "AND (resultado LIKE ? OR correccion LIKE ?) ORDER BY id DESC LIMIT 200",
                                   (f"%{nif}%", f"%{nif}%")).fetchall()
        out = []
        for r in rows:
            d = apply_correction(json.loads(r["resultado"]), json.loads(r["correccion"]) if r["correccion"] else None)
            if rol == "proveedor" and d.get("direccion") == "gasto" and N.normalize((d.get("emisor") or {}).get("nif")) == nif:
                out.append(r["id"])
            elif rol == "cliente" and d.get("direccion") == "ingreso" and N.normalize((d.get("receptor") or {}).get("nif")) == nif:
                out.append(r["id"])
            if len(out) == 3:
                break
        return out

    # ------------------------------------------------------------ supplier memory
    def supplier_category(self, nif: str | None) -> str | None:
        if not nif:
            return None
        with self._lock:
            r = self.db.execute("SELECT categoria FROM proveedores WHERE nif=?", (N.normalize(nif),)).fetchone()
        return r["categoria"] if r else None

    def supplier_name(self, nif: str | None) -> str | None:
        """Name a person typed when correcting this supplier (OCR names are often noisy)."""
        if not nif:
            return None
        with self._lock:
            r = self.db.execute("SELECT nombre_corregido FROM proveedores WHERE nif=?", (N.normalize(nif),)).fetchone()
        return r["nombre_corregido"] if r else None

    def remember_supplier_name(self, nif: str | None, nombre: str | None) -> None:
        if not nif or not nombre:
            return
        with self._lock:
            self.db.execute("INSERT INTO proveedores(nif, nombre, nombre_corregido, actualizado) VALUES(?,?,?,?) "
                            "ON CONFLICT(nif) DO UPDATE SET nombre_corregido=excluded.nombre_corregido, actualizado=excluded.actualizado",
                            (N.normalize(nif), nombre, nombre, dt.datetime.now().isoformat(timespec="seconds")))
            self.db.commit()

    def remember_supplier(self, nif: str | None, nombre: str | None, categoria: str | None) -> None:
        if not nif or not categoria:
            return
        with self._lock:
            self.db.execute("INSERT INTO proveedores(nif, nombre, categoria, actualizado) VALUES(?,?,?,?) "
                            "ON CONFLICT(nif) DO UPDATE SET nombre=excluded.nombre, categoria=excluded.categoria, "
                            "actualizado=excluded.actualizado",
                            (N.normalize(nif), nombre, categoria, dt.datetime.now().isoformat(timespec="seconds")))
            self.db.commit()

    # ------------------------------------------------------------ documents
    def add(self, result: dict, archivo: str | None, sha256: str | None, fuente: str | None) -> int:
        estado = "revision" if result.get("requiere_revision") else "ok"
        em = (result.get("emisor") or {}).get("nif")
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO documentos(creado, archivo, sha256, fuente, estado, es_factura, emisor_nif, numero, fecha, total, resultado) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (dt.datetime.now().isoformat(timespec="seconds"), archivo, sha256, fuente, estado,
                 int(bool(result.get("es_factura"))), N.normalize(em), result.get("numero"), result.get("fecha"),
                 result.get("total"), json.dumps(result, ensure_ascii=False)))
            self.db.commit()
            return int(cur.lastrowid)

    def _row(self, r: sqlite3.Row) -> dict:
        res = json.loads(r["resultado"])
        corr = json.loads(r["correccion"]) if r["correccion"] else None
        return {"id": r["id"], "creado": r["creado"], "archivo": r["archivo"], "sha256": r["sha256"], "fuente": r["fuente"],
                "estado": r["estado"], "resultado": res, "correccion": corr, "final": apply_correction(res, corr)}

    def get(self, doc_id: int) -> dict | None:
        with self._lock:
            r = self.db.execute("SELECT * FROM documentos WHERE id=?", (doc_id,)).fetchone()
        return self._row(r) if r else None

    def list(self, estado: str | None = None, desde: str | None = None, hasta: str | None = None,
             solo_facturas: bool = False, limit: int = 10000) -> list[dict]:
        q = "SELECT * FROM documentos WHERE 1=1"
        args: list = []
        if estado:
            q += " AND estado=?"
            args.append(estado)
        if desde:
            q += " AND fecha>=?"
            args.append(desde)
        if hasta:
            q += " AND fecha<=?"
            args.append(hasta)
        if solo_facturas:
            q += " AND es_factura=1"
        q += " ORDER BY id LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self.db.execute(q, args).fetchall()
        return [self._row(r) for r in rows]

    def correct(self, doc_id: int, fields: dict, aprobar: bool = True) -> dict | None:
        if "es_factura" in fields and not isinstance(fields["es_factura"], bool):
            raise ValueError("es_factura debe ser true o false")
        cur = self.get(doc_id)
        if not cur:
            return None
        corr = dict(cur["correccion"] or {})
        corr.update(fields)
        final = apply_correction(cur["resultado"], corr)
        estado = "corregido" if aprobar else cur["estado"]
        if fields.get("descartar"):
            estado = "descartado"
        with self._lock:
            self.db.execute("UPDATE documentos SET correccion=?, estado=?, es_factura=?, emisor_nif=?, numero=?, fecha=?, total=? "
                            "WHERE id=?",
                            (json.dumps(corr, ensure_ascii=False), estado,
                             int(bool(corr["es_factura"])) if "es_factura" in corr else int(bool(cur["resultado"].get("es_factura"))),
                             N.normalize((final.get("emisor") or {}).get("nif")),
                             final.get("numero"), final.get("fecha"), final.get("total"), doc_id))
            self.db.commit()
        if "emisor.nombre" in fields and final.get("direccion") == "gasto":
            self.remember_supplier_name((final.get("emisor") or {}).get("nif"), fields["emisor.nombre"])
        if "categoria" in fields and final.get("direccion") == "gasto":
            self.remember_supplier((final.get("emisor") or {}).get("nif"), (final.get("emisor") or {}).get("nombre"),
                                   fields["categoria"])
        return self.get(doc_id)

    def stats(self) -> dict:
        with self._lock:
            rows = self.db.execute("SELECT estado, COUNT(*) n FROM documentos GROUP BY estado").fetchall()
        return {r["estado"]: r["n"] for r in rows}

    def close(self) -> None:
        self.db.close()


def apply_correction(result: dict, corr: dict | None) -> dict:
    """Overlay human corrections (dotted keys allowed: 'emisor.nif') and re-validate."""
    if not corr:
        return result
    from . import validate

    out = json.loads(json.dumps(result))
    for k, v in corr.items():
        if k in ("descartar", "nota"):
            continue
        if "." in k:
            a, b = k.split(".", 1)
            out.setdefault(a, {}) if isinstance(out.get(a), dict) else out.__setitem__(a, {})
            out[a][b] = v
        else:
            out[k] = v
    if "categoria" in corr:
        from .classify import CUENTA_PGC

        out["cuenta_pgc_sugerida"] = CUENTA_PGC.get(corr["categoria"])
        out["fuente_categoria"] = "manual"
    out["validaciones"] = validate.validate(out)
    out["requiere_revision"] = False
    out["motivos_revision"] = []
    out["corregido_manualmente"] = sorted(k for k in corr if k not in ("nota", "verificado"))
    return out
