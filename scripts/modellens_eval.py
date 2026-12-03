# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline descriptive quality metrics for recorded model responses."""

import argparse
import json
import re
from pathlib import Path
from typing import Any


def normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def evaluate(row: dict[str, Any]) -> dict[str, Any]:
    response = row.get("response")
    reference = row.get("reference")
    if not isinstance(response, str):
        raise ValueError("response must be a string")
    if "reference" in row and not isinstance(reference, str):
        raise ValueError("reference must be a string when present")
    sentences = [
        normalize(part)
        for part in re.split(r"[.!?]+|\n+", response)
        if part.strip()
    ]
    return {
        "word_count": len(response.split()),
        "empty": not bool(response.strip()),
        "repeated_sentences": len(sentences) - len(set(sentences)),
        "exact_match": (
            normalize(response) == normalize(reference)
            if isinstance(reference, str)
            else None
        ),
    }


def report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        raise ValueError("dataset must contain at least one response")
    results = [evaluate(row) for row in rows]
    matches = [r["exact_match"] for r in results if r["exact_match"] is not None]
    return {
        "count": len(results),
        "mean_words": sum(r["word_count"] for r in results) / len(results),
        "empty_count": sum(r["empty"] for r in results),
        "repeated_sentence_count": sum(r["repeated_sentences"] for r in results),
        "reference_count": len(matches),
        "exact_match_rate": sum(matches) / len(matches) if matches else None,
        "responses": results,
    }


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("expected a JSON object")
            evaluate(row)
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
        rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and args.output.resolve() == args.dataset.resolve():
            raise ValueError("output must differ from the input dataset")
        result = json.dumps(report(load_rows(args.dataset)), indent=2) + "\n"
        if args.output:
            args.output.write_text(result, encoding="utf-8")
        else:
            print(result, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
