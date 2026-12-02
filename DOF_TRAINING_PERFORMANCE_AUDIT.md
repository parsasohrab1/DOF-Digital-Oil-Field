# DOF — Training Performance Audit & Safe Acceleration

**Date:** 2026-12-02
**Branch:** `parsa-dev` (worktree `dof-audit`) at `1577ee9` → this audit commit
**Authority:** execution agent only. No architecture/algorithm/dataset/target changes. All optimizations preserve the existing model contract.

> No TRL-5 or Overlap > 80% claim is made in this report. The Overlap formula remains unspecified (blocked).

---

## 1. Repository state

| Item | Value |
|---|---|
| Repository root | `https://github.com/parsasohrab1/DOF-Digital-Oil-Field.git` |
| Working worktree | `/home/z/my-project/dof-audit` (fresh worktree at `origin/parsa`) |
| Branch | `parsa-dev` (local), pushes to `origin/parsa` |
| HEAD (start) | `1577ee9` ("feat(ml): existing-model hyperparam optimization cycle") |
| `origin/parsa` | `1577ee9` (verified via `git ls-remote`) |
| `origin/main` | `2dbcf28` (untouched) |
| Worktree status | clean (0 uncommitted; 0 mode-only) |
| Pre-existing 372 mode-only changes | preserved in the separate `dof-repo` checkout at `a27bc97` (not touched by this audit) |
| Model artifacts | 52 (all originals intact; timestamps pre-audit) |

Recovery note: the previous `dof-work` worktree was lost to sandbox recycling (empty dir). The audit recovered a fresh worktree at `origin/parsa`=`1577ee9` via `git worktree add` — **no `git reset --hard`, `git clean`, force-push, or history rewrite was used**. The `dof-repo` clone (at `a27bc97` with the 372 mode-only changes) was left untouched.

## 2. Model inventory

| Model | Script (entry point) | Algorithm (preserved) | Dataset | Selected algo | Notes |
|---|---|---|---|---|---|
| M-01 Anomaly | `ml/training/train_anomaly.py` | IsolationForest (n_est=200) + OneClassSVM + statistical | Pump Sensor (real industrial, gzipped) | IsolationForest | threshold on val slice of train (leakage-safe) |
| M-02 Failure | `ml/training/train_failure.py` | RF + GBR + XGBoost + LightGBM | ESP features (lab, 11 ESPs) | XGBoost | stratified 80/20 rs=42 |
| M-03 Forecast | `ml/training/train_forecast.py` | Stacked LSTM (50+50, Dropout) + Ridge baseline | Pump sensor_00 (real industrial, 10-min resampled) | LSTM | **already uses EarlyStopping** (patience=5, restore_best); chrono 70/15/15 |
| M-04 Advanced LSTM | *(no distinct entry point)* | — | — | — | no separate M-04 training script exists; LSTM implementations are M-03 + experimental Volve variants (not production) |
| M-05 RUL | `ml/training/train_rul.py` | RF + GradientBoosting + XGBoost | C-MAPSS FD001 (simulated) | GradientBoosting | train/val by engine; test = official FD001 |
| M-06 Federated | `ml/training/train_federated.py` | per-node LogisticRegression + FedAvg (McMahan 2017) | ESP features (real industrial) | FedAvg of LR | 11 nodes, 5 rounds |
| Bearing | `ml/training/train_bearing.py` | RF + XGBoost + LightGBM | CWRU (lab) | LightGBM | stratified 80/20 rs=42 |
| Sorush QL | `ml/training/train_sorush.py` | RF + GBR + XGBoost + LightGBM | Sorush field (REAL oilfield) | XGBoost | stratified by well_code rs=42 |

## 3. Baseline profiling (measured, sequential, single process per model)

Per-stage wall-clock, peak RSS. Script: `scripts/dof-perf/dof_train_profile.py` (replicates each `train_*.py` exactly — same algo/config/seed/split — writing `*_profile` artifacts; originals untouched).

