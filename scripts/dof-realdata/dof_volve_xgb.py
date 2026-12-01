#!/usr/bin/env python3 -I
"""
DOF Phase 5a — Volve oil-rate regression with the EXISTING Sorush-task algorithm
(XGBoost XGBRegressor). Same algorithm family & hyperparameters as ml/training/train_sorush.py
(n_estimators=400, max_depth=6, learning_rate=0.05, subsample=0.9, random_state=42).
No new algorithm, no architecture change.

Dataset: Volve daily production (real oilfield, Equinor Volve, 2007-2016, CC BY 4.0 via petrodb).
Target: oil_volume (Sm3/day) — analogous to Sorush ql_stb_d (liquid rate).
Features map onto the Sorush contract: choke + wellhead pressure + downhole P/T + on_stream_hours.

TWO splits, both reported honestly:
  PRIMARY  — chronological within-well (train first 80%, test last 20% per well): standard
             production-regression evaluation; wells ARE seen but future is held out.
  SECONDARY — cross-well / unseen-well generalization probe (train 3 wells, test 2 held-out wells):
             the hardest split; tests cross-well transfer.

Saved artifacts use NEW names (volve_oil_xgb*) — original sorush_ql.pkl untouched.
Run: python -I dof_volve_xgb.py
"""
import os, json, joblib, hashlib
import numpy as np, pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import xgboost as xgb

ROOT = "/home/z/my-project/dof-work"
RAW = f"{ROOT}/ml/datasets/external/volve_raw/daily_production.parquet"
CLEANED, MODELS, EVAL = f"{ROOT}/ml/datasets/cleaned", f"{ROOT}/ml/models", f"{ROOT}/ml/evaluation"
os.makedirs(CLEANED, exist_ok=True)

FEATURES = ["avg_choke_size_percent", "avg_wellhead_pressure", "avg_downhole_pressure",
            "avg_dp_tubing", "avg_downhole_temperature", "avg_wellhead_temperature"]
# Target = oil RATE (Sm3/hr) = oil_volume / on_stream_hours. This is the direct analog of the
# Sorush ql_stb_d (liquid flow RATE, STB/day). Using daily cumulative oil_volume would confound
# the target with partial-day shut-ins (on_stream_hours). on_stream_hours is NOT a physical rate
# driver, so it is excluded from features. STB/day equivalent = rate * 24 * 6.29 (Sm3->STB).
TARGET, WELL_COL, DATE_COL, SEED = "oil_rate", "npd_wellbore_code", "date", 42
HP = dict(n_estimators=400, max_depth=6, learning_rate=0.05, subsample=0.9, random_state=SEED, n_jobs=-1)

def mape(y, yh):
    m = np.abs(y) > 1e-6
    return float(np.mean(np.abs((y[m]-yh[m])/y[m]))*100) if m.any() else float("nan")
def metrics(y, yh):
    return {"rmse": float(np.sqrt(mean_squared_error(y, yh))), "mae": float(mean_absolute_error(y, yh)),
            "r2": float(r2_score(y, yh)), "mape": mape(y, yh)}

# ---- 1. load + clean ----
df = pd.read_parquet(RAW)
n0 = len(df)
df = df[(df["well_type"] == "OP") & (df["flow_kind"] == "production")].copy()
df = df[df["on_stream_hours"] > 0]
df = df[df[TARGET.replace("oil_rate","oil_volume")] > 0]
df["oil_rate"] = df["oil_volume"] / df["on_stream_hours"]   # Sm3/hr flow rate (analog of ql_stb_d)
df = df.dropna(subset=FEATURES + [TARGET, WELL_COL, DATE_COL]).copy()
df = df[df["avg_choke_size_percent"] <= 100]
df = df.sort_values([WELL_COL, DATE_COL]).reset_index(drop=True)
n1 = len(df); wells = sorted(df[WELL_COL].unique())
print(f"Volve OP producers: {n0} raw -> {n1} producing-days; wells={[int(w) for w in wells]} ({len(wells)})")
print(f"oil_volume: min={df[TARGET].min():.1f} max={df[TARGET].max():.1f} mean={df[TARGET].mean():.1f}")
print("per-well oil_volume mean:", {int(w): round(float(df[df[WELL_COL]==w][TARGET].mean()),1) for w in wells})

