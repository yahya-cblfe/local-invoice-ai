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

Experimentos descartados (25/11 noche): (1) "templar" las probabilidades del clasificador bayesiano de categoría
(T = 3, 10, 30) y (2) no fiarse de él cuando la mayoría de palabras del documento no están en su vocabulario (umbral
0,5–0,8). Ambos ganan en algún conjunto y pierden en otros (p. ej. conjunto 9: 87,5 → 62,5 %); se queda como estaba.
La categoría de proveedores nuevos se corrige con la memoria de proveedor tras la primera corrección.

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
