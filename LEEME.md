# FacturaLocal

Lectura de facturas españolas **en tu propio ordenador**: detecta si un documento es una
factura, extrae los datos (NIF/CIF, fecha, número, base, IVA, total, proveedor), lo clasifica
como **ingreso o gasto** y por **categoría de gasto**, comprueba que **base + IVA = total** y
manda a una **cola de revisión** lo que no cuadra. Exporta **CSV y JSON** para la gestoría.

- Sin nube: ningún documento sale del equipo. La API solo escucha en `127.0.0.1`.
- Funciona en un portátil normal, solo con CPU, sin modelo de IA (motor de reglas + validadores).
- Opcional: un modelo pequeño ajustado (Qwen3-1.7B + LoRA, 1,1 GB) vía Ollama local para los
  formatos raros y las fotos (modo `hibrido`); ≈3,5–4,6 s por documento en un ordenador sin GPU.
- Opcional: segunda lectura OCR (PaddleOCR vía RapidOCR, Apache-2.0) que se compara con tesseract en cada imagen: si no coinciden, a revisión. Se instala con `scripts/instalar.sh` (`FACTURALOCAL_OCR2=0` para desactivarla).

Además: PDF, fotos (OCR; en fotos de móvil con la mesa alrededor se recorta la hoja, se iguala la luz y se endereza antes de leer), texto, **correos guardados (.eml)** y **facturas electrónicas Facturae 3.2.x, UBL 2.1 / Peppol o CII** (.xml/.xsig) y **PDF Factur-X / ZUGFeRD** con el XML dentro (se leen los campos del XML, sin OCR; si el PDF visible no muestra el mismo total → revisión; varias facturas en un archivo = varias páginas, se separan con `--dividir`); **lotes escaneados** en un solo PDF
separados factura a factura; **libro de recibidas / expedidas** y **plantillas de exportación** para
el programa contable; **varios clientes** (gestorías); **informe de piloto** que mide el acierto con
tus propias facturas; página web local de subida y revisión.

> Estimación, confírmalo con tu gestor. FacturaLocal lee facturas; no presenta impuestos,
> no calcula la cuota de autónomos y no sustituye a tu asesoría.

