#!/usr/bin/env python3 -I
"""Materialize the B1 (best) experimental artifact separately from production,
and extract 2-testable-fold Misalignment recall from saved per-fold results."""
import json, joblib
from pathlib import Path
import numpy as np, pandas as pd
import xgboost as xgb
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

REPO = Path("/home/z/my-project/dof-audit")
DATA = REPO / "ml/datasets/cleaned/esp_features_clean.csv"
EVAL = REPO / "ml/evaluation"
EXPDIR = REPO / "ml/models/experimental"
EXPDIR.mkdir(parents=True, exist_ok=True)
FEATS = ['median(8,13)', 'rms(98,102)', 'median(98,102)', 'peak1x', 'peak2x', 'a', 'b']
LABELS = ['Normal', 'Unbalance', 'Faulty sensor', 'Rubbing', 'Misalignment']
PROD_HP = dict(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.9,
               colsample_bytree=0.9, eval_metric="mlogloss", random_state=42,
               n_jobs=1, tree_method="hist")

# 1) materialize B1 (balanced-weight XGBoost) on all data — experimental, NOT production
df = pd.read_csv(DATA)
X = df[FEATS].values.astype(np.float32); y = df['label_id'].values.astype(int)
sc = StandardScaler().fit(X)
sw = compute_sample_weight('balanced', y)
m = xgb.XGBClassifier(**PROD_HP).fit(sc.transform(X), y, sample_weight=sw)
joblib.dump(m, EXPDIR / "m02_experimental_xgb_balanced.pkl")
joblib.dump(sc, EXPDIR / "m02_experimental_scaler.pkl")
joblib.dump({"feature_names": FEATS, "label_map": {l: i for i, l in enumerate(LABELS)},
             "config": "B1_balanced_weight (sample_weight=balanced, production HP)",
             "note": "EXPERIMENTAL artifact — fitted on ALL devices for inspection only; "
                     "NOT a production replacement; LODO-validated, not random-split.",
             "lodo_macro_f1": 0.5464, "lodo_misalign_recall_all11": 0.1263},
            EXPDIR / "m02_experimental_meta.pkl")
print("experimental artifact saved (separate from production):")
for f in sorted(EXPDIR.glob("*.pkl")): print(" ", f.name, f.stat().st_size, "bytes")

# 2) extract 2-testable-fold Misalignment recall + present-classes macro-F1
R = json.load(open(EVAL / "dof_m02_device_generalization_experiment.json"))
print("\n=== per-fold Misalignment recall (testable folds = device 4 or 9 held out) ===")
for tag, res in R["phase2_nested_lodo"].items():
    testable = [(f["device"], f["per_class"]["Misalignment"]["recall"], f["macro_f1"])
                for f in res["folds"] if f["device"] in (4, 9)]
    print(f"  {tag}:")
    for dev, r, mf in testable:
        print(f"    hold-out device {dev}: MisalignR={r:.4f}  macroF1={mf:.4f}")
    if testable:
        r2 = np.mean([r for _, r, _ in testable])
        print(f"    -> MisalignR mean over 2 testable folds = {r2:.4f}")