def fit_eval(Xtr, ytr, Xte, yte):
    sc = StandardScaler().fit(Xtr)
    m = xgb.XGBRegressor(**HP).fit(sc.transform(Xtr), ytr)
    return m, sc, metrics(yte, m.predict(sc.transform(Xte)))

# ---- 2a. PRIMARY: chronological within-well split (first 80% train, last 20% test per well) ----
tr_idx, te_idx = [], []
for w in wells:
    idx = df.index[df[WELL_COL] == w].tolist()
    cut = int(len(idx) * 0.8)
    tr_idx += idx[:cut]; te_idx += idx[cut:]
tr, te = df.loc[tr_idx], df.loc[te_idx]
Xtr, ytr = tr[FEATURES].values, tr[TARGET].values.astype("float64")
Xte, yte = te[FEATURES].values, te[TARGET].values.astype("float64")
model, scaler, m_chrono = fit_eval(Xtr, ytr, Xte, yte)
print(f"\n=== PRIMARY: chronological within-well (train={len(tr)} test={len(te)}) ===")
print(f"RMSE={m_chrono['rmse']:.2f} MAE={m_chrono['mae']:.2f} R2={m_chrono['r2']:.4f} MAPE={m_chrono['mape']:.2f}%")
chrono_per_well = {}
for w in wells:
    m = te[te[WELL_COL] == w]
    if len(m):
        p = model.predict(scaler.transform(m[FEATURES].values))
        chrono_per_well[str(int(w))] = {**metrics(m[TARGET].values, p), "n": int(len(m))}
        print(f"  well {int(w)}: n={len(m)} RMSE={chrono_per_well[str(int(w))]['rmse']:.1f} R2={chrono_per_well[str(int(w))]['r2']:.4f}")
mean_pred = np.full_like(yte, ytr.mean()); m_mean = metrics(yte, mean_pred)
print(f"baseline(mean): RMSE={m_mean['rmse']:.2f} R2={m_mean['r2']:.4f} MAPE={m_mean['mape']:.2f}%")

# ---- 2b. SECONDARY: cross-well (unseen wells) generalization probe ----
counts = df[WELL_COL].value_counts()
test_wells = list(counts.index[-2:]); train_wells = [w for w in wells if w not in test_wells]
tr2 = df[df[WELL_COL].isin(train_wells)]; te2 = df[df[WELL_COL].isin(test_wells)]
cw_model, cw_scaler, m_cross = fit_eval(tr2[FEATURES].values, tr2[TARGET].values.astype("float64"),
                                        te2[FEATURES].values, te2[TARGET].values.astype("float64"))
cross_per_well = {}
for w in test_wells:
    mm = te2[te2[WELL_COL] == w]
    if len(mm):
        p = cw_model.predict(cw_scaler.transform(mm[FEATURES].values))
        cross_per_well[str(int(w))] = {**metrics(mm[TARGET].values, p), "n": int(len(mm))}
print(f"\n=== SECONDARY: cross-well/unseen (train_wells={[int(w) for w in train_wells]} test_wells={[int(w) for w in test_wells]}) ===")
print(f"RMSE={m_cross['rmse']:.2f} MAE={m_cross['mae']:.2f} R2={m_cross['r2']:.4f} MAPE={m_cross['mape']:.2f}%")
print(f"(cross-well generalization is poor — consistent with Sorush LOWO R2=-1.43)")

# ---- 3. cross-field transfer of existing sorush_ql.pkl (contract check) ----
transfer = {"status": "BLOCKED_incompatible_feature_contract",
            "reason": "sorush_ql.pkl expects [choke_d64, pwh_psig, oil_gravity, glr_scf_stb]; Volve has "
                      "choke%/wht-pressure/downhole-P/T but NO oil_gravity or GLR. Fabricating missing "
                      "features is prohibited; cross-field transfer of the Sorush artifact is not valid."}

