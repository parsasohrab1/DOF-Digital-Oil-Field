#!/usr/bin/env python3
"""Train and score each DOF algorithm on the downloaded 3W well records."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "ml-inference-service"))

from relevant_environment import evaluate_relevant_environment, write_report  # noqa: E402


def main() -> None:
    report = evaluate_relevant_environment()
    path = write_report(report)
    print(f"report: {path}")
    print(
        f"TRL {report['trl']}  coverage {report['scenarios_passed']}/{report['scenarios_total']} "
        f"= {report['coverage']:.1%}"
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
