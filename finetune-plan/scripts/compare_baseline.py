"""Decide whether the fine-tune is worth shipping. Reads eval JSON, calls no model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

# Spanish test slice, n >= 300, before this decision is meaningful.
GATES = {
    "json_valid_rate": 0.99,
    "schema_valid_rate": 0.98,
    "numeric_consistency_rate": 0.98,
    "total": 0.95,
    "nif": 0.95,
    "fecha": 0.95,
    "numero": 0.95,
    "base_imponible": 0.95,
    "cuota_iva": 0.95,
    "categoria_gasto": 0.90,
}
# Ship if a big model is at most this many points better on total exact-match.
BIG_MARGIN = 0.03
# Same budget as export/Modelfile. 1024 new tokens clips a 12-line object.
INFERENCE = {
    "temperature": 0,
    "seed": 3407,
    "top_p": 0.8,
    "top_k": 20,
    "num_ctx": 8192,
    "num_predict": 2048,
    "stop": "<|im_end|>",
}


def _field(report: dict, name: str) -> float:
    if name in ("json_valid_rate", "schema_valid_rate", "numeric_consistency_rate"):
        return float(report[name])
    return float(report["fields"][name]["exact"])


def protocol() -> dict:
    """The three-way comparison. Printed by --protocol. No model is loaded."""
    return {
        "gates": GATES,
        "big_margin": BIG_MARGIN,
        "minimum_spanish_n": 300,
        "inference": INFERENCE,
        "systems": [
            "untuned Qwen/Qwen3-4B-Instruct-2507",
            "this fine-tune, adapter and Q4_K_M scored as separate systems",
            "a big model on another machine, not on this 16 GB card",
        ],
    }


def gate_failures(report: dict) -> list[str]:
    failures = []
    for name, minimum in GATES.items():
        value = _field(report, name)
        if value < minimum:
            failures.append(f"{name} {value:.3f} < {minimum:.3f}")
    return failures


def decide(finetuned: dict, untuned: dict, big: dict | None = None, spanish_n: int | None = None) -> dict:
    """Return a ship / skip-finetune / iterate decision with the reasons."""
    reasons = []
    provisional = spanish_n is None or spanish_n < 300
    if spanish_n is None:
        reasons.append("Spanish test n was not passed; treat the call as provisional")
    elif spanish_n < 300:
        reasons.append(f"Spanish test n={spanish_n} is below 300; treat the call as provisional")
    languages = finetuned.get("by_language") or {}
    mixed = finetuned.get("language_filter") != "es" and len(languages) > 1
    if mixed:
        reasons.append("report mixes languages; re-score with --language es before a ship call")
    tuned_fail = gate_failures(finetuned)
    untuned_fail = gate_failures(untuned)
    tuned_total = _field(finetuned, "total")
    untuned_total = _field(untuned, "total")
    if not untuned_fail and tuned_total < untuned_total + 0.01:
        decision = "skip-finetune"
        reasons.append("untuned 4B already clears the gates and the adapter does not improve total")
    elif tuned_fail:
        decision = "iterate"
        reasons.extend(tuned_fail)
    else:
        decision = "ship"
        reasons.append("fine-tune clears the Spanish gates")
        if big is not None:
            gap = _field(big, "total") - tuned_total
            if gap > BIG_MARGIN:
                decision = "iterate"
                reasons.append(f"big-model total lead {gap:.3f} exceeds {BIG_MARGIN:.3f}")
            else:
                reasons.append(f"big-model total lead {gap:.3f} is inside {BIG_MARGIN:.3f}")
        gain = tuned_total - untuned_total
        reasons.append(f"total exact gain vs untuned 4B: {gain:+.3f}")
    if mixed:
        decision = "iterate"
    latency = finetuned.get("latency_ms") or {}
    return {
        "decision": decision,
        "provisional": provisional,
        "reasons": reasons,
        "finetuned_total_exact": tuned_total,
        "untuned_total_exact": untuned_total,
        "latency_ms_p95": latency.get("p95"),
    }


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare fine-tune, untuned 4B, and an optional big model")
    parser.add_argument("--finetuned", type=Path)
    parser.add_argument("--untuned", type=Path)
    parser.add_argument("--big", type=Path, default=None)
    parser.add_argument("--spanish-n", type=int, default=None)
    parser.add_argument("--protocol", action="store_true", help="Print the comparison protocol and exit")
    args = parser.parse_args()
    if args.protocol or args.finetuned is None:
        print(json.dumps(protocol(), indent=2))
        if args.finetuned is None:
            return
    finetuned = _load(args.finetuned)
    spanish_n = args.spanish_n
    if spanish_n is None and finetuned.get("language_filter") == "es":
        spanish_n = finetuned.get("n")
    report = decide(
        finetuned,
        _load(args.untuned),
        _load(args.big) if args.big else None,
        spanish_n,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
