# DOF Model Training Results

**Date:** 2026-12-01 · **Basis commit:** `7028dbd` · **Branch:** `parsa` (worktree `parsa-dev`)
**Rule honored:** only existing algorithms retrained; no new algorithms or architectures; original artifacts preserved; new artifacts saved under NEW names.

## Summary verdict

Three existing-model training experiments were executed on newly acquired real oilfield data, plus one permitted feature-representation improvement (5c-2) and a hyperparameter-optimization cycle (5d) over the remaining existing models. The first three did **not** improve over their existing baselines; the 5c-2 windowed-feature variant achieved a **measurable 12× recall improvement** of M-01 on real 3W oilfield data (over the raw-sensor run), though it still does not beat the Pump baseline; the 5d cycle produced one further improvement — **bearing fault classification (LightGBM hyperparameter optimization)**. All results are reported honestly, including failures. The overall finding stands: the existing DOF models do **not** generalize to the new real oilfield datasets without per-domain recalibration, which directly informs the TRL-5 assessment. A separate **Training Performance Audit** (see `DOF_TRAINING_PERFORMANCE_AUDIT.md`) measured the full training pipeline (baseline 146.03 s sequential) and applied safe early-stopping to the XGB/LGBM tree models, reducing the optimized pipeline total to **130.00 s (−11.0%)** with all model quality preserved — a performance-engineering pass that does not change any model architecture, algorithm, or dataset.

| Experiment | Algorithm (preserved) | Dataset | Result vs existing baseline | Verdict |
|---|---|---|---|---|
| 5a Volve oil-rate regression | XGBoost (Sorush-task hyperparams) | Volve daily (real) | chrono R²=−5.09; cross-well R²=−45.64 | NOT improved (negative R²) |
| 5b Volve oil-rate forecast | Keras LSTM (M-03 arch preserved) | Volve well 5599 (real) | LSTM MAPE=228.2% vs persistence MAPE=9.05% | NOT improved (lost to persistence) |
| 5b-2 Volve forecast (differenced target) | Keras LSTM (M-03 arch preserved; target=Δoil_rate) | Volve well 5599 (real) | diff-LSTM MAPE=4361.2% vs persistence 9.05% (0/5 wells); recon check passes | NOT improved (cumulative error compounding) |
| 5c 3W anomaly detection (raw sensors) | IsolationForest (M-01 preserved) | Petrobras 3W subset (real) | recall=0.9% @5% FAR (baseline R=0.47) | NOT improved |
| **5c-2 3W anomaly (windowed-stat features)** | **IsolationForest (M-01 preserved)** | Petrobras 3W subset (real) | **recall=10.65% @3.8% FAR (vs raw-sensor 0.9%); P=0.991; 3/9 insts** | **IMPROVED over raw-sensor (12× recall); not yet over Pump baseline** |
| **5d Bearing (hyperparam-tuned)** | **LightGBM (preserved)** | CWRU (lab) | **acc 0.9630→0.9652, macroF1 0.9691→0.9709 (both up)** | **IMPROVED (val-selected, test untouched)** |
| 5d M-02 failure (hyperparam-tuned) | XGBoost (preserved) | ESP (lab) | macroF1 0.8838→0.8717 (acc 0.9544→0.9553) | NOT improved (macroF1 down) |
| 5d RUL (hyperparam-tuned) | GradientBoosting (preserved) | C-MAPSS (sim) | RMSE 18.17→18.44, R² 0.8087→0.8030 | NOT improved |
| 5d Sorush QL (hyperparam-tuned) | XGBoost (preserved) | Sorush (real field) | R² 0.9831→0.9828, RMSE 461.6→465.6 (MAE 185→173, MAPE 1.86→1.73%) | NOT improved (mixed; R²/RMSE down) |
| 5d Federated (hyperparam-tuned) | FedAvg of LR (preserved) | ESP (real industrial) | acc 0.8766→0.8766 | NOT improved (original config grid-optimal) |

## 5a — Volve oil-rate regression (XGBoost)