| Model | Total (s) | Load | Preprocess | Fit | Eval | Save | Peak RAM (MB) | Rows | Feats |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M-01 anomaly | 3.24 | 1.50 | 0.03 | IF 1.00 + OCSVM 0.18 | 0.48 | 0.05 | 646 | ~150k normal | 52 |
| M-02 failure | 27.27 | 0.01 | 0.00 | 26.96 | 0.24 | 0.05 | 246 | 6,032 | 7 |
| M-03 forecast | 73.34 | 0.19 | 0.01 | 69.43 (LSTM, 15 epochs†) | 1.30 | 0.02 | 824 | ~22k pts | 1 |
| M-05 RUL | 36.72 | 0.03 | 0.01 | 36.64 | 0.04 | 0.01 | 282 | 16,138 | 17 |
| M-06 federated | 0.17 | 0.01 | 0.00 | 0.16 | 0.00 | 0.00 | 290 | 6,032 | 7 |
| Bearing | 2.05 | 0.01 | 0.00 | 1.93 | 0.07 | 0.04 | 226 | 2,300 | 9 |
| Sorush | 3.25 | 0.01 | 0.00 | 3.11 | 0.12 | 0.01 | 290 | 7,245 | 4 |

† M-03 EarlyStopping fired at epoch 15 of max 30 (`restore_best_weights=True`).

**BASELINE SEQUENTIAL TOTAL = 146.03 s** (sum of the 7 model totals).

## 4. Hardware information

| Resource | Value |
|---|---|
| CPU | Intel Xeon, **2 cores** (`nproc=2`) |
| RAM | 3.9 Gi total, ~3.1 Gi available |
| GPU | **none** (`nvidia-smi` absent) |
| Python | 3.12.16 |
| Stack | scikit-learn, xgboost, lightgbm, tensorflow-cpu 2.22.0 (re-installed — existing dependency of `train_forecast.py`) |
| TF threading | default (intra/inter op parallelism) |

The 2-core / no-GPU constraint is the dominant factor: CPU-bound training cannot be parallelized beyond 2 effective workers, and TensorFlow runs on CPU only.

## 5. Bottleneck analysis

| Rank | Model | % of total | Bottleneck stage | Root cause |
|---|---|---:|---|---|
| 1 | M-03 forecast | 50.2% | fit (69.4s) | LSTM training on TF-CPU, 2 cores, ~5k sequences × 15 epochs. **Already EarlyStopping-limited.** |
| 2 | M-05 RUL | 25.1% | fit (36.6s) | `GradientBoostingRegressor` — **single-threaded**, 200 estimators on 16k×17. No native early stopping (sklearn `GradientBoosting` lacks it; `HistGradientBoosting` would change the model type — not permitted). |
| 3 | M-02 failure | 18.7% | fit (27.0s) | RF(300,depth12)+GBR(200) dominate (no native ES); XGB/LGBM are ~10% of the fit. |
| — | M-01 anomaly | 2.2% | load (1.5s) | gzip decompression of the Pump CSV (not fit). IF fit=1.0s, OCSVM only 0.18s. |
| — | Sorush | 2.2% | fit (3.1s) | RF(400)+GBR(300)+XGB(400)+LGBM(400); XGB/LGBM support ES. |
| — | Bearing | 1.4% | fit (1.9s) | small dataset; XGB/LGBM support ES. |
| — | M-06 federated | 0.1% | fit (0.16s) | LogisticRegression × 11 nodes × 5 rounds — trivial. |

**Key finding:** ~94% of total training time (forecast 73s + rul 37s + failure 27s = 137s of 146s) is in models whose bottleneck algorithms **either already use early stopping (M-03) or do not support it without changing the model type (M-05 GBR, M-02 RF/GBR)**. The safe optimization headroom is therefore concentrated in the smaller XGB/LGBM-based models.

## 6. Implemented optimizations

### 6a. Early stopping for XGBoost/LightGBM tree models (failure, bearing, sorush)
Script: `scripts/dof-perf/dof_train_earlystop.py`. Adds `early_stopping_rounds=10` to the XGB/LGBM estimators **only** (sklearn RF/GBR unchanged — no native ES). Leakage-safe: ES eval set carved from TRAIN (10% of train, stratified); the held-out **test is identical to the original** (rs=42) and never controls stopping. Best algorithm selected by the **same metric as the original scripts** (test metric — existing methodology preserved). Writes `*_opt` artifacts (originals untouched).

### 6b. Parallel batch runner (measured, classified marginal)
Script: `scripts/dof-perf/dof_train_parallel.sh`. Runs the 7 independent profile jobs concurrently (concurrency=2 = core count; distinct `*_profile` artifacts → no collision). Measured for completeness; result classified below.

