# Evaluación

Generado por `scripts/eval_report.py` el 2026-11-25. Todos los documentos son **sintéticos** (empresas y NIF inventados); no hay facturas reales. Las cifras indican el comportamiento en estos formatos, no garantizan el mismo acierto con facturas reales: eso se mide en el piloto con documentos del cliente, en su equipo.

## Motor de reglas (sin modelo, CPU)

| conjunto | docs | facturas | detección | todos los campos clave | NIF emisor | nº | fecha | base | IVA | total | categoría | revisión | errores sin revisión | latencia extracción p50 | ingesta p50 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| test (maquetas de entrenamiento, entidades nuevas) | 600 | 491 | 100.0 % | **97.4 %** | 99.8 % | 99.2 % | 99.0 % | 99.4 % | 99.8 % | 99.6 % | 100.0 % | 10.0 % | 0.6 % | 2.03 ms | — |
| holdout (2 maquetas nunca vistas) | 300 | 231 | 98.3 % | **91.8 %** | 97.8 % | 93.5 % | 95.7 % | 97.8 % | 97.8 % | 97.4 % | 100.0 % | 21.2 % | 1.7 % | 1.15 ms | — |
| holdout2 (2 maquetas posteriores; ciego = 20,8 %, ver notas) | 200 | 168 | 100.0 % | **93.5 %** | 100.0 % | 99.4 % | 99.4 % | 94.6 % | 100.0 % | 98.2 % | 100.0 % | 24.4 % | 0.0 % | 1.79 ms | — |
| PDF → pdftotext | 40 | 30 | 100.0 % | **100.0 %** | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 6.7 % | 0.0 % | 1.72 ms | 173.7 ms |
| PNG escaneado → OCR tesseract | 60 | 45 | 100.0 % | **95.6 %** | 100.0 % | 97.8 % | 100.0 % | 100.0 % | 100.0 % | 97.8 % | 100.0 % | 15.6 % | 0.0 % | 1.39 ms | 478.4 ms |
| JPG escaneado → OCR (semilla 23; usado para ajustar el 25/11) | 80 | 59 | 100.0 % | **93.2 %** | 100.0 % | 98.3 % | 98.3 % | 98.3 % | 96.6 % | 100.0 % | 100.0 % | 18.6 % | 1.7 % | 1.41 ms | 492.6 ms |
| JPG escaneado → OCR (semilla 29, creado después: **ciego**) | 80 | 63 | 100.0 % | **85.7 %** | 95.2 % | 95.2 % | 100.0 % | 100.0 % | 96.8 % | 98.4 % | 100.0 % | 28.6 % | 0.0 % | 1.49 ms | 274.0 ms |

*Todos los campos clave* = NIF emisor, número, fecha, base, cuota IVA y total correctos a la vez. *Errores sin revisión* = facturas con algún campo clave mal que **no** se enviaron a revisión (el riesgo real).

### Validador de descuadres (base + IVA − IRPF ≠ total)

| conjunto | facturas manipuladas detectadas | falsas alarmas en facturas correctas |
|---|---|---|
| test (maquetas de entrenamiento, entidades nuevas) | 100.0 % (37) | 2.6 % (454) |
| holdout (2 maquetas nunca vistas) | 100.0 % (20) | 3.4 % (206) |
| holdout2 (2 maquetas posteriores; ciego = 20,8 %, ver notas) | 100.0 % (12) | 16.0 % (156) |
| PDF → pdftotext | 100.0 % (2) | 0.0 % (28) |
| PNG escaneado → OCR tesseract | 100.0 % (1) | 6.8 % (44) |
| JPG escaneado → OCR (semilla 23; usado para ajustar el 25/11) | 100.0 % (6) | 7.5 % (53) |
| JPG escaneado → OCR (semilla 29, creado después: **ciego**) | 100.0 % (5) | 10.3 % (58) |

### Por maqueta (todos los campos clave)

| maqueta | docs | todos clave | campos clave |
|---|---|---|---|
| catalan (test) | 56 | 100.0 % | 100.0 % |
| clasica (test) | 50 | 96.0 % | 99.3 % |
| compacta (test) | 59 | 94.9 % | 99.2 % |
| minuta (test) | 66 | 97.0 % | 99.5 % |
| multi_iva (test) | 77 | 98.7 % | 99.4 % |
| saas (test) | 62 | 100.0 % | 100.0 % |
| suministro (test) | 61 | 93.4 % | 98.9 % |
| ticket (test) | 60 | 98.3 % | 99.4 % |
| email_texto (holdout) | 102 | 89.2 % | 94.1 % |
| tabla_resumen (holdout) | 129 | 93.8 % | 98.7 % |
| marketplace (holdout2) | 95 | 88.4 % | 97.5 % |
| moderna (holdout2) | 73 | 100.0 % | 100.0 % |

Nota honesta sobre el *holdout*: el generador nunca usa esas dos maquetas para entrenar los clasificadores ni el modelo LoRA, pero las reglas se escribieron a mano por la misma persona que diseñó el generador, así que para el motor de reglas el holdout es una aproximación optimista a "formato desconocido".

## Modelo ajustado (LoRA) y modo híbrido

**base-zeroshot (Qwen3-1.7B sin ajustar)** — 340 documentos, JSON válido 330/340, GPU por lotes 0.521 s/doc

| modo / conjunto | docs | detección | todos los campos clave | NIF emisor | nº | fecha | total | categoría | revisión | errores sin revisión |
|---|---|---|---|---|---|---|---|---|---|---|
| llm/eval_png | 60 | 96.7 % | **75.6 %** | 88.9 % | 91.1 % | 93.3 % | 95.6 % | 100.0 % | 95.6 % | 4.4 % |
| hibrido/eval_png | 60 | 100.0 % | **91.1 %** | 100.0 % | 95.6 % | 97.8 % | 97.8 % | 100.0 % | 24.4 % | 0.0 % |
| reglas/eval_png | 60 | 100.0 % | **95.6 %** | 100.0 % | 97.8 % | 100.0 % | 97.8 % | 100.0 % | 15.6 % | 0.0 % |
| llm/holdout | 60 | 98.3 % | **81.2 %** | 100.0 % | 100.0 % | 91.7 % | 100.0 % | 100.0 % | 89.6 % | 2.1 % |
| hibrido/holdout | 60 | 100.0 % | **95.8 %** | 100.0 % | 97.9 % | 95.8 % | 100.0 % | 100.0 % | 27.1 % | 0.0 % |
| reglas/holdout | 60 | 100.0 % | **91.7 %** | 100.0 % | 93.8 % | 95.8 % | 100.0 % | 100.0 % | 20.8 % | 2.1 % |
| llm/holdout2 | 60 | 93.3 % | **41.7 %** | 93.8 % | 95.8 % | 97.9 % | 97.9 % | 100.0 % | 83.3 % | 2.1 % |
| hibrido/holdout2 | 60 | 100.0 % | **93.8 %** | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 22.9 % | 0.0 % |
| reglas/holdout2 | 60 | 100.0 % | **93.8 %** | 100.0 % | 100.0 % | 100.0 % | 95.8 % | 100.0 % | 25.0 % | 0.0 % |
| llm/test | 100 | 98.0 % | **77.1 %** | 97.6 % | 84.3 % | 94.0 % | 98.8 % | 100.0 % | 96.4 % | 2.4 % |
| hibrido/test | 100 | 100.0 % | **87.9 %** | 100.0 % | 89.2 % | 97.6 % | 100.0 % | 100.0 % | 27.7 % | 0.0 % |
| reglas/test | 100 | 100.0 % | **98.8 %** | 100.0 % | 98.8 % | 100.0 % | 100.0 % | 100.0 % | 10.8 % | 0.0 % |
| llm/compuesta | 60 | 96.7 % | **88.0 %** | 96.0 % | 92.0 % | 94.0 % | 96.0 % | 100.0 % | 96.0 % | 4.0 % |
| hibrido/compuesta | 60 | 100.0 % | **94.0 %** | 100.0 % | 96.0 % | 98.0 % | 100.0 % | 100.0 % | 26.0 % | 0.0 % |
| reglas/compuesta | 60 | 100.0 % | **98.0 %** | 100.0 % | 100.0 % | 100.0 % | 98.0 % | 100.0 % | 22.0 % | 0.0 % |

**lora v1 sobre JPG nuevos** — 80 documentos, JSON válido 80/80, GPU por lotes 0.472 s/doc

| modo / conjunto | docs | detección | todos los campos clave | NIF emisor | nº | fecha | total | categoría | revisión | errores sin revisión |
|---|---|---|---|---|---|---|---|---|---|---|
| llm/eval_jpg | 80 | 100.0 % | **93.2 %** | 96.6 % | 98.3 % | 100.0 % | 100.0 % | 98.1 % | 23.7 % | 1.7 % |
| hibrido/eval_jpg | 80 | 100.0 % | **96.6 %** | 100.0 % | 98.3 % | 100.0 % | 100.0 % | 98.1 % | 18.6 % | 1.7 % |
| reglas/eval_jpg | 80 | 100.0 % | **91.5 %** | 100.0 % | 96.6 % | 98.3 % | 100.0 % | 98.1 % | 20.3 % | 1.7 % |

**lora-jpg2** — 80 documentos, JSON válido 80/80, GPU por lotes 0.302 s/doc

| modo / conjunto | docs | detección | todos los campos clave | NIF emisor | nº | fecha | total | categoría | revisión | errores sin revisión |
|---|---|---|---|---|---|---|---|---|---|---|
| llm/eval_jpg2 | 80 | 100.0 % | **90.5 %** | 93.7 % | 98.4 % | 98.4 % | 100.0 % | 100.0 % | 34.9 % | 1.6 % |
| hibrido/eval_jpg2 | 80 | 100.0 % | **93.7 %** | 96.8 % | 98.4 % | 100.0 % | 98.4 % | 100.0 % | 27.0 % | 0.0 % |
| reglas/eval_jpg2 | 80 | 100.0 % | **85.7 %** | 95.2 % | 95.2 % | 100.0 % | 98.4 % | 100.0 % | 27.0 % | 1.6 % |

