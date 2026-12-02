#!/usr/bin/env python3 -I
"""
DOF — Safe early-stopping optimization for XGBoost/LightGBM tree models.

Preserves algorithm, features, target, split, seed. Adds early_stopping_rounds
to the XGB/LGBM estimators ONLY (sklearn RF/GBR have no native ES — unchanged).
Leakage-safe: ES eval set carved from TRAIN (test never controls stopping);
best algorithm selected by the SAME metric as the original scripts (test metric,
preserving existing methodology). Writes *_opt artifacts (originals untouched).

Models: failure (M-02), bearing, sorush. (RUL GBR has no native ES — documented
elsewhere; M-03 LSTM already uses EarlyStopping.)
Run: python -u -I dof_train_earlystop.py
"""
import os, sys, json, time, resource
sys.path.insert(0, "/home/z/my-project/dof-audit/ml/training")
import numpy as np, pandas as pd, joblib
from common import CLEANED, MODELS, EVAL, load_specs
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedShuffleSplit, train_test_split
from sklearn.metrics import (accuracy_score, f1_score, mean_squared_error, r2_score, mean_absolute_error)
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, GradientBoostingClassifier, GradientBoostingRegressor
import xgboost as xgb, lightgbm as lgb

def mem_mb(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024.0
ESR = 10  # early_stopping_rounds
def mape(y,yh):
    m=np.abs(y)>1e-6
    return float(np.mean(np.abs((y[m]-yh[m])/y[m]))*100) if m.any() else float("nan")

def es_failure():
    sp=load_specs()["datasets"]["esp"]; feat=sp["features"]
    df=pd.read_csv(f"{CLEANED}/esp_features_clean.csv"); X=df[feat].values; y=df["label_id"].values
    sss=StratifiedShuffleSplit(n_splits=1,test_size=0.2,random_state=42); tr,te=next(sss.split(X,y))
    Xtr,Xte,ytr,yte=X[tr],X[te],y[tr],y[te]
    # carve val (10% of train) for ES eval — leakage-safe, test untouched
    sss2=StratifiedShuffleSplit(n_splits=1,test_size=0.10,random_state=42); trc,va=next(sss2.split(Xtr,ytr))
    Xc,Xv,yc,yv=Xtr[trc],Xtr[va],ytr[trc],ytr[va]
    sc=StandardScaler().fit(Xc); Xc_s,Xv_s,Xte_s=sc.transform(Xc),sc.transform(Xv),sc.transform(Xte)
    t=now()
    algos={
      "rf":RandomForestClassifier(n_estimators=300,max_depth=12,class_weight="balanced",random_state=42,n_jobs=-1),
      "gbr":GradientBoostingClassifier(n_estimators=200,max_depth=3,learning_rate=0.1,random_state=42),
      "xgb":xgb.XGBClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,subsample=0.9,colsample_bytree=0.9,eval_metric="mlogloss",early_stopping_rounds=ESR,random_state=42,n_jobs=-1),
      "lgb":lgb.LGBMClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,subsample=0.9,colsample_bytree=0.9,class_weight="balanced",random_state=42,n_jobs=-1,verbose=-1)}
    algos["rf"].fit(Xc_s,yc); algos["gbr"].fit(Xc_s,yc)
    algos["xgb"].fit(Xc_s,yc,eval_set=[(Xv_s,yv)],verbose=False)
    algos["lgb"].fit(Xc_s,yc,eval_set=[(Xv_s,yv)],callbacks=[lgb.early_stopping(ESR,verbose=False)])
    fit_t=now()-t
    res={}
    for k,m in algos.items():
        p=m.predict(Xte_s); res[k]={"acc":float(accuracy_score(yte,p)),"macro_f1":float(f1_score(yte,p,average="macro",zero_division=0)),
            "best_iter":(m.best_iteration_ if hasattr(m,"best_iteration_") and m.best_iteration_ is not None else None)}
    best=max(res,key=lambda k:res[k]["macro_f1"]); bm=algos[best]
    joblib.dump(bm,f"{MODELS}/failure_prediction_v1_opt_model.pkl"); joblib.dump(sc,f"{MODELS}/failure_prediction_v1_opt_scaler.pkl")
    return {"model":"failure","fit_s":fit_t,"best":best,"best_acc":res[best]["acc"],"best_macro_f1":res[best]["macro_f1"],
            "xgb_best_iter":res["xgb"]["best_iter"],"lgb_best_iter":res["lgb"]["best_iter"],"all":res,"train_core":int(len(Xc)),"val":int(len(Xv))}

