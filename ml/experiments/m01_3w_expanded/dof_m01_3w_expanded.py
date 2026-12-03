#!/usr/bin/env python3 -I
"""DOF M-01 execution — expanded-training experiment.

GOAL: demonstrate measurable improvement of the existing M-01 IsolationForest
anomaly detector by training on MORE normal data from the same source, with
everything else held identical to the established protocol.

WHAT IS PRESERVED (unchanged from dof_m01_3w_refined.py):
  - Algorithm family: IsolationForest(n_estimators=200, contamination='auto',
    random_state=42, n_jobs=-1) — same as production M-01 and both prior 3W runs.
  - Feature representations: f60 / f60_300 / f60_300_est (imported from the
    original experiment module — literally the same featurize() code).
  - Threshold rule: 5% quantile of val-normal decision scores (unchanged).
  - Selection: max val F1 (ties -> higher val recall -> simpler set) on val only.
  - Val split (2 normal + 3 anomaly) and held-out TEST split (2 normal + 9 anomaly):
    IDENTICAL instance timestamps to the original experiment — UNTOUCHED.
  - Evaluation function (imported evaluate()) — literally the same code.

WHAT CHANGES (the single experimental variable):
  - Training normal pool: original 8 (wells 1,2) + 40 newly acquired normal
    instances (wells 1,2 from the official Petrobras 3W repo, CC BY 4.0; every
    already-used manifest timestamp excluded -> no instance overlap with val/test).
  - Train normal instances: 8 -> 48 (6x).

LEAKAGE CONTROLS:
  - Instance-level split; no window crosses splits; trailing 300 s context stays
    within the same instance.
  - The 40 new instances are NORMAL (class 0); none is a val/test instance.
  - Scaler + IF fit on expanded normal train only; threshold from val-normal only.
  - Test evaluated exactly once per candidate, after val-only selection.

Artifacts -> ml/experiments/m01_3w_expanded/  (production ml/models/ untouched)
Run: python -I dof_m01_3w_expanded.py
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "ml/datasets/external/3w_raw"
OBS = RAW / "observations"
OBS_EXP = RAW / "observations_expanded"
REFINED_DIR = ROOT / "ml/experiments" / "m01_3w_refined"
sys.path.insert(0, str(REFINED_DIR))
# import the PRESERVED pipeline functions (literally same code as the original)
from dof_m01_3w_refined import (  # noqa: E402
    w60_stats, ctx_stats, estado_ctx, featurize, evaluate, run_candidate, sha256,
    FEATURE_CANDIDATES, ESTADO_VARS, WIN, STRIDE, CTX, SEED,
)
import dof_m01_3w_refined as _orig  # noqa: E402  (run_candidate references module-global DF)

EXP = ROOT / "ml/experiments" / "m01_3w_expanded"
EXP.mkdir(parents=True, exist_ok=True)
CACHE = EXP / "windows_cache"
CACHE.mkdir(parents=True, exist_ok=True)
T0 = time.perf_counter()
# v2 correction: expand the val-normal pool (threshold calibration) with N new
# instances (env DOF_VAL_N, default 0 = v1). Train absorbs the rest. Test UNTOUCHED.
VAL_EXPAND_N = int(os.environ.get("DOF_VAL_N", "0"))


def window_instance(df, instance_id, well_id, event_class):
    """Window one instance into 60 s windows with >=300 s in-instance trailing context.
    Identical logic to the original build_windows() per-instance body."""
    # official raw parquets carry timestamp as the (unnamed) index -> promote to column
    if "timestamp" not in df.columns:
        df = df.reset_index()
        if "timestamp" not in df.columns:
            df = df.rename(columns={df.columns[0]: "timestamp"})
    df = df.sort_values("timestamp").reset_index(drop=True)
    df = df[df["class"].notna()].copy()
    df["class"] = df["class"].astype(int)
    for f in FEATURE_CANDIDATES:
        if f in df:
            df[f] = df[f].ffill().bfill()
    inst_feats = [f for f in FEATURE_CANDIDATES if f in df and df[f].notna().mean() > 0.90]
    n_rows = len(df)
    first_win = CTX // STRIDE
    n_win = (n_rows - WIN) // STRIDE + 1
    if n_win <= first_win:
        return []
    t_start = pd.Timestamp(df["timestamp"].iloc[0])
    rows = []
    for i in range(first_win, n_win):
        s = i * STRIDE
        w = df.iloc[s:s + WIN]
        c = df.iloc[s + WIN - CTX:s + WIN]
        if any(w[f].isna().any() or c[f].isna().any() for f in inst_feats):
            continue
        rec = {"instance": instance_id, "well_id": int(well_id),
               "event_class": int(event_class),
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


def build_windows_expanded():
    """Window the 24 manifest instances + the 40 expanded normal instances."""
    rows = []
    man = json.load(open(RAW / "observations_manifest.json"))
    for m in man:
        df = pd.read_parquet(f"{OBS}/{m['file']}")
        rows += window_instance(df, m["instance_id"], m["well_id"], m["event_class"])
    n_manifest_windows = len(rows)
    acq = json.load(open(RAW / "expanded_acquisition_record.json"))
    n_exp = 0
    for r in acq["records"]:
        if r.get("status") not in ("downloaded", "reused"):
            continue
        df = pd.read_parquet(f"{OBS_EXP}/{r['file']}")
        rows += window_instance(df, r["instance_id"], r["well"], 0)  # class 0 normal
        n_exp += 1
    print(f"windowed: {n_manifest_windows} manifest windows + {n_exp} expanded normal "
          f"instances -> {len(rows)} total windows")
    return rows


def main():
    cache_f = CACHE / "windows_expanded.pkl"
    if cache_f.exists():
        rows = joblib.load(cache_f)
        print(f"loaded cached windows: {len(rows)}")
    else:
        rows = build_windows_expanded()
        joblib.dump(rows, cache_f)
        print(f"built + cached windows: {len(rows)}")

    global DF
    DF = pd.DataFrame([{k: r[k] for k in ("instance", "well_id", "event_class", "label",
                                          "win_start_offset_s", "delay_s")} for r in rows])
    _orig.DF = DF  # the imported run_candidate() reads module-global DF from the original module
    print(f"windows={len(DF)} normal={int((DF.label == 0).sum())} anomaly={int((DF.label == 1).sum())}")

    man = json.load(open(RAW / "observations_manifest.json"))
    normal_insts = [m["instance_id"] for m in man if m["event_class"] == 0]
    anom_insts = [m["instance_id"] for m in man if m["event_class"] != 0]
    # ORIGINAL splits — UNTOUCHED
    train_normal_orig = normal_insts[:8]
    val_normal = normal_insts[8:10]
    holdout_normal = normal_insts[10:]
    val_anom = []
    for c in sorted({m["event_class"] for m in man if m["event_class"] != 0}):
        val_anom.append(next(m["instance_id"] for m in man if m["event_class"] == c))
    test_anom = [i for i in anom_insts if i not in val_anom]
    # EXPANDED training pool: original 8 + 40 newly acquired normal instances
    acq = json.load(open(RAW / "expanded_acquisition_record.json"))
    expanded_normal = [r["instance_id"] for r in acq["records"]
                       if r.get("status") in ("downloaded", "reused")]
    val_extra = expanded_normal[:VAL_EXPAND_N]
    train_extra = expanded_normal[VAL_EXPAND_N:]
    train_normal_expanded = train_normal_orig + train_extra
    val_normal_used = list(val_normal) + val_extra
    print(f"train_normal: {len(train_normal_orig)} (orig) -> {len(train_normal_expanded)} (expanded train, +{len(train_extra)} new)")
    print(f"val_normal: {len(val_normal)} (orig) -> {len(val_normal_used)} (val pool, +{len(val_extra)} new for threshold)")
    print(f"holdout_normal={holdout_normal} (UNTOUCHED)  val_anom={val_anom} (UNTOUCHED)  test_anom={len(test_anom)} (UNTOUCHED)")
    # verify NO overlap between expanded instances and val/test
    overlap = set(expanded_normal) & (set(val_normal) | set(holdout_normal) | set(val_anom) | set(test_anom))
    assert not overlap, f"LEAKAGE: expanded instances overlap val/test: {overlap}"
    print(f"leakage check: expanded ∩ val/test = {overlap} (empty OK)")

    tr_n = DF.index[DF.instance.isin(train_normal_expanded) & (DF.label == 0)].values
    va_n = DF.index[DF.instance.isin(val_normal_used) & (DF.label == 0)].values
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

    # ---- baseline B': prior windowed model on the SAME test grid (same-split) ----
    prior_iso = joblib.load(ROOT / "ml/models/dof3w_isoforest_windowed.pkl")
    prior_sc = joblib.load(ROOT / "ml/models/dof3w_isoforest_windowed_scaler.pkl")
    prior_meta = joblib.load(ROOT / "ml/models/dof3w_isoforest_windowed_meta.pkl")
    prior_thr = float(prior_meta["metrics"]["threshold"])
    prior_names = prior_meta["features"]
    Xp_full, allnames = Xdict["f60"]
    colmap = {n: j for j, n in enumerate(allnames)}
    missing = [n for n in prior_names if n not in colmap]
    assert not missing, f"prior feature names missing from f60 union: {missing[:5]}"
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

    # ---- load the ORIGINAL experiment metrics for direct comparison (same test) ----
    orig = json.load(open(REFINED_DIR / "m01_3w_refined_metrics.json"))
    orig_cand = orig["candidate_test"]
    orig_bp = orig["baseline_Bprime_same_split"]

    suffix = "" if VAL_EXPAND_N == 0 else f"_v2val{VAL_EXPAND_N}"
    variant = "v1_expanded_train" if VAL_EXPAND_N == 0 else f"v2_expanded_train_val{VAL_EXPAND_N}"

    out = {
        "task": "anomaly_detection", "dataset": "petrobras_3w_subset_expanded_train",
        "mission": "M-01 execution-first model improvement (expanded normal training pool)",
        "algorithm": "IsolationForest(n_estimators=200, contamination='auto', random_state=42) — M-01 family PRESERVED",
        "experimental_variant": variant,
        "experimental_variable": (f"training normal pool 8 -> {len(train_normal_expanded)}; "
                                  f"val-normal pool {len(val_normal)} -> {len(val_normal_used)} for threshold calibration; "
                                  f"test UNTOUCHED"),
        "selected_feature_set": sel["mode"],
        "splits": {"train_normal_instances": train_normal_expanded,
                   "train_normal_count": len(train_normal_expanded),
                   "train_normal_orig_count": len(train_normal_orig),
                   "train_normal_expanded_added": train_extra,
                   "val_normal_instances": val_normal_used,
                   "val_normal_orig": val_normal, "val_normal_extra": val_extra,
                   "val_anomaly_instances": val_anom,
                   "test_normal_instances": holdout_normal, "test_anomaly_instances": test_anom,
                   "n_windows": {"train": int(len(tr_n)), "val_normal": int(len(va_n)),
                                 "val_anomaly": int(len(va_a)), "test": int(len(te))}},
        "leakage_controls": ["instance-level split", "no window crosses splits",
                             "scaler+IF fit on expanded normal train only",
                             "threshold = 5% quantile of val-normal scores (rule unchanged)",
                             "selection on val only", "test evaluated once after selection",
                             "trailing context within same instance",
                             "expanded train instances verified disjoint from val/test"],
        "candidates_val": [{k: c[k] for k in ("mode", "val_f1", "val_precision", "val_recall",
                                              "val_far", "feature_dim")} for c in cands],
        "selection_rule": "max val F1 (ties: higher val recall, then simpler feature set)",
        "baseline_Bprime_same_split": B_prime,
        "candidate_test_expanded": C_test,
        "comparison_original_experiment_same_test": {
            "original_candidate_f60_300": {k: orig_cand[k] for k in
                                           ("precision", "recall", "f1", "false_alarm_rate",
                                            "instances_detected", "instances_total")},
            "original_Bprime": {k: orig_bp[k] for k in
                                ("precision", "recall", "f1", "false_alarm_rate",
                                 "instances_detected", "instances_total")}},
        "reproducibility": {"re_run_identical": bool(reproducible), "seed": SEED},
        "runtime_s": {"selection_s": sel_runtime, "test_eval_s": eval_runtime,
                      "total_s": time.perf_counter() - T0},
        "data_provenance": {
            "manifest": "ml/datasets/external/3w_raw/observations_manifest.json (24 instances)",
            "expanded_source": "official Petrobras 3W repo (raw.githubusercontent.com/petrobras/3W/main/dataset/0)",
            "expanded_record": "ml/datasets/external/3w_raw/expanded_acquisition_record.json",
            "license": "CC BY 4.0", "n_manifest_instances": 24, "n_expanded_normal": len(expanded_normal),
            "wells_train": sorted(set(DF.iloc[tr_n].well_id.unique().tolist())),
            "wells_test": sorted(DF.iloc[te].well_id.unique().tolist())},
        "production_protection": {"production_artifact": "ml/models/anomaly_detection_v1.pkl",
                                  "changed": False, "promotion": "NOT promoted; PM decision required"},
    }
    json.dump(out, open(EXP / f"m01_3w_expanded{suffix}_metrics.json", "w"), indent=1)
    # experimental artifacts (clearly separated; NOT in ml/models/)
    joblib.dump(sel["iso"], EXP / f"m01_3w_expanded{suffix}_candidate.pkl")
    joblib.dump(sel["scaler"], EXP / f"m01_3w_expanded{suffix}_candidate_scaler.pkl")
    joblib.dump({"model_type": "isolation_forest", "algorithm": out["algorithm"],
                 "selected_feature_set": sel["mode"], "feature_dim": sel["feature_dim"],
                 "features": Xdict[sel["mode"]][1], "threshold": sel["threshold"], "seed": SEED,
                 "splits": out["splits"],
                 "val_metrics": {k: sel[k] for k in ("val_f1", "val_precision", "val_recall", "val_far")},
                 "test_metrics": C_test, "data_origin": out["data_provenance"],
                 "promotion_status": "EXPERIMENTAL — NOT production"},
                EXP / f"m01_3w_expanded{suffix}_candidate_meta.pkl")
    manifest = {p: sha256(EXP / p) for p in os.listdir(EXP) if os.path.isfile(EXP / p)}
    json.dump(manifest, open(EXP / "SHA256_MANIFEST.json", "w"), indent=1)

    print("\n=== RESULTS (held-out test, single evaluation) ===")
    print(f"selected: {sel['mode']}  train_normal={len(train_normal_expanded)} (orig 8 + {len(expanded_normal)} new)")
    print(f"EXPANDED candidate: R={C_test['recall']:.4f} FAR={C_test['false_alarm_rate']*100:.2f}% "
          f"P={C_test['precision']:.4f} F1={C_test['f1']:.4f} inst={C_test['instances_detected']}/{C_test['instances_total']}")
    print(f"B' (prior windowed, same test): R={B_prime['recall']:.4f} FAR={B_prime['false_alarm_rate']*100:.2f}% "
          f"inst={B_prime['instances_detected']}/{B_prime['instances_total']}")
    print(f"ORIG candidate f60_300 (8 normal, same test): R={orig_cand['recall']:.4f} FAR={orig_cand['false_alarm_rate']*100:.2f}% "
          f"inst={orig_cand['instances_detected']}/{orig_cand['instances_total']}")
    print(f"ORIG B' (8 normal, same test): R={orig_bp['recall']:.4f} FAR={orig_bp['false_alarm_rate']*100:.2f}%")
    print(f"reproducible re-run: {reproducible} | total runtime {out['runtime_s']['total_s']:.1f}s")


if __name__ == "__main__":
    main()
