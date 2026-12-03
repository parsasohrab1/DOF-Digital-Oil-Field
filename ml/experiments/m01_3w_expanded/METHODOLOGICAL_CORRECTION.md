# M-01 3W Expanded Experiments — Methodological Correction

**Applies to:** `m01_3w_expanded_metrics.json` (v1) and `m01_3w_expanded_v2val10_metrics.json` (v2) in this directory.
**Date:** 2026-12-03 · **Action:** correction of overstated conclusions. **No artifacts deleted, no retraining performed.**

## 1. NOT well-level independent validation — methodologically inconclusive for well-level generalization

Both expanded experiments (v1, v2) are **methodologically inconclusive for independent well-level generalization**.

- Additional training data was downloaded from **wells 1 and 2** (25 instances from well-1, 15 from well-2; see `expanded_acquisition_record.json`).
- The held-out **test wells include wells 1 and 2** (test = wells 1, 2, 10, 19; see `splits` in the metrics files).
- Therefore the training and test sets **share wells 1 and 2**. The split is instance-level (no individual recording crosses splits), but it is **not a well-level independent split**.
- These experiments must **not be described as well-level independent validation**. Any claim that the results characterize generalization to *unseen wells* is retracted. The results only characterize behavior when training and test share wells (1, 2) and differ on wells (10, 19).

## 2. Retraction: "B′ dominates at every comparable FAR"

The EXECUTION_REPORT.md in this directory states that "B′ dominates at any comparable operating point." **This claim is retracted.**

- Each model (B′ and each candidate) was evaluated at **exactly one operating point** — its fixed protocol threshold (5 % quantile of val-normal decision scores). No operating-point sweep (recall-vs-FAR curve across a range of thresholds) was performed.
- The evaluated operating points are **not comparable**: B′ at FAR 0.79 %, v1 at FAR 73.4 %, v2 at FAR 84.3 %. These differ by ~90×–110× in false-alarm rate.
- Without an operating-point comparison (e.g., candidate recall measured at FAR ≈ 0.79 % via a threshold chosen on a held-out set, or a full ROC/precision-recall curve), it is **not established** that B′ dominates the candidates at every comparable FAR. The single-point numbers show the candidates operate at a far higher FAR with higher gross recall — they do **not** establish dominance in either direction at comparable FARs.
- The valid, retained statement is: *the candidates were evaluated at a non-comparable (much higher) false-alarm rate than B′, so the recall difference cannot be interpreted as a comparable-operating-point improvement; no operating-point comparison was performed.*

The protocol constraint "test evaluated once" (no threshold tuning / no test reuse) is the reason no operating-point sweep was run; this is a limitation, not evidence of dominance.

## 3. What is retained (unchanged)

- The data-acquisition record (`expanded_acquisition_record.json`): 40 normal instances from the official Petrobras 3W repo, CC BY 4.0, with per-file provenance — unchanged.
- The algorithm-family preservation: IsolationForest(`n_estimators=200, contamination="auto", random_state=42`) — unchanged.
- The leakage controls actually in place: instance-level split (no recording crosses splits), scaler fit on training normal only, threshold from val-normal only, test evaluated once — unchanged.
- The raw metric values (recall, FAR, precision, F1, confusion) as computed — unchanged; only their **interpretation** is corrected.
- All experiment artifacts (scripts, metrics, candidate pkls, manifest) — preserved, not deleted.

## 4. No retraining

Per instruction, M-01 was **not retrained**. This file is a documentation correction only.