**lora (v1, el modelo exportado)** — 810 documentos, JSON válido 809/810, GPU por lotes 0.313 s/doc

| modo / conjunto | docs | detección | todos los campos clave | NIF emisor | nº | fecha | total | categoría | revisión | errores sin revisión |
|---|---|---|---|---|---|---|---|---|---|---|
| llm/eval_png | 60 | 100.0 % | **95.6 %** | 95.6 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 22.2 % | 0.0 % |
| hibrido/eval_png | 60 | 100.0 % | **97.8 %** | 100.0 % | 100.0 % | 100.0 % | 97.8 % | 100.0 % | 13.3 % | 0.0 % |
| reglas/eval_png | 60 | 100.0 % | **95.6 %** | 100.0 % | 97.8 % | 100.0 % | 97.8 % | 100.0 % | 15.6 % | 0.0 % |
| llm/holdout | 150 | 100.0 % | **95.0 %** | 99.2 % | 100.0 % | 99.2 % | 100.0 % | 99.0 % | 18.5 % | 0.0 % |
| hibrido/holdout | 150 | 99.3 % | **96.6 %** | 99.2 % | 98.3 % | 97.5 % | 98.3 % | 100.0 % | 18.5 % | 0.8 % |
| reglas/holdout | 150 | 98.7 % | **91.6 %** | 98.3 % | 93.3 % | 96.6 % | 97.5 % | 100.0 % | 20.2 % | 1.7 % |
| llm/holdout2 | 150 | 99.3 % | **85.7 %** | 99.2 % | 98.4 % | 99.2 % | 99.2 % | 100.0 % | 17.5 % | 0.8 % |
| hibrido/holdout2 | 150 | 100.0 % | **96.0 %** | 100.0 % | 99.2 % | 100.0 % | 100.0 % | 100.0 % | 17.5 % | 0.0 % |
| reglas/holdout2 | 150 | 100.0 % | **94.4 %** | 100.0 % | 100.0 % | 99.2 % | 97.6 % | 100.0 % | 23.0 % | 0.0 % |
| llm/test | 300 | 100.0 % | **98.0 %** | 100.0 % | 99.6 % | 99.6 % | 98.8 % | 100.0 % | 8.5 % | 0.4 % |
| hibrido/test | 300 | 100.0 % | **99.2 %** | 100.0 % | 99.6 % | 99.6 % | 100.0 % | 100.0 % | 8.5 % | 0.4 % |
| reglas/test | 300 | 100.0 % | **99.2 %** | 100.0 % | 99.2 % | 100.0 % | 100.0 % | 100.0 % | 8.9 % | 0.0 % |
| llm/compuesta | 150 | 100.0 % | **95.9 %** | 100.0 % | 99.2 % | 99.2 % | 100.0 % | 98.9 % | 16.5 % | 0.0 % |
| hibrido/compuesta | 150 | 100.0 % | **94.2 %** | 100.0 % | 98.4 % | 100.0 % | 97.5 % | 100.0 % | 19.8 % | 0.0 % |
| reglas/compuesta | 150 | 100.0 % | **90.1 %** | 100.0 % | 95.9 % | 100.0 % | 95.9 % | 100.0 % | 27.3 % | 0.8 % |

**lora-v2 (comparación, no exportado)** — 890 documentos, JSON válido 890/890, GPU por lotes 0.325 s/doc

| modo / conjunto | docs | detección | todos los campos clave | NIF emisor | nº | fecha | total | categoría | revisión | errores sin revisión |
|---|---|---|---|---|---|---|---|---|---|---|
| llm/eval_png | 60 | 100.0 % | **95.6 %** | 95.6 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 17.8 % | 0.0 % |
| hibrido/eval_png | 60 | 100.0 % | **97.8 %** | 100.0 % | 100.0 % | 100.0 % | 97.8 % | 100.0 % | 13.3 % | 0.0 % |
| reglas/eval_png | 60 | 100.0 % | **95.6 %** | 100.0 % | 97.8 % | 100.0 % | 97.8 % | 100.0 % | 15.6 % | 0.0 % |
| llm/eval_jpg | 80 | 100.0 % | **94.9 %** | 98.3 % | 98.3 % | 100.0 % | 100.0 % | 100.0 % | 20.3 % | 1.7 % |
| hibrido/eval_jpg | 80 | 100.0 % | **96.6 %** | 100.0 % | 98.3 % | 100.0 % | 100.0 % | 98.1 % | 17.0 % | 1.7 % |
| reglas/eval_jpg | 80 | 100.0 % | **91.5 %** | 100.0 % | 96.6 % | 98.3 % | 100.0 % | 98.1 % | 20.3 % | 1.7 % |
| llm/holdout | 150 | 100.0 % | **91.6 %** | 99.2 % | 99.2 % | 99.2 % | 100.0 % | 100.0 % | 25.2 % | 0.0 % |
| hibrido/holdout | 150 | 99.3 % | **96.6 %** | 99.2 % | 98.3 % | 97.5 % | 98.3 % | 100.0 % | 21.0 % | 0.8 % |
| reglas/holdout | 150 | 98.7 % | **91.6 %** | 98.3 % | 93.3 % | 96.6 % | 97.5 % | 100.0 % | 20.2 % | 1.7 % |
| llm/holdout2 | 150 | 100.0 % | **81.0 %** | 100.0 % | 99.2 % | 100.0 % | 100.0 % | 100.0 % | 23.8 % | 0.0 % |
| hibrido/holdout2 | 150 | 100.0 % | **95.2 %** | 100.0 % | 99.2 % | 100.0 % | 100.0 % | 100.0 % | 16.7 % | 0.0 % |
| reglas/holdout2 | 150 | 100.0 % | **94.4 %** | 100.0 % | 100.0 % | 99.2 % | 97.6 % | 100.0 % | 23.0 % | 0.0 % |
| llm/test | 300 | 100.0 % | **98.0 %** | 100.0 % | 99.2 % | 100.0 % | 98.8 % | 100.0 % | 8.1 % | 0.8 % |
| hibrido/test | 300 | 100.0 % | **99.6 %** | 100.0 % | 99.6 % | 100.0 % | 100.0 % | 100.0 % | 8.5 % | 0.4 % |
| reglas/test | 300 | 100.0 % | **99.2 %** | 100.0 % | 99.2 % | 100.0 % | 100.0 % | 100.0 % | 8.9 % | 0.0 % |
| llm/compuesta | 150 | 100.0 % | **100.0 %** | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 15.7 % | 0.0 % |
| hibrido/compuesta | 150 | 100.0 % | **95.0 %** | 100.0 % | 99.2 % | 100.0 % | 97.5 % | 100.0 % | 19.0 % | 0.0 % |
| reglas/compuesta | 150 | 100.0 % | **90.1 %** | 100.0 % | 95.9 % | 100.0 % | 95.9 % | 100.0 % | 27.3 % | 0.8 % |

## Notas de honestidad

