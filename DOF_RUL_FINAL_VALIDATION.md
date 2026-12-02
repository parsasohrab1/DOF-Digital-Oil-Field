# DOF — RUL Final Validation Report (Workstream A)

**Date:** 2026-12-02 · **Basis commit:** `6977101` → this validation commit · **Branch:** `parsa-dev`
**Scope:** independent final validation of the direct-swap `HistGradientBoostingRegressor` for M-05 RUL. **No production migration.** The production M-05 remains `GradientBoostingRegressor` (`rul_turbofan.pkl`, unchanged).

---

## 1. Objective

Independently re-validate the **direct-swap** HistGradientBoostingRegressor configuration — the clean algorithm swap with **no HP search and no native early stopping** — that the prior experiment (`DOF_RUL_ACCELERATION_EXPERIMENT.md`) identified as the cleanest quality-preserving variant. This is distinct from the saved HP+ES artifact `rul_histgb_experiment.pkl` (`n_iter_=57`).

## 2. Direct-swap configuration (verified)

| Parameter | Value |
|---|---|
| Class | `sklearn.ensemble.HistGradientBoostingRegressor` |
| `max_iter` | 200 |
| `max_depth` | 4 |
| `learning_rate` | 0.1 |
| `early_stopping` | **False** (no internal validation carve) |
| `random_state` | 42 |
| Baseline (production) | `GradientBoostingRegressor(n_estimators=200, max_depth=4, learning_rate=0.1, random_state=42)` |

Source of truth: `scripts/dof-perf/dof_rul_experiment.py` (mode `histgb_direct`), re-confirmed by `scripts/dof-perf/dof_rul_final_validation.py`. The direct-swap uses the **identical hyperparameters** as the production GBR (only the estimator class changes) and `early_stopping=False`, so it trains on the full `train_split` with **no internal validation split**.

## 3. Engine-level leakage audit (A2) — VERDICT: PASS

Dataset: NASA C-MAPSS FD001 (simulated turbofan — **simulated, not real oilfield**).

