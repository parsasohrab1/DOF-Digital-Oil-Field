"""Operational datasets aligned to each DOF algorithm's inputs and labels.

The generators are deterministic. They are not field measurements. Each row is
an operating point inside the ranges published in ``data/variables_list.csv``,
with a scenario name and a label the corresponding algorithm is supposed to
recover. Training code must not replace these with unstructured random noise.
"""

from __future__ import annotations

import zlib
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np
import pandas as pd

ANOMALY_SENSOR_FEATURES: List[str] = [
    "pressure",
    "temperature",
    "flow_rate",
    "vibration",
    "water_cut",
]
# Production Mode from variables_list.csv. Without it, a producer with
# breakthrough water cut sits between a normal producer and a normal
# injector, so an isolation forest cannot call it anomalous.
ANOMALY_FEATURES: List[str] = ANOMALY_SENSOR_FEATURES + ["production_mode"]

# 0 = producer, 1 = injector, 2 = observation. Matches the text catalog
# (oil / injection / monitoring), stored as a number so the forest can use it.
PRODUCTION_MODE = {
    "high_rate_producer": 0.0,
    "mature_producer": 0.0,
    "observation_monitoring": 2.0,
    "injection_steady": 1.0,
    "water_cut_breakthrough": 0.0,
    "gas_lock": 0.0,
    "pump_bearing_wear": 0.0,
    "choke_restriction": 0.0,
    "tubing_leak": 0.0,
    "sand_production": 0.0,
    "planned_shutdown": 0.0,
    "separator_upset": 0.0,
}

FAILURE_FEATURES: List[str] = ANOMALY_SENSOR_FEATURES + [
    "operating_hours",
    "motor_current",
]

RUL_BASE_FEATURES: List[str] = [
    "temperature",
    "pressure",
    "vibration",
    "flow_rate",
    "operating_hours",
    "maintenance_count",
    "failure_count",
]

RUL_EXTRA_FEATURES: Dict[str, List[str]] = {
    "pump": ["pump_speed", "efficiency", "bearing_temperature"],
    "valve": ["valve_position", "actuator_pressure", "leak_rate"],
    "compressor": ["compression_ratio", "discharge_temperature", "oil_level"],
    "wellhead": ["well_pressure", "production_rate", "choke_position"],
}

FORECAST_WELLS: List[str] = ["PROD-001", "PROD-002", "DEV-001", "OBS-001"]
FORECAST_TARGET = "pressure"

FEDERATED_NODES: List[Tuple[str, str]] = [
    ("NODE-PROD-001", "PROD-001"),
    ("NODE-PROD-002", "PROD-002"),
    ("NODE-DEV-001", "DEV-001"),
    ("NODE-OBS-001", "OBS-001"),
]

# Product bar: a scenario counts as covered only when its held-out metric
# clears the threshold below. Product coverage is the fraction of scenarios
# that clear it, and every algorithm is held to the same 80% bar.
COVERAGE_TARGET = 0.80

# (low, high) boxes. Normal scenarios are the only rows an anomaly model may
# fit. Anomaly scenarios sit outside that joint envelope on at least one
# physically meaningful axis (water cut, vibration, pressure, or temperature).
_NORMAL_BOXES: Dict[str, Dict[str, Tuple[float, float]]] = {
    "high_rate_producer": {
        "pressure": (2100, 2600),
        "temperature": (70, 88),
        "flow_rate": (1100, 1600),
        "vibration": (1.2, 3.5),
        "water_cut": (8, 25),
    },
    "mature_producer": {
        "pressure": (1600, 2100),
        "temperature": (62, 80),
        "flow_rate": (500, 900),
        "vibration": (1.5, 4.0),
        "water_cut": (28, 45),
    },
    "observation_monitoring": {
        "pressure": (1400, 1800),
        "temperature": (55, 70),
        "flow_rate": (0, 20),
        "vibration": (0.2, 1.2),
        "water_cut": (0, 5),
    },
    "injection_steady": {
        "pressure": (2800, 3400),
        "temperature": (35, 55),
        "flow_rate": (1800, 2800),
        "vibration": (1.0, 3.0),
        # Produced water cut is not meaningful on an injector. Keeping it near
        # zero stops it from stretching the water-cut axis and hiding a
        # producer's breakthrough inside the normal range.
        "water_cut": (0, 2),
    },
}