English summary: offline Spanish invoice extractor/classifier with a REST API (127.0.0.1),
CLI, watch-folder and CSV/JSON export. Architecture and model plan: [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Exactitud medida y nota honesta (27/11/2026)

Cifras con documentos **ficticios** escritos a mano imitando formatos reales; aún **no** con facturas reales de clientes
(eso lo mide el piloto). "Todos los campos" = NIF emisor, número, fecha, base, IVA y total correctos a la vez.
"Error sin revisión" = algún campo mal y el documento NO fue a revisión (lo peor que puede pasar).

**A ciegas** (conjuntos congelados antes de ajustar nada, puntuados una sola vez):

| conjunto | antes (25/11) | ahora | errores sin revisión |
|---|---|---|---|
| sets 14–16 digitales (30) | 50 / 86 / 71 % | igual (medido a ciegas) | 1 → 1 |
| sets 14–16 escaneados (30) | 45,5 % | 63,6 % | 0 → 1 |
| sets 14–16 fotos de móvil (30) | 36,4 % | 50,0 % | 1 → 1 |
| fotos de tickets (46 + 8) | 0 % | 40 % / 37,5 % | 1 → 0 |
| **set 17 nuevo** (escrito después de todos los ajustes, 40 docs) | 50 % dig. / 30 % esc. / 20 % fotos / 0 % tickets | 50 / 40 / 50 / 0 % (con modelo: **70** / 40 / 50 / 0 %) | **0 de 40** |
| **set 18** (52 docs, escrito tras arreglar el 17) | 25 / 25 / 25 / 0 % | 33 / 33 / 42 / 20 % (con modelo: **75** / 50 / 67 / 20 %) | 2 → 2 (con modelo **0**) |
| **set 19** (60 docs, escrito tras arreglar el 18; valenciano, catalán, alemán) | 57 / 43 / 29 / 0 % | 57 / 57 / 50 / 17 % (con modelo: **79** / 71 / 64 / 25 %) | 1 → 2 (con modelo **1**, un ticket) |

Tras corregir los fallos de los sets 14–16 (ya no son ciegos): 0 errores sin revisión en sus 144 documentos.
Columnas: digital / escaneado / foto de móvil / foto de ticket, % de facturas con todos los campos bien. "Con modelo" =
modo híbrido con el modelo ajustado v1 en CPU. Lección de los sets 17–19: los arreglos de reglas se trasladan solo en
parte a formatos nuevos; el modelo es lo que sube los formatos nuevos (+15–30 puntos), salvo en tickets.
Un modelo v3 (entrenado el 27/11 con texto OCR real de escaneos, fotos y tickets sintéticos) ganó en el set 19
(86 / 79 / 79 / 25 %) pero no en el 18 y tuvo un error sin revisión más en 152 documentos: **se mantiene v1**
(detalle en docs/eval.md).
**Según el ordenador (27/11).** FacturaLocal mira al arrancar la memoria, la tarjeta gráfica y los modelos instalados
y elige solo; la página dice en una línea qué modo usa y por qué (`FACTURALOCAL_NIVEL=auto|reglas|basico|oficina`):

| nivel | qué usa | dónde | tiempo por documento | errores sin revisión (374 docs) |
|---|---|---|---|---|
| Solo reglas | reglas | cualquier ordenador | < 1 s | 3 |
| Portátil básico | reglas + modelo FacturaLocal (1,7B ajustado) | procesador, ≥ 6 GB de memoria | ≈ 4–5 s sin gráfica | 1 |
| Oficina | lo anterior + segundo modelo (qwen3:4b en gráfica ≥ 6 GB; o FacturaLocal v3 en el procesador) | gráfica o ≥ 8 GB | ≈ 2 s con gráfica, ≈ 9 s sin ella | **0** |

El segundo modelo no lee mejor: decide qué se acepta sin mirar (si lee otro dato y lo puede sostener, va a revisión).
Evitó el único error sin revisión que quedaba (un ticket), con 1–4 documentos más en revisión de cada 152. Modelos más
grandes (qwen3 8b, 14b) no fueron más seguros y son más lentos; solos, los modelos generales cometen más errores sin
revisión que las reglas. Para el nivel Oficina hay que instalar una vez el segundo modelo (`ollama pull qwen3:4b`,
unos 2,5 GB) o registrar FacturaLocal v3; FacturaLocal nunca descarga nada por su cuenta. Detalle: docs/eval.md
(«Niveles por ordenador»).

Conjuntos de ajuste (no ciegos, `scripts/regresion.py`): sintéticos 92–98 %, escaneados 94–100 %, fotos de móvil 96–98 %,
fotos de tickets 67,5 %, facturas electrónicas XML 100 %. Modelo exportado (Ollama, CPU): 99,3 % de coincidencia con el
modelo sin cuantizar, 95,8 % todos los campos en 120 documentos sintéticos, ≈4,6 s por documento.

**Nota (1–10)**

| aspecto | nota | por qué |
|---|---|---|
| PDF digital en formatos conocidos | 9 | 97–100 % en sintéticos y realistas ya vistos |
| Formatos nuevos (primera vez) | 6 | a ciegas, digital: 33–57 % solo reglas, 70–79 % con el modelo (sets 17–19); el resto va a revisión |
| Escaneos | 6 | 40–71 % a ciegas en formatos nuevos (con modelo); 94–100 % en formatos vistos |
| Fotos de móvil de una hoja | 5 | 50–67 % a ciegas con modelo; simuladas, falta probar con fotos reales |
| Fotos de tickets térmicos | 3 | 0–40 % a ciegas (set 19: 25 %); casi todo a revisión; aquí están los únicos errores sin revisión recientes |
| Facturas electrónicas (Facturae/UBL/CII/Factur-X) | 9 | ida y vuelta 100 %; sin probar aún con archivos de otros programas reales |
| Seguridad (no colar errores) | 8 | híbrido: 1 de 152 en los sets 17–19 (un ticket); nivel «Oficina»: 0 de 374 documentos medidos |
| **Conjunto: listo para un piloto de pago con auditoría** | **6** | ahorra trabajo en lo conocido y avisa en lo dudoso; **no** llega al objetivo de ≥ 98 % sin revisión |

Capturas: [docs/capturas/](docs/capturas/) (subida de una foto de móvil, cola de revisión con el dato dudoso
marcado, registro, piloto). Detalle de decisiones y números: [DECISIONS.md](DECISIONS.md), [docs/eval.md](docs/eval.md).

---

## Instalación (Linux / macOS / WSL)

Requisitos del sistema: Python ≥ 3.10, `poppler` (pdftotext/pdftoppm) y `tesseract`
(para fotos y PDF escaneados). Opcional: `zbar` (`zbarimg`) para leer el QR VeriFactu / TicketBAI.

```bash
# Arch:   sudo pacman -S poppler tesseract zbar
# Debian: sudo apt install poppler-utils tesseract-ocr tesseract-ocr-spa zbar-tools
python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
# Modelo OCR en español (2 MB) si tu tesseract no trae 'spa':
mkdir -p models/tessdata && curl -L -o models/tessdata/spa.traineddata \
  https://github.com/tesseract-ocr/tessdata_fast/raw/main/spa.traineddata
cp .env.example .env    # pon tus NIF en FACTURALOCAL_MIS_NIFS
.venv/bin/python -m pytest -q
.venv/bin/python scripts/regresion.py   # exactitud en los 12 conjuntos fijos; falla si alguno empeora
```

Después de la instalación no hace falta internet. En Linux también puedes usar `scripts/instalar.sh`.

### Windows 10/11

```powershell
winget install Python.Python.3.12 UB-Mannheim.TesseractOCR oschwartz10612.Poppler
py -3.12 -m venv .venv ; .venv\Scripts\pip install -e .[test]
# Si tesseract no trae español: descarga spa.traineddata en models\tessdata\ (ver arriba)
# QR VeriFactu (opcional): instala zbar (zbarimg.exe en el PATH); sin él, todo lo demás funciona igual
copy .env.example .env
.venv\Scripts\facturalocal servir          # http://127.0.0.1:8765
```

(Comprueba que `tesseract` y `pdftotext` están en el PATH: `tesseract --version`.)
El modo con modelo usa Ollama para Windows, también local.

## Uso rápido (CLI)

```bash
# Procesar archivos o una carpeta (PDF, PNG, JPG, TIFF, WEBP, TXT, Facturae .xml/.xsig y correos guardados .eml: cada adjunto es un documento)
.venv/bin/facturalocal --mis-nifs B17345679 procesar samples/

# Lote escaneado: un PDF con varias facturas → una entrada por factura
# (las páginas sin número propio, como condiciones o anexos, se quedan con la factura anterior)
.venv/bin/facturalocal procesar --dividir escaneo_octubre.pdf

# Cola de revisión y correcciones (la categoría corregida se recuerda por proveedor)
.venv/bin/facturalocal revision
.venv/bin/facturalocal corregir 10 total=302.90 categoria=otros_gastos

# Exportar para la gestoría (separador ';', decimales con coma, UTF-8 con BOM para Excel)
.venv/bin/facturalocal exportar --salida facturas_T3.csv --desde 2026-07-01 --hasta 2026-09-30
.venv/bin/facturalocal exportar --formato json --salida facturas.json
.venv/bin/facturalocal exportar --formato libro-recibidas --salida libro_recibidas_T3.csv --desde 2026-07-01 --hasta 2026-09-30

# Sumas del trimestre para el gestor (ingresos/gastos, IVA por tipo, categorías). Estimación.
.venv/bin/facturalocal resumen --desde 2026-07-01 --hasta 2026-09-30

# Piloto con TUS facturas: cuánto acierta en tu equipo (revisión + auditoría por muestreo)
.venv/bin/facturalocal piloto --muestra 20     # 20 facturas aceptadas al azar para comprobarlas a mano
.venv/bin/facturalocal verificar 3 7 12         # estas estaban bien
.venv/bin/facturalocal corregir 9 fecha=2026-03-15   # esta no
.venv/bin/facturalocal piloto                   # informe: % automático, campos corregidos, error silencioso con intervalo 95 %

# Gestorías: un registro separado por cliente (sus NIF, su memoria de proveedores, su exportación)
.venv/bin/facturalocal clientes alta fontaneria-pons --nombre "Fontanería Pons SL" --nifs B17345679
.venv/bin/facturalocal --cliente fontaneria-pons procesar facturas_pons/
.venv/bin/facturalocal --cliente fontaneria-pons exportar --formato libro-recibidas --salida pons_T4.csv
.venv/bin/facturalocal vigilar buzones/ --clientes   # buzones/<cliente>/entrada → registro de ese cliente

# Carpeta vigilada: deja archivos en buzon/entrada → resultados en buzon/salida
.venv/bin/facturalocal vigilar buzon/            # añade --dividir si escaneas lotes en un solo PDF
# Se puede descargar o escanear directamente en entrada/: espera a que el archivo deje de crecer e ignora
# descargas a medias (.crdownload, .part, .tmp) y bloqueos de Office (~$…). Un archivo que falla va a errores/ con su motivo.

# API local + página de subida en http://127.0.0.1:8765
.venv/bin/facturalocal servir
# …o con un clic: scripts/iniciar.sh (Linux/macOS) / scripts\iniciar.ps1 (Windows) abren también el navegador
```

Demo completa guiada: [docs/guion-demo.md](docs/guion-demo.md) y `scripts/demo.sh`.

## Integración con tu software (API REST local)

La API escucha solo en `127.0.0.1:8765`. Documentación interactiva en `/docs`.
Si defines `FACTURALOCAL_API_KEY`, envía la cabecera `X-Api-Key`.
Además, la API rechaza (403) peticiones cuyo `Host` no sea `127.0.0.1` / `localhost` / `::1` y las que
vengan de otra web abierta en el navegador (cabecera `Origin` ajena): así una página de internet no puede
leer ni subir facturas a tu equipo. Los programas (curl, Python, tu software contable) no se ven afectados.

| Método | Ruta | Uso |
|---|---|---|
| GET | `/v1/salud` | estado, modo, formatos, contadores |
| POST | `/v1/documentos` | subir un archivo (`multipart/form-data`, campo `archivo`) |
| POST | `/v1/texto` | enviar texto ya extraído `{"texto": "...", "nombre": "x.txt"}` |
| GET | `/v1/documentos` · `/v1/documentos/{id}` | consultar el registro |
| GET | `/v1/revision` | cola de revisión |
| POST | `/v1/documentos/{id}/correccion` | `{"campos": {"total": 121.0, "categoria": "suministros"}}` |
| GET | `/v1/exportar.csv` · `/v1/exportar.json` | exportación (`desde`, `hasta`, `estado`, `decimal=coma|punto`) |
| GET | `/v1/documentos/{id}/original` | el archivo original guardado en el equipo (PDF, imagen…) |
| POST | `/v1/documentos?dividir=true` | PDF con varias facturas (lote escaneado) → `{"documentos": [...]}`, una por factura |
| GET / POST | `/v1/clientes` | gestorías: lista / alta de clientes. En cualquier otra llamada, cabecera `X-Cliente: <id>` (o `?cliente=`) para usar el registro de ese cliente |
| GET | `/v1/piloto` | informe del piloto sobre los documentos de este equipo |
| POST | `/v1/documentos/{id}/verificar` | marca como correcto un documento auditado |
| GET | `/v1/exportar/terceros.csv` | proveedores y clientes para darlos de alta en el programa contable |
| GET | `/v1/exportar/libro-recibidas.csv` · `/v1/exportar/libro-expedidas.csv` | libro registro orientativo: una fila por tipo de IVA, con trimestre ([detalle](docs/exportacion.md)) |
| GET | `/v1/categorias` | categorías y cuenta PGC orientativa |
| GET | `/v1/resumen` | sumas por periodo (`desde`, `hasta`) — estimación para el gestor |

```bash
curl -s -F archivo=@samples/01_factura_fontaneria.pdf http://127.0.0.1:8765/v1/documentos | jq .resultado
```

```python
import requests
r = requests.post("http://127.0.0.1:8765/v1/documentos",
                  files={"archivo": open("factura.pdf", "rb")}).json()
f = r["resultado"]
if f["es_factura"] and not f["requiere_revision"]:
    contabilizar(f["emisor"]["nif"], f["numero"], f["fecha"], f["base_imponible"], f["cuota_iva"], f["total"])
```

Respuesta (resumen): `es_factura`, `tipo_documento`, `emisor{nombre,nif}`, `receptor{...}`, `numero`,
`fecha`, `base_imponible`, `desglose_iva[{tipo,base,cuota}]`, `cuota_iva`, `recargo_equivalencia`,
`retencion_irpf{tipo,importe}`, `total`, `direccion`, `categoria`, `cuenta_pgc_sugerida`,
`confianza`, `confianza_campos`, `validaciones[]`, `requiere_revision`, `motivos_revision[]`.
Esquema completo: [facturalocal/schema.json](facturalocal/schema.json). Columnas del CSV:
[docs/exportacion.md](docs/exportacion.md).

## Qué comprueba

| regla | qué hace |
|---|---|
| `cuadre_total` | base + IVA (+ recargo de equivalencia) − IRPF = total, con tolerancia de redondeo |
| `cuota_por_tipo` | cada cuota ≈ base × tipo (21 / 10 / 4 / 0 %) |
| `suma_bases` | la suma del desglose coincide con la base |
| `nif_emisor` / `nif_receptor` | dígito de control de NIF, NIE y CIF |
| `fecha` | no futura, no más antigua de 5 años |
| `duplicado` | mismo archivo o mismo emisor + número ya registrado |
| `parece_factura` | se clasificó como *no factura*, pero tiene NIF válido, número y base + IVA = total: se revisa en vez de descartarla (perder un gasto es el peor error) |
| `impuesto_no_iva` | factura electrónica con impuestos que no son IVA (IGIC de Canarias, IPSI de Ceuta y Melilla): se revisa |
| `pdf_xml_distintos` | PDF con factura electrónica adjunta (Factur-X / ZUGFeRD): el total del XML no aparece en el PDF que se ve; los datos se toman del XML, pero conviene mirar el PDF |
| `rol_contradictorio` | la otra parte ya figuraba en el registro en el papel contrario (era proveedor y ahora sale como cliente, o al revés): suele indicar emisor y receptor intercambiados |
| `ocr_discrepante` | foto o escaneo: las dos lecturas OCR independientes (tesseract y PaddleOCR) dan valores distintos en algún campo clave; se muestra la lectura más completa y que cuadra, pero hay que mirarla con la imagen |
| `segundo_lector` | modo «Oficina»: un segundo modelo independiente (qwen3:4b o FacturaLocal v3) lee otro valor en un dato clave (factura o no, NIF del emisor, número, fecha, base, IVA o total) y ese valor se sostiene por sí solo (sus importes cuadran, NIF válido, número presente en el texto) |
| `qr_fiscal` | lee el QR **VeriFactu** (AEAT) o **TicketBAI** de la factura (NIF, número, fecha, importe) y lo compara con lo extraído; rellena lo que falte. Sin internet: la URL no se abre |
| `varias_facturas` | un PDF de varias páginas parece contener varias facturas: procésalo con `--dividir` |
| `discrepancia_modelo` | (modo híbrido) reglas y modelo no coinciden en número, fecha, NIF o total |
| `importe_deducido` | un importe no aparece impreso y se ha calculado → revisar |
| `signo` | importes negativos solo en rectificativas |
| `tipo_iva` | tipo de IVA no habitual en España (distinto de 0, 4, 10, 21 y los de recargo) |
| `numero` | falta el número de factura |
| `deteccion_dudosa` | no está claro si el documento es una factura |
| `baja_confianza:<campo>` | ese campo se leyó con poca seguridad (p. ej. un número de factura escaneado con caracteres confundibles) |
| `confianza_global_baja` | ninguna regla falla, pero la confianza total queda bajo el umbral (`FACTURALOCAL_UMBRAL_REVISION`) |

## Modos

| modo | qué usa | cuándo |
|---|---|---|
| `reglas` (defecto) | texto/OCR + reglas + validadores + clasificador naive Bayes | siempre funciona, ~1 ms por documento de texto |
| `hibrido` | lo anterior + modelo local en Ollama; los validadores eligen campo a campo | formatos poco habituales |
| `llm` | el modelo manda, las reglas rellenan huecos | para evaluar el modelo |

Modelo: ver [export/README.md](export/README.md) (LoRA, GGUF, Modelfile) y las cifras en
[docs/eval.md](docs/eval.md).

## Datos y privacidad

- Todo se queda en `data/registro.sqlite` (configurable) y una copia de cada original en
  `data/originales/` (para el botón "Ver original" al revisar; desactivable con
  `FACTURALOCAL_GUARDAR_ORIGINALES=0`). No hay telemetría.
- **Copias de seguridad**: como nada está en la nube, haz copia. `facturalocal copia` crea un .zip
  con el registro (y el de cada cliente) y los originales; guárdalo fuera del equipo. Para
  restaurar, descomprímelo en una carpeta y usa `--datos <carpeta>` (o `FACTURALOCAL_DATOS`).
- Los datos de entrenamiento y de las demos son **sintéticos** (empresas inventadas, NIF
  ficticios con dígito de control válido). No se ha usado ninguna factura real.

## Estructura

```
facturalocal/        paquete (ingest, extract_rules, classify, validate, pipeline, store, export, api, cli, watch, llm,
                     segment = lotes, clientes = gestorías, piloto = informe de piloto, resumen, foto = limpieza de fotos de móvil)
facturalocal/synth/  generador sintético (entidades, 10 maquetas, ruido OCR, negativos, PDF/PNG)
facturalocal/models/ clasificadores naive Bayes entrenados con datos sintéticos (JSON)
scripts/             build_sft.py, train_lora.py, eval_llm.py, score_llm.py, make_samples.py, demo.sh, ...
samples/             17 documentos sintéticos de demo con su verdad (.verdad.json) + samples/lote/ (PDF escaneado con 3 facturas)
docs/                guion de demo, exportación, evaluación, capturas
eval/                resultados de evaluación (JSON) + realistas*.jsonl (documentos realistas escritos a mano)
export/              Modelfile de Ollama, notas de exportación GGUF y plantillas de exportación (export/plantillas/)
```
