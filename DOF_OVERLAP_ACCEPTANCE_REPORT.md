# DOF Overlap Acceptance Report

**Date:** 2026-12-01 · **Basis commit:** `7028dbd`

## Acceptance criterion (as stated by the project manager)
`Overlap > 80%`

## Search for the authoritative Overlap specification

A full-text search of the repository at `7028dbd` was performed:
- `grep -rniE "overlap" --include="*.md" --include="*.py" --include="*.json" --include="*.txt" --include="*.yml"` → **0 matches** (the word "overlap" does not appear anywhere in the repository, in any case).
- `grep -rniE "80%|acceptance|coverage"` → matches exist but **none define an "Overlap" criterion**. The "80%" occurrences are: audit-log retention (500 MB/day, 80% Elasticsearch), CPU usage thresholds (0.80), buffer-usage alerts, and code-coverage thresholds (85% / 60% / 90%). None is the DOF Overlap formula.

## Status

```
BLOCKED — Official Overlap specification required
```

The official DOF Overlap formula has **not** been established in any available project evidence (repository source, docs, configs, reports, or historical artifacts at `7028dbd` or its ancestors `b19001b`, `490b3f9`, `19a9d9a`, `feb8ce7`).

## What was NOT done (prohibited substitutions)
- Accuracy, F1, IoU, or ordinary test/data coverage were **not** substituted for the Overlap criterion.
- The 80% acceptance threshold was **not** claimed to be satisfied.
- No formula was invented.

## Ordinary test/data coverage (reported separately, NOT the Overlap criterion)
For transparency only — these are ordinary coverage figures, **not** the Overlap metric:
- Existing unit-test coverage gate: `pytest.ini --cov-fail-under=60` (per `docs/TESTING.md`).
- This session's new-model test-set coverage: Volve XGBoost chronological test = 1,574 rows (20% holdout per well); Volve LSTM test = 383 sequences (15%); 3W IsolationForest test = 771,745 labeled rows across 3 wells (held-out normal + all anomaly instances).

## Required to unblock
The project manager must provide the authoritative DOF Overlap definition (formula, inputs, scope) before the 80% acceptance criterion can be evaluated. Until then, Overlap acceptance remains BLOCKED and is excluded from any "ready" claim.
