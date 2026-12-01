#!/usr/bin/env python3 -I
"""
DOF — Hyperparameter optimization of EXISTING models (no algorithm change).

For each model the ORIGINALLY-SELECTED algorithm is preserved; ONLY its
hyperparameters are tuned. Leakage-safe: val set carved from train (or the
existing FD001 val_split) for selection; the held-out TEST set is identical to
the original (random_state=42) and is NEVER used for selection. Best config is
retrained on the FULL original train (same size as baseline) and evaluated on
the same test -> fair, apples-to-apples comparison.

Models (in evaluation order):
  1. M-02 failure  : XGBClassifier     (ESP lab)        baseline acc .9544 / macroF1 .8838
  2. bearing       : LGBMClassifier    (CWRU lab)       baseline acc .9630 / macroF1 .9691
  3. RUL           : GradientBoosting  (C-MAPSS sim)    baseline RMSE 18.17 / R2 .8087
  4. Sorush        : XGBRegressor      (REAL oilfield)  baseline RMSE 461.6 / R2 .9831 / MAPE 1.86%

Artifacts saved under NEW names (*_hyperopt) — originals untouched.
Run: python -I dof_existing_hyperopt.py
"""
import os, json, itertools, joblib
import numpy as np, pandas as pd
from sklearn.preprocessing import StandardScaler, label_binarize
from sklearn.model_selection import StratifiedShuffleSplit, train_test_split
from sklearn.metrics import (accuracy_score, f1_score, precision_score, recall_score,
    roc_auc_score, confusion_matrix, mean_absolute_error, mean_squared_error, r2_score)
import xgboost as xgb, lightgbm as lgb
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

ROOT = "/home/z/my-project/dof-work"
CL = f"{ROOT}/ml/datasets/cleaned"; MD = f"{ROOT}/ml/models"; EV = f"{ROOT}/ml/evaluation"
SPECS = json.load(open(f"{CL}/feature_specs.json"))["datasets"]
SEED = 42

def mape(y,yh):
    m=np.abs(y)>1e-6
    return float(np.mean(np.abs((y[m]-yh[m])/y[m]))*100) if m.any() else float("nan")
def clf_metrics(yte,pred,proba,classes):
    yb = label_binarize(yte, classes=classes) if len(classes)>2 else None
    try: auc = roc_auc_score(yb, proba, multi_class="ovr", average="weighted") if yb is not None and proba.shape[1]==len(classes) else float("nan")
    except Exception: auc=float("nan")
    return {"accuracy":float(accuracy_score(yte,pred)),"macro_f1":float(f1_score(yte,pred,average="macro",zero_division=0)),
            "weighted_f1":float(f1_score(yte,pred,average="weighted",zero_division=0)),"roc_auc":float(auc),
            "precision_macro":float(precision_score(yte,pred,average="macro",zero_division=0)),
            "recall_macro":float(recall_score(yte,pred,average="macro",zero_division=0)),
            "confusion_matrix":confusion_matrix(yte,pred).tolist()}
def reg_metrics(y,p):
    return {"rmse":float(np.sqrt(mean_squared_error(y,p))),"mae":float(mean_absolute_error(y,p)),
            "r2":float(r2_score(y,p)),"mape":mape(y,p)}

def grid_search(build_fn, grid, Xtr,ytr, Xval,yval, score_fn, higher=True):
    keys=list(grid.keys()); best=None; best_score=-1e9 if higher else 1e9; best_cfg=None
    for combo in itertools.product(*[grid[k] for k in keys]):
        cfg=dict(zip(keys,combo))
        try:
            m=build_fn(cfg); m.fit(Xtr,ytr)
            sc=score_fn(m, Xval, yval)
        except Exception as e:
            sc=-1e9 if higher else 1e9
        if (higher and sc>best_score) or ((not higher) and sc<best_score):
            best_score=sc; best_cfg=cfg; best=m
    return best_cfg, best_score, best

