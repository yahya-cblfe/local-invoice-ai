import sys
from pathlib import Path

import os

import pytest

# tests run in rules mode unless a test says otherwise (no automatic level from this machine's hardware)
os.environ.setdefault("FACTURALOCAL_MODO", "reglas")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FACTURA_TXT = """Fontanería Mistral S.L.
C/ Major, 12, 17600 Figueres (Girona)
CIF: B17345674

                FACTURA
Nº Factura: F-2026-0042        Fecha: 14/03/2026

Cliente: Serveis Digitals Tramuntana S.L.
NIF: B17345674X

Concepto                                   Importe
Reparación avería calentador                 200,00
Desplazamiento técnico                        30,00
-----------------------------------------------------
                         Base imponible:     230,00
                                IVA 21%:      48,30
                          TOTAL FACTURA:     278,30 €
"""


@pytest.fixture
def factura_txt():
    from facturalocal.nif import cif_control
    d, _ = cif_control("B", "1734567")
    own = f"B1734567{d}"
    em_d, _ = cif_control("B", "6612345")
    em = f"B6612345{em_d}"
    return FACTURA_TXT.replace("CIF: B17345674", f"CIF: {em}").replace("NIF: B17345674X", f"NIF: {own}"), em, own


@pytest.fixture
def cfg(tmp_path):
    from facturalocal.config import Config
    return Config(mis_nifs=[], modo="reglas", datos_dir=tmp_path / "datos")
