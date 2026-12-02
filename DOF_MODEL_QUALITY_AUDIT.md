# DOF — Model Quality Audit (Workstream A)

**Date:** 2026-12-02 · **Basis commit:** `eb72a80` · **Branch:** `parsa-dev`
**Scope:** audit the predictive quality and generalization of every existing DOF model. **No training, no retraining, no production changes.** Experimental artifacts are distinguished from production models. All metrics below are **measured** on the existing independent evaluation partitions (JSON evidence in `ml/evaluation/`); hypotheses and proposed experiments are labelled as such.

---

## A0 — Repository verification

| Item | Value |
|---|---|
| Worktree | `/home/z/my-project/dof-audit` |
| Branch | `parsa-dev` |
| HEAD | `eb72a80` (expected — confirmed) |
| `origin/parsa` | `eb72a80` (matches local) |
| `origin/main` | `2dbcf28` (untouched) |
| Worktree state | clean (0 files changed, 0 mode-only) |
| Existing reports | `DOF_TRL5_READINESS_REPORT.md`, `DOF_OVERLAP_ACCEPTANCE_REPORT.md`, `DOF_RUL_FINAL_VALIDATION.md`, `DOF_REAL_FIELD_MODEL_COMPATIBILITY_MATRIX.md`, `DOF_RUL_ACCELERATION_EXPERIMENT.md`, `DOF_TRAINING_PERFORMANCE_AUDIT.md`, `DOF_MASTER_DEVELOPMENT_REPORT.md` |
| Dataset manifests | `cleaned/volve_dataset_manifest.json`, `cleaned/dof3w_dataset_manifest.json`, `cleaned/feature_specs.json`, `external/3w_raw/observations_manifest.json` |

All prior reports and failed-experiment records preserved. No `reset --hard`, `clean`, force-push, or history rewrite used.

## A1 — Existing model inventory

Production model = the artifact selected by `selected_production_model` in each metrics JSON and actually wired into inference. Experimental artifacts (e.g. `rul_histgb_*_experiment.pkl`, `dof3w_isoforest*`, `volve_*`) are **not** production.

| ID | Model | Algorithm (prod) | Dataset (provenance) | Target | Input features | Prod metrics (test) | Generalization evidence | Prod integration | Retrain justified? |
|---|---|---|---|---|---|---|---|---|---|
| **M-01** | IsolationForest | `IsolationForest(n_est=200, contam=0.05)` | Pump Sensor (real **industrial**, NOT oilfield) | binary anomaly | 50 pump sensors | P=1.00 R=0.474 F1=0.643 | held-out test (66096 rows, 76 pos) | `anomaly_detection_v1.pkl` (service) | **YES — recall inadequate** |
| **M-02** | Failure prediction | `XGBClassifier` | ESP features (lab, 11 ESPs) | 5-class fault | 7 vibration feat (median/rms/peak1x/2x/a/b) | acc=0.954 macroF1=0.884 | GroupKFold macroF1=0.636; leave-one-ESP-out macroF1=0.718 | `failure_prediction_v1_model.pkl` | **YES — minority generalization poor** |
| **M-03** | LSTM forecast | Keras `LSTM(50)×2` | Pump `value` (industrial, 10-min resample) | univariate forecast | 1 channel, seq=60 | RMSE=0.087 R²=**−1.36** MAPE=3.03% | **lost to persistence** (RMSE 0.063, MAPE 0.61%); distribution shift (test MAE 7.80 vs train 4.22) | `time_series_forecast_v1` (service) | **YES — fails baseline** |
| **M-04** | AdvancedLSTM | per-well Keras LSTM (`AdvancedLSTMModel`) | Pump per-well | univariate forecast | 1 channel per well | fails persistence gate (per TRL5 report) | not separately evaluated; covered by M-03 | `backend/ml-inference-service/advanced_lstm_model.py` (service) | **YES — fails baseline** |
| **M-05** | RUL | `GradientBoostingRegressor` | C-MAPSS FD001 (**simulated**) | RUL (clipped 125) | 17 sensors | RMSE=18.17 MAE=13.06 R²=0.809 | official FD001 test (100 engines, separate) | `rul_turbofan.pkl` (service) | **NO — adequate on its benchmark** (HistGBR direct-swap validated as experimental candidate, 34× faster, same quality — not migrated) |
| **M-06** | Federated | FedAvg + LogisticRegression | ESP features (lab) | 5-class fault | 7 vibration feat | acc=0.877 F1=0.649 | held-out test | `federated_*` (experimental) | **YES — low F1** (marginal) |
| **Sorush QL** | XGBoost | `XGBRegressor` | Sorush field (real oilfield, single field) | ql_stb_d (liquid rate) | 4 feat (choke/PWH/oil_gravity/GLR) + 6 eng. | RMSE=461.6 R²=0.983 MAPE=1.86% | **LOWO cross-well R²=−1.43** (eng.) / −2.59 (raw) — fails | `sorush_ql.pkl` (service) | **YES — cross-well fails** |
| **Bearing** | LightGBM | `LGBMClassifier` | CWRU (lab) | 4-class fault | 9 bearing feat | acc=0.963 macroF1=0.969 | held-out test (460 rows) | `bearing_fault.pkl` (service) | **NO — adequate on lab** (hyperopt 0.963→0.9652 marginal) |