- **Algorithm preserved:** `XGBRegressor(n_estimators=400, max_depth=6, learning_rate=0.05, subsample=0.9, random_state=42)` — identical family & hyperparameters to `ml/training/train_sorush.py`.
- **Target:** `oil_rate = oil_volume / on_stream_hours` (Sm3/hr) — the direct analog of Sorush `ql_stb_d` (liquid flow **rate**, not daily cumulative). Using cumulative `oil_volume` would confound the target with partial-day shut-ins.
- **Features (6):** avg_choke_size_percent, avg_wellhead_pressure, avg_downhole_pressure, avg_dp_tubing, avg_downhole_temperature, avg_wellhead_temperature. (`on_stream_hours` excluded — not a physical rate driver.)
- **Split PRIMARY (chronological within-well, first 80% train / last 20% test per well):** train=6,288 test=1,574.
  - RMSE=21.70 Sm3/hr · MAE=11.95 · R²=−5.09 · MAPE=93.24%
  - baseline(mean): RMSE=52.22 · R²=−34.27 · MAPE=617.0% → XGBoost beats mean baseline but R² is still negative.
  - per-well: 5351 R²=−2.64; 5599 R²=−1.91; 7078 R²=−55.44; 7289 R²=−9.90; 7405 R²=−3.43.
- **Split SECONDARY (cross-well / unseen wells):** train wells {5351,5599,7078} → test wells {7289,7405}.
  - RMSE=52.68 · R²=−45.64 · MAPE=607.5% — poor cross-well generalization, consistent with the Sorush LOWO result (R²=−1.434).
- **Cross-field transfer of existing `sorush_ql.pkl`:** **BLOCKED — incompatible feature contract.** `sorush_ql.pkl` expects `[choke_d64, pwh_psig, oil_gravity, glr_scf_stb]`; Volve has choke% / wellhead pressure / downhole P/T but **no oil_gravity and no GLR**. Fabricating missing features is prohibited.
- **Artifacts (NEW names; originals untouched):** `ml/models/volve_oil_xgb.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/volve_oil_xgb_metrics.json`; `ml/datasets/cleaned/volve_daily_clean.csv` + manifest.

## 5b — Volve oil-rate forecast (LSTM, M-03 architecture preserved)

- **Architecture preserved EXACTLY** from `ml/training/train_forecast.py build_lstm()`: `Input → LSTM(50,return_sequences=True) → Dropout(0.2) → LSTM(50) → Dropout(0.2) → Dense(25,relu) → Dense(horizon)`, Adam(1e-3), mse. SEQ=60, HORIZON=24 (service defaults). MinMaxScaler fit on train only. Chronological 70/15/15.
- **Series:** well 5599 (most data), 3,105 daily oil_rate points → 2,090 train / 383 val / 383 test sequences.
- **LSTM:** RMSE=24.71 · MAE=23.18 · R²=−22.76 · MAPE=228.16%
- **Persistence baseline:** RMSE=1.63 · MAE=1.08 · R²=0.8965 · MAPE=9.05%
- **Ridge lag-baseline:** RMSE=30.32 · MAE=26.84 · R²=−34.79 · MAPE=251.23%
- **Verdict:** LSTM **does not beat persistence** (Δ MAPE = −219.12 pp). Volve oil_rate is smooth/slowly-declining → persistence is near-perfect (R²=0.90) and the LSTM fails on the distribution-shifted future window. **This confirms the known M-03/M-04 persistence-gate failure now also on real oilfield data** (previously seen only on the near-constant Pump channel).
- **Artifacts:** `ml/models/volve_forecast_lstm.h5`, `_scaler.pkl`, `_params.pkl`, `_meta.pkl`; `ml/evaluation/volve_forecast_lstm_metrics.json`.

## 5b-2 — Volve oil-rate forecast on a DIFFERENCED target (M-03 architecture preserved)

