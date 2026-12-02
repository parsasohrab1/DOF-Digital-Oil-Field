#!/usr/bin/env python3 -I
"""
DOF — Training Performance Audit: baseline profiler.

Replicates each existing train_*.py pipeline EXACTLY (same algorithm, config,
split, seed) with per-stage wall-clock timing, writing to *_profile artifacts
(originals untouched). Stages: load, preprocess, fit, eval, save. Records peak
RSS. Output: ml/evaluation/dof_perf_baseline_<model>.json + summary.

Run: python -u -I dof_train_profile.py [model|all]
"""
import os, sys, json, time, resource, gzip
sys.path.insert(0, "/home/z/my-project/dof-audit/ml/training")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL","3")
import numpy as np, pandas as pd, joblib
from common import CLEANED, MODELS, EVAL, load_specs
from sklearn.preprocessing import StandardScaler, MinMaxScaler, label_binarize
from sklearn.model_selection import StratifiedShuffleSplit, train_test_split
from sklearn.metrics import (accuracy_score, f1_score, precision_score, recall_score,
    roc_auc_score, confusion_matrix, mean_absolute_error, mean_squared_error, r2_score,
    average_precision_score)
from sklearn.ensemble import (RandomForestClassifier, RandomForestRegressor,
    GradientBoostingClassifier, GradientBoostingRegressor, IsolationForest)
from sklearn.svm import OneClassSVM
from sklearn.linear_model import LogisticRegression, Ridge
import xgboost as xgb, lightgbm as lgb

def mem_mb(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024.0
def clk(): return time.perf_counter()
def save(name, d): json.dump(d, open(f"{EVAL}/dof_perf_baseline_{name}.json","w"), indent=2, default=str)

# ---------- M-02 failure ----------
def prof_failure():
    sp=load_specs()["datasets"]["esp"]; feat=sp["features"]
    t=clk(); df=pd.read_csv(f"{CLEANED}/esp_features_clean.csv"); X=df[feat].values; y=df["label_id"].values; t_load=clk()-t
    t=clk(); sss=StratifiedShuffleSplit(n_splits=1,test_size=0.2,random_state=42); tr,te=next(sss.split(X,y))
    Xtr,Xte,ytr,yte=X[tr],X[te],y[tr],y[te]; sc=StandardScaler().fit(Xtr); Xtr_s,Xte_s=sc.transform(Xtr),sc.transform(Xte); t_pp=clk()-t
    t=clk(); models={"rf":RandomForestClassifier(n_estimators=300,max_depth=12,class_weight="balanced",random_state=42,n_jobs=-1),
        "gbr":GradientBoostingClassifier(n_estimators=200,max_depth=3,learning_rate=0.1,random_state=42),
        "xgb":xgb.XGBClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,subsample=0.9,colsample_bytree=0.9,eval_metric="mlogloss",random_state=42,n_jobs=-1),
        "lgb":lgb.LGBMClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,subsample=0.9,colsample_bytree=0.9,class_weight="balanced",random_state=42,n_jobs=-1,verbose=-1)}
    for m in models.values(): m.fit(Xtr_s,ytr)
    t_fit=clk()-t
    t=clk(); res={}
    for k,m in models.items():
        p=m.predict(Xte_s); res[k]={"acc":float(accuracy_score(yte,p)),"macro_f1":float(f1_score(yte,p,average="macro",zero_division=0))}
    t_eval=clk()-t
    t=clk(); best=max(res,key=lambda k:res[k]["macro_f1"]); bm=models[best]
    joblib.dump(bm,f"{MODELS}/failure_prediction_v1_profile_model.pkl"); joblib.dump(sc,f"{MODELS}/failure_prediction_v1_profile_scaler.pkl"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"fit":t_fit,"eval":t_eval,"save":t_save,
            "rows":int(len(df)),"features":len(feat),"n_algos":4,"best":best,"best_macro_f1":res[best]["macro_f1"]}

