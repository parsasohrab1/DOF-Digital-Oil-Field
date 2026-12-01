# DOF Sorush Algorithm Identity Report

**Status:** CORRECTED — original algorithm identity restored from repository evidence.
**Date:** 2026-12-01 · **Branch:** `parsa` · **Basis commit:** `7028dbd` (remote `origin/parsa`, verified via `git ls-remote`).

## 1. Executive summary

**"Sorush QL" is not an algorithm.** It is the **task name** for the Sorush-field
liquid-flow-rate regression: `ql` is the target variable `ql_stb_d` (q_L, stock-tank
barrels per day — standard petroleum-engineering notation), and "Sorush" is the
dataset/domain qualifier (Sorush oil field, Barjouei et al. 2021 supplementary data).

The misleading classification of "Sorush QL" as a standalone ML algorithm
originated from reading the **artifact filename** `sorush_ql.pkl` (named after the
`ql` target) as an algorithm name, then listing it as an algorithm/model row in
documentation tables without naming the actual underlying estimator.

Restored identity (from repository evidence):

| Role | Actual algorithm | Evidence |
|---|---|---|
| Production model `sorush_ql.pkl` | **XGBoost** (`xgboost.XGBRegressor`) | `sorush_ql_meta.pkl` → `model_type='xgboost'`; `train_sorush.py:46,60-67` |
| LOWO group-generalization experiment `sorush_ql_lowo_model.joblib` | **ExtraTrees** (`sklearn.ensemble.ExtraTreesRegressor`) | `sorush_ql_lowo_spec.json` → `"model": "ExtraTreesRegressor(n_estimators=300, min_samples_leaf=2)"`; `evaluate_group_generalization.py:40,101` |

The XGBoost production model and the ExtraTrees LOWO experiment are **distinct
implementations** and remain so — they are not merged, renamed, or deleted.

## 2. Investigation method

Inspected, all at commit `7028dbd`:
- `ml/training/train_sorush.py` (full source).
- `ml/models/sorush_ql_meta.pkl` — disassembled with `pickletools.dis` (**no unpickling / no code execution**, safe).
- `ml/models/sorush_ql_lowo_spec.json`.
- `ml/training/evaluate_group_generalization.py`.
- `ml/training/common.py` (`save_meta` → `joblib.dump` of a primitive dict).
- Git history of `ml/training/train_sorush.py` and `ml/models/sorush_ql.pkl`.

## 3. Git commit evidence (originality)

`sorush_ql.pkl` and `train_sorush.py` first appear at commit **`b19001b`** —
"Replace synthetic ML data with real industrial datasets". The meta at that
commit already records `model_type='xgboost'`, and it has remained `xgboost`
through `7028dbd` (current tip). **No algorithm swap occurred** — XGBoost is the
original and continuous production identity.

The ExtraTrees LOWO experiment was added later, at commit **`19a9d9a`** —
"eval(ml): group-based validation for Sorush QL and ESP classifier" — as a
distinct group-generalization evaluation, not as a replacement for the production
XGBoost model.

```
b19001b  Replace synthetic ML data with real industrial datasets   ← sorush_ql.pkl (XGBoost) born here
490b3f9  fix(ml): repair 6 defects in AdvancedLSTMModel; add focused test suite
19a9d9a  eval(ml): group-based validation for Sorush QL and ESP classifier   ← ExtraTrees LOWO added here
7028dbd  docs(ml): ML development report                             ← current origin/parsa tip
```

## 4. Where the incorrect identity originated

`train_sorush.py` saves the best-of-four regressor as `sorush_ql.pkl` — the
filename encodes the **target** (`ql`), not the **algorithm**. Documentation then
listed "Sorush QL" as a model/algorithm row:

- `ml/docs/ML_STATE_REPORT.md` — inventory row `| Sorush QL | … |`.
- `ml/evaluation/ML_EVALUATION_SUMMARY.md` — before/after row `| Sorush QL | … |`.
- `backend/ml-inference-service/ML_DEVELOPMENT_REPORT.md` — dataset→consumer cell `Sorush QL regression`.

