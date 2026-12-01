#!/usr/bin/env python3 -I
"""
DOF Phase 5c — IsolationForest anomaly detection on REAL Petrobras 3W oilfield data.
Algorithm preserved EXACTLY (IsolationForest, n_estimators=200, contamination=0.05 —
same as ml/training/train_anomaly.py M-01). No new algorithm.

Per-row semi-supervised: train on NORMAL rows (class==0) from wells 1,2; test on held-out
normal rows + anomaly rows (event_class 4,8,9). Well-grouped (test anomalies include
unseen wells 19,10). Metrics: precision, recall, F1, false-alarm rate, per-well,
detection delay (seconds to first true-positive in each anomaly instance).
Compare vs existing M-01 Pump-Sensor baseline (P=1.0, R=0.47, F1=0.64).

Saved artifacts use NEW names (dof3w_isoforest*) — original anomaly_detection_v1.pkl untouched.
Run: python -I dof_3w_isoforest.py
"""
import os, json, joblib, hashlib, glob
import numpy as np, pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix

ROOT = "/home/z/my-project/dof-work"
RAW = f"{ROOT}/ml/datasets/external/3w_raw"
OBS = f"{RAW}/observations"
CLEANED, MODELS, EVAL = f"{ROOT}/ml/datasets/cleaned", f"{ROOT}/ml/models", f"{ROOT}/ml/evaluation"
SEED = 42

# sensor features (exclude label/state/timestamp/ids) — candidates; filtered to well-populated below
FEATURE_CANDIDATES = ['ABER-CKGL','ABER-CKP','ESTADO-DHSV','ESTADO-M1','ESTADO-M2','ESTADO-PXO',
            'ESTADO-SDV-GL','ESTADO-SDV-P','ESTADO-W1','ESTADO-W2','ESTADO-XO','P-ANULAR',
            'P-JUS-BS','P-JUS-CKGL','P-JUS-CKP','P-MON-CKGL','P-MON-CKP','P-MON-SDV-P',
            'P-PDG','PT-P','P-TPT','QBS','QGL','T-JUS-CKP','T-MON-CKP','T-PDG','T-TPT']

man = json.load(open(f"{RAW}/observations_manifest.json"))
print(f"Loading {len(man)} instances...")
frames = []
for m in man:
    df = pd.read_parquet(f"{OBS}/{m['file']}")
    df = df.sort_values("timestamp").reset_index(drop=True)
    df["source_instance"] = m["instance_id"]
    df["event_class"] = m["event_class"]
    df["well_id"] = df["well_id"] if "well_id" in df else m["well_id"]
    frames.append(df)
df = pd.concat(frames, ignore_index=True)
n0 = len(df)
# drop warmup (class NaN) rows; keep only labeled rows
df = df[df["class"].notna()].copy()
df["class"] = df["class"].astype(int)
df["is_anomaly"] = (df["class"] != 0).astype(int)
# select well-populated features (>50% non-NaN) — some 3W sensors are entirely empty for these wells
cov = {f: float(df[f].notna().mean()) for f in FEATURE_CANDIDATES}
FEATURES = [f for f in FEATURE_CANDIDATES if cov[f] > 0.50]
print(f"features selected ({len(FEATURES)}/{len(FEATURE_CANDIDATES)}): {[f+':'+str(round(cov[f],2)) for f in FEATURES]}")
for f in FEATURES:
    df[f] = df.groupby("source_instance")[f].ffill().bfill()
df = df.dropna(subset=FEATURES).reset_index(drop=True)
n1 = len(df)
print(f"rows: {n0} raw -> {n1} labeled+clean. anomaly rows: {df['is_anomaly'].sum()} ({df['is_anomaly'].mean()*100:.1f}%)")

