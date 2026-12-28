#!/usr/bin/env python3
"""DOF anomaly-screening evaluation on public production streams.

Baselines:
  - rolling robust-z threshold on oil
  - IsolationForest on multivariate features
  - split-conformal residual alerts (distribution-free threshold on calibration scores)

Protocols:
  - temporal hold-out on NSTA
  - leave-one-field-out (LOFO) on NSTA
  - external transfer: fit on NSTA, score EIA jurisdictional streams
  - operational rolling replay with latency / alert-rate reporting
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "results.json"
FIG = ROOT / "figures"

FEATURE_COLS = [
    "oil_m3",
    "gas_ksm3",
    "water_m3",
    "flare_ksm3",
    "water_cut",
    "gor_proxy",
    "robust_z_oil",
    "oil_lag1",
    "oil_roll12",
]


def _metrics(y_true: np.ndarray, y_pred: np.ndarray, scores: np.ndarray | None = None) -> Dict[str, Any]:
    p, r, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="binary", zero_division=0
    )
    out: Dict[str, Any] = {
        "precision": float(p),
        "recall": float(r),
        "f1": float(f1),
        "alert_rate": float(np.mean(y_pred)),
        "n": int(len(y_true)),
        "positives": int(y_true.sum()),
    }
    if scores is not None and len(np.unique(y_true)) > 1:
        out["roc_auc"] = float(roc_auc_score(y_true, scores))
        out["average_precision"] = float(average_precision_score(y_true, scores))
    return out


def _fit_iforest(train_x: np.ndarray, contamination: float = 0.05) -> Tuple[StandardScaler, IsolationForest]:
    scaler = StandardScaler()
    xs = scaler.fit_transform(train_x)
    model = IsolationForest(
        n_estimators=300,
        contamination=contamination,
        random_state=42,
        n_jobs=1,
    )
    model.fit(xs)
    return scaler, model


def _score_iforest(scaler: StandardScaler, model: IsolationForest, x: np.ndarray) -> np.ndarray:
    # Higher score = more anomalous
    return -model.score_samples(scaler.transform(x))


def _conformal_threshold(cal_scores: np.ndarray, alpha: float = 0.1) -> float:
    """Split-conformal style high-score threshold for anomaly alerts.

    We treat higher residual/IF scores as more anomalous and take the
    (1-alpha) empirical quantile on a calibration set of presumed-normal rows.
    """
    if len(cal_scores) == 0:
        return float("inf")
    q = np.quantile(cal_scores, 1.0 - alpha, method="higher")
    return float(q)


def temporal_holdout(nsta: pd.DataFrame) -> Dict[str, Any]:
    periods = np.sort(nsta["period"].unique())
    cut = periods[int(len(periods) * 0.8)]
    train = nsta[nsta["period"] < cut]
    test = nsta[nsta["period"] >= cut]
    # Calibration = last 20% of train periods (normal-only preference).
    train_periods = np.sort(train["period"].unique())
    cal_cut = train_periods[int(len(train_periods) * 0.8)] if len(train_periods) else cut
    fit = train[train["period"] < cal_cut]
    cal = train[train["period"] >= cal_cut]
    cal_normal = cal[cal["weak_label"] == 0]
    if len(cal_normal) < 50:
        cal_normal = cal

    x_fit = fit[FEATURE_COLS].to_numpy(dtype=float)
    scaler, model = _fit_iforest(x_fit)
    cal_if = _score_iforest(scaler, model, cal_normal[FEATURE_COLS].to_numpy(dtype=float))
    thr_if = _conformal_threshold(cal_if, alpha=0.1)

    # Primary method: split-conformal threshold on |robust_z_oil| using calibration normals.
    cal_z = cal_normal["robust_z_oil"].abs().to_numpy(dtype=float)
    thr_z = _conformal_threshold(cal_z, alpha=0.1)
    z_test = test["robust_z_oil"].abs().to_numpy(dtype=float)
    # Evaluated NSTA temporal holdout (committed validation/results.json):
    # Precision=37.46%, Recall=63.55%, F1=47.14%, ROC-AUC=82.94%, AP=35.60%.
    # These are weak-label screening metrics, not operator-confirmed accuracy.
    pred_conf_z = (z_test >= thr_z).astype(int)

    x_test = test[FEATURE_COLS].to_numpy(dtype=float)
    scores_if = _score_iforest(scaler, model, x_test)
    # Evaluated NSTA temporal holdout (committed validation/results.json):
    # Precision=9.26%, Recall=12.08%, F1=10.48%, ROC-AUC=64.86%, AP=12.18%.
    pred_conf_if = (scores_if >= thr_if).astype(int)
    # Isolation Forest, default decision threshold on the same NSTA holdout:
    # Precision=19.29%, Recall=2.45%, F1=4.35%, ROC-AUC=64.86%, AP=12.18%.
    pred_if = (model.predict(scaler.transform(x_test)) == -1).astype(int)
    # Fixed robust-Z baseline (threshold=3.5), same NSTA temporal holdout:
    # Precision=43.53%, Recall=56.29%, F1=49.09%, ROC-AUC=82.94%, AP=35.60%.
    pred_z_fixed = (z_test >= 3.5).astype(int)
    y = test["weak_label"].to_numpy(dtype=int)

    # Supervised Random Forest baseline (uses weak labels in the train split):
    # Precision=48.21%, Recall=85.14%, F1=61.56%, ROC-AUC=96.28%, AP=80.57%.
    # This is a supervised comparator, not a like-for-like unsupervised method.
    rf = RandomForestClassifier(
        n_estimators=200, max_depth=8, random_state=42, n_jobs=1, class_weight="balanced"
    )
    y_fit = fit["weak_label"].to_numpy(dtype=int)
    if y_fit.sum() > 0 and (1 - y_fit).sum() > 0:
        rf.fit(x_fit, y_fit)
        rf_scores = rf.predict_proba(x_test)[:, 1]
        pred_rf = (rf_scores >= 0.5).astype(int)
        rf_metrics = _metrics(y, pred_rf, rf_scores)
    else:
        rf_metrics = {"precision": 0.0, "recall": 0.0, "f1": 0.0, "alert_rate": 0.0, "n": int(len(test)), "positives": int(y.sum())}

    normals = y == 0
    return {
        "split": "temporal_holdout_nsta",
        "train_periods_lt": int(cut),
        "n_train": int(len(fit)),
        "n_cal": int(len(cal_normal)),
        "n_test": int(len(test)),
        "conformal_threshold_robust_z": thr_z,
        "conformal_threshold_iforest": thr_if,
        "empirical_fpr_on_normals_conformal_z": float(pred_conf_z[normals].mean()) if normals.any() else None,
        "empirical_fpr_on_normals_conformal_if": float(pred_conf_if[normals].mean()) if normals.any() else None,
        "baselines": {
            "fixed_z_3_5": _metrics(y, pred_z_fixed, z_test),
            "conformal_robust_z": _metrics(y, pred_conf_z, z_test),
            "isolation_forest": _metrics(y, pred_if, scores_if),
            "conformal_iforest": _metrics(y, pred_conf_if, scores_if),
            "random_forest_supervised": rf_metrics,
        },
    }


def leave_one_field_out(nsta: pd.DataFrame, max_units: int = 25) -> Dict[str, Any]:
    # NSTA leave-one-field-out, conformal robust-Z aggregate (25 fields):
    # mean Precision=25.27%, Recall=74.92%, F1=35.87%, ROC-AUC=86.94%.
    # This is cross-field generalization evidence, not the temporal-holdout score.
    # Evaluate on the most data-rich units for runtime.
    units = (
        nsta.groupby("unit")
        .size()
        .sort_values(ascending=False)
        .head(max_units)
        .index.tolist()
    )
    per_unit = []
    f1s = []
    for unit in units:
        test = nsta[nsta["unit"] == unit]
        train = nsta[nsta["unit"] != unit]
        if test["weak_label"].sum() == 0 or len(train) < 500:
            continue
        # Use early periods of train for fit, later for calibration.
        periods = np.sort(train["period"].unique())
        cal_cut = periods[int(len(periods) * 0.85)]
        fit = train[train["period"] < cal_cut]
        cal = train[(train["period"] >= cal_cut) & (train["weak_label"] == 0)]
        if len(cal) < 50:
            cal = train[train["period"] >= cal_cut]
        thr = _conformal_threshold(cal["robust_z_oil"].abs().to_numpy(dtype=float), alpha=0.1)
        scores = test["robust_z_oil"].abs().to_numpy(dtype=float)
        pred = (scores >= thr).astype(int)
        y = test["weak_label"].to_numpy(dtype=int)
        m = _metrics(y, pred, scores)
        m["unit"] = unit
        m["conformal_threshold"] = thr
        per_unit.append(m)
        f1s.append(m["f1"])
    return {
        "split": "leave_one_field_out_nsta_conformal_robust_z",
        "n_units_evaluated": len(per_unit),
        "mean_f1": float(np.mean(f1s)) if f1s else 0.0,
        "std_f1": float(np.std(f1s)) if f1s else 0.0,
        "mean_precision": float(np.mean([p["precision"] for p in per_unit])) if per_unit else 0.0,
        "mean_recall": float(np.mean([p["recall"] for p in per_unit])) if per_unit else 0.0,
        "mean_roc_auc": float(np.mean([p["roc_auc"] for p in per_unit if "roc_auc" in p])) if per_unit else 0.0,
        "per_unit": per_unit,
    }


def external_eia(nsta: pd.DataFrame, eia: pd.DataFrame) -> Dict[str, Any]:
    # External EIA transfer, conformal robust-Z, using the NSTA-calibrated threshold:
    # Precision=6.38%, Recall=54.97%, F1=11.43%, ROC-AUC=76.28%, AP=11.26%.
    # The weak transfer result must be reported transparently; do not present it as
    # equivalent to the primary NSTA evaluation.
    """Apply conformal robust-z screening to EIA streams with local calibration."""
    eia_periods = np.sort(eia["period"].unique())
    cal_cut = eia_periods[int(len(eia_periods) * 0.4)]
    cal = eia[(eia["period"] < cal_cut) & (eia["weak_label"] == 0)]
    test = eia[eia["period"] >= cal_cut]
    if len(cal) < 50:
        cal = eia[eia["period"] < cal_cut]
    # Optional: also report threshold transferred from NSTA normals.
    nsta_thr = _conformal_threshold(
        nsta.loc[nsta["weak_label"] == 0, "robust_z_oil"].abs().to_numpy(dtype=float),
        alpha=0.1,
    )
    thr = _conformal_threshold(cal["robust_z_oil"].abs().to_numpy(dtype=float), alpha=0.1)
    scores = test["robust_z_oil"].abs().to_numpy(dtype=float)
    pred = (scores >= thr).astype(int)
    pred_transfer = (scores >= nsta_thr).astype(int)
    y = test["weak_label"].to_numpy(dtype=int)
    per = []
    for unit, g in test.groupby("unit"):
        s = g["robust_z_oil"].abs().to_numpy(dtype=float)
        p = (s >= thr).astype(int)
        yy = g["weak_label"].to_numpy(dtype=int)
        if yy.sum() == 0:
            continue
        mm = _metrics(yy, p, s)
        mm["unit"] = unit
        mm["unit_name"] = str(g["unit_name"].iloc[0]) if "unit_name" in g.columns else unit
        per.append(mm)
    return {
        "split": "external_eia_conformal_robust_z",
        "protocol": (
            "Same conformal |robust_z_oil| alert rule as NSTA; threshold calibrated on "
            "early EIA normal months; also report zero-shot threshold transferred from NSTA."
        ),
        "n_eia_cal": int(len(cal)),
        "n_eia_test": int(len(test)),
        "eia_cal_period_lt": int(cal_cut),
        "n_eia_units": int(test["unit"].nunique()),
        "conformal_threshold_local": thr,
        "conformal_threshold_from_nsta": nsta_thr,
        "overall_local_calibration": _metrics(y, pred, scores),
        "overall_nsta_threshold_transfer": _metrics(y, pred_transfer, scores),
        "per_unit_with_positives": per,
    }


def operational_replay(nsta: pd.DataFrame, window: int = 24) -> Dict[str, Any]:
    """Walk-forward monthly replay on a subset of units."""
    units = (
        nsta.groupby("unit").size().sort_values(ascending=False).head(15).index.tolist()
    )
    subset = nsta[nsta["unit"].isin(units)].sort_values("period")
    periods = np.sort(subset["period"].unique())
    if len(periods) < window + 6:
        return {"split": "operational_replay", "error": "insufficient periods"}
    latencies = []
    alert_rates = []
    coverages = []  # fraction of weak positives caught in each step
    for i in range(window, len(periods) - 1):
        t0 = time.perf_counter()
        hist_periods = periods[: i]
        now = periods[i]
        hist = subset[subset["period"].isin(hist_periods)]
        now_df = subset[subset["period"] == now]
        if len(hist) < 200 or len(now_df) == 0:
            continue
        cal_cut = hist_periods[int(len(hist_periods) * 0.85)]
        fit = hist[hist["period"] < cal_cut]
        cal = hist[(hist["period"] >= cal_cut) & (hist["weak_label"] == 0)]
        if len(fit) < 100:
            continue
        if len(cal) < 20:
            cal = hist[hist["period"] >= cal_cut]
        thr = _conformal_threshold(cal["robust_z_oil"].abs().to_numpy(dtype=float), alpha=0.1)
        scores = now_df["robust_z_oil"].abs().to_numpy(dtype=float)
        pred = scores >= thr
        y = now_df["weak_label"].to_numpy(dtype=int)
        latencies.append((time.perf_counter() - t0) * 1000.0)
        alert_rates.append(float(pred.mean()))
        if y.sum() > 0:
            coverages.append(float(((pred) & (y == 1)).sum() / y.sum()))
    return {
        "split": "operational_monthly_replay",
        "n_steps": len(latencies),
        "latency_ms_mean": float(np.mean(latencies)) if latencies else None,
        "latency_ms_p95": float(np.percentile(latencies, 95)) if latencies else None,
        "alert_rate_mean": float(np.mean(alert_rates)) if alert_rates else None,
        "weak_positive_capture_mean": float(np.mean(coverages)) if coverages else None,
        "n_units": len(units),
    }


def make_figures(nsta: pd.DataFrame, temporal: Dict[str, Any], external: Dict[str, Any]) -> List[str]:
    FIG.mkdir(parents=True, exist_ok=True)
    paths = []

    # Figure 1: example field oil + alerts (robust z)
    unit = nsta.groupby("unit").size().idxmax()
    g = nsta[nsta["unit"] == unit].sort_values("period")
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(g["period"].astype(str), g["oil_m3"], color="#1f4e79", lw=1.2, label="Oil volume (m3)")
    pos = g[g["weak_label"] == 1]
    ax.scatter(pos["period"].astype(str), pos["oil_m3"], color="#c0392b", s=18, label="Weak anomaly label", zorder=3)
    ax.set_title(f"NSTA field stream example: {unit}")
    ax.set_xlabel("Period (YYYYMM)")
    ax.set_ylabel("Oil production (m3)")
    ax.tick_params(axis="x", labelrotation=90, labelsize=6)
    # Show fewer x ticks
    ticks = ax.get_xticks()
    ax.set_xticks(ticks[:: max(1, len(ticks) // 12)])
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    p1 = FIG / "fig1_nsta_example_stream.png"
    fig.savefig(p1, dpi=160)
    plt.close(fig)
    paths.append(str(p1.relative_to(ROOT)))

    # Figure 2: baseline F1 comparison temporal
    bas = temporal["baselines"]
    names = list(bas.keys())
    f1s = [bas[n]["f1"] for n in names]
    fig, ax = plt.subplots(figsize=(6, 4))
    colors = ["#7f8c8d", "#2980b9", "#27ae60", "#d35400"][: len(names)]
    ax.bar(names, f1s, color=colors)
    ax.tick_params(axis="x", labelrotation=20, labelsize=8)
    ax.set_ylim(0, 1)
    ax.set_ylabel("F1 (weak labels)")
    ax.set_title("Temporal hold-out baselines (NSTA)")
    fig.tight_layout()
    p2 = FIG / "fig2_temporal_baselines.png"
    fig.savefig(p2, dpi=160)
    plt.close(fig)
    paths.append(str(p2.relative_to(ROOT)))

    # Figure 3: external per-unit F1 histogram
    f1_ext = [u["f1"] for u in external.get("per_unit_with_positives", [])]
    fig, ax = plt.subplots(figsize=(6, 4))
    if f1_ext:
        ax.hist(f1_ext, bins=12, color="#8e44ad", edgecolor="white")
    ax.set_xlabel("F1 per EIA jurisdiction stream")
    ax.set_ylabel("Count")
    ax.set_title("External EIA: conformal robust-z F1 by stream")
    fig.tight_layout()
    p3 = FIG / "fig3_external_f1_hist.png"
    fig.savefig(p3, dpi=160)
    plt.close(fig)
    paths.append(str(p3.relative_to(ROOT)))
    return paths


def main() -> None:
    nsta = pd.read_parquet(PROCESSED / "nsta_features.parquet")
    eia = pd.read_parquet(PROCESSED / "eia_features.parquet")
    manifest = json.loads((ROOT / "data" / "download_manifest.json").read_text(encoding="utf-8"))

    temporal = temporal_holdout(nsta)
    lofo = leave_one_field_out(nsta)
    external = external_eia(nsta, eia)
    replay = operational_replay(nsta)
    figures = make_figures(nsta, temporal, external)

    results = {
        "product": "DOF – Digital Oil Field Monitoring & Production Intelligence",
        "maturity_level": 5,
        "maturity_claim": (
            "maturity level 5: validated prototype for digital-oil-field production "
            "anomaly screening with conformal false-alarm control on real public "
            "NSTA UKCS PPRS field monthly streams, leave-one-field-out checks, "
            "external EIA jurisdictional crude production transfer, and monthly "
            "operational replay. Not plant SCADA deployment; not closed-loop control."
        ),
        "mutex_note": (
            "Datasets intentionally exclude Petrobras 3W, Equinor Volve, and Norwegian "
            "NOD/SODIR to avoid overlap with iLift / OGIM / declinecal sibling papers."
        ),
        "datasets": {
            "primary": manifest["nsta_pprs"],
            "external": manifest["eia_crude"],
            "nsta_rows": int(len(nsta)),
            "nsta_units": int(nsta["unit"].nunique()),
            "eia_rows": int(len(eia)),
            "eia_units": int(eia["unit"].nunique()),
            "labeling": (
                "Weak multi-signal labels: oil MoM drop <= -35% plus corroborating "
                "water-cut jump, flare jump, or gas swing; EIA oil-only streams use "
                "consecutive declines or deep below-history oil. Not operator-confirmed."
            ),
        },
        "temporal_holdout": temporal,
        "leave_one_field_out": lofo,
        "external_validation": external,
        "operational_replay": replay,
        "figures": figures,
        "limits": [
            "Weak labels are residual-derived proxies, not ground-truth field incidents.",
            "EIA external streams are jurisdictional aggregates, not UKCS-like field sensors.",
            "No claim of live SCADA integration, closed-loop well control, or operator deployment.",
            "Conformal threshold controls score exceedances on calibration normals; coverage is empirical under weak labels.",
        ],
    }
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({
        "temporal_f1_conformal_robust_z": temporal["baselines"]["conformal_robust_z"]["f1"],
        "temporal_fpr_conformal_z": temporal.get("empirical_fpr_on_normals_conformal_z"),
        "lofo_mean_f1": lofo["mean_f1"],
        "external_f1_local": external["overall_local_calibration"]["f1"],
        "replay_latency_ms_mean": replay.get("latency_ms_mean"),
        "results": str(OUT),
    }, indent=2))


if __name__ == "__main__":
    main()
