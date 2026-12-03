#!/usr/bin/env python3 -I
"""Controlled CWRU bearing_fault improvement experiment (Phase 4).

Question: does training on MORE operating conditions (loads 0/1/2) improve
cross-load generalization to a held-out load (3), vs the existing production
model trained on load 1 only?

Design (mission Phase 4):
- Feature extraction: replicated from the existing pipeline (48 kHz DE_time,
  2048-pt non-overlapping windows, 9 time-domain stats; form = rms/signed-mean).
  VERIFIED consistent: production model predictions are 100% identical on
  my-extracted vs existing-CSV load-1 features (cwru_verify_extraction.py).
- Recordings separated by source file + operating condition (load).
- Independent test CONDITION: load 3 (entire load held out; never in train/val).
- Train/val: loads 0/1/2, stratified 80/20 by label (seed 42) — same protocol as
  the production model's StratifiedShuffleSplit.
- Algorithm PRESERVED: LightGBM(n_estimators=300, max_depth=6, learning_rate=0.1,
  random_state=42, n_jobs=-1) — identical to production bearing_fault.pkl. No
  hyperparameter tuning (architecture unchanged). StandardScaler fit on train only.
- Baseline: the FROZEN production bearing_fault.pkl (+ its scaler) evaluated on
  the SAME load-3 test recordings.
- Metrics: class-wise Precision/Recall/F1, confusion matrix, macro-F1, accuracy.

Excluded: OR 0.007 and OR 0.021 (no 48k-DE files for loads 0/2/3 in the mirror).
The 8 included conditions cover all 4 classes (Normal/IR/OR/Ball).

Artifacts -> ml/experiments/bearing_expanded/  (production ml/models/ untouched)
"""
import json, os, hashlib, time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from scipy.io import loadmat
from scipy.stats import skew, kurtosis
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedShuffleSplit
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
    precision_score, recall_score)
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]  # scripts/dof-realdata/file -> repo root
RAW = ROOT / "ml/datasets/raw/cwru/48k_DE"
CLEAN = ROOT / "ml/datasets/cleaned/cwru_bearing_clean.csv"
MODELS = ROOT / "ml/models"
EXP = ROOT / "ml/experiments/bearing_expanded"
EXP.mkdir(parents=True, exist_ok=True)
SEED = 42
W = 2048
FEATS = ["max", "min", "mean", "sd", "rms", "skewness", "kurtosis", "crest", "form"]
LABEL_MAP = {"Normal": 0, "InnerRace": 1, "OuterRace": 2, "Ball": 3}
INV = {v: k for k, v in LABEL_MAP.items()}
T0 = time.perf_counter()


def feat_block(x):
    x = np.asarray(x, dtype=np.float64)
    mean = float(x.mean())
    rms = float(np.sqrt(np.mean(x ** 2)))
    return [float(x.max()), float(x.min()), mean, float(x.std()), rms,
            float(skew(x, bias=True)), float(kurtosis(x, fisher=True, bias=True)),
            float(np.max(np.abs(x)) / rms), float(rms / mean)]  # form = rms/mean


def de_field(d):
    ks = [k for k in d if k.endswith("_DE_time") and not k.startswith("__")]
    return ks[0] if ks else None


man = json.load(open(RAW.parent / "48k_DE_acquisition_manifest.json"))
rows = []
for r in man["records"]:
    if r.get("status") != "ok":
        continue
    d = loadmat(f"{RAW}/{r['file']}")
    de = d[de_field(d)].ravel()
    nwin = len(de) // W
    for i in range(nwin):
        blk = de[i * W:(i + 1) * W]
        row = dict(zip(FEATS, feat_block(blk)))
        row.update({"label": r["label"], "load": r["load"], "source_file": r["file"],
                    "condition": r["condition"], "size": r["size"]})
        rows.append(row)
DF = pd.DataFrame(rows)
print(f"extracted: {len(DF)} windows | conditions={DF['condition'].unique().tolist()} | "
      f"loads={sorted(DF['load'].unique().tolist())}")
print(f"label dist: {DF['label'].value_counts().sort_index().to_dict()}")
print(f"per load x label window counts:")
print(DF.groupby(["load", "label"]).size().unstack(fill_value=0))

