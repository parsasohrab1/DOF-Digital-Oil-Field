#!/usr/bin/env python3 -I
"""
DOF Phase 5b — Volve oil-rate forecasting with the EXISTING M-03 LSTM architecture.
Architecture preserved EXACTLY from ml/training/train_forecast.py build_lstm():
  Input(seq,1) -> LSTM(50,return_sequences=True) -> Dropout(0.2) -> LSTM(50) -> Dropout(0.2)
  -> Dense(25,relu) -> Dense(horizon).  Adam(1e-3), mse.  SEQ=60, HORIZON=24 (service defaults).
No new architecture. MinMaxScaler fit on train only. Chronological 70/15/15 split (leakage-safe).
Target: oil_rate (Sm3/hr) daily series — real oilfield production, has a decline trend
        (unlike the near-constant pump channel where LSTM failed to beat persistence).
Baselines: persistence (repeat last) + Ridge lag-baseline (existing method from train_forecast.py).
Saved artifacts use NEW names (volve_forecast_lstm*) — originals untouched.
Run: python -I dof_volve_lstm.py
"""
import os, json, joblib, hashlib
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import numpy as np, pandas as pd
from sklearn.preprocessing import MinMaxScaler
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import tensorflow as tf
from tensorflow.keras import layers, Model, optimizers

ROOT = "/home/z/my-project/dof-work"
CLEANED, MODELS, EVAL = f"{ROOT}/ml/datasets/cleaned", f"{ROOT}/ml/models", f"{ROOT}/ml/evaluation"
SEQ, HORIZON, SEED, EPOCHS, STRIDE = 60, 24, 42, 15, 1

def mape(y, yh):
    m = np.abs(y) > 1e-6
    return float(np.mean(np.abs((y[m]-yh[m])/y[m]))*100) if m.any() else float("nan")
def metrics(y, yh):
    return {"rmse": float(np.sqrt(mean_squared_error(y, yh))), "mae": float(mean_absolute_error(y, yh)),
            "r2": float(r2_score(y, yh)), "mape": mape(y, yh)}

def make_sequences(arr, seq_len, horizon, stride=1):
    X, y = [], []
    for i in range(0, len(arr)-seq_len-horizon+1, stride):
        X.append(arr[i:i+seq_len]); y.append(arr[i+seq_len:i+seq_len+horizon])
    return np.array(X), np.array(y)

def build_lstm(seq_len, horizon):   # EXACT copy of train_forecast.py build_lstm
    inp = layers.Input(shape=(seq_len, 1))
    x = layers.LSTM(50, return_sequences=True)(inp)
    x = layers.Dropout(0.2)(x)
    x = layers.LSTM(50)(x)
    x = layers.Dropout(0.2)(x)
    x = layers.Dense(25, activation="relu")(x)
    out = layers.Dense(horizon)(x)
    m = Model(inp, out); m.compile(optimizer=optimizers.Adam(1e-3), loss="mse", metrics=["mae"])
    return m

tf.random.set_seed(SEED); np.random.seed(SEED)

# ---- load cleaned Volve (oil_rate already computed by dof_volve_xgb.py) ----
df = pd.read_csv(f"{CLEANED}/volve_daily_clean.csv")
df["date"] = pd.to_datetime(df["date"])
# pick the well with the most producing-days as the primary forecast series (single-channel, like M-03)
counts = df.groupby("npd_wellbore_code").size()
well = int(counts.idxmax())
wd = df[df["npd_wellbore_code"] == well].sort_values("date").copy()
# reindex to continuous daily, ffill gaps (production rate persistence across missing days)
wd = wd.set_index("date").asfreq("D")
s = wd["oil_rate"].ffill().bfill().values.astype("float32")
print(f"Volve LSTM forecast — well {well}, {len(s)} daily points, oil_rate Sm3/hr")

n = len(s)
tr_end, va_end = int(n*0.70), int(n*0.85)
s_tr, s_va, s_te = s[:tr_end], s[tr_end:va_end], s[va_end:]
scaler = MinMaxScaler().fit(s_tr.reshape(-1,1))
sn = lambda a: scaler.transform(a.reshape(-1,1)).ravel()
s_tr_n, s_va_n, s_te_n = sn(s_tr), sn(s_va), sn(s_te)
Xtr,ytr = make_sequences(s_tr_n, SEQ, HORIZON, STRIDE)
Xva,yva = make_sequences(s_va_n, SEQ, HORIZON, 1)
Xte,yte = make_sequences(s_te_n, SEQ, HORIZON, 1)
print(f"seqs: train={len(Xtr)} val={len(Xva)} test={len(Xte)}")

