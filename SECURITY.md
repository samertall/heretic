# Security policy

## Scope

The independent ModelLens evaluator is a local offline tool; inherited Heretic functionality has not undergone a new security audit. Review upstream dependencies and model licenses before use.

## Reporting

Use GitHub private vulnerability reporting if available for this repository. Otherwise contact the maintainer via https://samertall.com without disclosing exploit details publicly. Include affected commit, reproduction steps, impact and suggested mitigation. Do not include credentials, private data or unnecessary model artifacts. There is no guaranteed response SLA.

## Operational controls

Use trusted input and output directories; restrict access to private datasets and reports. Do not execute untrusted model code or install unknown packages. The independent evaluator requires only Python's standard library. CI uses read-only repository permissions. Report generation rejects input/output aliases and uses atomic replacement.