In none of these was the actual estimator (XGBoost) named, so "Sorush QL" read as
an algorithm name. The artifact **metadata was always correct** (`model_type='xgboost'`);
only the human-readable doc/registry labels were misleading.

## 5. Before / after naming map

| Location | Before (misleading) | After (corrected) |
|---|---|---|
| `ML_EVALUATION_SUMMARY.md` result row | `Sorush QL` | `Sorush QL (XGBoost)` |
| `ML_EVALUATION_SUMMARY.md` caveat bullet | `- **Sorush QL**: …` | `- **Sorush QL (XGBoost regressor; target ql_stb_d)**: …` |
| `ML_STATE_REPORT.md` dataset→consumer | `Sorush QL model` | `Sorush QL model (XGBoost)` |
| `ML_DEVELOPMENT_REPORT.md` dataset→consumer | `Sorush QL regression` | `Sorush QL regression (XGBoost; LOWO experiment: ExtraTrees)` |
| `make_evaluation_summary.py` table label | `"Sorush QL"` | `"Sorush QL (XGBoost)"` |
| `make_evaluation_summary.py` chart label | `"Sorush QL"` | `"Sorush QL\n(XGBoost)"` |
| `train_sorush.py` task label (print/title) | `Sorush QL` | **unchanged** — correct as a task label |
| Artifact filenames (`sorush_ql*.pkl/.joblib`) | `sorush_ql…` | **unchanged** — preserved per rules |
| `sorush_ql_meta.pkl` `model_type` field | `'xgboost'` | **unchanged** — already correct |

## 6. Corrected references

1. `ml/evaluation/ML_EVALUATION_SUMMARY.md` — result-table row + caveat bullet.
2. `ml/docs/ML_STATE_REPORT.md` — dataset→consumer cell.
3. `backend/ml-inference-service/ML_DEVELOPMENT_REPORT.md` — dataset→consumer cell.
4. `ml/training/make_evaluation_summary.py` — generator table label + chart label (so future-regenerated reports are correct).

## 7. Preserved implementations and artifacts (unchanged)

- `ml/models/sorush_ql.pkl` — XGBoost production model (weights preserved).
- `ml/models/sorush_ql_scaler.pkl` — StandardScaler (fit on train only).
- `ml/models/sorush_ql_meta.pkl` — metadata (`model_type='xgboost'`, features, metrics, provenance).
- `ml/models/sorush_ql_lowo_model.joblib` — ExtraTrees LOWO model.
- `ml/models/sorush_ql_lowo_spec.json` — LOWO spec (ExtraTrees, 10 engineered features, LOWO overall R²=-1.434).
- `ml/training/train_sorush.py` — training script (4-algorithm harness; source unchanged).
- `ml/training/evaluate_group_generalization.py` — LOWO experiment script.
- `ml/datasets/cleaned/sorush_field_clean.csv` — real Sorush field dataset.
- `ml/evaluation/sorush_ql_metrics.json`, `sorush_lowo_report.json`, `sorush_pred_vs_true.png` — historical results.

## 8. Rules honored

- Original algorithm (XGBoost) restored from Git evidence; no guessing.
- ExtraTrees documented as a later optimization experiment, not merged with XGBoost.
- No XGBoost→ExtraTrees or ExtraTrees→XGBoost rename.
- No model file, weight, scaler, dataset, or validation evidence deleted.
- The liquid-flow-rate prediction task (`ql_stb_d`) is preserved.
- "Sorush" treated as dataset/domain qualifier; `ql_stb_d` as target variable.

## 9. Related factual correction (not identity, found during this pass)

`backend/ml-inference-service/ML_DEVELOPMENT_REPORT.md` §9 stated commits
`b19001b`, `490b3f9`, `19a9d9a`, `7028dbd` were "NOT pushed — authentication
failure (401 Bad credentials)". This is contradicted by `git ls-remote origin`,
which shows `refs/heads/parsa → 7028dbd` with all four commits as ancestors
(verified `git merge-base --is-ancestor <each> origin/parsa`). The push-status
table is corrected to **PUSHED** in the same edit pass; the auth-failure narrative
is removed as factually wrong.
