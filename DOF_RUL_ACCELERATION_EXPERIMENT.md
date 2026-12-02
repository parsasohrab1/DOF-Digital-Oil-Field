# DOF — M-05 RUL Controlled Acceleration Experiment

**Date:** 2026-12-02
**Branch:** `parsa-dev` @ `0d3b03d` → this experiment commit
**Scope:** isolated scientific experiment only. **No production migration.** The original `GradientBoostingRegressor` remains the official M-05 implementation unless the Project Manager explicitly authorizes a future migration.

**Research question:** Can `HistGradientBoostingRegressor` provide a meaningful training-time reduction compared with the existing `GradientBoostingRegressor` while preserving predictive quality?

---

## 1. Original model identity

| Attribute | Value |
|---|---|
| Model | `sklearn.ensemble.GradientBoostingRegressor` |
| Artifact | `ml/models/rul_turbofan.pkl` (production, **untouched**) |
| Verified type | `GradientBoostingRegressor` (loaded + confirmed) |
| Hyperparameters | `n_estimators=200, max_depth=4, learning_rate=0.1, random_state=42` |
| Selection rule | `max R²` among {RF, GBR, XGB} — GBR selected as best (existing methodology, `train_rul.py:62`) |
| Entry point | `ml/training/train_rul.py` |

## 2. Experimental model identity

| Attribute | Value |
|---|---|
| Model | `sklearn.ensemble.HistGradientBoostingRegressor` |
| Artifact | `ml/models/rul_histgb_experiment.pkl` (**separate name** — never overwrites `rul_turbofan.pkl`) |
| Sidecars | `rul_histgb_experiment_scaler.pkl`, `rul_histgb_experiment_meta.pkl` (`experiment: True`, "do not use as production") |
| Selected config | `max_iter=200, max_leaf_nodes=31, learning_rate=0.1, max_depth=None, early_stopping=True, validation_fraction=0.1, n_iter_no_change=10, random_state=42` |
| Best iteration (native ES) | `n_iter_ = 57` (stopped early out of max_iter 200) |
| Entry point | `scripts/dof-perf/dof_rul_experiment.py` (mode `histgb_hp`) |

## 3. Dataset provenance

| Attribute | Value |
|---|---|
| Dataset | NASA C-MAPSS FD001 (simulated turbofan degradation) — **simulated, not real oilfield** |
| Files | `cmapss_fd001_train_split.csv`, `cmapss_fd001_val_split.csv`, `cmapss_fd001_test.csv` |
| Features | 17 sensor/setting features (from `feature_specs.json["datasets"]["cmapss"]["features"]`) |
| Target | RUL (Remaining Useful Life, cycles), **piece-wise clipped at 125** for training; metrics vs **true unclipped** test RUL |
| Train rows / engines | 16,138 rows / 80 engines |
| Test | official FD001 held-out set — 100 engines, last observed cycle, published true RUL |

## 4. Exact configuration

Both models use the **identical** data contract: same 17 features, same target (RUL clipped at 125 for training, true unclipped for evaluation), same `StandardScaler` fit on **train only**, same seed (42). The only difference is the estimator class and its hyperparameters.

| Element | Original GBR | Experimental HistGBR |
|---|---|---|
| Class | `GradientBoostingRegressor` | `HistGradientBoostingRegressor` |
| Iterations | `n_estimators=200` (fixed) | `max_iter=200`, ES-stopped at **57** |
| Tree depth | `max_depth=4` | `max_leaf_nodes=31, max_depth=None` |
| Learning rate | `0.1` | `0.1` |
| Early stopping | none (native GBR lacks it) | `early_stopping=True, validation_fraction=0.1, n_iter_no_change=10` |
| Seed | 42 | 42 |
| Threading | single-threaded (sklearn GBR) | OpenMP multi-threaded (`OMP_NUM_THREADS=2`) |

## 5. Train / validation / test split (preserved from `train_rul.py`)

- **Train / val:** split **by engine unit** (80 train / 20 val) — no engine appears in both. This is the existing leakage protection.
- **Test:** official FD001 held-out set (100 engines, last cycle, published true RUL) — fully separate from train+val.
- **Scaler:** `StandardScaler.fit(Xtr)` on train only; `transform` applied to val + test.
- **HP selection (experimental):** bounded grid (8 configs) evaluated on the **external val split** (engine-grouped, leakage-safe); the **test set never controls selection or stopping**.

## 6. Timing methodology