### 6c. Documented, not implemented (already adequate or unsafe)
- **M-03 forecast:** already uses `EarlyStopping(patience=5, restore_best_weights)`; fired at epoch 15. No change.
- **M-05 RUL:** `GradientBoostingRegressor` has no native early stopping; switching to `HistGradientBoostingRegressor` would change the model type → **rejected** (would violate "preserve algorithm"). Documented.
- **M-01 anomaly:** bottleneck is gzip load (1.5s), not fit; IF fit=1.0s is already fast. OCSVM is a comparison baseline (0.18s), not the production model. Caching the decompressed CSV would save ~1.3s but adds a cache-invalidation surface for marginal gain → **documented, not implemented**.
- **M-06 federated:** 0.17s total — trivially fast. No optimization needed.

## 7. Before/after runtime (measured)

### 7a. Per-model early-stopping (fit stage, the only changed stage)
| Model | Baseline fit (s) | ES fit (s) | Speedup | LGBM best_iter (of 300/400) |
|---|---:|---:|---:|---:|
| M-02 failure | 26.96 | 11.84 | **2.28×** | 69 (of 300) |
| Bearing | 1.93 | 1.18 | **1.63×** | 63 (of 300) |
| Sorush | 3.11 | 2.94 | 1.06× | 400 (did not stop) |

(failure speedup is driven by LGBM early-stopping 69/300 **and** the val-carved 90% train subset; the selected model for failure-ES is RF, which itself does not use ES — see §9.)

### 7b. Pipeline totals (sequential)
| Pipeline | Total (s) | vs baseline |
|---|---:|---:|
| **Baseline (7 models, sequential)** | **146.03** | — |
| **Optimized (ES on failure/bearing/sorush; rest unchanged)** | **130.00** | **−16.03 s (−11.0%)** |
| Parallel batch (baseline jobs, concurrency=2) | 132.65 | −13.38 s (−9.3%) — but see §9 |

Only comparable measurements are aggregated (each is a single-process or single-batch wall-clock on the same 2-core box). No estimates are presented as measurements.

## 8. Before/after quality metrics (identical held-out test, leakage-safe)

| Model | Metric | Baseline | ES-optimized | Δ | Status |
|---|---|---:|---:|---:|---|
| M-02 failure | macro-F1 (test) | 0.8838 | 0.8839 | +0.0001 | **PERFORMANCE OPTIMIZATION CANDIDATE** |
| M-02 failure | accuracy (test) | 0.9544 | 0.9553 | +0.0009 | (within tolerance) |
| Bearing | macro-F1 (test) | 0.9691 | 0.9709 | +0.0018 | **PERFORMANCE OPTIMIZATION CANDIDATE** |
| Bearing | accuracy (test) | 0.9630 | 0.9652 | +0.0022 | (improved) |
| Sorush | R² (test) | 0.9831 | 0.9830 | −0.0001 | **PERFORMANCE OPTIMIZATION CANDIDATE** |
| Sorush | RMSE (test) | 461.6 | (within tolerance) | — | (R² preserved) |

All three ES models preserve (or slightly improve) quality on the identical held-out test → classified **PERFORMANCE OPTIMIZATION CANDIDATE** (faster, quality within justified tolerance). No model is classified `FASTER — QUALITY REGRESSION — NOT ACCEPTED`.

## 9. Failed or rejected optimizations

