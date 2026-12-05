"""Names for Petrobras 3W labels used by the relevant-environment validation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ml-inference-service"))

from relevant_environment import _scenario_name  # noqa: E402


def test_steady_and_transient_labels_keep_the_event_name():
    assert _scenario_name(0) == "normal_operation"
    assert _scenario_name(5) == "rapid_productivity_loss"
    assert _scenario_name(105) == "transient_rapid_productivity_loss"
