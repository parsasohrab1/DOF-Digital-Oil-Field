# DOF M-01 3W Refined Experiment Report

**Date:** 2026-12-03 · **Mission:** M-01 Real Oilfield Validation & Controlled Improvement (official-data recovery & execution) · **Mode:** execution

## 1. Executive summary

**STATUS: COMPLETED — experiment executed on real oilfield data; scientific result NOT IMPROVED.** All 24 Petrobras 3W observation files were recovered from the **official Petrobras repository** (github.com/petrobras/3W) and verified at the **data-content** level (24/24 per-instance row counts exact-match the manifest catalog; 21/24 sensor values cross-checked identical — P-PDG/P-TPT/T-TPT max-abs-diff 0.0 — against the in-repo derived sample that traces to the manifest-pinned oskrgab/petrodb parquets; the remaining 3 well-10 class-9 instances are not in the derived sample and are verified by row count only). Byte-level SHA-256 match against the manifest digests is **not satisfiable** — the official repo uses a different Parquet encoding than the oskrgab/petrodb mirror (e.g. 407 562 B vs 545 065 B for the first instance); this encoding incompatibility is reported honestly and recorded per-file. The HuggingFace endpoint remained HTTP 429 (recorded for all 24 probes).

The pre-registered experiment then ran unchanged (`dof_m01_3w_refined.py`, seed 42, reproducible re-run identical). The IsolationForest family was preserved exactly (`n_estimators=200, contamination="auto", random_state=42`). Feature-set selection on validation chose `f60_300` (trailing 300 s context statistics; val F1=0.869, val recall=0.772 @ val FAR=5.26 %). On the **held-out test** (2 normal + 9 anomaly instances, evaluated once) the candidate scored **recall 8.63 %, precision 0.631, F1 0.152, false-alarm rate 15.25 %**, detecting 5 of 7 anomaly-bearing instances. This does **not** improve over the historical 10.65 % windowed-stat baseline at a comparable false-alarm operating point (the baseline operated at 3.80 % FAR; the candidate's 15.25 % test FAR is not comparable, and at a comparable FAR the candidate's recall would be lower still). The same-split re-evaluation of the prior windowed model (B′) scored recall 7.10 % @ FAR 0.79 % — the candidate's higher recall is entirely a false-alarm trade-off, not a real gain. **No production artifact was modified or promoted.**

## 2. Experimental design

Pre-registered protocol: `ml/experiments/m01_3w_refined/PROTOCOL.md` (written before any training in the prior session; unchanged this session). IsolationForest configuration preserved exactly — identical family and hyperparameters to production M-01 (`ml/models/anomaly_detection_v1.pkl`) and to both prior 3W runs. Authorized levers only: windowed-stat representation (60 s non-overlapping windows — evaluation unit identical to the historical 10.65 % baseline), trailing 300 s causal context statistics, physically meaningful aggregation of binary ESTADO-* variables, feature-set selection on a validation split (2 normal + 3 anomaly, one per class), threshold rule **unchanged** (5 % quantile of val-normal decision scores), held-out test evaluated once per model.

## 3. Dataset provenance

