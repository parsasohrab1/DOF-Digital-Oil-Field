# DOF — Real-Field Model Compatibility Matrix (Workstream B)

**Date:** 2026-12-02 · **Basis commit:** `6977101` → this commit · **Branch:** `parsa-dev`
**Scope:** audit which existing DOF models can genuinely benefit from each available real-oilfield dataset, rank feasible experiments, and document the Overlap / TRL-5 blockers. **No new architecture or algorithm is created.** No experiment is started without Project Manager approval.

---

## 1. Existing data inventory (B0)

Datasets already present in the repository (no re-download performed). Laboratory and simulated data are kept strictly separate from real oilfield data.

| Dataset | Path | Rows | Cols | Type | Real oilfield? |
|---|---|---:|---:|---|---|
| **Petrobras 3W** | `ml/datasets/external/3w_raw/` (parquet) + `cleaned/dof3w_dataset_manifest.json` | 24 instances (~21k rows each) | ~8 process vars + `event_class` | real oil-well anomaly events | **YES** |
| **Volve** (Equinor) | `cleaned/volve_daily_clean.csv` + `volve_dataset_manifest.json` | 7,862 | 19 (daily production) | real field production | **YES** |
| **Sorush** | `cleaned/sorush_field_clean.csv` | 7,245 | 8 (4 feat + target) | real field production | **YES** (already used) |
| Pump Sensor | `cleaned/pump_sensor_clean.csv.gz` / `pump_forecast_series.csv` | 220,320 (series) | 50 sensors / 1 channel | real industrial | NO (industrial, not oilfield) |
| ESP features | `cleaned/esp_features_clean.csv` | 6,032 | 11 (7 vibration feat + label) | laboratory | NO (lab) |
| CWRU bearing | `cleaned/cwru_bearing_clean.csv` | 2,300 | 11 (9 feat + label) | laboratory | NO (lab) |
| C-MAPSS FD001 | `cleaned/cmapss_fd001_*.csv` | 16,138 train | 17 sensors | simulated benchmark | NO (simulated) |

**3W detail** (from manifests, no parquet read): 24 instances across 4 wells (well_id {1:12, 2:6, 10:3, 19:3}); `event_class` distribution {0(normal):12, 4:6, 8:3, 9:3} → 12 normal + 12 anomaly. Standard 3W variables: P-PDG, P-TPT, T-TPT, P-MON-CKV, P-JUS-CKP, T-JUS-CKP, P-ANULAR (well process variables).

**Volve detail**: 5 wells (NPD 5351/5599/7078/7289/7405), daily 2008–2016, per-well `oil_rate` series 429–2830 days (all non-null). Columns include avg_downhole_pressure/temperature, avg_wellhead_pressure/temperature, avg_choke_size_percent, oil/gas/water volumes, oil_rate.

## 2. Existing models (B1 inputs)

| Model | Script | Algorithm | Current data | Task |
|---|---|---|---|---|
| M-01 | `train_anomaly.py` | IsolationForest (n_est=200, contam=0.05) | Pump Sensor (industrial, 50 feat) | unsupervised anomaly detection (binary) |
| M-02 | `train_failure.py` | XGBoost/RF/GB classifier (5-class) | ESP features (lab, 7 vibration feat) | supervised multi-class fault classification |
| M-03 | `train_forecast.py` | LSTM(50)×2 | Pump `value` (1 channel, 10-min resample) | univariate time-series forecasting |
| Sorush QL | `train_sorush.py` | XGBoost/RF/GB regressor | Sorush field (4 feat → ql_stb_d) | regression: predict liquid rate |
| (M-05 RUL) | `train_rul.py` | GradientBoostingRegressor | C-MAPSS (simulated) | RUL regression (validated separately, Workstream A) |

## 3. Model–dataset compatibility matrix (B1)

For each proposed pairing, semantic compatibility is verified on: (1) input feature compatibility, (2) target compatibility, (3) units/physical meaning, (4) sampling frequency, (5) label availability, (6) missing-value characteristics, (7) train/test split feasibility, (8) whether the task is genuinely the same prediction problem. Similar column names are **not** assumed to mean equivalent physical quantities.