- **Controlled experiment:** ONLY the target transformation changes — `oil_rate` level series → first difference `d[t]=s[t]-s[t-1]` (rate-of-change). **Architecture preserved EXACTLY** (same `build_lstm`: LSTM(50)x2 + Dense(25) + Dense(24), Adam(1e-3), mse, SEQ=60, HORIZON=24, 15 epochs, seed 42). **Evaluation methodology preserved** (chronological 70/15/15, MinMaxScaler fit on TRAIN diffs only, persistence on the SAME test sequences).
- **Compatibility (Phase 2):** the M-03 contract is "single-channel scalar seq → horizon vector." A differenced series is the same contract → **COMPATIBLE** (target transform only; no architecture/algorithm change). Reconstruction: `level[t+h] = anchor + cumsum(d_hat[0:h])`, anchor = last known actual level (no future leakage).
- **Motivation (a priori, NOT test-driven):** the level series is smooth with a decline trend, so level-persistence (MAPE 9.05%) is near-optimal and the level-LSTM lost (MAPE 228%). Differencing removes the trend, forcing the LSTM to model day-to-day changes; if it captures the mean decline it could beat flat persistence.
- **Primary well 5599 (3,105 daily pts; 383 test seqs):** diff-LSTM reconstructed RMSE=539.84 · MAE=474.87 · R²=−11342.6 · MAPE=4361.2% vs level-persistence RMSE=1.63 · MAE=1.08 · R²=0.8965 · MAPE=9.05%.
- **Reconstruction correctness:** max|reconstruct(actual d) − actual level| = 2.34e-04 ≈ 0 → the reconstruction logic is **verified correct**; the failure is genuinely the model, not a bug.
- **Per-well generalization (M-03 differenced, trained per-well):** 0/5 wells beat persistence — 5351: 1096% vs 9.8%; 5599: 4361% vs 9.1%; 7078: 18.6% vs 4.9%; 7289: 25.6% vs 23.2%; 7405: 894% vs 448%.
- **Root cause (honest):** cumulative error compounding — the LSTM cannot forecast noisy day-to-day differences accurately enough; small per-step biases accumulate over the 24-step horizon and blow up the reconstructed levels (RMSE 539 vs persistence 1.6). The series' smoothness keeps persistence dominant. Differencing made the result **worse** than the level target (228% → 4361%).
- **Verdict:** **NOT improved** — failed the persistence gate on every well. The M-03 LSTM cannot beat persistence on Volve oil_rate with either a level or differenced target. Reported honestly; no test-tuning attempted (would violate the protocol).
- **Artifacts (NEW names, originals untouched):** `ml/models/volve_forecast_lstm_diff.h5`, `_scaler.pkl`, `_params.pkl`, `_meta.pkl`; `ml/evaluation/volve_forecast_lstm_diff_metrics.json`; script `scripts/dof-realdata/dof_volve_lstm_diff.py`.

## 5c — 3W anomaly detection (IsolationForest, M-01 preserved)

- **Algorithm preserved:** `IsolationForest(n_estimators=200, random_state=42)` — same as `ml/training/train_anomaly.py`. The default `contamination=0.05` was replaced by a **leakage-safe calibrated threshold** (5th percentile of validation-normal `decision_function` scores, target FAR≈5%) — this is an operating-point calibration, not an algorithm change.
- **Features:** 18 well-populated 3W sensors (auto-selected >50% coverage: ABER-CKP, ESTADO-M1/M2/PXO/SDV-GL/SDV-P/W1/W2/XO, P-JUS-CKGL/CKP, P-MON-CKP, P-PDG, P-TPT, QGL, T-MON-CKP, T-PDG, T-TPT).
- **Split (leakage-safe, well/time grouped):** train_normal=8 instances (wells 1,2); val_normal=2 instances (calibrate threshold); test_normal=2 held-out instances; test_anomaly=all anomaly instances (event_class 4,8,9; wells 1,19,10).
- **Cleaned rows:** 907,512 labeled; train=121,438 normal; val=14,329 normal; test=771,745 (normal=14,268; anomaly=757,477).
- **Calibrated threshold:** val FAR=4.84% (target 5%).
- **Test metrics:** P=0.9174 · R=0.0089 · F1=0.0176 · FAR=0.0021 · balanced_acc=0.5034. TP=4,997 FP=450 FN=556,194 TN=210,104.
- **Per-well anomaly detection:** well 1 = 0/42,937 (0%); well 19 = 4,997/518,254 (1.0%).
- **Detection delay:** 1/9 anomaly instances detected; mean delay 265,022 s (~73.6 h) for that one.
- **Verdict:** at a usable 5% FAR operating point, recall on real 3W oilfield anomalies is **0.9%** — IsolationForest does **not** separate these (largely same-well, subtle) anomalies from normal. Does **not** beat the Pump baseline (R=0.47). (The naive `contamination=0.05` default gave an illusory R=1.0 / F1=0.85 but with a 92.5% false-alarm rate — unusable and not reported as success.)
- **Artifacts:** `ml/models/dof3w_isoforest.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/dof3w_isoforest_metrics.json`; `ml/datasets/cleaned/dof3w_sample_clean.csv.gz` + manifest.

## 5c-2 — 3W anomaly detection with WINDOWED-STAT features (PERMITTED IMPROVEMENT)

