"""Score invoice predictions: JSON validity, field accuracy, arithmetic, latency.

Predictions are a JSONL of {id, output, latency_ms?}. `output` is the raw
model string. A dict in `prediction` is accepted too. This module never
loads a model.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path

from scripts.money import parse_decimal, same_money
from scripts.schema_tools import validate_invoice

THINK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
MONEY_FIELDS = {
    "base_imponible",
    "cuota_iva",
    "recargo_equivalencia",
    "total",
    "irpf.cuota",
    "irpf.tipo",
    "tipo_iva",
}
HEADLINE = [
    "emisor.nombre",
    "emisor.direccion",
    "nif",
    "fecha",
    "numero",
    "base_imponible",
    "tipo_iva",
    "cuota_iva",
    "irpf.cuota",
    "total",
    "moneda",
    "categoria_gasto",
]
LINE_FIELDS = ("descripcion", "cantidad", "precio_unitario", "descuento_pct", "tipo_iva", "base")
TOLERANCE = Decimal("0.02")


def extract_json(text: str):
    cleaned = THINK.sub("", text).strip()
    cleaned = FENCE.sub("", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def get_path(payload, path: str):
    current = payload
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _norm_text(value) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.casefold().split())


def _norm_id(value) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"[\s.\-]", "", value).upper()


def exact_match(path: str, gold, pred) -> bool:
    left = get_path(gold, path)
    right = get_path(pred, path)
    if path in MONEY_FIELDS or path.endswith(".cuota") or path.endswith(".tipo"):
        if left is None or right is None:
            return left is None and right is None
        return same_money(left, right, Decimal("0.00")) and str(left) == str(right)
    if path in ("nif", "receptor.nif"):
        return _norm_id(left) == _norm_id(right) and _norm_id(left) != ""
    if path.endswith("nombre") or path.endswith("direccion") or path == "numero":
        return _norm_text(left) == _norm_text(right) and _norm_text(left) != ""
    return left == right


def value_match(path: str, gold, pred) -> bool:
    left = get_path(gold, path)
    right = get_path(pred, path)
    if path in MONEY_FIELDS:
        if left is None or right is None:
            return left is None and right is None
        return same_money(left, right, Decimal("0.00"))
    return exact_match(path, gold, pred)


def fuzzy_name(gold, pred) -> bool:
    return fuzzy_match("emisor.nombre", gold, pred)


def fuzzy_match(path: str, gold, pred) -> bool:
    """Money fuzzy is numeric equality. Text fuzzy is a 0.90 character ratio."""
    if path in MONEY_FIELDS or path.endswith(".cuota") or path.endswith(".tipo"):
        return value_match(path, gold, pred)
    left = get_path(gold, path)
    right = get_path(pred, path)
    if path in ("nif", "receptor.nif"):
        a, b = _norm_id(left), _norm_id(right)
    else:
        a, b = _norm_text(left), _norm_text(right)
    if not a or not b:
        return False
    if a == b:
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.9


def _line_exact(name: str, left, right) -> bool:
    """Gold agreement on one line cell. Money exact is the canonical string."""
    if name == "descripcion":
        return _norm_text(left) == _norm_text(right) and _norm_text(left) != ""
    if left is None or right is None:
        return False
    return same_money(left, right, Decimal("0.00")) and str(left) == str(right)


def line_f1(gold, pred) -> float:
    gold_lines = gold.get("lineas") if isinstance(gold.get("lineas"), list) else []
    pred_lines = pred.get("lineas") if isinstance(pred.get("lineas"), list) else []
    used = set()
    matched = 0
    for gold_line in gold_lines:
        best = None
        best_score = 0.0
        for index, pred_line in enumerate(pred_lines):
            if index in used or not isinstance(pred_line, dict):
                continue
            if not same_money(gold_line.get("base"), pred_line.get("base"), Decimal("0.00")):
                continue
            score = SequenceMatcher(
                None,
                _norm_text(gold_line.get("descripcion")),
                _norm_text(pred_line.get("descripcion")),
            ).ratio()
            if score >= 0.8 and score > best_score:
                best = index
                best_score = score
        if best is not None:
            used.add(best)
            matched += 1
    if not gold_lines and not pred_lines:
        return 1.0
    precision = matched / len(pred_lines) if pred_lines else 0.0
    recall = matched / len(gold_lines) if gold_lines else 0.0
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def _line_formula_ok(payload) -> bool:
    """Each line base is qty * price * (1 - discount/100), and rates match the breakdown."""
    try:
        grouped: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
        for line in payload["lineas"]:
            qty = parse_decimal(line.get("cantidad"))
            price = parse_decimal(line.get("precio_unitario"))
            discount = parse_decimal(line.get("descuento_pct"))
            base = parse_decimal(line.get("base"))
            rate = line.get("tipo_iva")
            if None in (qty, price, discount, base) or not isinstance(rate, str):
                return False
            if qty < 0 or discount < 0:
                return False
            factor = (Decimal(100) - discount) / Decimal(100)
            if abs(qty * price * factor - base) > TOLERANCE:
                return False
            grouped[rate] += base
        rows = payload["desglose_iva"]
        if len(grouped) != len(rows):
            return False
        seen = set()
        for row in rows:
            tipo = row.get("tipo")
            row_base = parse_decimal(row.get("base"))
            if not isinstance(tipo, str) or tipo in seen or tipo not in grouped or row_base is None:
                return False
            seen.add(tipo)
            if abs(grouped[tipo] - row_base) > TOLERANCE:
                return False
        return True
    except Exception:
        return False


def consistency_ok(payload) -> bool:
    """base + IVA + recargo - retención = total, the breakdown adds up, and each line factorises."""
    try:
        base = parse_decimal(payload["base_imponible"])
        cuota = parse_decimal(payload["cuota_iva"])
        recargo = parse_decimal(payload["recargo_equivalencia"])
        irpf = parse_decimal(payload["irpf"]["cuota"])
        total = parse_decimal(payload["total"])
        if None in (base, cuota, recargo, irpf, total):
            return False
        if abs(base + cuota + recargo - irpf - total) > TOLERANCE:
            return False
        line_sum = Decimal(0)
        for line in payload["lineas"]:
            parsed = parse_decimal(line.get("base"))
            if parsed is None:
                return False
            line_sum += parsed
        if abs(line_sum - base) > TOLERANCE:
            return False
        row_base = Decimal(0)
        row_cuota = Decimal(0)
        row_recargo = Decimal(0)
        for row in payload["desglose_iva"]:
            row_base += parse_decimal(row["base"])
            row_cuota += parse_decimal(row["cuota"])
            row_recargo += parse_decimal(row["recargo_cuota"])
            expected = parse_decimal(row["base"]) * parse_decimal(row["tipo"]) / Decimal(100)
            if abs(expected - parse_decimal(row["cuota"])) > TOLERANCE:
                return False
        if abs(row_base - base) > TOLERANCE or abs(row_cuota - cuota) > TOLERANCE:
            return False
        if abs(row_recargo - recargo) > TOLERANCE:
            return False
        expected_irpf = base * parse_decimal(payload["irpf"]["tipo"]) / Decimal(100)
        if abs(expected_irpf - irpf) > TOLERANCE:
            return False
        return _line_formula_ok(payload)
    except Exception:
        return False


def _percentile(values: list[float], fraction: float):
    if not values:
        return None
    ordered = sorted(values)
    index = int(round(fraction * (len(ordered) - 1)))
    return ordered[index]


def _rate(hits: int, total: int) -> float:
    return 0.0 if total == 0 else hits / total


def prediction_of(row: dict):
    if isinstance(row.get("prediction"), dict):
        return row["prediction"], row.get("latency_ms")
    text = row.get("output")
    if text is None and row.get("messages"):
        text = row["messages"][-1].get("content")
    if isinstance(text, dict):
        return text, row.get("latency_ms")
    if not isinstance(text, str):
        return None, row.get("latency_ms")
    return extract_json(text), row.get("latency_ms")


def score(gold_rows: list[dict], pred_rows: list[dict], language: str | None = None) -> dict:
    if language is not None:
        gold_rows = [row for row in gold_rows if row.get("language") == language]
    by_id = {row["id"]: row for row in pred_rows}
    field_hits = {path: {"exact": 0, "value": 0, "fuzzy": 0} for path in HEADLINE}
    fuzzy_hits = 0
    json_ok = 0
    schema_ok = 0
    consistent = 0
    consistent_base = 0
    line_math = 0
    line_scores = []
    line_gold_n = 0
    line_count_hits = 0
    line_field_hits = {name: 0 for name in LINE_FIELDS}
    latencies = []
    per_language = defaultdict(lambda: {"n": 0, "json_ok": 0, "total_exact": 0, "schema_ok": 0})
    missing = 0
    for gold_row in gold_rows:
        row_language = gold_row.get("language", "?")
        bucket = per_language[row_language]
        bucket["n"] += 1
        gold_lines = gold_row["gold"].get("lineas") if isinstance(gold_row["gold"].get("lineas"), list) else []
        line_gold_n += len(gold_lines)
        pred_row = by_id.get(gold_row["id"])
        if pred_row is None:
            missing += 1
            line_scores.append(0.0)
            continue
        payload, latency = prediction_of(pred_row)
        if latency is not None:
            latencies.append(float(latency))
        if payload is None:
            line_scores.append(0.0)
            continue
        json_ok += 1
        bucket["json_ok"] += 1
        if not validate_invoice(payload):
            schema_ok += 1
            bucket["schema_ok"] += 1
        gold = gold_row["gold"]
        for path in HEADLINE:
            if exact_match(path, gold, payload):
                field_hits[path]["exact"] += 1
            if value_match(path, gold, payload):
                field_hits[path]["value"] += 1
            if fuzzy_match(path, gold, payload):
                field_hits[path]["fuzzy"] += 1
        if exact_match("total", gold, payload):
            bucket["total_exact"] += 1
        if fuzzy_name(gold, payload):
            fuzzy_hits += 1
        line_scores.append(line_f1(gold, payload))
        pred_lines = payload.get("lineas") if isinstance(payload.get("lineas"), list) else []
        if gold_lines and len(gold_lines) == len(pred_lines):
            line_count_hits += 1
        for index, gold_line in enumerate(gold_lines):
            pred_line = pred_lines[index] if index < len(pred_lines) and isinstance(pred_lines[index], dict) else {}
            if not isinstance(gold_line, dict):
                continue
            for name in LINE_FIELDS:
                if _line_exact(name, gold_line.get(name), pred_line.get(name)):
                    line_field_hits[name] += 1
        if not validate_invoice(payload):
            consistent_base += 1
            if _line_formula_ok(payload):
                line_math += 1
            if consistency_ok(payload):
                consistent += 1
    n = len(gold_rows)
    fields = {}
    for path, hits in field_hits.items():
        fields[path] = {
            "exact": _rate(hits["exact"], n),
            "value": _rate(hits["value"], n),
            "fuzzy": _rate(hits["fuzzy"], n),
        }
    languages = {}
    for name, bucket in sorted(per_language.items()):
        count = bucket["n"]
        languages[name] = {
            "n": count,
            "json_valid_rate": _rate(bucket["json_ok"], count),
            "schema_valid_rate": _rate(bucket["schema_ok"], count),
            "total_exact": _rate(bucket["total_exact"], count),
        }
    return {
        "n": n,
        "language_filter": language,
        "missing": missing,
        "json_valid_rate": _rate(json_ok, n),
        "schema_valid_rate": _rate(schema_ok, n),
        "numeric_consistency_rate": _rate(consistent, consistent_base),
        "numeric_consistency_support": consistent_base,
        "numeric_consistency_scope": "schema_valid_predictions",
        "line_math_rate": _rate(line_math, consistent_base),
        "line_fields": {
            "n_gold_lines": line_gold_n,
            "count_match_rate": _rate(line_count_hits, n),
            **{name: {"exact": _rate(hits, line_gold_n)} for name, hits in line_field_hits.items()},
        },
        "emisor_nombre_fuzzy": _rate(fuzzy_hits, n),
        "line_f1": sum(line_scores) / n if n else 0.0,
        "fields": fields,
        "by_language": languages,
        "latency_ms": {
            "n": len(latencies),
            "mean": (sum(latencies) / len(latencies)) if latencies else None,
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
        },
    }


def time_predictions(predict_fn, rows: list[dict]) -> list[dict]:
    """Call predict_fn(invoice_text) and record wall time. The function is supplied by the caller."""
    import time

    timed = []
    for row in rows:
        start = time.perf_counter()
        output = predict_fn(row["text"])
        elapsed = (time.perf_counter() - start) * 1000
        timed.append({"id": row["id"], "output": output, "latency_ms": elapsed})
    return timed


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def gold_as_predictions(rows: list[dict]) -> list[dict]:
    return [
        {
            "id": row["id"],
            "output": row["messages"][-1]["content"],
            "latency_ms": 1.0,
        }
        for row in rows
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Score invoice extraction predictions")
    parser.add_argument("--gold", type=Path, default=Path("data/test.jsonl"))
    parser.add_argument("--pred", type=Path, default=None)
    parser.add_argument("--self-check", action="store_true", help="Score the gold JSON against itself")
    parser.add_argument("--language", default=None, help="Score one language, for example es")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    gold_rows = load_jsonl(args.gold)
    if args.self_check:
        pred_rows = gold_as_predictions(gold_rows)
    elif args.pred is None:
        raise SystemExit("pass --pred or --self-check")
    else:
        pred_rows = load_jsonl(args.pred)
    report = score(gold_rows, pred_rows, language=args.language)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