**Provenance notes:** Pump = real industrial (not oilfield); ESP/CWRU = laboratory bench; C-MAPSS = simulated turbofan benchmark; 3W/Volve/Sorush = real oilfield (3W oil-well events, Volve field production, Sorush single-field production). Sorush QL is the **only production model already trained on real oilfield data**.

## A2 — Quality gap analysis (per model, vs baseline)

Baselines used: persistence/naive for forecasting; majority-class + GroupKFold/LOWO for classification; same-family alternatives (RF/GB/XGB/LGBM) for each task. "Improvement" is claimed only when demonstrated on the existing independent evaluation partition.

### M-01 IsolationForest — recall is the binding constraint
- **Measured:** P=1.00, R=0.474, F1=0.643 on 66096-row test (76 true positives). The detector flags ~47% of anomalies; **>half are missed (false negatives = 76−36≈40 of 76)**. Precision is perfect but recall is operationally inadequate for a safety anomaly detector.
- **Vs baseline:** `statistical_z4` (R=0.974, P=0.0047) and `one_class_svm` (R=1.0, P=0.0014) trade the opposite extreme — they flag almost everything (useless precision). IsolationForest is the best operating point of the three, but no model reaches a usable P/R jointly.
- **Root cause (hypothesis):** `contamination=0.05` is calibrated to pump's anomaly density; the 50-sensor raw cross-section may not isolate subtle drift anomalies that are in-distribution per-sensor.
- **Real-oilfield attempt (3W, prior):** raw-sensor recall **0.89%** @5% FAR; windowed-stat features improved to **recall 10.65% @3.8% FAR** (P=0.991, 12× over raw) — still below pump baseline; same-well subtle anomalies undetected. (See Workstream C failure analysis.)
- **Retraining justified:** YES — but only with a PM-approved refined feature/operating strategy (within the IF family); not a blind retrain.

### M-02 XGBoost failure — minority classes fail on unseen devices
- **Measured (random test):** acc=0.954, macroF1=0.884. Test class dist `[961,115,59,58,14]` — severely imbalanced (Normal=961, smallest=14).
- **Generalization (GroupKFold by `esp_id`, 11 devices):** macroF1=0.636, **minority recall (Misalignment)=0.176** — the model essentially cannot detect the rarest fault on an ESP it has not seen. Rubbing F1=0.465, Faulty-sensor F1=0.720. Leave-one-ESP-out: minority recall 0.443 (better but still weak).
- **Vs baseline:** RandomForest_balanced macroF1=0.702 (GroupKFold) > XGBoost 0.636 — a class-balanced alternative already generalizes better on unseen devices; XGBoost was selected on random (not grouped) test, which masks the device-generalization gap.
- **Root cause (hypothesis):** device-specific signatures; class imbalance; selection on a random (device-leaked) split inflated the production metric.
- **Retraining justified:** YES — with device-grouped validation + class balancing; scientific (not just metric-chasing).

### M-03 / M-04 LSTM forecast — fails to beat the trivial baseline
- **Measured (M-03, pump):** RMSE=0.087, **R²=−1.36** (worse than predicting the mean), MAPE=3.03%.
- **Vs baselines:** persistence RMSE=0.063, MAPE=0.61%; ridge-lag RMSE=0.064. **The production LSTM is worse than persistence and ridge on every metric.** `beats_persistence` = false.
- **Distribution shift:** train LSTM MAE=4.22 vs test MAE=7.80 (test error ≈1.85× train); `frac_test_above_train_max`=2.6% — the test regime partly exceeds the training range.
- **Real-oilfield attempt (Volve, prior):** LSTM MAPE=**228%** vs persistence **9%** (well 5599); differenced-target MAPE=**4361%**, R²=−11342 — catastrophic; 0/5 wells beat persistence.
- **M-04 (AdvancedLSTM, per-well service):** same architecture family; per TRL5 it fails the persistence gate and is covered by M-03's finding.
- **Root cause (hypothesis):** MinMax scaling + distribution shift; the target level is non-stationary; the model learns the training distribution, not the dynamics. (The repo already notes MinMax+distribution-shift as the cause.)
- **Retraining justified:** YES — but the **differenced-target variant is excluded** (failed); a PM-authorized alternative target/scaling strategy is required. Persistence remains the production-relevant baseline to beat.

