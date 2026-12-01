"""Pick how FacturaLocal reads documents on this computer (DECISIONS.md D7), and say why in plain Spanish.

Only *reads* the machine (RAM, graphics card memory) and *lists* the Ollama models already installed; it never
downloads, loads or runs a model. Idea taken from local-ai-kit/calaix/hardware.py (not imported: stdlib only here).

Levels, from most to least capable; a level is used only if the computer has the resources AND its models are
installed, otherwise the next one down:
  oficina  rules + FacturaLocal model + a second reader (qwen3:4b on a graphics card, or the fine-tuned v3 on CPU)
  basico   rules + FacturaLocal model (works on the processor of a basic laptop)
  reglas   rules only (any computer, no model)
The second-reader models per level are the ones that passed the D7 measurement (docs/eval.md): a level ships only
if its silent errors did not rise against `basico`. A larger level with 8b/14b readers was measured and not
shipped (no safer, slower).
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import urllib.request
from dataclasses import dataclass, field

# Measured 27/11 (docs/eval.md "Niveles por ordenador", eval/lectores-resultados.json, 374 documents):
#   hybrid v1 alone ........................ 226 automatic, 1 silent error (a set-19 ticket photo)
#   + qwen3:4b second reader, credible veto  210 automatic, 0 silent   ← "oficina"
#   + facturalocal-v3 (fine-tuned), same ..  215 automatic, 0 silent   ← fallback reader (1.5 GB, no download)
#   + qwen3:8b / qwen3:14b, same ........... 204 / 225 automatic, 1 silent (they agree with the wrong value)
# Bigger general models did not make the second reading safer, so no separate "potente" level ships: a big
# computer runs "oficina". CPU-only seconds per document (4 threads): v1 4.3, v3 ~4.3, qwen3:4b 9.9 — without a
# graphics card the fine-tuned v3 is the second reader (≈ 9 s/doc in total instead of ≈ 14 s).
# "oficina": second readers in order of preference, each with (model, minimum GB, where: "gpu" memory or "ram").
NIVELES = {
    "oficina": (("qwen3:4b", 6.0, "gpu"), ("facturalocal-v3", 8.0, "ram"), ("qwen3:4b", 16.0, "ram")),
}
MODELO_FT = "facturalocal"
RAM_MIN_BASICO = 6.0  # GB: the 1.1 GB Q4 model + OCR + the app


@dataclass
class Equipo:
    ram_gb: float
    nucleos: int
    graficas: list[tuple[str, float]] = field(default_factory=list)  # (name, GB)
    apple: bool = False

    @property
    def memoria_grafica(self) -> float:
        if self.apple:
            return round(self.ram_gb * 0.65, 1)
        return max((g for _, g in self.graficas), default=0.0)


@dataclass
class Nivel:
    nivel: str
    modo: str
    modelo: str
    segundo_lector: str
    linea: str
    motivo: str


def _run(cmd: list[str]) -> str:
    if not shutil.which(cmd[0]):
        return ""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=4, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _ram_gb() -> float:
    try:
        if hasattr(os, "sysconf") and "SC_PHYS_PAGES" in os.sysconf_names:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except (ValueError, OSError):
        pass
    if platform.system() == "Windows":
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong),
                        ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong), ("f", ctypes.c_ulonglong)]

        st = MS()
        st.dwLength = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return st.ullTotalPhys / 2**30
    out = _run(["sysctl", "-n", "hw.memsize"]).strip()
    return int(out) / 2**30 if out.isdigit() else 0.0


def detectar() -> Equipo:
    graficas = []
    for line in _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]).splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) == 2 and p[1].replace(".", "").isdigit():
            graficas.append((p[0], round(float(p[1]) / 1024, 1)))
    out = _run(["rocm-smi", "--showmeminfo", "vram", "--json"])
    if out.strip().startswith("{"):
        try:
            for card, info in json.loads(out).items():
                tot = next((v for k, v in info.items() if "Total Memory" in k), None)
                if tot:
                    graficas.append((f"AMD {card}", round(int(tot) / 2**30, 1)))
        except (ValueError, TypeError):
            pass
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    return Equipo(round(_ram_gb(), 1), os.cpu_count() or 1, graficas, apple)


def modelos_instalados(host: str) -> set[str]:
    try:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=1.5) as r:
            nombres = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except (OSError, ValueError, KeyError):
        return set()
    return set(nombres) | {n.split(":")[0] for n in nombres if n.endswith(":latest")}


def elegir(eq: Equipo, instalados: set[str], niveles: dict | None = None) -> Nivel:
    """Pure decision (tested): best level this computer can run with the models it has."""
    niveles = NIVELES if niveles is None else niveles
    gpu = eq.memoria_grafica
    donde = ("el chip Apple" if eq.apple else f"la tarjeta gráfica ({gpu:g} GB)") if gpu else "el procesador"
    if MODELO_FT in instalados and eq.ram_gb >= RAM_MIN_BASICO:
        for modelo, minimo, donde_ in niveles.get("oficina", ()):
            disponible = gpu if donde_ == "gpu" else eq.ram_gb
            if modelo in instalados and disponible >= minimo:
                sitio = donde if donde_ == "gpu" else "el procesador"
                return Nivel("oficina", "hibrido", MODELO_FT, modelo,
                             f"Modo «Oficina»: reglas + modelo FacturaLocal + un segundo modelo ({modelo}) en {sitio}. "
                             "Si los dos no leen lo mismo, el documento va a revisión."
                             + ("" if donde_ == "gpu" else " Unos 9–15 segundos por documento sin tarjeta gráfica."),
                             f"{eq.ram_gb:g} GB de memoria, {gpu:g} GB de tarjeta gráfica, {modelo} instalado")
        return Nivel("basico", "hibrido", MODELO_FT, "",
                     f"Modo «Portátil básico»: reglas + modelo FacturaLocal en {donde}. Unos 5 segundos por documento "
                     "sin tarjeta gráfica.",
                     f"{eq.ram_gb:g} GB de memoria y el modelo FacturaLocal instalado")
    falta = ("el modelo FacturaLocal no está instalado o Ollama no está en marcha" if MODELO_FT not in instalados
             else f"este ordenador tiene {eq.ram_gb:g} GB de memoria (hacen falta {RAM_MIN_BASICO:g})")
    return Nivel("reglas", "reglas", MODELO_FT, "",
                 "Modo «Solo reglas»: funciona en cualquier ordenador; los documentos dudosos van a revisión.", falta)


def aplicar(cfg) -> Nivel:
    """Resolve cfg.nivel ('auto' or a level name) into cfg.modo / modelo / segundo_lector. Returns the decision."""
    eq = detectar()
    inst = modelos_instalados(cfg.ollama_host)
    n = elegir(eq, inst)
    if cfg.nivel == "basico" and n.nivel == "oficina":
        n = elegir(eq, inst, {})
    elif cfg.nivel == "reglas":
        n = Nivel("reglas", "reglas", MODELO_FT, "", "Modo «Solo reglas» (elegido en la configuración).", "configuración")
    cfg.modo, cfg.modelo, cfg.segundo_lector = n.modo, n.modelo, n.segundo_lector
    if n.segundo_lector:
        cfg.veto = "creible"  # the policy that was measured (D7): only values the reader can back up veto
    cfg.nivel_info = {"nivel": n.nivel, "linea": n.linea, "motivo": n.motivo}
    return n