- **Permitted change:** ONLY the feature representation — per-row raw sensors → per-window statistics (mean, std, min, max, range, slope over a 60 s window). **Algorithm preserved** (IsolationForest n_estimators=200, random_state=42); **evaluation methodology preserved** (same metrics, same leakage-safe well/time split, threshold calibrated on VAL normal @5% FAR, never on test). This is a preprocessing variation, not a new algorithm and not a methodology change.
- **Rationale:** the raw-sensor run (5c) failed because instantaneous sensor values cannot distinguish subtle same-well anomalies; windowed std/range/slope capture oscillation-type anomalies (e.g. severe slugging / flow instability).
- **Windowing:** 60-row (60 s @ 1 Hz) non-overlapping windows, stride 60 (no leakage). Window label = anomaly if ≥50% of rows have `class != 0`. Feature dim = 126 (21 sensors × 6 stats; sensors absent in an instance → 0).
- **Windows:** 16,856 total (normal=7,507; anomaly=9,349). train_normal=2,019; val_normal=238; test(normal=237; anomaly=9,349). Test wells: 1, 2, 19.
- **Calibrated threshold:** val FAR=5.04% (target 5%).
- **Test metrics:** P=0.9910 · R=0.1065 · F1=0.1924 · FAR=0.0380 · balanced_acc=0.5343. TP=996 FP=9 FN=8,353 TN=228.
- **Per-well:** well 1 = 0/712 windows (0% — same-well subtle class-4 anomalies remain undetectable); well 19 = 996/8,637 (11.5%).
- **Detection:** 3/9 anomaly instances detected (vs 1/9 raw-sensor); mean delay 3,500 s (~58 min).
- **Verdict:** **12× recall improvement over the raw-sensor run** (0.9% → 10.65%) at comparable FAR (3.8% vs 2.1%), with near-perfect precision (0.991, only 9 false alarms). A genuine, measurable, permitted improvement of M-01 on real oilfield data. **Does not yet beat the Pump baseline (R=0.47)** — well-1 same-well subtle anomalies are still not separable; further feature work (e.g. frequency-domain) would require test tuning and is out of scope here.
- **Artifacts (NEW names):** `ml/models/dof3w_isoforest_windowed.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/dof3w_isoforest_windowed_metrics.json`; script `scripts/dof-realdata/dof_3w_isoforest_windowed.py`.

## 5d — Existing-model hyperparameter optimization (algorithm preserved; hyperparams only)

For each remaining existing model, the **originally-selected algorithm is preserved**; only its hyperparameters are tuned. Leakage-safe: a validation set carved from the original train (or the existing FD001 val_split) is used for selection; the held-out **test set is identical to the original** (random_state=42) and is never used for selection. Best config is retrained on the **full original train** (same size as baseline) → fair apples-to-apples comparison. Grid sizes: 48 (failure, bearing, sorush), 16 (RUL, with 8k-row train subsample for grid speed — final retrain uses full train), 9 (federated).

### 5d-1 Bearing fault (LightGBM, CWRU lab) — IMPROVED
- **Algorithm preserved:** `LGBMClassifier` (same as `train_bearing.py` selected model); tuned `n_estimators, num_leaves, learning_rate, min_child_samples, reg_lambda`.
- **Split:** StratifiedShuffleSplit 80/20 rs=42 (identical to original); val 75/25 from train rs=42. train=1840 / val=460 / test=460.
- **Best config:** `n_estimators=300, num_leaves=31, learning_rate=0.05, min_child_samples=20, reg_lambda=0` (val macroF1=0.9710).
- **Baseline → final (test):** acc 0.9630→**0.9652** · macroF1 0.9691→**0.9709** · AUC 0.9966→0.9966. Both accuracy and macroF1 improved on the untouched test (not a single-metric artifact). Small but genuine; lab data (not oilfield).
- **Artifacts:** `ml/models/bearing_fault_hyperopt.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/dof_bearing_hyperopt_metrics.json`.

### 5d-2 M-02 failure (XGBoost, ESP lab) — NOT improved
- **Algorithm preserved:** `XGBClassifier`; tuned `n_estimators, max_depth, learning_rate, reg_lambda, min_child_weight`.
- **Best config:** `n_estimators=300, max_depth=4, learning_rate=0.05, reg_lambda=5, min_child_weight=1` (val macroF1=0.8822).
- **Baseline → final (test):** acc 0.9544→0.9553 · macroF1 0.8838→**0.8717** · AUC 0.9891→0.9895. macroF1 decreased → not improved (acc nudged up but the selection metric deteriorated).
- **Artifacts:** `ml/models/failure_prediction_v1_hyperopt_model.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/dof_failure_hyperopt_metrics.json`.

