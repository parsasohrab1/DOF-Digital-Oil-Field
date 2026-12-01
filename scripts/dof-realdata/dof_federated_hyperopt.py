#!/usr/bin/env python3 -I
"""
DOF — Federated learning hyperparameter optimization (existing algorithm preserved).

Algorithm PRESERVED: per-node LogisticRegression + data-size-weighted FedAvg
(McMahan 2017), identical math to train_federated.py and the service's
FederatedLearningCoordinator. ONLY permitted hyperparameters tuned:
  - LogisticRegression C (regularization)
  - number of FedAvg rounds
Leakage-safe: (C, rounds) selected on a VAL set carved from the 80% train
(rs=42); the global held-out TEST set is identical to the original (rs=42) and
never used for selection. Best config retrained on FULL train, eval on same test.

Baseline (original): fedavg_final_acc=0.877 (5 rounds, C=1.0); centralized=0.853.
Saved under NEW name (federated_hyperopt) — original metrics untouched.
Run: python -I dof_federated_hyperopt.py
"""
import os, json, itertools, joblib
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

ROOT="/home/z/my-project/dof-work"
CL=f"{ROOT}/ml/datasets/cleaned"; EV=f"{ROOT}/ml/evaluation"; MD=f"{ROOT}/ml/models"
SPECS=json.load(open(f"{CL}/feature_specs.json"))["datasets"]
SEED=42

def fedavg(nodes):
    total=sum(n["n"] for n in nodes)
    coef=sum(n["coef"]*(n["n"]/total) for n in nodes)
    inter=sum(n["intercept"]*(n["n"]/total) for n in nodes)
    return coef, inter

def run_fedavg(dtr, feat, scaler, C, n_rounds, warm=True):
    """Train per-node LR(C) + n_rounds FedAvg; return (global_coef, global_intercept, nodes_info)."""
    nodes=[]
    for eid,sub in dtr.groupby("esp_id"):
        if sub["y"].nunique()<2 or len(sub)<20: continue
        Xs=scaler.transform(sub[feat].values); ys=sub["y"].values
        m=LogisticRegression(C=C, max_iter=400, class_weight="balanced", random_state=SEED)
        m.fit(Xs,ys)
        nodes.append({"esp_id":int(eid),"n":int(len(sub)),"coef":m.coef_.copy(),"intercept":m.intercept_.copy()})
    if not nodes: return None,None,[]
    g_coef,g_inter=fedavg(nodes)
    for r in range(2, n_rounds+1):
        rn=[]
        for n in nodes:
            lr=LogisticRegression(C=C, max_iter=200, class_weight="balanced", warm_start=True, random_state=SEED)
            lr.coef_=g_coef.copy(); lr.intercept_=g_inter.copy(); lr.classes_=np.array([0,1])
            sub=dtr[dtr["esp_id"]==n["esp_id"]]
            Xs=scaler.transform(sub[feat].values); ys=sub["y"].values
            lr.fit(Xs,ys)
            rn.append({"n":int(len(sub)),"coef":lr.coef_.copy(),"intercept":lr.intercept_.copy()})
        g_coef,g_inter=fedavg(rn)
    return g_coef,g_inter,nodes

def predict(X, coef, inter):
    z=X@coef.ravel()+inter[0]
    return (1/(1+np.exp(-z))>=0.5).astype(int)