# ---------- Bearing ----------
def prof_bearing():
    sp=load_specs()["datasets"]["cwru"]; feat=sp["features"]
    t=clk(); df=pd.read_csv(f"{CLEANED}/cwru_bearing_clean.csv"); X=df[feat].values; y=df["label"].values; t_load=clk()-t
    t=clk(); sss=StratifiedShuffleSplit(n_splits=1,test_size=0.2,random_state=42); tr,te=next(sss.split(X,y))
    Xtr,Xte,ytr,yte=X[tr],X[te],y[tr],y[te]; sc=StandardScaler().fit(Xtr); Xtr_s,Xte_s=sc.transform(Xtr),sc.transform(Xte); t_pp=clk()-t
    t=clk(); models={"rf":RandomForestClassifier(n_estimators=300,max_depth=12,random_state=42,n_jobs=-1),
        "xgb":xgb.XGBClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,eval_metric="mlogloss",random_state=42,n_jobs=-1),
        "lgb":lgb.LGBMClassifier(n_estimators=300,max_depth=6,learning_rate=0.1,random_state=42,n_jobs=-1,verbose=-1)}
    for m in models.values(): m.fit(Xtr_s,ytr)
    t_fit=clk()-t
    t=clk(); res={}
    for k,m in models.items():
        p=m.predict(Xte_s); res[k]={"acc":float(accuracy_score(yte,p)),"macro_f1":float(f1_score(yte,p,average="macro",zero_division=0))}
    t_eval=clk()-t
    t=clk(); best=max(res,key=lambda k:res[k]["macro_f1"]); bm=models[best]
    joblib.dump(bm,f"{MODELS}/bearing_fault_profile.pkl"); joblib.dump(sc,f"{MODELS}/bearing_fault_profile_scaler.pkl"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"fit":t_fit,"eval":t_eval,"save":t_save,
            "rows":int(len(df)),"features":len(feat),"n_algos":3,"best":best,"best_macro_f1":res[best]["macro_f1"]}

# ---------- M-05 RUL ----------
def prof_rul():
    sp=load_specs()["datasets"]["cmapss"]; feat=sp["features"]; CLIP=125
    t=clk(); tr=pd.read_csv(f"{CLEANED}/cmapss_fd001_train_split.csv"); te=pd.read_csv(f"{CLEANED}/cmapss_fd001_test.csv"); t_load=clk()-t
    t=clk(); Xtr=tr[feat].values; ytr=tr["RUL"].clip(upper=CLIP).values; Xte=te[feat].values; yte=te["RUL"].values
    sc=StandardScaler().fit(Xtr); Xtr_s=sc.transform(Xtr); Xte_s=sc.transform(Xte); t_pp=clk()-t
    t=clk(); models={"rf":RandomForestRegressor(n_estimators=300,max_depth=20,min_samples_leaf=5,random_state=42,n_jobs=-1),
        "gbr":GradientBoostingRegressor(n_estimators=200,max_depth=4,learning_rate=0.1,random_state=42),
        "xgb":xgb.XGBRegressor(n_estimators=300,max_depth=6,learning_rate=0.1,subsample=0.9,random_state=42,n_jobs=-1)}
    for m in models.values(): m.fit(Xtr_s,ytr)
    t_fit=clk()-t
    t=clk(); res={}
    for k,m in models.items():
        p=m.predict(Xte_s); res[k]={"rmse":float(np.sqrt(mean_squared_error(yte,p))),"r2":float(r2_score(yte,p))}
    t_eval=clk()-t
    t=clk(); best=max(res,key=lambda k:res[k]["r2"]); bm=models[best]
    joblib.dump(bm,f"{MODELS}/rul_turbofan_profile.pkl"); joblib.dump(sc,f"{MODELS}/rul_turbofan_profile_scaler.pkl"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"fit":t_fit,"eval":t_eval,"save":t_save,
            "rows":int(len(tr)),"features":len(feat),"n_algos":3,"best":best,"best_rmse":res[best]["rmse"],"best_r2":res[best]["r2"]}

