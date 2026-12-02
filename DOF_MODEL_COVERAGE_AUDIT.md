# DOF — Model Coverage Audit (Workstream B)

**Date:** 2026-12-02 · **Basis commit:** `eb72a80` · **Branch:** `parsa-dev`
**Scope:** find any existing Coverage definition, assess each model's operational coverage, and build a coverage gap matrix. **No new formula is invented.** Accuracy/F1/Recall/Precision/RMSE/R²/IoU/Overlap are **not** substituted for Coverage.

---

## B0 — Coverage definitions found in the repository

A full-text search (`grep -rniE "coverage"` over `*.md *.py *.json *.txt *.ini *.cfg *.toml *.yml`) returned matches in ~20 files. **Every** occurrence is one of:

1. **Software / unit-test code coverage** — the only formally defined coverage in the repository:
   - `pytest.ini` → `--cov-fail-under=60` (minimum **60%** code coverage gate, per `docs/TESTING.md`).
   - Recommendation docs state "Test coverage > 85%" / "> 90%" (`PRODUCT_UPDATE_RECOMMENDATIONS.md`, `EXECUTIVE_SUMMARY_RECOMMENDATIONS.md`, `docs/COMPLIANCE_REPORTING_IMPLEMENTATION.md`, `docs/INTEGRATION_HUB_IMPLEMENTATION.md`, `docs/IMPLEMENTATION_BEST_PRACTICES.md`).
   - `docs/PHASE1_IMPLEMENTATION_ROADMAP.md` → "Coverage > 80% برای تمام modules جدید" (code-module coverage).
2. **Unrelated operational thresholds** that happen to use the word: buffer-usage (0.80), CPU-usage (0.80), Elasticsearch retention (80%), audit-log retention (500 MB/day).

**No** file defines a **model / predictive / operational / scenario coverage** formula, inputs, scope, or threshold for DOF models. There is no "Coverage" criterion distinct from code coverage.

### Status

```
BLOCKED — Official Coverage definition required
```

- Accuracy, F1, RMSE, R², IoU, or Overlap were **not** substituted for the Coverage criterion.
- No Coverage threshold (e.g. "Coverage > X%") was claimed satisfied.
- **Information required from the project owner:** the authoritative DOF Coverage definition — what is being covered (dataset / feature-space / operating-condition / scenario / model-prediction), the formula, the inputs, the scope (per-model or project-wide), and the acceptance threshold — before any Coverage claim can be evaluated.

### Six coverage types distinguished (not interchangeable)

| Type | Meaning | DOF status |
|---|---|---|
| 1. Dataset coverage | which wells/devices/periods are represented in training data | assessable from manifests (B1) |
| 2. Feature-space coverage | ranges/combinations of input features represented | assessable from data (B1) |
| 3. Operating-condition coverage | pressure/temp/flow-rate regimes, fault modes | assessable from data (B1) |
| 4. Scenario coverage | anomaly/fault/event types covered | assessable from labels (B1) |
| 5. Test coverage | software unit/integration test coverage | **defined** (pytest 60% gate) — the only defined coverage |
| 6. Model prediction coverage | conditions under which the model produces a usable prediction | assessable from eval (B1) |

Types 1–4 and 6 are **not** defined by any formula; this audit reports their **evidence** (what is represented), not a numeric Coverage score.

## B1 — Operational coverage assessment (per model)

"Coverage" below means *what conditions are represented in training/validation data* — **not** a numeric Coverage score. A model is not credited with covering a condition merely because a similar feature exists.

| Model | Wells / devices | Operating regimes | Anomaly / fault types | Time periods | Missing-data scenarios | Notes |
|---|---|---|---|---|---|---|
| **M-01 IF (Pump)** | 1 industrial pump (NOT oilfield) | single pump steady + degraded states | binary anomaly (machine broken/healthy) | 2018-04 to 2018-08 (5 mo) | sensor dropout present (pump) | no oil-well anomaly types; no slugging/flow-instability |
| **M-02 Failure (ESP)** | 11 ESP devices (laboratory) | lab bench conditions | 5 classes: Normal, Unbalance, Misalignment, Faulty sensor, Rubbing | lab acquisition | limited | no real-oilfield ESP; unseen-device gap (LOWO) |
| **M-03 LSTM (Pump)** | 1 industrial pump channel | single pump operating range | n/a (forecasting) | 5 mo, 10-min resample | test regime partly exceeds train (2.6% above train max) | no oilfield production series; distribution shift |
| **M-04 AdvancedLSTM** | per-well (pump) | per-well pump range | n/a | same pump period | same as M-03 | no oilfield wells |
| **M-05 RUL (C-MAPSS)** | 100 simulated engines | **FD001 only**: single operating regime (sea-level, 1 fault mode = HPC degradation) | 1 degradation mode | simulated trajectories | no missing data (simulated) | no FD002/003/004 regimes; no real run-to-failure |
| **M-06 Federated (ESP)** | 11 lab ESPs (federated nodes) | lab bench | same 5 classes as M-02 | lab acquisition | limited | no real-oilfield ESP |
| **Sorush QL** | 10 wells (SR-17..SR-26), **1 field** (Sorush) | Sorush field choke/P/GLR ranges | n/a (regression) | historical (single snapshot, not temporal) | none | no other fields (Volve features incompatible); cross-well LOWO fails |
| **Bearing (CWRU)** | 1 lab test rig | lab bench, 4 fault locations/sizes | 4 classes: Ball/Inner/Outer/Normal | lab acquisition | none | no oilfield bearing data |

