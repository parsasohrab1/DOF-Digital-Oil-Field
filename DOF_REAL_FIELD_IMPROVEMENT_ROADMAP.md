# DOF — Real-Field Improvement Roadmap (Workstreams C, D, E)

**Date:** 2026-12-02 · **Basis commit:** `eb72a80` · **Branch:** `parsa-dev`
**Scope:** real-oilfield improvement analysis (with the M-01 Petrobras failure analysis as a prerequisite), Overlap/TRL-5 status, and a prioritized roadmap. **No training, no retraining, no production changes, no new algorithms.** No experiment is started without PM approval.

---

## Workstream C — Real-oilfield improvement

### C.0 — Dataset classification (enforced)

| Dataset | Classification | Used in production? |
|---|---|---|
| Petrobras 3W | real oilfield (oil-well anomaly events) | NO (prior M-01 attempt failed) |
| Volve (Equinor) | real oilfield (field production) | NO (prior M-03 attempt failed) |
| Sorush | real oilfield (single-field production) | YES (Sorush QL) |
| Pump Sensor | real **industrial** (NOT oilfield) | YES (M-01, M-03, M-04) |
| ESP features | **laboratory** | YES (M-02, M-06) |
| CWRU | **laboratory** | YES (Bearing) |
| C-MAPSS | **simulated benchmark** | YES (M-05) |

Laboratory and simulated data are **not** classified as real oilfield evidence.

### C.1 — Historical findings (prior experiments — not erased)

| Experiment | Result | Source |
|---|---|---|
| M-01 ↔ 3W (raw-sensor IF) | recall **0.89%** @5% FAR | `dof3w_isoforest_metrics.json` |
| M-01 ↔ 3W (windowed-stat IF) | recall **10.65%** @3.8% FAR, P=0.991 (12× over raw) — still below Pump baseline (47%) | `dof3w_isoforest_windowed_metrics.json` |
| M-03 ↔ Volve (level target) | LSTM MAPE **228%** vs persistence 9% (well 5599); R²=−22.76 | `volve_forecast_lstm_metrics.json` |
| M-03 ↔ Volve (differenced target) | MAPE **4361%**, R²=−11342, 0/5 wells beat persistence | `volve_forecast_lstm_diff_metrics.json` |
| Sorush QL ↔ Volve (transfer) | primary_chrono R²=**−5.09**, MAPE=93%; all 5 wells negative R² | `volve_oil_xgb_metrics.json` |
| Sorush QL LOWO (cross-well) | R²=**−1.43** (eng.) / −2.59 (raw) | `sorush_lowo_report.json` |

The M-03 differenced-target experiment is **excluded from re-attempt** per directive.

### C.2 — M-01 Petrobras (3W) failure analysis (prerequisite)

This analysis is a **prerequisite** before any new M-01 experiment is proposed.

**What was tried:**
1. Raw-sensor IsolationForest: per-timestamp 3W process variables (P-TPT, T-TPT, P-MON-CKV, P-JUS-CKP, T-JUS-CKP, P-ANULAR) fed directly to `IsolationForest` trained on normal instances. Result: recall 0.89% @5% FAR — essentially no detection.
2. Windowed-stat IsolationForest: per-window statistics (rms, peak, crest, etc.) over the same series. Result: recall 10.65% @3.8% FAR, P=0.991 — a 12× recall improvement, but still far below the Pump baseline (recall 0.474) and operationally inadequate.

**Root-cause analysis (hypotheses, evidence-supported):**
1. **Same-well subtle anomalies.** 3W anomalies include gradual drift within a well's normal operating envelope. A *global* IF (trained on normal across all wells) sees anomalous-well readings as in-distribution because their absolute values overlap with the normal range of other wells/times. Evidence: raw-sensor recall 0.89% — the model treats anomalies as normal because the values are not globally extreme.
2. **No per-well normalization.** Each well has a distinct operating point (different baseline P-TPT/T-TPT). Without per-well baselining, cross-well variance masks within-well drift. Evidence: the 12× gain from windowed stats came from capturing *temporal* dynamics, but a per-well reference was never applied.
3. **Threshold / `contamination` miscalibration.** `contamination=0.05` is tuned to Pump's anomaly density; 3W's windowed anomaly density differs, so the operating point (FAR/recall) is suboptimal. Evidence: the windowed model reaches P=0.991 at FAR=3.8% — the threshold is conservative; a per-dataset FAR calibration was not performed.
4. **Heterogeneous anomaly types.** The 3W subset spans event classes {4, 8, 9} with different physical signatures; a single global IF + single threshold cannot separate all. Evidence: 3 anomaly classes, only 3–6 instances each.
5. **Small subset.** 24 instances (12 normal, 12 anomaly), 4 wells — limited diversity for robust per-well modeling.

