# DOF — M-02 Device Generalization Improvement Experiment

**Date:** 2026-12-02 · **Basis commit:** `713e286` · **Branch:** `parsa-dev`
**Scope:** one PM-authorized controlled experimental cycle for M-02 XGBoost failure prediction, targeting cross-device generalization. **XGBoost only — no new classifier, no architecture change, no production replacement.** All metrics below are **measured** on leakage-safe device-grouped partitions. This is an honest report of a largely negative result.

---

## 1. Baseline reproduction

| Split | Accuracy | Macro-F1 | Weighted-F1 | Misalignment recall | vs. reference |
|---|---|---|---|---|---|
| Stratified random (device-leaked) | 0.9544 | 0.8838 | 0.9547 | — | **exact match** to production meta (0.9544 / 0.8838 / 0.9547) |
| GroupKFold(5) by `esp_id` | 0.9086 | 0.6065 | — | 0.1795 | matches existing report (0.636 / 0.176) within GroupKFold fold-assignment tolerance |
| Leave-One-Device-Out (11) | 0.9297 | 0.5445* | — | 0.1070* | *all-5-labels macro (absent class → 0); existing report's 0.718 used present-classes-only macro — see §6 |

**Reproduction confirmed.** The stratified-random split reproduces the production metric **exactly** (0.8838), validating the pipeline (7 features, 5-class `label_id`, `StandardScaler` fit on train, XGBoost `n_est=300, max_depth=6, lr=0.1, subsample=0.9, colsample=0.9`, `random_state=42`). The device-grouped GroupKFold reproduces the reported collapse (0.884 → 0.61), confirming that **device leakage inflated the production metric by ~0.27 macro-F1**. The LODO macro-F1 difference vs. the existing report (0.5445 vs. 0.718) is a **methodology choice**, not a discrepancy: this experiment uses the stricter all-5-labels macro (a class absent from both train and test in a fold scores 0), which is more conservative and consistent across all four configs; the existing report averaged over present classes only. Both are reported in §4 for transparency.

## 2. Device-grouped validation design

- **Outer evaluation:** Leave-One-Device-Out (LODO), 11 folds (each ESP held out once). Device-level separation strict: no sample/window/derived record from the held-out device appears in training.
- **Inner validation (model selection):** `GroupKFold(3)` on the **training devices only** (the 10 devices not held out in the outer fold). All hyperparameter selection and threshold tuning occur inside this inner grouped CV — the outer held-out device is never touched until the per-fold config is frozen.
- **Preprocessing integrity:** `StandardScaler` fit on the training partition of each (inner/outer) fold; never on evaluation data.
- **Weighting integrity:** `compute_sample_weight('balanced')` computed on the **training labels only** of each fold; never on evaluation data.
- **No cross-device synthetic oversampling** (no SMOTE / resampling across device boundaries).
- **Five-class task unchanged** (`{Normal, Unbalance, Faulty sensor, Rubbing, Misalignment}`).

### Statistical-power limitation (reported, not worked around)

Misalignment (n=70) exists in **only 2 of 11 devices** (esp_id=4: 52 samples; esp_id=9: 18 samples). Under LODO:
- In **9 of 11 folds** (holding out any device ≠ 4, 9), Misalignment has **0 train and 0 test samples** — the class is neither trainable nor testable.
- Misalignment is testable in **only 2 folds** (hold-out device 4 or 9), and in each, training Misalignment comes from a **single** device.

Per-class Misalignment metrics are therefore aggregated over **n=2 folds** (low statistical power). This is reported honestly; the separation rules were **not weakened** — no device merging, no stratified fallback, no cross-device synthetic oversampling. The all-11-fold Misalignment recall (with 0s for the 9 absent folds) is also reported as a conservative lower bound.

## 3. Exact experimental configurations

All four use the production XGBoost architecture (`tree_method="hist"`, `eval_metric="mlogloss"`, `random_state=42`); only the controlled levers differ.

