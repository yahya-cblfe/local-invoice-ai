# Guion de demo — FacturaLocal (15 minutos)

Para enseñar en un portátil, delante de un autónomo, una gestoría o una pyme.
Todo funciona **sin internet**. Los documentos son **sintéticos** (empresas inventadas).

## Antes de empezar (una vez)

```bash
cd invoice-local-ai
.venv/bin/python -m pytest -q        # 65+ pruebas en verde
scripts/prueba_web.sh                # (tras la demo) comprueba la página web en un Chromium sin ventana
```

Desconecta el wifi si quieres demostrar que no sale nada del equipo.

## Arranque rápido

```bash
PAUSA=1 scripts/demo.sh      # se detiene en cada paso; Enter para seguir
```

## Qué decir en cada paso

**0. El problema (1 min).** "Cada trimestre recibes facturas en PDF, fotos de tickets del móvil y
correos. Alguien las teclea en Excel o en el programa de la gestoría. FacturaLocal las lee en
tu ordenador, sin subirlas a ninguna nube."

**1. Procesar la carpeta (3 min).** El script procesa 17 documentos de `samples/`:
- `01` PDF de un fontanero → gasto, `reparaciones_mantenimiento`, cuenta 622 orientativa.
- `02` foto de un ticket de parking (OCR) → `factura_simplificada`.
- `03` minuta de un profesional con **retención de IRPF**: base + IVA − IRPF = total.
- `04` mayorista con **varios tipos de IVA** (21/10/4) desglosados.
- `05` factura en **catalán** escaneada en JPG.
- `08` factura **emitida** por la empresa demo → la marca como **ingreso** (porque reconoce
  su CIF, configurado en `FACTURALOCAL_MIS_NIFS`).
- `09` **rectificativa** con importes negativos.
- `11` y `12` formatos que el sistema no "conocía" al diseñarse (tabla resumen, correo).
- `13`–`15` presupuesto, albarán y **proforma**: "no es factura" → no entran en contabilidad.

**2. Cola de revisión (2 min).** Mensaje clave: *"no se fía de sí mismo"*.
- `10`: la factura suma mal (base + IVA ≠ total impreso). Se ve la diferencia exacta.
- `16`: el mismo PDF enviado dos veces → **duplicado**.
- `17`: foto de una factura con **QR VeriFactu**: el QR lleva NIF, número, fecha e importe;
  FacturaLocal lo lee y lo compara con lo extraído ("coincide con el QR verifactu"). Si no coincide, a revisión.
- Si preguntan *"¿y si se equivoca al decir que algo no es factura?"*: un documento descartado que tiene NIF
  válido, número y base + IVA = total no se tira, va a revisión ("Descartado, pero parece una factura") con
  los datos ya leídos y un botón **«Es una factura: guardar»**. Y si un proveedor de siempre aparece de
  repente como cliente, también a revisión ("¿Emisor y cliente intercambiados?").
Lo dudoso nunca se exporta sin que una persona lo mire.

**3. Corregir (1 min).** Una corrección por línea de comandos o por API. Si corriges la
categoría de un proveedor, **la recuerda** para las siguientes facturas de ese NIF.

**3b. Lote escaneado (1 min).** Un único PDF de imágenes con tres facturas y una página de
condiciones, como cuando se escanea un montón de papel. Sin la opción de dividir, FacturaLocal
**no mezcla** datos de facturas distintas: lo manda a revisión (`varias_facturas`). Con
`--dividir` (o la casilla en la página de subida) salen tres entradas; la página de condiciones
se queda con su factura.

**4. Exportar para la gestoría (2 min).** CSV con `;` y coma decimal que abre Excel tal cual;
columnas por tipo de IVA, IRPF, recargo, cuenta PGC orientativa. Abre `demo_run/facturas.csv`.
Explica: *"La cuenta contable es una sugerencia. Estimación, confírmalo con tu gestor."*

**4b. Libro de recibidas y resumen (1 min).** El mismo registro sale como libro de facturas
recibidas: una fila por tipo de IVA (la factura del mayorista con 21 % y 4 % ocupa dos filas),
con ejercicio y trimestre, y el total solo en la primera fila para que las sumas cuadren.
Después, `resumen` suma bases y cuotas por tipo y gastos por categoría. Di claramente: *"Es un
punto de partida para la gestoría, no un fichero oficial ni una liquidación. Estimación,
confírmalo con tu gestor."*