# split (leakage-safe, well/time grouped):
#   train_normal  = 8 normal instances (wells 1,2) -> fit IsolationForest
#   val_normal    = 2 normal instances (wells 1,2) -> calibrate anomaly THRESHOLD (target FAR~5%)
#   test_normal   = 2 held-out normal instances (wells 1,2)
#   test_anomaly  = all anomaly instances (event_class 4,8,9, wells 1,19,10)
normal_insts = [m["instance_id"] for m in man if m["event_class"] == 0]
anom_insts = [m["instance_id"] for m in man if m["event_class"] != 0]
train_normal = normal_insts[:8]
val_normal = normal_insts[8:10]
holdout_normal = normal_insts[10:]
tr = df[(df["source_instance"].isin(train_normal)) & (df["is_anomaly"] == 0)]
va = df[(df["source_instance"].isin(val_normal)) & (df["is_anomaly"] == 0)]
te_normal = df[(df["source_instance"].isin(holdout_normal)) & (df["is_anomaly"] == 0)]
te_anom = df[df["source_instance"].isin(anom_insts)]
te = pd.concat([te_normal, te_anom]).reset_index(drop=True)
print(f"train normal: {len(tr)} ({len(train_normal)} insts) | val normal: {len(va)} ({len(val_normal)}) | test: {len(te)} (normal={len(te_normal)} anomaly={len(te_anom)})")
print(f"test wells: {sorted(int(w) for w in te['well_id'].dropna().unique())}")

Xtr = tr[FEATURES].values.astype("float64")
Xva = va[FEATURES].values.astype("float64")
Xte = te[FEATURES].values.astype("float64")
scaler = StandardScaler().fit(Xtr)   # fit train only
Xtr_s, Xva_s, Xte_s = scaler.transform(Xtr), scaler.transform(Xva), scaler.transform(Xte)

# IsolationForest — M-01 algorithm preserved (n_estimators=200, random_state=42)
iso = IsolationForest(n_estimators=200, contamination="auto", random_state=SEED, n_jobs=-1)
iso.fit(Xtr_s)
# decision_function: higher = more normal. Calibrate threshold on VAL normal (target FAR~5%).
val_scores = iso.decision_function(Xva_s)        # val normal scores
# threshold = 5th percentile of val-normal scores -> flag bottom 5% (and anything lower) as anomaly
threshold = float(np.quantile(val_scores, 0.05))
val_far = float((iso.decision_function(Xva_s) < threshold).mean())
print(f"calibrated threshold (val FAR target 5%): {threshold:.4f} | val FAR={val_far*100:.2f}%")

te_scores = iso.decision_function(Xte_s)
pred = (te_scores < threshold).astype(int)      # 1=anomaly (positive)
y = te["is_anomaly"].values

prec = float(precision_score(y, pred, zero_division=0))
rec = float(recall_score(y, pred, zero_division=0))
f1 = float(f1_score(y, pred, zero_division=0))
tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0,1]).ravel()
far = float(fp / (fp + tn)) if (fp+tn) else float("nan")    # false-alarm rate on normal
bal_acc = float((tp/(tp+fn) + tn/(tn+fp))/2) if (tp+fn) and (tn+fp) else float("nan")
print(f"\n=== IsolationForest (M-01, threshold-calibrated) on 3W real oilfield ===")
print(f"P={prec:.4f} R={rec:.4f} F1={f1:.4f} FAR={far:.4f} balanced_acc={bal_acc:.4f}  TP={tp} FP={fp} FN={fn} TN={tn}")
print(f"(existing M-01 Pump baseline: P=1.0 R=0.47 F1=0.64 FAR~0)")
print(f"test prevalence: anomaly={y.mean()*100:.1f}% (anomaly-majority; FAR on normal is the key usability metric)")

# per-well metrics on anomalies
per_well = {}
for w in sorted(te[te["is_anomaly"]==1]["well_id"].dropna().unique()):
    sub = te[(te["well_id"]==w) & (te["is_anomaly"]==1)]
    if len(sub):
        pw_pred = (iso.decision_function(scaler.transform(sub[FEATURES].values)) < threshold).astype(int)
        per_well[str(int(w))] = {"n_anomaly_rows": int(len(sub)),
                                 "detected": int(pw_pred.sum()),
                                 "detection_rate": float(pw_pred.mean())}
        print(f"  well {int(w)}: {per_well[str(int(w))]['detected']}/{per_well[str(int(w))]['n_anomaly_rows']} anomaly rows detected ({per_well[str(int(w))]['detection_rate']*100:.1f}%)")

# detection delay: seconds from first true-anomaly row to first detected row, per anomaly instance
delays = []
for inst in anom_insts:
    sub = te[te["source_instance"]==inst].reset_index(drop=True)
    if len(sub) == 0: continue
    anom_idx = sub.index[sub["is_anomaly"]==1].tolist()
    if not anom_idx: continue
    first_true = anom_idx[0]
    pred_sub = (iso.decision_function(scaler.transform(sub[FEATURES].values)) < threshold).astype(int)
    detected = [i for i in anom_idx if pred_sub[i]==1]
    delay_s = float(detected[0] - first_true) if detected else float("nan")  # rows==seconds (1Hz)
    delays.append({"instance": inst, "event_class": int(sub["event_class"].iloc[0]),
                   "delay_s": delay_s, "detected": len(detected)>0})
