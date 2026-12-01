#!/usr/bin/env bash
# Instalación local en Linux (Debian/Ubuntu o Arch). No envía datos a ningún sitio.
set -euo pipefail
cd "$(dirname "$0")/.."
need() { command -v "$1" >/dev/null 2>&1; }
if ! need pdftotext || ! need tesseract; then
  echo "Faltan poppler y/o tesseract."
  if need apt-get; then echo "  sudo apt install poppler-utils tesseract-ocr tesseract-ocr-spa"; fi
  if need pacman; then echo "  sudo pacman -S poppler tesseract"; fi
  exit 1
fi
if ! need zbarimg; then
  echo "Aviso: sin zbar no se leerá el QR VeriFactu/TicketBAI (opcional)."
  if need apt-get; then echo "  sudo apt install zbar-tools"; fi
  if need pacman; then echo "  sudo pacman -S zbar"; fi
fi
PY=${PYTHON:-python3}
$PY -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e '.[test]'
# optional second OCR engine for phone photos / scans (≈60 MB with ONNX Runtime; models ≈20 MB fetched once here).
# Skip with FACTURALOCAL_OCR2=0: the product then uses tesseract only.
if [[ "${FACTURALOCAL_OCR2:-1}" != "0" ]]; then
  .venv/bin/pip install -q -e '.[test,ocr2]' && .venv/bin/python -c "from facturalocal import ocr2; ocr2._engine()" \
    || echo "Aviso: no se pudo instalar el segundo OCR (opcional); se usará solo tesseract."
fi
if ! tesseract --list-langs 2>/dev/null | grep -qx spa && [[ ! -f models/tessdata/spa.traineddata ]]; then
  mkdir -p models/tessdata
  curl -fsSL -o models/tessdata/spa.traineddata https://github.com/tesseract-ocr/tessdata_fast/raw/main/spa.traineddata
  TD=$(tesseract --list-langs 2>&1 | head -1 | sed -n 's/.*"\(.*\)".*/\1/p')
  cp "${TD%/}/eng.traineddata" models/tessdata/ 2>/dev/null || true
fi
[[ -f .env ]] || cp .env.example .env
.venv/bin/python -m pytest -q
echo "Listo. Edita .env (FACTURALOCAL_MIS_NIFS) y prueba: scripts/demo.sh"