| Config | Sample weighting | Hyperparameters | Decision thresholds | Bounded HP grid |
|---|---|---|---|---|
| **B0** baseline | none | production (fixed) | none (argmax) | n/a |
| **B1** balanced weight | `balanced` (train-only) | production (fixed) | none (argmax) | n/a |
| **B2** balanced + tuned HP | `balanced` (train-only) | inner-grouped-tuned (per fold) | none (argmax) | 6 configs: `{}`, `max_depth∈{3,8}`, `max_depth=3,lr=0.05,n_est=400`, `min_child_weight=5,reg_lambda=5`, `max_depth=5,lr=0.05,n_est=400,min_child_weight=3` |
| **B3** balanced + tuned HP + thresholds | `balanced` (train-only) | inner-grouped-tuned (per fold) | per-class bias (coordinate ascent on inner-val, grid −0.25…+0.25 step 0.1, 2 passes) | same 6 configs |

## 4. Results — LODO mean across 11 device-held-out folds

| Config | Macro-F1 (mean±std) | Δ vs B0 | Accuracy | MisalignR (all 11) | MisalignR (2 testable folds) | Rubbing F1 | Worst-device macroF1 | Best-device macroF1 | Fit (s/fold) | Peak mem (MB) |
|---|---|---|---|---|---|---|---|---|---|---|
| **B0** baseline | 0.5445 ± 0.1251 | — | 0.9297 | 0.1070 | 0.5887 | 0.2969 | 0.3227 | 0.6923 | 1.12 | 2.5 |
| **B1** balanced weight | 0.5464 ± 0.1617 | **+0.0020** | 0.9242 | 0.1263 | **0.6944** | 0.3163 | 0.1959 | 0.7133 | 1.11 | 2.4 |
| **B2** balanced + tuned HP | 0.5387 ± 0.1752 | −0.0058 | 0.8921 | 0.1228 | 0.6752 | 0.3091 | 0.1287 | 0.7084 | 1.11 | 2.7 |
| **B3** balanced + HP + thresholds | 0.5256 ± 0.1729 | −0.0189 | 0.8768 | 0.1193 | 0.6560 | 0.3070 | 0.1023 | 0.6966 | 1.10 | 2.7 |

### Per-class (mean across 11 folds, all-5-labels)

| Config | Normal P/R/F1 | Unbalance P/R/F1 | Faulty sensor P/R/F1 | Rubbing P/R/F1 | Misalignment P/R/F1 |
|---|---|---|---|---|---|
| B0 | .95/.96/.96 | .91/.94/.92 | .67/.78/.72 | .54/.41/.46 | .60/.11/.18 |
| B1 | .95/.96/.95 | .92/.92/.92 | .70/.74/.72 | .55/.45/.49 | .48/.13/.20 |
| B2 | .93/.95/.94 | .90/.91/.90 | .63/.71/.66 | .51/.42/.45 | .44/.12/.18 |
| B3 | .92/.94/.93 | .89/.89/.89 | .60/.68/.63 | .50/.41/.44 | .42/.12/.18 |

### Per-device macro-F1 (B0 vs B1)

| dev | n_test | B0 macroF1 | B1 macroF1 | Δ | B0 MisalignR | B1 MisalignR |
|---|---|---|---|---|---|---|
| 0 | 252 | 0.3873 | 0.3873 | 0.000 | 0 (absent) | 0 (absent) |
| 1 | 747 | 0.6767 | 0.6976 | +0.021 | 0 (absent) | 0 (absent) |
| 2 | 300 | 0.6923 | 0.6942 | +0.002 | 0 (absent) | 0 (absent) |
| 3 | 420 | 0.6642 | 0.6810 | +0.017 | 0 (absent) | 0 (absent) |
| **4** | 800 | 0.5965 | **0.6614** | **+0.065** | **0.2885** | **0.5000** |
| 5 | 830 | 0.6440 | 0.7133 | +0.069 | 0 (absent) | 0 (absent) |
| 6 | 378 | 0.4797 | 0.4630 | −0.017 | 0 (absent) | 0 (absent) |
| 7 | 684 | 0.3850 | 0.3836 | −0.001 | 0 (absent) | 0 (absent) |
| 8 | 486 | 0.5927 | 0.5917 | −0.001 | 0 (absent) | 0 (absent) |
| **9** | 421 | 0.5479 | 0.5417 | −0.006 | **0.8889** | **0.8889** |
| **10** | 714 | 0.3227 | **0.1959** | **−0.127** | 0 (absent) | 0 (absent) |

