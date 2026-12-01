"""Watch-folder: process new files dropped into an `entrada/` folder (polling, no extra deps)."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from .export import to_csv
from .ingest import SUPPORTED
from .service import Service


TEMP_SUFFIXES = {".part", ".partial", ".crdownload", ".download", ".tmp", ".temp", ".filepart", ".opdownload", ".swp"}


def _unique(dst: Path) -> Path:
    if not dst.exists():
        return dst
    i = 1
    while True:
        c = dst.with_name(f"{dst.stem}_{i}{dst.suffix}")
        if not c.exists():
            return c
        i += 1


class Watcher:
    def __init__(self, svc: Service, base: Path, log=print, dividir: bool = False):
        self.svc = svc
        self.dividir = dividir
        self.base = Path(base)
        self.entrada = self.base / "entrada"
        self.salida = self.base / "salida"
        self.procesados = self.base / "procesados"
        self.revision = self.base / "revision"
        self.errores = self.base / "errores"
        for d in (self.entrada, self.salida, self.procesados, self.revision, self.errores):
            d.mkdir(parents=True, exist_ok=True)
        self._sizes: dict[Path, tuple[int, float]] = {}
        self.log = log

    def _stable(self, p: Path) -> bool:
        st = p.stat()
        key = (st.st_size, st.st_mtime)
        prev = self._sizes.get(p)
        self._sizes[p] = key
        return prev == key and time.time() - st.st_mtime > 1.0

    def scan_once(self, wait_stable: bool = True) -> list[dict]:
        done = []
        for p in sorted(self.entrada.iterdir()):
            if not p.is_file() or p.name.startswith((".", "~$")) or p.suffix.lower() in TEMP_SUFFIXES:
                continue  # hidden, Office lock files, downloads / copies still in progress
            if p.suffix.lower() not in SUPPORTED:
                if wait_stable and not self._stable(p):
                    continue  # may still be renamed by the program writing it
                shutil.move(str(p), _unique(self.errores / p.name))
                self._sizes.pop(p, None)
                self.log(f"[omitido] {p.name}: formato no soportado")
                continue
            if wait_stable and not self._stable(p):
                continue
            try:
                outs = self.svc.process_any(p.read_bytes(), p.name, dividir=self.dividir)
            except Exception as e:  # noqa: BLE001 — one bad file must not stop the watcher
                shutil.move(str(p), _unique(self.errores / p.name))
                (self.errores / f"{p.name}.error.txt").write_text(str(e), encoding="utf-8")
                self.log(f"[error] {p.name}: {e}")
                continue
            payloads = [{k: v for k, v in out.items() if k != "texto_extraido"} for out in outs]
            (self.salida / f"{p.name}.json").write_text(
                json.dumps(payloads[0] if len(payloads) == 1 else {"documentos": payloads}, ensure_ascii=False, indent=2),
                encoding="utf-8")
            any_rev = any(out["resultado"].get("requiere_revision") for out in outs)
            dest = self.revision if any_rev else self.procesados
            shutil.move(str(p), _unique(dest / p.name))
            self._sizes.pop(p, None)
            for out in outs:
                res = out["resultado"]
                estado = "NO ES FACTURA" if not res["es_factura"] else ("REVISAR " + ",".join(res["motivos_revision"])
                                                                       if res["requiere_revision"] else "OK")
                self.log(f"[{estado}] {out['archivo']} → #{out['id']} {((res.get('emisor') or {}).get('nombre') or '')[:30]} "
                         f"{res.get('numero') or ''} total={res.get('total')}")
                done.append(out)
        if done:
            self.write_registry()
        return done

    def write_registry(self) -> None:
        docs = [d for d in self.svc.store.list(solo_facturas=True) if d["estado"] != "descartado"]
        (self.salida / "registro.csv").write_text(to_csv(docs), encoding="utf-8")

    def run(self, interval: float = 3.0, max_loops: int | None = None) -> None:
        self.log(f"Vigilando {self.entrada} (Ctrl+C para salir). Resultados en {self.salida}")
        n = 0
        try:
            while max_loops is None or n < max_loops:
                self.scan_once()
                n += 1
                time.sleep(interval)
        except KeyboardInterrupt:
            self.log("Parado.")
