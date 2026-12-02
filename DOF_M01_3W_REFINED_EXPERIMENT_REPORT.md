# DOF M-01 3W Refined Experiment Report

**Date:** 2026-12-02 · **Mission:** M-01 Real Oilfield Validation & Controlled Improvement · **Mode:** execution (PM-authorized single experiment)

## 1. Executive summary

**STATUS: PARTIALLY COMPLETED — experiment BLOCKED at data acquisition.** No training, no evaluation, no candidate artifact was produced. The existing Petrobras 3W observation files are **absent from this environment** (the repository contains only the verified metadata: `observations_manifest.json` with per-file SHA-256, the `instances/wells/event_types` catalogs, and a 21-instance/3-well derived sample that is scientifically inadequate — it contains **zero anomalous rows for the class-8 instances and none of the three class-9 instances**). Restoration of the exact 24 verified files from their pinned source URLs was attempted for **~2 hours** and was rejected throughout by **HTTP 429 (Too Many Requests)** from huggingface.co — the rate limit persisted through exponential backoff (90 s→600 s), global retry rounds, an 18-minute zero-request cooldown, User-Agent changes, the hf-mirror.com proxy, and the datasets-server export path (same resolve limiter). Per the mission rule — *"If the existing data cannot be read or verified, stop and report the exact blocker"* — the experiment was stopped **before** touching any model or dataset, with zero impact on production.

Everything preparatory was completed to a run-ready state: pre-registered protocol, reproducible experiment script (logic self-tested end-to-end on synthetic data), baseline verification, production-integrity hashes, and a one-command restore script. A follow-up session can execute the experiment in minutes once the rate limit clears (`python -I scripts/dof-realdata/dof_3w_restore_verify.py && python -I scripts/dof-realdata/dof_m01_3w_refined.py`).

## 2. Experimental design (pre-registered, not executed)

`ml/experiments/m01_3w_refined/PROTOCOL.md` — written **before** any training/evaluation. IsolationForest configuration preserved exactly (`n_estimators=200, contamination="auto", random_state=42`, same family and config as production M-01 and both prior 3W runs). Only authorized levers: windowed-stat representation (60 s windows, non-overlapping — evaluation unit identical to the historical 10.65 % baseline), trailing 300 s causal context statistics, physically meaningful aggregation of binary ESTADO-* variables (fraction-on, transition count), feature-set selection on a validation split (2 normal + 3 anomaly, one per class), threshold rule **unchanged** (5 % quantile of val-normal decision scores), held-out test (2 normal + 9 anomaly: 5×c4, 2×c8, 2×c9) evaluated **once** per model, plus a same-split re-evaluation of the prior windowed model for a fair comparison.

## 3. Dataset provenance

- `ml/datasets/external/3w_raw/observations_manifest.json` (committed): 24 instances — wells {1, 2, 10, 19}, 12 normal + 6×class-4 + 3×class-8 + 3×class-9, with per-file SHA-256, byte size, and pinned source URLs (huggingface.co/oskrgab/petrodb, CC BY 4.0). This matches the mission inventory exactly.
- Raw observation parquets: **not present** in this environment. The prior experiments ran from an external checkout (`/home/z/my-project/dof-work`, since recycled). In-repo alternatives checked and ruled out: `ml/datasets/cleaned/dof3w_sample_clean.csv.gz` (21 instances, 3 wells; class-8 instances contain 0 anomalous rows; class-9 instances absent — cannot support per-class evaluation or baseline comparison), `recovery/DOF_recovery_backup.zip` (no 3W content), `recovery_backup/` archives (CMapss/CWRU/pump-sensor only), `/home/z/my-project/work` (no 3W).
- Restoration script: `scripts/dof-realdata/dof_3w_restore_verify.py` — downloads each manifest-pinned URL and **rejects any byte mismatch** (SHA-256 + size), then re-verifies all 24 files and records per-instance row/label ground truth to `restore_verification.json`. Evidence of the blocked attempts: `ml/experiments/m01_3w_refined/restore_attempts_evidence.log` (all 429).

## 4. Leakage audit

Not applicable (no run). The protocol enforces: instance-level splits; no window or observation crosses splits; scaler + IsolationForest fit on normal training instances only; threshold calibrated on validation only (rule unchanged from both historical runs); feature/parameter selection on validation only; held-out test evaluated exactly once after selection; trailing context windows never cross instance boundaries. The experiment script implements each check mechanically.

## 5. Training configuration

Implemented in `scripts/dof-realdata/dof_m01_3w_refined.py` (compiles; logic validated end-to-end on a synthetic fixture: windowing with full-context rule, featurization incl. ESTADO aggregation, split construction, training, threshold calibration, and the full metric/audit output — `scripts/m01_selftest.py`, SELF-TEST OK). **Never executed on real data** (blocker above). Deterministic seed 42; candidates: `f60` (exact prior representation), `f60_300` (+ trailing 300 s std/range/slope), `f60_300_est` (+ ESTADO fraction-on/transitions replacing 300 s stats).

## 6. Results

**None.** No metric was produced, and no number is reported or claimed. Historical baselines verified from committed artifacts only (`ml/evaluation/dof3w_isoforest_metrics.json`, `dof3w_isoforest_windowed_metrics.json`): raw-sensor recall 0.89 % @ FAR 0.21 %; windowed-stat recall 10.65 % @ FAR 3.80 %, precision 0.991, 3/9 anomaly instances, mean delay 3500 s.

## 7. Comparison with historical baselines

Not applicable (no run). The designed comparison (protocol §"Models compared") would evaluate: historical raw-sensor (A, historical numbers), prior windowed model re-evaluated on this mission's test windows with its own scaler + threshold (B′, same-split baseline), and the selected candidate (C). No comparison table is published without a held-out run.

## 8. Limitations

1. **Blocker (exact):** huggingface.co resolve endpoint returned HTTP 429 for every request from this environment for ~2 hours (11:22–13:10+ UTC), including after an 18-minute silent cooldown — IP-level anonymous rate limit; no `Retry-After` header; applies to canonical URLs, `refs/convert/parquet` export URLs, and hf-mirror.com; datasets-server row API is not a byte-verifiable substitute.
2. The dataset must be restored byte-exactly (SHA-256-verified) before any training; the derived sample cannot substitute (§3).
3. Python 3.12 environment note (carried from the previous mission): `pyarrow` was installed (26.0.1) as the minimum necessary dependency, per mission authorization.

## 9. Final scientific verdict

**INCONCLUSIVE — no experiment ran.** No claim of improvement, validation, or recall change is made. Production M-01 remains untouched and is in no way affected. The mission is execution-ready: with network access to huggingface.co restored, the sequence is:

```bash
python -I scripts/dof-realdata/dof_3w_restore_verify.py   # restore + SHA-256 verify all 24 files
python -I scripts/dof-realdata/dof_m01_3w_refined.py      # run the pre-registered experiment
```

Both scripts are deterministic (seed 42) and self-tested; results would land in `ml/experiments/m01_3w_refined/` (metrics JSON, candidate artifacts + SHA manifest) without touching `ml/models/`.
