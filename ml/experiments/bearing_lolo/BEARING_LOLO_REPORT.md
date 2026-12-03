# Bearing Fault — Leave-One-Load-Out (LOLO) Cross-Load Validation

**Date:** 2026-12-03 · **Model:** `bearing_fault` (LightGBM) · **Verdict:** **CROSS-LOAD IMPROVEMENT IS INCONCLUSIVE**

## Purpose

The prior single-load experiment (hold out load 3) reported candidate accuracy 81.31 % vs production 64.14 % (+17 pp). That result was promising but a single held-out load cannot establish consistent cross-load generalization. This report runs **Leave-One-Load-Out (LOLO)** over all four feasible held-out loads (0, 1, 2, 3) with **recording-level grouping** (the prior experiment used a stratified-random split — a protocol gap fixed here).

## Protocol (Phase 2)

- **Data:** 32 CWRU recordings (official source, mirrored at `github.com/s-whynot/CWRU-dataset`), 8 conditions × 4 loads, 6,557 windows (2,048-pt non-overlapping, 48 kHz DE_time). Covers all 4 classes (Normal/InnerRace/OuterRace/Ball). OR 0.007/0.021 excluded (no 48 k-DE files for loads 0/2/3 in the mirror).
- **Feature extraction:** replicated from the existing pipeline (9 time-domain stats; `form = rms/signed-mean`). Re-verified consistent: production model predictions **98.9 % identical** on my-extracted vs existing-CSV load-1 features (Normal 100 %, InnerRace 100 %; OR/Ball <100 % is a lumped-alignment artifact across fault sizes, not an extraction error).
- **For each held-out load H ∈ {0,1,2,3}:**
  1. TEST = every recording at load H (entire operating condition; never in train/val).
  2. TRAIN+VAL = recordings at loads ≠ H, split with **recording-level grouping** (all windows from one `.mat` stay in one partition), stratified by label at the recording level, ~20 % recordings → val (seed 42).
  3. `StandardScaler` fit on TRAIN only.
  4. Candidate = `LightGBM(n_estimators=300, max_depth=6, learning_rate=0.1, random_state=42)` — **identical hyperparameters to production** (algorithm + architecture preserved). No tuning against the test load.
  5. Production (frozen `bearing_fault.pkl` + its scaler) and the candidate evaluated on the **identical load-H test recordings**.
- Recordings per fold: test 8, train 18, val 6. Windows: test ~866–1,899; train ~3,475–4,273; val ~1,184–1,418.

## Phase 1 verification of the prior reported result

The prior Load-3 numbers (prod 64.14 %/0.665, cand 81.31 %/0.806) match the saved `bearing_expanded_metrics.json` exactly. **However**, the prior split was stratified-random (windows from one recording could span train/val). Under the stricter recording-grouped protocol, the load-3 candidate is **77.67 %** (mF1 0.786) — still +13.5 pp over production, but the prior 81.31 % was optimistic. The rigorous number is used below.

## Per-fold results (identical held-out recordings, both models)

### Held-out load 0 (the 0 hp / no-load condition)
- **Test recordings (8):** `97_Normal_0, 109_0, 122_0, 174_0, 189_0, 201@6_0, 213_0, 226_0`
- **Train recordings (18):** `98_Normal_1, 100_Normal_3, 110_1, 111_2, 112_3, 123_1, 124_2, 125_3, 175_1, 176_2, 190_1, 192_3, 203@6_2, 204@6_3, 215_2, 217_3, 227_1, 228_2`
- **Val recordings (6):** `99_Normal_2, 177_3, 191_2, 202@6_1, 214_1, 229_3`
- Windows: train 4,273 · val 1,418 · test 866. Test label dist: Normal 119 / IR 269 / OR 119 / Ball 359.

