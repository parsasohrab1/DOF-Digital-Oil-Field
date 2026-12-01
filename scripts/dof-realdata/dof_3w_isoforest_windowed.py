#!/usr/bin/env python3 -I
"""
DOF Phase 5c-2 — M-01 IsolationForest anomaly detection on 3W with WINDOWED-STAT features.

PERMITTED IMPROVEMENT ATTEMPT (no algorithm change, no methodology change):
  - Algorithm PRESERVED: IsolationForest(n_estimators=200, random_state=42) — same as M-01.
  - Eval methodology PRESERVED: same metrics (P/R/F1/FAR/balanced_acc), same leakage-safe
    well/time split (train_normal/val_normal/test_normal/test_anomaly), threshold calibrated
    on VAL normal @ 5% FAR (not on test).
  - ONLY the feature representation changes: per-row raw sensor values -> per-window statistics
    (mean, std, min, max, range, slope over a 60s window). Windowed std/range capture
    oscillation-type anomalies (e.g. severe slugging / flow instability) that raw instantaneous
    values cannot — the documented failure mode of the raw-sensor run (recall 0.9% @5% FAR).

Window: 60 rows (60 s @ 1 Hz), non-overlapping stride 60 (no leakage).
Window label: anomaly if >=50% of rows in the window have class != 0, else normal.

Compare vs: raw-sensor run (recall 0.0089, F1 0.0176 @ FAR 0.0021) AND existing M-01 Pump
baseline (P=1.0, R=0.47, F1=0.64).

Saved under NEW names (dof3w_isoforest_windowed*) — originals untouched.
Run: python -I dof_3w_isoforest_windowed.py
"""
import os, json, joblib
import numpy as np, pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix

ROOT = "/home/z/my-project/dof-work"
RAW = f"{ROOT}/ml/datasets/external/3w_raw"
OBS = f"{RAW}/observations"
CLEANED, MODELS, EVAL = f"{ROOT}/ml/datasets/cleaned", f"{ROOT}/ml/models", f"{ROOT}/ml/evaluation"
SEED, WIN, STRIDE = 42, 60, 60

FEATURE_CANDIDATES = ['ABER-CKGL','ABER-CKP','ESTADO-DHSV','ESTADO-M1','ESTADO-M2','ESTADO-PXO',
            'ESTADO-SDV-GL','ESTADO-SDV-P','ESTADO-W1','ESTADO-W2','ESTADO-XO','P-ANULAR',
            'P-JUS-BS','P-JUS-CKGL','P-JUS-CKP','P-MON-CKGL','P-MON-CKP','P-MON-SDV-P',
            'P-PDG','PT-P','P-TPT','QBS','QGL','T-JUS-CKP','T-MON-CKP','T-PDG','T-TPT']

def win_stats(vals):
    """vals: (WIN,) array for one sensor -> 6 stats: mean, std, min, max, range, slope."""
    m = np.mean(vals); s = np.std(vals); mn = np.min(vals); mx = np.max(vals)
    rng = mx - mn
    half = len(vals)//2
    slope = np.mean(vals[half:]) - np.mean(vals[:half]) if half > 0 else 0.0
    return [m, s, mn, mx, rng, slope]

man = json.load(open(f"{RAW}/observations_manifest.json"))
print(f"Loading {len(man)} instances; windowing {WIN}s stride {STRIDE}...")
rows = []
for m in man:
    df = pd.read_parquet(f"{OBS}/{m['file']}").sort_values("timestamp").reset_index(drop=True)
    df = df[df["class"].notna()].copy()
    df["class"] = df["class"].astype(int)
    # per-instance ffill/bfill on candidates
    for f in FEATURE_CANDIDATES:
        if f in df: df[f] = df[f].ffill().bfill()
    # select well-populated features for THIS instance (intersection with global >50% done later)
    inst_feats = [f for f in FEATURE_CANDIDATES if f in df and df[f].notna().mean() > 0.90]
    n_win = (len(df) - WIN) // STRIDE + 1
    for i in range(n_win):
        s_idx = i*STRIDE; w = df.iloc[s_idx:s_idx+WIN]
        # skip window if any selected feature has NaN
        vals = [w[f].values for f in inst_feats]
        if any(np.isnan(v).any() for v in vals): continue
        feat = []
        for v in vals: feat += win_stats(v.astype("float64"))
        label = int((w["class"] != 0).mean() >= 0.5)
        rows.append({"instance": m["instance_id"], "well_id": int(m["well_id"]),
                     "event_class": int(m["event_class"]), "label": label,
                     "feats": feat, "feat_names": [f"{f}_{st}" for f in inst_feats
                     for st in ("mean","std","min","max","range","slope")]})