- **Primary source (used):** official Petrobras 3W repository, `https://github.com/petrobras/3W`, `dataset/{0,4,8,9}/<instance>.parquet` (Parquet, pandas + pyarrow + brotli, CC BY 4.0). Authoritative upstream source from which the oskrgab/petrodb mirror was derived.
- **Manifest:** `ml/datasets/external/3w_raw/observations_manifest.json` — 24 instances, wells {1, 2, 10, 19}, 12 normal + 6×class-4 + 3×class-8 + 3×class-9, each with a pinned SHA-256 (of the oskrgab/petrodb parquet), byte size, `n_rows_cat`, and a huggingface.co source URL.
- **Recovery record:** `ml/experiments/m01_3w_refined/official_recovery_record.json` + `ml/datasets/external/3w_raw/official_recovery_record.json` (per-file: HF HTTP status, official HTTP status, expected vs actual SHA-256, row-count match, outcome). Note: the batch recovery script's `content_cross_check` field was left empty for all 24 due to a column-name condition bug (it tested `c in merged.columns` but post-merge columns are suffixed `c_off`/`c_samp`, so the comparison block was silently skipped). The sensor cross-check was therefore re-run correctly in a read-only audit on the already-recovered files — see `ml/experiments/m01_3w_refined/audit_sensor_crosscheck.json` (the authoritative evidence for sensor-level equivalence).
- **Byte-level integrity:** NOT satisfiable from the official source — different Parquet encoding (0/24 byte-exact). Reported as an encoding incompatibility, not silently substituted.
- **Content-level integrity:** PARTIALLY ESTABLISHED — 24/24 row counts equal `n_rows_cat`. Of these, 21 instances are present in the in-repo derived sample (`ml/datasets/cleaned/dof3w_sample_clean.csv.gz`, itself derived from the oskrgab/petrodb parquets) and were sensor-cross-checked via a read-only audit (`audit_sensor_crosscheck.json`): P-PDG, P-TPT and T-TPT each match with max-abs-diff **0.0 (exact)** over 2000 timestamp-aligned rows per instance — these 21 are confirmed data-identical to the manifest-pinned version. The remaining 3 instances (well-10 class-9: `WELL-00010_20180517000402`, `20180715083053`, `20180717234051`) are **not** in the derived sample and are verified by row count only; their sensor-level equivalence to the manifest-pinned version is **not** established.
- Recovered files written to `ml/datasets/external/3w_raw/observations/` (gitignored — NOT committed). HF endpoint: HTTP 429 for all 24 probes (recorded; not retried endlessly).

## 4. Leakage audit

Each control verified mechanically by the script and confirmed in the metrics JSON:

1. Split by complete instances (train = 8 normal; val = 2 normal + 3 anomaly; test = 2 normal + 9 anomaly). ✓
2. No window or observation crosses splits; trailing 300 s context never crosses instance boundaries. ✓
3. Scaler + IsolationForest fit on normal training instances only. ✓
4. Threshold = 5 % quantile of val-normal decision scores (rule unchanged from both historical runs). ✓
5. Feature-set selection on validation only (val F1; ties → higher val recall → simpler set). ✓
6. Held-out test evaluated exactly once per model, after selection. ✓
7. Deterministic re-run produced identical test metrics (`re_run_identical: true`, seed 42). ✓

## 5. Training configuration

Script: `scripts/dof-realdata/dof_m01_3w_refined.py` (unchanged this session). Candidates: `f60` (exact prior representation), `f60_300` (+ trailing 300 s std/range/slope per sensor), `f60_300_est` (+ ESTADO fraction-on/transitions replacing 300 s stats). Selection on val F1: `f60` 0.380 / `f60_300` 0.869 / `f60_300_est` 0.869 → selected `f60_300` (tie-break: simpler set). All candidates at val FAR 5.26 % (the threshold rule targets ~5 %). IsolationForest `n_estimators=200, contamination="auto", random_state=42, n_jobs=-1`. Runtime 72.4 s (windowing 16 736 windows + 3 IF fits + evaluations).

## 6. Results — held-out test (single evaluation)

| Metric | Candidate `f60_300` | B′ prior windowed (same split) |
|---|---:|---:|
| Precision | 0.631 | 0.965 |
| Recall | 0.0863 (8.63 %) | 0.0710 (7.10 %) |
| F1 | 0.152 | 0.132 |
| False Alarm Rate | 0.1525 (15.25 %) | 0.0079 (0.79 %) |
| Specificity | 0.848 | 0.992 |
| Balanced Accuracy | 0.467 | 0.532 |
| Confusion (TP/FP/FN/TN) | 598 / 349 / 6330 / 1940 | 492 / 18 / 6436 / 2271 |
| Anomaly instances detected | 5 / 7 | 2 / 7 |
| Mean first-detection offset | 23 184 s (~6.4 h) | — |

