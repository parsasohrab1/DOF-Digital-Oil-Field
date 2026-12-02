#!/usr/bin/env bash
# DOF — Parallel batch runner for independent model-training profile jobs.
#
# Safe parallelization (Phase 3D): the 7 model trainings are independent (each
# writes DISTINCT *_profile artifacts — no collision). Concurrency capped at 2
# to match the 2-core CPU and respect the 3.9 GiB RAM budget (forecast LSTM
# alone peaks ~824 MiB). Measures total wall-clock vs the known sequential sum.
#
# Each job reuses dof_train_profile.py <model> (writes its own JSON as it
# finishes). Originals untouched (*_profile names).
# Run: bash dof_train_parallel.sh
set -u
SCRIPT=/home/z/my-project/scripts/dof_train_profile.py
cd /home/z/my-project/dof-audit
MODELS="failure bearing rul sorush federated anomaly forecast"
CONC=${1:-2}
mkdir -p /tmp/dof_par_logs
# warm the filesystem/page cache once (fair timing — avoids cold-cache skew on first job)
python -I -c "import pandas as pd; [pd.read_csv(f'ml/datasets/cleaned/{f}.csv',nrows=2) for f in ['esp_features_clean','cwru_bearing_clean','sorush_field_clean','cmapss_fd001_train_split','pump_forecast_series']]" 2>/dev/null
start=$(date +%s.%N)
printf '%s\n' $MODELS | xargs -P "$CONC" -I {} bash -c 'python -u -I '"$SCRIPT"' {} > /tmp/dof_par_logs/{}.log 2>&1; echo "[done] {} exit=$?"'
end=$(date +%s.%N)
elapsed=$(awk "BEGIN{printf \"%.2f\", $end - $start}")
echo "=== parallel batch: total=${elapsed}s (concurrency=${CONC}, jobs=$(echo $MODELS|wc -w)) ==="
echo "--- per-job completion ---"
for m in $MODELS; do echo "[$m] last line: $(tail -1 /tmp/dof_par_logs/$m.log 2>/dev/null)"; done