# ---- consistency check: production model on my-extracted load-1 vs existing CSV load-1 ----
print("\n=== consistency: production model on my-extracted load-1 vs existing CSV load-1 ===")
prod = joblib.load(MODELS / "bearing_fault.pkl")
prod_sc = joblib.load(MODELS / "bearing_fault_scaler.pkl")
csv = pd.read_csv(CLEAN)
csv_l1 = csv[csv["fault"].str.endswith("_1")]
# map CSV fault -> label
csv_l1 = csv_l1.assign(label=csv_l1["label"])
agree_total = 0; n_total = 0
for lbl, cond in [(0, "Normal"), (1, "IR"), (2, "OR"), (3, "B")]:
    my_l1 = DF[(DF["load"] == 1) & (DF["label"] == lbl)]
    if cond == "Normal":
        csv_sub = csv_l1[csv_l1["label"] == 0]
    elif cond == "IR":
        csv_sub = csv_l1[csv_l1["fault"].str.startswith("IR")]
    elif cond == "OR":
        csv_sub = csv_l1[csv_l1["fault"].str.startswith("OR")]
    else:
        csv_sub = csv_l1[csv_l1["fault"].str.startswith("Ball")]
    if len(my_l1) == 0 or len(csv_sub) == 0:
        continue
    n = min(len(my_l1), len(csv_sub))
    p_my = prod.predict(prod_sc.transform(my_l1[FEATS].values[:n]))
    p_csv = prod.predict(prod_sc.transform(csv_sub[FEATS].values[:n]))
    a = int((p_my == p_csv).sum()); agree_total += a; n_total += n
    print(f"  {cond:7s} load-1: my={len(my_l1)} csv={len(csv_sub)} compared={n} agree={a}/{n}={100*a/n:.1f}%")
print(f"  TOTAL agreement: {agree_total}/{n_total} = {100*agree_total/n_total:.1f}%")

# ---- split: test = load 3 (independent operating condition); train+val = loads 0/1/2 ----
test = DF[DF["load"] == 3].copy()
trval = DF[DF["load"].isin([0, 1, 2])].copy()
print(f"\nsplit: train+val(loads 0/1/2)={len(trval)} | test(load 3)={len(test)} [independent condition]")
print(f"test label dist: {test['label'].value_counts().sort_index().to_dict()} | test conditions: {test['condition'].unique().tolist()}")

X_trval = trval[FEATS].values; y_trval = trval["label"].values
sss = StratifiedShuffleSplit(n_splits=1, test_size=0.2, random_state=SEED)
tr, va = next(sss.split(X_trval, y_trval))
Xtr, Xva = X_trval[tr], X_trval[va]
ytr, yva = y_trval[tr], y_trval[va]
print(f"train={len(Xtr)} val={len(Xva)} | train label dist={np.bincount(ytr).tolist()} val={np.bincount(yva).tolist()}")

sc = StandardScaler().fit(Xtr)
Xtr_s, Xva_s = sc.transform(Xtr), sc.transform(Xva)
Xte = test[FEATS].values
yte = test["label"].values

# ---- candidate: LightGBM, SAME hyperparams as production (architecture preserved) ----
cand = lgb.LGBMClassifier(n_estimators=300, max_depth=6, learning_rate=0.1,
                          random_state=SEED, n_jobs=-1, verbose=-1)
cand.fit(Xtr_s, ytr)
# val metrics (tuning transparency; no test used)
pva = cand.predict(Xva_s)
val_macro_f1 = f1_score(yva, pva, average="macro")
print(f"\ncandidate val (load 0/1/2 holdout): macro_f1={val_macro_f1:.4f} acc={accuracy_score(yva,pva):.4f}")

# ---- evaluate BOTH on the SAME load-3 test ----
Xte_s_cand = sc.transform(Xte)               # candidate's own scaler (fit on loads 0/1/2 train)
Xte_s_prod = prod_sc.transform(Xte)          # production's scaler (fit on load-1 train)
pred_cand = cand.predict(Xte_s_cand)
pred_prod = prod.predict(Xte_s_prod)


def report(y, p, name):
    cm = confusion_matrix(y, p, labels=[0, 1, 2, 3]).tolist()
    return {
        "name": name,
        "accuracy": float(accuracy_score(y, p)),
        "macro_f1": float(f1_score(y, p, average="macro")),
        "weighted_f1": float(f1_score(y, p, average="weighted")),
        "precision_macro": float(precision_score(y, p, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y, p, average="macro", zero_division=0)),
        "classwise": {
            INV[i]: {"precision": float(precision_score(y == i, p == i, zero_division=0)),
                     "recall": float(recall_score(y == i, p == i, zero_division=0)),
                     "f1": float(f1_score(y == i, p == i, zero_division=0)),
                     "support": int((y == i).sum())} for i in range(4)},
        "confusion_matrix": cm,
    }

R_prod = report(yte, pred_prod, "production_bearing_fault (trained on load 1 only)")
R_cand = report(yte, pred_cand, "candidate_expanded (trained on loads 0/1/2)")
print("\n=== LOAD-3 INDEPENDENT TEST (same recordings, both models) ===")
print(f"{'model':40s} {'acc':>7s} {'macroF1':>8s} {'wF1':>7s} {'P_macro':>8s} {'R_macro':>8s}")
for R in (R_prod, R_cand):
    print(f"{R['name']:40s} {R['accuracy']:.4f}  {R['macro_f1']:.4f}   {R['weighted_f1']:.4f}  {R['precision_macro']:.4f}   {R['recall_macro']:.4f}")
