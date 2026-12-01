#!/usr/bin/env bash
# End-to-end check of the local web page in a real headless Chromium (no extra libraries:
# Chrome DevTools Protocol over Node's built-in WebSocket). Uses a COPY of the demo registry.
#   scripts/demo.sh && scripts/prueba_web.sh
set -euo pipefail
cd "$(dirname "$0")/.."
command -v chromium >/dev/null && command -v node >/dev/null || { echo "necesita chromium y node"; exit 3; }
[[ -d demo_run/datos ]] || { echo "ejecuta antes scripts/demo.sh"; exit 3; }
T=$(mktemp -d); cp -r demo_run/datos "$T/datos"
P=$(.venv/bin/python scripts/puerto_libre.py 8798); D=$(.venv/bin/python scripts/puerto_libre.py 9333)
FACTURALOCAL_DATOS="$T/datos" FACTURALOCAL_MIS_NIFS=B17345679 .venv/bin/python -m facturalocal servir --puerto "$P" > "$T/api.log" 2>&1 &
API=$!
chromium --headless=new --disable-gpu --no-sandbox --user-data-dir="$T/chrome" --remote-debugging-port="$D" about:blank > "$T/chrome.log" 2>&1 &
CHR=$!
trap 'kill $API $CHR 2>/dev/null || true; rm -rf "$T"' EXIT
for _ in $(seq 40); do curl -fs http://127.0.0.1:$P/v1/salud >/dev/null 2>&1 && break; sleep 0.25; done
OUT=$(timeout 90 node scripts/ui_cdp.mjs "$D" "http://127.0.0.1:$P/" scripts/ui_pasos.json)
echo "$OUT"
echo "$OUT" | tail -1 | grep -q '"errors":\[\]' && echo "OK: sin errores de JavaScript" || { echo "ERRORES en la página"; exit 1; }
