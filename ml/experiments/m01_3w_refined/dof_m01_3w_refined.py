#!/usr/bin/env python3 -I
"""
DOF M-01 Real Oilfield Validation & Controlled Improvement — refined 3W experiment.

Algorithm family PRESERVED: sklearn IsolationForest(n_estimators=200,
contamination="auto", random_state=42, n_jobs=-1) — same as production M-01
(ml/models/anomaly_detection_v1.pkl) and both previous 3W runs.

Changes vs the prior windowed-stat run (authorized levers only):
  1. Trailing 300 s context statistics per 60 s window (causal, in-instance).
  2. Physically meaningful aggregation for binary ESTADO-* variables
     (fraction-on, transition count).
  3. Feature-set selection on a validation split that includes 3 anomaly
     instances (one per class); threshold rule UNCHANGED (5% quantile of
     val-normal decision scores); held-out test evaluated exactly once.

Splits are instance-level (no window/row crosses splits). Scaler + IsolationForest
fit on normal train instances only. The prior windowed model is re-evaluated on the
SAME window grid with its own scaler + threshold (same-split baseline B').

Artifacts -> ml/experiments/m01_3w_refined/  (production ml/models/ untouched)
Run: python -I dof_m01_3w_refined.py
"""
import hashlib
import json
import os
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                      # repo root
RAW = ROOT / "ml/datasets/external/3w_raw"
OBS = RAW / "observations"
EXP = ROOT / "ml/experiments/m01_3w_refined"
CACHE = EXP / "windows_cache"
CACHE.mkdir(parents=True, exist_ok=True)
SEED = 42
WIN, STRIDE, CTX = 60, 60, 300              # 60 s windows; 300 s trailing context

FEATURE_CANDIDATES = ['ABER-CKGL', 'ABER-CKP', 'ESTADO-DHSV', 'ESTADO-M1', 'ESTADO-M2',
                      'ESTADO-PXO', 'ESTADO-SDV-GL', 'ESTADO-SDV-P', 'ESTADO-W1',
                      'ESTADO-W2', 'ESTADO-XO', 'P-ANULAR', 'P-JUS-BS', 'P-JUS-CKGL',
                      'P-JUS-CKP', 'P-MON-CKGL', 'P-MON-CKP', 'P-MON-SDV-P', 'P-PDG',
                      'PT-P', 'P-TPT', 'QBS', 'QGL', 'T-JUS-CKP', 'T-MON-CKP',
                      'T-PDG', 'T-TPT']
ESTADO_VARS = [f for f in FEATURE_CANDIDATES if f.startswith("ESTADO-")]
T0 = time.perf_counter()


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def w60_stats(v):
    """6 stats over the 60 s window itself (identical to the prior run)."""
    half = len(v) // 2
    return [np.mean(v), np.std(v), np.min(v), np.max(v), np.max(v) - np.min(v),
            np.mean(v[half:]) - np.mean(v[:half])]


def ctx_stats(v):
    """3 trailing-context stats (300 s): std, range, slope (first-half vs second-half)."""
    half = len(v) // 2
    return [np.std(v), np.max(v) - np.min(v), np.mean(v[half:]) - np.mean(v[:half])]


def estado_ctx(v):
    """Binary-state trailing stats: fraction-on and transition count."""
    b = (v > 0.5).astype(np.int8)
    return [float(b.mean()), float(np.abs(np.diff(b)).sum())]


