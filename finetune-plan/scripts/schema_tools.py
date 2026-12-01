"""Validate gold and model JSON against schema.json without a hard dependency."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema.json"

MONEY = re.compile(r"^-?(?:0|[1-9]\d*)\.\d{2}$")
RATE = re.compile(r"^(?:0|[1-9]\d*)\.\d{2}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TAX = re.compile(r"^(ES|PT|FR|IT|DE|GB|IE)[A-Z0-9]+$")
CATEGORIES = {
    "servicios_profesionales",
    "software",
    "telecomunicaciones",
    "suministros",
    "alquiler",
    "transporte",
    "restauracion",
    "viajes",
    "marketing",
    "formacion",
    "seguros",
    "material_oficina",
    "reparaciones",
    "mercaderias",
    "sanidad",
    "otro",
}
REQUIRED = [
    "emisor",
    "nif",
    "receptor",
    "fecha",
    "numero",
    "base_imponible",
    "tipo_iva",
    "cuota_iva",
    "desglose_iva",
    "recargo_equivalencia",
    "irpf",
    "total",
    "moneda",
    "lineas",
    "categoria_gasto",
]


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def canonical_dumps(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _money(value, path: str, errors: list[str], allow_negative: bool = True) -> None:
    if not isinstance(value, str) or MONEY.fullmatch(value) is None:
        errors.append(f"{path} is not a canonical money string")
        return
    if not allow_negative and value.startswith("-"):
        errors.append(f"{path} must be >= 0")


def _rate(value, path: str, errors: list[str]) -> None:
    if not isinstance(value, str) or RATE.fullmatch(value) is None:
        errors.append(f"{path} is not a canonical rate string")


def validate_invoice(payload) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["root is not an object"]
    extra = set(payload) - set(REQUIRED)
    if extra:
        errors.append("unknown keys: " + ", ".join(sorted(extra)))
    for key in REQUIRED:
        if key not in payload:
            errors.append(f"missing {key}")
    if errors:
        return errors

    emisor = payload["emisor"]
    if not isinstance(emisor, dict) or set(emisor) != {"nombre", "direccion"}:
        errors.append("emisor must be {nombre, direccion}")
    else:
        if not isinstance(emisor["nombre"], str) or not emisor["nombre"].strip():
            errors.append("emisor.nombre empty")
        if not isinstance(emisor["direccion"], str) or not emisor["direccion"].strip():
            errors.append("emisor.direccion empty")

    if not isinstance(payload["nif"], str) or TAX.fullmatch(payload["nif"]) is None:
        errors.append("nif is not a prefixed tax id")
    if not isinstance(payload["fecha"], str) or DATE.fullmatch(payload["fecha"]) is None:
        errors.append("fecha is not YYYY-MM-DD")
    else:
        year, month, day = (int(part) for part in payload["fecha"].split("-"))
        try:
            date(year, month, day)
        except ValueError:
            errors.append("fecha is not a real calendar day")
    if not isinstance(payload["numero"], str) or not (1 <= len(payload["numero"]) <= 40):
        errors.append("numero length")
    _money(payload["base_imponible"], "base_imponible", errors)
    if payload["tipo_iva"] is not None:
        _rate(payload["tipo_iva"], "tipo_iva", errors)
    _money(payload["cuota_iva"], "cuota_iva", errors)
    _money(payload["recargo_equivalencia"], "recargo_equivalencia", errors)
    _money(payload["total"], "total", errors)
    if payload["moneda"] not in ("EUR", "GBP"):
        errors.append("moneda")
    if payload["categoria_gasto"] not in CATEGORIES:
        errors.append("categoria_gasto")

    receptor = payload["receptor"]
    if not isinstance(receptor, dict) or set(receptor) != {"nombre", "nif", "direccion"}:
        errors.append("receptor must be {nombre, nif, direccion}")
    else:
        for key in ("nombre", "direccion"):
            value = receptor[key]
            if value is not None and (not isinstance(value, str) or not value.strip()):
                errors.append(f"receptor.{key}")
        if receptor["nif"] is not None and (
            not isinstance(receptor["nif"], str) or TAX.fullmatch(receptor["nif"]) is None
        ):
            errors.append("receptor.nif")

    irpf = payload["irpf"]
    if not isinstance(irpf, dict) or set(irpf) != {"impuesto", "tipo", "cuota"}:
        errors.append("irpf shape")
    else:
        if irpf["impuesto"] not in ("IRPF", "IRS", "ritenuta", None):
            errors.append("irpf.impuesto")
        _rate(irpf["tipo"], "irpf.tipo", errors)
        _money(irpf["cuota"], "irpf.cuota", errors)
        if irpf["impuesto"] is None and irpf["tipo"] != "0.00":
            errors.append("missing impuesto requires tipo 0.00")

    rows = payload["desglose_iva"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 4:
        errors.append("desglose_iva length")
        rows = []
    rates = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != {
            "tipo",
            "base",
            "cuota",
            "recargo_tipo",
            "recargo_cuota",
        }:
            errors.append(f"desglose_iva[{index}] shape")
            continue
        _rate(row["tipo"], f"desglose_iva[{index}].tipo", errors)
        _money(row["base"], f"desglose_iva[{index}].base", errors)
        _money(row["cuota"], f"desglose_iva[{index}].cuota", errors)
        _rate(row["recargo_tipo"], f"desglose_iva[{index}].recargo_tipo", errors)
        _money(row["recargo_cuota"], f"desglose_iva[{index}].recargo_cuota", errors)
        rates.append(row["tipo"])
    distinct = set(rates)
    if len(distinct) > 1 and payload["tipo_iva"] is not None:
        errors.append("tipo_iva must be null when several rates apply")
    if len(distinct) == 1 and payload["tipo_iva"] != rates[0]:
        errors.append("tipo_iva must match the only desglose rate")

    lines = payload["lineas"]
    if not isinstance(lines, list) or not 1 <= len(lines) <= 20:
        errors.append("lineas length")
        lines = []
    for index, line in enumerate(lines):
        expected = {"descripcion", "cantidad", "precio_unitario", "descuento_pct", "tipo_iva", "base"}
        if not isinstance(line, dict) or set(line) != expected:
            errors.append(f"lineas[{index}] shape")
            continue
        if not isinstance(line["descripcion"], str) or not line["descripcion"].strip():
            errors.append(f"lineas[{index}].descripcion")
        _money(line["cantidad"], f"lineas[{index}].cantidad", errors, allow_negative=False)
        _money(line["precio_unitario"], f"lineas[{index}].precio_unitario", errors)
        _rate(line["descuento_pct"], f"lineas[{index}].descuento_pct", errors)
        _rate(line["tipo_iva"], f"lineas[{index}].tipo_iva", errors)
        _money(line["base"], f"lineas[{index}].base", errors)
    return errors


def validate_with_jsonschema(payload) -> list[str] | None:
    try:
        import jsonschema
    except ImportError:
        return None
    schema = load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    return [error.message for error in validator.iter_errors(payload)]