# ============================================================ 1. M-02 failure (XGBClassifier)
def run_failure():
    sp=SPECS["esp"]; feat=sp["features"]
    df=pd.read_csv(f"{CL}/esp_features_clean.csv")
    X=df[feat].values; y=df["label_id"].values
    sss=StratifiedShuffleSplit(n_splits=1,test_size=0.2,random_state=SEED)
    tr,te=next(sss.split(X,y)); Xtr,Xte,ytr,yte=X[tr],X[te],y[tr],y[te]
    sc=StandardScaler().fit(Xtr); Xtr_s,Xte_s=sc.transform(Xtr),sc.transform(Xte)
    classes=list(range(5))
    # reproduce baseline (original XGB hyperparams)
    base=xgb.XGBClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,subsample=0.9,colsample_bytree=0.9,eval_metric="mlogloss",random_state=SEED,n_jobs=-1)
    base.fit(Xtr_s,ytr); bm=clf_metrics(yte,base.predict(Xte_s),base.predict_proba(Xte_s),classes)
    # carve val from train (stratified) for selection
    sss2=StratifiedShuffleSplit(n_splits=1,test_size=0.25,random_state=SEED)
    trc,va=next(sss2.split(Xtr,ytr)); Xc,Xv=Xtr[trc],Xtr[va]; yc,yv=ytr[trc],ytr[va]
    sc2=StandardScaler().fit(Xc); Xc_s,Xv_s=sc2.transform(Xc),sc2.transform(Xv)
    grid={"n_estimators":[300,500],"max_depth":[4,6,8],"learning_rate":[0.05,0.1],"reg_lambda":[1,5],"min_child_weight":[1,3]}
    def build(cfg): return xgb.XGBClassifier(eval_metric="mlogloss",subsample=0.9,colsample_bytree=0.9,random_state=SEED,n_jobs=-1,**cfg)
    def score(m,X,y): return f1_score(y,m.predict(X),average="macro",zero_division=0)
    cfg,best_val,_=grid_search(build,grid,Xc_s,yc,Xv_s,yv,score,higher=True)
    # retrain best on FULL train
    final=xgb.XGBClassifier(eval_metric="mlogloss",subsample=0.9,colsample_bytree=0.9,random_state=SEED,n_jobs=-1,**cfg)
    final.fit(Xtr_s,ytr); fm=clf_metrics(yte,final.predict(Xte_s),final.predict_proba(Xte_s),classes)
    improved = fm["macro_f1"]>bm["macro_f1"]
    print(f"\n=== M-02 failure (XGBClassifier, ESP lab) ===")
    print(f"baseline : acc={bm['accuracy']:.4f} macroF1={bm['macro_f1']:.4f} AUC={bm['roc_auc']:.4f}")
    print(f"best cfg : {cfg}  (val macroF1={best_val:.4f})")
    print(f"final    : acc={fm['accuracy']:.4f} macroF1={fm['macro_f1']:.4f} AUC={fm['roc_auc']:.4f}  -> improved(macroF1): {improved}")
    joblib.dump(final,f"{MD}/failure_prediction_v1_hyperopt_model.pkl")
    joblib.dump(sc,f"{MD}/failure_prediction_v1_hyperopt_scaler.pkl")
    meta={"model_type":"xgboost","algorithm":"XGBClassifier (M-02 preserved; hyperparams tuned)",
          "baseline_metrics":bm,"final_metrics":fm,"best_config":cfg,"val_macro_f1":float(best_val),
          "improved":bool(improved),"data_origin":"ESP vibration features (ESPset, 11 ESPs, LAB)",
          "split":"StratifiedShuffleSplit 80/20 rs=42 (identical to original); val carved 75/25 from train rs=42",
          "n_train":int(len(Xtr)),"n_val":int(len(Xv)),"n_test":int(len(Xte)),"feature_names":feat,
          "preserves_algorithm":True,"preserves_original_artifacts":True}
    joblib.dump(meta,f"{MD}/failure_prediction_v1_hyperopt_meta.pkl")
    json.dump({"model":"failure_prediction_v1_hyperopt","baseline":bm,"final":fm,"best_config":cfg,
               "improved":bool(improved),"val_macro_f1":float(best_val)},open(f"{EV}/dof_failure_hyperopt_metrics.json","w"),indent=2)
    return {"name":"M-02 failure","baseline_macroF1":bm["macro_f1"],"final_macroF1":fm["macro_f1"],
            "baseline_acc":bm["accuracy"],"final_acc":fm["accuracy"],"improved":bool(improved),"cfg":cfg}