def build_windows():
    """Window every manifest instance; keep only windows with full CTX history."""
    man = json.load(open(RAW / "observations_manifest.json"))
    rows = []
    for m in man:
        df = pd.read_parquet(f"{OBS}/{m['file']}").sort_values("timestamp").reset_index(drop=True)
        df = df[df["class"].notna()].copy()
        df["class"] = df["class"].astype(int)
        for f in FEATURE_CANDIDATES:
            if f in df:
                df[f] = df[f].ffill().bfill()
        inst_feats = [f for f in FEATURE_CANDIDATES if f in df and df[f].notna().mean() > 0.90]
        n_rows = len(df)
        first_win = CTX // STRIDE              # windows need >=300 s in-instance history
        n_win = (n_rows - WIN) // STRIDE + 1
        t_start = pd.Timestamp(df["timestamp"].iloc[0])
        for i in range(first_win, n_win):
            s = i * STRIDE
            w = df.iloc[s:s + WIN]
            c = df.iloc[s + WIN - CTX:s + WIN]
            if any(w[f].isna().any() or c[f].isna().any() for f in inst_feats):
                continue
            rec = {"instance": m["instance_id"], "well_id": int(m["well_id"]),
                   "event_class": int(m["event_class"]),
                   "label": int((w["class"] != 0).mean() >= 0.5),
                   "win_start_offset_s": s,
                   "delay_s": int((pd.Timestamp(w["timestamp"].iloc[0]) - t_start).total_seconds())}
            vals = {f: w[f].values.astype("float64") for f in inst_feats}
            cvals = {f: c[f].values.astype("float64") for f in inst_feats}
            rec["inst_feats"] = inst_feats
            rec["f60"] = {f: w60_stats(v) for f, v in vals.items()}
            rec["ctx"] = {f: (estado_ctx(cvals[f]) if f in ESTADO_VARS else ctx_stats(v))
                          for f, v in cvals.items()}
            rec["is_estado"] = {f: (f in ESTADO_VARS) for f in inst_feats}
            rows.append(rec)
    return rows


def featurize(rows, mode):
    """mode: 'f60' | 'f60_300' | 'f60_300_est' -> (X, names). Union + 0-fill (prior convention)."""
    if mode == "f60":
        names = sorted({f"{f}_{s}" for r in rows for f in r["inst_feats"]
                        for s in ("mean", "std", "min", "max", "range", "slope")})
        vecs = []
        for r in rows:
            d = {f"{f}_{s}": v for f, st in r["f60"].items() for s, v in
                 zip(("mean", "std", "min", "max", "range", "slope"), st)}
            vecs.append([d.get(n, 0.0) for n in names])
    else:
        names = sorted({f"{f}_{s}" for r in rows for f in r["inst_feats"]
                        for s in ("mean", "std", "min", "max", "range", "slope")})
        cnames = set()
        for r in rows:
            for f in r["inst_feats"]:
                if f in ESTADO_VARS:
                    cnames |= {f"{f}_on_frac300", f"{f}_trans300"}
                else:
                    cnames |= {f"{f}_std300", f"{f}_rng300", f"{f}_slope300"}
        names = sorted(set(names) | cnames)
        vecs = []
        for r in rows:
            d = {f"{f}_{s}": v for f, st in r["f60"].items() for s, v in
                 zip(("mean", "std", "min", "max", "range", "slope"), st)}
            for f, st in r["ctx"].items():
                if f in ESTADO_VARS:
                    d[f"{f}_on_frac300"], d[f"{f}_trans300"] = st
                else:
                    d[f"{f}_std300"], d[f"{f}_rng300"], d[f"{f}_slope300"] = st
            vecs.append([d.get(n, 0.0) for n in names])
    return np.array(vecs, dtype="float64"), names


