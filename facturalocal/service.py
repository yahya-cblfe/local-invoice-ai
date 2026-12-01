"""Glue: ingest → pipeline → duplicate check / supplier memory → registry."""
from __future__ import annotations

import re
from pathlib import Path

from .classify import CUENTA_PGC
from .config import Config
from .ingest import Ingested, IngestError, ingest_bytes
from .pipeline import Pipeline
from .store import Store


class Service:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or Config.from_env()
        if self.cfg.nivel:  # automatic choice by hardware and installed models (DECISIONS D7)
            from .hardware import aplicar
            aplicar(self.cfg)
        self.pipeline = Pipeline(self.cfg)
        self.store = Store(self.cfg.db_path)

    def _save_original(self, data: bytes, filename: str, sha: str, guardar: bool) -> dict | None:
        """Keep the original file next to the registry (by hash) so reviewers can compare. Local only."""
        if not (guardar and self.cfg.guardar_originales):
            return None
        ext = Path(filename).suffix.lower()[:6]
        p = self.cfg.datos_dir / "originales" / sha[:2] / f"{sha}{ext}"
        if not p.is_file():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        return {"sha256": sha, "ext": ext}

    def original_path(self, doc: dict) -> Path | None:
        o = ((doc.get("resultado") or {}).get("procesado") or {}).get("original")
        if not o or not re.fullmatch(r"[0-9a-f]{64}", o.get("sha256", "")) or not re.fullmatch(r"\.[a-z0-9]{1,5}", o.get("ext", "")):
            return None
        p = self.cfg.datos_dir / "originales" / o["sha256"][:2] / f"{o['sha256']}{o['ext']}"
        return p if p.is_file() else None

    def _finish(self, ing: Ingested, archivo: str | None, guardar: bool = True, aviso_lote: str | None = None,
                original: dict | None = None) -> dict:
        meta = {"fuente": ing.fuente, "ocr": ing.ocr, "paginas": ing.paginas}
        if original:
            meta["original"] = original
        est = ing.estructurado[0] if ing.estructurado and len(ing.estructurado) == 1 else None
        if ing.texto_alt is not None and not est:
            res = self.pipeline.process_dual(ing.text, ing.texto_alt, meta=meta, qr_codes=ing.qr)
        else:
            res = self.pipeline.process_text(ing.text, meta=meta, qr_codes=ing.qr, estructurado=est)
        if ing.avisos:
            res["avisos_ingesta"] = ing.avisos
        for motivo, detalle, *_ in ing.revisar or []:  # found while reading the file (e.g. PDF and embedded XML disagree)
            res["validaciones"].append({"regla": motivo, "ok": False, "detalle": detalle})
            res["requiere_revision"] = True
            if motivo not in res["motivos_revision"]:
                res["motivos_revision"].append(motivo)
        if aviso_lote and res["es_factura"]:
            res["validaciones"].append({"regla": "varias_facturas", "ok": False, "detalle": aviso_lote})
            res["requiere_revision"] = True
            res["motivos_revision"].append("varias_facturas")
        if res["es_factura"]:
            if res.get("direccion") == "gasto":
                nombre_mem = self.store.supplier_name((res.get("emisor") or {}).get("nif"))
                if nombre_mem and nombre_mem != (res.get("emisor") or {}).get("nombre"):
                    res["emisor"] = dict(res["emisor"], nombre=nombre_mem)
                    res["nombre_emisor_fuente"] = "memoria_proveedor"
                mem = self.store.supplier_category((res.get("emisor") or {}).get("nif"))
                if mem:
                    res["categoria"], res["fuente_categoria"] = mem, "memoria_proveedor"
                    res["cuenta_pgc_sugerida"] = CUENTA_PGC.get(mem)
                    res["confianza_campos"]["categoria"] = 0.97
            # issuer/receiver swapped? the counterpart was seen before in the opposite role
            d_ = res.get("direccion")
            cp = (res.get("receptor") if d_ == "ingreso" else res.get("emisor")) or {}
            prev = self.store.seen_in_role(cp.get("nif"), "proveedor" if d_ == "ingreso" else "cliente") if d_ in ("ingreso", "gasto") else []
            if prev:
                papel = "proveedor (nos facturaba)" if d_ == "ingreso" else "cliente (le facturábamos)"
                res["validaciones"].append({"regla": "rol_contradictorio", "ok": False,
                                            "detalle": f"{cp.get('nif')} figuraba como {papel} en " + ", ".join(f"#{x}" for x in prev)
                                            + ": ¿emisor y receptor intercambiados?"})
                res["requiere_revision"] = True
                res["motivos_revision"].append("rol_contradictorio")
            dups = self.store.find_duplicates(ing.sha256, (res.get("emisor") or {}).get("nif"), res.get("numero"))
            if dups:
                res["duplicados"] = dups
                res["validaciones"].append({"regla": "duplicado", "ok": False,
                                            "detalle": "posible duplicado de: " + ", ".join(f"#{d['id']} ({d['tipo']})" for d in dups)})
                res["requiere_revision"] = True
                res["motivos_revision"].append("duplicado")
        doc_id = self.store.add(res, archivo, ing.sha256, ing.fuente) if guardar else None
        return {"id": doc_id, "archivo": archivo, "sha256": ing.sha256, "fuente": ing.fuente,
                "estado": None if doc_id is None else ("revision" if res["requiere_revision"] else "ok"),
                "resultado": res, "texto_extraido": ing.text}

    def process_bytes(self, data: bytes, filename: str, guardar: bool = True) -> dict:
        ing = ingest_bytes(data, filename, self.cfg.tessdata)
        original = self._save_original(data, filename, ing.sha256, guardar)
        aviso_lote = None
        if ing.estructurado and len(ing.estructurado) > 1:
            aviso_lote = f"el XML contiene {len(ing.estructurado)} facturas; procésalo con la opción dividir"
        elif ing.paginas_texto and len(ing.paginas_texto) > 1:
            from .segment import segment_pages
            groups = segment_pages(ing.paginas_texto)
            if len(groups) > 1:  # several invoices in one PDF: never mix their fields silently
                aviso_lote = f"el PDF parece contener {len(groups)} facturas distintas; procésalo con la opción dividir"
        return self._finish(ing, filename, guardar, aviso_lote, original)

    def process_path(self, path: str | Path, guardar: bool = True) -> dict:
        p = Path(path)
        return self.process_bytes(p.read_bytes(), p.name, guardar)

    def process_bytes_multi(self, data: bytes, filename: str, guardar: bool = True) -> list[dict]:
        """Like process_bytes, but a multi-page PDF holding several invoices (scanned batch) is split
        into one registry entry per invoice. Single documents return a one-element list."""
        from .ingest import sha256_bytes
        from .segment import segment_pages

        ing = ingest_bytes(data, filename, self.cfg.tessdata)
        original = self._save_original(data, filename, ing.sha256, guardar)
        pages = ing.paginas_texto or []
        if ing.estructurado:  # e-invoice: one document per <Invoice>, by structure, never by text heuristics
            groups = [[i] for i in range(len(ing.estructurado))]
        else:
            groups = segment_pages(pages) if len(pages) > 1 else [[0]]
        if len(groups) < 2:
            return [self._finish(ing, filename, guardar, original=original)]
        outs = []
        for g in groups:
            text = "\n".join(pages[i] for i in g)
            rango = f"{g[0] + 1}" if len(g) == 1 else f"{g[0] + 1}-{g[-1] + 1}"
            sub = Ingested(text, ing.fuente, ing.ocr, len(g), sha256_bytes(f"{ing.sha256}#p{rango}".encode()), ing.avisos,
                           estructurado=[ing.estructurado[i] for i in g] if ing.estructurado else None,
                           revisar=[r for r in ing.revisar or [] if len(r) < 3 or r[2] in g] or None)
            # (QR codes of a batch cannot be tied to a page reliably; the URL printed in the text still is)
            out = self._finish(sub, f"{filename} (pág. {rango})", guardar,
                               original=dict(original, paginas=rango) if original else None)
            out["lote"] = {"archivo": filename, "sha256_archivo": ing.sha256, "paginas": rango, "documentos": len(groups)}
            outs.append(out)
        return outs

    def process_any(self, data: bytes, filename: str, guardar: bool = True, dividir: bool = False) -> list[dict]:
        """Entry point for files of any supported kind. A saved e-mail (.eml) yields one document per
        PDF/image attachment (or its body when it has none); with `dividir`, batch PDFs are split."""
        from .ingest import EMAIL_EXT, email_parts

        if Path(filename).suffix.lower() in EMAIL_EXT:
            body, adjuntos = email_parts(data)
            if not adjuntos:
                return [self.process_text(body, filename, guardar)]
            outs, fallos = [], []
            for name, payload in adjuntos:
                try:
                    outs += self.process_any(payload, f"{filename} › {name}", guardar, dividir)
                except IngestError as e:  # e.g. an XML attachment that is not an invoice: the others still count
                    fallos.append(f"{name}: {e}")
            if not outs:
                if fallos and not body.strip():
                    raise IngestError("; ".join(fallos))
                outs = [self.process_text(body, filename, guardar)]
            for o in outs:
                if fallos:
                    o["resultado"].setdefault("avisos_ingesta", []).extend(f"adjunto ignorado: {f}" for f in fallos)
            return outs
        if dividir:
            return self.process_bytes_multi(data, filename, guardar)
        return [self.process_bytes(data, filename, guardar)]

    def process_path_multi(self, path: str | Path, guardar: bool = True) -> list[dict]:
        p = Path(path)
        return self.process_bytes_multi(p.read_bytes(), p.name, guardar)

    def process_text(self, text: str, nombre: str = "texto.txt", guardar: bool = True) -> dict:
        from .ingest import sha256_bytes

        ing = Ingested(text, "texto", False, 1, sha256_bytes(text.encode()), [])
        return self._finish(ing, nombre, guardar)
