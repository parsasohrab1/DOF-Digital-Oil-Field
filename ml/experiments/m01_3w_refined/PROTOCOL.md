# M-01 3W Refined Experiment — Pre-Registered Protocol (written before training)

Mission: M-01 Real Oilfield Validation & Controlled Improvement (PM-authorized).
Algorithm family PRESERVED: sklearn IsolationForest(n_estimators=200, contamination="auto",
random_state=42, n_jobs=-1) — identical configuration to the M-01 production model
(`ml/models/anomaly_detection_v1.pkl`) and to both previous 3W runs.

## Data (verified)

- Petrobras 3W real-oilfield subset: 24 instances, wells {1, 2, 10, 19},
  12 normal (event_class 0), 12 anomaly (6x class 4, 3x class 8, 3x class 9).
- Files restored from the pinned `observations_manifest.json` source URLs and
  verified byte-exact (SHA-256 + size) — see `restore_verification.json`.
- Per-row `class` labels, 1 Hz sampling. Instance boundaries are strict; no
  window or observation crosses instances.

## Windowing (evaluation unit identical to the historical baseline)

- Non-overlapping 60 s windows (60 rows @ 1 Hz), stride 60.
- Window label = anomaly iff >= 50% of its rows have `class != 0` (same rule as
  the prior windowed-stat experiment).
- Per-instance forward/backward fill on candidate sensors (same as prior);
  per-instance sensors kept only if > 90% non-null (same as prior); a window is
  skipped if any of its instance-selected sensors has any NaN (same as prior).
- Multi-scale extension (new): for each 60 s window, trailing-context statistics
  over the 300 s ending at the window's end (causal: past-only, always inside the
  same instance). Windows with < 300 s of in-instance history are dropped
  consistently in every split.

## Splits (instance-level; identical normal-instance split to the historical runs)

| Split | Instances | Purpose |
|---|---|---|
| train | first 8 normal (wells 1, 2) | fit scaler + IsolationForest (normal rows only) |
| val   | remaining 2 normal (wells 1, 2) + 3 anomaly (one class-4, one class-8, one class-9) | feature-set selection + threshold calibration |
| test  | remaining 2 normal (held-out) + 9 anomaly (5x c4, 2x c8, 2x c9) | single final evaluation |

Leakage rules enforced: split by instances; windows never cross splits; scaler and
IsolationForest fit on normal train rows only; threshold = 5% quantile of val-normal
decision scores (same rule as both historical runs); feature-set/parameter selection
uses val only; test is evaluated exactly once per model, after selection.

## Candidate feature sets (all derived only from existing 3W variables)

1. `f60` — per-sensor 60 s stats: mean, std, min, max, range, slope (exact replica
   of the prior windowed-stat representation; establishes same-split baseline).
2. `f60_300` — f60 plus per-sensor trailing-300 s std, range, slope.
3. `f60_300_est` — f60_300 but for binary state variables (ESTADO-*) the 300 s
   stats are replaced by fraction-of-window-on and transition count (physically
   meaningful: valve/choke state activity).

Missing sensors (absent in an instance) are zero-filled (same convention as the
prior run; documented limitation). Feature union is fixed per feature set.

## Models compared

| Row | Model | Threshold | Note |
|---|---|---|---|
| A | historical raw-sensor M-01 on 3W | 5% val-normal quantile | historical, 12-anomaly test |
| B | historical windowed-stat M-01 on 3W | 5% val-normal quantile | historical, 12-anomaly test |
| B' | prior windowed model re-evaluated on THIS mission's test split (same windows, its own scaler + threshold from its meta) | its meta threshold | same-split baseline |
| C | selected candidate (this experiment) | 5% val-normal quantile | primary, leakage-safe |

Selection: candidate with the best val F1 at val FAR <= 5% (ties -> higher recall,
then simpler feature set). The held-out test is evaluated once for B' and once for C.

## Metrics

Precision, Recall, F1, False Alarm Rate (FP/(FP+TN)), Specificity (TN/(TN+FP)),
Balanced Accuracy, confusion matrix, per-well detection, per-class detection
(where counts permit), anomaly instances detected (of total), mean detection
delay (time of instance start to first detected window), runtime, dataset/split sizes.

## Acceptance (from the mission directive)

The candidate is reported as an improvement only if: leakage-safe evaluation;
held-out performance reproducible (deterministic re-run identical); recall improves
over the historical 10.65% windowed-stat baseline at a comparable false-alarm
operating point (primary comparison on the same-split row B'); precision/FAR reported
alongside; no post-test threshold/split changes.