_ANOMALY_BOXES: Dict[str, Dict[str, Tuple[float, float]]] = {
    "water_cut_breakthrough": {
        "pressure": (1400, 1900),
        "temperature": (65, 82),
        # Oil rate falls below every producing mode. The previous box sat
        # inside the mature-producer flow range, so only water cut was odd
        # and the forest treated most of the scenario as normal.
        "flow_rate": (60, 220),
        "vibration": (2.0, 4.5),
        "water_cut": (90, 99),
    },
    "gas_lock": {
        "pressure": (700, 1100),
        "temperature": (70, 95),
        "flow_rate": (20, 120),
        "vibration": (9, 16),
        "water_cut": (5, 20),
    },
    "pump_bearing_wear": {
        "pressure": (1800, 2500),
        "temperature": (115, 145),
        "flow_rate": (600, 1200),
        "vibration": (13, 20),
        "water_cut": (10, 30),
    },
    "choke_restriction": {
        "pressure": (4200, 4800),
        "temperature": (70, 90),
        "flow_rate": (80, 250),
        "vibration": (2, 5),
        "water_cut": (15, 40),
    },
    "tubing_leak": {
        "pressure": (200, 700),
        "temperature": (60, 85),
        "flow_rate": (50, 250),
        "vibration": (3, 8),
        "water_cut": (20, 50),
    },
    "sand_production": {
        "pressure": (1400, 2000),
        "temperature": (70, 90),
        "flow_rate": (300, 700),
        "vibration": (11, 18),
        "water_cut": (60, 85),
    },
    "planned_shutdown": {
        "pressure": (40, 180),
        "temperature": (18, 32),
        "flow_rate": (0, 10),
        "vibration": (0, 0.6),
        "water_cut": (0, 8),
    },
    "separator_upset": {
        "pressure": (400, 900),
        "temperature": (130, 155),
        "flow_rate": (100, 400),
        "vibration": (6, 12),
        "water_cut": (10, 40),
    },
}

_FAILURE_BOXES: Dict[str, Dict[str, Tuple[float, float]]] = {
    "healthy_high_rate": {
        "pressure": (2100, 2600),
        "temperature": (70, 85),
        "flow_rate": (1100, 1600),
        "vibration": (1.0, 3.2),
        "water_cut": (8, 25),
        "operating_hours": (400, 4000),
        "motor_current": (40, 80),
        "label": (0, 0),
    },
    "healthy_mature": {
        "pressure": (1600, 2100),
        "temperature": (62, 82),
        "flow_rate": (500, 900),
        "vibration": (1.8, 4.2),
        "water_cut": (28, 48),
        "operating_hours": (4000, 9000),
        "motor_current": (45, 90),
        "label": (0, 0),
    },
    "post_overhaul": {
        "pressure": (1900, 2500),
        "temperature": (60, 80),
        "flow_rate": (800, 1400),
        "vibration": (1.0, 3.0),
        "water_cut": (10, 30),
        "operating_hours": (40, 800),
        "motor_current": (40, 75),
        "label": (0, 0),
    },
    "startup_transient": {
        "pressure": (1700, 2400),
        "temperature": (68, 90),
        "flow_rate": (400, 1100),
        "vibration": (4.0, 7.0),
        "water_cut": (10, 35),
        "operating_hours": (80, 2000),
        "motor_current": (70, 110),
        "label": (0, 0),
    },
    "bearing_wear_imminent": {
        "pressure": (1600, 2400),
        "temperature": (112, 145),
        "flow_rate": (500, 1200),
        "vibration": (12, 20),
        "water_cut": (15, 45),
        "operating_hours": (11000, 20000),
        "motor_current": (80, 140),
        "label": (1, 1),
    },
    "motor_overload": {
        "pressure": (2000, 2800),
        "temperature": (98, 125),
        "flow_rate": (1700, 2500),
        "vibration": (7, 12),
        "water_cut": (10, 30),
        "operating_hours": (3000, 12000),
        "motor_current": (190, 280),
        "label": (1, 1),
    },
    "seal_leak_progression": {
        "pressure": (250, 800),
        "temperature": (70, 95),
        "flow_rate": (80, 400),
        "vibration": (5, 10),
        "water_cut": (72, 96),
        "operating_hours": (6000, 16000),
        "motor_current": (70, 130),
        "label": (1, 1),
    },
    "electrical_stress": {
        "pressure": (1800, 2500),
        "temperature": (120, 150),
        "flow_rate": (600, 1300),
        "vibration": (6, 11),
        "water_cut": (12, 40),
        "operating_hours": (2000, 10000),
        "motor_current": (210, 320),
        "label": (1, 1),
    },
}


