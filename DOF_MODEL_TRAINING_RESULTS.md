# DOF Model Training Results

**Date:** 2026-12-01 · **Basis commit:** `7028dbd` · **Branch:** `parsa` (worktree `parsa-dev`)
**Rule honored:** only existing algorithms retrained; no new algorithms or architectures; original artifacts preserved; new artifacts saved under NEW names.

## Summary verdict

Three existing-model training experiments were executed on newly acquired real oilfield data. **None achieved an improvement over the existing baseline.** All results are reported honestly, including failures. This is itself the key finding: the existing DOF models do **not** generalize to the new real oilfield datasets without per-domain recalibration, which directly informs the TRL-5 assessment.

| Experiment | Algorithm (preserved) | Dataset | Result vs existing baseline | Verdict |
|---|---|---|---|---|
| 5a Volve oil-rate regression | XGBoost (Sorush-task hyperparams) | Volve daily (real) | chrono R²=−5.09; cross-well R²=−45.64 | NOT improved (negative R²) |
| 5b Volve oil-rate forecast | Keras LSTM (M-03 arch preserved) | Volve well 5599 (real) | LSTM MAPE=228.2% vs persistence MAPE=9.05% | NOT improved (lost to persistence) |
| 5c 3W anomaly detection | IsolationForest (M-01 preserved) | Petrobras 3W subset (real) | recall=0.9% @5% FAR (baseline R=0.47) | NOT improved |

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