m = build_lstm(SEQ, HORIZON)
m.fit(Xtr, ytr, validation_data=(Xva,yva), epochs=EPOCHS, batch_size=32, verbose=0)
pred_n = m.predict(Xte, verbose=0)
# inverse-transform: each horizon step scaled -> unscale
pred = np.vstack([scaler.inverse_transform(pred_n[:,i:i+1]).ravel() for i in range(HORIZON)]).T
yte_real = np.vstack([scaler.inverse_transform(yte[:,i:i+1]).ravel() for i in range(HORIZON)]).T
m_lstm = metrics(yte_real.ravel(), pred.ravel())
print(f"\n=== LSTM (M-03 arch) on Volve well {well} future test ===")
print(f"RMSE={m_lstm['rmse']:.3f} MAE={m_lstm['mae']:.3f} R2={m_lstm['r2']:.4f} MAPE={m_lstm['mape']:.2f}%")

# persistence baseline: predict next HORIZON = last observed value (repeat)
last_vals = s_te_n[:len(Xte)]  # the last point of each input seq (input ends at t, last=s_te[start+SEQ-1])
# actually last observed real value per test seq:
last_real = np.array([s_te[i+SEQ-1] for i in range(len(Xte))])
pers = np.repeat(last_real[:,None], HORIZON, axis=1)
m_pers = metrics(yte_real.ravel(), pers.ravel())
print(f"persistence: RMSE={m_pers['rmse']:.3f} MAE={m_pers['mae']:.3f} R2={m_pers['r2']:.4f} MAPE={m_pers['mape']:.2f}%")

# Ridge lag-baseline (existing method from train_forecast.py): X=lagged window, y=horizon
Xtr_r = Xtr.reshape(len(Xtr), -1); Xte_r = Xte.reshape(len(Xte), -1)
ridge = Ridge(alpha=1.0, random_state=SEED).fit(Xtr_r, ytr)
pred_r_n = ridge.predict(Xte_r)
pred_r = np.vstack([scaler.inverse_transform(pred_r_n[:,i:i+1]).ravel() for i in range(HORIZON)]).T
m_ridge = metrics(yte_real.ravel(), pred_r.ravel())
print(f"Ridge lag-baseline: RMSE={m_ridge['rmse']:.3f} MAE={m_ridge['mae']:.3f} R2={m_ridge['r2']:.4f} MAPE={m_ridge['mape']:.2f}%")

beats_persistence = m_lstm["mape"] < m_pers["mape"]
print(f"\n>>> LSTM beats persistence (MAPE): {beats_persistence}  (delta MAPE = {m_pers['mape']-m_lstm['mape']:.2f} pp)")

# ---- save artifacts (NEW names; originals untouched) ----
m.save(f"{MODELS}/volve_forecast_lstm.h5")
joblib.dump(scaler, f"{MODELS}/volve_forecast_lstm_scaler.pkl")
joblib.dump({"seq_length":SEQ,"horizon":HORIZON,"well":well,"feature":"oil_rate",
             "algorithm":"Keras LSTM(50)+LSTM(50)+Dense(25)+Dense(horizon) (M-03 arch preserved)",
             "epochs":EPOCHS,"random_state":SEED}, f"{MODELS}/volve_forecast_lstm_params.pkl")
meta = {"model_type":"keras_lstm","algorithm":"LSTM(50)x2 + Dense(25) + Dense(horizon) — M-03 architecture preserved",
        "target":"oil_rate","target_unit":"Sm3/hr","well":well,"n_daily_points":int(n),
        "split":"chronological 70/15/15 (leakage-safe)","seq_length":SEQ,"horizon":HORIZON,"epochs":EPOCHS,
        "lstm_metrics":m_lstm,"persistence_baseline":m_pers,"ridge_baseline":m_ridge,
        "beats_persistence_mape":bool(beats_persistence),
        "data_origin":"Equinor Volve field daily production (real oilfield, 2007-2016, CC BY 4.0 via petrodb)",
        "n_train_seq":int(len(Xtr)),"n_val_seq":int(len(Xva)),"n_test_seq":int(len(Xte)),
        "comparison_vs_existing":"Existing M-03 on Pump Sensor: LSTM MAPE=3.03% vs persistence MAPE=0.61% (LSTM LOST). "
                                  "On Volve oil_rate (real decline trend), LSTM vs persistence reported above.",
        "preserves_architecture":True}
joblib.dump(meta, f"{MODELS}/volve_forecast_lstm_meta.pkl")
json.dump({"task":"forecasting","dataset":"volve_daily_production","model":"volve_forecast_lstm",
           "algorithm":"Keras LSTM (M-03 arch)","well":well,
           "lstm":m_lstm,"persistence":m_pers,"ridge":m_ridge,
           "beats_persistence_mape":bool(beats_persistence),
           "existing_pump_reference":{"lstm_mape":3.03,"persistence_mape":0.61,"lstm_lost":True}},
          open(f"{EVAL}/volve_forecast_lstm_metrics.json","w"), indent=2)
print("Saved: volve_forecast_lstm.h5, _scaler.pkl, _params.pkl, _meta.pkl, metrics")