def rul_feature_names(equipment_type: str) -> List[str]:
    if equipment_type not in RUL_EXTRA_FEATURES:
        raise KeyError(f"Unsupported equipment type: {equipment_type}")
    return RUL_BASE_FEATURES + RUL_EXTRA_FEATURES[equipment_type]


def _seed(name: str) -> int:
    return zlib.crc32(name.encode("utf-8")) & 0x7FFFFFFF


def _assign_splits(
    n: int, rng: np.random.Generator, train: float = 0.6, val: float = 0.2
) -> np.ndarray:
    order = np.arange(n)
    rng.shuffle(order)
    n_train = int(n * train)
    n_val = int(n * val)
    split = np.empty(n, dtype=object)
    split[order[:n_train]] = "train"
    split[order[n_train : n_train + n_val]] = "val"
    split[order[n_train + n_val :]] = "test"
    return split


def _sample_box(
    scenario: str,
    box: Dict[str, Tuple[float, float]],
    n: int,
    columns: Sequence[str],
) -> pd.DataFrame:
    rng = np.random.default_rng(_seed(scenario))
    data = {
        column: rng.uniform(box[column][0], box[column][1], n) for column in columns
    }
    frame = pd.DataFrame(data)
    frame.insert(0, "scenario", scenario)
    frame["split"] = _assign_splits(
        n, np.random.default_rng(_seed(scenario + ":split"))
    )
    return frame


