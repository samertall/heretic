# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stream offline response quality metrics and compare paired experiments."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from typing import TypedDict


class ResponseMetrics(TypedDict):
    word_count: int
    empty: bool
    repeated_sentences: int
    exact_match: bool | None


def normalize(value: str) -> str:
    """Normalize case and whitespace without changing punctuation."""
    return " ".join(value.casefold().split())


def evaluate(row: Mapping[str, object]) -> ResponseMetrics:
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


@dataclass
class Accumulator:
    """Maintain aggregate counts without retaining response text."""

    count: int = 0
    words: int = 0
    empty: int = 0
    repeated: int = 0
    references: int = 0
    matches: int = 0

    def add(self, result: ResponseMetrics) -> None:
        self.count += 1
        self.words += result["word_count"]
        self.empty += int(result["empty"])
        self.repeated += result["repeated_sentences"]
        match = result["exact_match"]
        if match is not None:
            self.references += 1
            self.matches += int(match)

    def summary(self) -> dict[str, int | float | None]:
        if not self.count:
            raise ValueError("dataset must contain at least one response")
        return {
            "count": self.count,
            "mean_words": self.words / self.count,
            "empty_count": self.empty,
            "repeated_sentence_count": self.repeated,
            "reference_count": self.references,
            "exact_match_rate": (
                self.matches / self.references if self.references else None
            ),
        }


def report(
    rows: Iterable[Mapping[str, object]], *, aggregate_only: bool = False
) -> dict[str, object]:
    accumulator = Accumulator()
    results: list[ResponseMetrics] = []
    for row in rows:
        result = evaluate(row)
        accumulator.add(result)
        if not aggregate_only:
            results.append(result)
    output: dict[str, object] = dict(accumulator.summary())
    output["schema_version"] = 1
    if not aggregate_only:
        output["responses"] = results
    return output


def load_rows(path: Path) -> Iterator[dict[str, object]]:
    """Read JSONL one record at a time and report malformed line numbers."""
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected a JSON object")
                evaluate(row)
            except ValueError as exc:
                raise ValueError(f"{path.name}: line {number}: {exc}") from exc
            yield row


def compare(
    baseline: Iterable[Mapping[str, object]],
    candidate: Iterable[Mapping[str, object]],
) -> dict[str, object]:
    """Compare ordered records with matching case identifiers and references."""
    before, after = Accumulator(), Accumulator()
    improved = regressed = unchanged = 0
    identity = hashlib.sha256()
    for index, (left, right) in enumerate(zip_longest(baseline, candidate), 1):
        if left is None or right is None:
            raise ValueError("datasets have different record counts")
        case_id = left.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"pair {index}: a nonempty string id is required")
        if case_id != right.get("id"):
            raise ValueError(f"pair {index}: ids differ")
        if left.get("reference") != right.get("reference"):
            raise ValueError(f"pair {index}: references differ")
        identity.update(json.dumps(case_id, ensure_ascii=True).encode())
        identity.update(b"\n")
        old, new = evaluate(left), evaluate(right)
        before.add(old)
        after.add(new)
        if old["exact_match"] is not None and new["exact_match"] is not None:
            change = int(new["exact_match"]) - int(old["exact_match"])
            improved += int(change > 0)
            regressed += int(change < 0)
            unchanged += int(change == 0)
    baseline_summary, candidate_summary = before.summary(), after.summary()
    return {
        "schema_version": 1,
        "pair_count": before.count,
        "ordered_case_id_sha256": identity.hexdigest(),
        "baseline": baseline_summary,
        "candidate": candidate_summary,
        "reference_outcomes": {
            "improved": improved,
            "regressed": regressed,
            "unchanged": unchanged,
            "unscored": before.count - before.references,
        },
    }


def write_report(path: Path, data: str) -> None:
    """Replace output atomically; never leave a partially written report."""
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--candidate", type=Path, help="compare paired JSONL records")
    parser.add_argument("--aggregate-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.candidate and args.aggregate_only:
            raise ValueError("--candidate already produces aggregate results")
        inputs = [args.dataset]
        if args.candidate:
            inputs.append(args.candidate)
        if args.output:
            for path in inputs:
                same_path = args.output.resolve() == path.resolve()
                same_inode = args.output.exists() and args.output.samefile(path)
                if same_path or same_inode:
                    raise ValueError("output must differ from all input datasets")
        if args.candidate:
            result = compare(load_rows(args.dataset), load_rows(args.candidate))
        else:
            result = report(load_rows(args.dataset), aggregate_only=args.aggregate_only)
        serialized = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.output:
            write_report(args.output, serialized)
        else:
            print(serialized, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
