# SPDX-License-Identifier: AGPL-3.0-or-later
import unittest

from scripts.modellens_eval import evaluate, report


class ModelLensEvaluationTests(unittest.TestCase):
    def test_repetition_and_exact_match(self) -> None:
        result = evaluate({"response": "Hello. Hello.", "reference": "hello. hello."})
        self.assertEqual(result["word_count"], 2)
        self.assertEqual(result["repeated_sentences"], 1)
        self.assertTrue(result["exact_match"])

    def test_optional_reference(self) -> None:
        result = report([{"response": "Paris"}, {"response": ""}])
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["empty_count"], 1)
        self.assertIsNone(result["exact_match_rate"])

    def test_reference_coverage(self) -> None:
        result = report(
            [
                {"response": "Paris", "reference": " paris "},
                {"response": "London", "reference": "Paris"},
                {"response": "Unknown"},
            ]
        )
        self.assertEqual(result["reference_count"], 2)
        self.assertEqual(result["exact_match_rate"], 0.5)

    def test_invalid_data(self) -> None:
        for row in ({}, {"response": 12}, {"response": "x", "reference": None}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                evaluate(row)
        with self.assertRaises(ValueError):
            report([])