### M-05 RUL — adequate on its (simulated) benchmark
- **Measured:** RMSE=18.17, R²=0.809 on official FD001 test. Hyperopt did **not** improve (final RMSE=18.44, worse; `improved=false`).
- **Vs alternatives:** RF RMSE=18.44, XGB RMSE=18.76 — GBR is the best of the family on this benchmark.
- **Acceleration (Workstream A, separate):** HistGBR direct-swap validated as **VALIDATED EXPERIMENTAL CANDIDATE** (34.00× faster, RMSE 18.17=18.17, R² 0.8087→0.8088) — **not migrated**; production `rul_turbofan.pkl` unchanged.
- **Gap:** C-MAPSS is **simulated** — no real run-to-failure dataset exists, so M-05 cannot be validated on real oilfield data. This is a **data gap, not a quality gap**.
- **Retraining justified:** NO (on C-MAPSS). Migration of HistGBR is a separate PM decision (performance, not quality).

### M-06 Federated — low F1
- **Measured:** acc=0.877, F1=0.649. Hyperopt did not improve (`improved=false`). Lab only.
- **Retraining justified:** marginally — low F1 indicates weak minority detection, but federated is the least production-relevant model; lower priority than M-02 (same data, better model exists).

### Sorush QL — same-field adequate, cross-well fails
- **Measured (same-field random test):** R²=0.983, MAPE=1.86% — excellent in-distribution.
- **Generalization (LOWO, 10 wells):** engineered-features R²=**−1.43** overall; raw-features R²=**−2.59**; per-well R² ranges −0.16 (SR-17) to +0.31 (SR-18). **The model does not generalize to an unseen well.**
- **Hyperopt:** did not improve (`improved=false`, final R²=0.983 vs 0.983).
- **Root cause (hypothesis):** per-well production signatures (each well's IPR/choke behavior differs); a single global model cannot capture well-specific offsets without per-well calibration or transferable features.
- **Retraining justified:** YES — for cross-well generalization (per-well calibration or well-conditional features); same-field quality is already adequate.

### Bearing (CWRU) — adequate on lab
- **Measured:** acc=0.963, macroF1=0.969. Hyperopt improved marginally (0.9652). Lab only.
- **Retraining justified:** NO — adequate on its lab benchmark; no real-oilfield bearing dataset exists.

## A2 — Summary: adequate vs inadequate

| Model | Status | Reason |
|---|---|---|
| M-05 RUL | **adequate** (on benchmark) | R²=0.809; gap is data (no real RTO dataset), not quality |
| Bearing | **adequate** (on lab) | acc=0.963; gap is data (no oilfield bearing dataset) |
| M-01 IsolationForest | **inadequate** | recall 0.474 (misses >half anomalies) |
| M-02 XGBoost failure | **inadequate** | minority recall 0.176 on unseen devices |
| M-03 / M-04 LSTM | **inadequate** | worse than persistence (R²=−1.36) |
| M-06 Federated | **marginal** | F1=0.649 |
| Sorush QL | **inadequate (generalization)** | same-field OK (R²=0.983) but LOWO R²=−1.43 |

**No improvement is claimed.** All figures above are measured on existing partitions. Retraining is recommended (with PM approval, distinct experiments) for M-01, M-02, M-03/M-04, Sorush; not for M-05 or Bearing on their current benchmarks.

## A2 — Leakage check (per model)

| Model | Split integrity | Finding |
|---|---|---|
| M-05 RUL | engine-grouped train/val, official test | PASS (Workstream A §16: train∩val=∅, scaler train-only, no internal ES split in direct-swap) |
| M-02 / ESP | random test split masks device leakage | GroupKFold/LOWO reveal the true device-generalization gap (selection split was device-leaked) |
| Sorush QL | random test (same-field) + LOWO | same-field test is well-leaked relative to cross-well use; LOWO is the honest generalization metric |
| M-03 LSTM | temporal train/val/test | temporal, but distribution shift present (test regime exceeds train) |
| M-01 / Pump | train_normal vs test | anomaly labels held out; no leakage, but recall is the gap |

---
*All metrics are measured on existing evaluation partitions (`ml/evaluation/*.json`). Hypotheses about root causes are labelled. No training or production change performed.*