| Existing model | Real dataset | Compatibility | Scientific feasibility | Expected value | Blocker |
|---|---|---|---|---|---|
| **M-01 IsolationForest** | **3W** | **HIGH** — same task (multivariate anomaly detection, binary normal/anomaly labels); 3W process vars (P-TPT etc.) are multivariate well sensors like pump's 50 sensors, different physical vars but same task structure | feasible — train on normal instances, detect anomalies; leakage-safe split by well | high — moves M-01 from industrial pump to real oil-well anomaly detection | pyarrow required to read 3W parquet; **prior attempt FAILED** (see §4) |
| M-03 LSTM | Volve | **HIGH** — same task (univariate forecasting); per-well `oil_rate` is a continuous daily series like pump `value` | feasible — temporal split per well | high — real oilfield production forecasting | **prior attempt FAILED** (MAPE 228% vs persistence 9%); differenced-target also failed — **excluded from re-attempt** |
| M-02 XGB classifier | 3W | **WEAK** — same task *structure* (multi-class) but **feature-domain mismatch**: M-02 features are ESP vibration (rms, peak1x/2x — frequency-domain); 3W vars are well process (P-TPT — time-domain). Pressure-rms ≠ vibration-rms. | low — would require new feature extraction with different physical meaning | low–medium | 3 anomaly classes have only 3–6 instances → statistically fragile; feature semantics do not transfer |
| Sorush QL XGB | Volve | **BLOCKED** — Sorush features (choke_d64, pwh_psig, oil_gravity, glr_scf_stb) **all 4 missing** in Volve (Volve has avg_choke_size_percent [%], avg_wellhead_pressure, NO oil_gravity, NO GLR) | blocked — feature set does not transfer | none (direct) | 4/4 features missing; prior cross-well LOWO R²=−1.434 (failed) |
| M-01 / M-02 / Sorush | Sorush | already used (Sorush QL on Sorush) — no new benefit | — | — | none new |
| M-05 RUL | (any real) | BLOCKED — needs real run-to-failure RUL labels | blocked | — | no real run-to-failure dataset exists |

**Pairings rejected up front (not started):** M-02↔Volve (no failure labels in Volve); M-03↔3W (3W is labeled event windows, not a continuous forecast series); M-03↔Sorush (Sorush is cross-sectional, not temporal); Sorush↔3W (3W is classification, not rate regression).

## 4. Prior real-oilfield attempts (historical — not erased)

Per `DOF_TRL5_READINESS_REPORT.md` (commit `7028dbd`, 2026-12-01), the following real-oilfield experiments were already attempted:

| Model↔Dataset | Prior result | Status |
|---|---|---|
| M-01 ↔ 3W | raw-sensor FAILED (recall 0.9% @5% FAR); **windowed-stat features improved to recall 10.65% @3.8% FAR** (P=0.991, 12× over raw) but still below Pump baseline; same-well subtle anomalies undetected | failed (improved, not TRL-5) |
| M-03 ↔ Volve | level target MAPE 228% vs persistence 9%; **differenced-target MAPE 4361%**, 0/5 wells | failed |
| Sorush QL ↔ Volve | cross-field transfer blocked (missing oil_gravity/GLR); cross-well LOWO R²=−1.434 | blocked/failed |

The M-03 differenced-target experiment is **explicitly excluded from re-attempt** per directive.

## 5. Prioritized experiment plan (B2)

Ranked by genuine real-oilfield relevance, model compatibility, label quality, leakage-safe feasibility, scientific value, and computational cost — **accounting for prior failures**.

| Rank | Experiment | Compatibility | Feasibility | Value | Blocker / note |
|---:|---|---|---|---|---|
| 1 | **M-01 IsolationForest on 3W — refined feature/operating strategy (within existing IF family)** | HIGH (same task, real oil-well) | feasible — leakage-safe by well; reuses the windowed-stat direction that already gave 12× improvement | high — safety-critical anomaly detection on real oil-well data | **re-attempt of a previously-failed pairing**; needs PM approval; pyarrow prerequisite; success not guaranteed (same-well subtle anomalies remain hard) |
| 2 | M-02 XGBoost multi-class on 3W windowed-stat features | WEAK (task same, feature domain differs) | low — 3 anomaly classes with 3–6 instances each → statistically fragile | low–medium | per-class sample too small for robust leakage-safe eval; feature semantics do not transfer |
| 3 | M-03 LSTM on Volve (non-differenced, alternative target/scaling) | HIGH (same task) | blocked by directive — M-03↔Volve differenced-target failed and is excluded; a *new* target strategy would need PM approval as a distinct experiment | (gated) | excluded unless PM authorizes a different M-03↔Volve strategy |
| 4 | Sorush QL on Volve | BLOCKED | blocked — 4/4 features missing | none | no direct transfer possible |

## 6. Recommended single highest-value feasible experiment (for PM approval)

