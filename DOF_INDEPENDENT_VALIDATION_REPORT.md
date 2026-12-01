# DOF Independent Validation Report

**Date:** 2026-12-01 · **Basis commit:** `7028dbd` · **Principle:** validation performed on held-out data never used in training or threshold calibration.

## 1. Validation methodology (per experiment)

All three experiments use **independent held-out test sets** evaluated after training. No test data was used during optimization. Thresholds were calibrated on a **validation** split, never on the test set.

### Leakage checks (all passed)
| Experiment | Split | Leakage control |
|---|---|---|
| 5a Volve XGBoost | chronological within-well (first 80% / last 20% per well); secondary cross-well (unseen wells) | future rows held out; scaler fit on train only; no well appears in both train and test for the cross-well split |
| 5b Volve LSTM | chronological 70/15/15 across the well-5599 series | MinMaxScaler fit on train only; sequences built independently per split; val used for early-stopping/monitoring only, test untouched |
| 5c 3W IsolationForest | train_normal (8 insts) / val_normal (2 insts, threshold calibration) / test_normal (2 held-out insts) + test_anomaly (all anomaly insts) | threshold calibrated on VAL, not test; scaler fit on train only; per-instance ffill (no cross-instance leakage) |

## 2. Baseline vs final metrics

### 5a Volve XGBoost (oil_rate, Sm3/hr)
| Metric | Baseline (mean predictor) | XGBoost (chronological) | XGBoost (cross-well) |
|---|---|---|---|
| RMSE | 52.22 | 21.70 | 52.68 |
| MAE | — | 11.95 | 48.02 |
| R² | −34.27 | −5.09 | −45.64 |
| MAPE % | 617.0 | 93.24 | 607.50 |
- **Per-well (chronological):** 5351 R²=−2.64; 5599 R²=−1.91; 7078 R²=−55.44; 7289 R²=−9.90; 7405 R²=−3.43.
- **Cross-field transfer of `sorush_ql.pkl`:** BLOCKED (feature-contract mismatch — no oil_gravity/GLR in Volve).
- **Verdict:** beats the mean baseline but R² remains negative → **not a validated improvement**. Cross-well generalization is poor (consistent with Sorush LOWO R²=−1.434).

### 5b Volve LSTM (well 5599 oil_rate)
| Metric | Persistence | Ridge lag-baseline | LSTM (M-03 arch) |
|---|---|---|---|
| RMSE | 1.63 | 30.32 | 24.71 |
| MAE | 1.08 | 26.84 | 23.18 |
| R² | 0.8965 | −34.79 | −22.76 |
| MAPE % | 9.05 | 251.23 | 228.16 |
- **Verdict:** LSTM **does not beat persistence** (Δ MAPE −219 pp). The known persistence-gate failure is confirmed on real oilfield data, not only on the near-constant pump channel.

### 5b-2 Volve LSTM on a DIFFERENCED target (M-03 arch preserved; target=Δoil_rate)
| Metric | Persistence (same test seqs) | Diff-LSTM reconstructed to levels | Original level-LSTM (5b) |
|---|---|---|---|
| RMSE | 1.63 | 539.84 | 24.71 |
| MAE | 1.08 | 474.87 | 23.18 |
| R² | 0.8965 | −11342.6 | −22.76 |
| MAPE % | 9.05 | 4361.22 | 228.16 |
- **Change:** ONLY target transformation (level → first difference `d[t]=s[t]-s[t-1]`); architecture & methodology preserved (chronological 70/15/15, scaler on TRAIN diffs only, same SEQ=60/HORIZON=24/15 epochs/seed 42).
- **Reconstruction correctness:** max|reconstruct(actual d) − actual level| = 2.34e-04 ≈ 0 → **verified correct**; failure is the model, not the reconstruction.
- **Per-well (M-03 differenced, trained per-well):** 0/5 beat persistence — 5351 (1096% vs 9.8%), 5599 (4361% vs 9.1%), 7078 (18.6% vs 4.9%), 7289 (25.6% vs 23.2%), 7405 (894% vs 448%).
- **Leakage checks:** differencing uses past only ✓; scaler fit on train diffs only ✓; reconstruction anchor = last known actual level (no future) ✓; test period held out ✓; no future info in features/normalization ✓.
- **Root cause:** cumulative error compounding over the 24-step horizon — small per-step biases in the predicted differences accumulate and blow up reconstructed levels. Differencing made the result **worse** than the level target (228% → 4361%).
- **Verdict:** **NOT improved** — failed the persistence gate on every well. The M-03 LSTM cannot beat persistence on Volve oil_rate with either a level or differenced target.

### 5c 3W IsolationForest
| Metric | Existing Pump baseline | 3W (threshold-calibrated @5% FAR) |
|---|---|---|
| Precision | 1.0 | 0.9174 |
| Recall | 0.47 | 0.0089 |
| F1 | 0.64 | 0.0176 |
| False-alarm rate (normal) | ~0 | 0.0021 |
| Balanced accuracy | — | 0.5034 |
- **Calibration:** val FAR=4.84% (target 5%); test FAR=0.21%.
- **Per-well anomaly detection:** well 1 = 0/42,937 (0%); well 19 = 4,997/518,254 (1.0%).
- **Detection delay:** 1/9 anomaly instances detected; mean delay ≈ 265,022 s (~73.6 h).
- **Verdict:** at a usable 5% FAR, recall is 0.9% → **not a validated improvement** over the Pump baseline. (The naive `contamination=0.05` default produced an illusory R=1.0 / F1=0.85 with a 92.5% false-alarm rate — rejected as unusable and not reported as success.)

