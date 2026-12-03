# DOF Execution-First Model Improvement — Report

> ⚠ **CORRECTION (2026-12-03):** The M-01 conclusions in this report are superseded by `METHODOLOGICAL_CORRECTION.md` in this directory. The expanded experiments are **methodologically inconclusive for independent well-level generalization** (training data from wells 1, 2 overlaps test wells 1, 2). The claim that "B′ dominates at every comparable FAR" is **retracted** — only single-point fixed-threshold evaluation was performed; no operating-point comparison was done. Original content preserved below unchanged.

**Date:** 2026-12-03 · **Mission:** Acquire data, train existing models, demonstrate measurable improvement · **Mode:** execution (no audits)

## Execution summary table

| Model | Dataset | Acquisition | Training | Baseline | Candidate | Result |
| ----- | ------- | ----------- | -------- | -------- | --------- | ------ |
| M-01 3W windowed IsolationForest (anomaly) | Petrobras 3W (official repo, CC BY 4.0) | ✅ 40 new normal instances (25 well-1, 15 well-2), 845 k rows, all 24 existing timestamps excluded (no leakage) | ✅ IF family preserved (`n_estimators=200, contamination="auto", random_state=42`); `f60_300` features; train 8→48 (v1) and 8→38+val-12 (v2); val/test UNTOUCHED, test evaluated once | B′ (prior windowed, same test): **R 7.10 % @ FAR 0.79 %**, inst 2/7 | v1: R 6.96 % @ FAR **73.4 %**, inst 5/7 · v2: R 10.28 % @ FAR **84.3 %**, inst 7/7 | **No improvement** — recall gain is a false-alarm trade-off; dominated by B′ at comparable FAR |
| bearing_fault (LightGBM, CWRU) | CWRU bearing lab data | ⛔ Attempted — loads 0/2/3 preprocessed files not publicly indexed; official CWRU site reorganized (HTTP 404 on direct `.mat` URLs); raw `.mat` re-extraction would break feature-pipeline consistency with the load-1 baseline | Not executed (blocked on data) | acc 96.3 %, macro-F1 96.9 % | N/A | **Blocked — owner download required** |
| rul_turbofan (GBM, C-MAPSS) | NASA C-MAPSS FD001 | FD001 already fully used (100 train engines); cross-FD training risks distribution shift | Not attempted (lower priority) | RMSE 18.17, R² 0.809 | N/A | Out of scope this mission |
| sorush_ql / volve_oil_xgb / others | various | No clear acquirable improvement data; volve metrics empty (no baseline) | Not attempted | sorush R² 0.983 (little headroom) | N/A | Out of scope this mission |

**Categories:** Completed training — 1 (M-01 3W). Verified improvement — 0. No improvement — 1 (M-01 3W). Blocked by missing data — 1 (bearing_fault). Waiting for owner download — 1 (bearing_fault).

## 1. M-01 3W IsolationForest — executed, no improvement

**What changed (single experimental variable):** the normal training pool grew from 8 to 48 instances (v1) — same wells (1, 2), same algorithm family, same `f60_300` features, same 5 %-quantile threshold rule, same untouched val/test split. v2 additionally expanded the val-normal pool (2 → 12) for more robust threshold calibration. Everything else is identical to the established protocol (`dof_m01_3w_refined.py`, functions imported unchanged).

**Held-out test (single evaluation, same 9-anomaly + 2-normal test grid as B′):**

| Variant | Train normal | Recall | FAR | Precision | F1 | Instances detected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B′ baseline (prior windowed, 8 normal) | 8 | 7.10 % | **0.79 %** | 0.965 | 0.132 | 2/7 |
| Original candidate `f60_300` (8 normal) | 8 | 8.63 % | 15.25 % | 0.631 | 0.152 | 5/7 |
| **v1 expanded** (8+40 normal, orig val) | 48 | 6.96 % | **73.4 %** | 0.223 | 0.106 | 5/7 |
| **v2 expanded** (8+30 normal, val 12) | 38 | 10.28 % | **84.3 %** | 0.270 | 0.149 | 7/7 |

