#!/usr/bin/env python3 -I
"""
DOF Phase 5b-2 — Volve oil-rate forecasting: M-03 LSTM on a DIFFERENCED target.

CONTROLLED EXPERIMENT (no architecture change, no new algorithm):
  - Architecture PRESERVED EXACTLY from ml/training/train_forecast.py build_lstm():
    Input(60,1)->LSTM(50,return_seq)->Drop(0.2)->LSTM(50)->Drop(0.2)->Dense(25,relu)->Dense(24)
    Adam(1e-3), mse, SEQ=60, HORIZON=24, EPOCHS=15, batch=32, seed=42. Identical to dof_volve_lstm.py.
  - ONLY the target transformation changes: oil_rate LEVEL series -> first DIFFERENCE
    d[t] = s[t] - s[t-1] (rate-of-change). Same single-channel seq->horizon contract -> COMPATIBLE.
  - Motivation (a priori, NOT test-driven): the level series is smooth with a decline trend, so
    level-persistence (MAPE 9.05%) is near-optimal and the level-LSTM lost badly (MAPE 228%).
    Differencing removes the trend, forcing the LSTM to model day-to-day changes — if it captures
    the mean decline rate it can beat flat persistence on a declining test period.

LEAKAGE SAFETY:
  - d[t]=s[t]-s[t-1] uses only past values (no future).
  - MinMaxScaler fit on TRAIN differences ONLY (separate from the level scaler).
  - Reconstruction anchor = s[t_end_of_input] (last KNOWN actual level at forecast time).
  - Chronological 70/15/15 split (same fractions as original); test calendar period matches original.

RECONSTRUCTION (forecast correctness):
  pred_level[t+h] = anchor + cumsum(d_hat[0:h])  for h=1..HORIZON   (anchor = last known actual)
  Sanity check: reconstruct levels from ACTUAL d -> must equal actual levels exactly.

GATE: differenced-LSTM reconstructed-to-levels MAPE < level-persistence MAPE on the SAME test seqs.
Original level-LSTM result (MAPE 228% vs persistence 9.05%) reported alongside for comparison.

Saved under NEW names (volve_forecast_lstm_diff*) — originals untouched.
Run: python -I dof_volve_lstm_diff.py
"""
import os, json, joblib
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import numpy as np, pandas as pd
from sklearn.preprocessing import MinMaxScaler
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

def build_lstm(seq_len, horizon):   # EXACT copy of train_forecast.py build_lstm (M-03)
    inp = layers.Input(shape=(seq_len, 1))
    x = layers.LSTM(50, return_sequences=True)(inp)
    x = layers.Dropout(0.2)(x)
    x = layers.LSTM(50)(x)
    x = layers.Dropout(0.2)(x)
    x = layers.Dense(25, activation="relu")(x)
    out = layers.Dense(horizon)(x)
    m = Model(inp, out); m.compile(optimizer=optimizers.Adam(1e-3), loss="mse", metrics=["mae"])
    return m

def make_sequences(arr, seq_len, horizon, stride=1):
    X, y, starts = [], [], []
    for i in range(0, len(arr)-seq_len-horizon+1, stride):
        X.append(arr[i:i+seq_len]); y.append(arr[i+seq_len:i+seq_len+horizon]); starts.append(i)
    return np.array(X), np.array(y), np.array(starts)