def evaluate(scores, threshold, mask_rows, te_rows):
    pred = (scores < threshold).astype(int)
    y = mask_rows["label"].values
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    far = float(fp / (fp + tn)) if (fp + tn) else float("nan")
    spec = float(tn / (tn + fp)) if (tn + fp) else float("nan")
    bal = float((tp / (tp + fn) + tn / (tn + fp)) / 2) if (tp + fn) and (tn + fp) else float("nan")
    res = {"precision": float(precision_score(y, pred, zero_division=0)),
           "recall": float(recall_score(y, pred, zero_division=0)),
           "f1": float(f1_score(y, pred, zero_division=0)),
           "false_alarm_rate": far, "specificity": spec, "balanced_accuracy": bal,
           "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
           "n_windows": int(len(y)), "n_anom_windows": int(y.sum())}
    # per-well / per-class / instance detection + delay
    det_mask = pred.astype(bool)
    sub = mask_rows.reset_index(drop=True)
    det = det_mask
    per_well, per_class = {}, {}
    for w in sorted(sub[sub.label == 1]["well_id"].unique()):
        m_ = (sub.label.values == 1) & (sub.well_id.values == w)
        per_well[str(int(w))] = {"n_anom_windows": int(m_.sum()), "detected": int((det & m_).sum()),
                                 "detection_rate": float((det & m_).sum() / m_.sum()) if m_.sum() else 0.0}
    for c in sorted(sub[sub.label == 1]["event_class"].unique()):
        m_ = (sub.label.values == 1) & (sub.event_class.values == c)
        per_class[str(int(c))] = {"n_anom_windows": int(m_.sum()), "detected": int((det & m_).sum())}
    det_i, tot_i, delays = 0, 0, []
    inst_det = {}
    for inst in sub[sub.label == 1]["instance"].unique():
        m_ = sub.instance.values == inst
        ya = m_ & (sub.label.values == 1)
        if not ya.any():
            continue
        tot_i += 1
        hit = det & ya
        if hit.any():
            det_i += 1
            first_off = int(sub.loc[np.argmax(hit), "win_start_offset_s"])
            delays.append(first_off)
            inst_det[inst] = {"detected": True, "first_detection_offset_s": first_off,
                              "delay_from_instance_start_s": int(sub.loc[np.argmax(hit), "delay_s"])}
        else:
            inst_det[inst] = {"detected": False}
    res.update({"instances_detected": det_i, "instances_total": tot_i,
                "per_well": per_well, "per_class": per_class,
                "instance_detail": inst_det,
                "mean_first_detection_offset_s": float(np.mean(delays)) if delays else None})
    return res


def run_candidate(mode, Xdict, splits, note=""):
    X, names = Xdict[mode]
    tr_n, va_n, va_a, te = splits["tr_n"], splits["va_n"], splits["va_a"], splits["te"]
    sc = StandardScaler().fit(X[tr_n])
    iso = IsolationForest(n_estimators=200, contamination="auto", random_state=SEED, n_jobs=-1)
    iso.fit(sc.transform(X[tr_n]))
    Xva_n_s = sc.transform(X[va_n])
    val_scores_n = iso.decision_function(Xva_n_s)
    thr = float(np.quantile(val_scores_n, 0.05))          # SAME rule as both historical runs
    val_far = float((val_scores_n < thr).mean())
    # val metrics (selection signal)
    va_all = np.concatenate([va_n, va_a])
    Xva_all_s = sc.transform(X[va_all])
    va_pred = (iso.decision_function(Xva_all_s) < thr).astype(int)
    va_y = DF.iloc[va_all]["label"].values
    va_f1 = float(f1_score(va_y, va_pred, zero_division=0))
    va_prec = float(precision_score(va_y, va_pred, zero_division=0))
    va_rec = float(recall_score(va_y, va_pred, zero_division=0))
    return {"mode": mode, "scaler": sc, "iso": iso, "threshold": thr,
            "val_far": val_far, "val_f1": va_f1, "val_precision": va_prec,
            "val_recall": va_rec, "feature_dim": len(names), "note": note}