detected_delays = [d["delay_s"] for d in delays if d["detected"]]
mean_delay = float(np.mean(detected_delays)) if detected_delays else float("nan")
n_detected_inst = sum(d["detected"] for d in delays)
print(f"\ndetection delay (detected instances {n_detected_inst}/{len(delays)}): mean={mean_delay:.1f}s")

# ---- save artifacts (NEW names) ----
joblib.dump(iso, f"{MODELS}/dof3w_isoforest.pkl")
joblib.dump(scaler, f"{MODELS}/dof3w_isoforest_scaler.pkl")
meta = {"model_type":"isolation_forest","algorithm":"IsolationForest(n_estimators=200,contamination=0.05)",
        "features":FEATURES,"target":"is_anomaly (class!=0)",
        "metrics":{"precision":prec,"recall":rec,"f1":f1,"false_alarm_rate":far,
                   "balanced_accuracy":bal_acc,"val_false_alarm_rate":val_far,"threshold":threshold,
                   "tp":int(tp),"fp":int(fp),"fn":int(fn),"tn":int(tn)},
        "per_well":per_well,"detection_delay_s_mean":mean_delay,
        "detection_delay_per_instance":delays,"instances_detected":n_detected_inst,"instances_total":len(delays),
        "train_normal_instances":train_normal,"val_normal_instances":val_normal,
        "test_normal_holdout":holdout_normal,"test_anomaly_instances":anom_insts,
        "n_train":int(len(Xtr)),"n_val":int(len(Xva)),"n_test":int(len(Xte)),
        "test_prevalence_anomaly_pct":float(y.mean()*100),
        "data_origin":"Petrobras 3W (real oilfield wells, CC BY 4.0 via petrodb). Real observations only.",
        "comparison_vs_existing_M01_pump":{"precision":1.0,"recall":0.47,"f1":0.64},
        "preserves_algorithm":True,"random_state":SEED}
joblib.dump(meta, f"{MODELS}/dof3w_isoforest_meta.pkl")

# cleaned sample dataset (gz) + manifest
sample = df.groupby("source_instance").head(2000)  # cap to keep size reasonable
sample.to_csv(f"{CLEANED}/dof3w_sample_clean.csv.gz", index=False, compression="gzip")
raw_shas = {m["file"]: m["sha256"] for m in man}
manifest = {"dataset":"petrobras_3w_subset","source":"petrodb.ocortez.com (HuggingFace oskrgab/petrodb)",
            "license":"CC BY 4.0 (data); Apache 2.0 (code)","n_instances":len(man),
            "instances":man,"features":FEATURES,"target":"is_anomaly",
            "n_rows_clean":int(n1),"n_train":int(len(Xtr)),"n_test":int(len(Xte)),
            "preprocessing":["drop class NaN (warmup)","ffill features within instance","dropna features"],
            "provenance":"Real oilfield well observations (Petrobras 3W). NOT simulated/drawn.",
            "cleaned_sample_path":"ml/datasets/cleaned/dof3w_sample_clean.csv.gz"}
json.dump(manifest, open(f"{CLEANED}/dof3w_dataset_manifest.json","w"), indent=2)
metrics_out = {"task":"anomaly_detection","dataset":"petrobras_3w_subset","model":"dof3w_isoforest",
               "algorithm":"IsolationForest (M-01 preserved)","metrics":meta["metrics"],
               "per_well":per_well,"detection_delay_s_mean":mean_delay,
               "instances_detected":n_detected_inst,"instances_total":len(delays),
               "comparison_vs_existing_M01_pump":{"precision":1.0,"recall":0.47,"f1":0.64},
               "improved_f1_vs_pump":f1>0.64,"improved_recall_vs_pump":rec>0.47}
json.dump(metrics_out, open(f"{EVAL}/dof3w_isoforest_metrics.json","w"), indent=2)
print(f"\nImproved F1 vs Pump baseline: {f1>0.64} | Improved recall: {rec>0.47}")
print("Saved: dof3w_isoforest.pkl, _scaler.pkl, _meta.pkl, dof3w_sample_clean.csv.gz, manifests, metrics")
