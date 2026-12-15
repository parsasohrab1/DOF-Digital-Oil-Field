#!/usr/bin/env bash
# One-command maturity-level-5 validation for DOF (public NSTA + EIA data).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
python3 -m pip install -q -r requirements.txt pyarrow
python3 src/download_public_data.py
python3 src/prepare_features.py
python3 src/evaluate.py
python3 -m pytest -q tests
echo "Done. See results.json and figures/."
