# ModelLens engineering and evaluation

## Quick start

Run from the repository root with Python 3.10+ (no model weights or third-party packages needed):

```sh
python scripts/modellens_eval.py examples/quality-sample.jsonl --aggregate-only
python scripts/modellens_eval.py examples/baseline.jsonl --candidate examples/candidate.jsonl --output comparison.json
python -m unittest discover -s tests -p 'test_modellens*.py' -v
```

## Data contract

JSON Lines: one object per line, required string response, optional string reference.
Paired comparison also requires a nonempty string id and identical ordered IDs and
references in both inputs. Use unique stable IDs within each dataset; ordering and
uniqueness are responsibilities of the dataset producer. Blank lines are skipped.
The report includes an ordered ID digest, not raw IDs or response content. The digest
is for reproducibility, not anonymization.

## Architecture

Input reader -> schema validation -> pure metrics -> accumulator -> JSON report.

Comparison consumes both streams in lockstep, rejects inconsistent IDs, references and
lengths, and counts exact-match improvements, regressions, unchanged and unscored pairs.
Aggregate-only and comparison modes retain no per-response metrics or dataset content;
memory is proportional to the largest record rather than total record count. Full reports
retain one metric object per row. Sentence splitting is heuristic; word counts are not
token counts. Reports are schema-versioned. The output is written via atomic replacement
on the same filesystem; input overwrite and hardlink aliases are rejected.

## Limitations and responsible usage

Exact match is a narrow task-specific metric, not a measure of truth or safety.
Do not infer overall model quality from response length. Evaluate factuality,
fairness and safety independently with domain-specific benchmarks. Only use data you
are authorized to process. Avoid sensitive identifiers. No uploads occur in this tool.
Report directories must be trusted; concurrent hostile filesystem changes are outside
the threat model. Untrusted huge individual records may consume substantial memory.

## Verification

The dedicated CI workflow runs the independent tests across Python 3.10, 3.12 and
3.14, generates coverage output and executes both sample commands. Upstream model
integration tests remain separate and may require heavyweight dependencies.
No benchmark score or coverage percentage is asserted until measured.
