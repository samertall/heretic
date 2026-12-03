# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.modellens_eval import compare, evaluate, load_rows, report, write_report


class ModelLensQualityTests(unittest.TestCase):
    def test_normalization_and_repetition(self) -> None:
        result = evaluate({"response": "Hello!\nHELLO.", "reference": "hello! hello."})
        self.assertEqual(result["word_count"], 2)
        self.assertEqual(result["repeated_sentences"], 1)
        self.assertTrue(result["exact_match"])

    def test_summary_stream(self) -> None:
        result = report(
            iter([{"response": ""}, {"response": "Paris", "reference": "Paris"}]),
            aggregate_only=True,
        )
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["empty_count"], 1)
        self.assertEqual(result["exact_match_rate"], 1.0)
        self.assertNotIn("responses", result)

    def test_no_reference(self) -> None:
        self.assertIsNone(report([{"response": "hello"}])["exact_match_rate"])

    def test_invalid_rows(self) -> None:
        for row in ({}, {"response": 1}, {"response": "x", "reference": None}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                evaluate(row)
        with self.assertRaises(ValueError):
            report([])

    def test_comparison(self) -> None:
        baseline = [
            {"id": "1", "response": "London", "reference": "Paris"},
            {"id": "2", "response": "yes", "reference": "yes"},
            {"id": "3", "response": "hello"},
            {"id": "4", "response": "ok", "reference": "ok"},
        ]
        candidate = [
            {"id": "1", "response": "Paris", "reference": "Paris"},
            {"id": "2", "response": "no", "reference": "yes"},
            {"id": "3", "response": "hello"},
            {"id": "4", "response": "ok", "reference": "ok"},
        ]
        result = compare(baseline, candidate)
        self.assertEqual(result["pair_count"], 4)
        self.assertEqual(
            result["reference_outcomes"],
            {"improved": 1, "regressed": 1, "unchanged": 1, "unscored": 1},
        )
        self.assertEqual(result, compare(iter(baseline), iter(candidate)))

    def test_comparison_rejects_mismatch(self) -> None:
        row = {"id": "a", "response": "x", "reference": "x"}
        for candidate in (
            [],
            [{"id": "b", "response": "x", "reference": "x"}],
            [{"id": "a", "response": "x", "reference": "y"}],
        ):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                compare([row], candidate)
        with self.assertRaises(ValueError):
            compare([{"response": "x"}], [{"response": "x"}])
        with self.assertRaises(ValueError):
            compare([], [])

    def test_load_errors_include_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.jsonl"
            for bad in ("{", "[]", '{"response":1}'):
                path.write_text('{"response":"ok"}\n\n' + bad, encoding="utf-8")
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "line 3"):
                    list(load_rows(path))

    def test_atomic_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            write_report(path, "old")
            write_report(path, "new")
            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.jsonl"
            source.write_text('{"response":"Paris"}\n', encoding="utf-8")
            command = [sys.executable, "-m", "scripts.modellens_eval", str(source)]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["count"], 1)
            output = Path(directory) / "report.json"
            subprocess.run([*command, "--output", str(output)], check=True)
            self.assertEqual(json.loads(output.read_text())["count"], 1)
            result = subprocess.run(
                [*command, "--output", str(source)], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(source.read_text(), '{"response":"Paris"}\n')
            if hasattr(os, "link"):
                alias = Path(directory) / "alias.jsonl"
                try:
                    os.link(source, alias)
                except OSError:
                    return
                result = subprocess.run(
                    [*command, "--output", str(alias)], capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 2)