# ---------------------------------------------------------------- main
def main():
    cache_f = CACHE / "windows_full.pkl"
    if cache_f.exists():
        rows = joblib.load(cache_f)
        print(f"loaded cached windows: {len(rows)}")
    else:
        rows = build_windows()
        joblib.dump(rows, cache_f)
        print(f"built + cached windows: {len(rows)}")
    global DF
    DF = pd.DataFrame([{k: r[k] for k in ("instance", "well_id", "event_class", "label",
                                          "win_start_offset_s", "delay_s")} for r in rows])
    print(f"windows={len(DF)} normal={int((DF.label == 0).sum())} anomaly={int((DF.label == 1).sum())}")

    man = json.load(open(RAW / "observations_manifest.json"))
    normal_insts = [m["instance_id"] for m in man if m["event_class"] == 0]
    anom_insts = [m["instance_id"] for m in man if m["event_class"] != 0]
    train_normal = normal_insts[:8]
    val_normal = normal_insts[8:10]
    holdout_normal = normal_insts[10:]
    # one val anomaly per class (first instance of each class in manifest order)
    val_anom = []
    for c in sorted({m["event_class"] for m in man if m["event_class"] != 0}):
        val_anom.append(next(m["instance_id"] for m in man if m["event_class"] == c))
    test_anom = [i for i in anom_insts if i not in val_anom]
    print(f"train_normal={train_normal}\nval_normal={val_normal} val_anom={val_anom}")
    print(f"holdout_normal={holdout_normal} test_anom={test_anom}")

    tr_n = DF.index[DF.instance.isin(train_normal) & (DF.label == 0)].values
    va_n = DF.index[DF.instance.isin(val_normal) & (DF.label == 0)].values
    va_a = DF.index[DF.instance.isin(val_anom) & (DF.label == 1)].values
    te = DF.index[DF.instance.isin(holdout_normal) | DF.instance.isin(test_anom)].values
    splits = {"tr_n": tr_n, "va_n": va_n, "va_a": va_a, "te": te}
    print(f"windows: train={len(tr_n)} val={len(va_n)}+{len(va_a)} test={len(te)} "
          f"(test anom windows={int(DF.iloc[te].label.sum())})")
    print(f"test wells: {sorted(DF.iloc[te].well_id.unique().tolist())}")

    Xdict = {}
    for mode in ("f60", "f60_300", "f60_300_est"):
        X, names = featurize(rows, mode)
        Xdict[mode] = (X, names)
        print(f"featurize {mode}: dim={len(names)}")

    # ---- candidate selection on VALIDATION ONLY ----
    t_sel = time.perf_counter()
    cands = [run_candidate(m, Xdict, splits) for m in ("f60", "f60_300", "f60_300_est")]
    for c in cands:
        print(f"  {c['mode']:12s} val_f1={c['val_f1']:.4f} val_R={c['val_recall']:.4f} "
              f"val_P={c['val_precision']:.4f} val_FAR={c['val_far']*100:.2f}% dim={c['feature_dim']}")
    sel = max(cands, key=lambda c: (c["val_f1"], c["val_recall"],
                                    -({"f60": 0, "f60_300": 1, "f60_300_est": 2}[c["mode"]])))
    print(f"SELECTED: {sel['mode']} (val_f1={sel['val_f1']:.4f})")
    sel_runtime = time.perf_counter() - t_sel

    # ---- baseline B': prior windowed model on the SAME window grid ----
    prior_iso = joblib.load(ROOT / "ml/models/dof3w_isoforest_windowed.pkl")
    prior_sc = joblib.load(ROOT / "ml/models/dof3w_isoforest_windowed_scaler.pkl")
    prior_meta = joblib.load(ROOT / "ml/models/dof3w_isoforest_windowed_meta.pkl")
    prior_thr = float(prior_meta["metrics"]["threshold"])
    prior_names = prior_meta["features"]        # reorder to the prior model's exact union
    Xp_full, allnames = Xdict["f60"]
    colmap = {n: j for j, n in enumerate(allnames)}
    Xp = Xp_full[:, [colmap[n] for n in prior_names]]
    t_te = time.perf_counter()
    B_prime = evaluate(prior_iso.decision_function(prior_sc.transform(Xp[te])), prior_thr,
                       DF.iloc[te].reset_index(drop=True), None)
    # ---- held-out test: selected candidate, evaluated ONCE ----
    Xs, _ = Xdict[sel["mode"]]
    C_test = evaluate(sel["iso"].decision_function(sel["scaler"].transform(Xs[te])),
                      sel["threshold"], DF.iloc[te].reset_index(drop=True), None)
    eval_runtime = time.perf_counter() - t_te

    # ---- reproducibility: deterministic re-run of the selected candidate ----
    re = run_candidate(sel["mode"], Xdict, splits)
    Xr, _ = Xdict[sel["mode"]]
    C_re = evaluate(re["iso"].decision_function(re["scaler"].transform(Xr[te])),
                    re["threshold"], DF.iloc[te].reset_index(drop=True), None)
    reproducible = (C_re["confusion_matrix"] == C_test["confusion_matrix"]
                    and abs(C_re["f1"] - C_test["f1"]) < 1e-12)

    total_rows = sum(1 for _ in rows)
    out = {
        "task": "anomaly_detection", "dataset": "petrobras_3w_subset",
        "mission": "M-01 real oilfield validation & controlled improvement",
        "algorithm": "IsolationForest(n_estimators=200, contamination='auto', random_state=42) — M-01 preserved",
        "selected_feature_set": sel["mode"],
        "feature_set_defs": {
            "f60": "per-sensor 60 s stats: mean,std,min,max,range,slope (prior windowed representation)",
            "f60_300": "f60 + per-sensor trailing 300 s std,range,slope (causal, in-instance)",
            "f60_300_est": "f60_300 with ESTADO-* 300 s stats replaced by fraction-on + transition count"},
        "splits": {"train_normal_instances": train_normal, "val_normal_instances": val_normal,
                   "val_anomaly_instances": val_anom, "test_normal_instances": holdout_normal,
                   "test_anomaly_instances": test_anom,
                   "n_windows": {"train": int(len(tr_n)), "val_normal": int(len(va_n)),
                                 "val_anomaly": int(len(va_a)), "test": int(len(te))}},
        "leakage_controls": ["instance-level split", "no window crosses splits",
                             "scaler+IF fit on normal train only",
                             "threshold = 5% quantile of val-normal scores (rule unchanged from prior runs)",
                             "selection on val only", "test evaluated once per model after selection",
                             "trailing context always within the same instance"],
        "candidates_val": [{k: c[k] for k in ("mode", "val_f1", "val_precision", "val_recall",
                                              "val_far", "feature_dim")} for c in cands],
        "selection_rule": "max val F1 (ties: higher val recall, then simpler feature set)",
        "baseline_Bprime_same_split": B_prime,
        "candidate_test": C_test,
        "reproducibility": {"re_run_identical": bool(reproducible), "seed": SEED},
        "runtime_s": {"window_build_cache": None, "selection_s": sel_runtime,
                      "test_eval_s": eval_runtime,
                      "total_s": time.perf_counter() - T0},
        "data_provenance": {"manifest": "ml/datasets/external/3w_raw/observations_manifest.json",
                            "sha256_verified": True, "n_instances": 24,
                            "wells": [1, 2, 10, 19], "license": "CC BY 4.0",
                            "restore_verification": "ml/datasets/external/3w_raw/restore_verification.json"},
        "production_protection": {"production_artifact": "ml/models/anomaly_detection_v1.pkl",
                                  "changed": False, "promotion": "NOT promoted; PM decision required"},
    }
    EXP.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(EXP / "m01_3w_refined_metrics.json", "w"), indent=1)
    # experimental artifacts (clearly separated; NOT in ml/models/)
    joblib.dump(sel["iso"], EXP / "m01_3w_refined_candidate.pkl")
    joblib.dump(sel["scaler"], EXP / "m01_3w_refined_candidate_scaler.pkl")
    joblib.dump({"model_type": "isolation_forest", "algorithm": out["algorithm"],
                 "selected_feature_set": sel["mode"],
                 "feature_dim": sel["feature_dim"],
                 "features": Xdict[sel["mode"]][1],
                 "threshold": sel["threshold"], "seed": SEED,
                 "splits": out["splits"], "val_metrics": {k: sel[k] for k in
                                                          ("val_f1", "val_precision", "val_recall", "val_far")},
                 "test_metrics": C_test, "data_origin": out["data_provenance"],
                 "promotion_status": "EXPERIMENTAL — NOT production"},
                EXP / "m01_3w_refined_candidate_meta.pkl")
    manifest = {p: sha256(EXP / p) for p in os.listdir(EXP)
                if os.path.isfile(EXP / p)}
    json.dump(manifest, open(EXP / "SHA256_MANIFEST.json", "w"), indent=1)
    print(json.dumps({k: C_test[k] for k in ("precision", "recall", "f1", "false_alarm_rate",
                                             "balanced_accuracy", "instances_detected",
                                             "instances_total")}, indent=1))
    print(f"B' (prior model, same split): R={B_prime['recall']:.4f} FAR={B_prime['false_alarm_rate']*100:.2f}% "
          f"P={B_prime['precision']:.4f} inst={B_prime['instances_detected']}/{B_prime['instances_total']}")
    print(f"reproducible re-run: {reproducible} | total runtime {out['runtime_s']['total_s']:.1f}s")


if __name__ == "__main__":
    main()
