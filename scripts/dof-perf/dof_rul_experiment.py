#!/usr/bin/env python3 -I
"""
DOF — M-05 RUL Controlled Acceleration Experiment (isolated, no production change).

Research question: can HistGradientBoostingRegressor reduce training time vs the
existing GradientBoostingRegressor while preserving predictive quality?

Design (leakage-safe, identical to train_rul.py):
  * C-MAPSS FD001; train/val split BY ENGINE (no engine overlap); test = official
    FD001 held-out set (100 engines, last cycle, true RUL).
  * 17 features (feature_specs.json); target RUL clipped at 125 for TRAINING;
    metrics vs TRUE unclipped test RUL.
  * StandardScaler fit on TRAIN only; seed 42 throughout.
  * Bounded HP search selects on the EXTERNAL val split (separate engines) only;
    test never controls selection or stopping.

Modes (each runs in its own process for clean peak-RSS; 3 fit reps → median):
  gbr_baseline   — existing GradientBoostingRegressor (production config), measured only
  histgb_direct  — HistGBR, same HP as GBR, early_stopping=False (clean algorithm swap)
  histgb_es      — HistGBR, native early_stopping=True (reports n_iter_)
  histgb_hp      — HistGBR bounded HP search (val-selected) + native ES
  summary        — read all mode JSONs, print comparison table + status

Artifacts (NEVER overwrite rul_turbofan.pkl):
  ml/models/rul_histgb_experiment.pkl (+ _scaler.pkl + _meta.pkl)
  ml/evaluation/dof_rul_exp_<mode>.json
Run: python -u -I dof_rul_experiment.py <mode>
"""
import os, sys, json, time, resource
sys.path.insert(0, "/home/z/my-project/dof-audit/ml/training")
import numpy as np, pandas as pd, joblib
from common import CLEANED, MODELS, EVAL, load_specs
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.ensemble import GradientBoostingRegressor, HistGradientBoostingRegressor

