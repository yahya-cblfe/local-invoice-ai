# Licencias de terceros (todas permiten uso comercial)

Lo que se instala o se distribuye con FacturaLocal. Revisado el 26/11/2026; antes de una venta, volver a
comprobar las versiones concretas instaladas.

| Componente | Uso | Licencia |
|---|---|---|
| Tesseract OCR + `spa`/`eng` traineddata (tessdata_fast) | OCR principal de escaneos y fotos | Apache-2.0 |
| RapidOCR (`rapidocr`) | segunda lectura OCR opcional (`facturalocal/ocr2.py`) | Apache-2.0 |
| Modelos PaddleOCR PP-OCRv6 small (det + rec, ONNX) | modelos de esa segunda lectura | Apache-2.0 |
| ONNX Runtime | ejecuta esos modelos en CPU | MIT |
| Qwen3-1.7B (Alibaba Qwen) | modelo base del extractor afinado (LoRA v1) | Apache-2.0 |
| Ollama | sirve el modelo afinado (opcional) | MIT |
| llama.cpp (conversión GGUF / cuantización) | exportación del modelo | MIT |
| transformers, peft, accelerate, safetensors (solo entrenamiento) | fine-tune LoRA | Apache-2.0 |
| PyTorch (solo entrenamiento) | fine-tune | BSD-3-Clause |
| FastAPI | API local | MIT |
| Uvicorn | servidor local | BSD-3-Clause |
| Pydantic | validación | MIT |
| pypdf | lectura de PDF | BSD-3-Clause |
| Pillow | imágenes / limpieza de fotos | MIT-CMU (HPND) |
| ReportLab (open source) | PDFs de ejemplo y sintéticos | BSD |
| python-multipart | subida de ficheros | Apache-2.0 |
| zbar (`zbarimg`, paquete del sistema, opcional) | lectura de QR VeriFactu/TicketBAI; se llama como programa externo, no se enlaza | LGPL-2.1 |
| rapidfuzz (solo scripts de evaluación) | distancia de edición (CER) | MIT |

Descartados por licencia (no se usan): Surya OCR (código GPL, pesos con límite de facturación), Qwen2.5-VL-3B
(licencia de investigación).

Datos: todos los conjuntos de entrenamiento y evaluación son sintéticos o escritos a mano (empresas ficticias);
no se ha usado ningún conjunto de datos de terceros.
