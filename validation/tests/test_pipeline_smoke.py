from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
RESULTS = ROOT / "results.json"


@pytest.mark.skipif(not (PROCESSED / "nsta_features.parquet").exists(), reason="run prepare first")
def test_nsta_features_nonempty():
    df = pd.read_parquet(PROCESSED / "nsta_features.parquet")
    assert len(df) > 1000
    assert df["unit"].nunique() >= 50
    assert set(["oil_m3", "weak_label", "robust_z_oil"]).issubset(df.columns)


@pytest.mark.skipif(not (PROCESSED / "eia_features.parquet").exists(), reason="run prepare first")
def test_eia_features_nonempty():
    df = pd.read_parquet(PROCESSED / "eia_features.parquet")
    assert len(df) > 500
    assert df["unit"].nunique() >= 5


@pytest.mark.skipif(not RESULTS.exists(), reason="run evaluate first")
def test_results_json_integrity():
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert data["maturity_level"] == 5
    assert "TRL4" not in json.dumps(data)
    conf = data["temporal_holdout"]["baselines"]["conformal_robust_z"]
    assert 0.0 <= conf["f1"] <= 1.0
    assert data["leave_one_field_out"]["n_units_evaluated"] >= 5
    assert data["external_validation"]["overall_local_calibration"]["n"] > 100
    assert Path(ROOT / data["figures"][0]).exists()


def test_conformal_threshold_monotonic():
    from evaluate import _conformal_threshold

    scores = np.linspace(0, 1, 101)
    t10 = _conformal_threshold(scores, alpha=0.1)
    t20 = _conformal_threshold(scores, alpha=0.2)
    assert t10 >= t20
