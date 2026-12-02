# DOF Master Development Report

**Date:** 2026-12-01 · **Execution agent** · **Branch:** `parsa` (worktree `parsa-dev` from `origin/parsa`=`7028dbd`)
**Authority:** ChatGPT = technical PM; this agent = implementation/execution. No new algorithms or architectures introduced.

## 1. Phases completed

| Phase | Status | Output |
|---|---|---|
| 0 — Repo recovery & GitHub reconciliation | ✅ DONE | `7028dbd` vs `2dbcf28` resolved: remote `parsa`=7028dbd (the earlier "moved to 2dbcf28" was a stale local tracking ref). Local `parsa` (a27bc97) is 0-ahead/5-behind (strict ancestor). 372 mode-only mods preserved on the `parsa` checkout; dev done in a separate worktree to avoid touching them. |
| 1 — Sorush identity restoration | ✅ DONE | Production `sorush_ql.pkl` = **XGBoost** (meta `model_type='xgboost'`, since `b19001b`); LOWO experiment = **ExtraTrees** (since `19a9d9a`). "Sorush QL" = task name (ql_stb_d target), not an algorithm. Doc/registry misclassifications corrected. See `DOF_SORUSH_ALGORITHM_IDENTITY_REPORT.md`. |
| 2 — Real-data acquisition | ✅ DONE | Petrobras 3W subset (24 real instances, SHA-256 verified, real-only) + Volve daily/monthly production (SHA-256 verified). MetroPT-3 BLOCKED (incompatible + acquisition broken). See `DOF_REAL_DATA_ACQUISITION_REPORT.md`. |
| 3 — Model/dataset compatibility matrix | ✅ DONE | See `DOF_MODEL_DATASET_COMPATIBILITY_MATRIX.md`. Only compatible pairings trained. |
| 4–5 — Data prep & training | ✅ EXECUTED (3 experiments) | Volve XGBoost, Volve LSTM, 3W IsolationForest. All preserved their existing algorithm/architecture. **No improvement achieved** — see `DOF_MODEL_TRAINING_RESULTS.md`. |
| 6 — Independent validation | ✅ DONE | Leakage-safe held-out test evaluation; no test tuning. See `DOF_INDEPENDENT_VALIDATION_REPORT.md`. |
| 7 — TRL-5 readiness | ✅ ASSESSED | No model at TRL-5. See `DOF_TRL5_READINESS_REPORT.md`. |
| 8 — Reports | ✅ DONE | 8 required reports produced (this file + 7 others). |
| 9 — Git commit & push | see §6 | committed on `parsa-dev`; push status below. |

## 2. Datasets acquired and verified
- **Petrobras 3W subset** — 24 real instances, 907,512 labeled clean rows, wells 1/2/19/10, CC BY 4.0. Manifests + per-file SHA-256.
- **Volve daily production** — 7,862 producing-days, 5 OP wells, 2007–2016, CC BY 4.0. Manifest + SHA-256.
- **Volve monthly production** — acquired (supplementary).
- MetroPT-3 — not acquired (BLOCKED).

## 3. Models trained (existing algorithms only)
| Model | Algorithm (preserved) | Dataset | Result |
|---|---|---|---|
| Volve oil-rate regression | XGBoost (Sorush hyperparams) | Volve | chrono R²=−5.09; cross-well R²=−45.64 — **not improved** |
| Volve forecast | Keras LSTM (M-03 arch) | Volve well 5599 | MAPE 228% vs persistence 9% — **lost to persistence** |
| Volve forecast (differenced target) | Keras LSTM (M-03 arch; target=Δoil_rate) | Volve 5 wells | MAPE 4361% vs persistence 9% (0/5 wells); recon check passes — **lost (cumulative error compounding)** |
| 3W anomaly (raw sensors) | IsolationForest (M-01) | 3W | recall 0.9% @5% FAR — **not improved** |
| **3W anomaly (windowed-stat features)** | **IsolationForest (M-01)** | 3W | **recall 10.65% @3.8% FAR, P=0.991, 3/9 insts — 12× over raw-sensor (improvement)** |
| **Bearing fault (hyperparam-tuned)** | **LightGBM (preserved)** | CWRU (lab) | **acc 0.9630→0.9652, macroF1 0.9691→0.9709 — improved (val-selected, test untouched)** |
| M-02 failure (hyperparam-tuned) | XGBoost (preserved) | ESP (lab) | macroF1 0.8838→0.8717 — not improved |
| RUL (hyperparam-tuned) | GradientBoosting (preserved) | C-MAPSS (sim) | RMSE 18.17→18.44, R² 0.8087→0.8030 — not improved |
| Sorush QL (hyperparam-tuned) | XGBoost (preserved) | Sorush (REAL field) | R² 0.9831→0.9828 — not improved (MAE/MAPE up but R²/RMSE down; mixed) |
| Federated (hyperparam-tuned) | FedAvg of LR (preserved) | ESP (real industrial) | acc 0.8766→0.8766 — not improved (original config already grid-optimal) |