### Pressure / temperature / flow-rate ranges represented (where data supports)

- **Volve** (real oilfield, available but only attempted, not in any production model): downhole P ~avg 260 bar, wellhead P ~100 bar, downhole T ~103°C, oil_rate 0.1–1012.7 (per well), 5 wells, 2008–2016.
- **Sorush** (production model): choke 64ths, wellhead pressure psig, oil gravity, GLR scf/stb — Sorush ranges only.
- **3W** (real oilfield, available, prior M-01 attempt): well process vars P-TPT/T-TPT/P-MON-CKV etc.; 4 wells, event classes {0(normal), 4, 8, 9}.
- **C-MAPSS FD001**: simulated, single regime — does **not** span the FD002/003/004 operating-condition space (variable regimes, fault modes, sea-level vs mixed).

### Unrepresented conditions / unsupported operating regions

- **No production model covers real oil-well anomaly scenarios** (3W event types) — M-01 on 3W was attempted and failed (not production).
- **No production model covers real oilfield production forecasting** — M-03 on Volve was attempted and failed.
- **No production model covers cross-field or cross-well generalization** — Sorush LOWO R²=−1.43; Sorush→Volve transfer R²=−5.09 (all wells negative).
- **M-05 covers only FD001** — FD002/003/004 operating conditions and fault modes are unrepresented; no real run-to-failure data.
- **M-02 / M-06 cover only lab ESPs** — real oilfield ESP conditions unrepresented; minority faults (Misalignment, Rubbing) poorly covered on unseen devices.

## B2 — Coverage gap matrix

| Model | Current coverage evidence | Missing scenarios | Data gaps | Validation gaps | Priority |
|---|---|---|---|---|---|
| **M-01 IF** | 1 industrial pump, binary anomaly, 50 sensors | oil-well anomaly types (slugging, flow instability, ESP obstruction); multi-well | no real oil-well anomaly dataset in production (3W available, prior attempt failed) | no real-oilfield operating-point validation; FAR/recall curve unknown on oil-well | **HIGH** (safety-critical, real data available) |
| **M-02 Failure** | 11 lab ESPs, 5 fault classes | real-oilfield ESP; unseen-device minority faults (Misalignment/Rubbing) | no real oilfield ESP dataset | selection split device-leaked; GroupKFold/LOWO reveal true gap | **HIGH** (minority recall 0.176) |
| **M-03 LSTM** | 1 industrial pump channel | oilfield production forecasting; multi-well; regime shift | no production oilfield forecast series (Volve available, attempt failed) | lost to persistence; no beating-baseline evidence | **HIGH** (production LSTM worse than baseline) |
| **M-04 AdvancedLSTM** | per-well pump | same as M-03 + oilfield wells | same as M-03 | fails persistence gate | **HIGH** (covered by M-03) |
| **M-05 RUL** | 100 simulated engines, FD001 single regime | FD002/003/004 regimes; real run-to-failure | no real RTO dataset | adequate on FD001; no real-env validation | MEDIUM (data-blocked) |
| **M-06 Federated** | 11 lab ESPs (nodes) | real oilfield ESP; minority faults | no real oilfield ESP | F1=0.649; no real-env | LOW–MEDIUM |
| **Sorush QL** | 10 wells, 1 field (Sorush) | other fields; unseen wells | Volve features incompatible (no oil_gravity/GLR) | LOWO R²=−1.43; cross-field blocked | MEDIUM (same-field adequate) |
| **Bearing** | 1 lab rig, 4 fault types | real oilfield bearings | no oilfield bearing dataset | adequate on lab | LOW (data-blocked) |

### Gaps addressable with already-available datasets (no new download)

- **M-01 ↔ 3W** (real oil-well anomaly) — prior attempt failed; a refined IF strategy could expand scenario coverage to oil-well anomaly types. **Requires PM approval + the M-01 Petrobras failure analysis (Workstream C).**
- **M-03 ↔ Volve** (real oilfield production forecast) — prior attempt failed; **differenced-target excluded**; a PM-authorized alternative strategy could address oilfield forecasting coverage. (Gated by directive.)
- **M-02 / M-06 ↔ ESP (lab)** — device-grouped validation + class balancing could improve unseen-device minority coverage using the **existing** ESP dataset (no new data needed).
- **Sorush QL ↔ Sorush** — per-well calibration / well-conditional features could improve cross-well coverage using the **existing** Sorush dataset (no new data needed).

### Gaps NOT addressable with available data

- M-05 real run-to-failure — no real RTO dataset exists.
- Bearing real oilfield — no oilfield bearing dataset exists.
- Sorush ↔ Volve cross-field — Volve lacks oil_gravity/GLR (features incompatible).

### Ranking (operational importance × scientific feasibility)

1. M-02 device-grouped + class balancing (lab data already present; direct generalization fix; no new dataset).
2. M-01 ↔ 3W refined IF (real oil-well; prior failure analysis required; PM approval).
3. Sorush per-well calibration (real field data already present; cross-well fix).
4. M-03 ↔ Volve alternative strategy (gated by directive; PM approval).
5. M-05 / Bearing — blocked by missing data.

---
*No official Coverage formula exists in the repository; the only defined coverage is software test coverage (pytest 60% gate). No numeric Coverage score is claimed. A model is not credited with covering a condition merely because a similar feature exists.*
