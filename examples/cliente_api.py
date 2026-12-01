#!/usr/bin/env python3
"""Ejemplo: cómo llama otro programa a la API local de FacturaLocal (solo librería estándar).

  .venv/bin/facturalocal servir &          # en otra terminal
  python3 examples/cliente_api.py samples/01_factura_fontaneria.pdf
"""
import json
import mimetypes
import os
import sys
import urllib.request
import uuid

API = os.environ.get("FACTURALOCAL_URL", "http://127.0.0.1:8765")
KEY = os.environ.get("FACTURALOCAL_API_KEY", "")


def subir(path: str) -> dict:
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"archivo\"; filename=\"{os.path.basename(path)}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if KEY:
        headers["X-Api-Key"] = KEY
    req = urllib.request.Request(f"{API}/v1/documentos", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    for p in sys.argv[1:]:
        r = subir(p)
        f = r["resultado"]
        if not f["es_factura"]:
            print(f"{p}: no es factura")
        elif f["requiere_revision"]:
            print(f"{p}: a revisión → {', '.join(f['motivos_revision'])}")
        else:
            em = f["emisor"]
            print(f"{p}: {em['nombre']} ({em['nif']}) nº {f['numero']} {f['fecha']} total {f['total']:.2f} € [{f['categoria']}]")