## 4. Models improved or not improved
- **Improved (2):** (1) M-01 anomaly detector — windowed-stat feature representation (algorithm preserved) gives **12× recall improvement** over the raw-sensor run on real 3W oilfield data (0.9% → 10.65%) at comparable FAR, near-perfect precision (0.991). Does **not** yet beat the Pump baseline (R=0.47); same-well subtle anomalies remain undetectable. (2) **Bearing fault classifier — LightGBM hyperparameter optimization** (algorithm preserved; learning_rate 0.1→0.05, min_child_samples 20) gives acc 0.9630→0.9652 and macroF1 0.9691→0.9709 on the same CWRU held-out test; config selected on a separate val set (test untouched); both metrics improved (not a single-metric artifact). Small but genuine; lab data (not oilfield).
- **Not improved / failed / blocked:** Volve XGBoost (negative R²), Volve LSTM on level target (lost to persistence, MAPE 228%), Volve LSTM on differenced target (lost to persistence on 0/5 wells, MAPE 4361% — cumulative error compounding; reconstruction logic verified correct), 3W raw-sensor IsolationForest (0.9% recall), Sorush cross-field transfer (BLOCKED — feature contract), M-02 failure hyperopt (macroF1 down), RUL hyperopt (RMSE/R² down), Sorush QL hyperopt (R²/RMSE marginally down — mixed), Federated hyperopt (original config already grid-optimal), M-04/M-05/ESP (no compatible new dataset; retained on original data).
- These failures are reported honestly, not concealed.