# ============================================================ 2. bearing (LGBMClassifier)
def run_bearing():
    sp=SPECS["cwru"]; feat=sp["features"]
    df=pd.read_csv(f"{CL}/cwru_bearing_clean.csv"); X=df[feat].values; y=df["label"].values
    sss=StratifiedShuffleSplit(n_splits=1,test_size=0.2,random_state=SEED)
    tr,te=next(sss.split(X,y)); Xtr,Xte,ytr,yte=X[tr],X[te],y[tr],y[te]
    sc=StandardScaler().fit(Xtr); Xtr_s,Xte_s=sc.transform(Xtr),sc.transform(Xte)
    classes=[0,1,2,3]
    base=lgb.LGBMClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,random_state=SEED,n_jobs=-1,verbose=-1)
    base.fit(Xtr_s,ytr); bm=clf_metrics(yte,base.predict(Xte_s),base.predict_proba(Xte_s),classes)
    sss2=StratifiedShuffleSplit(n_splits=1,test_size=0.25,random_state=SEED)
    trc,va=next(sss2.split(Xtr,ytr)); Xc,Xv=Xtr[trc],Xtr[va]; yc,yv=ytr[trc],ytr[va]
    sc2=StandardScaler().fit(Xc); Xc_s,Xv_s=sc2.transform(Xc),sc2.transform(Xv)
    grid={"n_estimators":[300,500],"num_leaves":[15,31,63],"learning_rate":[0.05,0.1],"min_child_samples":[10,20],"reg_lambda":[0,5]}
    def build(cfg): return lgb.LGBMClassifier(random_state=SEED,n_jobs=-1,verbose=-1,**cfg)
    def score(m,X,y): return f1_score(y,m.predict(X),average="macro",zero_division=0)
    cfg,best_val,_=grid_search(build,grid,Xc_s,yc,Xv_s,yv,score,higher=True)
    final=lgb.LGBMClassifier(random_state=SEED,n_jobs=-1,verbose=-1,**cfg)
    final.fit(Xtr_s,ytr); fm=clf_metrics(yte,final.predict(Xte_s),final.predict_proba(Xte_s),classes)
    improved=fm["macro_f1"]>bm["macro_f1"]
    print(f"\n=== bearing (LGBMClassifier, CWRU lab) ===")
    print(f"baseline : acc={bm['accuracy']:.4f} macroF1={bm['macro_f1']:.4f} AUC={bm['roc_auc']:.4f}")
    print(f"best cfg : {cfg}  (val macroF1={best_val:.4f})")
    print(f"final    : acc={fm['accuracy']:.4f} macroF1={fm['macro_f1']:.4f} AUC={fm['roc_auc']:.4f}  -> improved(macroF1): {improved}")
    joblib.dump(final,f"{MD}/bearing_fault_hyperopt.pkl"); joblib.dump(sc,f"{MD}/bearing_fault_hyperopt_scaler.pkl")
    meta={"model_type":"lightgbm","algorithm":"LGBMClassifier (bearing preserved; hyperparams tuned)",
          "baseline_metrics":bm,"final_metrics":fm,"best_config":cfg,"val_macro_f1":float(best_val),
          "improved":bool(improved),"data_origin":"CWRU bearing (LAB)","split":"StratifiedShuffleSplit 80/20 rs=42 (identical); val 75/25 from train rs=42",
          "n_train":int(len(Xtr)),"n_val":int(len(Xv)),"n_test":int(len(Xte)),"feature_names":feat,"preserves_algorithm":True,"preserves_original_artifacts":True}
    joblib.dump(meta,f"{MD}/bearing_fault_hyperopt_meta.pkl")
    json.dump({"model":"bearing_fault_hyperopt","baseline":bm,"final":fm,"best_config":cfg,"improved":bool(improved),"val_macro_f1":float(best_val)},open(f"{EV}/dof_bearing_hyperopt_metrics.json","w"),indent=2)
    return {"name":"bearing","baseline_macroF1":bm["macro_f1"],"final_macroF1":fm["macro_f1"],"baseline_acc":bm["accuracy"],"final_acc":fm["accuracy"],"improved":bool(improved),"cfg":cfg}