def main():
    sp=SPECS["esp"]; feat=sp["features"]
    df=pd.read_csv(f"{CL}/esp_features_clean.csv")
    df["y"]=(df["label_id"]!=0).astype(int)
    # identical split to original (rs=42)
    tr_idx,te_idx=train_test_split(np.arange(len(df)), test_size=0.2, random_state=SEED, stratify=df["y"])
    dtr,dte=df.iloc[tr_idx],df.iloc[te_idx]
    Xte=dte[feat].values; yte=dte["y"].values
    scaler=StandardScaler().fit(dtr[feat].values); Xte_s=scaler.transform(Xte)
    # carve val from dtr (stratified) for hyperparameter selection (leakage-safe)
    dv_idx,dc_idx=train_test_split(np.arange(len(dtr)), test_size=0.25, random_state=SEED, stratify=dtr["y"].values)
    dval,dcore=dtr.iloc[dv_idx],dtr.iloc[dc_idx]
    Xval=dval[feat].values; yval=dval["y"].values
    scaler_val=StandardScaler().fit(dcore[feat].values); Xval_s=scaler_val.transform(Xval)
    # baseline reproduction (C=1.0, 5 rounds) on test
    bc,bi,_=run_fedavg(dtr, feat, scaler, C=1.0, n_rounds=5)
    base_acc=accuracy_score(yte, predict(Xte_s, bc, bi)); base_f1=f1_score(yte, predict(Xte_s,bc,bi),zero_division=0)
    # grid search (C, rounds) on VAL (trained on dcore)
    grid={"C":[0.1,1.0,10.0],"n_rounds":[5,10,15]}
    best=None; best_cfg=None; best_val=-1
    for C,nr in itertools.product(grid["C"],grid["n_rounds"]):
        vc,vi,_=run_fedavg(dcore, feat, scaler_val, C=C, n_rounds=nr)
        acc=accuracy_score(yval, predict(Xval_s, vc, vi))
        if acc>best_val: best_val=acc; best_cfg={"C":C,"n_rounds":nr}
    # retrain best on FULL dtr, eval on same test
    fc,fi,nodes=run_fedavg(dtr, feat, scaler, C=best_cfg["C"], n_rounds=best_cfg["n_rounds"])
    final_acc=accuracy_score(yte, predict(Xte_s, fc, fi)); final_f1=f1_score(yte, predict(Xte_s,fc,fi),zero_division=0)
    improved=final_acc>base_acc
    print(f"\n=== Federated (FedAvg of LogisticRegression, ESP real industrial) ===")
    print(f"baseline : acc={base_acc:.4f} F1={base_f1:.4f}  (C=1.0, 5 rounds)")
    print(f"best cfg : {best_cfg}  (val acc={best_val:.4f})")
    print(f"final    : acc={final_acc:.4f} F1={final_f1:.4f}  -> improved(acc): {improved}")
    meta={"model_type":"federated_fedavg","algorithm":"FedAvg of per-node LogisticRegression (preserved; C & rounds tuned)",
          "baseline_metrics":{"accuracy":float(base_acc),"f1":float(base_f1),"config":{"C":1.0,"n_rounds":5}},
          "final_metrics":{"accuracy":float(final_acc),"f1":float(final_f1)},
          "best_config":best_cfg,"val_accuracy":float(best_val),"improved":bool(improved),
          "data_origin":"ESP vibration features (ESPset, 11 ESPs, real industrial)",
          "split":"global train_test_split 80/20 rs=42 stratified (identical to original); val carved 75/25 from train rs=42",
          "n_nodes":len(nodes),"n_train":int(len(dtr)),"n_val":int(len(dval)),"n_test":int(len(dte)),
          "mechanism":"McMahan 2017 FedAvg (data-size-weighted), same math as service FederatedLearningCoordinator",
          "feature_names":feat,"preserves_algorithm":True,"preserves_original_artifacts":True}
    joblib.dump(meta,f"{MD}/federated_hyperopt_meta.pkl")
    json.dump({"model":"federated_hyperopt","baseline":{"accuracy":float(base_acc),"f1":float(base_f1)},
               "final":{"accuracy":float(final_acc),"f1":float(final_f1)},"best_config":best_cfg,
               "val_accuracy":float(best_val),"improved":bool(improved),"n_nodes":len(nodes)},open(f"{EV}/dof_federated_hyperopt_metrics.json","w"),indent=2)
    return {"name":"Federated","baseline_acc":float(base_acc),"final_acc":float(final_acc),"improved":bool(improved),"cfg":best_cfg}

if __name__=="__main__":
    r=main()
    print(f"\nSUMMARY: {r}")