**What a refined approach would need (within the IsolationForest family — no new algorithm):**
- **Per-well normalization** (z-score or robust scaling per well, fit on that well's normal) before IF — to remove cross-well operating-point variance and expose within-well drift.
- **Expanded windowed statistics** (add spectral/entropy/shape features to the existing rms/peak/crest set that already gave 12×).
- **Operating-point / FAR calibration** (choose the threshold on held-out normal to hit a target FAR, e.g. 5%, rather than relying on `contamination`).
- **Per-well or well-conditional IF** (train one IF per well on its own normal, or a single IF on per-well-normalized features).
- **Leave-one-well-out validation** (train on wells 1+2 normal; test on wells 10+19 anomalies + held-out normal) — leakage-safe.

**Expected improvement (hypothesis, not claimed):** from recall 10.65% toward the Pump baseline (47%). **Success is not guaranteed** — same-well subtle anomalies may remain hard even with per-well normalization. This is the honest expectation.

**Remaining blockers:** pyarrow required to read 3W parquet; PM approval required; even on success, TRL-5 and Overlap remain independently blocked.

### C.3 — Highest-value feasible improvement candidate (for PM approval)

**Candidate: M-01 IsolationForest on Petrobras 3W with a refined feature/operating strategy (per-well normalization + expanded windowed statistics + FAR-calibrated threshold), within the existing IsolationForest algorithm family.**

| Field | Value |
|---|---|
| Existing model | M-01 IsolationForest (`anomaly_detection_v1.pkl`, currently Pump) |
| Compatible real dataset | Petrobras 3W (real oil-well anomaly events) |
| Target mapping | binary anomaly (event_class 0 = normal; 4/8/9 = anomaly) |
| Feature mapping | per-well-normalized windowed statistics of 3W process vars (rms/peak/crest/spectral/entropy) |
| Scientific justification | same task (multivariate anomaly detection, binary labels); same algorithm; documented 12× improvement path from windowed stats; addresses the root causes (per-well normalization, FAR calibration) |
| Historical results | raw recall 0.89% → windowed recall 10.65% @3.8% FAR (prior); Pump baseline recall 47% |
| Expected improvement (hypothesis) | recall 10.65% → toward 47% (not guaranteed) |
| Validation design | leave-one-well-out (train wells 1+2 normal; test wells 10+19 + held-out normal); FAR-calibrated threshold on held-out normal |
| Leakage risks | mitigated by well-grouped split + per-well normalization fit only on training wells' normal |
| Computational cost | low (IF on ~24 instances × windowed features; CPU-tractable) |
| Remaining blockers | pyarrow dependency; PM approval; TRL-5 / Overlap independently blocked |

**Why this candidate (and not others):**
- **M-03 ↔ Volve** — excluded (differenced-target failed; level target failed; directive forbids repeat without a PM-authorized *new* strategy).
- **M-02 ↔ 3W** — weak (vibration vs process feature-domain mismatch; 3 anomaly classes with 3–6 instances → statistically fragile).
- **Sorush QL ↔ Volve** — blocked (4/4 features missing: no oil_gravity/GLR in Volve; prior transfer R²=−5.09).
- **M-05 ↔ real RUL** — blocked (no real run-to-failure dataset).

**No experiment is started.** The candidate is submitted for PM approval. The M-01 Petrobras failure analysis (C.2) is the prerequisite and is complete.

### C.4 — Secondary real-oilfield opportunities (lower rank, for PM awareness)

| Opportunity | Status | Note |
|---|---|---|
| Sorush QL cross-well (per-well calibration on existing Sorush data) | feasible, no new data | addresses LOWO R²=−1.43; same-field quality already adequate |
| M-02 device-grouped + class balancing (existing ESP lab data) | feasible, no new data | addresses minority recall 0.176; not real-oilfield but a real generalization fix |
| M-03 ↔ Volve (alternative, non-differenced strategy) | gated | needs PM authorization as a distinct experiment |

## Workstream D — Overlap and TRL-5

### Overlap specification — BLOCKED

Per `DOF_OVERLAP_ACCEPTANCE_REPORT.md` (commit `7028dbd`): a full-text repository search found **no authoritative Overlap definition**. Status:

```
BLOCKED — Official Overlap specification required
```

- No formula was invented; Accuracy/F1/RMSE/R²/IoU/Coverage were **not** substituted.
- **Information required from the project owner:** the authoritative DOF Overlap definition — formula, inputs, scope, and the "Overlap > 80%" threshold semantics.

### TRL-5 — not achieved; evidence-type distinction

Per `DOF_TRL5_READINESS_REPORT.md`: **no DOF model has achieved TRL-5.** TRL-5 requires successful validation in a **relevant (real-oilfield-operational) environment**.

| Evidence type | DOF status |
|---|---|
| Historical real-field data evaluation | partial — Sorush (single field, R²=0.983 but LOWO R²=−1.43); 3W/Volve attempts failed |
| Laboratory testing | CWRU bearing (acc 0.963), ESP (acc 0.954) — lab, not oilfield |
| Simulated benchmark testing | C-MAPSS RUL (RMSE 18.17) — simulated |
| Testing in a relevant operational environment | **none** — no model deployed/tested in a live oilfield operational environment |

**Evidence still required for TRL-5 (per model):**
- M-01: an anomaly detector + feature representation that separates real oilfield anomalies at a usable FAR (5%); currently 10.65% recall @3.8% FAR (failed).
- M-03/M-04: a forecasting target/series where the LSTM beats persistence; currently loses to persistence on Pump (R²=−1.36) and Volve (MAPE 228%).
- Sorush QL: cross-well generalization (LOWO positive R²) and/or cross-field transfer; currently LOWO R²=−1.43.
- M-02/M-06/Bearing: a real oilfield dataset with matching features + labels; none exists in the acquired set.
- M-05: a real run-to-failure dataset with RUL labels; none exists.

**No TRL-5 or Overlap > 80% claim is made.** The RUL HistGBR validation (Workstream A) is a performance-engineering result on simulated data and does not advance any model's TRL level.

## Workstream E — Prioritized improvement roadmap

Ranked by **predictive-quality and coverage impact** (not training speed). "Effort" is relative engineering effort, not a numeric target.

| Rank | Task | Type | Scientific value | Expected impact | Feasibility | Dependencies | Risk | Effort |
|---:|---|---|---|---|---|---|---|---|
| 1 | **M-02 device-grouped validation + class balancing** (existing ESP lab data) | quality + coverage | high | fix minority recall 0.176→toward usable; honest device-gen metric | high (data present) | none new | low (same algorithm, balanced RF already macroF1 0.702 in GroupKFold) | low |
| 2 | **M-01 ↔ 3W refined IF** (per-well norm + windowed stats + FAR cal) | real-oilfield + coverage | high | expand anomaly coverage to real oil-well; recall 10.65%→toward 47% (not guaranteed) | medium (prior failed; pyarrow needed) | M-01 Petrobras failure analysis (done, C.2); PM approval | medium (same-well subtle anomalies may remain hard) | medium |
| 3 | **Sorush QL per-well calibration** (existing Sorush data) | quality (generalization) | medium-high | LOWO R²=−1.43→toward positive; same-field already adequate | high (data present) | none new | low–medium | low–medium |
| 4 | **M-03 ↔ Volve alternative (non-differenced) strategy** | real-oilfield + coverage | high (if it works) | oilfield production forecasting coverage | low–medium (prior failed; persistence is a strong baseline) | PM authorization as distinct experiment; not the differenced variant | high (LSTM may still lose to persistence) | medium–high |
| 5 | **Overlap specification** (PM defines formula) | governance | blocking | unblocks Overlap > 80% acceptance | n/a (PM action) | project owner | none | n/a (PM) |
| 6 | **TRL-5 evidence** (relevant-environment test for ≥1 model) | validation | blocking | advances TRL level | low until a model beats its baseline on real data | tasks 1–4 + Overlap | high | high |
| 7 | **M-06 federated** (same data as M-02; defer to M-02) | quality | low–medium | F1 0.649→improve | medium | M-02 first | low | low |
| 8 | **M-05 HistGBR migration** (PM decision) | performance (not quality) | low (quality-neutral) | 34× faster inference | high (validated candidate exists) | PM approval | low | low |
| 9 | **M-05 / Bearing real-oilfield data** | data acquisition | blocked | none until data exists | blocked | new real dataset (unapproved) | n/a | n/a |

**Priority rationale:** tasks 1–3 are quality/coverage improvements using **already-available** data with no new algorithm and no directive conflict. Task 4 is gated. Tasks 5–6 are blocking governance/validation that no engineering effort can substitute. Task 8 is explicitly secondary (performance, not quality) per the directive. Tasks 9 are data-blocked.

**No numerical performance targets are invented.** All "expected impact" entries reference measured baselines and are labelled as hypotheses where they predict future results.

### Production integration requirements (for any approved future change)

- No production model is replaced without explicit PM authorization.
- Any migrated artifact must pass the same four gates used for the RUL HistGBR validation (performance, quality, reproducibility/leakage, compatibility).
- Inference service code is not modified in this phase.
- All experiments must use leakage-safe splits (engine/well/device-grouped or temporal) and report on held-out partitions.

---
*No training performed. No production models replaced. No real-field validation claimed from simulated or laboratory data. No TRL-5 or Overlap > 80% claim. Historical failures preserved. The M-01 Petrobras failure analysis is complete and is the prerequisite for the proposed M-01↔3W refined experiment.*
