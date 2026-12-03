# ModelLens AI evaluation guide

This independently added utility reports descriptive metrics for existing model responses. No GPU, model downloads, additional packages, or credentials are required. Python 3.10+ is sufficient.

From the repository root:

```sh
python scripts/modellens_eval.py examples/quality-sample.jsonl --output quality-report.json
python -m unittest discover -s tests -p test_modellens_eval.py
```

Each JSONL line must contain a string `response` and may contain a string `reference`. Blank lines are ignored. The tool validates input and returns per-response results plus aggregate metrics. Text is processed locally; raw responses are not included in the report.

Metrics:
- Word count: whitespace-delimited words, not model tokens.
- Repeated sentences: repeated normalized sentence fragments, split on punctuation or newlines; a heuristic, not a semantic duplicate detector.
- Empty response count: responses containing only whitespace.
- Exact match: case-insensitive, whitespace-normalized comparison; only records with references are scored.

Compare reports from the same task dataset and sampling settings. These metrics are descriptive and cannot establish factual accuracy, helpfulness, safety, or overall model quality. Evaluate those separately using domain-specific human review and appropriate benchmarks. The utility does not alter models or their behavior.

## Provenance

Added in the ModelLens AI derivative maintained by Samer Tallauze on 2026-12-03. Original Heretic source remains under AGPL-3.0-or-later.
