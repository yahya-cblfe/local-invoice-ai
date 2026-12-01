"""Runtime configuration from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
ROOT = PKG_DIR.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines); never overrides real env vars."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Config:
    mis_nifs: list[str] = field(default_factory=list)
    modo: str = "reglas"  # reglas | hibrido | llm
    ollama_host: str = "http://127.0.0.1:11434"
    modelo: str = "facturalocal"
    api_key: str = ""
    datos_dir: Path = ROOT / "data"
    umbral_revision: float = 0.80
    tessdata: Path | None = None
    llm_timeout: float = 120.0
    guardar_originales: bool = True
    segundo_lector: str = ""  # Ollama model used as an independent second reader (hibrido only), "" = none
    segundo_host: str = ""  # Ollama for the second reader ("" = ollama_host)
    rescate: bool = False  # second reader agreement may also clear soft review reasons (DECISIONS D7)
    veto: str = "estricto"  # estricto: any key-field difference vetoes | creible: only values the reader can back up
    nivel: str = ""  # "" = use modo as given; "auto" or reglas|basico|oficina|potente → hardware.py decides (D7)
    nivel_info: dict = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        return self.datos_dir / "registro.sqlite"

    @classmethod
    def from_env(cls, **over) -> "Config":
        _load_dotenv(Path(os.environ.get("FACTURALOCAL_ENV", ROOT / ".env")))
        e = os.environ.get
        td = e("FACTURALOCAL_TESSDATA") or (str(ROOT / "models" / "tessdata") if (ROOT / "models" / "tessdata").is_dir() else None)
        cfg = cls(
            mis_nifs=[x.strip() for x in (e("FACTURALOCAL_MIS_NIFS") or "").split(",") if x.strip()],
            modo=e("FACTURALOCAL_MODO", "reglas"),
            ollama_host=e("OLLAMA_HOST", "http://127.0.0.1:11434"),
            modelo=e("FACTURALOCAL_MODELO", "facturalocal"),
            api_key=e("FACTURALOCAL_API_KEY", ""),
            datos_dir=Path(e("FACTURALOCAL_DATOS", str(ROOT / "data"))),
            umbral_revision=float(e("FACTURALOCAL_UMBRAL_REVISION", "0.80")),
            tessdata=Path(td) if td else None,
            guardar_originales=e("FACTURALOCAL_GUARDAR_ORIGINALES", "1") not in ("0", "no", "false"),
            segundo_lector=e("FACTURALOCAL_SEGUNDO_LECTOR", ""),
            segundo_host=e("FACTURALOCAL_SEGUNDO_HOST", ""),
            rescate=e("FACTURALOCAL_RESCATE", "0") in ("1", "si", "sí", "true"),
            veto=e("FACTURALOCAL_VETO", "estricto"),
            # automatic level unless the mode was set by hand (FACTURALOCAL_MODO) — see hardware.py
            nivel=e("FACTURALOCAL_NIVEL", "" if e("FACTURALOCAL_MODO") else "auto"),
        )
        if not cfg.ollama_host.startswith("http"):
            cfg.ollama_host = "http://" + cfg.ollama_host
        for k, v in over.items():
            if v is not None:
                setattr(cfg, k, v)
        return cfg