def run_well(s, well_label):
    """s: 1D level series (continuous daily, ffill/bfill). Returns dict of results."""
    n = len(s)
    d = np.diff(s).astype("float32")            # first difference, length n-1
    nd = len(d)
    tr_end = int(nd*0.70); va_end = int(nd*0.85)
    d_tr, d_va, d_te = d[:tr_end], d[tr_end:va_end], d[va_end:]
    scaler = MinMaxScaler().fit(d_tr.reshape(-1,1))   # fit on TRAIN diffs ONLY
    sn = lambda a: scaler.transform(a.reshape(-1,1)).ravel()
    d_tr_n, d_va_n, d_te_n = sn(d_tr), sn(d_va), sn(d_te)
    Xtr,ytr,_ = make_sequences(d_tr_n, SEQ, HORIZON, STRIDE)
    Xva,yva,_ = make_sequences(d_va_n, SEQ, HORIZON, 1)
    Xte,yte,starts_te = make_sequences(d_te_n, SEQ, HORIZON, 1)
    if len(Xtr) < SEQ or len(Xte) == 0:
        return None
    tf.keras.utils.set_random_seed(SEED); tf.config.experimental.enable_op_determinism() if hasattr(tf.config.experimental,"enable_op_determinism") else None
    m = build_lstm(SEQ, HORIZON)
    m.fit(Xtr, ytr, validation_data=(Xva,yva), epochs=EPOCHS, batch_size=32, verbose=0)
    d_hat_n = m.predict(Xte, verbose=0)                          # scaled predicted diffs
    d_hat = np.vstack([scaler.inverse_transform(d_hat_n[:,i:i+1]).ravel() for i in range(HORIZON)]).T  # real diffs
    yte_real = np.vstack([scaler.inverse_transform(yte[:,i:i+1]).ravel() for i in range(HORIZON)]).T   # actual diffs

    # reconstruct LEVELS: anchor = s[va_end + start + SEQ] (last known actual at end of input window)
    anchors = np.array([s[va_end + st + SEQ] for st in starts_te])           # (n_te,)
    pred_lvl = anchors[:,None] + np.cumsum(d_hat, axis=1)                    # (n_te, HORIZON)
    act_lvl  = np.array([s[va_end + st + SEQ + 1 : va_end + st + SEQ + 1 + HORIZON] for st in starts_te])
    # --- reconstruction correctness sanity check: actual diffs -> levels must equal actual levels ---
    recon_from_actual = anchors[:,None] + np.cumsum(yte_real, axis=1)
    recon_err = float(np.max(np.abs(recon_from_actual - act_lvl)))
    # persistence baseline (repeat last known level) on SAME test seqs
    pers_lvl = np.repeat(anchors[:,None], HORIZON, axis=1)
    m_lstm = metrics(act_lvl.ravel(), pred_lvl.ravel())
    m_pers = metrics(act_lvl.ravel(), pers_lvl.ravel())
    return {"well": well_label, "n_daily": int(n), "n_train_seq": int(len(Xtr)),
            "n_val_seq": int(len(Xva)), "n_test_seq": int(len(Xte)),
            "split": f"chronological 70/15/15 on d (tr_end={tr_end}, va_end={va_end})",
            "test_calendar": "same tail 15% period as original level run",
            "diff_lstm_reconstructed": m_lstm, "level_persistence": m_pers,
            "reconstruction_max_abs_err": recon_err,
            "beats_persistence_mape": bool(m_lstm["mape"] < m_pers["mape"]),
            "mape_delta_pp": float(m_pers["mape"] - m_lstm["mape"])}

# ---------------- load Volve ----------------
df = pd.read_csv(f"{CLEANED}/volve_daily_clean.csv")
df["date"] = pd.to_datetime(df["date"])
counts = df.groupby("npd_wellbore_code").size()
primary_well = int(counts.idxmax())
print(f"Volve differenced-target M-03 — primary well {primary_well}; OP wells: {sorted(int(w) for w in counts.index)}")

def well_series(w):
    wd = df[df["npd_wellbore_code"]==w].sort_values("date").set_index("date").asfreq("D")
    return wd["oil_rate"].ffill().bfill().values.astype("float32")

