# Bearing Fault (LightGBM) — Operating-Condition Expansion Experiment

**Date:** 2026-12-03 · **Model:** `bearing_fault` (LightGBM) · **Result:** **MEASURABLE IMPROVEMENT**

## 1. Datasets acquired and provenance

| Item | Value |
| --- | --- |
| Source | Official CWRU Bearing Data Center, mirrored at `github.com/s-whynot/CWRU-dataset` (README cites the official source) |
| Official URL | https://engineering.case.edu/bearingdatacenter |
| Mirror URL | https://raw.githubusercontent.com/s-whynot/CWRU-dataset/main |
| License | Public — CWRU Bearing Data Center, free for research use |
| Format | MATLAB `.mat`, 48 kHz drive-end accelerometer (`X{n}_DE_time`), + FE_time + RPM |
| Verification | `.mat` internals verified against the existing `feature_time_48k_2048_load_1.csv`: feature extraction replicated (9 time-domain stats, 2048-pt non-overlap windows); **production model predictions 100 % identical** on my-extracted vs CSV IR_007_1 features (230 windows); Normal 230/230 and InnerRace 690/690 also 100 %; feature value diffs < 0.2 % (max on crest) |
| Conditions acquired | 8 conditions × 4 loads = 32 recordings: Ball 0.007/014/021, InnerRace 0.007/014/021, OuterRace 0.014 @6 o'clock, Normal |
| Excluded | OuterRace 0.007 and 0.021 — the 48 kHz DE mirror has **no files** for those sizes at any load (only OR 0.014 @6). They cannot be expanded to loads 0/2/3 from this source. The existing CSV's `OR_007_6_1`/`OR_021_6_1` came from a source the mirror lacks. |

Acquisition record: `ml/datasets/raw/cwru/48k_DE_acquisition_manifest.json` (per-file: source path, size, SHA-256, DE field, DE length, n_windows).

## 2. Recordings and rows

- **32 recordings** acquired (8 conditions × 4 loads), 241,045,424 bytes total.
- **6,557 windows** (2,048-point non-overlapping) after feature extraction.
- Per-load × label window counts:

| load | Normal(0) | InnerRace(1) | OuterRace(2) | Ball(3) |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 119 | 269 | 119 | 359 |
| 1 | 236 | 711 | 236 | 711 |
| 2 | 236 | 714 | 237 | 711 |
| 3 | 237 | 712 | 238 | 712 |

## 3. Training / test separation (genuinely independent test condition)

- **Test = load 3** (entire operating condition held out; 1,899 windows; never in train/val). Covers all 4 classes.
- **Train + val = loads 0/1/2** (4,658 windows), stratified 80/20 by label (seed 42, `StratifiedShuffleSplit`) → train 3,726 / val 932.
- Leakage controls: test is a whole operating condition (no window/row from load 3 in train/val); `StandardScaler` fit on train only; no test tuning; production model frozen.
- Recordings separated by source file + operating condition (load) in the DataFrame.

## 4. Baseline vs candidate on the SAME load-3 test

Both the frozen production model and the candidate were evaluated on the **identical load-3 recordings** (1,899 windows).

| Model (load-3 test) | Accuracy | macro-F1 | weighted-F1 | P_macro | R_macro |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Production** `bearing_fault.pkl` (trained on load 1 only) | 64.14 % | 0.6647 | 0.6658 | 0.7100 | 0.6798 |
| **Candidate** (trained on loads 0/1/2) | **81.31 %** | **0.8056** | **0.8192** | **0.8029** | **0.8131** |
| **Δ (candidate − production)** | **+17.17 pp** | **+14.09 pp** | +15.34 pp | +9.29 pp | +13.33 pp |

Class-wise (Precision / Recall / F1, load-3 test):

| Class (support) | Production P/R/F1 | Candidate P/R/F1 |
| --- | --- | --- |
| Normal (237) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| InnerRace (712) | 0.955 / 0.506 / 0.661 | 0.962 / **0.862** / 0.910 |
| OuterRace (238) | 0.237 / 0.513 / 0.324 | 0.500 / 0.626 / 0.556 |
| Ball (712) | 0.648 / 0.701 / 0.673 | 0.749 / 0.764 / 0.757 |

Confusion matrices (rows = true, cols = predicted, order [Normal, IR, OR, Ball]):
- Production: `[[237,0,0,0],[0,360,197,155],[0,0,122,116],[0,17,196,499]]`
- Candidate: `[[237,0,0,0],[0,614,5,93],[0,0,149,89],[0,24,144,544]]`

Candidate val (load 0/1/2 holdout): macro-F1 = 0.9133, accuracy = 0.9217.

## 5. Whether measurable improvement occurred

**Yes.** Training on additional operating conditions (loads 0/1/2 vs load 1 only) improved cross-load generalization to the held-out load-3 condition: **+17.17 pp accuracy, +14.09 pp macro-F1**, with every fault class improving (InnerRace recall +35.6 pp is the largest gain; Normal stays perfect). The improvement is operationally credible — the production model trained on a single load misclassifies ~36 % of load-3 windows, mostly confusing InnerRace↔Ball and OuterRace↔Ball; the multi-load candidate sharply reduces that cross-condition confusion.

Algorithm and architecture **preserved**: LightGBM(`n_estimators=300, max_depth=6, learning_rate=0.1, random_state=42`) — identical hyperparameters to the production model. The 9 features and the extraction pipeline are unchanged (only the operating-condition coverage changed).

## 6. Owner download requirement

**None.** All 32 required `.mat` recordings were acquired and validated directly from the verified public mirror. No owner action is needed for this experiment.

(The only data not acquirable — OR 0.007/0.021 at loads 0/2/3 — is absent from the 48 kHz DE mirror entirely; if full OR-size coverage is later desired, the owner would need to supply those specific recordings from the official CWRU site, which is form-based and not scriptably downloadable. This does not block the current experiment, which covers all 4 classes via OR 0.014.)

## 7. Production integrity

- All 8 M-01 production artifacts: **unchanged** (before == after == current SHA-256).
- `ml/models/bearing_fault.pkl`: SHA-256 `92636c448490...` — **unchanged** (verified before and after the experiment).
- `ml/models/bearing_fault_scaler.pkl`: `d6f58dda8de4...` — unchanged.
- `ml/models/bearing_fault_meta.pkl`: `78a4f090c336...` — unchanged.
- Experimental candidate staged **separately** under `ml/experiments/bearing_expanded/` (marked EXPERIMENTAL — NOT production). **No promotion performed** (PM decision required).

## Artifacts

- `ml/experiments/bearing_expanded/bearing_expanded_metrics.json` — full metrics, splits, provenance, consistency check.
- `ml/experiments/bearing_expanded/bearing_expanded_candidate.pkl` (+ `_scaler.pkl`, `_meta.pkl`) — experimental candidate.
- `ml/experiments/bearing_expanded/dof_bearing_expanded.py` — experiment script (snapshot).
- `scripts/dof-realdata/cwru_acquire.py` — acquisition script; `scripts/dof-realdata/cwru_verify_extraction.py` — consistency verification.
- `ml/datasets/raw/cwru/48k_DE_acquisition_manifest.json` — per-file provenance (raw `.mat` gitignored, 241 MB).