- **Prueba a ciegas (holdout2).** Las maquetas `moderna` y `marketplace` se escribieron después de
  ajustar las reglas. Primera medición, sin tocar nada: **20,8 %** de facturas con todos los campos
  clave correctos y **26,8 % de errores sin enviar a revisión** (fechas tipo `03-feb-2026`, "Vendido
  por …", base no impresa). Guardado en `eval/holdout2-ciego-reglas-v1.json`. Tras arreglos genéricos
  (no específicos de esas maquetas) sube al valor de la tabla, pero esa cifra ya **no es ciega**.
  Conclusión: las reglas son frágiles ante formatos nuevos; por eso existe la cola de revisión y el
  modelo ajustado.
- **Familia combinatoria `compuesta`** (etiquetas, orden de bloques y separadores aleatorios): las
  reglas pasaron de 31 % a 86 % tras ampliar etiquetas; se usa para entrenar el LoRA v2, no como holdout.
- **OCR.** El conjunto PNG (semilla 21) se usó para ajustar correcciones de OCR (84 % → 96 %). El
  JPG de semilla 23 estuvo sin tocar hasta el 25/11 (78,0 % a ciegas); ese día se usó para ajustar
  (→ 91,5 %) y se creó otro JPG (semilla 29) **después**: 85,7 % a ciegas. Esa es la cifra de OCR
  sin modelo a citar.
- El riesgo que importa es *errores sin revisión*: un dato mal leído que nadie mira. Las validaciones
  (cuadre, NIF, cuota por tipo, importes deducidos) mantienen esa cifra baja incluso cuando la
  extracción falla.

## Modelo LoRA v1 (Qwen3-1.7B, 25 min de entrenamiento) — lectura

- Entrenado solo con las 8 maquetas de entrenamiento. Sobre maquetas que no vio:
  *holdout* 95,0 % (reglas 91,6 %) y familia *compuesta* 95,9 % (reglas 90,1 %) en modo `llm`.
- **Modo híbrido** (validadores eligen campo a campo) es el mejor en *holdout* (97,5 %) y en OCR PNG (97,8 %).
- Punto débil: recibos con IVA incluido donde la base **no está impresa** (maqueta *marketplace*): el
  modelo copia el total como base. Las validaciones lo detectan (cuota ≠ base × tipo) y lo mandan a
  revisión. Desde el 25/11 (09:00) hay una corrección genérica posterior al modelo: si la base es igual
  al total, el texto dice "IVA incluido" y (total − cuota) × tipo = cuota, la base se recalcula como
  total − cuota (queda anotado en la validación). *holdout2* en modo `llm`: 47,6 % → 85,7 %. Esa
  corrección se escribió **después** de ver esos errores: la cifra de *holdout2* ya no es ciega.
- **Modelo base sin ajustar (zero-shot)**: mucho peor (test 77 % en modo `llm`) y, en modo híbrido,
  provoca **15,7 % de errores sin revisión** en *test*: copia números reales del documento pero en el
  campo equivocado, y como el valor "existe" en el texto pasa el filtro. Conclusión práctica: el modo
  híbrido solo debe usarse con el modelo ajustado y evaluado; nunca con un modelo genérico.
- **Salvaguarda añadida tras esta medición:** en modo híbrido, si reglas y modelo no coinciden en
  número, fecha, NIF del emisor o total, el documento va a revisión (`discrepancia_modelo`). Con el
  modelo zero-shot los errores sin revisión en *test* bajan de 15,7 % a 0 %; con el LoRA se quedan
  en 0–0,8 % con la misma exactitud. (Se corrigió también un fallo: el híbrido ignoraba la
  confianza de las reglas en número y fecha.) Las tablas de arriba ya reflejan esta versión.

## LoRA v2 (25/11, 06:03–06:28) — no mejora en formatos nuevos; se mantiene v1

v2 = mismo modelo y presupuesto (25 min, 312 pasos, val_loss 0,0019), con ~1/3 de facturas de la
familia combinatoria `compuesta` y recibos con IVA incluido. Evaluado sobre los mismos 810 documentos
más 80 JPG nuevos (todos clave, modo `llm` / `hibrido`):

| conjunto | v1 llm | v2 llm | v1 híbrido | v2 híbrido | reglas |
|---|---|---|---|---|---|
| test (maquetas de entrenamiento) | 98,0 % | 98,0 % | 99,2 % | 99,6 % | 99,2 % |
| holdout (maquetas nunca vistas) | **95,0 %** | 91,6 % | 96,6 % | 96,6 % | 91,6 % |
| holdout2 (corrección IVA incl. aplicada) | **85,7 %** | 81,0 % | **96,0 %** | 95,2 % | 94,4 % |
| compuesta (v2 la vio en entrenamiento) | 95,9 % | 100,0 % | 94,2 % | 95,0 % | 90,1 % |
| JPG escaneado (semilla 23) — reglas aún sin ajustar | 93,2 % | 94,9 % | **94,9 %** | **94,9 %** | 78,0 % |
| mismo JPG, reglas ya ajustadas con él (no ciego) | 93,2 % | 94,9 % | 96,6 % | 96,6 % | 91,5 % |

Lectura: v2 aprende la familia con la que se entrenó (100 %), pero empeora en *holdout* (95,0 → 91,6 %,
casi todo cuota de IVA en la maqueta *email_texto*). Más datos de una familia no generaliza mejor a
formatos que nadie escribió. **El modelo que se exporta y se usa en la demo es v1**
(`runs/export-v1/facturalocal-q4_k_m.gguf`, 1,1 GB). v2 queda exportado en `runs/export-v2/` solo
para comparar.

**OCR de imágenes:** sobre el JPG de semilla 23, cuando aún no se había usado para ajustar nada,
el modo híbrido subía de 78,0 % (solo reglas) a **94,9 %**, con 1,7 % de errores sin revisión (1 de 59).
Es donde el modelo ajustado aporta más. Después se ajustaron las reglas con ese conjunto (91,5 %) y se
creó un JPG nuevo (semilla 29) para medir a ciegas: reglas 85,7 % (1,6 % errores sin revisión);
con el modelo v1 (bf16, GPU): solo modelo 90,5 %, **híbrido 93,6 % con 0 % errores sin revisión**.

**Modelo exportado (Ollama, Q4_K_M) frente al adaptador bf16.** El primer banco en CPU (4 hilos,
120 documentos) daba solo 32 % de coincidencia campo a campo con el bf16, a 2,2 s/doc.
`scripts/diag_ollama.py` (40 documentos de holdout/holdout2) aisló la causa: no era la cuantización
sino el `format` (gramática JSON) que se enviaba a Ollama: con gramática el modelo salta campos
(29 %); sin gramática coincide en **98,3 %** (3,5 s/doc en CPU, porque ahora sí escribe todos los
campos). Desde este cambio el cliente no envía `format` y fija `repeat_penalty 1`; la respuesta se
valida igual que antes. Resultado en `eval/diag-ollama.json`. Pendiente: repetir el banco completo
de 120 documentos con el cliente corregido (no se ha vuelto a ejecutar el modelo en esta sesión).

Errores restantes en *holdout2* (modo `llm`): casi todos son documentos **manipulados a propósito**
(el total no cuadra con las líneas); esos van a revisión por descuadre, que es lo correcto.

## Conjuntos "realistas" escritos a mano (25/11) — la cifra más honesta

Documentos escritos a mano imitando formatos reales habituales (empresas y NIF inventados), **sin
pasar antes por el extractor**: `scripts/make_realistas.py` (14 docs: luz, marketplace con tabla de
IVA, ticket de restaurante y de gasolinera, gestoría y alquiler con IRPF, mayorista con recargo,
SaaS extranjero con inversión del sujeto pasivo, aviso de adeudo bancario, confirmación de pedido,
factura en catalán, telefonía) y `scripts/make_realistas2.py` (12 docs, escrito **después** de
arreglar el primero: agua con importe no sujeto, hotel 10 % + 21 %, SaaS español, abogado con
suplidos, tienda online, taxi con IVA incluido, descuento, proforma, nómina, ferretería en catalán,
formación exenta, tabla con `|`).

| conjunto | primera medición (ciega) | errores sin revisión (ciega) | tras arreglos genéricos |
|---|---|---|---|
| realistas (14) | **50,0 %** | 8,3 % (1 doc) | 100 % |
| realistas2 (12, escrito tras arreglar el 1) | **60,0 %** | **0 %** | 100 % |
| realistas3 (10, escrito al final, tras todos los ajustes) | **50,0 %** | **0 %** | 100 % |

Lectura:
- Frente al 90–97 % de los conjuntos sintéticos, la primera medición sobre formatos nuevos y
  realistas fue **50–60 %**. Esa es la expectativa correcta para un cliente nuevo **antes** del
  piloto: aproximadamente la mitad de sus facturas pasarían sin tocar y el resto iría a revisión.
- Lo importante: en el segundo conjunto ciego **ningún error pasó sin revisión** (0 de 10 facturas);
  todo lo que se leyó mal se marcó para una persona. La detección factura / no-factura fue 100 %
  en ambos (incluye adeudo bancario, confirmación de pedido, proforma y nómina).
- Los arreglos fueron genéricos (tablas resumen sin columna total, nombre y CIF en la misma
  línea, fechas en inglés, "TICKET:", "RECIBO-FACTURA", "líquido a percibir", IVA incluido con
  tipo impreso, importes exentos/no sujetos, etc.) y no bajaron ningún conjunto sintético.
  Las cifras "tras arreglos" ya **no son ciegas**: sirven de prueba de regresión
  (`tests/test_realistic.py`).
- Categoría de gasto: el clasificador naive Bayes (entrenado con texto sintético) se equivoca con
  mucha seguridad ante vocabulario nuevo (p. ej. 0,99 "formación" para un viaje en VTC). En el
  tercer conjunto ciego acertó 2 de 8. Se añadió antes del clasificador la lectura del tipo de
  negocio en la primera línea ("TAXI …", "HOTEL …") y de las líneas de concepto ("Paquete
  nacional", "Cuota renting"…): los tres conjuntos pasan de 23/29 a 26/29 y los sintéticos al 100 %.
  La categoría sigue siendo una **sugerencia**; la corrección se recuerda por proveedor.
- Tercer conjunto (escrito al final): 50 % a ciegas, **0 errores sin revisión**, detección 100 %
  (rechaza albarán y recibo de la Seguridad Social). Fallos: tabla "TIPO BASE CUOTA" de
  supermercado con letras de tipo, "seguro incluido en cuota (exento)" confundido con un total con
  IVA incluido, varios "Base X %: … IVA X %: …" en una sola línea y fecha `2026.10.07`. Arreglados
  de forma genérica después de medir.

- Cuarto conjunto (25/11, ~13:55, escrito después de todo el ajuste; `scripts/make_realistas4.py`):
  **75 %** a ciegas (6 de 8 facturas con todos los campos clave), detección 100 % (rechaza un
  recordatorio de pago y una carta de pago municipal), **0 errores sin revisión**, categoría 3/7.
  Fallos: ticket de parking con "IMPORTE 3,20 EUR (IVA 21 % incluido: 0,56)" (la cuota se tomó como
  total; fue a revisión), "Factura simplificada T-…" sin "Nº", fecha OCR `2O/11/2O26` (a revisión),
  y dos errores no clave: nombre del emisor en cabecera a dos columnas (se tomaba la columna del
  cliente) y "Badalona" clasificada como publicidad porque la regla de "lona" no exigía palabra
  completa. Arreglados de forma genérica: 100 % en el conjunto 4, categoría 6/7, y **ningún cambio**
  en test / holdout / holdout2 / JPG / PNG / PDF / compuesta ni en los conjuntos 1–3.

- Quinto conjunto (25/11, ~14:00; `scripts/make_realistas5.py`): **75 %** a ciegas, detección 100 %
  (rechaza una "cotización" y un extracto de tarjeta), **0 errores sin revisión**, categoría 5/8.
  Fallos: importes en formato inglés `1,240.00` (se leía 240,00; fue a revisión por `cuota_por_tipo`),
  "Ticket 0003-118204" sin dos puntos (a revisión), y dos nombres de emisor no clave ("N.I.F." en la
  misma línea que el nombre; "Traductor-intèrpret jurat · NIF" tomado como nombre). Arreglados de forma
  genérica: 100 % y categoría 8/8 en el conjunto 5; el resto de conjuntos sin cambios
  (`scripts/regresion.py`).

**Formatos realistas escaneados** (`scripts/make_realistas_jpg.py`): los 56 documentos de los cinco
conjuntos impresos y "escaneados" en JPEG (giro, desenfoque, motas, calidad 60–85) y leídos con el OCR del
producto. A ciegas: 69,6 % con todos los campos clave, detección 100 %, revisión 41 %, **4,3 % de errores
sin revisión** (2 de 46): dos números de factura mal leídos por el OCR (`T001` → `TOO1`, y un código
mixto `ES6KQ1AB2026` → `ESGKO1AB2026`). Arreglo genérico: O→0 solo cuando el segmento queda como prefijo
de letras + dígitos, y en documentos escaneados un código mixto (letras y dígitos alternados con
caracteres confundibles) va a revisión. Resultado: **0 % errores sin revisión**, 71,7 % todos los campos;
el conjunto sintético *compuesta* también mejora (86,4 → 87,2 %, errores sin revisión 0,8 → 0 %).
Después, arreglos genéricos de OCR medidos con ese conjunto (ya no ciego): líneas en blanco que el OCR mete
entre la cabecera de una tabla y sus valores, "Nº" leído como "N0", "%IVA" leído como "*IVA", importes
ingleses con ":" (`1,500:40`), "Número de la factura'". Resultado: **82,6 %** todos los campos, 0 % errores
sin revisión, y el *holdout* sintético sube de 90,9 a 91,8 %; ningún otro conjunto empeora.
Conjuntos 6 y 7 escaneados igual (`--conjuntos realistas6,realistas7 --nombre realistas_jpg2 --semilla 43`,
20 documentos; sus formatos ya se habían corregido en texto digital, solo el OCR era nuevo): 81,3 %,
detección 95 %, 0 % errores sin revisión. Tras arreglos de OCR genéricos (puntos espurios en "adjuntamos .la
factura", fila TOTALES sin alineación pero que cuadra, "AR.E."/"R.B." por "%R.E."/"R.E.", nombre + S.L. + NIF
con un solo espacio): 93,8 %, detección 100 %, y los nombres de emisor del primer conjunto escaneado suben
de 73,9 a 80,4 %.
Conjuntos 8–10 escaneados (`--nombre realistas_jpg3 --semilla 47`, 30 documentos): 66,7 %, detección 96,7 %,
**2 errores sin revisión de 24**, los dos en el número de factura leído por el OCR (`FEP-26-0.77` con un punto
espurio; "Factura #2026-0412" leído como "1$2026-0412" → número "1"). Arreglo: en documentos escaneados, un
número de 1–2 caracteres o con un punto entre dígitos mezclado con guiones/barras va a revisión. Resultado:
0 % errores sin revisión en este conjunto y también en el JPG ciego (1,6 → 0 %), a cambio de un documento más
en revisión en ese conjunto; el resto de tasas de revisión no cambia.
Después, arreglos de OCR genéricos sobre ese conjunto (ya no ciego): "nº" leído como `n”`/`n"`, "IE" del IVA
irlandés leído como "1E", y "IVA 21%:-10,89" (un espacio leído como signo menos; el IVA nunca es negativo si
base y total son positivos). Escaneados 8–10: 66,7 → 87,5 %; de paso, JPG de ajuste 91,5 → 93,2 % y
escaneados 1–5 82,6 → 84,8 %; nada empeora.
**Lotes realistas** (`scripts/eval_lotes_realistas.py`): lotes aleatorios de 3–6 facturas realistas en un solo
documento (la factura de dos páginas "Suma y sigue" partida en sus dos páginas, hojas en blanco al azar, y en la
mitad de los lotes una segunda factura del mismo proveedor justo detrás). Digitales: 200 lotes, 996 facturas,
**100 %** partidos exactamente. Escaneados: 100 lotes, 98 % → dos lotes juntaron dos facturas del mismo
proveedor cuando el OCR no leyó el primer número. Regla nueva: una página con su propio total abre factura nueva
si la actual ya tiene total, salvo marcas de continuación ("suma y sigue", "suma anterior", "continuación",
"página 2/3"). Resultado: **100 %** también escaneados.
**Facturae y UBL** (`scripts/eval_facturae.py`): las 820 facturas sintéticas (sin las manipuladas) escritas como
Facturae 3.2.2, y 807 como UBL 2.1 (Invoice/CreditNote; sin las de recargo de equivalencia, que UBL no recoge),
leídas de vuelta: **100 %** en todos los campos clave, nombres y NIF, 0 % a revisión. Ojo: es
una prueba de ida y vuelta con XML generado por nuestro propio código; los archivos de otros programas pueden
usar elementos que aún no se leen (descuentos o recargos generales, otras monedas). Probar con Facturae reales
del cliente en el piloto.

**E-facturas al estilo de otros programas** (`scripts/make_efacturas_terceros.py`, 25/11 ~19:30): 14 archivos escritos a
mano (15 facturas) imitando lo que generan otros programas, no nuestros constructores: Facturae 3.2.1 firmada (.xsig con
ds:Signature/XAdES) de una autónoma con IRPF, espacio de nombres antiguo 3.2 con NIF "ESB…", BOM y saltos CRLF,
descuento general, recargo de equivalencia a dos tipos, exenta, lote de dos facturas, rectificativa en negativo, factura
nuestra a un ayuntamiento con centros DIR3; UBL Peppol BIS 3 con GLN, descuento a nivel de documento, anticipo
(PrepaidAmount), redondeo, filas S + E, inversión del sujeto pasivo de un proveedor francés, TaxTotal duplicado y
retención IRPF (UBL 2.3). Escritos sin pasarlos antes por el lector. A ciegas: **93,3 %** con todos los campos clave,
0 errores silenciosos, 1 a revisión (un GLN leído como NIF), categoría 46,7 % (el clasificador se fiaba de la plantilla
canónica). Arreglos genéricos: en UBL el GLN / código de parte ya no se toma como NIF si hay CompanyID; la categoría
de una e-factura se decide con emisor + líneas, no con el texto de plantilla; "lloguer", "missatgeria", mayoristas
primero. Resultado: **100 %** campos clave, categoría 73,3 % (el resto, discutible: papel para una imprenta), 0 a
revisión; nada empeora (`regresion.py`, que ahora incluye este conjunto). Siguen sin ser archivos reales de terceros.

**CII, Factur-X y ZUGFeRD** (25/11 ~20:30): lector UN/CEFACT CII (Factur-X, ZUGFeRD 2.x y 1.0, XRechnung) y PDF con la
factura electrónica adjunta (se lee el XML; el total del XML debe verse en el PDF, si no → revisión
`pdf_xml_distintos`). Ida y vuelta con nuestros constructores: CII 693/693 y PDF Factur-X 140/140 exactas, 0 a
revisión. Siete archivos más al estilo de otros programas (Factur-X EN 16931 francés con descuento y autoliquidación,
ZUGFeRD 2.1 alemán con anticipo y formato 2.380,00, Factur-X MINIMUM sin líneas ni filas de IVA, ZUGFeRD 1.0, abono
XRechnung 381, SaaS irlandés con €1,234.20, y un PDF retocado cuyo total visible no es el del XML), escritos por mí
*después* del lector (prueba más débil que las ciegas): 22/22 facturas con todos los campos clave en el conjunto de
terceros, 0 errores silenciosos, el PDF retocado a revisión como debe. Categoría 68,2 %: el clasificador bayesiano se
confía demasiado con textos que no se parecen a los sintéticos (punto débil conocido; la memoria de proveedor lo
corrige tras la primera corrección).
Lectura honesta: la cifra a ciegas para fotos de formatos nuevos es ~70 %; el resto va a revisión. El modelo
ajustado (modo híbrido) es lo que más ayuda aquí.

- Sexto conjunto (25/11, ~14:10; `scripts/make_realistas6.py`), el más duro: libros al 4 % + papelería
  al 21 % con IVA incluido, proveedor francés con inversión del sujeto pasivo, descuento global, transportista
  con IRPF 1 %, factura a un particular, importes sin decimales con el total en letras, alquiler de
  maquinaria con **fianza**, y tres negativos difíciles (recibo de comunidad, justificante de transferencia,
  correo que "adjunta la factura"). A ciegas: **57 %** todos los campos, **detección 70 %** (los tres
  negativos se tomaron por facturas, aunque los tres fueron a revisión), **1 error sin revisión de 7**
  (la fianza se sumó a la base). Arreglos genéricos: documentos *sobre* una factura (justificantes,
  correos de envío, recibos de comunidad) → no factura; fianza fuera de la base como los suplidos;
  "Total HT / Base imponible" es base, no total; IVA intracomunitario con etiqueta "TVA"; nombre de empresa
  con "Carrer" en el nombre; tabla "Base imposable / IVA" con el tipo en cada fila. Resultado: 100 %,
  detección 100 %, 0 errores sin revisión; ningún otro conjunto empeora.

- Séptimo conjunto (25/11, ~14:15; `scripts/make_realistas7.py`), trampas de estructura: NIF del emisor solo
  en el pie legal, bloque del cliente antes que el del proveedor ("Sr./Sra.: …"), varios "Nº" (cliente,
  pedido, albarán), vencimiento antes de la fecha, devolución en negativo, tres tipos con recargo, gas en
  catalán, ticket de cadena, fila "TOTALES", y un "RECIBÍ" como negativo. A ciegas: **77,8 %**, detección
  100 %, **1 error sin revisión de 9**: con el bloque del cliente primero, emisor y receptor se
  intercambiaron y un gasto se leyó como **ingreso**. Categoría 3/9. Arreglos genéricos: saludos de
  bloque de dirección ("Sr./Sra.", "Att.", "A/A") cuentan como etiqueta de cliente; fila "TOTALES" leída por
  columnas solo si base + IVA = total; palabras de oficio (mantenimiento, ascensor, envases, distribucions,
  maquetación, folleto…). Resultado: 100 %, categoría 9/9, 0 errores sin revisión; nada empeora.

- Octavo conjunto (25/11, ~14:30; `scripts/make_realistas8.py`), trampas de error silencioso: importes que
  parecen "el total" y no lo son (anticipo descontado, saldo anterior, segunda moneda, propina, pago a cuenta),
  ecotasa dentro de la base, totales por línea, total impreso arriba; negativos: ticket regalo y certificado de
  retenciones. A ciegas: **50 %**, detección 70 %, **1 error sin revisión de 8**: una factura real con
  "Pendiente de pago" se descartó como *no factura* (un gasto perdido); los tres "¿qué total?" fueron a
  revisión. Arreglos genéricos: "pendiente de pago" deja de ser señal negativa (los recordatorios se detectan
  por "recordatorio de pago"); si el total elegido está en una línea de pago (a pagar, cobrado, saldo, anticipo,
  propina…) y otro candidato a total coincide exactamente con base + IVA, se toma ese; "Importe de esta
  factura" como total; ticket regalo y certificado de retenciones como negativos. Resultado: 100 %, detección
  100 %. La detección de facturas manipuladas (total que no cuadra) **no cambia** en ningún conjunto
  (`scripts/regresion.py` la vigila desde ahora).

- Noveno conjunto (25/11, ~14:35; `scripts/make_realistas9.py`): factura íntegramente en catalán, psicóloga
  exenta de IVA con IRPF, "ABONO", peaje, gasóleo con precio por litro de 3 decimales (1,559), precios
  unitarios de 3 decimales, taxi, descuentos por línea; negativos: parte de trabajo y nota de gastos. A ciegas:
  **87,5 %**, detección 100 %, **0 errores sin revisión** (el mejor resultado a ciegas). Único fallo: en la
  factura exenta con IRPF la base se tomó como el total (255 en vez de 300); arreglado (base = total + IRPF).

- Décimo conjunto (25/11, ~14:40; `scripts/make_realistas10.py`), mezcla de gestoría: facturas **emitidas** por
  el cliente con sus propias herramientas (programa en la nube, venta intracomunitaria exenta, hoja de cálculo,
  ticket de su tienda) y gastos nuevos (abogado con provisión de fondos, plataforma de anuncios irlandesa con
  inversión del sujeto pasivo, formación con IVA, resumen antes del detalle); negativos: contrato de alquiler y
  boletín sobre VeriFactu. A ciegas: **75 %**, detección 90 %, ingreso/gasto 100 %, **0 errores sin
  revisión**. Arreglos: "Factura #…", "Emitida:", "Base 30,00  Cuota IVA 6,30" en una línea, boletines como no
  factura, sufijos de empresa extranjeros (Ltd, GmbH, SARL…). Resultado: 100 %.

- Undécimo conjunto (25/11, ~14:55; `scripts/make_realistas11.py`): comisiones bancarias exentas, ITV con tasa
  DGT, mensajería con recargo de combustible, hotel con impuesto turístico, crédito por cambio de plan, miles con
  espacio ("1 250,00"), rectificativa por sustitución, fecha "20 nov. 2026"; negativos: liquidación de préstamo y
  aviso de cargo de tarjeta. A ciegas: **87,5 %**, detección 90 %, **0 errores sin revisión**. Fallo real:
  "Recargo combustible 6 %" tomado como recargo de equivalencia (arreglado: los recargos de combustible, urgencia,
  financieros… no son RE). **Corrección de la verdad, no del programa:** el impuesto turístico "no subjecte" lo
  había anotado fuera de la base (160), contra el criterio ya fijado en el conjunto 2 (lo no sujeto va como fila
  al 0 % dentro de la base: 162); el programa seguía el criterio. Con eso y la liquidación de préstamo como no
  factura: 100 %.

- Duodécimo conjunto (25/11, ~21:00; `scripts/make_realistas12.py`): recibos con cargos que no son IVA — luz con
  impuesto eléctrico y bono social y el total en un recuadro al principio, agua con cànon (al 10 %) y tasas
  municipales fuera de la base, recibo de prima de seguro (exento: base = total), teléfono con descuento,
  marketplace con precios IVA incluido, gasolinera con descuento de club, peaje y parking municipal; negativos:
  recibo de cuota de autónomos (TGSS) y aviso de renovación de póliza. A ciegas: **75 %**, detección 90 %, **0
  errores sin revisión** (el recibo de la TGSS pasó como factura, pero a revisión). Arreglos genéricos: tasas de
  ayuntamiento / DGT fuera de la base como los suplidos; recargo del Consorcio y CLEA no son RE; "IVA incluido
  (21 %) 1,95" en un ticket es la cuota; "Tiquet-factura simplificada T-…"; la liquidación de cotizaciones no es
  factura; "aparcament/pàrquing". Resultado 100 %, detección 100 %; nada empeora.

- Conjuntos 11–12 escaneados (25/11 ~21:30; `make_realistas_jpg.py --conjuntos realistas11,realistas12 --nombre
  realistas_jpg4 --semilla 45`, 20 docs). A ciegas: **75 %**, detección 95 %, **1 error sin revisión de 16** (número
  "TIF/2026/0311" leído "T1F/2026/0311"). Arreglos: un dígito con forma de letra entre letras en un número escaneado →
  revisión (como O/0 ya lo era); comillas sueltas del OCR en la etiqueta del número ('FACTURA “N*', "Número de'
  factura"); "LIQUIDACIÓN DE -PRÉSTAMO" sigue siendo liquidación. Resultado: 87,5 %, detección 100 %, 0 sin
  revisión; la tasa de revisión de los demás conjuntos escaneados no cambia.

- Decimotercer conjunto (25/11, ~21:50; `scripts/make_realistas13.py`): una autónoma (traductora y maquetadora, con
  DNI) y las facturas que **emite** con apps de facturación: IRPF 15 % y 7 %, descuento por línea, inversión del sujeto
  pasivo UE bilingüe, servicio a un cliente del Reino Unido no sujeto, cliente particular, rectificativa parcial con
  IRPF; un gasto (coworking); negativos hechos con la misma app: presupuesto, proforma y recibo de pago de una factura.
  A ciegas: **100 %** con todos los campos clave, detección 100 %, dirección 100 %, 0 sin revisión (el mejor
  resultado; no indica tendencia: el conjunto es menos raro que el 6 o el 8). Fallos de campos no clave: el nombre del
  emisor tomaba el lema ("Traducción y diseño editorial") en vez del nombre; NIF-IVA "GB…" no reconocido; coworking sin
  categoría. Arreglados de forma genérica; nada empeora.

- Conjunto 13 escaneado (25/11 ~22:30; `realistas_jpg5`, 10 docs, semilla 47). A ciegas: **71,4 %**, detección 100 %,
  0 sin revisión. Un "=" del OCR en lugar del signo menos ("IVA 21% =42,00") → arreglado (solo pegado al último importe
  de la línea); el otro fallo es el OCR leyendo 900.00 como 300.00 en la base: va a revisión porque no cuadra, y así
  debe ser. Resultado 85,7 %, 0 sin revisión; nada empeora.

Conclusión para vender: en trece pruebas a ciegas, un formato nuevo da **50–100 %** perfecto a la primera (mediana 75 %)
(depende de lo raros que sean los formatos: 75, 75, 57, 78, 50, 88, 75, 88, 75 y 100 % en las diez últimas; no hay una
tendencia clara, cada formato nuevo trae fallos nuevos). Lo normal es que lo que falla vaya a revisión (0 errores sin revisión en nueve de los trece conjuntos),
pero no siempre: en tres conjuntos pasó 1 factura con un error (una fianza en la base; emisor y receptor
cambiados; una factura descartada como "no factura"). Por eso el piloto con
auditoría por muestreo no es opcional, y cada formato nuevo que aparece se corrige de forma genérica. El piloto con facturas del cliente no es opcional. Por eso existe
`facturalocal piloto` (informe de revisión + auditoría por muestreo con intervalo de confianza).

## QR VeriFactu / TicketBAI (25/11)

`scripts/eval_qr.py`: 60 facturas sintéticas (maquetas de entrenamiento, semilla 31) escaneadas como
JPEG con un QR VeriFactu en una esquina, como llevarán las facturas desde 2026. El QR se leyó en 60/60
(zbar). Mismo texto OCR, sin y con el QR:

| | todos los campos clave | revisión | errores sin revisión |
|---|---|---|---|
| reglas, sin leer el QR | 90,0 % | 21,7 % | 0 % |
| reglas + QR (cruce y relleno) | **100 %** | 11,7 % | 0 % |

El QR lleva NIF del emisor, número, fecha e importe total: si coincide con lo leído, esos campos
quedan confirmados; si falta alguno, se completa; si no coincide, la factura va a revisión
(`qr_fiscal`). Base y cuota no van en el QR: siguen dependiendo de la lectura y del cuadre.
Las facturas reales anteriores a VeriFactu no llevan QR; ahí no cambia nada.


Estimación, confírmalo con tu gestor.

- **Fotos de móvil** (25–26/11; `scripts/make_fotos_movil.py`): la página sobre una mesa más oscura, vista en
  ángulo (perspectiva), con luz desigual (degradado + sombra suave de la mano o el móvil), algo de desenfoque y ruido,
  JPEG; una foto por página. Los escaneos simulados anteriores eran una hoja blanca girada; esto es más duro.
  Conjuntos 1–5 fotografiados (56 docs, semilla 51) con el producto de entonces: **54,3 %**, sin revisión 2,2 %.
  Conjuntos 6–13 fotografiados (80 docs) y puntuados **a ciegas** antes de tocar nada: **69,8 %**, detección 93,8 %,
  **1,6 % sin revisión** (commit 8042e9e).
  Arreglo (`facturalocal/foto.py`, solo Pillow): si tres de los cuatro bordes de la imagen son claramente más
  oscuros que el centro (una mesa; un escaneo tiene el borde blanco), se recorta la página, se divide por una
  estimación suave de la luz sobre el papel (filtro de máximo + desenfoque) y se endereza el texto (perfil de filas,
  ±5°, solo si el giro ≥ 0,5°). La puerta no se abre en ninguna de las 358 imágenes escaneadas de evaluación ni en
  las muestras (el texto de los escaneos no cambia), y se abre en las 136 fotos. Ajustado solo con las fotos 1–5:
  54,3 → **78,3 %**, detección 98,2 %, sin revisión 2,2 % (1 factura de alquiler cuya línea de IVA tesseract se
  salta en la imagen limpia; se descarta como "no factura"). **Confirmación con las fotos 6–13 (no usadas para
  ajustar): 69,8 → 88,9 %, detección 93,8 → 98,8 %, sin revisión 1,6 → 0 %.** Probado y descartado: blanquear la
  mesa fuera de la máscara de la página (78 → 50 %) y pasar el papel a blanco puro (78 → 76 %).
  Coste: ≈0,3 s más por foto (≈0,76 s por foto en total en este PC, con QR). Ambos conjuntos de fotos entran en
  `scripts/regresion.py`.

## 26/11 — segunda lectura OCR, reparaciones OCR y pruebas a ciegas finales

Ver README («Exactitud medida y nota honesta») y DECISIONS.md. Resumen (modo reglas salvo que se diga):

| conjunto | ciego | antes | después | err. sin revisión |
|---|---|---|---|---|
| fotos móvil sets 1–5 / 6–13 | no | 78,3 / 88,9 % | 95,7 / 98,4 % | 2,2 → 0 / 0 % |
| escaneados realistas 1–5 | no | 84,8 % | 97,8 % | 0 % |
| fotos de tickets (ajuste, 46) | no | 5 % | 67,5 % | 5 → 0 % |
| sets 14–16 digital / escaneo / foto / tickets (144) | **sí** (e0c6ee2) | 50–86 / 45,5 / 36,4 / 0 % | igual / 63,6 / 50,0 / 37,5–40 % | 3 → 3 docs |
| set 17 digital / escaneo / foto / tickets (40) | **sí** (e4fb335) | 50 / 30 / 20 / 0 % | 50 / 40 / 50 / 0 % | 0 → 0 |
| set 17, modo híbrido (modelo v1 en CPU) | **sí** | — | 70 / 40 / 50 / 0 % | 0 |
| Ollama Q4 vs bf16 (120 docs) | — | 32,3 % coincidencia | 99,3 % | híbrido 95,8 % todos los campos, 0 % sin revisión |

Coste: +1,5–4 s por imagen (segunda lectura en CPU). Resultados: `eval/ciego-resultados*.json`, `eval/ciego2-resultados*.json`.


## 27/11 — set 19 a ciegas, LoRA v3 y tickets

**Set 19** (`eval/ciego4`, 60 documentos: 16 digitales, 16 escaneados, 16 fotos de móvil y 12 fotos de tickets; un taller
de cerámica de Manises; castellano, valenciano, catalán balear, alemán/inglés). Lo escribió un agente que no vio el
código del extractor; se guardó en git (8039e22, 87209bd) **antes** de puntuarlo, y se puntuó una sola vez, sin
arreglos después (0d0218b):

| producto | digital | escaneado | foto móvil | foto ticket | bien y automático / revisión / **error sin revisión** |
|---|---|---|---|---|---|
| antes (a547807, reglas, 1 OCR) | 57,1 % | 42,9 % | 28,6 % | 0,0 % | 17 / 42 / 1 |
| ahora, reglas | 57,1 % | 57,1 % | 50,0 % | 16,7 % | 21 / 37 / 2 |
| ahora, híbrido (modelo v1, CPU) | **78,6 %** | **71,4 %** | **64,3 %** | 25,0 % | **24 / 35 / 1** |

(% = todos los campos clave correctos, sobre las facturas.) Los 2 errores sin revisión en modo reglas, y el único que
queda con el modelo, son **fotos de tickets**. Lectura: igual que en los sets 17 y 18, los arreglos de reglas solo se
trasladan en parte a formatos nuevos; el modelo ajustado sube 15–20 puntos en digital, escaneo y foto.

**Tickets: probado y descartado (sin mirar el set 19).** En el conjunto de ajuste de tickets se vio que, cuando el
ticket ocupa poco de la foto, el recorte de página no se activaba (el centro de la imagen era sobre todo mesa) y el
texto quedaba de pocos píxeles. Se probó (a) detectar el papel pequeño y recortarlo y (b) además ampliarlo ×3 antes
del OCR. Medido con las dos lecturas OCR, todos los campos: (a+b) ajuste 67,5 → 40,0 %, tickets_foto 40,0 → 40,0 %
con 1 error sin revisión nuevo; (a) solo ajuste 67,5 → 57,5 %, tickets_foto 40,0 → 42,5 %. Sale peor porque las
reparaciones de OCR de tickets están afinadas a la salida actual: se dejó el código como estaba.

**LoRA v3** (Qwen3-1.7B + LoRA r16, 27/11 01:08–01:39, una época de 344 pasos en 31 min, val_loss 0,0133).
Datos: `scripts/build_sft_v3.py` = 4000 documentos del generador variado + 1500 del generador antiguo, el 60 % pasado
por imagen (escaneo, foto de página o foto de ticket) y OCR real (tesseract o RapidOCR); 400 de validación. Solo datos
sintéticos: ningún documento de evaluación (comprobado: ninguno de los 57 números de factura de los sets ciegos 14–19
aparece en el entrenamiento). Exportado a Ollama Q4_K_M (`runs/export-v3/`, 1,1 GB) como `facturalocal-v3`.

| medida (modelo en CPU, 4 hilos) | v1 | v3 |
|---|---|---|
| coincidencia Ollama Q4 con su propio bf16 (120 docs, 6 campos) | 99,3 % | 98,5 % |
| banco 120 docs, híbrido: todos los campos / sin revisión / a revisión | 95,8 % / 0 % / 24,0 % | 95,8 % / 0 % / **16,7 %** |
| banco 120 docs, solo modelo (`llm`): todos los campos / sin revisión | 90,6 % / 0 % | 81,3 % / 1,0 % |
| tiempo por documento (p50) | 4,6 s | 4,4 s |
| **set 19 a ciegas, híbrido**: digital / escaneo / foto / ticket | 78,6 / 71,4 / 64,3 / 25,0 % | **85,7 / 78,6 / 78,6** / 25,0 % |
| set 19: bien y automático / revisión / error sin revisión | 24 / 35 / 1 | **26 / 33 / 1** |

Para no decidir con un solo conjunto, v1 y v3 se compararon también en los sets 17 y 18 (ninguno de los dos modelos los
vio; mismas reglas, modo híbrido, CPU):

| conjunto (híbrido) | v1: dig / esc / foto / ticket — auto / rev / mudo | v3: dig / esc / foto / ticket — auto / rev / mudo |
|---|---|---|
| set 17 (40) | 90 / 80 / 80 / 0 % — 26 / 14 / 0 | 100 / 70 / 80 / 0 % — 28 / 11 / **1** |
| set 18 (52) | 91,7 / 75 / 75 / 30 % — 24 / 28 / 0 | 83,3 / 75 / 83,3 / 30 % — 23 / 29 / 0 |
| set 19 (60, ciego) | 78,6 / 71,4 / 64,3 / 25 % — 24 / 35 / 1 | 85,7 / 78,6 / 78,6 / 25 % — 26 / 33 / 1 |
| **total 152** | **74 automáticos, 1 error sin revisión** | **77 automáticos, 2 errores sin revisión** |

**Decisión: se mantiene v1 como modelo por defecto** (`facturalocal`). v3 gana en el set 19 y manda menos documentos a
revisión en el banco, pero pierde en el set 18, empeora el modo solo-modelo (90,6 → 81,3 %) y tuvo un error sin revisión
más (una foto del set 17; al repetir esa foto con v3 no se reprodujo: la decodificación en CPU no es del todo
determinista). La regla de DECISIONS D3 es no publicar un modelo si suben los errores sin revisión. v3 queda registrado
como `facturalocal-v3` en la instancia Ollama del repo para pruebas (`FACTURALOCAL_MODELO=facturalocal-v3`).
Resultados: `eval/ciego4-resultados*.json`, `eval/ollama-cpu-holdout2+holdout+eval_jpg-v3.json`, `eval/preds-lora-v3.jsonl`,
`eval/comparacion-v1-v3.json`.

## 27/11 (tarde) — Niveles por ordenador: modelos generales como lector único o como segundo lector (DECISIONS D7)

Modelos: FacturaLocal v1 y v3 (1,7B ajustados, Ollama del repo) y qwen3 1.7b / 4b / 8b / 14b generales (Ollama
compartido), sin pensar (`think: false`); los generales con salida limitada por esquema JSON (`format`) y las dos
lecturas OCR. 374 documentos: banco sintético 120 (holdout, holdout2, eval_jpg; 40 de cada), sets 17–19 (152; el 19
sin ningún arreglo desde su medición a ciegas, los 17–18 con arreglos de reglas; ningún modelo vio ninguno) y conjuntos
de ajuste (fotos_movil 46, tickets_foto_ajuste 46). Las respuestas se calcularon una vez por modelo
(`scripts/exp_lectores.py llamar`, GPU bajo el candado) y todas las políticas se puntúan con las mismas respuestas
(`puntuar`): `eval/lectores-resultados.json`, respuestas en `eval/lectores/`.

Políticas de segundo lector: **veto estricto** (cualquier dato clave distinto → revisión), **veto creíble** (solo vetan
los valores que el segundo lector sostiene por sí solo: sus importes cuadran, NIF con dígito de control válido, número
presente en el texto; factura sí/no siempre cuenta) y **rescate** (además, si coinciden, puede quitar dudas «blandas»).
La política creíble se eligió mirando solo el banco y los conjuntos de ajuste (allí los 35 vetos estrictos de qwen3:4b
caían todos sobre documentos que el híbrido tenía bien: base mal leída por el modelo general, emisor y cliente
cambiados), no los sets 17–19.

**Tabla por nivel** (sets 17–19 = 152 docs; «sin revisión» = errores que pasarían sin que nadie mire; tiempos por
documento del modelo, p50, GPU RTX 5060 Ti / CPU 4 hilos con `num_gpu: 0`; memoria = lo que ocupa el modelo cargado):

| nivel / configuración | todos los campos dig / esc / foto / ticket (17–19) | auto bien 17–19 | revisión 17–19 | **sin revisión** 17–19 · banco · ajuste | s/doc GPU | s/doc CPU | memoria |
|---|---|---|---|---|---|---|---|
| (a) solo reglas | 72,2 / 69,4 / 63,9 / 19,2 % | 73/152 | 51 % | **2 · 1 · 0** | — | ≈0,2 | — |
| (b) híbrido v1 (hoy) | 86,1 / 75,0 / 72,2 / 23,1 % | 71/152 | 53 % | **1 · 0 · 0** | 0,74 | 4,3 | 1,5 GB |
| (b+) v1 + v3, veto creíble | igual | 67/152 | 56 % | **0 · 0 · 0** | 1,4 | ≈8,6 (v3 ≈ v1, no medido aparte) | 3,0 GB |
| (c) v1 + qwen3:1.7b, veto creíble | igual | 65/152 | 57 % | **0 · 0 · 0** | 1,3 | 8,6 | 3,4 GB |
| **(c) v1 + qwen3:4b, veto creíble** | igual | **70/152** | 54 % | **0 · 0 · 0** | 2,1 | 14,3 | 4,9 GB |
| (d) v1 + qwen3:8b, veto creíble | igual | 68/152 | 55 % | **1 · 0 · 0** | 2,9 | 21,7 | 7,1 GB |
| (d) v1 + qwen3:14b, veto creíble | igual | 71/152 | 53 % | **1 · 0 · 0** | 4,7 | 37,7 | 11,0 GB |
| v1 + qwen3:4b, veto estricto | igual | 57/152 | 62 % | 0 · 0 · 0 | | | |
| v1 + qwen3:4b, rescate | igual | 68/152 | 54 % | 2 · 1 · 0 | | | |
| v1 + v3, rescate | igual | 63/152 | 57 % | 3 · 1 · 0 | | | |
| qwen3:1.7b solo | 61,1 / 47,2 / 44,4 / 0,0 % | 44/152 | 69 % | 3 · 5 · 10 | 0,59 | 4,3 | 1,9 GB |
| qwen3:4b solo | 75,0 / 66,7 / 72,2 / 11,5 % | 64/152 | 57 % | 2 · 4 · 7 | 1,35 | 9,9 | 3,3 GB |
| qwen3:8b solo | 69,4 / 66,7 / 69,4 / 11,5 % | 57/152 | 59 % | 5 · 4 · 11 | 2,14 | 17,3 | 5,6 GB |
| qwen3:14b solo | **88,9 / 80,6 / 80,6 / 38,5 %** | 70/152 | 52 % | 3 · 0 · 7 | 3,92 | 33,4 | 9,5 GB |

Lectura:
- Un segundo lector **no sube el porcentaje de campos bien** (los valores siguen siendo los del híbrido): decide qué se
  acepta sin mirar. Con qwen3:4b o v3 (veto creíble) el único error sin revisión del híbrido v1 en los 374 documentos
  (una foto de ticket del set 19) va a revisión, a cambio de 1–4 documentos más en revisión de 152. Es **un solo
  error**: la mejora de seguridad es real pero la evidencia es pequeña.
- Más grande no es más seguro: qwen3:8b y 14b *coinciden* con el valor erróneo de ese ticket (no lo vetan) y son 2–4
  veces más lentos. Por eso no hay un nivel «potente» distinto: un ordenador grande usa «Oficina».
- Como lector único, los modelos generales cometen muchos errores sin revisión (7–11 en los tickets de ajuste); qwen3:14b
  lee mejor los formatos nuevos y los tickets (38,5 % frente a 23,1 %) pero con 3 + 7 errores sin revisión: no se usa
  solo. Idea para después: usarlo para *proponer* valores en documentos que ya van a revisión.
- **Tickets**: el segundo lector no lee mejor los tickets (23,1 % igual); sí evita el error sin revisión en tickets del
  set 19. En los tickets de ajuste baja un poco lo automático (7 → 5 de 46).
- Los números del híbrido v1 aquí salen de respuestas en GPU; en el set 19 difieren un poco de la medición en CPU de la
  mañana (digital 71,4 frente a 78,6 %): la decodificación GPU/CPU no es idéntica.

**Qué se ha puesto en el producto** (`facturalocal/hardware.py`, `facturalocal/segundo.py`): nivel automático al
arrancar (`FACTURALOCAL_NIVEL=auto`, por defecto si no se fija `FACTURALOCAL_MODO`), con una línea en la página:
- sin Ollama o sin el modelo FacturaLocal, o < 6 GB de memoria → **Solo reglas**;
- modelo FacturaLocal → **Portátil básico** (híbrido v1);
- además qwen3:4b y tarjeta gráfica ≥ 6 GB (o Apple) → **Oficina** con qwen3:4b; sin tarjeta gráfica y ≥ 8 GB con
  FacturaLocal v3 instalado → **Oficina** con v3 en el procesador; sin v3, qwen3:4b solo con ≥ 16 GB.
Siempre con veto creíble y sin rescate (el rescate subió los errores sin revisión).

Sin medir todavía: ordenadores reales de cliente (los tiempos de CPU son de este PC de 12 núcleos limitado a 4 hilos),
AMD/Apple (detección escrita, no probada), fotos y tickets reales, y v3 en CPU por separado.

Tablas completas por grupo (banco, set 17, 18, 19, 17–19, ajuste), generadas con `scripts/exp_lectores.py tabla`:

### banco

| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |
|---|---|---|---|---|---|---|---|
| reglas | 90.9 % | 96.7 % | — | — | 99/120 | 17 % | **1** |
| hibrido_v1 | 95.5 % | 96.7 % | — | — | 101/120 | 16 % | **0** |
| hibrido_v1+v3_veto | 95.5 % | 96.7 % | — | — | 90/120 | 25 % | **0** |
| hibrido_v1+v3_creible | 95.5 % | 96.7 % | — | — | 100/120 | 17 % | **0** |
| hibrido_v1+v3_rescate | 95.5 % | 96.7 % | — | — | 92/120 | 22 % | **1** |
| solo_qwen3:1.7b | 60.6 % | 90.0 % | — | — | 55/120 | 50 % | **5** |
| hibrido_v1+qwen3:1.7b_veto | 95.5 % | 96.7 % | — | — | 68/120 | 43 % | **0** |
| hibrido_v1+qwen3:1.7b_creible | 95.5 % | 96.7 % | — | — | 85/120 | 29 % | **0** |
| hibrido_v1+qwen3:1.7b_rescate | 95.5 % | 96.7 % | — | — | 69/120 | 42 % | **1** |
| solo_qwen3:4b | 71.2 % | 90.0 % | — | — | 64/120 | 43 % | **4** |
| hibrido_v1+qwen3:4b_veto | 95.5 % | 96.7 % | — | — | 80/120 | 33 % | **0** |
| hibrido_v1+qwen3:4b_creible | 95.5 % | 96.7 % | — | — | 89/120 | 26 % | **0** |
| hibrido_v1+qwen3:4b_rescate | 95.5 % | 96.7 % | — | — | 81/120 | 32 % | **1** |
| solo_qwen3:8b | 83.3 % | 90.0 % | — | — | 75/120 | 34 % | **4** |
| hibrido_v1+qwen3:8b_veto | 95.5 % | 96.7 % | — | — | 51/120 | 58 % | **0** |
| hibrido_v1+qwen3:8b_creible | 95.5 % | 96.7 % | — | — | 90/120 | 25 % | **0** |
| hibrido_v1+qwen3:8b_rescate | 95.5 % | 96.7 % | — | — | 51/120 | 58 % | **0** |
| solo_qwen3:14b | 86.4 % | 93.3 % | — | — | 77/120 | 36 % | **0** |
| hibrido_v1+qwen3:14b_veto | 95.5 % | 96.7 % | — | — | 91/120 | 24 % | **0** |
| hibrido_v1+qwen3:14b_creible | 95.5 % | 96.7 % | — | — | 100/120 | 17 % | **0** |
| hibrido_v1+qwen3:14b_rescate | 95.5 % | 96.7 % | — | — | 92/120 | 23 % | **0** |

### set17

| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |
|---|---|---|---|---|---|---|---|
| reglas | 100.0 % | 90.0 % | 80.0 % | 0.0 % | 26/40 | 35 % | **0** |
| hibrido_v1 | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 27/40 | 32 % | **0** |
| hibrido_v1+v3_veto | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 20/40 | 50 % | **0** |
| hibrido_v1+v3_creible | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 26/40 | 35 % | **0** |
| hibrido_v1+v3_rescate | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 21/40 | 48 % | **0** |
| solo_qwen3:1.7b | 60.0 % | 40.0 % | 30.0 % | 0.0 % | 15/40 | 60 % | **1** |
| hibrido_v1+qwen3:1.7b_veto | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 16/40 | 60 % | **0** |
| hibrido_v1+qwen3:1.7b_creible | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 26/40 | 35 % | **0** |
| hibrido_v1+qwen3:1.7b_rescate | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 18/40 | 52 % | **1** |
| solo_qwen3:4b | 70.0 % | 60.0 % | 70.0 % | 25.0 % | 21/40 | 45 % | **1** |
| hibrido_v1+qwen3:4b_veto | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 21/40 | 48 % | **0** |
| hibrido_v1+qwen3:4b_creible | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 26/40 | 35 % | **0** |
| hibrido_v1+qwen3:4b_rescate | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 24/40 | 40 % | **0** |
| solo_qwen3:8b | 80.0 % | 60.0 % | 60.0 % | 25.0 % | 21/40 | 48 % | **0** |
| hibrido_v1+qwen3:8b_veto | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 17/40 | 58 % | **0** |
| hibrido_v1+qwen3:8b_creible | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 27/40 | 32 % | **0** |
| hibrido_v1+qwen3:8b_rescate | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 19/40 | 52 % | **0** |
| solo_qwen3:14b | 90.0 % | 80.0 % | 80.0 % | 25.0 % | 24/40 | 40 % | **0** |
| hibrido_v1+qwen3:14b_veto | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 24/40 | 40 % | **0** |
| hibrido_v1+qwen3:14b_creible | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 27/40 | 32 % | **0** |
| hibrido_v1+qwen3:14b_rescate | 100.0 % | 80.0 % | 80.0 % | 0.0 % | 28/40 | 28 % | **1** |

### set18

| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |
|---|---|---|---|---|---|---|---|
| reglas | 66.7 % | 66.7 % | 66.7 % | 30.0 % | 26/52 | 50 % | **0** |
| hibrido_v1 | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 23/52 | 56 % | **0** |
| hibrido_v1+v3_veto | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 14/52 | 73 % | **0** |
| hibrido_v1+v3_creible | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 20/52 | 62 % | **0** |
| hibrido_v1+v3_rescate | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 20/52 | 58 % | **2** |
| solo_qwen3:1.7b | 58.3 % | 41.7 % | 50.0 % | 0.0 % | 14/52 | 73 % | **0** |
| hibrido_v1+qwen3:1.7b_veto | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 15/52 | 71 % | **0** |
| hibrido_v1+qwen3:1.7b_creible | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 22/52 | 58 % | **0** |
| hibrido_v1+qwen3:1.7b_rescate | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 18/52 | 65 % | **0** |
| solo_qwen3:4b | 75.0 % | 50.0 % | 58.3 % | 10.0 % | 20/52 | 62 % | **0** |
| hibrido_v1+qwen3:4b_veto | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 16/52 | 69 % | **0** |
| hibrido_v1+qwen3:4b_creible | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 23/52 | 56 % | **0** |
| hibrido_v1+qwen3:4b_rescate | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 19/52 | 62 % | **1** |
| solo_qwen3:8b | 66.7 % | 75.0 % | 66.7 % | 0.0 % | 20/52 | 60 % | **1** |
| hibrido_v1+qwen3:8b_veto | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 15/52 | 71 % | **0** |
| hibrido_v1+qwen3:8b_creible | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 22/52 | 58 % | **0** |
| hibrido_v1+qwen3:8b_rescate | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 16/52 | 69 % | **0** |
| solo_qwen3:14b | 83.3 % | 75.0 % | 75.0 % | 30.0 % | 23/52 | 54 % | **1** |
| hibrido_v1+qwen3:14b_veto | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 19/52 | 63 % | **0** |
| hibrido_v1+qwen3:14b_creible | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 23/52 | 56 % | **0** |
| hibrido_v1+qwen3:14b_rescate | 91.7 % | 75.0 % | 75.0 % | 30.0 % | 24/52 | 54 % | **0** |

### set19

| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |
|---|---|---|---|---|---|---|---|
| reglas | 57.1 % | 57.1 % | 50.0 % | 16.7 % | 21/60 | 62 % | **2** |
| hibrido_v1 | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 21/60 | 63 % | **1** |
| hibrido_v1+v3_veto | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 15/60 | 75 % | **0** |
| hibrido_v1+v3_creible | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 21/60 | 65 % | **0** |
| hibrido_v1+v3_rescate | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 22/60 | 62 % | **1** |
| solo_qwen3:1.7b | 64.3 % | 57.1 % | 50.0 % | 0.0 % | 15/60 | 72 % | **2** |
| hibrido_v1+qwen3:1.7b_veto | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 15/60 | 75 % | **0** |
| hibrido_v1+qwen3:1.7b_creible | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 17/60 | 72 % | **0** |
| hibrido_v1+qwen3:1.7b_rescate | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 21/60 | 60 % | **3** |
| solo_qwen3:4b | 78.6 % | 85.7 % | 85.7 % | 8.3 % | 23/60 | 60 % | **1** |
| hibrido_v1+qwen3:4b_veto | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 20/60 | 67 % | **0** |
| hibrido_v1+qwen3:4b_creible | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 21/60 | 65 % | **0** |
| hibrido_v1+qwen3:4b_rescate | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 25/60 | 57 % | **1** |
| solo_qwen3:8b | 64.3 % | 64.3 % | 78.6 % | 16.7 % | 16/60 | 67 % | **4** |
| hibrido_v1+qwen3:8b_veto | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 11/60 | 80 % | **1** |
| hibrido_v1+qwen3:8b_creible | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 19/60 | 67 % | **1** |
| hibrido_v1+qwen3:8b_rescate | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 16/60 | 70 % | **2** |
| solo_qwen3:14b | 92.9 % | 85.7 % | 85.7 % | 50.0 % | 23/60 | 58 % | **2** |
| hibrido_v1+qwen3:14b_veto | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 21/60 | 63 % | **1** |
| hibrido_v1+qwen3:14b_creible | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 21/60 | 63 % | **1** |
| hibrido_v1+qwen3:14b_rescate | 71.4 % | 71.4 % | 64.3 % | 25.0 % | 27/60 | 52 % | **2** |

### set17-19

| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |
|---|---|---|---|---|---|---|---|
| reglas | 72.2 % | 69.4 % | 63.9 % | 19.2 % | 73/152 | 51 % | **2** |
| hibrido_v1 | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 71/152 | 53 % | **1** |
| hibrido_v1+v3_veto | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 49/152 | 68 % | **0** |
| hibrido_v1+v3_creible | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 67/152 | 56 % | **0** |
| hibrido_v1+v3_rescate | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 63/152 | 57 % | **3** |
| solo_qwen3:1.7b | 61.1 % | 47.2 % | 44.4 % | 0.0 % | 44/152 | 69 % | **3** |
| hibrido_v1+qwen3:1.7b_veto | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 46/152 | 70 % | **0** |
| hibrido_v1+qwen3:1.7b_creible | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 65/152 | 57 % | **0** |
| hibrido_v1+qwen3:1.7b_rescate | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 57/152 | 60 % | **4** |
| solo_qwen3:4b | 75.0 % | 66.7 % | 72.2 % | 11.5 % | 64/152 | 57 % | **2** |
| hibrido_v1+qwen3:4b_veto | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 57/152 | 62 % | **0** |
| hibrido_v1+qwen3:4b_creible | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 70/152 | 54 % | **0** |
| hibrido_v1+qwen3:4b_rescate | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 68/152 | 54 % | **2** |
| solo_qwen3:8b | 69.4 % | 66.7 % | 69.4 % | 11.5 % | 57/152 | 59 % | **5** |
| hibrido_v1+qwen3:8b_veto | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 43/152 | 71 % | **1** |
| hibrido_v1+qwen3:8b_creible | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 68/152 | 55 % | **1** |
| hibrido_v1+qwen3:8b_rescate | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 51/152 | 65 % | **2** |
| solo_qwen3:14b | 88.9 % | 80.6 % | 80.6 % | 38.5 % | 70/152 | 52 % | **3** |
| hibrido_v1+qwen3:14b_veto | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 64/152 | 57 % | **1** |
| hibrido_v1+qwen3:14b_creible | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 71/152 | 53 % | **1** |
| hibrido_v1+qwen3:14b_rescate | 86.1 % | 75.0 % | 72.2 % | 23.1 % | 79/152 | 46 % | **3** |

### ajuste

| configuración | digital | escaneado | foto | ticket | auto bien | revisión | **sin revisión** |
|---|---|---|---|---|---|---|---|
| reglas | — | — | 95.7 % | 67.5 % | 59/102 | 42 % | **0** |
| hibrido_v1 | — | — | 95.7 % | 62.5 % | 54/102 | 47 % | **0** |
| hibrido_v1+v3_veto | — | — | 95.7 % | 62.5 % | 39/102 | 62 % | **0** |
| hibrido_v1+v3_creible | — | — | 95.7 % | 62.5 % | 48/102 | 53 % | **0** |
| hibrido_v1+v3_rescate | — | — | 95.7 % | 62.5 % | 43/102 | 58 % | **0** |
| solo_qwen3:1.7b | — | — | 69.6 % | 2.5 % | 28/102 | 63 % | **10** |
| hibrido_v1+qwen3:1.7b_veto | — | — | 95.7 % | 62.5 % | 32/102 | 69 % | **0** |
| hibrido_v1+qwen3:1.7b_creible | — | — | 95.7 % | 62.5 % | 43/102 | 58 % | **0** |
| hibrido_v1+qwen3:1.7b_rescate | — | — | 95.7 % | 62.5 % | 35/102 | 65 % | **1** |
| solo_qwen3:4b | — | — | 76.1 % | 12.5 % | 36/102 | 58 % | **7** |
| hibrido_v1+qwen3:4b_veto | — | — | 95.7 % | 62.5 % | 40/102 | 61 % | **0** |
| hibrido_v1+qwen3:4b_creible | — | — | 95.7 % | 62.5 % | 51/102 | 50 % | **0** |
| hibrido_v1+qwen3:4b_rescate | — | — | 95.7 % | 62.5 % | 46/102 | 55 % | **0** |
| solo_qwen3:8b | — | — | 63.0 % | 10.0 % | 34/102 | 56 % | **11** |
| hibrido_v1+qwen3:8b_veto | — | — | 95.7 % | 62.5 % | 25/102 | 75 % | **0** |
| hibrido_v1+qwen3:8b_creible | — | — | 95.7 % | 62.5 % | 46/102 | 55 % | **0** |
| hibrido_v1+qwen3:8b_rescate | — | — | 95.7 % | 62.5 % | 28/102 | 73 % | **0** |
| solo_qwen3:14b | — | — | 89.1 % | 37.5 % | 45/102 | 49 % | **7** |
| hibrido_v1+qwen3:14b_veto | — | — | 95.7 % | 62.5 % | 49/102 | 52 % | **0** |
| hibrido_v1+qwen3:14b_creible | — | — | 95.7 % | 62.5 % | 54/102 | 47 % | **0** |
| hibrido_v1+qwen3:14b_rescate | — | — | 95.7 % | 62.5 % | 61/102 | 40 % | **0** |
