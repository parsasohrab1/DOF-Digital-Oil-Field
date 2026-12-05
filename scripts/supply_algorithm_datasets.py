#!/usr/bin/env python3
"""Build per-algorithm datasets, then train and evaluate each one on its own.

Usage:
    python scripts/supply_algorithm_datasets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "ml-inference-service"))

from algorithm_evaluation import evaluate_all, write_coverage_report, write_datasets  # noqa: E402


def main() -> None:
    out = ROOT / "data" / "algorithm_datasets"
    write_datasets(out)
    report = evaluate_all()
    path = write_coverage_report(out, report)
    print(f"datasets: {out}")
    print(f"report:   {path}")
    print(
        f"coverage: {report['scenarios_passed']}/{report['scenarios_total']} "
        f"= {report['coverage']:.1%} (target {report['coverage_target']:.0%})"
    )
    for algorithm in report["algorithms"]:
        print(
            f"  {algorithm['algorithm']}: "
            f"{algorithm['scenarios_passed']}/{algorithm['scenarios_total']}"
        )
        for scenario in algorithm["scenarios"]:
            if not scenario["passed"]:
                print(
                    f"    FAIL {scenario['scenario']} "
                    f"{scenario['metric']}={scenario['value']:.4f} "
                    f"threshold={scenario['threshold']}"
                )
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
