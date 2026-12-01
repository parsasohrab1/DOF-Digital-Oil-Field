# DOF Model–Dataset Compatibility Matrix

**Basis:** commit `7028dbd` (`origin/parsa`, verified via `git ls-remote`) + new datasets acquired this session (Petrobras 3W subset, Volve daily production). Algorithms reverified against source files + model metadata.

## Model inventory (reverified)

| ID | Model / task | Algorithm (verified) | Source impl | Artifact | Existing dataset | Existing baseline |
|---|---|---|---|---|---|---|
| M-01 | Anomaly detection | **IsolationForest** (n_est=200, contam=0.05) | `ml/training/train_anomaly.py` | `anomaly_detection_v1.pkl` | Pump Sensor (real industrial, NOT oilfield) | P=1.0 R=0.47 F1=0.64 |
| M-02 | Failure prediction | **XGBoost** (of RF/GBR/XGB/LGBM) | `ml/training/train_failure.py` | `failure_prediction_v1_model.pkl` | ESP features (lab, 11 ESPs) | acc=0.954 macroF1=0.884 AUC=0.989 |
| M-03 | Time-series forecast | **Keras LSTM(50)+LSTM(50)+Dense(25)+Dense(h)** | `ml/training/train_forecast.py` | `time_series_forecast_v1_model.h5` | Pump Sensor sensor_00 | LSTM MAPE=3.03%; persistence MAPE=0.61% (LSTM lost) |
| M-04 | Advanced LSTM | **Keras LSTM(128/64/32)+Dense** | `backend/.../advanced_lstm_model.py` | (in-process) | Pump Sensor | failed persistence gate |
| M-05 | RUL | **GradientBoosting** (of RF/GBR/XGB) | `ml/training/train_rul.py` | `rul_turbofan.pkl` | C-MAPSS FD001 (simulated) | RMSE=18.17 R²=0.809 |
| — | Bearing fault | **LightGBM** (of RF/XGB/LGBM) | `ml/training/train_bearing.py` | `bearing_fault.pkl` | CWRU (lab vibration) | acc=0.963 macroF1=0.969 |
| — | Sorush QL regression | **XGBoost** (production); **ExtraTrees** (LOWO experiment) | `ml/training/train_sorush.py`, `evaluate_group_generalization.py` | `sorush_ql.pkl`, `sorush_ql_lowo_model.joblib` | Sorush field (real, Barjouei 2021) | RMSE=461.6 R²=0.9831 MAPE=1.86%; LOWO R²=-1.434 |
| — | ESP classifier (group) | **XGBoost** | `evaluate_group_generalization.py` | `esp_classifier_group_model.joblib` | ESP features (lab) | GroupKFold macroF1=0.636; leave-one-esp-out macroF1=0.718 |
| M-06 | Federated | **FedAvg + LogisticRegression** | `ml/training/train_federated.py` | (in-process) | ESP features (lab) | global_acc=0.876 (centralized 0.853) |

## New datasets acquired this session

| Dataset | Provenance | Type | License | Records | Compatible model(s) | Status |
|---|---|---|---|---|---|---|
| Petrobras 3W subset (24 real instances) | Real oilfield wells (Petrobras, 2012-2018) | Real observations only (`well_kind='real'`) | CC BY 4.0 | 907,512 labeled rows; wells 1,2,19,10 | M-01 IsolationForest (anomaly) | Acquired + trained (negative result) |
| Volve daily production | Real oilfield (Equinor Volve, 2007-2016) | Real production | CC BY 4.0 | 7,862 producing-days; 5 OP wells | M-03 forecast; Sorush-task regression (partial) | Acquired + trained (negative result) |
| Volve monthly production | Real oilfield (Equinor Volve) | Real production | CC BY 4.0 | small | supplementary only | Acquired |
| MetroPT-3 | Industrial compressor (NOT oilfield) | Real sensor | UCI | partial archive LOST | none compatible | BLOCKED (incompatible + acquisition broken) |

## Compatibility assessment

| Model | New dataset | Compatible? | Reason |
|---|---|---|---|
| M-01 IsolationForest | Petrobras 3W | **Yes** (anomaly, real oilfield) | Per-row sensor features + `class` label; trained + evaluated (Phase 5c) |
| M-03 LSTM forecast | Volve daily oil_rate | **Yes** (real oilfield time series) | Chronological per-well series; trained + evaluated (Phase 5b) |
| Sorush QL (XGBoost) | Volve daily | **Partial** (feature contract mismatch) | Volve has choke%/wht-P/downhole-P/T + oil_volume, but NO oil_gravity or GLR. New XGBoost trained on Volve (Phase 5a); cross-field transfer of `sorush_ql.pkl` BLOCKED by missing features (oil_gravity, glr_scf_stb) |
| M-02 Failure | 3W / Volve | **No** | M-02 needs ESP-style pre-fault features + event labels; 3W/Volve do not provide ESP equipment features |
| M-04 AdvancedLSTM | Volve | Partial (same arch as M-03) | Not separately retrained; M-03 result covers the architecture |
| M-05 RUL | 3W / Volve | **No** | RUL needs run-to-failure trajectories with RUL labels; 3W/Volve have no RUL labels. C-MAPSS remains the only RUL benchmark (simulated). Real-oilfield RUL = BLOCKED |
| Bearing | 3W / Volve | **No** | Bearing model needs CWRU vibration features (max/min/rms/skew/kurtosis…); 3W/Volve have no bearing vibration. CWRU retained |
| ESP classifier | 3W / Volve | **No** | ESP model needs ESP vibration-derived features; 3W/Volve have none. ESP lab data retained |
| Federated | 3W / Volve | **No** | Federated needs per-device (esp_id) partitions; 3W is per-well but no compatible ESP task; Volve has no fault labels |

## Decision rule honored
Models were trained ONLY where input + target compatibility was demonstrated (M-01/3W, M-03/Volve, Sorush-task/Volve). Incompatible pairings were NOT forced. No dataset was substituted for an incompatible one.
