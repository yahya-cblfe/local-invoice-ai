#!/usr/bin/env bash
# Demo de FacturaLocal con documentos sintéticos (empresas ficticias). Todo local.
#   scripts/demo.sh            → demo completa (CLI, revisión, exportación, carpeta vigilada, API)
#   PAUSA=1 scripts/demo.sh    → se detiene entre pasos (para enseñarlo en directo)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
DEMO=${DEMO:-demo_run}
PORT=$($PY scripts/puerto_libre.py "${PORT:-8765}")
export FACTURALOCAL_DATOS="$DEMO/datos"
export FACTURALOCAL_MIS_NIFS=B17345679      # CIF ficticio de "Serveis Digitals Tramuntana S.L."
export FACTURALOCAL_MODO=${FACTURALOCAL_MODO:-reglas}
FL="$PY -m facturalocal"

paso() { echo; echo "════════ $* ════════"; if [[ "${PAUSA:-0}" == 1 ]]; then read -rp "(Enter para seguir) " _; fi; }

rm -rf "$DEMO"; mkdir -p "$DEMO"

paso "1. Procesar 17 documentos: PDF, fotos (PNG/JPG), texto; facturas, ticket, minuta con IRPF, rectificativa, catalán, no-facturas, foto con QR VeriFactu"
$FL procesar samples/

paso "2. Cola de revisión: lo que no cuadra o está duplicado NO se exporta sin mirar"
$FL revision

paso "3. Corregir: el total del #10 estaba mal impreso; el #16 es un duplicado → se descarta"
TOTAL10=$($PY - <<'PY'
import json; t=json.load(open("samples/10_descuadre_total.verdad.json"))
print(f'{t["base_imponible"] + t["cuota_iva"] - ((t.get("retencion_irpf") or {}).get("importe") or 0):.2f}')
PY
)
$FL corregir 10 "total=$TOTAL10" nota='"total corregido tras revisar el PDF"'
$FL corregir 16 descartar=true

paso "3b. Lote escaneado: un solo PDF (imágenes) con 3 facturas y una página de condiciones"
LOTE_ID=$($FL procesar --json samples/lote/escaneo_3_facturas.pdf | $PY -c '
import json, sys
d = json.load(sys.stdin)
r = d["resultado"]
print("   sin dividir → #%s estado=%s motivos=%s" % (d["id"], d["estado"], ",".join(r["motivos_revision"])), file=sys.stderr)
print(d["id"])')
echo "   ↑ no mezcla datos de varias facturas en silencio: lo manda a revisión (varias_facturas). Lo descartamos y dividimos:"
$FL corregir "$LOTE_ID" descartar=true > /dev/null
$FL procesar --dividir samples/lote/escaneo_3_facturas.pdf

paso "4. Exportar CSV para la gestoría (; y coma decimal, abre en Excel)"
$FL exportar --salida "$DEMO/facturas.csv"
$PY - "$DEMO/facturas.csv" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"), delimiter=";"))
print(f'{"fecha":<11}{"numero":<14}{"dir":<8}{"emisor":<34}{"base":>10}{"IVA":>9}{"total":>10}  categoría')
for r in rows:
    print(f'{r["fecha"]:<11}{r["numero"]:<14}{r["direccion"]:<8}{r["emisor_nombre"][:33]:<34}{r["base_imponible"]:>10}{r["cuota_iva"]:>9}{r["total"]:>10}  {r["categoria"]}')
print(f"\n{len(rows)} filas → {sys.argv[1]}   (Estimación, confírmalo con tu gestor.)")
PY

paso "4b. Libro de facturas recibidas (una fila por tipo de IVA, con trimestre) y resumen del periodo"
$FL exportar --formato libro-recibidas --salida "$DEMO/libro_recibidas.csv"
$PY - "$DEMO/libro_recibidas.csv" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig"), delimiter=";"))
print(f'{"trim":<5}{"fecha":<11}{"numero":<14}{"NIF":<11}{"base":>10}{"%IVA":>6}{"cuota":>9}{"RE":>7}{"total":>10}')
for r in rows:
    print(f'{r["periodo"]:<5}{r["fecha_expedicion"]:<11}{r["serie_numero"]:<14}{r["nif_tercero"]:<11}{r["base_imponible"]:>10}'
          f'{r["tipo_iva"]:>6}{r["cuota_iva"]:>9}{r["cuota_recargo"]:>7}{r["total_factura"]:>10}')
PY
$FL resumen

paso "5. Carpeta vigilada: dejar archivos en $DEMO/buzon/entrada"
mkdir -p "$DEMO/buzon/entrada"
cp samples/02_ticket_gasolinera.png "$DEMO/buzon/entrada/ticket_nuevo.png"
cp samples/13_presupuesto_no_es_factura.pdf "$DEMO/buzon/entrada/"
$FL vigilar "$DEMO/buzon" --una-vez
ls "$DEMO/buzon/salida" "$DEMO/buzon/procesados" "$DEMO/buzon/revision"

paso "6. API REST local (solo 127.0.0.1:$PORT) — así la llama otro programa"
$FL servir --puerto "$PORT" > "$DEMO/api.log" 2>&1 &
API=$!
trap 'kill $API 2>/dev/null || true' EXIT
for _ in $(seq 40); do curl -fs "http://127.0.0.1:$PORT/v1/salud" >/dev/null 2>&1 && break; sleep 0.25; done
curl -fs "http://127.0.0.1:$PORT/v1/salud"; echo
$FL generar --n 1 --semilla 4242 --negativos 0 --ruido 0 --formato png --salida "$DEMO/nueva" > /dev/null
NUEVA=$(ls "$DEMO"/nueva/*.png | head -1)
echo "POST /v1/documentos  ← $NUEVA (factura nueva, foto)"
curl -fs -F "archivo=@$NUEVA" "http://127.0.0.1:$PORT/v1/documentos" | $PY -c '
import json, sys
r = json.load(sys.stdin)["resultado"]
keep = ["es_factura", "tipo_documento", "emisor", "numero", "fecha", "base_imponible", "cuota_iva", "retencion_irpf", "total",
        "direccion", "categoria", "cuenta_pgc_sugerida", "confianza", "requiere_revision", "aviso"]
print(json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False, indent=1))'
echo
echo "Página de subida: http://127.0.0.1:$PORT/   Documentación API: http://127.0.0.1:$PORT/docs"
if [[ "${PAUSA:-0}" == 1 ]]; then read -rp "(Enter para cerrar la API) " _; fi
echo "Demo terminada. Resultados en $DEMO/"