| Model | Acc | macro-F1 | weighted-F1 |
| --- | ---: | ---: | ---: |
| Production | 0.5427 | 0.4841 | 0.4811 |
| Candidate | 0.3545 | 0.3577 | 0.2975 |
| **Δ (cand − prod)** | **−0.1882** | **−0.1264** | −0.1836 |

Per-class (P/R/F1): Normal prod 1.00/0.89/0.94 · cand 0.97/0.87/0.92 | InnerRace prod 0.41/0.99/0.58 · cand 0.28/0.64/0.39 | OuterRace prod 0/0/0 · cand 0/0/0 | Ball prod 0.87/0.27/0.41 · cand 0.21/0.08/0.12.
Confusion (prod) `[[106,0,0,13],[0,267,0,2],[0,119,0,0],[0,262,0,97]]` · (cand) `[[104,0,0,15],[0,173,0,96],[0,117,0,2],[3,326,0,30]]`.
Candidate val macro-F1 = 0.779. **Candidate DEGRADES on load 0** — both models fail OuterRace entirely; candidate also collapses Ball recall to 8 %.

### Held-out load 1 (production's training load — in-distribution for production)
- **Test recordings (8):** `98_Normal_1, 110_1, 123_1, 175_1, 190_1, 202@6_1, 214_1, 227_1`
- **Train recordings (18):** `97_Normal_0, 100_Normal_3, 109_0, 111_2, 112_3, 122_0, 124_2, 125_3, 174_0, 176_2, 189_0, 192_3, 203@6_2, 204@6_3, 215_2, 217_3, 226_0, 228_2`
- **Val recordings (6):** `99_Normal_2, 177_3, 191_2, 201@6_0, 213_0, 229_3`
- Windows: train 3,479 · val 1,184 · test 1,894. Test label dist: Normal 236 / IR 711 / OR 236 / Ball 711.

| Model | Acc | macro-F1 | weighted-F1 |
| --- | ---: | ---: | ---: |
| Production | **0.9900** | 0.9871 | 0.9900 |
| Candidate | 0.7165 | 0.7479 | 0.7118 |
| **Δ** | **−0.2735** | **−0.2391** | −0.2782 |

Per-class (P/R/F1): Normal prod 1/1/1 · cand 0.99/1/0.99 | InnerRace prod 1.00/1.00/1.00 · cand 0.90/0.51/0.65 | OuterRace prod 0.95/0.98/0.96 · cand 0.74/0.58/0.65 | Ball prod 0.99/0.98/0.99 · cand 0.58/0.87/0.70.
Confusion (prod) `[[236,0,0,0],[0,711,0,0],[0,0,230,6],[0,1,12,698]]` · (cand) `[[236,0,0,0],[0,365,0,346],[0,3,136,97],[3,39,49,620]]`.
Candidate val macro-F1 = 0.603. **⚠ NOT a fair generalization comparison:** production was trained on load 1, so its 99.0 % is in-distribution performance, not cross-load generalization. The candidate's 71.6 % is genuine cross-load (trained on loads 0/2/3, tested on unseen load 1). This fold is retained for completeness but excluded from the cross-load-improvement verdict.

### Held-out load 2
- **Test recordings (8):** `99_Normal_2, 111_2, 124_2, 176_2, 191_2, 203@6_2, 215_2, 228_2`
- **Train recordings (18):** `97_Normal_0, 100_Normal_3, 109_0, 110_1, 112_3, 122_0, 123_1, 125_3, 174_0, 175_1, 189_0, 192_3, 202@6_1, 204@6_3, 214_1, 217_3, 226_0, 227_1`
- **Val recordings (6):** `98_Normal_1, 177_3, 190_1, 201@6_0, 213_0, 229_3`
- Windows: train 3,475 · val 1,184 · test 1,898. Test label dist: Normal 236 / IR 714 / OR 237 / Ball 711.

| Model | Acc | macro-F1 | weighted-F1 |
| --- | ---: | ---: | ---: |
| Production | 0.7645 | 0.7719 | 0.7767 |
| Candidate | **0.8082** | **0.8306** | 0.8094 |
| **Δ** | **+0.0437** | **+0.0586** | +0.0327 |