### Pooled confusion matrix (B1, all 11 folds concatenated)

True\Pred → Normal, Unbalance, Faulty sensor, Rubbing, Misalignment (rows = true):
- Normal (4801): 4604 / 75 / 53 / 65 / 4
- Unbalance (576): 41 / 510 / 4 / 18 / 3
- Faulty sensor (295): 56 / 4 / 182 / 51 / 2
- Rubbing (290): 84 / 6 / 51 / 142 / 7
- Misalignment (70): 11 / 0 / 4 / 11 / **44**

(B0 pooled Misalignment: 35/70 correct = 0.50 on the 2 testable folds' pooled test; B1: 44/70.)

## 5. Leakage audit

| Control | Status |
|---|---|
| Outer held-out device never in training | PASS (LeaveOneGroupOut) |
| Scaler fit on training partition only (per fold) | PASS |
| Sample weights computed on training labels only (per fold) | PASS |
| Hyperparameters selected inside inner GroupKFold on training devices only | PASS (B2/B3) |
| Thresholds tuned on inner-validation only (never outer test) | PASS (B3) |
| No cross-device synthetic oversampling | PASS (none used) |
| No evaluation-fold data used for weights/stats/HP/thresholds | PASS |
| Five-class task unchanged | PASS |

**Device leakage is demonstrably absent.** The only data touching the outer held-out device is the final prediction + metric computation.

## 6. Comparison and trade-offs

- **B1 (balanced weighting) is the best of the four** on Macro-F1 (+0.0020 vs B0) and on minority-class detection (MisalignR 2-fold: 0.5887 → 0.6944; MisalignR all-11: 0.107 → 0.126; Rubbing F1: 0.297 → 0.316). The MisalignR gain is real and concentrated on the device-4-held-out fold (0.2885 → 0.5000); device-9-held-out is stable at 0.8889 across all configs.
- **The Macro-F1 improvement is within noise.** Δ = +0.0020 against a per-fold std of 0.13–0.16. The improvement is not statistically meaningful at n=11 folds.
- **Worst-device performance regressed materially.** Device 10: B0 macroF1 0.3227 → B1 0.1959 (−0.127). The balanced weighting that helps minority classes on device 4 over-penalizes Normal on device 10 (a Normal-heavy device: 639/714 Normal). This is the core trade-off: class weighting trades majority-class precision on some devices for minority-class recall on others.
- **B2 (HP tuning) and B3 (thresholds) are strictly worse** than B1 on Macro-F1 (−0.0058, −0.0189) and on worst-device (0.129, 0.102 vs B1's 0.196). The inner-val/outer gap is large and unstable (e.g., device 10: inner-val macroF1 0.811 → outer 0.129; selected HP varies across folds: `{}` 4×, `max_depth=3` 1×, `max_depth=8` 2×, complex configs 3×). This is **overfitting to the inner-validation set** — the bounded HP search and threshold tuning fit inner-val noise rather than learning transferable structure, because the 10-device training pool (with Misalignment in only 1–2 of them) is too small to support stable HP selection.
- **Stability degraded** across B1→B3: macro-F1 std rises 0.125 → 0.162 → 0.175 → 0.173; worst-device falls 0.323 → 0.196 → 0.129 → 0.102. More tuning → less stable generalization, the opposite of the objective.

## 7. Acceptance decision

| # | Criterion | Result |
|---|---|---|
| 1 | Device leakage demonstrably absent | **PASS** (§5) |
| 2 | Macro-F1 improves vs grouped baseline | **MARGINAL/FAIL** — B1 +0.0020 (within noise, std 0.13–0.16); B2 −0.0058; B3 −0.0189 |
| 3 | Minority-class recall not materially worse | **PASS** — B1 improves MisalignR (0.5887→0.6944 2-fold; 0.107→0.126 all-11) and Rubbing F1 (0.297→0.316) |
| 4 | Gains not concentrated in 1–2 devices | **FAIL** — worst-device regressed materially (dev 10: 0.323→0.196); macro-F1 gains within noise and unevenly distributed; MisalignR gain concentrated in 1 fold (dev 4) |
| 5 | Results reproducible | **PASS** (random_state=42, deterministic) |
| 6 | No test data used for tuning | **PASS** (§5) |

### Decision: **NOT ACCEPTED.**

Criteria 2 (macro-F1 improvement) is within noise and criterion 4 (broad, stable gains) fails materially. Although B1 improves minority-class recall (criterion 3), it does so at the cost of a material worst-device regression and unstable, unevenly-distributed gains. B2 and B3 (the HP-tuning and threshold levers) are strictly worse — they overfit the inner-validation set. **A success result is not invented.** The controlled levers available within XGBoost (weighting, bounded HP search, thresholds) did not produce a robust cross-device generalization improvement on this dataset.

## 8. Recommended next step

**Do not migrate the production M-02 model.** The experiment did not meet acceptance.

The binding constraint is **data structure, not algorithm**: Misalignment exists in only 2 of 11 devices, so cross-device generalization for that class is fundamentally a 2-device question. No weighting, HP-tuning, or threshold strategy within the XGBoost family can robustly solve a 2-device minority-class problem — the inner-CV overfits because the training pool contains too few devices bearing the minority class. B1's marginal, uneven gains confirm this ceiling.

Recommended next steps (for PM consideration, **outside this experiment's authorized scope**):
1. **Data acquisition:** more ESP devices with labeled Misalignment and Rubbing faults (the only way to make cross-device generalization for these classes statistically defensible). No unapproved dataset acquisition performed here.
2. If additional devices are not available, **restrict the production M-02 deployment scope** to the device families it generalizes to (report per-device macro-F1 as the operating characteristic), and document that Misalignment/Rubbing detection is not supported on unseen devices — rather than shipping a single global macro-F1 that masks the device-leaked 0.884.
3. The class-balanced variant (B1) may be retained as a **candidate** for devices where minority-class recall is prioritized over majority-class precision, **only with PM approval and only after the worst-device regression (dev 10) is documented in the deployment spec.**

## 9. Artifact protection

| Artifact | Status |
|---|---|
| Production `failure_prediction_v1_model.pkl` / `_scaler.pkl` / `_meta.pkl` | **unchanged** (git-tracked, unmodified) |
| Original `ml/training/train_failure.py` | **unchanged** |
| Existing preprocessing artifacts | **unchanged** |
| Inference service code | **unchanged** |
| Experimental model | `ml/models/experimental/m02_experimental_xgb_balanced.pkl` (separate dir, B1 refit on all data for inspection — NOT production) |
| Experimental scaler/meta | `ml/models/experimental/m02_experimental_scaler.pkl`, `_meta.pkl` |
| Full results | `ml/evaluation/dof_m02_device_generalization_experiment.json` |
| Experiment scripts | `scripts/dof-perf/dof_m02_device_generalization_experiment.py`, `scripts/dof-perf/dof_m02_finalize.py` |

**No production model was replaced. No inference service was changed.** Experimental artifacts are stored in a separate directory. Final migration approval belongs exclusively to the Project Manager.

---
*All metrics measured on leakage-safe device-grouped partitions (nested LODO × inner GroupKFold). Negative results reported honestly; no success invented. The grouped baseline was reproduced; device leakage was eliminated; minority-class recall improved marginally (B1) but overall quality did NOT robustly improve and acceptance was NOT met; production migration is NOT recommended.*
