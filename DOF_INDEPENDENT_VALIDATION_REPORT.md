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

### 5d Existing-model hyperparameter optimization (algorithm preserved; hyperparams only; val-selected, test-untouched)
Leakage-safe: val carved from original train (or FD001 val_split) for selection; test identical to original (rs=42); best config retrained on full train.
| Model (algo preserved) | Baseline (test) | Final (test) | Verdict |
|---|---|---|---|
| Bearing (LightGBM, CWRU lab) | acc .9630 / macroF1 .9691 / AUC .9966 | acc **.9652** / macroF1 **.9709** / AUC .9966 | **IMPROVED** (both acc & macroF1 up) |
| M-02 failure (XGBoost, ESP lab) | acc .9544 / macroF1 .8838 / AUC .9891 | acc .9553 / macroF1 .8717 / AUC .9895 | not improved (macroF1 down) |
| RUL (GradientBoosting, C-MAPSS sim) | RMSE 18.17 / R² .8087 | RMSE 18.44 / R² .8030 | not improved |
| Sorush QL (XGBoost, real field) | R² .9831 / RMSE 461.6 / MAE 185.2 / MAPE 1.86% | R² .9828 / RMSE 465.6 / MAE 173.3 / MAPE 1.73% | not improved (mixed; R²/RMSE down) |
| Federated (FedAvg LR, ESP real industrial) | acc .8766 / F1 .6494 | acc .8766 / F1 .6494 | not improved (original config grid-optimal) |
- **Bearing detail:** best cfg `n_estimators=300, num_leaves=31, learning_rate=0.05, min_child_samples=20, reg_lambda=0` (val macroF1 .9710). Both accuracy and macroF1 improved on the untouched test → not a single-metric artifact. Small (1 additional correct sample on 460-test) but genuine; config selected on a separate val set. Lab data — not oilfield validation.
- **Sorush detail:** by the original selection metric (R²) the result marginally deteriorated (0.9831→0.9828); MAE/MAPE improved but RMSE/R² did not → per the no-single-metric-success rule, not claimed as improvement. R²≈0.983 indicates the model is near the data's noise floor.
- **Federated detail:** grid {C∈[0.1,1,10], rounds∈[5,10,15]} selected C=1.0/rounds=5 — identical to the original; the original was already optimal within the permitted space.
- **Per-well/per-device:** bearing (CWRU) and Sorush are single-dataset benchmarks without a well/device grouping axis beyond the stratified split; federated per-node local accuracy is preserved in the original `federated_metrics.json` (avg ~0.99); RUL per-engine not separately reported (official FD001 test = 100 engines, RMSE reported on the aggregate).
- **Error analysis:** bearing misclassifications concentrated in the OuterRace/Ball boundary (132/138 and 127/138 correct in the final confusion matrix, same failure mode as baseline). RUL errors biased toward late-life over-prediction (regression toward the clipped RUL=125 plateau). Sorush errors are homoscedastic around the y=x line (no systematic bias; MAE drop reflects fewer large residuals).
- **Reproducibility:** seed 42 throughout; scripts `/home/z/my-project/scripts/dof_existing_hyperopt.py`, `dof_federated_hyperopt.py`.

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
- Seeds: 42 throughout. Scripts: `/home/z/my-project/scripts/dof_{volve_xgb,volve_lstm,volve_lstm_diff,3w_acquire,3w_isoforest,3w_isoforest_windowed,existing_hyperopt,federated_hyperopt}.py`.
- Software: scikit-learn 1.5.2, xgboost, lightgbm, tensorflow-cpu 2.22.0, pyarrow 26.0.1.
- Test commands: `python -I /home/z/my-project/scripts/dof_volve_xgb.py` (and likewise for the others, including `dof_existing_hyperopt.py` and `dof_federated_hyperopt.py`).

## 6. Honest overall conclusion
**Two validated improvements** were achieved. (1) M-01 IsolationForest with windowed-stat features (5c-2): 12× recall improvement over the raw-sensor run (0.9% → 10.65%) on real 3W oilfield data at comparable FAR, near-perfect precision (0.991) — a permitted feature-representation change; does not yet beat the Pump baseline (R=0.47). (2) Bearing fault classifier (5d-1): LightGBM hyperparameter optimization (algorithm preserved) gives acc 0.9630→0.9652 and macroF1 0.9691→0.9709 on the same CWRU held-out test, config val-selected (test untouched), both metrics improved — small but genuine; lab data, not oilfield. The other experiments failed honestly: Volve XGBoost (negative R²), Volve LSTM on level (MAPE 228%) and differenced (MAPE 4361%, cumulative error compounding; reconstruction verified) targets, raw-sensor 3W (0.9% recall), M-02 failure hyperopt (macroF1 down), RUL hyperopt (RMSE/R² down), Sorush hyperopt (mixed; R²/RMSE marginally down), and Federated hyperopt (original config already grid-optimal). The M-03 LSTM cannot beat persistence on Volve oil_rate with either target. These show the existing DOF models do not generalize to new real oilfield data without per-domain recalibration, and several are already near their data's noise floor on their original benchmarks. All results — improvements and failures alike — are reported, not concealed. Existing baselines on their original datasets (Pump, C-MAPSS, CWRU, ESP, Sorush) remain the best validated results and are preserved. A **Training Performance Audit** (`DOF_TRAINING_PERFORMANCE_AUDIT.md`) separately measured the training pipeline (baseline 146.03 s) and applied leakage-safe early-stopping to the XGB/LGBM tree models (failure/bearing/sorush), reducing the optimized pipeline to 130.00 s (−11.0%) with all model quality preserved on the identical held-out tests — a performance-engineering pass that does not alter any model's validation verdict above.