Per-class (P/R/F1): Normal prod 1.00/1.00/1.00 · cand 0.98/1/0.99 | InnerRace prod 0.96/0.66/0.78 · cand 0.94/0.71/0.80 | OuterRace prod 0.41/0.73/0.53 · cand 0.76/0.75/0.76 | Ball prod 0.77/0.81/0.79 · cand 0.70/0.87/0.77.
Confusion (prod) `[[236,0,0,0],[0,468,135,111],[0,0,174,63],[1,22,115,573]]` · (cand) `[[236,0,0,0],[0,504,1,209],[0,0,178,59],[5,35,55,616]]`.
Candidate val macro-F1 = 0.587. **Candidate improves** (+4.4 pp acc, +5.9 pp mF1); OuterRace F1 0.53→0.76.

### Held-out load 3
- **Test recordings (8):** `100_Normal_3, 112_3, 125_3, 177_3, 192_3, 204@6_3, 217_3, 229_3`
- **Train recordings (18):** `97_Normal_0, 98_Normal_1, 109_0, 110_1, 111_2, 122_0, 123_1, 124_2, 174_0, 175_1, 189_0, 191_2, 202@6_1, 203@6_2, 214_1, 215_2, 226_0, 227_1`
- **Val recordings (6):** `99_Normal_2, 176_2, 190_1, 201@6_0, 213_0, 228_2`
- Windows: train 3,472 · val 1,186 · test 1,899. Test label dist: Normal 237 / IR 712 / OR 238 / Ball 712.

| Model | Acc | macro-F1 | weighted-F1 |
| --- | ---: | ---: | ---: |
| Production | 0.6414 | 0.6647 | 0.6658 |
| Candidate | **0.7767** | **0.7855** | 0.7846 |
| **Δ** | **+0.1353** | **+0.1208** | +0.1189 |

Per-class (P/R/F1): Normal prod 1/1/1 · cand 1/1/1 | InnerRace prod 0.96/0.51/0.66 · cand 0.96/0.76/0.85 | OuterRace prod 0.24/0.51/0.32 · cand 0.50/0.67/0.57 | Ball prod 0.65/0.70/0.67 · cand 0.69/0.76/0.72.
Confusion (prod) `[[237,0,0,0],[0,360,197,155],[0,0,122,116],[0,17,196,499]]` · (cand) `[[237,0,0,0],[0,540,8,164],[0,0,159,79],[0,24,149,539]]`.
Candidate val macro-F1 = 0.594. **Candidate improves** (+13.5 pp acc, +12.1 pp mF1).

## Consolidated comparison

| Held-out load | Prod acc | Cand acc | Δ acc | Prod mF1 | Cand mF1 | Δ mF1 | Cross-load fair? | Winner |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | --- |
| 0 | 0.543 | 0.355 | **−0.188** | 0.484 | 0.358 | **−0.126** | ✓ (both unseen) | **Production** |
| 1 | 0.990 | 0.717 | −0.274 | 0.987 | 0.748 | −0.239 | ✗ (prod in-distribution) | n/a (unfair) |
| 2 | 0.765 | 0.808 | +0.044 | 0.772 | 0.831 | +0.059 | ✓ (both unseen) | **Candidate** |
| 3 | 0.641 | 0.777 | +0.135 | 0.665 | 0.786 | +0.121 | ✓ (both unseen) | **Candidate** |

- **All 4 folds:** macro-F1 wins 2/4, accuracy wins 2/4. Mean Δ macro-F1 = **−0.047**.
- **Fair cross-load folds (loads 0, 2, 3 — neither model saw them):** candidate wins 2/3 (loads 2, 3), loses on load 0. Mean Δ macro-F1 = **+0.018** (negligible, and sign-flips by load).

## Verdict — cross-load improvement is INCONCLUSIVE