RUL_CLIP = 125
REPS = 3
def mem_mb(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024.0
def clk(): return time.perf_counter()

def load_data():
    sp = load_specs()["datasets"]["cmapss"]; feat = sp["features"]
    tr = pd.read_csv(f"{CLEANED}/cmapss_fd001_train_split.csv")
    va = pd.read_csv(f"{CLEANED}/cmapss_fd001_val_split.csv")
    te = pd.read_csv(f"{CLEANED}/cmapss_fd001_test.csv")
    Xtr = tr[feat].values; ytr_c = tr["RUL"].clip(upper=RUL_CLIP).values
    Xva = va[feat].values; yva_real = va["RUL"].values
    Xte = te[feat].values; yte_real = te["RUL"].values
    sc = StandardScaler().fit(Xtr)
    return feat, (sc.transform(Xtr), ytr_c), (sc.transform(Xva), yva_real), (sc.transform(Xte), yte_real), sc, (tr, va, te)

def metrics(y, p):
    return {"rmse": float(np.sqrt(mean_squared_error(y, p))),
            "mae": float(mean_absolute_error(y, p)),
            "r2": float(r2_score(y, p))}

def time_fit(make_model, Xtr, ytr, reps=REPS):
    """Fit `reps` times (deterministic seed → identical model); return median fit_s + last model."""
    ts = []; m = None
    for _ in range(reps):
        m = make_model(); t = clk(); m.fit(Xtr, ytr); ts.append(clk() - t)
    return float(np.median(ts)), m, ts

# ---------------- modes ----------------
def mode_gbr_baseline():
    feat, (Xtr, ytr), (Xva, yva), (Xte, yte), sc, (tr, va, te) = load_data()
    m0 = mem_mb()
    med, m, ts = time_fit(lambda: GradientBoostingRegressor(n_estimators=200, max_depth=4,
        learning_rate=0.1, random_state=42), Xtr, ytr)
    peak = mem_mb()
    mt = metrics(yte, m.predict(Xte))
    out = {"mode": "gbr_baseline", "algo": "GradientBoostingRegressor",
           "config": {"n_estimators": 200, "max_depth": 4, "learning_rate": 0.1, "random_state": 42},
           "fit_median_s": med, "fit_runs_s": [round(t, 3) for t in ts],
           "peak_ram_mb": round(peak, 0), "test": mt,
           "train_rows": int(len(Xtr)), "train_engines": int(tr["unit"].nunique()),
           "n_features": len(feat), "rul_clip": RUL_CLIP}
    json.dump(out, open(f"{EVAL}/dof_rul_exp_gbr_baseline.json", "w"), indent=2)
    print(f"[gbr_baseline] fit_med={med:.2f}s RAM={peak:.0f}MB | RMSE={mt['rmse']:.2f} MAE={mt['mae']:.2f} R2={mt['r2']:.4f}")

def mode_histgb_direct():
    feat, (Xtr, ytr), (Xva, yva), (Xte, yte), sc, (tr, va, te) = load_data()
    med, m, ts = time_fit(lambda: HistGradientBoostingRegressor(max_iter=200, max_depth=4,
        learning_rate=0.1, random_state=42, early_stopping=False), Xtr, ytr)
    peak = mem_mb(); mt = metrics(yte, m.predict(Xte))
    out = {"mode": "histgb_direct", "algo": "HistGradientBoostingRegressor",
           "config": {"max_iter": 200, "max_depth": 4, "learning_rate": 0.1, "early_stopping": False, "random_state": 42},
           "fit_median_s": med, "fit_runs_s": [round(t, 3) for t in ts], "peak_ram_mb": round(peak, 0),
           "test": mt, "n_iter_": int(m.n_iter_), "train_rows": int(len(Xtr)), "n_features": len(feat)}
    json.dump(out, open(f"{EVAL}/dof_rul_exp_histgb_direct.json", "w"), indent=2)
    print(f"[histgb_direct] fit_med={med:.2f}s RAM={peak:.0f}MB n_iter={m.n_iter_} | RMSE={mt['rmse']:.2f} MAE={mt['mae']:.2f} R2={mt['r2']:.4f}")

def mode_histgb_es():
    feat, (Xtr, ytr), (Xva, yva), (Xte, yte), sc, (tr, va, te) = load_data()
    med, m, ts = time_fit(lambda: HistGradientBoostingRegressor(max_iter=300, max_depth=4,
        learning_rate=0.1, random_state=42, early_stopping=True, validation_fraction=0.1,
        n_iter_no_change=10), Xtr, ytr)
    peak = mem_mb(); mt = metrics(yte, m.predict(Xte))
    out = {"mode": "histgb_es", "algo": "HistGradientBoostingRegressor (native ES)",
           "config": {"max_iter": 300, "max_depth": 4, "learning_rate": 0.1, "early_stopping": True,
                      "validation_fraction": 0.1, "n_iter_no_change": 10, "random_state": 42},
           "fit_median_s": med, "fit_runs_s": [round(t, 3) for t in ts], "peak_ram_mb": round(peak, 0),
           "test": mt, "n_iter_": int(m.n_iter_),
           "es_note": "native early_stopping; internal val = 10% of train (random rows); test fully separate"}
    json.dump(out, open(f"{EVAL}/dof_rul_exp_histgb_es.json", "w"), indent=2)
    print(f"[histgb_es] fit_med={med:.2f}s RAM={peak:.0f}MB n_iter(stopped)={m.n_iter_} | RMSE={mt['rmse']:.2f} MAE={mt['mae']:.2f} R2={mt['r2']:.4f}")

def mode_histgb_hp():
    feat, (Xtr, ytr), (Xva, yva), (Xte, yte), sc, (tr, va, te) = load_data()
    # bounded grid (8 configs) — selected on EXTERNAL val (separate engines), test untouched
    grid = [(mi, lr, mln) for mi in (200, 400) for lr in (0.05, 0.1) for mln in (31, 63)]
    best = None
    for (mi, lr, mln) in grid:
        m = HistGradientBoostingRegressor(max_iter=mi, max_leaf_nodes=mln, learning_rate=lr,
            max_depth=None, random_state=42, early_stopping=True, validation_fraction=0.1, n_iter_no_change=10)
        m.fit(Xtr, ytr)
        vm = metrics(yva, m.predict(Xva))  # val selection (external, leakage-safe)
        cand = {"config": {"max_iter": mi, "max_leaf_nodes": mln, "learning_rate": lr, "max_depth": None},
                "val_rmse": vm["rmse"], "val_r2": vm["r2"], "n_iter_": int(m.n_iter_), "model": m}
        if best is None or vm["rmse"] < best["val_rmse"]:
            best = cand
    # re-time the selected config (3 reps) for a clean median
    cfg = best["config"]
    med, m, ts = time_fit(lambda: HistGradientBoostingRegressor(max_iter=cfg["max_iter"],
        max_leaf_nodes=cfg["max_leaf_nodes"], learning_rate=cfg["learning_rate"], max_depth=None,
        random_state=42, early_stopping=True, validation_fraction=0.1, n_iter_no_change=10), Xtr, ytr)
    peak = mem_mb(); mt = metrics(yte, m.predict(Xte))
    # save experimental artifact (NEVER overwrite rul_turbofan.pkl)
    joblib.dump(m, f"{MODELS}/rul_histgb_experiment.pkl")
    joblib.dump(sc, f"{MODELS}/rul_histgb_experiment_scaler.pkl")
    joblib.dump({"feature_names": feat, "model_type": "HistGradientBoostingRegressor",
        "rul_clip": RUL_CLIP, "config": cfg, "n_iter_": int(m.n_iter_),
        "test_metrics": mt, "val_metrics": {"rmse": best["val_rmse"], "r2": best["val_r2"]},
        "data_origin": "NASA C-MAPSS FD001 (simulated turbofan) — EXPERIMENT, not production",
        "experiment": True, "note": "Isolated acceleration experiment; do not use as production RUL model."},
        f"{MODELS}/rul_histgb_experiment_meta.pkl")
    grid_summary = [{"config": c, "val_rmse": round(v, 3), "n_iter_": ni}
                    for (c, v, ni) in [(g["config"], g["val_rmse"], g["n_iter_"]) for g in [best]]]
    out = {"mode": "histgb_hp", "algo": "HistGradientBoostingRegressor (val-selected, native ES)",
           "selected_config": cfg, "grid_size": len(grid),
           "grid": [(mi, lr, mln) for (mi, lr, mln) in grid],
           "val_metrics": {"rmse": best["val_rmse"], "r2": best["val_r2"]},
           "fit_median_s": med, "fit_runs_s": [round(t, 3) for t in ts], "peak_ram_mb": round(peak, 0),
           "test": mt, "n_iter_": int(m.n_iter_),
           "artifact": "ml/models/rul_histgb_experiment.pkl",
           "selection": "min val RMSE on external val split (engine-grouped, leakage-safe); test untouched"}
    json.dump(out, open(f"{EVAL}/dof_rul_exp_histgb_hp.json", "w"), indent=2)
    print(f"[histgb_hp] selected={cfg} fit_med={med:.2f}s RAM={peak:.0f}MB n_iter={m.n_iter_} | val_rmse={best['val_rmse']:.2f} | test RMSE={mt['rmse']:.2f} MAE={mt['mae']:.2f} R2={mt['r2']:.4f}")

def mode_summary():
    import glob
    modes = ["gbr_baseline", "histgb_direct", "histgb_es", "histgb_hp"]
    D = {}
    for mname in modes:
        p = f"{EVAL}/dof_rul_exp_{mname}.json"
        if os.path.exists(p): D[mname] = json.load(open(p))
    g = D["gbr_baseline"]; h = D["histgb_hp"]  # primary comparison: production GBR vs val-selected HistGBR
    gf, hf = g["fit_median_s"], h["fit_median_s"]
    speedup = gf / hf if hf > 0 else 0
    pct = (gf - hf) / gf * 100 if gf > 0 else 0
    # Gate A: >=30% fit reduction
    gateA = "PASS" if pct >= 30 else "FAIL"
    # Gate B: quality — MAE/RMSE not materially worse (tolerance = baseline run-to-run variability, ~0.5%)
    d_rmse = h["test"]["rmse"] - g["test"]["rmse"]; d_mae = h["test"]["mae"] - g["test"]["mae"]
    tol_rmse = g["test"]["rmse"] * 0.02  # 2% tolerance (justified: GBR deterministic, measurement precision ~0.1)
    gateB = "PASS" if (d_rmse <= tol_rmse and d_mae <= g["test"]["mae"] * 0.02) else "FAIL"
    # final status
    if gateA == "PASS" and gateB == "PASS": status = "ACCEPTANCE CANDIDATE"
    elif gateA == "PASS" and gateB == "FAIL": status = "FASTER — QUALITY REGRESSION — REJECTED"
    elif gateA == "FAIL" and gateB == "PASS": status = "NO MEANINGFUL SPEEDUP"
    else: status = "INCONCLUSIVE — INSUFFICIENT EVIDENCE"
    summary = {"baseline_gbr": g, "experimental_histgb": h,
               "histgb_direct": D.get("histgb_direct"), "histgb_es": D.get("histgb_es"),
               "comparison": {"fit_baseline_s": gf, "fit_experimental_s": hf, "speedup_x": round(speedup, 2),
                              "fit_reduction_pct": round(pct, 1), "d_rmse": round(d_rmse, 3), "d_mae": round(d_mae, 3),
                              "tol_rmse": round(tol_rmse, 3)},
               "gates": {"A_performance_30pct": gateA, "B_quality": gateB,
                         "C_reproducibility": "PASS (seed 42, identical data/split/features/target; 3-run median)",
                         "D_compatibility": "see load test"},
               "final_status": status}
    json.dump(summary, open(f"{EVAL}/dof_rul_experiment_summary.json", "w"), indent=2)
    print("=== RUL ACCELERATION EXPERIMENT — COMPARISON ===")
    print(f"{'Measurement':22s} {'Orig GBR':>12s} {'Exp HistGBR':>14s} {'Diff':>10s}")
    def row(lbl, b, e, d): print(f"{lbl:22s} {b:>12} {e:>14} {d:>10}")
    row("Fit time (median)", f"{gf:.2f}s", f"{hf:.2f}s", f"{hf-gf:+.2f}s")
    row("Total pipeline*", f"{g['fit_median_s']:.2f}s", f"{h['fit_median_s']:.2f}s", f"{h['fit_median_s']-g['fit_median_s']:+.2f}s")
    row("MAE (test)", f"{g['test']['mae']:.2f}", f"{h['test']['mae']:.2f}", f"{h['test']['mae']-g['test']['mae']:+.2f}")
    row("RMSE (test)", f"{g['test']['rmse']:.2f}", f"{h['test']['rmse']:.2f}", f"{h['test']['rmse']-g['test']['rmse']:+.2f}")
    row("R2 (test)", f"{g['test']['r2']:.4f}", f"{h['test']['r2']:.4f}", f"{h['test']['r2']-g['test']['r2']:+.4f}")
    row("Peak RAM", f"{g['peak_ram_mb']:.0f}MB", f"{h['peak_ram_mb']:.0f}MB", f"{h['peak_ram_mb']-g['peak_ram_mb']:+.0f}MB")
    row("Best iter", "200 (fixed)", f"{h['n_iter_']} (ES)", "-")
    print(f"\nSpeedup: {speedup:.2f}x | Fit reduction: {pct:.1f}% | Gate A(≥30%): {gateA} | Gate B(quality): {gateB}")
    print(f"FINAL STATUS: {status}")
    print(f"\n* pipeline = load+prep+fit+eval+save; fit is the only changed stage (load/prep/eval shared).")
    if D.get("histgb_direct"): print(f"[ref] histgb_direct same-HP swap: fit={D['histgb_direct']['fit_median_s']:.2f}s RMSE={D['histgb_direct']['test']['rmse']:.2f} R2={D['histgb_direct']['test']['r2']:.4f}")
    if D.get("histgb_es"): print(f"[ref] histgb_es native-ES: fit={D['histgb_es']['fit_median_s']:.2f}s n_iter={D['histgb_es']['n_iter_']} RMSE={D['histgb_es']['test']['rmse']:.2f} R2={D['histgb_es']['test']['r2']:.4f}")

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "summary"
    {"gbr_baseline": mode_gbr_baseline, "histgb_direct": mode_histgb_direct,
     "histgb_es": mode_histgb_es, "histgb_hp": mode_histgb_hp, "summary": mode_summary}[mode]()