**Why it did not improve (root cause, verified):** more training data made the IsolationForest fit a **tighter** normal boundary. The fixed 5 %-quantile threshold (calibrated on val-normal) then flagged the held-out test-normal windows as anomalous — **73–84 % false-alarm rate on test-normal** (B′: 0.79 %). The candidate does detect more faults (v2: 7/7 vs B′ 2/7) and recall rises, but **entirely at a non-comparable, operationally unacceptable false-alarm cost**. This is the same false-alarm-trade-off failure mode identified in the prior audit; more data does not lift it — it worsens it. B′ dominates at any comparable operating point.

**Two justified within-family corrections attempted (both failed at comparable FAR):**
1. v1 — expand training pool only.
2. v2 — expand training pool AND the val-normal pool (robust threshold calibration).

Reproducible (seed 42, re-run identical). No held-out test reuse, no threshold tuning on test, no production artifact modified.

## 2. bearing_fault (LightGBM) — blocked, owner download required

**Current state:** trained on a single preprocessed file `feature_time_48k_2048_load_1.csv` (load 1 / 1 hp only; 2300 samples, 9 time-domain features). Baseline acc 96.3 %, macro-F1 96.9 %; class confusion in Ball (10) and OuterRace (6). Clear improvement path: acquire CWRU loads 0/2/3 (more operating conditions) and retrain for cross-condition generalization.

**Why blocked:** the matching preprocessed files (`feature_time_48k_2048_load_{0,2,3}.csv`) are **not publicly indexed** (GitHub code search: 0 results). The official CWRU site (engineering.case.edu/bearingdatacenter) reorganized — direct `.mat` URLs return HTTP 404; downloads now require a form click. Re-extracting the 9 features from raw `.mat` myself would break feature-pipeline consistency with the existing load-1 baseline (unknown exact segmentation), invalidating the comparison.

**Owner action required (exact source):**
- Official CWRU Bearing Data Center: `https://engineering.case.edu/bearingdatacenter` (download the raw `.mat` files for loads 0 hp, 2 hp, 3 hp — Normal, Inner-Race, Outer-Race (3/6/12 o'clock), Ball at 0.007/0.014/0.021").
- Or provide the matching preprocessed `feature_time_48k_2048_load_{0,2,3}.csv` if available from the original source of the load-1 file.
- Place under `ml/datasets/raw/cwru/`; the existing `preprocess_cwru()` pipeline will then ingest them with no code change.

## 3. Production integrity

All 8 production model artifacts verified **unchanged** (before == after == current SHA-256, recomputed independently):
- `ml/models/anomaly_detection_v1.pkl` (production M-01) — `a02b8ba3e0aa` throughout.
- `dof3w_isoforest{,_windowed}{,_meta,_scaler}.pkl` — all unchanged.
Experimental candidates are staged **separately** under `ml/experiments/m01_3w_expanded/` (clearly marked EXPERIMENTAL — NOT production). No promotion performed (PM decision required).

## 4. Artifacts staged (experiment dir, gitignored raw data not committed)

- `ml/experiments/m01_3w_expanded/dof_m01_3w_expanded.py` — experiment script (imports the preserved pipeline unchanged).
- `ml/experiments/m01_3w_expanded/m01_3w_expanded_metrics.json` (v1) + `m01_3w_expanded_v2val10_metrics.json` (v2) — full metrics, splits, provenance.
- `ml/experiments/m01_3w_expanded/m01_3w_expanded{,_v2val10}_candidate{,_scaler,_meta}.pkl` — experimental candidate artifacts.
- `ml/datasets/external/3w_raw/expanded_acquisition_record.json` — acquisition provenance (source, license, per-file size/sha256/rows).
- `ml/experiments/m01_3w_expanded/SHA256_MANIFEST.json` — checksums.

## 5. Honest conclusion

One model executed end-to-end (acquire → train → measure) with a defined baseline and held-out test: the M-01 3W IsolationForest. The result is a **well-characterized negative** — more normal training data does not yield a comparable-FAR improvement for this model/data; the IsolationForest overfits the larger normal pool and the threshold does not transfer to held-out normal. A second model (bearing_fault) has a clear improvement path but its required data is not acquirable without owner action (official CWRU site reorganized; no public mirror of the matching preprocessed loads). No improvement is claimed that is not backed by a valid same-split, comparable-operating-point comparison. No production artifact was modified.