The candidate does **not consistently outperform** production across held-out loads.

1. **The prior +17 pp load-3 result was not representative.** Under the rigorous recording-grouped protocol the load-3 gain is +13.5 pp (real), but LOLO reveals the gain reverses on load 0 (−18.8 pp) and is ambiguous overall. The mean cross-load Δ macro-F1 over the three fair folds is +0.018 — statistically and practically negligible.
2. **Load 0 (0 hp / no-load) is a distinct regime.** The candidate trained on loaded conditions (1, 2, 3) generalizes poorly to no-load (35 % acc; OuterRace 0 %; Ball recall 8 %). Adding loaded-condition data does not help — and hurts — the no-load regime. Production (load 1 only) also struggles on load 0 (54 %) but less so.
3. **Load 1 fold is not a fair generalization test** — production was trained on load 1, so its 99 % is in-distribution. It must not be counted as "production generalizes better."
4. **OuterRace is the weakest class for both models** (0 % on load 0 for both; low precision throughout). The single OR 0.014 condition cannot represent the OR fault class well.

**Conclusion:** additional operating-condition coverage (loads 0/1/2/3 vs load 1 only) improves cross-load generalization **for some unseen loads (2, 3) but degrades it for others (0)**. The improvement is **not consistent**; the candidate remains **experimental** and is **not promoted**.

## Generalization scope — explicit distinction

- **Operating-load generalization — YES, this is what LOLO measures.** Each CWRU condition × size is a single physical bearing measured at four motor loads (0–3 hp). Holding out a load tests the same bearings under an unseen operating condition. The candidate's cross-load accuracy varies strongly by held-out load (35 % / 72 % / 81 % / 78 % for H=0/1/2/3), confirming load-dependent generalization behavior.
- **Generalization to unseen physical bearings — NOT claimed, NOT supported.** Each condition × size is one bearing; LOLO holds out loads, not bearings. There is no held-out bearing of the same fault type/size to test against. The dataset cannot support an unseen-bearing generalization statement, so none is made.

## Limitations

- **Single bearing per condition × size:** no held-out bearing of the same type → unseen-bearing generalization cannot be evaluated.
- **OR class under-represented:** only OR 0.014 @6 o'clock is available across all loads (OR 0.007/0.021 have no 48 k-DE files for loads 0/2/3). OuterRace performance is therefore unreliable.
- **Load 0 distinct regime:** 0 hp (no-load) vibration differs structurally from loaded operation; neither model generalizes well to it, and the multi-load candidate generalizes worse than the single-load production model there.
- **H=1 fold confounded:** production's training load is load 1, so the H=1 comparison is in-distribution-vs-cross-load, not a fair generalization comparison.
- **Recording-grouped split lowers the prior number:** the prior 81.31 % (random split) becomes 77.67 % (recording-grouped); the improvement direction is unchanged but the magnitude was previously overstated.

## Production integrity

- `ml/models/bearing_fault.pkl` SHA-256 `92636c448490…` — **unchanged** before and after.
- `bearing_fault_scaler.pkl` `d6f58dda8de4…`, `bearing_fault_meta.pkl` `78a4f090c336…` — unchanged.
- Candidate artifacts staged separately under `ml/experiments/bearing_lolo/` (per-fold candidates `lolo_candidate_heldout_load{0..3}.pkl`, scalers, `lolo_metrics.json`, this report). **No promotion.** M-01 and other models untouched.

## Artifacts

- `ml/experiments/bearing_lolo/lolo_metrics.json` — full per-fold metrics, splits, recording IDs, consistency check, consolidated verdict.
- `ml/experiments/bearing_lolo/lolo_candidate_heldout_load{0..3}.pkl` (+ scalers) — per-fold experimental candidates.
- `scripts/dof-realdata/dof_bearing_lolo.py` — self-contained LOLO script (feature extraction inline; production hyperparams preserved; recording-level grouping).