# ============================================================ 3. RUL (GradientBoostingRegressor)
def run_rul():
    sp=SPECS["cmapss"]; feat=sp["features"]; CLIP=125
    tr=pd.read_csv(f"{CL}/cmapss_fd001_train_split.csv"); va=pd.read_csv(f"{CL}/cmapss_fd001_val_split.csv"); te=pd.read_csv(f"{CL}/cmapss_fd001_test.csv")
    Xtr,ytr=tr[feat].values, tr["RUL"].clip(upper=CLIP).values
    Xva,yva=va[feat].values, va["RUL"].clip(upper=CLIP).values   # val (engines separate) for selection
    Xte,yte=te[feat].values, te["RUL"].values                     # official FD001 test (true RUL)
    sc=StandardScaler().fit(Xtr); Xtr_s,Xva_s,Xte_s=sc.transform(Xtr),sc.transform(Xva),sc.transform(Xte)
    base=GradientBoostingRegressor(n_estimators=200,max_depth=4,learning_rate=0.1,random_state=SEED)
    base.fit(Xtr_s,ytr); bm=reg_metrics(yte,base.predict(Xte_s))
    grid={"n_estimators":[150,250],"max_depth":[3,4],"learning_rate":[0.08,0.12],"min_samples_leaf":[5,10]}
    def build(cfg): return GradientBoostingRegressor(random_state=SEED,**cfg)
    def score(m,X,y): return -mean_squared_error(y,m.predict(X))   # higher better (neg MSE)
    # subsample train for grid-search speed (leakage-safe; final retrain uses FULL Xtr)
    rng=np.random.RandomState(SEED); sub=rng.choice(len(Xtr_s), size=min(8000,len(Xtr_s)), replace=False)
    Xgs,ygs=Xtr_s[sub],ytr[sub]
    cfg,best_val,_=grid_search(build,grid,Xgs,ygs,Xva_s,yva,score,higher=True)
    final=GradientBoostingRegressor(random_state=SEED,**cfg)
    final.fit(Xtr_s,ytr); fm=reg_metrics(yte,final.predict(Xte_s))
    improved=fm["rmse"]<bm["rmse"]
    print(f"\n=== RUL (GradientBoostingRegressor, C-MAPSS simulated) ===")
    print(f"baseline : RMSE={bm['rmse']:.3f} MAE={bm['mae']:.3f} R2={bm['r2']:.4f}")
    print(f"best cfg : {cfg}  (val negMSE={best_val:.2f})")
    print(f"final    : RMSE={fm['rmse']:.3f} MAE={fm['mae']:.3f} R2={fm['r2']:.4f}  -> improved(RMSE): {improved}")
    joblib.dump(final,f"{MD}/rul_turbofan_hyperopt.pkl"); joblib.dump(sc,f"{MD}/rul_turbofan_hyperopt_scaler.pkl")
    meta={"model_type":"gradient_boosting","algorithm":"GradientBoostingRegressor (RUL preserved; hyperparams tuned)",
          "baseline_metrics":bm,"final_metrics":fm,"best_config":cfg,"val_neg_mse":float(best_val),"rul_clip":CLIP,
          "improved":bool(improved),"data_origin":"NASA C-MAPSS FD001 (SIMULATED turbofan)",
          "split":"train/val by engine unit (80/20); test=official FD001 test (100 engines, true RUL) — identical to original",
          "n_train_engines":int(tr['unit'].nunique()),"n_val_engines":int(va['unit'].nunique()),"n_test":int(len(te)),"feature_names":feat,"preserves_algorithm":True,"preserves_original_artifacts":True}
    joblib.dump(meta,f"{MD}/rul_turbofan_hyperopt_meta.pkl")
    json.dump({"model":"rul_turbofan_hyperopt","baseline":bm,"final":fm,"best_config":cfg,"improved":bool(improved),"val_neg_mse":float(best_val)},open(f"{EV}/dof_rul_hyperopt_metrics.json","w"),indent=2)
    return {"name":"RUL","baseline_rmse":bm["rmse"],"final_rmse":fm["rmse"],"baseline_r2":bm["r2"],"final_r2":fm["r2"],"improved":bool(improved),"cfg":cfg}