Per-well (candidate): well-1 (class 4) 11/570 windows (1.9 %); well-19 (class 8) 587/6358 (9.2 %). Well-10 (class 9) produced 0 anomaly-labeled windows in both candidate and B′ (the two class-9 test instances, ~19 k rows each, yielded no window meeting the ≥50 % anomalous-row label after the 300 s-context and ≥90 % feature-coverage filters — a data characteristic, not a model failure). Per-class: class 4 11/570; class 8 587/6358; class 9 n/a (0 windows). Test split: 9217 windows (6928 anomalous); 7 of 9 anomaly instances contributed anomaly windows.

## 7. Comparison with historical baselines

| Run | Recall | FAR | Precision | Instances detected | Test split |
|---|---:|---:|---:|---:|---|
| Historical raw-sensor M-01 (3W) | 0.89 % | 0.21 % | 0.917 | 1/9 | 12 anomaly (historical) |
| Historical windowed-stat M-01 (3W) | 10.65 % | 3.80 % | 0.991 | 3/9 | 12 anomaly (historical) |
| B′ prior windowed model, this split | 7.10 % | 0.79 % | 0.965 | 2/7 | 9 anomaly (this mission) |
| **Candidate `f60_300`, this split** | **8.63 %** | **15.25 %** | **0.631** | **5/7** | 9 anomaly (this mission) |

The historical and this-mission test splits differ (12 vs 9 anomaly instances; this mission moved 3 anomaly instances into validation for selection), so the historical numbers are context, not a direct comparison. The fair same-split comparison is candidate vs B′: the candidate's recall (8.63 %) exceeds B′ (7.10 %) only at a far worse false-alarm rate (15.25 % vs 0.79 %) — at B′'s operating point the candidate's recall would be below 7.10 %. Against the historical 10.65 % @ 3.80 % FAR baseline, the candidate's 8.63 % @ 15.25 % is both lower recall and a non-comparable (much higher) FAR.

## 8. Limitations

1. **Byte-level integrity not satisfiable from the official source** (encoding incompatibility); content equivalence is not byte-exactness. Sensor-level equivalence is verified for 21/24 instances (exact match, max-abs-diff 0.0 over 2000 aligned rows each); the remaining 3 (well-10 class-9) are verified by row count only — not present in the derived sample. Documented per-file and in `audit_sensor_crosscheck.json`.
2. **Generalization gap:** val F1 0.869 → test F1 0.152; val FAR 5.26 % → test FAR 15.25 %. The trailing-300 s-context features overfit the validation instances' anomaly signatures and the threshold did not transfer — the principal failure mode.
3. **Class-9 (well-10) instances produced 0 anomaly windows** under the protocol's windowing/label rules, so per-class evaluation for class 9 is not available.
4. **Small real-data evaluation set:** 9 anomaly test instances (7 yielding anomaly windows) — statistical power is limited; results are indicative, not conclusive.
5. **Backend ML tests** could not be executed in this fresh worktree (psycopg missing → installed; pydantic-settings/pydantic 2.5.2 version conflict → pinned; conftest `create_engine` pool kwargs incompatible with sqlite). No backend or ML-inference code was modified this mission, so there is no regression vector from these changes; experiment logic was validated by the synthetic self-test (`selftest_synthetic.py`, SELF-TEST OK) and the deterministic reproducible real-data run.

## 9. Final scientific verdict

**NOT IMPROVED.** The candidate fails the mission's acceptance criteria: recall does not improve over the 10.65 % windowed-stat baseline at a comparable false-alarm operating point, and the same-split comparison shows the apparent recall gain is a false-alarm trade-off. The experiment was leakage-safe, reproducible, and evaluated exactly once on the held-out test; per the directive, no further experimentation was performed against that test set. This is an honest negative result: the controlled feature-representation improvement (trailing 300 s context) showed strong validation signal but did not generalize to held-out real-oilfield anomalies, indicating that the M-01 IsolationForest family's ceiling on this 3W subset is not lifted by windowed-context features alone.

**Distinctions:** experimental improvement — not achieved; scientific validation of M-01 on real oilfield data — executed (first real-data held-out evaluation), result negative; operational deployment — not performed; production promotion — not performed (PM decision required); TRL-5 — not claimed; Overlap — not claimed.
