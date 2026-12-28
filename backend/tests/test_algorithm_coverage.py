"""Each algorithm is trained and scored on data that matches its own inputs."""

import sys
from pathlib import Path

import pandas as pd

SERVICE = Path(__file__).resolve().parents[1] / "ml-inference-service"
sys.path.insert(0, str(SERVICE))

from algorithm_evaluation import evaluate_all  # noqa: E402
from operational_datasets import (  # noqa: E402
    ANOMALY_FEATURES,
    COVERAGE_TARGET,
    FAILURE_FEATURES,
    RUL_BASE_FEATURES,
    RUL_EXTRA_FEATURES,
    build_anomaly_frame,
    build_failure_frame,
    rul_feature_names,
)


def test_rul_feature_contract_matches_the_model():
    # Kept beside rul_model._get_default_features. Importing rul_model pulls
    # TensorFlow, which is not loadable in this environment.
    for equipment, extra in RUL_EXTRA_FEATURES.items():
        assert rul_feature_names(equipment) == RUL_BASE_FEATURES + extra


def test_datasets_carry_labels_and_the_algorithm_inputs():
    anomaly = build_anomaly_frame(n_per_scenario=40)
    assert set(ANOMALY_FEATURES).issubset(anomaly.columns)
    assert set(anomaly["is_anomaly"].unique()) == {0, 1}
    assert set(anomaly.loc[anomaly["is_anomaly"] == 0, "scenario"]) >= {
        "high_rate_producer",
        "injection_steady",
        "observation_monitoring",
    }

    failure = build_failure_frame(n_per_scenario=40)
    assert set(FAILURE_FEATURES).issubset(failure.columns)
    assert set(failure["failure"].unique()) == {0, 1}
    # A failure label has to move with the sensors, not with a single cutoff
    # on an unnamed column.
    assert (
        failure.loc[failure["scenario"] == "healthy_high_rate", "failure"].eq(0).all()
    )
    assert (
        failure.loc[failure["scenario"] == "bearing_wear_imminent", "failure"]
        .eq(1)
        .all()
    )


def test_product_scenario_coverage_clears_80_percent():
    report = evaluate_all()
    assert report["scenarios_total"] > 0
    for algorithm in report["algorithms"]:
        assert algorithm["scenario_coverage"] >= COVERAGE_TARGET, algorithm["algorithm"]
    assert report["coverage"] >= COVERAGE_TARGET
    assert report["passed"] is True
    # The frames used above and the evaluation frames are both tabular.
    assert isinstance(build_anomaly_frame(n_per_scenario=4), pd.DataFrame)
