# DOF TRL-5 Readiness Report

**Date:** 2026-12-01 · **Basis commit:** `7028dbd`
**TRL-5 definition used:** "validation in a **relevant environment**." For DOF, the relevant environment is **real oilfield operational data** (real wells, real production/sensor measurements), validated independently with leakage-safe splits and usable operating points.

## 1. Evidence-type distinction (per model)

| Model | Lab/benchmark evidence | Historical real-data evidence | Relevant-environment (real-oilfield) test | TRL |
|---|---|---|---|---|
| M-01 IsolationForest | Pump Sensor (real industrial, NOT oilfield): P=1.0 R=0.47 F1=0.64 | none oilfield | **Attempted on 3W (real oilfield): raw-sensor FAILED (recall 0.9% @5% FAR); windowed-stat features IMPROVED to recall 10.65% @3.8% FAR (P=0.991, 12× over raw-sensor) — but still below Pump baseline; same-well subtle anomalies undetected** | **≤4** (improved, not yet TRL-5) |
| M-02 Failure (XGBoost) | ESP features (lab, 11 ESPs): acc=0.954 | none oilfield | not attempted (no compatible dataset) | **4** (lab) |
| M-03 Forecast (LSTM) | Pump Sensor: LSTM MAPE=3.03% (lost to persistence) | none oilfield | **Attempted on Volve (real oilfield) — FAILED** on level target (MAPE 228% vs persistence 9%) AND on differenced target (MAPE 4361%, 0/5 wells; cumulative error compounding; reconstruction verified) | **≤4** |
| M-04 AdvancedLSTM | Pump Sensor (failed persistence gate) | none oilfield | not separately attempted (covered by M-03) | **≤4** |
| M-05 RUL (GBR) | C-MAPSS (simulated): RMSE=18.17 R²=0.809 | none | BLOCKED (no real run-to-failure dataset) | **4** (simulated benchmark) |
| Bearing (LightGBM) | CWRU (lab): acc=0.963 | none oilfield | **Hyperparam-tuned (5d-1): acc 0.9630→0.9652, macroF1 0.9691→0.9709 — IMPROVED (lab, not oilfield)** | **4** (lab) |
| Sorush QL (XGBoost) | — | Sorush field (real, single field): R²=0.9831 | cross-field transfer BLOCKED; cross-well LOWO R²=−1.434 | **4** (single historical real field) |
| ESP classifier (XGBoost) | ESP features (lab): GroupKFold macroF1=0.636 | none oilfield | not attempted | **4** (lab) |
| Federated (FedAvg+LR) | ESP features (lab): global_acc=0.876 | none | not attempted | **4** (lab) |

## 2. Verdict
**No DOF model has achieved TRL-5.** TRL-5 requires successful validation in a relevant (real-oilfield-operational) environment. This session explicitly attempted relevant-environment testing for the three models with compatible new data (M-01 on 3W; M-03 on Volve; Sorush-task on Volve) — **all three failed or were blocked**. The remaining models have no compatible real-oilfield dataset and remain at TRL-4 (lab/benchmark/single-historical-field).

## 3. Gap analysis (what is missing for TRL-5)

| Model | Completed evidence | Missing for TRL-5 |
|---|---|---|
| M-01 IsolationForest | Pump baseline; 3W attempt (failed) | An anomaly detector + feature representation that separates real oilfield anomalies at a usable FAR (5%); 3W same-well subtle anomalies are not separable by raw-sensor IsolationForest. Needs domain feature engineering or a different operating strategy (within the existing algorithm family). |
| M-03 / M-04 LSTM | Pump baseline; Volve attempt (failed) | A forecasting target/series where the LSTM beats persistence, OR a scaling/target strategy that removes distribution shift (the repo already notes MinMax+distribution-shift as the cause). Without beating persistence, TRL-5 is not supportable. |
| Sorush QL (XGBoost) | Sorush field R²=0.9831; LOWO R²=−1.434 | Cross-well generalization (LOWO negative); cross-field transfer (blocked by missing oil_gravity/GLR). Needs per-well calibration or richer transferable features. |
| M-02 / Bearing / ESP / Federated | lab/benchmark baselines | A real oilfield dataset with matching features + labels. None exists in the acquired set. |
| M-05 RUL | C-MAPSS simulated | A real run-to-failure dataset with RUL labels. None exists. |

## 4. Remaining acceptance criteria (project-wide)
1. At least one model validated successfully on real oilfield data at a usable operating point (currently 0/3 succeeded).
2. The official **Overlap > 80%** criterion (BLOCKED — formula not defined; see `DOF_OVERLAP_ACCEPTANCE_REPORT.md`).
3. Reproducibility: satisfied (seeds, scripts, manifests, provenance all recorded).
4. Operational integration: not in scope of this session; no model is deployment-ready given the validation gaps.

## 5. Honest statement
Training completed ≠ TRL-5. Offline metrics improving ≠ TRL-5. TRL-5 is **not claimed** for any model. The target remains TRL-5; the precise remaining requirement per model is listed in §3. A **Training Performance Audit** (`DOF_TRAINING_PERFORMANCE_AUDIT.md`) reduced the training pipeline wall-clock 146.03 s → 130.00 s (−11.0%) via safe early-stopping on the XGB/LGBM tree models with all model quality preserved — this is a performance-engineering result and does **not** advance any model's TRL level (no new real-oilfield validation, no Overlap > 80% — the Overlap formula remains unspecified/blocked).