- Wall-clock from `time.perf_counter()`, fit stage only (load/prep/eval are shared and unchanged).
- **3 controlled runs per configuration** (deterministic seed → identical model; only timing varies); **median** reported.
- Each mode runs in its own OS process → clean per-model peak RSS (`resource.getrusage(RUSAGE_SELF).ru_maxrss`).
- GBR baseline fit runs (s): `[10.714, 10.729, 10.657]` → median **10.714 s**.
- HistGBR (HP+ES) fit runs (s): `[0.252, 0.225, 0.225]` → median **0.225 s**.

## 7. Hardware information

| Resource | Value |
|---|---|
| CPU | Intel Xeon, **2 cores** |
| RAM | 3.9 Gi total, ~3.1 Gi available |
| GPU | **none** (`nvidia-smi` absent) |
| Threading | `OMP_NUM_THREADS=2` (recorded; HistGBR OpenMP) |
| Python | 3.12.16, scikit-learn (existing dependency) |

No new dependencies installed (`HistGradientBoostingRegressor` ships with scikit-learn, already a project dependency). No global thread configuration changed beyond the recorded `OMP_NUM_THREADS=2` for the experiment runs.

## 8. Before / after metrics (identical held-out FD001 test)

### Primary comparison — production GBR vs val-selected HistGBR (native ES)

| Measurement | Original GBR | Experimental HistGBR | Difference |
|---|---:|---:|---:|
| Fit time (median, 3 runs) | 10.714 s | 0.225 s | **−10.489 s** |
| Total pipeline time* | 10.714 s | 0.225 s | −10.489 s |
| MAE (test) | 13.06 | 13.31 | +0.25 |
| RMSE (test) | 18.17 | 18.29 | +0.12 |
| R² (test) | 0.8087 | 0.8062 | −0.0025 |
| Peak RAM | 185 MB | 190 MB | +5 MB |
| Best iteration | 200 (fixed) | 57 (native ES) | — |

\* load+prep+eval+save are shared and unchanged across both models; fit is the only changed stage, so pipeline time ≈ fit time here.

**Speedup: 47.57× | Fit-time reduction: 97.9%**

### Reference configurations (also evaluated, not the primary experimental model)