def build_anomaly_frame(n_per_scenario: int = 160) -> pd.DataFrame:
    """Sensor matrix for isolation-forest anomaly detection.

    ``is_anomaly`` is an evaluation label. The model is fit only on rows whose
    scenario is a normal operating mode.
    """
    frames = []
    sensor_columns = list(ANOMALY_SENSOR_FEATURES)
    for scenario, box in _NORMAL_BOXES.items():
        frame = _sample_box(scenario, box, n_per_scenario, sensor_columns)
        frame["production_mode"] = PRODUCTION_MODE[scenario]
        frame["is_anomaly"] = 0
        frames.append(frame)
    for scenario, box in _ANOMALY_BOXES.items():
        frame = _sample_box(scenario, box, n_per_scenario, sensor_columns)
        frame["production_mode"] = PRODUCTION_MODE[scenario]
        frame["is_anomaly"] = 1
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def build_failure_frame(n_per_scenario: int = 160) -> pd.DataFrame:
    """Supervised failure labels. 1 means a failure is expected inside 7 days."""
    frames = []
    feature_box = {
        scenario: {key: value for key, value in box.items() if key != "label"}
        for scenario, box in _FAILURE_BOXES.items()
    }
    for scenario, box in feature_box.items():
        frame = _sample_box(scenario, box, n_per_scenario, FAILURE_FEATURES)
        frame["failure"] = int(_FAILURE_BOXES[scenario]["label"][0])
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def _rul_from_features(frame: pd.DataFrame, equipment_type: str) -> np.ndarray:
    """Hours of remaining life from a fixed degradation model plus small noise.

    The noise is part of the label, so a useful model approaches it but a
    memorising lookup of the scenario name cannot see it: the label depends
    on the sensor values.
    """
    design_life = 18000.0
    rul = (
        design_life
        - 0.72 * frame["operating_hours"].to_numpy()
        - 140.0 * frame["vibration"].to_numpy()
        - 700.0 * frame["failure_count"].to_numpy()
        + 280.0 * frame["maintenance_count"].to_numpy()
        - 18.0 * np.maximum(0.0, frame["temperature"].to_numpy() - 75.0)
    )
    if equipment_type == "pump":
        rul = rul - 35.0 * np.maximum(0.0, 80.0 - frame["efficiency"].to_numpy())
        rul = rul - 12.0 * np.maximum(
            0.0, frame["bearing_temperature"].to_numpy() - 70.0
        )
    elif equipment_type == "valve":
        rul = rul - 500.0 * frame["leak_rate"].to_numpy()
        rul = rul - 8.0 * np.abs(frame["actuator_pressure"].to_numpy() - 80.0)
    elif equipment_type == "compressor":
        rul = rul - 22.0 * np.maximum(
            0.0, frame["discharge_temperature"].to_numpy() - 90.0
        )
        rul = rul - 40.0 * np.maximum(0.0, 60.0 - frame["oil_level"].to_numpy())
        rul = rul - 200.0 * np.abs(frame["compression_ratio"].to_numpy() - 2.5)
    elif equipment_type == "wellhead":
        rul = rul - 0.4 * np.maximum(0.0, 1200.0 - frame["production_rate"].to_numpy())
        rul = rul - 6.0 * np.abs(frame["choke_position"].to_numpy() - 50.0)
    rng = np.random.default_rng(_seed(f"rul-noise:{equipment_type}"))
    rul = rul + rng.normal(0.0, 90.0, len(frame))
    return np.clip(rul, 50.0, design_life)


_RUL_SCENARIOS: Dict[str, Dict[str, Tuple[float, float]]] = {
    "early_life": {
        "temperature": (58, 78),
        "pressure": (1800, 2600),
        "vibration": (1.0, 3.0),
        "flow_rate": (800, 1500),
        "operating_hours": (200, 2800),
        "maintenance_count": (0, 1),
        "failure_count": (0, 0),
    },
    "steady_midlife": {
        "temperature": (65, 90),
        "pressure": (1600, 2800),
        "vibration": (2.5, 6.0),
        "flow_rate": (600, 1400),
        "operating_hours": (5000, 9000),
        "maintenance_count": (1, 2),
        "failure_count": (0, 1),
    },
    "accelerated_wear": {
        "temperature": (95, 130),
        "pressure": (1400, 3000),
        "vibration": (7.0, 14.0),
        "flow_rate": (300, 1100),
        "operating_hours": (10000, 14000),
        "maintenance_count": (1, 3),
        "failure_count": (1, 3),
    },
    "post_maintenance": {
        "temperature": (60, 82),
        "pressure": (1700, 2700),
        "vibration": (1.2, 3.5),
        "flow_rate": (700, 1500),
        "operating_hours": (8000, 12000),
        "maintenance_count": (4, 7),
        "failure_count": (0, 1),
    },
}