| # | Check | Result |
|---|---|---|
| 1 | Train ∩ val engine overlap (both from train_FD001) | **none** — 80 train / 20 val engines, disjoint |
| 2 | Test = official FD001 protocol (1 row/engine, last cycle) | PASS — 100 test engines, 100 rows |
| 2b | Test unit-ID overlap with train is the standard FD001 re-numbering (separate physical engines) | documented — not leakage |
| 3 | Scaler fit on train only (refit matches loaded; production `rul_turbofan_scaler.pkl` matches train-fit) | PASS |
| 4 | HP selection never uses test | PASS — direct-swap has **no HP search** (fixed config = GBR's HP) |
| 5 | No test-derived preprocessing / feature selection | PASS |
| 6 | All 17 features identical meaning + ordering across train/val/test | PASS |
| 7 | Target clipping: train RUL clipped at 125; test/val evaluated vs true unclipped RUL (test RUL max > 125) | PASS |
| — | **Direct-swap has NO internal early-stopping split** (`early_stopping=False`) → no same-engine-cycle leakage in stopping | PASS — key advantage over the HP+ES variant |

Audit JSON: `ml/evaluation/dof_rul_val_leakage.json`. **No leakage or engine-overlap defect found.**

## 4. Three independent timing measurements (A3)

Three independent OS-process runs per estimator (identical train samples, features, target, seed 42, evaluation protocol, environment; `OMP_NUM_THREADS=2`).

| Estimator | Run 1 (s) | Run 2 (s) | Run 3 (s) | Median fit (s) |
|---|---:|---:|---:|---:|
| Original GBR | 10.640 | 10.604 | 10.967 | **10.640** |
| Direct-swap HistGBR | 0.286 | 0.326 | 0.313 | **0.313** |

| Measurement | Original GBR | Direct HistGBR | Difference |
|---|---:|---:|---:|
| Fit time (median) | 10.640 s | 0.313 s | **−10.327 s** |
| Total pipeline (median) | 10.642 s | 0.316 s | −10.326 s |
| MAE (test) | 13.06 | 13.10 | +0.04 (0.3%) |
| RMSE (test) | 18.17 | 18.17 | −0.01 (0.0%) |
| R² (test) | 0.8087 | 0.8088 | +0.0001 |
| Peak RAM | 186 MB | 184 MB | −2 MB |
| Best iteration | 200 (fixed) | 200 (no ES) | — |

**Median speedup: 34.00× | Fit-time reduction: 97.1%.** Quality is essentially identical to GBR (RMSE equal, R² marginally higher, MAE +0.04 within 0.3%). No test tuning; original test partition unaltered.

## 5. Inference compatibility (A4) — VERDICT: PASS

A new direct-swap artifact `ml/models/rul_histgb_direct_experiment.pkl` (+ `_scaler.pkl`, `_meta.pkl` with `experiment: True`) was saved and independently load-tested:

| Check | Result |
|---|---|
| Loaded type | `HistGradientBoostingRegressor` |
| Feature names match meta | True |
| Input shape expected / `n_features_in_` | (100, 17) / 17 |
| Prediction shape | [100] |
| Predictions finite | True |
| Experimental scaler matches production scaler (means equal) | True |
| `n_iter_` / `early_stopping` | 200 / False |
| Production `rul_turbofan.pkl` + inference code untouched | True |

Compat JSON: `ml/evaluation/dof_rul_val_compat.json`.

## 6. Acceptance gates

| Gate | Criterion | Result |
|---|---|---|
| A — Performance | ≥30% fit reduction | **PASS** — 97.1% (10.640 → 0.313 s; 34.00×) |
| B — Quality | no material MAE/RMSE deterioration; R² reported | **PASS** — ΔRMSE −0.01, ΔMAE +0.04 (0.3%), ΔR² +0.0001; all within 2% tolerance; quality essentially identical |
| C — Reproducibility / leakage | same data/features/split/target, recorded seed, leakage-safe | **PASS** — seed 42, 3 independent runs, leakage audit PASS |
| D — Compatibility | artifact loads + predicts; production inference unchanged | **PASS** |

## 7. Final acceptance status

# **VALIDATED EXPERIMENTAL CANDIDATE**

The direct-swap `HistGradientBoostingRegressor` is validated as a clean, leakage-free, 34.00× faster alternative to the production `GradientBoostingRegressor` on C-MAPSS FD001, with predictive quality essentially identical (RMSE 18.17 = 18.17, R² 0.8087 → 0.8088). All four gates pass.

**This validation does not authorize production migration.** The production M-05 remains `GradientBoostingRegressor` (`rul_turbofan.pkl`, hash unchanged). Migration requires explicit Project Manager authorization. C-MAPSS is simulated turbofan data — this result does not constitute real-oilfield validation and makes no TRL-5 or Overlap > 80% claim.

## 8. Artifacts (all experimental, separate names)

- `ml/models/rul_histgb_direct_experiment.pkl` (+ `_scaler.pkl`, `_meta.pkl`) — validated direct-swap artifact.
- `ml/models/rul_histgb_experiment.pkl` (HP+ES, prior) — unchanged.
- `ml/models/rul_turbofan.pkl` (production) — **unchanged**.
- `ml/evaluation/dof_rul_val_leakage.json`, `dof_rul_val_compat.json`, `dof_rul_val_{gbr,histgb_direct}_run{1,2,3}.json`, `dof_rul_final_validation_summary.json`.
- Scripts: `scripts/dof-perf/dof_rul_final_validation.py` (validation), `scripts/dof-perf/dof_rul_experiment.py` (prior experiment).

## 9. Limitations

1. C-MAPSS FD001 is **simulated** turbofan data, not real oilfield — the speedup is demonstrated on a benchmark, not operational data.
2. 2-core / no-GPU sandbox; absolute timings are hardware-specific but the relative speedup (HistGBR ≫ GBR) is expected to hold or widen on more cores (HistGBR is OpenMP-parallel; GBR is single-threaded).
3. The direct-swap isolates the GBR stage only; the full `train_rul.py` pipeline also trains RF + XGBoost (not addressed here).
4. No TRL-5 or Overlap claim (see `DOF_OVERLAP_ACCEPTANCE_REPORT.md` — Overlap formula BLOCKED).

---
*Independent re-validation on 2026-12-02. All timings are wall-clock `time.perf_counter()` (3 independent process-isolated runs, median) and `resource.getrusage` peak RSS. Production artifacts preserved untouched.*