## 5. Tests executed & outcomes
- `python -I inspect_model_metas.py` — safe metadata disassembly (no unpickle): confirmed algorithm identities.
- `python -I dof_volve_xgb.py` — Volve XGBoost train+eval: completed, negative R².
- `python -I dof_volve_lstm.py` — Volve LSTM train+eval: completed, lost to persistence.
- `python -I dof_volve_lstm_diff.py` — Volve LSTM on differenced target (M-03 arch preserved): completed, lost to persistence on 0/5 wells (MAPE 4361% vs 9%); reconstruction logic verified correct (max err 2.3e-4).
- `python -I dof_3w_acquire.py` — 3W selective download + inspect: 24 files, SHA-256 verified.
- `python -I dof_3w_isoforest.py` — 3W IsolationForest train+eval: completed, 0.9% recall @5% FAR.
- `python -I dof_3w_isoforest_windowed.py` — 3W IsolationForest + windowed-stat features: **12× recall improvement** (0.9%→10.65%), P=0.991 @3.8% FAR.
- `python -I dof_existing_hyperopt.py` — hyperparam optimization of 4 existing tree models (failure/bearing/RUL/Sorush): **bearing improved** (macroF1 0.9691→0.9709, acc 0.9630→0.9652); failure/RUL/Sorush not improved.
- `python -I dof_federated_hyperopt.py` — Federated (FedAvg LR) C & rounds tuning: not improved (original config already grid-optimal, acc 0.8766).
- `python -I dof_train_profile.py` — **Training Performance Audit baseline profiling** (7 models): baseline sequential total **146.03s**; bottlenecks forecast 73.3s (LSTM, already ES), RUL 36.7s (GBR), failure 27.3s (GBR+RF).
- `python -I dof_train_earlystop.py` — **safe early-stopping** (XGB/LGBM only, val-selected, test untouched) for failure/bearing/sorush: failure 2.28×, bearing 1.63×, sorush 1.06× — **all quality preserved**; optimized pipeline total **130.00s (−11.0%)**.
- `bash dof_train_parallel.sh` — parallel batch (concurrency=2): 132.65s (−9.3%) but per-job contention inflation → **marginal/not adopted** on 2-core hardware.
- `python -I dof_rul_experiment.py` — **isolated M-05 RUL acceleration experiment** (HistGradientBoostingRegressor vs production GradientBoostingRegressor, identical FD001 test, 3-run median): GBR fit 10.71s → HistGBR 0.225s (**47.6× / 97.9% reduction**), RMSE 18.17→18.29 (+0.12), R² 0.8087→0.8062 (−0.0025) — within 2% tolerance; all gates A–D pass → **ACCEPTANCE CANDIDATE (experimental, no production migration)**. See `DOF_RUL_ACCELERATION_EXPERIMENT.md`. (Direct-swap reference: 32.3× with RMSE identical, R² +0.0001.)
- `python -I dof_rul_final_validation.py` — **final independent validation of the direct-swap HistGBR** (Workstream A): 3 independent process-isolated runs — GBR median 10.640s → direct-swap HistGBR 0.313s (**34.00× / 97.1%**), RMSE 18.17=18.17, R² 0.8087→0.8088 (+0.0001), RAM 186→184MB; engine-level leakage audit PASS (train∩val=∅, scaler train-only, no internal ES split); inference compat PASS → **VALIDATED EXPERIMENTAL CANDIDATE** (no production migration). See `DOF_RUL_FINAL_VALIDATION.md`.
- **Real-field model compatibility audit** (Workstream B): inventoried 3W/Volve/Sorush (real oilfield) vs Pump (industrial)/ESP/CWRU (lab)/C-MAPSS (sim); audited M-01/M-02/M-03/Sorush-QL vs each real dataset — M-01↔3W HIGH (prior failed, refined re-attempt recommended for PM approval), M-03↔Volve HIGH (prior failed, **excluded**), M-02↔3W WEAK, Sorush↔Volve BLOCKED (4/4 features missing). **Overlap BLOCKED** (formula undefined); **no TRL-5**. See `DOF_REAL_FIELD_MODEL_COMPATIBILITY_MATRIX.md`.
- **Model quality + coverage + real-field improvement audit** (no training, no production changes): per-model quality gaps — M-01 recall 0.474, M-02 minority recall 0.176 on unseen ESPs, M-03/M-04 LSTM worse than persistence (R²=−1.36), Sorush LOWO R²=−1.43; M-05 + Bearing adequate on their benchmarks. **Coverage definition BLOCKED** (only code-coverage gates exist: pytest 60%). M-01 Petrobras (3W) failure analysis complete (root causes: same-well subtle anomalies, no per-well normalization, threshold miscalibration); highest-value feasible candidate = M-01↔3W refined IF (PM approval). Prioritized roadmap ranks M-02 device-grouped + class balancing first (existing data, direct generalization fix). See `DOF_MODEL_QUALITY_AUDIT.md`, `DOF_MODEL_COVERAGE_AUDIT.md`, `DOF_REAL_FIELD_IMPROVEMENT_ROADMAP.md`.
- **M-02 device generalization improvement experiment** (PM-authorized, controlled; XGBoost only, no production replacement): reproduced baseline (random split 0.8838 = prod exact; GroupKFold 0.6065/0.1795 matches report). Nested LODO(11)×inner GroupKFold(3), 4 configs (B0/B1 balanced weight/B2 tuned HP/B3 thresholds). **Result: NOT ACCEPTED.** B1 best — macroF1 +0.0020 vs B0 (within noise, std 0.13–0.16); MisalignR 2-fold 0.589→0.694 (improved) but worst-device regressed materially (dev 10: 0.323→0.196); B2/B3 strictly worse (overfit inner-val). Binding constraint = data structure (Misalignment in only 2/11 devices). **Production M-02 NOT migrated.** See `DOF_M02_DEVICE_GENERALIZATION_EXPERIMENT.md`.
- **Product execution & demo readiness mission** (2026-12-02; execution mode, minimal authorized fixes): DOF runs natively without Docker — frontend build + browser validation (0 console errors), auth/ml-inference/api-gateway healthy, JWT auth end-to-end, **3/3 committed production artifacts load and serve real inference** (failure 0.0144 on Normal ESP lab row; anomaly 0.0 on normal pump row; LSTM forecast 3 steps, confidence 0.7952), 15/15 API checks PASS, **backend pytest 214/214 PASS** (was 186P/3F/5E; 100% coverage on gated modules; no test modified). Fixes: lazy annotations in `advanced_lstm_model.py` (P1 startup), sklearn imports out of TF try-block (P1 /forecast 500), redis ping-guards ×4 (P1 /token 500 — activated the code's own in-memory fallback), missing declared deps installed (tensorflow-cpu 2.22 replacing unfulfillable 2.15 pin on py3.12, confluent-kafka, fastavro, opcua). Docs: `docs/reports/DOF_EXECUTION_READINESS_REPORT.md`, `docs/DOF_STARTUP_GUIDE.md`, `docs/DOF_DEMONSTRATION_GUIDE.md`, evidence in `docs/reports/evidence/`. **READY WITH LIMITATIONS** (3/15 services; sqlite dev DB; no Kafka/Redis infra). No production artifact changed.
- Git integrity: `git ls-remote origin` (authoritative remote HEAD), `git merge-base --is-ancestor`, `git cat-file -e` on all 22 model blobs.

## 6. Git commits & push
- **Worktree branch:** `parsa-dev` (created from `origin/parsa`=`7028dbd`).
- **Commit(s):** see `git log parsa-dev` after this session — staged in-scope files only (8 reports + 4 corrected docs + new artifacts/datasets/manifests + scripts). The **372 mode-only modifications are excluded** (they live on the separate `parsa` checkout and are never staged).
- **Push target:** `origin/parsa`. Local `parsa-dev` is a fast-forward of `7028dbd` (no force, no rewrite, no `main` touched). Push status is reported in the final reply.

## 7. Remaining blockers
1. **Overlap > 80%** — BLOCKED (official formula not found anywhere in the repo; see `DOF_OVERLAP_ACCEPTANCE_REPORT.md`).
2. **TRL-5** — not achieved for any model (relevant-environment real-oilfield validation failed/blocked for all attempted).
3. **Sorush cross-field transfer** — BLOCKED (Volve lacks oil_gravity + GLR features).
4. **M-05 real-oilfield RUL** — BLOCKED (no real run-to-failure dataset).
5. **M-03/M-04 persistence gate** — unresolved (LSTM loses to persistence on both Pump and Volve).
6. **3W anomaly at usable FAR** — IsolationForest on raw sensors does not separate same-well subtle anomalies.

## 8. Exact next execution step
The highest-value next steps (any one unblocks a model toward TRL-5), in priority order:
1. **M-01 anomaly feature engineering (within IsolationForest family):** replace raw-sensor per-row features with windowed statistics / derivatives and re-evaluate on 3W at 5% FAR — may recover recall without changing the algorithm.
2. **M-03 forecast target/strategy:** forecast a differenced or rate-of-change target, or shorter horizon, to give the LSTM a chance to beat persistence on Volve (architecture preserved).
3. **Sorush cross-field:** acquire a dataset that includes oil_gravity + GLR (or engineer proxies) to enable `sorush_ql.pkl` transfer evaluation.
4. **Overlap:** obtain the official formula from the PM to unblock the 80% criterion.

## 9. Separation of verified facts from estimates
- **Verified:** all commit SHAs, file SHA-256, model algorithm identities (meta disassembly), all training metrics (printed by execution), remote state (`git ls-remote`), 372 mode-only preservation.
- **Estimates/assumptions:** none presented as fact. Sample-size limitations and wide confidence are stated explicitly in the validation report.