**5. Carpeta vigilada (2 min).** Copia un archivo a `demo_run/buzon/entrada/`: aparece su JSON
en `salida/`, el original pasa a `procesados/` o `revision/`, y `salida/registro.csv` se
actualiza. Sirve para conectarlo con una carpeta de escaneo o una carpeta compartida.
(En la demo, el ticket reenviado se detecta como duplicado.)

**6. API para su software (2 min).** `http://127.0.0.1:8765/docs` muestra la API. Un programa de
facturación, un ERP o un script de la gestoría envía el PDF y recibe JSON. Abre
`http://127.0.0.1:8765/` y arrastra un PDF de `samples/` en la página de subida
(para ver la API en directo: `.venv/bin/facturalocal servir`).

**6b. La página local (2 min, opcional).** Con `facturalocal servir` abierto, en `http://127.0.0.1:8765/`:
- *Revisión*: cada tarjeta dice **por qué** está en revisión, en castellano llano, y tiene **Ver original** para comparar.
- *Registro*: elige **4T 2026**; los enlaces de descarga (CSV, libros, proveedores y clientes)
  quedan filtrados por ese trimestre.
- *Piloto*: "Sacar muestra de 20" → marcar cada una como **Correcta** o **Tiene un error…**: el
  informe calcula el error que nadie habría visto, con su intervalo. *"Esto es lo que medimos en
  las dos semanas de prueba con tus facturas."*

**6c. Para gestorías (1 min, si el público es una gestoría).**
```bash
.venv/bin/facturalocal clientes alta fontaneria-pons --nombre "Fontanería Pons SL" --nifs B17345679
.venv/bin/facturalocal --cliente fontaneria-pons procesar samples/01_factura_fontaneria.pdf
.venv/bin/facturalocal --cliente fontaneria-pons exportar --plantilla export/plantillas/recibidas_generica.json
```
Cada cliente tiene su registro, sus NIF y su memoria de proveedores; `vigilar buzones/ --clientes`
da un buzón por cliente. La plantilla JSON adapta columnas, orden y formato de fecha al programa
contable que usen, sin programar. Los correos guardados (`.eml`) se procesan con sus adjuntos.
Las facturas electrónicas **Facturae** (`18_factura_electronica_facturae.xml`) se leen directamente del XML,
sin OCR: todos los campos exactos. Igual con los **PDF Factur-X / ZUGFeRD** que mandan proveedores franceses o
alemanes (`19_factura_pdf_facturx.pdf`): se ve un PDF normal, pero lleva la factura en XML dentro y se lee de ahí;
si alguien retoca el PDF y el total visible ya no coincide con el XML, va a revisión.

**7. Cierre (1 min).** Qué funciona hoy y qué es plan: ver `LEEME.md`.

## Preguntas frecuentes

- *¿Funciona con mis facturas reales?* Las cifras publicadas son sobre documentos sintéticos.
  El siguiente paso es una **prueba local con 50–100 facturas tuyas**, en tu equipo, midiendo
  aciertos campo a campo antes de comprometer nada.
- *¿Y si la foto es mala?* Si se ve la mesa alrededor, FacturaLocal recorta la hoja, iguala la luz (sombras) y la endereza antes de leerla. Si aun así se lee mal, baja la confianza y va a revisión; no inventa datos.
- *¿Calcula mis impuestos?* No. Lee facturas y prepara los datos para tu gestor. No calcula
  la cuota de autónomos ni presenta modelos.
- *¿Necesita tarjeta gráfica?* No. El modo con modelo de IA es opcional (≈3,5–4,6 s por documento en CPU).
- *¿Y las facturas con QR de VeriFactu?* Se lee el QR (NIF, número, fecha, importe) y se cruza
  con lo extraído; si no coincide, a revisión. La URL del QR no se abre: todo sigue sin internet.
- *¿Cuánto acierta?* Con formatos que nunca había visto, en nuestras pruebas escritas a mano,
  entre el 50 y el 100 % de facturas salieron perfectas a la primera (en la última prueba a ciegas, 50 % solo con reglas y 70 % con el modelo, 0 errores sin revisión) y casi todo el resto fue a revisión; con fotos de tickets todavía es poco (0–40 %). Por eso el piloto
  mide con **tus** facturas antes de comprometer nada.

## Si algo falla en directo

- `tesseract` no instalado → los PDF con texto siguen funcionando; las fotos dan error claro.
- Puerto ocupado → `PORT=8790 scripts/demo.sh`.
- Para empezar de cero: `rm -rf demo_run`.