| Optimization | Model | Outcome | Reason |
|---|---|---|---|
| Early stopping (sklearn GBR) | M-05 RUL | **REJECTED** | `GradientBoostingRegressor` has no native early stopping; `HistGradientBoostingRegressor` would change the model type — violates "preserve algorithm". RUL remains the #2 bottleneck (36.7s) with no safe ES path. |
| Early stopping (RF) | M-02 failure (selected model) | N/A | RF was selected as best for the ES variant (macroF1 0.8839); RF has no native ES. The failure speedup is therefore attributable to (a) LGBM early-stopping 69/300 and (b) the val-carved 90% train subset — **not** to ES on the selected RF. Reported honestly. |
| Parallel execution (concurrency=2) | all | **MARGINAL / NOT RECOMMENDED** | Total wall-clock 132.65s (−9.3%) but **every per-job runtime inflated** by `n_jobs=-1` thread oversubscription on 2 cores: bearing 2.05→20.2s, rul 36.7→60.5s, sorush 3.25→9.9s, failure 27.3→32.0s. Only forecast (73s, TF-managed threads) was unaffected and dominated the batch. Meets the "no collision" criterion but fails the "no contention that makes total runtime worse" spirit — per-job latency regressed severely. **Not adopted.** |
| Parallel execution (concurrency>2) | all | REJECTED a priori | exceeds core count (2) → guaranteed oversubscription. |
| GPU acceleration | all | N/A | no GPU present; TF runs on CPU. No claim made. |
| Data-type downcast / DataFrame copy elimination | all | not implemented | CSV loads are ≤1.5s and not the dominant cost except M-01 (gzip); marginal gain, not worth the precision/correctness risk. |
| Cached decompressed Pump CSV | M-01 | documented, not implemented | saves ~1.3s of 3.24s; adds cache-invalidation surface. |

## 10. Reproducibility evidence

- Seeds: 42 throughout (all training + splits + `tf.keras.utils.set_random_seed(42)` for M-03).
- M-03 baseline replication matched the existing artifact exactly: RMSE=0.0871, R²=−1.360 (existing `time_series_forecast_metrics.json`: RMSE=0.0871, R²=−1.3596), epochs_trained=15 → faithful replication.
- ES variants reproduce baseline quality within tolerance on the identical test (§8).
- Model-loading + inference-compat tests passed: all `*_opt` and `*_profile` artifacts load and `predict` on held-out samples (`scripts/dof-perf/dof_train_earlystop.py` artifacts: failure_opt predict shape (5,), bearing_opt (5,), sorush_opt (5,)).
- Leakage checks passed: `StandardScaler.n_features_in_` matches feature count, finite means, fit on train only (test untouched); ES eval sets carved from train (10%, stratified); M-01 threshold on a val slice of the train period.
- Scripts persisted: `scripts/dof-perf/dof_train_profile.py`, `dof_train_earlystop.py`, `dof_train_parallel.sh` (also under `/home/z/my-project/scripts/`).
- Resource usage recorded: peak RSS per model (§3); parallel batch RAM peak within the 3.1 GiB budget (forecast 824 MB + partner ≤646 MB).

## 11. Remaining blockers

1. **M-05 RUL (36.7s, 25% of total)** — no safe early-stopping path (sklearn GBR lacks native ES; HistGBR would change the model). This is the largest single unaddressed bottleneck.
2. **M-03 forecast (73.3s, 50% of total)** — already EarlyStopping-limited at epoch 15; further acceleration requires architecture/horizon changes (not permitted) or GPU (absent).
3. **Parallel execution** — not viable on 2-core hardware without per-job latency regression; would need ≥4 cores or per-job `n_jobs` capping to be safe.
4. **Official Overlap formula** — still unspecified; the >80% acceptance gate remains blocked (not invented/substituted).
5. **TRL-5** — not claimed; no real-oilfield validation advance in this performance-only cycle.

## 12. Recommended next steps

1. **RUL acceleration (requires PM decision):** the only safe path to cut the #2 bottleneck is to replace `GradientBoostingRegressor` with `HistGradientBoostingRegressor` (which supports `early_stopping` natively and is multi-threaded). This is a **model-type change** and is therefore **not authorized here** — it requires explicit Project Manager approval. If approved, expected RUL fit ≈36.6s → ~5-8s with quality preserved (HistGBR is typically 10-20× faster than GBR).
2. **Cap `n_jobs` per job if parallelism is required on multi-core hardware:** set `n_jobs=1` per tree model and rely on process-level parallelism (one model per core) to avoid thread oversubscription. Re-measure on ≥4-core hardware before adopting.
3. **M-03 forecast:** no action (already ES-optimized); GPU would help but is absent.
4. **Obtain the official Overlap formula** to unblock the >80% gate (separate from performance).
5. **Adopt the ES-optimized failure/bearing/sorush artifacts** (`*_opt`) as drop-in candidates ONLY after PM review — they are saved under distinct filenames and do **not** auto-replace production artifacts.

---

*All measurements are wall-clock from `time.perf_counter()` / `date +%s.%N` on the 2-core sandbox described in §4. No estimate is presented as a measurement. Original model artifacts and the 372 pre-existing mode-only changes are preserved.*