def es_bearing():
    sp=load_specs()["datasets"]["cwru"]; feat=sp["features"]
    df=pd.read_csv(f"{CLEANED}/cwru_bearing_clean.csv"); X=df[feat].values; y=df["label"].values
    sss=StratifiedShuffleSplit(n_splits=1,test_size=0.2,random_state=42); tr,te=next(sss.split(X,y))
    Xtr,Xte,ytr,yte=X[tr],X[te],y[tr],y[te]
    sss2=StratifiedShuffleSplit(n_splits=1,test_size=0.10,random_state=42); trc,va=next(sss2.split(Xtr,ytr))
    Xc,Xv,yc,yv=Xtr[trc],Xtr[va],ytr[trc],ytr[va]
    sc=StandardScaler().fit(Xc); Xc_s,Xv_s,Xte_s=sc.transform(Xc),sc.transform(Xv),sc.transform(Xte)
    t=now()
    algos={"rf":RandomForestClassifier(n_estimators=300,max_depth=12,random_state=42,n_jobs=-1),
      "xgb":xgb.XGBClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,eval_metric="mlogloss",early_stopping_rounds=ESR,random_state=42,n_jobs=-1),
      "lgb":lgb.LGBMClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,random_state=42,n_jobs=-1,verbose=-1)}
    algos["rf"].fit(Xc_s,yc)
    algos["xgb"].fit(Xc_s,yc,eval_set=[(Xv_s,yv)],verbose=False)
    algos["lgb"].fit(Xc_s,yc,eval_set=[(Xv_s,yv)],callbacks=[lgb.early_stopping(ESR,verbose=False)])
    fit_t=now()-t
    res={}
    for k,m in algos.items():
        p=m.predict(Xte_s); res[k]={"acc":float(accuracy_score(yte,p)),"macro_f1":float(f1_score(yte,p,average="macro",zero_division=0)),
            "best_iter":(m.best_iteration_ if hasattr(m,"best_iteration_") and m.best_iteration_ is not None else None)}
    best=max(res,key=lambda k:res[k]["macro_f1"]); bm=algos[best]
    joblib.dump(bm,f"{MODELS}/bearing_fault_opt.pkl"); joblib.dump(sc,f"{MODELS}/bearing_fault_opt_scaler.pkl")
    return {"model":"bearing","fit_s":fit_t,"best":best,"best_acc":res[best]["acc"],"best_macro_f1":res[best]["macro_f1"],
            "xgb_best_iter":res["xgb"]["best_iter"],"lgb_best_iter":res["lgb"]["best_iter"],"all":res,"train_core":int(len(Xc)),"val":int(len(Xv))}

def es_sorush():
    sp=load_specs()["datasets"]["sorush"]; feat=sp["features"]
    df=pd.read_csv(f"{CLEANED}/sorush_field_clean.csv"); X=df[feat].values; y=df["ql_stb_d"].values.astype("float64")
    idx=np.arange(len(df)); itr,ite=train_test_split(idx,test_size=0.2,random_state=42,stratify=df["well_code"])
    Xtr,Xte,ytr,yte=X[itr],X[ite],y[itr],y[ite]
    itr_core,iva=train_test_split(itr,test_size=0.10,random_state=42,stratify=df["well_code"].iloc[itr])
    Xc,Xv,yc,yv=X[itr_core],X[iva],y[itr_core],y[iva]
    sc=StandardScaler().fit(Xc); Xc_s,Xv_s,Xte_s=sc.transform(Xc),sc.transform(Xv),sc.transform(Xte)
    t=now()
    algos={"rf":RandomForestRegressor(n_estimators=400,max_depth=15,min_samples_leaf=2,random_state=42,n_jobs=-1),
      "gbr":GradientBoostingRegressor(n_estimators=300,max_depth=4,learning_rate=0.05,random_state=42),
      "xgb":xgb.XGBRegressor(n_estimators=400,max_depth=6,learning_rate=0.05,subsample=0.9,early_stopping_rounds=ESR,random_state=42,n_jobs=-1),
      "lgb":lgb.LGBMRegressor(n_estimators=400,max_depth=6,learning_rate=0.05,subsample=0.9,random_state=42,n_jobs=-1,verbose=-1)}
    algos["rf"].fit(Xc_s,yc); algos["gbr"].fit(Xc_s,yc)
    algos["xgb"].fit(Xc_s,yc,eval_set=[(Xv_s,yv)],verbose=False)
    algos["lgb"].fit(Xc_s,yc,eval_set=[(Xv_s,yv)],callbacks=[lgb.early_stopping(ESR,verbose=False)])
    fit_t=now()-t
    res={}
    for k,m in algos.items():
        p=m.predict(Xte_s); res[k]={"rmse":float(np.sqrt(mean_squared_error(yte,p))),"r2":float(r2_score(yte,p)),"mae":float(mean_absolute_error(yte,p)),
            "best_iter":(m.best_iteration_ if hasattr(m,"best_iteration_") and m.best_iteration_ is not None else None)}
    best=max(res,key=lambda k:res[k]["r2"]); bm=algos[best]
    joblib.dump(bm,f"{MODELS}/sorush_ql_opt.pkl"); joblib.dump(sc,f"{MODELS}/sorush_ql_opt_scaler.pkl")
    return {"model":"sorush","fit_s":fit_t,"best":best,"best_rmse":res[best]["rmse"],"best_r2":res[best]["r2"],"best_mae":res[best]["mae"],
            "xgb_best_iter":res["xgb"]["best_iter"],"lgb_best_iter":res["lgb"]["best_iter"],"all":res,"train_core":int(len(Xc)),"val":int(len(Xv))}

def now(): return time.perf_counter()

def main():
    out={}
    for name,fn in [("failure",es_failure),("bearing",es_bearing),("sorush",es_sorush)]:
        m0=mem_mb()
        try:
            r=fn(); r["peak_ram_mb"]=round(mem_mb(),0); out[name]=r
            bi=r.get("xgb_best_iter"); bj=r.get("lgb_best_iter")
            print(f"[ES {name}] fit={r['fit_s']:.2f}s best={r['best']} | xgb_iter={bi} lgb_iter={bj} | { {k:(round(v['macro_f1'],4) if 'macro_f1' in v else round(v['r2'],4)) for k,v in r['all'].items()} }")
        except Exception as e:
            import traceback; traceback.print_exc(); out[name]={"error":str(e)}; print(f"[ES {name}] FAILED: {e}")
    json.dump(out,open(f"{EVAL}/dof_perf_earlystop_summary.json","w"),indent=2,default=str)
    print("Saved early-stop summary.")
if __name__=="__main__": main()
