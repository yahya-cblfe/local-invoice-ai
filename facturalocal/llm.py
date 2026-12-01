"""Optional LLM extractor via a local Ollama server (fine-tuned FacturaLocal model).

The same prompt is used to build the LoRA training set (scripts/build_sft.py), so
train and inference stay aligned.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "Eres un extractor de datos de facturas españolas. Recibes el texto (a veces con errores de OCR) "
    "de un documento. Devuelve SOLO un objeto JSON con las claves: es_factura, tipo_documento "
    "(factura|factura_simplificada|rectificativa|no_factura), emisor {nombre,nif}, receptor {nombre,nif}, "
    "numero, fecha (AAAA-MM-DD), base_imponible, desglose_iva [{tipo,base,cuota}], cuota_iva, "
    "recargo_equivalencia, retencion_irpf ({tipo,importe} o null), total, categoria. "
    "Importes como números con punto decimal, tal como aparecen impresos (no los corrijas). "
    "NIF sin espacios ni guiones ni prefijo ES. Si no es una factura, devuelve es_factura=false, "
    "tipo_documento=no_factura y el resto a null."
)

TARGET_KEYS = ["es_factura", "tipo_documento", "emisor", "receptor", "numero", "fecha", "base_imponible",
               "desglose_iva", "cuota_iva", "recargo_equivalencia", "retencion_irpf", "total", "categoria"]

MAX_CHARS = 3500


def user_prompt(text: str) -> str:
    t = text.strip()
    if len(t) > MAX_CHARS:
        t = t[:MAX_CHARS] + "\n[...]"
    return f"Documento:\n<<<\n{t}\n>>>"


def target_json(truth: dict) -> str:
    """Compact JSON target used for SFT."""
    t = {k: truth.get(k) for k in TARGET_KEYS}
    if not truth.get("es_factura"):
        t = {"es_factura": False, "tipo_documento": "no_factura"} | {k: None for k in TARGET_KEYS[2:]}
        t["desglose_iva"] = []
    if truth.get("direccion") == "ingreso":
        t["categoria"] = "ingreso"
    return json.dumps(t, ensure_ascii=False, separators=(",", ":"))


JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "es_factura": {"type": "boolean"},
        "tipo_documento": {"type": "string", "enum": ["factura", "factura_simplificada", "rectificativa", "no_factura"]},
        "emisor": {"type": ["object", "null"], "properties": {"nombre": {"type": ["string", "null"]}, "nif": {"type": ["string", "null"]}}},
        "receptor": {"type": ["object", "null"], "properties": {"nombre": {"type": ["string", "null"]}, "nif": {"type": ["string", "null"]}}},
        "numero": {"type": ["string", "null"]},
        "fecha": {"type": ["string", "null"]},
        "base_imponible": {"type": ["number", "null"]},
        "desglose_iva": {"type": "array", "items": {"type": "object", "properties": {
            "tipo": {"type": "number"}, "base": {"type": ["number", "null"]}, "cuota": {"type": ["number", "null"]}}}},
        "cuota_iva": {"type": ["number", "null"]},
        "recargo_equivalencia": {"type": ["number", "null"]},
        "retencion_irpf": {"type": ["object", "null"], "properties": {"tipo": {"type": ["number", "null"]}, "importe": {"type": ["number", "null"]}}},
        "total": {"type": ["number", "null"]},
        "categoria": {"type": ["string", "null"]},
    },
    "required": ["es_factura", "tipo_documento"],
}


# JSON_SCHEMA documents the expected output. It is deliberately NOT sent as Ollama's `format`:
# grammar-constrained decoding made the Q4 model skip most fields (agreement with the bf16 adapter
# 29 % vs 98 % unconstrained on 40 holdout docs, eval/diag-ollama.json). The model was trained to emit
# all keys in TARGET_KEYS order; the pipeline validates the result afterwards anyway.


class LLMUnavailable(RuntimeError):
    pass


TIPOS = ("factura", "factura_simplificada", "rectificativa", "no_factura")


def check_llm_reply(obj) -> dict:
    """Without a decoding grammar the reply is only guaranteed to be JSON. Keep it only if it states a verdict
    (es_factura as a boolean, or a known tipo_documento); otherwise the pipeline falls back to the rules."""
    if not isinstance(obj, dict):
        raise LLMUnavailable("respuesta del modelo sin objeto JSON")
    es, tipo = obj.get("es_factura"), obj.get("tipo_documento")
    if not isinstance(es, bool) and tipo not in TIPOS:
        raise LLMUnavailable("respuesta del modelo sin veredicto (es_factura / tipo_documento)")
    if not isinstance(es, bool):
        obj["es_factura"] = tipo != "no_factura"
    if tipo not in TIPOS:
        obj["tipo_documento"] = "factura" if obj["es_factura"] else "no_factura"
    return obj


class OllamaExtractor:
    name = "llm"

    def __init__(self, host: str, model: str, timeout: float = 120.0, cpu_only: bool = False, num_thread: int | None = None):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.cpu_only = cpu_only
        self.num_thread = num_thread

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=2) as r:
                tags = json.loads(r.read())
            names = {m["name"] for m in tags.get("models", [])} | {m["name"].split(":")[0] for m in tags.get("models", [])}
            return self.model in names
        except (urllib.error.URLError, OSError, ValueError, KeyError):
            return False

    def extract(self, text: str, mis_nifs: list[str] | None = None) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt(text)}],
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 600, "repeat_penalty": 1.0}
            | ({"num_gpu": 0} if self.cpu_only else {}) | ({"num_thread": self.num_thread} if self.num_thread else {}),
            "keep_alive": "5m",
        }
        req = urllib.request.Request(f"{self.host}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                resp = json.loads(r.read())
        except (urllib.error.URLError, OSError) as e:
            raise LLMUnavailable(str(e)) from e
        content = resp.get("message", {}).get("content", "")
        return parse_json_reply(content)


def parse_json_reply(content: str) -> dict:
    """Parse the model reply. No grammar is imposed at decode time (see the note above LLMUnavailable), so accept a JSON object
    possibly wrapped in text / code fences, and reject anything that is not an object."""
    i, j = content.find("{"), content.rfind("}")
    try:
        obj = json.loads(content[i: j + 1]) if 0 <= i < j else None
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        raise LLMUnavailable(f"respuesta no JSON: {content[:200]}")
    return obj


# ---------------------------------------------------------------- general (not fine-tuned) models: second reader
GENERAL_PROMPT = (
    "Eres un asistente que lee facturas y tickets españoles a partir de texto OCR (puede tener errores). "
    "Devuelve SOLO un objeto JSON con el esquema pedido. Reglas:\n"
    "- es_factura: true si es una factura, factura simplificada (ticket) o rectificativa; false para presupuestos, "
    "proformas, albaranes, pedidos, recibos bancarios, avisos de pago, nóminas u otros documentos.\n"
    "- emisor = quien emite y cobra (su NIF/CIF suele ir arriba); receptor = el cliente (null en tickets sin cliente).\n"
    "- nif: letras y dígitos, sin espacios, guiones ni prefijo ES.\n"
    "- numero: el número de factura o ticket tal como está impreso (no el de pedido, cliente, albarán o terminal).\n"
    "- fecha: fecha de expedición en formato AAAA-MM-DD.\n"
    "- base_imponible: suma de las bases; cuota_iva: suma de las cuotas de IVA; total: importe total a pagar. "
    "Números con punto decimal, tal como están impresos (no los recalcules). Una rectificativa lleva importes negativos.\n"
    "- Si un dato no aparece, null. Si no es factura, es_factura=false, tipo_documento=no_factura y lo demás null."
)

GENERAL_SCHEMA = dict(JSON_SCHEMA, required=["es_factura", "tipo_documento", "emisor", "receptor", "numero", "fecha",
                                             "base_imponible", "cuota_iva", "total"])


def general_prompt(text: str, text_alt: str | None = None) -> str:
    if text_alt and text_alt.strip() and text_alt.strip() != text.strip():
        h = MAX_CHARS // 2
        return ("Dos lecturas OCR de la misma imagen (pueden diferir; usa la que tenga sentido):\n"
                f"Lectura 1:\n<<<\n{text.strip()[:h]}\n>>>\nLectura 2:\n<<<\n{text_alt.strip()[:h]}\n>>>")
    return user_prompt(text)


class GeneralExtractor(OllamaExtractor):
    """A general small model (e.g. qwen3:4b) used as an independent second reader, with schema-constrained output."""
    name = "general"

    def extract(self, text: str, mis_nifs: list[str] | None = None, text_alt: str | None = None) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": GENERAL_PROMPT},
                         {"role": "user", "content": general_prompt(text, text_alt)}],
            "stream": False,
            "think": False,
            "format": GENERAL_SCHEMA,
            "options": {"temperature": 0, "num_ctx": 6144, "num_predict": 700}
            | ({"num_gpu": 0} if self.cpu_only else {}) | ({"num_thread": self.num_thread} if self.num_thread else {}),
            "keep_alive": "5m",
        }
        req = urllib.request.Request(f"{self.host}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                resp = json.loads(r.read())
        except (urllib.error.URLError, OSError) as e:
            raise LLMUnavailable(str(e)) from e
        return parse_json_reply(resp.get("message", {}).get("content", ""))
