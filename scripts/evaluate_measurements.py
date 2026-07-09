"""Evaluate body measurement estimates against manually verified ground truth."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any

MEASUREMENTS = (
    "height",
    "shoulder",
    "chest_or_bust",
    "waist",
    "hip",
    "neck",
    "sleeve",
    "arm_length",
    "inseam",
    "outseam",
    "thigh",
)


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * percentile)))
    return ordered[index]


def _load_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".jsonl":
        with path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _float_value(row: dict[str, Any], key: str) -> float | None:
    value = row.get(key)
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def evaluate(path: Path) -> dict[str, Any]:
    """Compute MAE, median, p90, failure rate, and accuracy by input quality."""
    rows = _load_rows(path)
    failures = 0
    errors_by_measurement: dict[str, list[float]] = defaultdict(list)
    errors_by_quality: dict[str, list[float]] = defaultdict(list)

    for row in rows:
        status = str(row.get("status", "SUCCESS")).upper()
        if status != "SUCCESS":
            failures += 1
            continue
        quality = str(row.get("quality", "UNKNOWN")).upper()
        for measurement in MEASUREMENTS:
            predicted = _float_value(row, f"{measurement}_pred")
            actual = _float_value(row, f"{measurement}_actual")
            if predicted is None or actual is None:
                continue
            error = abs(predicted - actual)
            errors_by_measurement[measurement].append(error)
            errors_by_quality[quality].append(error)

    total = len(rows)
    report = {
        "cases": total,
        "failureRate": round(failures / total, 4) if total else 0.0,
        "measurements": {},
        "accuracyByInputQuality": {},
    }
    for measurement in MEASUREMENTS:
        errors = errors_by_measurement[measurement]
        report["measurements"][measurement] = {
            "count": len(errors),
            "mae": round(sum(errors) / len(errors), 3) if errors else None,
            "medianError": round(median(errors), 3) if errors else None,
            "p90Error": round(_percentile(errors, 0.9), 3) if errors else None,
        }
    for quality, errors in sorted(errors_by_quality.items()):
        report["accuracyByInputQuality"][quality] = {
            "count": len(errors),
            "mae": round(sum(errors) / len(errors), 3) if errors else None,
            "medianError": round(median(errors), 3) if errors else None,
            "p90Error": round(_percentile(errors, 0.9), 3) if errors else None,
        }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate measurement estimates against verified ground truth."
    )
    parser.add_argument("input", type=Path, help="CSV or JSONL file with *_pred/*_actual columns")
    parser.add_argument("--output", type=Path, help="Optional JSON report output path")
    args = parser.parse_args()

    report = evaluate(args.input)
    payload = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
