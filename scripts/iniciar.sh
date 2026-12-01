#!/usr/bin/env bash
# Arranca FacturaLocal (solo 127.0.0.1) y abre la página en el navegador. Ctrl+C para parar.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=$(.venv/bin/python scripts/puerto_libre.py "${PORT:-8765}")
.venv/bin/python -m facturalocal servir --puerto "$PORT" &
API=$!
trap 'kill $API 2>/dev/null || true' EXIT INT TERM
for _ in $(seq 40); do curl -fs "http://127.0.0.1:$PORT/v1/salud" >/dev/null 2>&1 && break; sleep 0.25; done
URL="http://127.0.0.1:$PORT/"
echo "FacturaLocal en $URL (nada sale de este equipo)"
(command -v xdg-open >/dev/null && xdg-open "$URL" >/dev/null 2>&1) || (command -v open >/dev/null && open "$URL") || true
wait $API