| Config | Fit (median) | n_iter_ | RMSE | MAE | R² | Notes |
|---|---:|---:|---:|---:|---:|---|
| HistGBR direct swap (same HP as GBR, **no ES**) | 0.332 s | 200 | 18.17 | 13.10 | 0.8088 | **quality essentially identical to GBR** (RMSE equal, R² +0.0001); 32.3× speedup |
| HistGBR native ES (GBR's HP) | 0.326 s | 175 | 18.66 | 13.53 | 0.7985 | native ES stopped at 175; quality slightly regressed (R² −0.0102) |

The direct-swap reference shows the speedup is driven primarily by the **algorithm** (histogram binning + OpenMP parallelism), not by early stopping. Native ES does **not** improve quality on this dataset/config — the no-ES direct swap preserves quality best.

## 9. Memory measurements

| Model | Peak RSS (MB) |
|---|---:|
| Original GBR | 185 |
| Experimental HistGBR (HP+ES) | 190 |

Peak RAM is essentially unchanged (+5 MB, <3%); both are far below the 3.1 GiB available. No memory bottleneck.

## 10. Early stopping behavior

- **Native ES (HP-selected config):** `early_stopping=True, validation_fraction=0.1, n_iter_no_change=10` → stopped at **`n_iter_ = 57`** of `max_iter=200`. The internal validation is 10% of the training data (random rows).
- **Native ES (GBR's HP):** stopped at **175** of 300 → marginal iteration saving, slight quality regression.
- **Behavior finding:** native ES stops aggressively (57) on the val-selected config, yielding the fastest fit (0.225 s) but the slightly lower quality (R² 0.8062 vs 0.8087). On this dataset, ES does not improve quality — the direct swap without ES (R² 0.8088) is the best-quality HistGBR variant.

## 11. Leakage checks

| Check | Result |
|---|---|
| Train/val split by engine (no engine in both) | PASS (preserved from `train_rul.py`) |
| Test = official FD001 held-out (separate engines, last cycle) | PASS |
| `StandardScaler` fit on train only (`n_features_in_=17`, finite means) | PASS |
| HP selection on external val only (test untouched) | PASS |
| Test never controls selection or stopping | PASS |
| **Documented caveat:** HistGBR native ES uses an internal 10% validation carve from `train_split` (random rows); because `train_split` is engine-grouped with multiple cycles per engine, the internal ES validation may contain cycles from engines whose other cycles are in the training portion. This affects **only the stopping iteration**, not the test evaluation (test engines are fully separate). The direct-swap reference (no ES) has no such caveat. | Documented |

## 12. Reproducibility evidence

- Seed 42 throughout (both models); `HistGradientBoostingRegressor(random_state=42)`.
- Identical data files, features, target definition, split, scaler.
- GBR is deterministic → baseline metric variability = 0 across the 3 runs (only timing varies: 10.657–10.729 s).
- HistGBR is deterministic → identical model across runs (timing 0.225–0.252 s).
- 3-run median reported for fit time; metrics computed once (deterministic).
- Experimental artifact reloads and predicts (Gate D): `rul_histgb_experiment.pkl` → `HistGradientBoostingRegressor`, `predict` on held-out samples returns finite values; scaler `n_features_in_` matches production (17).
- Scripts persisted: `scripts/dof-perf/dof_rul_experiment.py`.

## 13. Acceptance gate results

| Gate | Criterion | Result |
|---|---|---|
| **A — Performance** | ≥ 30% lower fit time | **PASS** — 97.9% reduction (10.714 s → 0.225 s; 47.57×) |
| **B — Predictive quality** | no material MAE/RMSE deterioration (tolerance justified below); R² reported | **PASS** — ΔRMSE +0.12 (0.66%), ΔMAE +0.25 (1.9%), ΔR² −0.0025 (0.3%); all within the 2% tolerance. R² reported. Not judged on a single metric. |
| **C — Reproducibility** | same dataset/features/split/target, recorded seed, reproducible eval, no leakage | **PASS** — seed 42, identical contract, 3-run median, leakage checks pass (§11) |
| **D — Compatibility** | experimental artifact loads + predicts via isolated test; production inference unchanged | **PASS** — `rul_histgb_experiment.pkl` loads + `predict` works; `rul_turbofan.pkl` and production inference code untouched |

**Tolerance justification (Gate B):** both estimators are deterministic (seed 42) → metric run-to-run variability is **0**; differences are real model differences, not noise. The 2% tolerance (RMSE ±0.36, MAE ±0.26) is justified by FD001 reporting convention (RMSE reported to 2 decimals; cross-method RMSE in the literature spans 11–25, so a 0.12 difference is < 1% and well within method-to-method variance). The observed ΔMAE (+0.25, 1.9%) and ΔRMSE (+0.12, 0.66%) are within this bound. The direct-swap reference (no ES) shows ΔRMSE ≈ 0 and ΔR² +0.0001, confirming the HistGBR algorithm itself preserves quality.

## 14. Limitations

1. **No production migration.** This is an experiment. The production M-05 remains `GradientBoostingRegressor` (`rul_turbofan.pkl`) until PM approval.
2. **C-MAPSS FD001 is simulated turbofan data**, not real oilfield — the result does not generalize the speedup claim to oilfield datasets.
3. **Native ES internal-val caveat** (§11): the ES stopping criterion uses a random internal carve from `train_split` (potential same-engine-cycle overlap in the stopping decision only). The direct-swap variant avoids this.
4. **2-core / no-GPU hardware:** timings are specific to this sandbox; on different hardware the absolute numbers change but the relative speedup (HistGBR ≫ GBR) is expected to hold or widen (HistGBR scales with cores; GBR is single-threaded).
5. **The 47× figure is for the HP+ES config (n_iter=57).** The cleanest quality-preserving config is the **direct swap (no ES): 32.3× with essentially identical quality (RMSE 18.17, R² 0.8088)** — the more conservative, more defensible acceleration.
6. The experiment isolates the **GBR stage only** (10.714 s). The full RUL pipeline in `train_rul.py` also trains RF + XGBoost (total fit ≈ 36.6 s in the prior audit); this experiment does not address those stages.

## 15. Final experimental status

# **ACCEPTANCE CANDIDATE**

The experimental `HistGradientBoostingRegressor` achieves a **97.9% fit-time reduction (47.57×)** over the production `GradientBoostingRegressor` on the identical FD001 test, with predictive quality preserved within a justified 2% tolerance (RMSE +0.12, MAE +0.25, R² −0.0025). All four acceptance gates (A–D) pass. The direct-swap reference (no ES) achieves **32.3× with essentially identical quality (RMSE equal, R² +0.0001)** — the most conservative acceleration.

**This is an experimental acceptance only.** It does **not** authorize replacing the production M-05 model. The Project Manager must review this evidence and explicitly authorize any production migration. No TRL-5 or Overlap claim is made.

---

*All measurements are wall-clock from `time.perf_counter()` (3-run median) and `resource.getrusage` peak RSS on the 2-core sandbox (§7). Original `rul_turbofan.pkl` and production inference code are preserved untouched.*

---

## 16. Final independent validation (Workstream A — 2026-12-02)

An independent re-validation was performed on the **direct-swap** configuration specifically (`HistGradientBoostingRegressor(max_iter=200, max_depth=4, learning_rate=0.1, random_state=42, early_stopping=False)`), distinct from the HP+ES artifact saved as `rul_histgb_experiment.pkl`. The direct-swap was measured (not previously saved) in §8; this validation re-runs it independently and saves it as a new artifact `rul_histgb_direct_experiment.pkl`. Script: `scripts/dof-perf/dof_rul_final_validation.py`.

### 16.1 Engine-level leakage audit (A2) — VERDICT: PASS

| Check | Result |
|---|---|
| 1. Train ∩ val engine overlap (both from train_FD001) | **none** — 80 train / 20 val engines, disjoint |
| 2. Test = official FD001 protocol (1 row/engine, last cycle) | PASS — 100 test engines, 100 rows |
| 2b. Test unit-ID overlap with train is the standard FD001 re-numbering (separate physical engines), not leakage | documented |
| 3. Scaler fit on train only (refit matches loaded; production `rul_turbofan_scaler.pkl` matches train-fit) | PASS |
| 4. HP selection never uses test | PASS — direct-swap has **no HP search** (fixed config = GBR's HP) |
| 5. No test-derived preprocessing / feature selection | PASS |
| 6. All 17 features identical meaning + ordering across train/val/test | PASS |
| 7. Target clipping: train RUL clipped at 125; test/val evaluated vs true unclipped RUL (test RUL max > 125) | PASS |
| **Direct-swap has NO internal early-stopping split** (`early_stopping=False`) → no same-engine-cycle leakage in stopping | PASS — this is the key advantage over the HP+ES variant (§11 caveat) |

### 16.2 Three independent timing measurements (A3) — separate OS process per run

| Estimator | Run 1 | Run 2 | Run 3 | Median |
|---|---:|---:|---:|---:|
| Original GBR (fit, s) | 10.640 | 10.604 | 10.967 | **10.640** |
| Direct-swap HistGBR (fit, s) | 0.286 | 0.326 | 0.313 | **0.313** |

| Measurement | Original GBR | Direct HistGBR | Difference |
|---|---:|---:|---:|
| Fit time (median) | 10.640 s | 0.313 s | **−10.327 s** |
| Total pipeline (median) | 10.642 s | 0.316 s | −10.326 s |
| MAE (test) | 13.06 | 13.10 | +0.04 (0.3%) |
| RMSE (test) | 18.17 | 18.17 | −0.01 (0.0%) |
| R² (test) | 0.8087 | 0.8088 | +0.0001 |
| Peak RAM | 186 MB | 184 MB | −2 MB |
| Best iteration | 200 (fixed) | 200 (no ES) | — |

**Median speedup: 34.00× | Fit-time reduction: 97.1%** (3 independent process-isolated runs).

### 16.3 Inference compatibility (A4) — VERDICT: PASS

`rul_histgb_direct_experiment.pkl` loads as `HistGradientBoostingRegressor`; `feature_names` match meta; input shape (100, 17) → prediction shape [100]; all predictions finite; experimental scaler matches production scaler (means equal); `n_iter_=200`, `early_stopping=False`. Production `rul_turbofan.pkl` and inference code untouched.

### 16.4 Final validation status

# **VALIDATED EXPERIMENTAL CANDIDATE**

All four gates pass on the direct-swap configuration: **A** (≥30% fit reduction: 97.1%, PASS), **B** (quality: ΔRMSE −0.01, ΔMAE +0.04, ΔR² +0.0001 — all within 2% tolerance and **quality essentially identical to GBR**, PASS), **C** (reproducibility + leakage: PASS), **D** (compatibility: PASS). The direct-swap is the cleanest HistGBR variant: no HP search, no internal early-stopping split, no leakage caveat, **RMSE equal to GBR** and **R² marginally higher**.

**This validation does not authorize production migration.** The production M-05 remains `GradientBoostingRegressor` (`rul_turbofan.pkl`, unchanged). The Project Manager must explicitly authorize any migration. Full standalone report: `DOF_RUL_FINAL_VALIDATION.md`.