### 5d-3 RUL (GradientBoosting, C-MAPSS simulated) — NOT improved
- **Algorithm preserved:** `GradientBoostingRegressor`; tuned `n_estimators, max_depth, learning_rate, min_samples_leaf`.
- **Best config:** `n_estimators=150, max_depth=3, learning_rate=0.12, min_samples_leaf=5` (val negMSE=-357.33).
- **Baseline → final (test, official FD001):** RMSE 18.17→**18.44** · MAE 13.06→13.47 · R² 0.8087→**0.8030**. Deteriorated → not improved. Simulated data (not oilfield).
- **Artifacts:** `ml/models/rul_turbofan_hyperopt.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/dof_rul_hyperopt_metrics.json`.

### 5d-4 Sorush QL (XGBoost, REAL oilfield) — NOT improved (mixed)
- **Algorithm preserved:** `XGBRegressor`; tuned `n_estimators, max_depth, learning_rate, reg_lambda, min_child_weight`.
- **Best config:** `n_estimators=800, max_depth=8, learning_rate=0.03, reg_lambda=1, min_child_weight=3` (val R²=0.9587).
- **Baseline → final (test):** R² 0.9831→**0.9828** · RMSE 461.6→465.6 · MAE 185.2→**173.3** · MAPE 1.86%→**1.73%**. By the original selection metric (R²) and RMSE the result marginally deteriorated; MAE/MAPE improved. Per the no-single-metric-success rule, **not claimed as improvement**. R²≈0.983 indicates the model is already near the data's noise floor.
- **Artifacts:** `ml/models/sorush_ql_hyperopt.pkl`, `_scaler.pkl`, `_meta.pkl`; `ml/evaluation/dof_sorush_hyperopt_metrics.json`.

### 5d-5 Federated (FedAvg of LogisticRegression, ESP real industrial) — NOT improved
- **Algorithm preserved:** per-node `LogisticRegression` + data-size-weighted FedAvg (McMahan 2017); tuned `C` and `n_rounds`.
- **Best config:** `C=1.0, n_rounds=5` (val acc=0.8740) — **identical to the original**, i.e. the original was already optimal within the permitted hyperparameter space.
- **Baseline → final (test):** acc 0.8766→0.8766 · F1 0.6494→0.6494. Not improved.
- **Artifacts:** `ml/models/federated_hyperopt_meta.pkl`; `ml/evaluation/dof_federated_hyperopt_metrics.json`.

- **Cycle verdict:** 1 improvement (bearing), 4 not-improved. Scripts: `/home/z/my-project/scripts/dof_existing_hyperopt.py`, `dof_federated_hyperopt.py` (also `scripts/dof-realdata/`). Originals untouched (all artifacts saved under `*_hyperopt` names).

## Models NOT retrained (and why)

| Model | Reason |
|---|---|
| M-02 Failure | No compatible new dataset (needs ESP pre-fault features + event labels; 3W/Volve lack these). Existing ESP baseline retained. |
| M-04 AdvancedLSTM | Same architecture as M-03; M-03 result covers the persistence-gate finding. Not separately retrained. |
| M-05 RUL | No real run-to-failure dataset with RUL labels exists in 3W/Volve. C-MAPSS (simulated) retained. Real-oilfield RUL = BLOCKED. |
| Bearing | Needs CWRU vibration features; 3W/Volve have none. CWRU retained. |
| ESP classifier | Needs ESP vibration features; 3W/Volve have none. ESP lab data retained. |
| Federated | Needs per-device partitions of a compatible task; no compatible new task. Retained. |

## Provenance & reproducibility
- Random seeds: 42 throughout. Software: scikit-learn 1.5.2, xgboost, tensorflow-cpu 2.22.0, pyarrow 26.0.1, pandas.
- All training scripts persisted under `/home/z/my-project/scripts/` (`dof_volve_xgb.py`, `dof_volve_lstm.py`, `dof_3w_acquire.py`, `dof_3w_isoforest.py`, `inspect_model_metas.py`).
- Every artifact carries a `_meta.pkl` with algorithm, features, split, metrics, provenance, and `preserves_algorithm: true`.
