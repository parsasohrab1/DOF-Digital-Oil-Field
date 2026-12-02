#!/usr/bin/env python3 -I
"""Extract per-model production metrics + generalization reports for the DOF quality audit."""
import json, os, glob
EVAL="ml/evaluation"
def load(n): return json.load(open(f"{EVAL}/{n}"))
def show_models(d, keys=("rmse","mae","r2","accuracy","macro_f1","precision","recall","f1","mape","test_rmse","test_mae")):
    """From a metrics dict with a 'models' sub-dict, print each model's test metrics."""
    out=[]
    sel=d.get("selected_production_model")
    for name,md in d.get("models",{}).items():
        m={k:md[k] for k in keys if k in md}
        if not m and "test" in md: m={k:md["test"][k] for k in keys if k in md.get("test",{})}
        out.append((name,m, name==sel))
    return sel,out

print("="*80); print("PRODUCTION MODEL METRICS (test partition)")
for fn,label in [
    ("anomaly_detection_metrics.json","M-01 IsolationForest (Pump)"),
    ("failure_prediction_metrics.json","M-02 Failure prediction (ESP)"),
    ("time_series_forecast_metrics.json","M-03 LSTM forecast (Pump)"),
    ("rul_metrics.json","M-05 RUL (C-MAPSS)"),
    ("sorush_ql_metrics.json","Sorush QL XGBoost"),
    ("bearing_fault_metrics.json","Bearing (CWRU)"),
    ("federated_metrics.json","M-06 Federated (ESP)"),
]:
    try:
        d=load(fn); sel,ms=show_models(d)
        print(f"\n--- {label} [{fn}] dataset={d.get('dataset')} split={d.get('split')} ---")
        print(f"    selected_production: {sel}")
        for name,m,is_sel in ms:
            tag=" <*PROD>" if is_sel else ""
            ms2={k:(round(v,4) if isinstance(v,float) else v) for k,v in m.items()}
            print(f"    {name}{tag}: {ms2}")
    except Exception as e: print(f"\n--- {label}: ERR {e}")

print("\n"+"="*80); print("GENERALIZATION / DISTRIBUTION-SHIFT REPORTS")
# Sorush LOWO (cross-well)
try:
    d=load("sorush_lowo_report.json")
    print(f"\n--- Sorush LOWO cross-well [{fn}] ---")
    print(f"    wells={d.get('wells')} features_eng={d.get('features_engineered')}")
    lowo=d.get("lowo") or d.get("results") or d.get("per_well") or {}
    if isinstance(lowo,dict):
        for w,v in list(lowo.items())[:8]: print(f"    well {w}: { {k:(round(x,3) if isinstance(x,float) else x) for k,x in v.items()} if isinstance(v,dict) else v}")
    elif isinstance(lowo,list):
        for v in lowo[:8]: print(f"    {v}")
except Exception as e: print(f"Sorush LOWO ERR: {e}")
# ESP group validation
try:
    d=load("esp_group_validation_report.json")
    print(f"\n--- ESP group validation ---")
    print(f"    n_devices={d.get('n_devices')} group={d.get('group')}")
    for k,v in d.items():
        if k not in ("dataset","provenance","n_rows","n_devices","features","group"):
            print(f"    {k}: {v if not isinstance(v,(dict,list)) else (list(v.items())[:4] if isinstance(v,dict) else v[:4])}")
except Exception as e: print(f"ESP group ERR: {e}")
# LSTM persistence diagnostic (distribution shift)
try:
    d=load("lstm_persistence_diag.json")
    print(f"\n--- LSTM persistence / distribution shift ---")
    for k,v in d.items(): print(f"    {k}: {v}")
except Exception as e: print(f"LSTM diag ERR: {e}")
# Volve per-well (M-03 failed)
try:
    d=load("volve_forecast_lstm_metrics.json")
    print(f"\n--- Volve LSTM forecast (per well) ---")
    pc=d.get("primary_chrono",{}); sc=d.get("secondary_cross_well",{})
    print(f"    primary_chrono: { {k:(round(v,3) if isinstance(v,float) else v) for k,v in pc.items()} if isinstance(pc,dict) else pc }")
    print(f"    secondary_cross_well: { {k:(round(v,3) if isinstance(v,float) else v) for k,v in sc.items()} if isinstance(sc,dict) else sc }")
except Exception as e: print(f"Volve LSTM ERR: {e}")
try:
    d=load("volve_forecast_lstm_diff_metrics.json")
    print(f"\n--- Volve LSTM differenced (per well) ---")
    r=d.get("diff_lstm_reconstructed",d)
    print(f"    { {k:(round(v,3) if isinstance(v,float) else v) for k,v in r.items()} if isinstance(r,dict) else r }")
except Exception as e: print(f"Volve diff ERR: {e}")
# 3W IsolationForest (M-01 on 3W)
try:
    d=load("dof3w_isoforest_metrics.json"); dw=load("dof3w_isoforest_windowed_metrics.json")
    print(f"\n--- M-01 on 3W (prior real-oilfield attempt) ---")
    print(f"    raw-sensor:    P={d['precision']:.3f} R={d['recall']:.4f} F1={d['f1']:.3f} FAR={d['false_alarm_rate']:.4f} bal_acc={d['balanced_accuracy']:.3f}")
    print(f"    windowed-stat: P={dw['precision']:.3f} R={dw['recall']:.4f} F1={dw['f1']:.3f} FAR={dw['false_alarm_rate']:.4f} bal_acc={dw['balanced_accuracy']:.3f}")
except Exception as e: print(f"3W ERR: {e}")

print("\n"+"="*80); print("HYPEROPT IMPROVEMENTS (quality, not speed)")
for fn,label in [("dof_bearing_hyperopt_metrics.json","Bearing"),("dof_failure_hyperopt_metrics.json","Failure"),
                 ("dof_rul_hyperopt_metrics.json","RUL"),("dof_sorush_hyperopt_metrics.json","Sorush"),
                 ("dof_federated_hyperopt_metrics.json","Federated")]:
    try:
        d=load(fn)
        bl=d.get("baseline",{}); fin=d.get("final",{}); bc=d.get("best_config")
        val=d.get("val_macro_f1",d.get("val_r2",d.get("val_neg_mse",d.get("val_accuracy"))))
        imp=d.get("improved")
        def r(x): return {k:(round(v,4) if isinstance(v,float) else v) for k,v in x.items()} if isinstance(x,dict) else x
        print(f"  {label:10s}: baseline={r(bl)} final={r(fin)} val={val} improved={imp} best_cfg={bc}")
    except Exception as e: print(f"  {label}: ERR {e}")
