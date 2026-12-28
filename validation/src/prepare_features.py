#!/usr/bin/env python3
"""Build multi-stream production feature tables for anomaly screening."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import xlrd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

NSTA_CSV = RAW / "nsta_ukcs_pprs_field_production.csv"
EIA_XLS = RAW / "eia_pet_crd_crpdn_adc_mbbl_m.xls"

# Model features omit oil_mom/gas_mom (used only for weak labels) to reduce rule leakage.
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


def _safe_div(a: pd.Series, b: pd.Series) -> pd.Series:
    out = a / b.replace(0, np.nan)
    return out.replace([np.inf, -np.inf], np.nan)


def load_nsta(min_months: int = 60) -> pd.DataFrame:
    usecols = [
        "Field name",
        "Field region",
        "Reporting unit name",
        "Reporting unit type description",
        "Reporting period in yyyymm format",
        "Oil production - volume (m3)",
        "Associated gas production - volume (ksm3)",
        "Dry gas production - volume (ksm3)",
        "Produced water - volume (m3)",
        "Gas flared - volume (ksm3)",
    ]
    df = pd.read_csv(NSTA_CSV, usecols=usecols)
    # Prefer oil-exporting / onshore oil / tanker loaders with measurable oil.
    oil_types = {
        "Oil Field Exporting to Pipeline",
        "Onshore Oil Field",
        "Offshore Tanker Loader",
    }
    df = df[df["Reporting unit type description"].isin(oil_types)].copy()
    df["period"] = df["Reporting period in yyyymm format"].astype(int)
    df["unit"] = df["Reporting unit name"].astype(str)
    df["region"] = df["Field region"].astype(str)
    df["oil_m3"] = pd.to_numeric(df["Oil production - volume (m3)"], errors="coerce").fillna(0.0)
    assoc = pd.to_numeric(df["Associated gas production - volume (ksm3)"], errors="coerce").fillna(0.0)
    dry = pd.to_numeric(df["Dry gas production - volume (ksm3)"], errors="coerce").fillna(0.0)
    df["gas_ksm3"] = assoc + dry
    df["water_m3"] = pd.to_numeric(df["Produced water - volume (m3)"], errors="coerce").fillna(0.0)
    df["flare_ksm3"] = pd.to_numeric(df["Gas flared - volume (ksm3)"], errors="coerce").fillna(0.0)

    # Aggregate duplicate unit-period rows (rare) by sum.
    agg = (
        df.groupby(["unit", "region", "period"], as_index=False)[
            ["oil_m3", "gas_ksm3", "water_m3", "flare_ksm3"]
        ]
        .sum()
    )
    counts = agg.groupby("unit").size()
    keep = counts[counts >= min_months].index
    agg = agg[agg["unit"].isin(keep)].copy()
    agg = agg.sort_values(["unit", "period"]).reset_index(drop=True)

    frames = []
    for unit, g in agg.groupby("unit", sort=False):
        g = g.copy()
        g["oil_mom"] = g["oil_m3"].pct_change().replace([np.inf, -np.inf], np.nan).fillna(0.0)
        g["gas_mom"] = g["gas_ksm3"].pct_change().replace([np.inf, -np.inf], np.nan).fillna(0.0)
        g["water_cut"] = _safe_div(g["water_m3"], g["oil_m3"] + g["water_m3"]).fillna(0.0)
        g["gor_proxy"] = _safe_div(g["gas_ksm3"], g["oil_m3"].clip(lower=1.0)).fillna(0.0)
        g["oil_lag1"] = g["oil_m3"].shift(1).fillna(g["oil_m3"])
        g["oil_roll12"] = g["oil_m3"].rolling(12, min_periods=3).mean().fillna(g["oil_m3"])
        # Rolling robust baseline residual on oil (log1p).
        log_oil = np.log1p(g["oil_m3"])
        med = log_oil.rolling(12, min_periods=6).median()
        mad = (log_oil - med).abs().rolling(12, min_periods=6).median().clip(lower=1e-6)
        g["robust_z_oil"] = ((log_oil - med) / (1.4826 * mad)).fillna(0.0)
        frames.append(g)
    out = pd.concat(frames, ignore_index=True)
    out["dataset"] = "nsta_pprs"
    return out


def load_eia(min_months: int = 60) -> pd.DataFrame:
    book = xlrd.open_workbook(EIA_XLS)
    sh = book.sheet_by_name("Data 1")
    keys = [sh.cell_value(1, c) for c in range(1, sh.ncols)]
    names = [sh.cell_value(2, c) for c in range(1, sh.ncols)]
    records = []
    for r in range(3, sh.nrows):
        date_val = sh.cell_value(r, 0)
        if date_val in ("", None):
            continue
        # xlrd date as Excel serial
        try:
            y, m, d, *_ = xlrd.xldate_as_tuple(date_val, book.datemode)
        except Exception:
            continue
        period = y * 100 + m
        for c, (key, name) in enumerate(zip(keys, names), start=1):
            val = sh.cell_value(r, c)
            if val in ("", None):
                continue
            try:
                value = float(val)
            except (TypeError, ValueError):
                continue
            records.append(
                {
                    "unit": str(key),
                    "unit_name": str(name),
                    "period": period,
                    "oil_mbbl": value,
                }
            )
    df = pd.DataFrame.from_records(records)
    # Drop US aggregate to keep jurisdictional streams more comparable.
    df = df[df["unit"] != "MCRFPUS1"].copy()
    counts = df.groupby("unit").size()
    keep = counts[counts >= min_months].index
    df = df[df["unit"].isin(keep)].copy()
    frames = []
    for unit, g in df.groupby("unit", sort=False):
        g = g.sort_values("period").copy()
        # Map EIA mbbl stream into the shared feature schema (oil-dominant).
        g["oil_m3"] = g["oil_mbbl"] * 158.987  # approximate bbl->m3 for scale features
        g["gas_ksm3"] = 0.0
        g["water_m3"] = 0.0
        g["flare_ksm3"] = 0.0
        g["oil_mom"] = g["oil_m3"].pct_change().replace([np.inf, -np.inf], np.nan).fillna(0.0)
        g["gas_mom"] = 0.0
        g["water_cut"] = 0.0
        g["gor_proxy"] = 0.0
        g["oil_lag1"] = g["oil_m3"].shift(1).fillna(g["oil_m3"])
        g["oil_roll12"] = g["oil_m3"].rolling(12, min_periods=3).mean().fillna(g["oil_m3"])
        log_oil = np.log1p(g["oil_m3"].clip(lower=0))
        med = log_oil.rolling(12, min_periods=6).median()
        mad = (log_oil - med).abs().rolling(12, min_periods=6).median().clip(lower=1e-6)
        g["robust_z_oil"] = ((log_oil - med) / (1.4826 * mad)).fillna(0.0)
        g["region"] = "EIA"
        frames.append(g)
    out = pd.concat(frames, ignore_index=True)
    out["dataset"] = "eia_crude"
    return out[
        [
            "unit",
            "region",
            "period",
            "oil_m3",
            "gas_ksm3",
            "water_m3",
            "flare_ksm3",
            "oil_mom",
            "gas_mom",
            "water_cut",
            "gor_proxy",
            "oil_lag1",
            "oil_roll12",
            "robust_z_oil",
            "dataset",
            "unit_name",
        ]
    ]


def weak_labels(frame: pd.DataFrame) -> pd.Series:
    """Multi-signal weak production-upset labels (not operator-confirmed).

    Labels intentionally avoid equating to a single baseline feature:
    require a material oil month-on-month drop plus at least one corroborating
    stream change (water-cut jump, flare jump, or gas swing). For oil-only
    EIA streams, use consecutive oil declines or below-history quantile.
    """
    g = frame.copy()
    oil_drop = g["oil_mom"] <= -0.35
    water_jump = (g["water_cut"] - g["water_cut"].groupby(g["unit"]).shift(1)).fillna(0.0) >= 0.08
    flare_prev = g["flare_ksm3"].groupby(g["unit"]).shift(1).fillna(0.0)
    flare_jump = (g["flare_ksm3"] - flare_prev) >= np.maximum(5.0, 0.5 * flare_prev + 1.0)
    gas_swing = g["gas_mom"].abs() >= 0.60
    multi = oil_drop & (water_jump | flare_jump | gas_swing)

    # Oil-only streams (EIA): consecutive declines or deep below local history.
    prev_drop = g.groupby("unit")["oil_mom"].shift(1).fillna(0.0) <= -0.20
    consecutive = (g["oil_mom"] <= -0.25) & prev_drop
    q10 = g.groupby("unit")["oil_m3"].transform(lambda s: s.quantile(0.10))
    deep_low = g["oil_m3"] <= q10
    oil_only = (g["gas_ksm3"].fillna(0) == 0) & (g["water_m3"].fillna(0) == 0) & (g["flare_ksm3"].fillna(0) == 0)
    eia_style = oil_only & (consecutive | (deep_low & oil_drop))
    return (multi | eia_style).astype(int)


def main() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    nsta = load_nsta()
    nsta["weak_label"] = weak_labels(nsta)
    eia = load_eia()
    eia["weak_label"] = weak_labels(eia)
    nsta_path = PROCESSED / "nsta_features.parquet"
    eia_path = PROCESSED / "eia_features.parquet"
    nsta.to_parquet(nsta_path, index=False)
    eia.to_parquet(eia_path, index=False)
    summary = {
        "nsta_rows": int(len(nsta)),
        "nsta_units": int(nsta["unit"].nunique()),
        "nsta_positive_rate": float(nsta["weak_label"].mean()),
        "nsta_period_min": int(nsta["period"].min()),
        "nsta_period_max": int(nsta["period"].max()),
        "eia_rows": int(len(eia)),
        "eia_units": int(eia["unit"].nunique()),
        "eia_positive_rate": float(eia["weak_label"].mean()),
        "eia_period_min": int(eia["period"].min()),
        "eia_period_max": int(eia["period"].max()),
        "feature_cols": FEATURE_COLS,
        "label_helper_cols": ["oil_mom", "gas_mom"],
    }
    (PROCESSED / "prepare_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