# ---------- Sorush ----------
def prof_sorush():
    sp=load_specs()["datasets"]["sorush"]; feat=sp["features"]
    t=clk(); df=pd.read_csv(f"{CLEANED}/sorush_field_clean.csv"); X=df[feat].values; y=df["ql_stb_d"].values.astype("float64"); t_load=clk()-t
    t=clk(); Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=0.2,random_state=42,stratify=df["well_code"])
    sc=StandardScaler().fit(Xtr); Xtr_s,Xte_s=sc.transform(Xtr),sc.transform(Xte); t_pp=clk()-t
    t=clk(); models={"rf":RandomForestRegressor(n_estimators=400,max_depth=15,min_samples_leaf=2,random_state=42,n_jobs=-1),
        "gbr":GradientBoostingRegressor(n_estimators=300,max_depth=4,learning_rate=0.05,random_state=42),
        "xgb":xgb.XGBRegressor(n_estimators=400,max_depth=6,learning_rate=0.05,subsample=0.9,random_state=42,n_jobs=-1),
        "lgb":lgb.LGBMRegressor(n_estimators=400,max_depth=6,learning_rate=0.05,subsample=0.9,random_state=42,n_jobs=-1,verbose=-1)}
    for m in models.values(): m.fit(Xtr_s,ytr)
    t_fit=clk()-t
    t=clk(); res={}
    for k,m in models.items():
        p=m.predict(Xte_s); res[k]={"rmse":float(np.sqrt(mean_squared_error(yte,p))),"r2":float(r2_score(yte,p))}
    t_eval=clk()-t
    t=clk(); best=max(res,key=lambda k:res[k]["r2"]); bm=models[best]
    joblib.dump(bm,f"{MODELS}/sorush_ql_profile.pkl"); joblib.dump(sc,f"{MODELS}/sorush_ql_profile_scaler.pkl"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"fit":t_fit,"eval":t_eval,"save":t_save,
            "rows":int(len(df)),"features":len(feat),"n_algos":4,"best":best,"best_rmse":res[best]["rmse"],"best_r2":res[best]["r2"]}

# ---------- M-06 federated ----------
def prof_federated():
    sp=load_specs()["datasets"]["esp"]; feat=sp["features"]
    def fedavg(nodes):
        tot=sum(n["n"] for n in nodes)
        return sum(n["coef"]*(n["n"]/tot) for n in nodes), sum(n["intercept"]*(n["n"]/tot) for n in nodes)
    t=clk(); df=pd.read_csv(f"{CLEANED}/esp_features_clean.csv"); df["y"]=(df["label_id"]!=0).astype(int); t_load=clk()-t
    t=clk(); tr_idx,te_idx=train_test_split(np.arange(len(df)),test_size=0.2,random_state=42,stratify=df["y"])
    dtr,dte=df.iloc[tr_idx],df.iloc[te_idx]; Xte=dte[feat].values; yte=dte["y"].values
    sc=StandardScaler().fit(dtr[feat].values); Xte_s=sc.transform(Xte); t_pp=clk()-t
    t=clk(); nodes=[]
    for eid,sub in dtr.groupby("esp_id"):
        if sub["y"].nunique()<2 or len(sub)<20: continue
        Xs=sc.transform(sub[feat].values); ys=sub["y"].values
        m=LogisticRegression(max_iter=400,class_weight="balanced"); m.fit(Xs,ys)
        nodes.append({"esp_id":int(eid),"n":int(len(sub)),"coef":m.coef_.copy(),"intercept":m.intercept_.copy()})
    gc,gi=fedavg(nodes)
    for r in range(2,6):
        rn=[]
        for n in nodes:
            lr=LogisticRegression(max_iter=200,class_weight="balanced",warm_start=True)
            lr.coef_=gc.copy(); lr.intercept_=gi.copy(); lr.classes_=np.array([0,1])
            sub=dtr[dtr["esp_id"]==n["esp_id"]]; Xs=sc.transform(sub[feat].values); ys=sub["y"].values
            lr.fit(Xs,ys); rn.append({"n":int(len(sub)),"coef":lr.coef_.copy(),"intercept":lr.intercept_.copy()})
        gc,gi=fedavg(rn)
    t_fit=clk()-t
    t=clk(); pred=(1/(1+np.exp(-(Xte_s@gc.ravel()+gi[0])))>=0.5).astype(int)
    acc=float(accuracy_score(yte,pred)); f1=float(f1_score(yte,pred,zero_division=0)); t_eval=clk()-t
    t=clk(); joblib.dump({"best_config":{"C":1.0,"n_rounds":5},"acc":acc,"f1":f1},f"{MODELS}/federated_profile_meta.pkl"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"fit":t_fit,"eval":t_eval,"save":t_save,
            "rows":int(len(df)),"features":len(feat),"nodes":len(nodes),"acc":acc,"f1":f1}