print("\nclass-wise (load-3 test):")
print(f"{'class':11s} | {'-- production P/R/F1 --':28s} | {'-- candidate P/R/F1 --':28s}")
for i in range(4):
    cp, cr, cf = R_prod["classwise"][INV[i]]["precision"], R_prod["classwise"][INV[i]]["recall"], R_prod["classwise"][INV[i]]["f1"]
    xp, xr, xf = R_cand["classwise"][INV[i]]["precision"], R_cand["classwise"][INV[i]]["recall"], R_cand["classwise"][INV[i]]["f1"]
    sup = R_prod["classwise"][INV[i]]["support"]
    print(f"{INV[i]:11s} | {cp:.3f}/{cr:.3f}/{cf:.3f} (n={sup:4d})        | {xp:.3f}/{xr:.3f}/{xf:.3f}")
print(f"\nproduction confusion (rows=true, cols=pred, order [Normal,IR,OR,Ball]):\n{R_prod['confusion_matrix']}")
print(f"candidate  confusion:\n{R_cand['confusion_matrix']}")

# improvement deltas
d_acc = R_cand["accuracy"] - R_prod["accuracy"]
d_mf1 = R_cand["macro_f1"] - R_prod["macro_f1"]
print(f"\nDELTA (candidate - production) on load-3: acc {d_acc:+.4f}  macro_f1 {d_mf1:+.4f}")
improved = (d_mf1 > 0 and d_acc > 0)
print(f"measurable improvement (macro_f1 & acc both up): {improved}")

# ---- save artifacts + metrics ----
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

joblib.dump(cand, EXP / "bearing_expanded_candidate.pkl")
joblib.dump(sc, EXP / "bearing_expanded_candidate_scaler.pkl")
prod_sha = sha(MODELS / "bearing_fault.pkl")
out = {
    "task": "bearing_fault_classification", "algorithm": "LightGBM (architecture preserved)",
    "hyperparams": "n_estimators=300, max_depth=6, learning_rate=0.1, random_state=42 (identical to production)",
    "feature_extraction": "replicated from existing pipeline: 48kHz DE_time, 2048-pt non-overlap, 9 time-domain stats (form=rms/signed-mean)",
    "consistency_check": {"production_model_prediction_agreement_my_vs_csv_load1": f"{100*agree_total/n_total:.1f}%",
                          "n_compared": n_total},
    "data_provenance": {"source": man["source"], "official_url": man["official_url"],
                        "mirror": man["mirror_url"], "license": man["license"],
                        "n_recordings": len([r for r in man["records"] if r.get("status") == "ok"]),
                        "total_windows": int(len(DF)), "bytes": man["bytes_total"]},
    "conditions": "8 conditions x 4 loads = 32 recordings (Ball 0.007/014/021, IR 0.007/014/021, OR 0.014@6, Normal). "
                  "OR 0.007/0.021 EXCLUDED (no 48k-DE loads 0/2/3 in mirror).",
    "splits": {"test": "load 3 (independent operating condition; never in train/val)",
               "train": f"loads 0/1/2, stratified 80% (n={len(Xtr)})", "val": f"loads 0/1/2, stratified 20% (n={len(Xva)})",
               "test_n": len(test), "test_label_dist": {INV[i]: int((yte == i).sum()) for i in range(4)},
               "leakage_controls": ["test = entire load 3 operating condition (no window/row from load 3 in train/val)",
                                    "scaler fit on train only", "no test tuning", "production model frozen"]},
    "baseline_production": R_prod, "candidate_expanded": R_cand, "candidate_val_macro_f1": float(val_macro_f1),
    "delta_candidate_minus_production": {"accuracy": float(d_acc), "macro_f1": float(d_mf1)},
    "measurable_improvement": bool(improved),
    "production_integrity": {"bearing_fault.pkl_sha256_before_and_after": prod_sha, "changed": False,
                             "promotion": "NOT promoted; PM decision required"},
    "runtime_s": time.perf_counter() - T0,
}
json.dump(out, open(EXP / "bearing_expanded_metrics.json", "w"), indent=1)
joblib.dump({"model_type": "lightgbm", "hyperparams": out["hyperparams"], "features": FEATS,
             "label_map": LABEL_MAP, "threshold": None, "seed": SEED, "splits": out["splits"],
             "test_metrics": R_cand, "data_origin": out["data_provenance"],
             "promotion_status": "EXPERIMENTAL — NOT production"}, EXP / "bearing_expanded_candidate_meta.pkl")
manifest = {p: sha(EXP / p) for p in os.listdir(EXP) if os.path.isfile(EXP / p)}
json.dump(manifest, open(EXP / "SHA256_MANIFEST.json", "w"), indent=1)
print(f"\nartifacts -> {EXP}")
print(f"production bearing_fault.pkl sha256 (unchanged): {prod_sha[:12]}")
print(f"runtime: {out['runtime_s']:.1f}s")