# primary well (same as original M-03 for direct comparability)
s = well_series(primary_well)
prim = run_well(s, primary_well)
print(f"\n=== PRIMARY well {primary_well} ({prim['n_daily']} daily pts; test seqs={prim['n_test_seq']}) ===")
print(f"split: {prim['split']}")
print(f"diff-LSTM (reconstructed to levels): RMSE={prim['diff_lstm_reconstructed']['rmse']:.3f} MAE={prim['diff_lstm_reconstructed']['mae']:.3f} R2={prim['diff_lstm_reconstructed']['r2']:.4f} MAPE={prim['diff_lstm_reconstructed']['mape']:.2f}%")
print(f"level-persistence (SAME test seqs):  RMSE={prim['level_persistence']['rmse']:.3f} MAE={prim['level_persistence']['mae']:.3f} R2={prim['level_persistence']['r2']:.4f} MAPE={prim['level_persistence']['mape']:.2f}%")
print(f"reconstruction sanity max|recon(actual d)-actual lvl|={prim['reconstruction_max_abs_err']:.2e} (must be ~0)")
print(f">>> GATE (diff-LSTM MAPE < persistence MAPE): {prim['beats_persistence_mape']}  (delta = {prim['mape_delta_pp']:.2f} pp)")

# per-well generalization table (train M-03 per-well on each OP well with enough data)
print("\n=== PER-WELL generalization (M-03 differenced, trained per-well) ===")
per_well = []
for w in sorted(int(w) for w in counts.index):
    sw = well_series(w)
    if len(sw) < SEQ + HORIZON + 30:    # need enough data
        print(f"  well {w}: SKIP ({len(sw)} pts < {SEQ+HORIZON+30})")
        continue
    r = run_well(sw, w)
    if r is None:
        print(f"  well {w}: SKIP (insufficient sequences)")
        continue
    per_well.append(r)
    b = "BEAT" if r["beats_persistence_mape"] else "lost"
    print(f"  well {w}: test={r['n_test_seq']:4d}  diff-LSTM MAPE={r['diff_lstm_reconstructed']['mape']:7.2f}%  persistence MAPE={r['level_persistence']['mape']:7.2f}%  R2_lstm={r['diff_lstm_reconstructed']['r2']:+.3f}  -> {b} (Δ{r['mape_delta_pp']:+.2f}pp)")

n_beat = sum(r["beats_persistence_mape"] for r in per_well)
print(f"\nper-well: {n_beat}/{len(per_well)} wells beat persistence")

# ---------------- original level-LSTM result (for comparison) ----------------
orig = {}
try:
    oj = json.load(open(f"{EVAL}/volve_forecast_lstm_metrics.json"))
    orig = {"lstm_mape": oj.get("lstm",{}).get("mape"), "persistence_mape": oj.get("persistence",{}).get("mape"),
            "lstm_r2": oj.get("lstm",{}).get("r2"), "persistence_r2": oj.get("persistence",{}).get("r2")}
except Exception as e:
    orig = {"note": f"could not load original metrics: {e}"}
print(f"\nORIGINAL level-LSTM (well {primary_well}): MAPE={orig.get('lstm_mape')}% vs persistence MAPE={orig.get('persistence_mape')}%")

# ---------------- save artifacts (NEW names) ----------------
# retrain primary model for a clean save (deterministic)
tf.keras.utils.set_random_seed(SEED)
n = len(s); d = np.diff(s).astype("float32"); nd=len(d)
tr_end=int(nd*0.70); va_end=int(nd*0.85)
scaler_save = MinMaxScaler().fit(d[:tr_end].reshape(-1,1))
sn=lambda a: scaler_save.transform(a.reshape(-1,1)).ravel()
Xtr,ytr,_=make_sequences(sn(d[:tr_end]),SEQ,HORIZON,STRIDE)
Xva,yva,_=make_sequences(sn(d[tr_end:va_end]),SEQ,HORIZON,1)
msave=build_lstm(SEQ,HORIZON); msave.fit(Xtr,ytr,validation_data=(Xva,yva),epochs=EPOCHS,batch_size=32,verbose=0)
msave.save(f"{MODELS}/volve_forecast_lstm_diff.h5")
joblib.dump(scaler_save, f"{MODELS}/volve_forecast_lstm_diff_scaler.pkl")
joblib.dump({"seq_length":SEQ,"horizon":HORIZON,"well":primary_well,"feature":"oil_rate_first_difference",
             "target_transform":"d[t]=s[t]-s[t-1] (first difference, rate of change)",
             "algorithm":"Keras LSTM(50)x2+Dense(25)+Dense(24) (M-03 arch preserved, target differenced)",
             "epochs":EPOCHS,"random_state":SEED,"reconstruction":"pred_lvl=anchor+cumsum(d_hat); anchor=last known actual"},
            f"{MODELS}/volve_forecast_lstm_diff_params.pkl")