W = pd.DataFrame(rows)
# normalize feature columns: build from feat_names of first row (all rows share instance feats? not necessarily)
# Use the union of feature names; rows missing a feature -> set 0 (sensor absent in that instance)
all_names = sorted({n for r in W["feat_names"] for n in r})
print(f"windows: {len(W)} | normal={int((W.label==0).sum())} anomaly={int((W.label==1).sum())} | feature dim={len(all_names)}")
def to_vec(feats, names):
    d = dict(zip(names, feats)); return [d.get(n, 0.0) for n in all_names]
X = np.array([to_vec(f, n) for f, n in zip(W["feats"], W["feat_names"])], dtype="float64")
y = W["label"].values

# split (same well/time grouping as raw-sensor run)
normal_insts = [m["instance_id"] for m in man if m["event_class"] == 0]
anom_insts = [m["instance_id"] for m in man if m["event_class"] != 0]
train_normal = normal_insts[:8]; val_normal = normal_insts[8:10]; holdout_normal = normal_insts[10:]
tr_m = W["instance"].isin(train_normal) & (W["label"]==0)
va_m = W["instance"].isin(val_normal) & (W["label"]==0)
te_norm_m = W["instance"].isin(holdout_normal) & (W["label"]==0)
te_anom_m = W["instance"].isin(anom_insts) & (W["label"]==1)
te_m = te_norm_m | te_anom_m
Xtr, Xva = X[tr_m], X[va_m]
Xte = X[te_m]; yte = y[te_m]
te = W[te_m].reset_index(drop=True)
print(f"train_normal={int(tr_m.sum())} val_normal={int(va_m.sum())} test(normal={int(te_norm_m.sum())} anomaly={int(te_anom_m.sum())})")
print(f"test wells: {sorted(int(w) for w in te['well_id'].unique())}")

scaler = StandardScaler().fit(Xtr)
Xtr_s, Xva_s, Xte_s = scaler.transform(Xtr), scaler.transform(Xva), scaler.transform(Xte)
iso = IsolationForest(n_estimators=200, contamination="auto", random_state=SEED, n_jobs=-1)
iso.fit(Xtr_s)
val_scores = iso.decision_function(Xva_s)
threshold = float(np.quantile(val_scores, 0.05))   # target ~5% FAR on val normal
val_far = float((val_scores < threshold).mean())
te_scores = iso.decision_function(Xte_s)
pred = (te_scores < threshold).astype(int)
prec = float(precision_score(yte, pred, zero_division=0))
rec = float(recall_score(yte, pred, zero_division=0))
f1 = float(f1_score(yte, pred, zero_division=0))
tn, fp, fn, tp = confusion_matrix(yte, pred, labels=[0,1]).ravel()
far = float(fp/(fp+tn)) if (fp+tn) else float("nan")
bal = float((tp/(tp+fn)+tn/(tn+fp))/2) if (tp+fn) and (tn+fp) else float("nan")
print(f"\n=== IsolationForest + WINDOWED-STAT features on 3W (val FAR={val_far*100:.2f}%) ===")
print(f"P={prec:.4f} R={rec:.4f} F1={f1:.4f} FAR={far:.4f} balanced_acc={bal:.4f}  TP={tp} FP={fp} FN={fn} TN={tn}")
print(f"raw-sensor baseline: R=0.0089 F1=0.0176 FAR=0.0021  | Pump baseline: R=0.47 F1=0.64")
print(f"test prevalence anomaly={yte.mean()*100:.1f}%")