# ---------- M-01 anomaly ----------
def prof_anomaly():
    sp=load_specs()["datasets"]["pump"]; feat=sp["features"]
    t=clk()
    with gzip.open(f"{CLEANED}/pump_sensor_clean.csv.gz","rt") as fh: df=pd.read_csv(fh)
    df["timestamp"]=pd.to_datetime(df["timestamp"]); df=df.sort_values("timestamp").reset_index(drop=True); t_load=clk()-t
    t=clk(); n=len(df); split=int(n*0.7); train,test=df.iloc[:split],df.iloc[split:]
    X_train=train.loc[train["anomaly"]==0,feat].values; X_test=test[feat].values; y_test=test["anomaly"].values; t_pp=clk()-t
    t=clk(); iforest=IsolationForest(n_estimators=200,contamination=0.05,random_state=42,n_jobs=-1); iforest.fit(X_train); t_if=clk()-t
    t=clk(); sub=X_train[:8000]; ocsvm=OneClassSVM(kernel="rbf",nu=0.05,gamma="scale"); ocsvm.fit(sub); t_svm=clk()-t
    t=clk(); raw=-iforest.decision_function(X_test)
    val=train.loc[train["anomaly"]==0,feat].tail(int(len(X_train)*0.2)); thr=np.quantile(-iforest.decision_function(val.values),0.99)
    yp=(raw>=thr).astype(int)
    prec=float(precision_score(y_test,yp,zero_division=0)); rec=float(recall_score(y_test,yp,zero_division=0)); f1=float(f1_score(y_test,yp,zero_division=0))
    ap=float(average_precision_score(y_test,raw)); t_eval=clk()-t
    t=clk(); joblib.dump(iforest,f"{MODELS}/anomaly_detection_v1_profile.pkl"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"fit_iforest":t_if,"fit_ocsvm":t_svm,"eval":t_eval,"save":t_save,
            "rows_normal_train":int(len(X_train)),"rows_test":int(len(X_test)),"features":len(feat),
            "precision":prec,"recall":rec,"f1":f1,"pr_auc":ap,
            "note":"fit split into iforest(production)+ocsvm(baseline O(n^2) on 8000 subsample)"}