meta = {"model_type":"keras_lstm","algorithm":"LSTM(50)x2 + Dense(25) + Dense(24) — M-03 architecture PRESERVED; target = first-differenced oil_rate",
        "target":"oil_rate_first_difference","target_unit":"Sm3/hr per day","reconstruction":"level = last_known_actual + cumsum(predicted_diff)",
        "well":primary_well,"n_daily_points":int(n),"split":"chronological 70/15/15 on differenced series (leakage-safe)",
        "seq_length":SEQ,"horizon":HORIZON,"epochs":EPOCHS,"random_state":SEED,
        "diff_lstm_reconstructed_metrics":prim["diff_lstm_reconstructed"],"level_persistence_metrics":prim["level_persistence"],
        "reconstruction_max_abs_err":prim["reconstruction_max_abs_err"],
        "beats_persistence_mape":prim["beats_persistence_mape"],"mape_delta_pp":prim["mape_delta_pp"],
        "per_well": [{"well":r["well"],"n_test_seq":r["n_test_seq"],
                      "diff_lstm_mape":r["diff_lstm_reconstructed"]["mape"],"persistence_mape":r["level_persistence"]["mape"],
                      "diff_lstm_r2":r["diff_lstm_reconstructed"]["r2"],"beats":r["beats_persistence_mape"]} for r in per_well],
        "per_well_beat_count":f"{n_beat}/{len(per_well)}",
        "original_level_lstm_reference":orig,
        "leakage_checks":{"differencing_uses_past_only":True,"scaler_fit_on_train_diffs_only":True,
                          "reconstruction_anchor_is_last_known_actual":True,"test_period_held_out":True,
                          "no_future_info_in_features_or_normalization":True},
        "compatibility":"M-03 contract = scalar seq->horizon vector; differenced series is the same contract -> COMPATIBLE (target transform only, no arch change)",
        "data_origin":"Equinor Volve field daily production (real oilfield, 2007-2016, CC BY 4.0 via petrodb)",
        "preserves_architecture":True,"preserves_algorithm":True,"preserves_original_artifacts":True}
joblib.dump(meta, f"{MODELS}/volve_forecast_lstm_diff_meta.pkl")
json.dump({"task":"forecasting","dataset":"volve_daily_production","model":"volve_forecast_lstm_diff",
           "algorithm":"Keras LSTM (M-03 arch, target=differenced oil_rate)","well":primary_well,
           "diff_lstm_reconstructed":prim["diff_lstm_reconstructed"],"level_persistence":prim["level_persistence"],
           "reconstruction_max_abs_err":prim["reconstruction_max_abs_err"],
           "beats_persistence_mape":prim["beats_persistence_mape"],"mape_delta_pp":prim["mape_delta_pp"],
           "per_well":[{"well":r["well"],"diff_lstm_mape":r["diff_lstm_reconstructed"]["mape"],
                        "persistence_mape":r["level_persistence"]["mape"],"beats":r["beats_persistence_mape"]} for r in per_well],
           "per_well_beat_count":f"{n_beat}/{len(per_well)}",
           "original_level_lstm_reference":orig,
           "leakage_checks":meta["leakage_checks"],"compatibility":meta["compatibility"]},
          open(f"{EVAL}/volve_forecast_lstm_diff_metrics.json","w"), indent=2)
print("\nSaved: volve_forecast_lstm_diff.h5, _scaler.pkl, _params.pkl, _meta.pkl, metrics")
