"""Several clients on one installation (gestorías): each client has its own registry, NIFs and
supplier memory under <datos>/clientes/<slug>/. Nothing is shared between clients."""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import re

from . import nif as N
from .config import Config

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


class ClienteError(ValueError):
    pass


def _dir(cfg: Config, slug: str):
    if not SLUG_RE.fullmatch(slug or ""):
        raise ClienteError("identificador de cliente no válido: usa minúsculas, números, '-' o '_' (máx. 41)")
    return cfg.datos_dir / "clientes" / slug


def alta(cfg: Config, slug: str, nombre: str, nifs: list[str]) -> dict:
    nifs = [N.normalize(x) for x in nifs if x and x.strip()]
    malos = [x for x in nifs if not N.is_valid(x)]
    if malos:
        raise ClienteError(f"NIF/CIF no válido: {', '.join(malos)}")
    d = _dir(cfg, slug)
    d.mkdir(parents=True, exist_ok=True)
    info = {"cliente": slug, "nombre": nombre, "nifs": nifs, "creado": dt.date.today().isoformat()}
    p = d / "cliente.json"
    if p.is_file():
        info["creado"] = json.loads(p.read_text(encoding="utf-8")).get("creado", info["creado"])
    p.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def lista(cfg: Config) -> list[dict]:
    base = cfg.datos_dir / "clientes"
    if not base.is_dir():
        return []
    out = []
    for p in sorted(base.glob("*/cliente.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def config_for(cfg: Config, slug: str) -> Config:
    p = _dir(cfg, slug) / "cliente.json"
    if not p.is_file():
        raise ClienteError(f"cliente desconocido: {slug} (dalo de alta con `facturalocal clientes alta {slug} ...`)")
    info = json.loads(p.read_text(encoding="utf-8"))
    return dataclasses.replace(cfg, datos_dir=p.parent, mis_nifs=list(info.get("nifs") or []))