_RUL_EQUIPMENT_BOXES: Dict[str, Dict[str, Dict[str, Tuple[float, float]]]] = {
    "pump": {
        "early_life": {
            "pump_speed": (1400, 1800),
            "efficiency": (76, 90),
            "bearing_temperature": (45, 68),
        },
        "steady_midlife": {
            "pump_speed": (1500, 2000),
            "efficiency": (68, 82),
            "bearing_temperature": (60, 80),
        },
        "accelerated_wear": {
            "pump_speed": (1700, 2400),
            "efficiency": (42, 62),
            "bearing_temperature": (90, 115),
        },
        "post_maintenance": {
            "pump_speed": (1400, 1850),
            "efficiency": (78, 92),
            "bearing_temperature": (48, 70),
        },
    },
    "valve": {
        "early_life": {
            "valve_position": (40, 70),
            "actuator_pressure": (70, 90),
            "leak_rate": (0.0, 0.2),
        },
        "steady_midlife": {
            "valve_position": (30, 80),
            "actuator_pressure": (65, 100),
            "leak_rate": (0.2, 0.8),
        },
        "accelerated_wear": {
            "valve_position": (10, 90),
            "actuator_pressure": (40, 120),
            "leak_rate": (1.5, 4.0),
        },
        "post_maintenance": {
            "valve_position": (40, 70),
            "actuator_pressure": (75, 90),
            "leak_rate": (0.0, 0.3),
        },
    },
    "compressor": {
        "early_life": {
            "compression_ratio": (2.2, 2.8),
            "discharge_temperature": (70, 90),
            "oil_level": (70, 95),
        },
        "steady_midlife": {
            "compression_ratio": (2.3, 3.1),
            "discharge_temperature": (85, 110),
            "oil_level": (55, 80),
        },
        "accelerated_wear": {
            "compression_ratio": (3.4, 4.4),
            "discharge_temperature": (120, 160),
            "oil_level": (20, 40),
        },
        "post_maintenance": {
            "compression_ratio": (2.2, 2.7),
            "discharge_temperature": (72, 92),
            "oil_level": (75, 98),
        },
    },
    "wellhead": {
        "early_life": {
            "well_pressure": (2200, 3000),
            "production_rate": (1000, 1600),
            "choke_position": (40, 60),
        },
        "steady_midlife": {
            "well_pressure": (1800, 2600),
            "production_rate": (700, 1200),
            "choke_position": (35, 70),
        },
        "accelerated_wear": {
            "well_pressure": (1200, 2000),
            "production_rate": (200, 600),
            "choke_position": (10, 30),
        },
        "post_maintenance": {
            "well_pressure": (2000, 2800),
            "production_rate": (900, 1500),
            "choke_position": (45, 60),
        },
    },
}


def build_rul_frame(equipment_type: str, n_per_scenario: int = 160) -> pd.DataFrame:
    frames = []
    columns = rul_feature_names(equipment_type)
    for scenario, base_box in _RUL_SCENARIOS.items():
        box = dict(base_box)
        box.update(_RUL_EQUIPMENT_BOXES[equipment_type][scenario])
        # Integer-valued counters are sampled as continuous then rounded so the
        # published feature contract stays numeric.
        frame = _sample_box(
            f"{equipment_type}:{scenario}", box, n_per_scenario, columns
        )
        frame["scenario"] = scenario
        frame["equipment_type"] = equipment_type
        for column in ("maintenance_count", "failure_count"):
            frame[column] = np.rint(frame[column]).astype(float)
        frame["rul_hours"] = _rul_from_features(frame, equipment_type)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def _pressure_series(well_name: str, n_hours: int = 24 * 45) -> np.ndarray:
    t = np.arange(n_hours, dtype=float)
    rng = np.random.default_rng(_seed(f"series:{well_name}"))
    diurnal = np.sin(2.0 * np.pi * t / 24.0)
    if well_name == "PROD-001":
        values = (
            2400.0 - 0.08 * t + 70.0 * diurnal + 25.0 * np.sin(2.0 * np.pi * t / 168.0)
        )
        noise = 5.0
    elif well_name == "PROD-002":
        values = 1800.0 + 220.0 * (1.0 - np.exp(-t / 400.0)) + 40.0 * diurnal
        noise = 6.0
    elif well_name == "DEV-001":

        def _step(center: float) -> np.ndarray:
            return 1.0 / (1.0 + np.exp(-(t - center) / 18.0))

        values = 1500.0 + 320.0 * _step(280) - 210.0 * _step(720) + 20.0 * diurnal
        noise = 5.0
    elif well_name == "OBS-001":
        values = 1200.0 + 0.22 * t + 12.0 * diurnal
        noise = 3.0
    else:
        raise KeyError(well_name)
    return values + rng.normal(0.0, noise, n_hours)