# ---------- M-03 forecast (LSTM) ----------
def prof_forecast():
    import tensorflow as tf
    from tensorflow.keras import layers, Model, optimizers
    sp=load_specs()["datasets"]["pump"]; col=sp["forecast_col"]; SEQ,HORIZON=60,24
    def make_seq(arr,sl,hz,stride=1):
        X,y=[],[]
        for i in range(0,len(arr)-sl-hz+1,stride):
            X.append(arr[i:i+sl]); y.append(arr[i+sl:i+sl+hz])
        return np.array(X),np.array(y)
    t=clk(); df=pd.read_csv(f"{CLEANED}/pump_forecast_series.csv"); df["timestamp"]=pd.to_datetime(df["timestamp"])
    df=df.sort_values("timestamp").reset_index(drop=True)
    s=(df.set_index("timestamp")["value"].resample("10min").mean().ffill().bfill().values.astype("float32")); t_load=clk()-t
    t=clk(); n=len(s); tr=int(n*0.70); va=int(n*0.85)
    s_tr,s_va,s_te=s[:tr],s[tr:va],s[va:]
    sc=MinMaxScaler().fit(s_tr.reshape(-1,1))
    s_tr_n=sc.transform(s_tr.reshape(-1,1)).ravel(); s_va_n=sc.transform(s_va.reshape(-1,1)).ravel(); s_te_n=sc.transform(s_te.reshape(-1,1)).ravel()
    Xtr,ytr=make_seq(s_tr_n,SEQ,HORIZON,stride=3); Xva,yva=make_seq(s_va_n,SEQ,HORIZON,1); Xte,yte=make_seq(s_te_n,SEQ,HORIZON,1)
    Xtr=Xtr[...,None]; Xva=Xva[...,None]; Xte=Xte[...,None]; t_pp=clk()-t
    t=clk(); tf.keras.utils.set_random_seed(42)
    inp=layers.Input(shape=(SEQ,1)); x=layers.LSTM(50,return_sequences=True)(inp); x=layers.Dropout(0.2)(x)
    x=layers.LSTM(50)(x); x=layers.Dropout(0.2)(x); x=layers.Dense(25,activation="relu")(x); out=layers.Dense(HORIZON)(x)
    m=Model(inp,out); m.compile(optimizer=optimizers.Adam(1e-3),loss="mse",metrics=["mae"]); t_build=clk()-t
    t=clk(); es=tf.keras.callbacks.EarlyStopping(monitor="val_loss",patience=5,restore_best_weights=True)
    hist=m.fit(Xtr,ytr,validation_data=(Xva,yva),epochs=30,batch_size=64,callbacks=[es],verbose=0); t_fit=clk()-t
    t=clk(); pn=m.predict(Xte,verbose=0); pred=sc.inverse_transform(pn.reshape(-1,1)).reshape(pn.shape)
    yr=sc.inverse_transform(yte.reshape(-1,1)).reshape(yte.shape)
    rmse=float(np.sqrt(np.mean((yr-pred)**2))); mae=float(mean_absolute_error(yr.ravel(),pred.ravel())); r2=float(r2_score(yr.ravel(),pred.ravel())); t_eval=clk()-t
    t=clk(); m.save(f"{MODELS}/time_series_forecast_v1_profile_model.h5"); t_save=clk()-t
    return {"load":t_load,"preprocess":t_pp,"build":t_build,"fit":t_fit,"eval":t_eval,"save":t_save,
            "rows":int(n),"train_seqs":int(len(Xtr)),"val_seqs":int(len(Xva)),"test_seqs":int(len(Xte)),
            "epochs_trained":int(len(hist.history["loss"])),"rmse":rmse,"mae":mae,"r2":r2}

JOBS={"failure":prof_failure,"bearing":prof_bearing,"rul":prof_rul,"sorush":prof_sorush,
      "federated":prof_federated,"anomaly":prof_anomaly,"forecast":prof_forecast}

def main():
    which=sys.argv[1] if len(sys.argv)>1 else "all"
    targets=list(JOBS.keys()) if which=="all" else [which]
    summary={}
    for name in targets:
        m0=mem_mb(); t0=clk()
        try:
            res=JOBS[name]()
            tot=clk()-t0; m1=mem_mb()
            res["total_s"]=tot; res["peak_ram_mb"]=round(m1,1); res["ram_delta_mb"]=round(m1-m0,1)
            summary[name]=res; save(name,res)
            stags={k:round(v,3) for k,v in res.items() if isinstance(v,float) and k not in ("total_s","peak_ram_mb","ram_delta_mb") and not k.startswith("best_") and k not in ("precision","recall","f1","pr_auc","rmse","mae","r2","acc","macro_f1")}
            print(f"[{name}] total={tot:.2f}s peakRAM={m1:.0f}MB | stages={ {k:round(v,2) for k,v in stags.items()} }")
        except Exception as e:
            import traceback; traceback.print_exc()
            summary[name]={"error":str(e)}; print(f"[{name}] FAILED: {e}")
    json.dump(summary,open(f"{EVAL}/dof_perf_baseline_summary.json","w"),indent=2,default=str)
    print(f"\nBaseline total (sum of model totals): {sum(s.get('total_s',0) for s in summary.values()):.2f}s")

if __name__=="__main__":
    main()