**M-01 IsolationForest on Petrobras 3W with a refined feature/operating strategy, within the existing IsolationForest algorithm family.**

Rationale:
- **Genuine real-oilfield relevance:** 3W is the reference real oil-well anomaly dataset; M-01 is currently trained on industrial pump data (not oilfield). This pairing moves a safety-critical model to real oil-well data.
- **Same task, same algorithm:** unsupervised multivariate anomaly detection with binary labels — no new architecture or algorithm.
- **Documented improvement path:** the prior attempt showed windowed-stat features gave 12× recall improvement over raw sensors (0.9%→10.65% @3.8% FAR). A refined strategy (per-well normalization + expanded windowed statistics + operating-point/FAR tuning) is the natural next step within the IF family.
- **Leakage-safe feasible:** split by well (train on wells 1+2 normal instances; test on wells 10+19 + held-out anomalies).

**Caveats (must be communicated to PM):**
1. This is a **re-attempt of a previously-failed pairing**; success is not guaranteed — the prior attempt remained below the Pump baseline and could not separate same-well subtle anomalies.
2. Requires **pyarrow** (not currently installed) to read the 3W parquet files — a necessary dependency for this experiment only.
3. Even if the detector improves, **TRL-5 is not claimable** (see §7) and **Overlap > 80% remains BLOCKED** (formula undefined).
4. **No experiment is started in this session** — the directive requires PM approval before execution.

**Not recommended / blocked:** M-02↔3W (weak feature compatibility, tiny per-class samples); M-03↔Volve (excluded); Sorush↔Volve (features missing).

## 7. Overlap and TRL-5 blockers (B3)

### Overlap specification — BLOCKED

Per `DOF_OVERLAP_ACCEPTANCE_REPORT.md` (commit `7028dbd`): a full-text repository search found **no authoritative Overlap definition**. Status:

```
BLOCKED — Official Overlap specification required
```

- Accuracy, F1, RMSE, R², IoU, or Coverage were **not** substituted for the Overlap criterion.
- The 80% threshold was **not** claimed satisfied; no formula was invented.
- **Information required from the project owner:** the authoritative DOF Overlap definition — formula, inputs, scope, and the 80% threshold semantics — before the criterion can be evaluated.

### TRL-5 — not achieved

Per `DOF_TRL5_READINESS_REPORT.md`: **no DOF model has achieved TRL-5.** All three prior real-oilfield attempts (M-01↔3W, M-03↔Volve, Sorush↔Volve) failed or were blocked. TRL-5 requires successful validation in a **relevant (real-oilfield-operational) environment**; current evidence is lab/benchmark/single-historical-field only.

### Evidence-type distinction (TRL rigor)

| Evidence type | DOF status |
|---|---|
| Historical real-field dataset validation | partial — Sorush (single field, R²=0.9831 but LOWO R²=−1.434); 3W/Volve attempts failed |
| Laboratory testing | CWRU bearing (acc 0.9630→0.9652), ESP features (acc 0.954) — lab, not oilfield |
| Simulated benchmark evaluation | C-MAPSS RUL (RMSE 18.17) — simulated, not real |
| Actual testing in a relevant operational environment | **none** — no model deployed/tested in a live oilfield operational environment |

**No TRL-5 or Overlap > 80% claim is made.** The RUL HistGBR validation (Workstream A) is a performance-engineering result on simulated data and does not advance any model's TRL level.

## 8. Summary of scientific blockers (project-wide)

1. **Overlap formula undefined** → Overlap > 80% acceptance BLOCKED (PM must define).
2. **No model at TRL-5** → all real-oilfield attempts failed/blocked; no relevant-environment (operational) evidence.
3. **No real run-to-failure dataset** → M-05 RUL cannot leave the simulated C-MAPSS benchmark.
4. **3W subset is small** (24 instances, 3 anomaly classes with 3–6 instances) → limits robust leakage-safe multi-class evaluation.
5. **Volve lacks oil_gravity/GLR** → Sorush QL cross-field transfer blocked.
6. **M-03↔Volve failed** (level + differenced) → excluded from re-attempt without a PM-authorized new strategy.

The next scientifically valid step is PM approval of the **M-01↔3W refined IF experiment** (§6), with the explicit understanding that it is a re-attempt of a failed pairing and that TRL-5 / Overlap remain blocked independently.

---
*No production models replaced. No data compatibility invented. No real-field validation claimed from simulated or laboratory data. No TRL-5 or Overlap > 80% claim. Historical failures preserved.*