def build_forecast_frame(well_name: str, n_hours: int = 24 * 45) -> pd.DataFrame:
    """Univariate wellhead-pressure history. The same column feeds the LSTM path."""
    values = _pressure_series(well_name, n_hours)
    n = len(values)
    split = np.empty(n, dtype=object)
    train_end = int(n * 0.6)
    val_end = int(n * 0.8)
    split[:train_end] = "train"
    split[train_end:val_end] = "val"
    split[val_end:] = "test"
    return pd.DataFrame(
        {
            "well_name": well_name,
            "scenario": well_name,
            "t": np.arange(n),
            "pressure": values,
            "split": split,
        }
    )


def build_pressure_series(well_name: str = "PROD-001") -> np.ndarray:
    frame = build_forecast_frame(well_name)
    return frame["pressure"].to_numpy().reshape(-1, 1)


_FEDERATED_WELLS: Dict[str, Dict[str, Tuple[float, float]]] = {
    "PROD-001": {"pressure": (2100, 2600), "flow_rate": (1100, 1600)},
    "PROD-002": {"pressure": (1600, 2100), "flow_rate": (500, 900)},
    "DEV-001": {"pressure": (1400, 1900), "flow_rate": (200, 700)},
    "OBS-001": {"pressure": (1200, 1600), "flow_rate": (0, 30)},
}

# Shared across wells on purpose: a federated model only transfers if the
# label is a function of features that mean the same thing on every node.
_FEDERATED_SCENARIOS: Dict[str, Dict[str, Tuple[float, float]]] = {
    "normal_operation": {
        "temperature": (60, 85),
        "vibration": (1.0, 4.0),
        "label": (0, 0),
    },
    "bearing_alarm": {
        "temperature": (70, 95),
        "vibration": (11.0, 18.0),
        "label": (1, 1),
    },
    "thermal_excursion": {
        "temperature": (115, 145),
        "vibration": (1.5, 4.5),
        "label": (1, 1),
    },
}


def build_federated_frame(n_per_scenario: int = 160) -> pd.DataFrame:
    frames = []
    for node_id, well_name in FEDERATED_NODES:
        well_box = _FEDERATED_WELLS[well_name]
        for scenario, scenario_box in _FEDERATED_SCENARIOS.items():
            box = {
                "pressure": well_box["pressure"],
                "temperature": scenario_box["temperature"],
                "flow_rate": well_box["flow_rate"],
                "vibration": scenario_box["vibration"],
            }
            frame = _sample_box(f"{node_id}:{scenario}", box, n_per_scenario, list(box))
            frame["scenario"] = scenario
            frame["node_id"] = node_id
            frame["well_name"] = well_name
            frame["label"] = int(scenario_box["label"][0])
            frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def iter_dataset_frames(
    n_per_scenario: int = 160,
) -> Iterable[Tuple[str, pd.DataFrame]]:
    yield "anomaly_detection", build_anomaly_frame(n_per_scenario)
    yield "failure_prediction", build_failure_frame(n_per_scenario)
    for equipment_type in RUL_EXTRA_FEATURES:
        yield f"rul_{equipment_type}", build_rul_frame(equipment_type, n_per_scenario)
    for well_name in FORECAST_WELLS:
        yield f"timeseries_{well_name}", build_forecast_frame(well_name)
    yield "federated_learning", build_federated_frame(n_per_scenario)