# ============================================================ 4. Sorush (XGBRegressor, REAL oilfield)
def run_sorush():
    sp=SPECS["sorush"]; feat=sp["features"]
    df=pd.read_csv(f"{CL}/sorush_field_clean.csv"); X=df[feat].values; y=df["ql_stb_d"].values.astype("float64")
    Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=0.2,random_state=SEED,stratify=df["well_code"])
    sc=StandardScaler().fit(Xtr); Xtr_s,Xte_s=sc.transform(Xtr),sc.transform(Xte)
    base=xgb.XGBRegressor(n_estimators=400,max_depth=6,learning_rate=0.05,subsample=0.9,random_state=SEED,n_jobs=-1)
    base.fit(Xtr_s,ytr); bm=reg_metrics(yte,base.predict(Xte_s))
    # carve val from train stratified by well_code (leakage-safe), using index split
    idx=np.arange(len(df))
    itr,ite=train_test_split(idx,test_size=0.2,random_state=SEED,stratify=df["well_code"])
    itr_core,iva=train_test_split(itr,test_size=0.25,random_state=SEED,stratify=df["well_code"].iloc[itr])
    Xc=df[feat].values[itr_core]; Xv=df[feat].values[iva]; yc=y[itr_core]; yv=y[iva]
    sc2=StandardScaler().fit(Xc); Xc_s,Xv_s=sc2.transform(Xc),sc2.transform(Xv)
    grid={"n_estimators":[400,800],"max_depth":[4,6,8],"learning_rate":[0.03,0.05],"reg_lambda":[1,5],"min_child_weight":[1,3]}
    def build(cfg): return xgb.XGBRegressor(subsample=0.9,random_state=SEED,n_jobs=-1,**cfg)
    def score(m,X,y): return r2_score(y,m.predict(X))
    cfg,best_val,_=grid_search(build,grid,Xc_s,yc,Xv_s,yv,score,higher=True)
    final=xgb.XGBRegressor(subsample=0.9,random_state=SEED,n_jobs=-1,**cfg)
    final.fit(Xtr_s,ytr); fm=reg_metrics(yte,final.predict(Xte_s))
    improved=fm["r2"]>bm["r2"]
    print(f"\n=== Sorush (XGBRegressor, REAL oilfield) ===")
    print(f"baseline : RMSE={bm['rmse']:.2f} MAE={bm['mae']:.2f} R2={bm['r2']:.4f} MAPE={bm['mape']:.3f}%")
    print(f"best cfg : {cfg}  (val R2={best_val:.4f})")
    print(f"final    : RMSE={fm['rmse']:.2f} MAE={fm['mae']:.2f} R2={fm['r2']:.4f} MAPE={fm['mape']:.3f}%  -> improved(R2): {improved}")
    joblib.dump(final,f"{MD}/sorush_ql_hyperopt.pkl"); joblib.dump(sc,f"{MD}/sorush_ql_hyperopt_scaler.pkl")
    meta={"model_type":"xgboost","algorithm":"XGBRegressor (Sorush preserved; hyperparams tuned)",
          "baseline_metrics":bm,"final_metrics":fm,"best_config":cfg,"val_r2":float(best_val),
          "improved":bool(improved),"data_origin":"Sorush oil field (REAL, Barjouei 2021)",
          "split":"train_test_split 80/20 rs=42 stratified by well_code (identical); val 75/25 from train rs=42 stratified by well",
          "n_train":int(len(Xtr)),"n_val":int(len(Xv)),"n_test":int(len(Xte)),"feature_names":feat,"benchmark_vs_paper":sp["benchmark"],"preserves_algorithm":True,"preserves_original_artifacts":True}
    joblib.dump(meta,f"{MD}/sorush_ql_hyperopt_meta.pkl")
    json.dump({"model":"sorush_ql_hyperopt","baseline":bm,"final":fm,"best_config":cfg,"improved":bool(improved),"val_r2":float(best_val)},open(f"{EV}/dof_sorush_hyperopt_metrics.json","w"),indent=2)
    return {"name":"Sorush","baseline_r2":bm["r2"],"final_r2":fm["r2"],"baseline_rmse":bm["rmse"],"final_rmse":fm["rmse"],"baseline_mape":bm["mape"],"final_mape":fm["mape"],"improved":bool(improved),"cfg":cfg}

if __name__=="__main__":
    np.random.seed(SEED)
    res=[run_failure(), run_bearing(), run_rul(), run_sorush()]
    print("\n================ SUMMARY ================")
    for r in res:
        print(f"  {r['name']:12s} improved={r['improved']}  | {r}")
    json.dump({"models":res,"seed":SEED,
               "note":"Hyperparameter optimization of originally-selected algorithms only; val-selected, test-untouched; originals preserved."},
              open(f"{EV}/dof_existing_hyperopt_summary.json","w"),indent=2,default=str)
    print("Saved per-model *_hyperopt artifacts + metrics + summary.")