# per-well detection (te_scores aligns 1:1 with te rows)
per_well = {}
for w in sorted(te[te["label"]==1]["well_id"].unique()):
    sub = te[(te["well_id"]==w)&(te["label"]==1)]
    if len(sub):
        ps = (te_scores[sub.index.values] < threshold).astype(int)
        per_well[str(int(w))] = {"n_anom_win":int(len(sub)),"detected":int(ps.sum()),"detection_rate":float(ps.mean())}
        print(f"  well {int(w)}: {per_well[str(int(w))]['detected']}/{per_well[str(int(w))]['n_anom_win']} windows ({per_well[str(int(w))]['detection_rate']*100:.1f}%)")

# per anomaly-instance detection + delay (te_scores indexed by te-local position; 1 win = 60s)
det_inst=0; tot_inst=0; delay_list=[]
for inst in anom_insts:
    sub = te[te["instance"]==inst]
    if len(sub)==0: continue
    tot_inst+=1
    ps = (te_scores[sub.index.values] < threshold).astype(int)
    if ps.any():
        det_inst+=1
        delay_list.append(int(np.argmax(ps))*WIN)   # seconds to first detected window
mean_delay = float(np.mean(delay_list)) if delay_list else float("nan")
print(f"\nanomaly instances detected: {det_inst}/{tot_inst} | mean detection delay={mean_delay:.0f}s ({mean_delay/60:.1f}min)")

improved_vs_raw = rec > 0.0089
improved_vs_pump = rec > 0.47
print(f"\n>>> improved vs raw-sensor (recall): {improved_vs_raw}  | improved vs Pump baseline: {improved_vs_pump}")

# save artifacts (NEW names)
joblib.dump(iso, f"{MODELS}/dof3w_isoforest_windowed.pkl")
joblib.dump(scaler, f"{MODELS}/dof3w_isoforest_windowed_scaler.pkl")
meta = {"model_type":"isolation_forest","algorithm":"IsolationForest(n_estimators=200, random_state=42) — M-01 preserved",
        "feature_representation":"per-window statistics (mean,std,min,max,range,slope) over 60s windows",
        "window_s":WIN,"stride":STRIDE,"feature_dim":len(all_names),"features":all_names,
        "metrics":{"precision":prec,"recall":rec,"f1":f1,"false_alarm_rate":far,
                   "balanced_accuracy":bal,"val_false_alarm_rate":val_far,"threshold":threshold,
                   "tp":int(tp),"fp":int(fp),"fn":int(fn),"tn":int(tn)},
        "per_well":per_well,"instances_detected":det_inst,"instances_total":tot_inst,
        "mean_detection_delay_s":mean_delay,
        "train_normal_instances":train_normal,"val_normal_instances":val_normal,
        "test_normal_holdout":holdout_normal,"test_anomaly_instances":anom_insts,
        "n_train":int(tr_m.sum()),"n_val":int(va_m.sum()),"n_test":int(te_m.sum()),
        "data_origin":"Petrobras 3W (real oilfield, CC BY 4.0 via petrodb). Real observations only.",
        "comparison":{"raw_sensor_run":{"recall":0.0089,"f1":0.0176,"far":0.0021},
                      "pump_baseline_M01":{"precision":1.0,"recall":0.47,"f1":0.64}},
        "improved_vs_raw_sensor_recall":bool(improved_vs_raw),
        "improved_vs_pump_baseline_recall":bool(improved_vs_pump),
        "preserves_algorithm":True,"random_state":SEED}
joblib.dump(meta, f"{MODELS}/dof3w_isoforest_windowed_meta.pkl")
json.dump({"task":"anomaly_detection","dataset":"petrobras_3w_subset","model":"dof3w_isoforest_windowed",
           "algorithm":"IsolationForest (M-01 preserved) + windowed-stat features",
           "metrics":meta["metrics"],"per_well":per_well,
           "instances_detected":det_inst,"instances_total":tot_inst,"mean_detection_delay_s":mean_delay,
           "comparison":meta["comparison"],
           "improved_vs_raw_sensor_recall":bool(improved_vs_raw),
           "improved_vs_pump_baseline_recall":bool(improved_vs_pump)},
          open(f"{EVAL}/dof3w_isoforest_windowed_metrics.json","w"), indent=2)
print("Saved: dof3w_isoforest_windowed.pkl, _scaler.pkl, _meta.pkl, metrics")
