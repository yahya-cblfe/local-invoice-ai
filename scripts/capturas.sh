#!/usr/bin/env bash
# Screenshots of the local web page processing real-looking inputs (phone photos, a ticket photo, a scan,
# digital PDFs) into a throw-away registry → docs/capturas/*.png. Needs chromium + node (like prueba_web.sh).
#   scripts/capturas.sh
set -euo pipefail
cd "$(dirname "$0")/.."
command -v chromium >/dev/null && command -v node >/dev/null || { echo "necesita chromium y node"; exit 3; }
T=$(mktemp -d); mkdir -p "$T/datos" docs/capturas
P=$(.venv/bin/python scripts/puerto_libre.py 8799); D=$(.venv/bin/python scripts/puerto_libre.py 9334)
FACTURALOCAL_DATOS="$T/datos" FACTURALOCAL_MIS_NIFS=B17345679 .venv/bin/python -m facturalocal servir --puerto "$P" > "$T/api.log" 2>&1 &
API=$!
chromium --headless=new --disable-gpu --no-sandbox --user-data-dir="$T/chrome" --remote-debugging-port="$D" about:blank > "$T/chrome.log" 2>&1 &
CHR=$!
trap 'kill $API $CHR 2>/dev/null || true; rm -rf "$T"' EXIT
for _ in $(seq 60); do curl -fs http://127.0.0.1:$P/v1/salud >/dev/null 2>&1 && break; sleep 0.25; done
# registry content: demo samples + simulated phone photos / scans / ticket photos (tuning sets, fake companies)
for f in samples/0[1-9]_*.pdf samples/1[0-3]_*.pdf samples/*.png samples/*.jpg \
         data/fotos_movil2/real10-01-emitida_saas_p1.jpg data/fotos_movil2/real7-0[1-3]*_p1.jpg \
         data/tickets_foto_ajuste/real-07-ticket_gasolinera_f1.jpg data/tickets_foto_ajuste/real-03-ticket_restaurante_f2.jpg \
         data/realistas_jpg3/real8-0[1-3]*.jpg; do
  [[ -f "$f" ]] && curl -fs -o /dev/null -F "archivo=@$f" "http://127.0.0.1:$P/v1/documentos" || true
done
# live upload of one phone photo through the page itself (same path as a user dropping a file)
.venv/bin/python - "$T/pasos.json" "$PWD/docs/capturas" <<'PY'
import base64, json, sys
foto = "data/fotos_movil2/real9-01-electricidad_p1.jpg"
import glob
foto = (sorted(glob.glob("data/fotos_movil2/real9-0*_p1.jpg")) or sorted(glob.glob("data/fotos_movil2/*_p1.jpg")))[0]
b64 = base64.b64encode(open(foto, "rb").read()).decode()
out = sys.argv[2]
up = ("const b=atob('%s');const u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);"
      "const dt=new DataTransfer();dt.items.add(new File([u],'foto_movil.jpg',{type:'image/jpeg'}));"
      "const f=document.getElementById('f');f.files=dt.files;f.dispatchEvent(new Event('change'));1") % b64
steps = [
  {"name": "subir_foto", "js": up, "wait": 12000, "shot": f"{out}/1_subir_foto_movil.png"},
  {"name": "revision", "js": "document.querySelector('nav button[data-t=revision]').click(); 1", "wait": 2500, "shot": f"{out}/2_revision.png", "full": True},
  {"name": "registro", "js": "document.querySelector('nav button[data-t=registro]').click(); 1", "wait": 2500, "shot": f"{out}/3_registro.png", "full": True},
  {"name": "piloto", "js": "document.querySelector('nav button[data-t=piloto]').click(); 1", "wait": 1500, "shot": f"{out}/4_piloto.png"},
]
json.dump(steps, open(sys.argv[1], "w"))
PY
OUT=$(timeout 180 node scripts/ui_cdp.mjs "$D" "http://127.0.0.1:$P/" "$T/pasos.json")
echo "$OUT" | cut -c1-200
ls -la docs/capturas
