"""Exact and near-duplicate removal, then an issuer-grouped split.

The same issuer never appears in two splits. That blocks the model from
memorising a supplier's layout and being scored on that same supplier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path


def normalize_text(text: str) -> str:
    return " ".join(text.split()).casefold()


def business_key(row: dict) -> tuple:
    gold = row["gold"]
    return (row["issuer_id"], gold["numero"], gold["fecha"], gold["total"], gold["moneda"])


def dedupe(rows: list[dict]) -> tuple[list[dict], dict]:
    seen_text = set()
    seen_business = set()
    kept = []
    report = {"input": len(rows), "exact": 0, "near": 0}
    for row in rows:
        digest = hashlib.sha256(normalize_text(row["text"]).encode("utf-8")).hexdigest()
        if digest in seen_text:
            report["exact"] += 1
            continue
        key = business_key(row)
        if key in seen_business:
            report["near"] += 1
            continue
        seen_text.add(digest)
        seen_business.add(key)
        kept.append(row)
    report["kept"] = len(kept)
    return kept, report


def split_rows(rows: list[dict], seed: int = 7, ratios: tuple[float, float, float] = (0.8, 0.1, 0.1)):
    """Split inside each language, then concatenate.

    A global 80/10/10 lets the large Spanish issuers fill val and test and
    can leave a small language out of one split. Each language is split on
    its own issuers. A language with fewer than three issuers stays in train,
    because one issuer cannot be both the train supplier and the test supplier.
    With three or more, the last issuers are reserved so val and test each
    receive one when every issuer is large relative to the 10% target.
    """
    names = ("train", "val", "test")
    by_language: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        by_language[row["language"]][row["issuer_id"]].append(row)
    languages = sorted(by_language)
    assigned = {name: [] for name in names}
    counts = {name: {language: 0 for language in languages} for name in names}
    rng = random.Random(seed)
    for language in languages:
        groups = by_language[language]
        lang_n = sum(len(sample) for sample in groups.values())
        targets = {name: lang_n * ratio for name, ratio in zip(names, ratios)}
        filled = {name: 0 for name in names}
        order = list(groups)
        rng.shuffle(order)
        order.sort(key=lambda issuer: len(groups[issuer]), reverse=True)
        few_issuers = len(groups) < 3
        issuers_left = len(order)
        for issuer in order:
            sample = groups[issuer]
            issuers_left -= 1
            if few_issuers:
                choice = "train"
            else:
                deficits = {name: targets[name] - filled[name] for name in names}
                best = max(deficits.values())
                tied = [name for name in names if abs(deficits[name] - best) < 1e-9]
                choice = tied[sum(ord(char) for char in issuer) % len(tied)]
                # An issuer is never split. If the remaining issuers cannot
                # cover the splits that are still empty, this issuer goes to
                # one of those splits instead of the largest deficit.
                empty_needed = [name for name in names if filled[name] == 0 and targets[name] > 0]
                if choice not in empty_needed and len(empty_needed) > issuers_left:
                    choice = empty_needed[sum(ord(char) for char in issuer) % len(empty_needed)]
            assigned[choice].extend(sample)
            filled[choice] += len(sample)
            counts[choice][language] += len(sample)
    return assigned, {"counts": counts, "ratios": list(ratios), "stratified_by_language": True}


def write_split(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    messages_path = path.with_name(path.stem + ".messages.jsonl")
    with messages_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            slim = {"id": row["id"], "messages": row["messages"]}
            handle.write(json.dumps(slim, ensure_ascii=False) + "\n")


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def run(source: Path, out_dir: Path, seed: int) -> dict:
    kept, dedupe_report = dedupe(load_jsonl(source))
    assigned, split_report = split_rows(kept, seed=seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in assigned.items():
        write_split(rows, out_dir / f"{name}.jsonl")
    report = {"dedupe": dedupe_report, "split": split_report}
    (out_dir / "split_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"kept {dedupe_report['kept']} of {dedupe_report['input']} "
        f"(exact {dedupe_report['exact']}, near {dedupe_report['near']}); "
        + ", ".join(f"{name} {len(rows)}" for name, rows in assigned.items())
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Dedupe and split invoice JSONL by issuer")
    parser.add_argument("--in", dest="source", type=Path, default=Path("data/raw.jsonl"))
    parser.add_argument("--out-dir", type=Path, default=Path("data"))
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    run(args.source, args.out_dir, args.seed)


if __name__ == "__main__":
    main()