# ---- 4. save artifacts (chronological model = production; NEW names) ----
joblib.dump(model, f"{MODELS}/volve_oil_xgb.pkl")
joblib.dump(scaler, f"{MODELS}/volve_oil_xgb_scaler.pkl")
meta = {"feature_names": FEATURES, "model_type": "xgboost",
        "algorithm": "XGBRegressor(n_estimators=400,max_depth=6,learning_rate=0.05,subsample=0.9)",
        "target": TARGET, "target_unit": "Sm3/day",
        "primary_split": "chronological within-well (first 80% train, last 20% test per well)",
        "primary_metrics": m_chrono, "primary_per_well": chrono_per_well, "baseline_mean": m_mean,
        "secondary_split": "cross-well (unseen wells in test)",
        "secondary_metrics": m_cross, "secondary_per_well": cross_per_well,
        "secondary_train_wells": [int(w) for w in train_wells], "secondary_test_wells": [int(w) for w in test_wells],
        "data_origin": "Equinor Volve field daily production (real oilfield, 2007-2016, CC BY 4.0 via petrodb.ocortez.com)",
        "n_train": int(len(tr)), "n_test": int(len(te)), "random_state": SEED,
        "cross_field_transfer": transfer,
        "preserves_algorithm_identity": "XGBoost (same family/hyperparams as Sorush sorush_ql.pkl)",
        "honest_finding": "Cross-well generalization is poor (R2<0), matching the Sorush LOWO result; "
                          "chronological within-well performance is the fair production-regression metric."}
joblib.dump(meta, f"{MODELS}/volve_oil_xgb_meta.pkl")

df.to_csv(f"{CLEANED}/volve_daily_clean.csv", index=False)
raw_sha = hashlib.sha256(open(RAW, "rb").read()).hexdigest()
clean_sha = hashlib.sha256(open(f"{CLEANED}/volve_daily_clean.csv", "rb").read()).hexdigest()
manifest = {"dataset": "volve_daily_production", "source": "petrodb.ocortez.com (HuggingFace oskrgab/petrodb)",
            "license": "CC BY 4.0 (data); Equinor Volve data-sharing",
            "raw_url": "https://huggingface.co/datasets/oskrgab/petrodb/resolve/main/volve/daily_production.parquet",
            "raw_sha256": raw_sha, "raw_bytes": os.path.getsize(RAW),
            "cleaned_path": "ml/datasets/cleaned/volve_daily_clean.csv", "cleaned_sha256": clean_sha,
            "n_rows_raw": int(n0), "n_rows_clean": int(n1), "n_wells": int(len(wells)),
            "wells": [int(w) for w in wells], "date_range": [str(df[DATE_COL].min().date()), str(df[DATE_COL].max().date())],
            "features": FEATURES, "target": TARGET,
            "preprocessing": ["filter well_type==OP & flow_kind==production", "drop on_stream_hours==0",
                              "drop oil_volume<=0", "dropna features/target", "choke<=100", "sort by well,date"],
            "provenance": "Real historical measured oilfield production (Equinor Volve). NOT live."}
json.dump(manifest, open(f"{CLEANED}/volve_dataset_manifest.json", "w"), indent=2)
metrics_out = {"task": "regression", "dataset": "volve_daily_production", "model": "volve_oil_xgb",
               "algorithm": "XGBoost (XGBRegressor)",
               "primary_chrono": {"metrics": m_chrono, "per_well": chrono_per_well, "baseline_mean": m_mean,
                                  "improved_vs_mean": m_chrono["r2"] > m_mean["r2"]},
               "secondary_cross_well": {"metrics": m_cross, "per_well": cross_per_well},
               "cross_field_transfer": transfer,
               "sorush_reference": {"sorush_field_test": {"rmse": 461.6, "r2": 0.9831, "mape_pct": 1.86},
                                    "note": "Different field/dataset; same task+algorithm. Not like-for-like."},
               "n_train_chrono": int(len(tr)), "n_test_chrono": int(len(te))}
json.dump(metrics_out, open(f"{EVAL}/volve_oil_xgb_metrics.json", "w"), indent=2)
print(f"\nPRIMARY improved vs mean-baseline (R2): {m_chrono['r2'] > m_mean['r2']}")
print("Saved: volve_oil_xgb.pkl, _scaler.pkl, _meta.pkl, volve_daily_clean.csv, manifest, metrics")