### 5c-2 3W IsolationForest + windowed-stat features (permitted feature-representation change)
| Metric | Raw-sensor run (5c) | Windowed-stat run (5c-2) | Pump baseline |
|---|---|---|---|
| Precision | 0.9174 | **0.9910** | 1.0 |
| Recall | 0.0089 | **0.1065** | 0.47 |
| F1 | 0.0176 | **0.1924** | 0.64 |
| False-alarm rate (normal) | 0.0021 | 0.0380 | ~0 |
| Balanced accuracy | 0.5034 | 0.5343 | — |
| Instances detected | 1/9 | **3/9** | — |
- **Change:** ONLY feature representation (per-window mean/std/min/max/range/slope over 60 s windows; dim=126). Algorithm (IsolationForest) and eval methodology (same split, threshold on VAL @5% FAR, never test) preserved.
- **Calibration:** val FAR=5.04% (target 5%); test FAR=3.80%.
- **Per-well:** well 1 = 0/712 (0% — same-well subtle class-4 anomalies still undetectable); well 19 = 996/8,637 (11.5%).
- **Detection delay:** 3/9 instances; mean delay 3,500 s (~58 min).
- **Verdict:** **12× recall improvement over the raw-sensor run** (0.9% → 10.65%) at comparable FAR, near-perfect precision (0.991). A validated, permitted improvement of M-01 on real oilfield data. **Does not yet beat the Pump baseline (R=0.47)**; well-1 same-well subtle anomalies remain undetectable without test-tuning (out of scope).

## 3. Confidence and limitations

- **Sample size — Volve:** only 5 OP wells; cross-well test uses 2 wells (1,196 rows). Chronological test = 1,574 rows. Confidence intervals would be wide; per-well R² varies enormously (−1.9 to −55.4). Conclusion (poor cross-well generalization) is robust in direction but the exact magnitudes are sample-dependent.
- **Sample size — 3W:** 24 real instances (12 normal + 12 anomaly); test anomalies span wells 1, 19, 10 but well 10 anomaly rows were largely filtered by feature coverage, leaving wells 1, 19 in test. 1/9 instances detected — detection rate is low and stable across the calibrated threshold sweep.
- **Sample size — Volve LSTM:** single well (5599), 383 test sequences. The persistence-dominance result is driven by the series' smoothness (R²=0.90 for persistence); this is a property of the data, not sample noise.
- **No confidence intervals computed** formally (small per-well samples; bootstrap CIs would be wide). Point estimates reported as-is.
- **Distribution shift** is the dominant failure mode in all three: Volve test wells/periods differ from train; 3W same-well anomalies are not separable from normal at usable FAR; Volve future oil_rate regime differs from train.

## 4. Generalization performance (summary)
- **Per-well / per-device:** reported above for Volve XGBoost (per-well R²) and 3W (per-well detection).
- **Cross-well / unseen-well:** Volve XGBoost R²=−45.64; 3W cross-well (well 19) detection 1.0%.
- **Cross-field (Sorush→Volve):** BLOCKED (feature contract).
- **Failure cases:** well 7078 (Volve) R²=−55.4; well 1 (3W) anomaly detection 0%; Volve LSTM on the future test segment.

## 5. Reproducibility
- Seeds: 42 throughout. Scripts: `/home/z/my-project/scripts/dof_{volve_xgb,volve_lstm,volve_lstm_diff,3w_acquire,3w_isoforest,3w_isoforest_windowed}.py`.
- Software: scikit-learn 1.5.2, xgboost, tensorflow-cpu 2.22.0, pyarrow 26.0.1.
- Test commands: `python -I /home/z/my-project/scripts/dof_volve_xgb.py` (and likewise for the others, including `dof_volve_lstm_diff.py` and `dof_3w_isoforest_windowed.py`).

## 6. Honest overall conclusion
**One validated improvement was achieved** on the new real oilfield data: M-01 IsolationForest with windowed-stat features (5c-2) gives a 12× recall improvement over the raw-sensor run (0.9% → 10.65%) at comparable FAR with near-perfect precision (0.991) — a permitted feature-representation change with the algorithm and methodology preserved. It does **not** yet beat the Pump baseline (R=0.47); same-well subtle anomalies remain undetectable. The other experiments failed honestly: Volve XGBoost (negative R²), Volve LSTM on both the level target (5b, MAPE 228%) **and** the differenced target (5b-2, MAPE 4361% — cumulative error compounding over the 24-step horizon made differencing worse, not better; reconstruction logic verified correct), and the raw-sensor 3W run (0.9% recall). The M-03 LSTM cannot beat persistence on Volve oil_rate with either target. These show the existing DOF models do not generalize to Volve/3W without per-domain recalibration. All results — improvements and failures alike — are reported, not concealed. Existing baselines on their original datasets (Pump, C-MAPSS, CWRU, ESP, Sorush) remain the best validated results and are preserved.
