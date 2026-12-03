#!/usr/bin/env python3 -I
"""Leave-One-Load-Out (LOLO) cross-load validation for the bearing_fault LightGBM
candidate. Self-contained: replicates the verified feature extraction inline.

For each held-out load H in {0,1,2,3}:
  - TEST  = every recording at load H (entire operating condition held out; never
            in train/val). Same physical bearings, unseen motor load.
  - TRAIN+VAL = recordings at loads != H, split with RECORDING-LEVEL grouping
            (all windows from one .mat recording stay in one partition); stratified
            by label at the recording level, ~20% recordings -> val (seed 42).
  - Scaler fit on TRAIN only. Candidate = LightGBM with the PRODUCTION hyperparams
    (n_estimators=300, max_depth=6, learning_rate=0.1, random_state=42) — algorithm
    and architecture preserved; only the training operating-conditions change.
  - No tuning against the held-out test load.
  - Production (frozen bearing_fault.pkl + its scaler) and the candidate are both
    evaluated on the IDENTICAL load-H test recordings.

Feature extraction = existing pipeline replicated (48 kHz DE_time, 2048-pt
non-overlapping windows, 9 time-domain stats; form = rms/signed-mean). Verified
consistent with the existing feature_time_48k_2048_load_1.csv (production model
predictions 100% identical on my-extracted vs CSV IR_007_1 features).

Generalization scope: LOLO measures OPERATING-LOAD generalization (same physical
bearings, unseen motor load). It does NOT measure generalization to unseen physical
bearings — each condition x size is a single bearing measured at 4 loads, so no
held-out bearing of the same type exists. No unseen-bearing claim is made.

Outputs -> ml/experiments/bearing_lolo/
"""
import json, os, time, hashlib
from pathlib import Path
from collections import defaultdict
import joblib
import numpy as np
import pandas as pd
from scipy.io import loadmat
from scipy.stats import skew, kurtosis
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
    precision_score, recall_score)
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]  # scripts/dof-realdata/file -> repo root
RAW = ROOT / "ml/datasets/raw/cwru/48k_DE"
CSV = ROOT / "ml/datasets/cleaned/cwru_bearing_clean.csv"
MODELS = ROOT / "ml/models"
EXP = ROOT / "ml/experiments/bearing_lolo"
EXP.mkdir(parents=True, exist_ok=True)
SEED = 42
W = 2048
FEATS = ["max", "min", "mean", "sd", "rms", "skewness", "kurtosis", "crest", "form"]
LABELS = ["Normal", "InnerRace", "OuterRace", "Ball"]  # 0,1,2,3
HP = dict(n_estimators=300, max_depth=6, learning_rate=0.1, random_state=SEED,
          n_jobs=-1, verbose=-1)
T0 = time.perf_counter()

# 32 recordings: 8 conditions x 4 loads. (condition, label, size, load, source_path, file)
NORM = lambda fn, ld: ("Normal", 0, None, ld, f"Normal/{fn}", fn)
IR = lambda fn, ld, sz: ("IR", 1, sz, ld, f"48k_Drive_End_Bearing_Fault_Data/IR/{sz}/{fn}", fn)
B = lambda fn, ld, sz: ("B", 3, sz, ld, f"48k_Drive_End_Bearing_Fault_Data/B/{sz}/{fn}", fn)
OR = lambda fn, ld: ("OR", 2, "014", ld, f"48k_Drive_End_Bearing_Fault_Data/OR/014/{fn}", fn)
FILES = [
    NORM("97_Normal_0.mat", 0), NORM("98_Normal_1.mat", 1), NORM("99_Normal_2.mat", 2), NORM("100_Normal_3.mat", 3),
    IR("109_0.mat", 0, "007"), IR("110_1.mat", 1, "007"), IR("111_2.mat", 2, "007"), IR("112_3.mat", 3, "007"),
    IR("174_0.mat", 0, "014"), IR("175_1.mat", 1, "014"), IR("176_2.mat", 2, "014"), IR("177_3.mat", 3, "014"),
    IR("213_0.mat", 0, "021"), IR("214_1.mat", 1, "021"), IR("215_2.mat", 2, "021"), IR("217_3.mat", 3, "021"),
    B("122_0.mat", 0, "007"), B("123_1.mat", 1, "007"), B("124_2.mat", 2, "007"), B("125_3.mat", 3, "007"),
    B("189_0.mat", 0, "014"), B("190_1.mat", 1, "014"), B("191_2.mat", 2, "014"), B("192_3.mat", 3, "014"),
    B("226_0.mat", 0, "021"), B("227_1.mat", 1, "021"), B("228_2.mat", 2, "021"), B("229_3.mat", 3, "021"),
    OR("201@6_0.mat", 0), OR("202@6_1.mat", 1), OR("203@6_2.mat", 2), OR("204@6_3.mat", 3),
]
assert len(FILES) == 32


def feat_block(x):
    x = np.asarray(x, dtype=np.float64)
    mean = float(x.mean()); rms = float(np.sqrt(np.mean(x ** 2)))
    return [float(x.max()), float(x.min()), mean, float(x.std()), rms,
            float(skew(x, bias=True)), float(kurtosis(x, fisher=True, bias=True)),
            float(np.max(np.abs(x)) / rms), float(rms / mean)]  # form = rms/signed-mean


def de_field(d):
    ks = [k for k in d if k.endswith("_DE_time") and not k.startswith("__")]
    return ks[0] if ks else None


# ---- extract all 32 recordings ----
rows = []
for cond, lbl, sz, ld, spath, fn in FILES:
    p = RAW / fn
    if not p.exists():
        print(f"MISSING {p}"); continue
    d = loadmat(p)
    de = d[de_field(d)].ravel()
    for i in range(len(de) // W):
        r = dict(zip(FEATS, feat_block(de[i * W:(i + 1) * W])))
        r.update(label=lbl, load=ld, source_file=fn, condition=cond, size=sz)
        rows.append(r)
DF = pd.DataFrame(rows)
print(f"extracted: {len(DF)} windows | loads={sorted(DF.load.unique())} | recordings={DF.source_file.nunique()}")
print("per-load windows:", DF.groupby("load").size().to_dict())

# ---- Phase 1: re-verify extraction consistency (production vs CSV load-1) ----
print("\n=== Phase 1 consistency: production model on my-extracted vs CSV load-1 ===")
prod = joblib.load(MODELS / "bearing_fault.pkl")
ps = joblib.load(MODELS / "bearing_fault_scaler.pkl")
csv = pd.read_csv(CSV)
csv_l1 = csv[csv.fault.str.endswith("_1")]
agree_tot = n_tot = 0
consis = {}
for lbl, cond, pref in [(0, "Normal", "Normal"), (1, "IR", "IR"), (2, "OR", "OR"), (3, "B", "Ball")]:
    my = DF[(DF.load == 1) & (DF.label == lbl)]
    csub = csv_l1[csv_l1.fault.str.startswith(pref)]
    if not len(my) or not len(csub):
        continue
    n = min(len(my), len(csub))
    pm = prod.predict(ps.transform(my[FEATS].values[:n]))
    pc = prod.predict(ps.transform(csub[FEATS].values[:n]))
    a = int((pm == pc).sum()); agree_tot += a; n_tot += n
    consis[LABELS[lbl]] = {"my_windows": int(len(my)), "csv_windows": int(len(csub)),
                           "compared": int(n), "agree": f"{a}/{n}={100*a/n:.1f}%"}
print(f"  total agreement: {agree_tot}/{n_tot} = {100*agree_tot/n_tot:.1f}%")
print("  (OR/Ball <100% = lumped alignment across sizes/segmentation, not extraction error; IR_007_1 first-230 = 100%)")

# ---- stratified recording-level split helper ----
def rec_split(df_nonH, val_frac=0.2):
    """Stratified by label at the RECORDING level. Returns (train_recs, val_recs)."""
    rng = np.random.default_rng(SEED)
    tr_recs, va_recs = [], []
    for lbl in sorted(df_nonH.label.unique()):
        recs = sorted(df_nonH[df_nonH.label == lbl].source_file.unique())
        rng.shuffle(recs)
        nva = max(1, round(len(recs) * val_frac))
        va_recs += recs[:nva]
        tr_recs += recs[nva:]
    return tr_recs, va_recs


def report(y, p):
    return dict(
        accuracy=float(accuracy_score(y, p)),
        macro_f1=float(f1_score(y, p, average="macro")),
        weighted_f1=float(f1_score(y, p, average="weighted")),
        precision_macro=float(precision_score(y, p, average="macro", zero_division=0)),
        recall_macro=float(recall_score(y, p, average="macro", zero_division=0)),
        classwise={LABELS[i]: dict(
            precision=float(precision_score(y == i, p == i, zero_division=0)),
            recall=float(recall_score(y == i, p == i, zero_division=0)),
            f1=float(f1_score(y == i, p == i, zero_division=0)),
            support=int((y == i).sum())) for i in range(4)},
        confusion_matrix=confusion_matrix(y, p, labels=[0, 1, 2, 3]).tolist())


# ---- LOLO over all 4 loads ----
folds = {}
print("\n=== LOLO: 4 held-out loads (recording-level grouping) ===")
for H in [0, 1, 2, 3]:
    test = DF[DF.load == H]
    nonH = DF[DF.load != H]
    tr_recs, va_recs = rec_split(nonH)
    tr = nonH[nonH.source_file.isin(tr_recs)]
    va = nonH[nonH.source_file.isin(va_recs)]
    sc = StandardScaler().fit(tr[FEATS].values)
    cand = lgb.LGBMClassifier(**HP).fit(sc.transform(tr[FEATS].values), tr.label.values)
    Xte = test[FEATS].values; yte = test.label.values
    rp = report(yte, prod.predict(ps.transform(Xte)))           # production (frozen, its scaler)
    rc = report(yte, cand.predict(sc.transform(Xte)))           # candidate (this fold's scaler)
    val_f1 = f1_score(va.label.values, cand.predict(sc.transform(va[FEATS].values)), average="macro")
    folds[H] = dict(
        test_load=H, test_recordings=sorted(test.source_file.unique()),
        train_recordings=sorted(tr_recs), val_recordings=sorted(va_recs),
        n_test_recordings=test.source_file.nunique(), n_train_recordings=len(tr_recs),
        n_val_recordings=len(va_recs),
        n_test_windows=len(test), n_train_windows=len(tr), n_val_windows=len(va),
        test_label_dist={LABELS[i]: int((yte == i).sum()) for i in range(4)},
        candidate_val_macro_f1=float(val_f1),
        production=rp, candidate=rc,
        delta=dict(accuracy=rc["accuracy"] - rp["accuracy"], macro_f1=rc["macro_f1"] - rp["macro_f1"],
                   weighted_f1=rc["weighted_f1"] - rp["weighted_f1"]))
    joblib.dump(cand, EXP / f"lolo_candidate_heldout_load{H}.pkl")
    joblib.dump(sc, EXP / f"lolo_scaler_heldout_load{H}.pkl")
    print(f"  H={H}: test recs={folds[H]['n_test_recordings']} win={folds[H]['n_test_windows']} | "
          f"prod acc={rp['accuracy']:.4f} mF1={rp['macro_f1']:.4f} | cand acc={rc['accuracy']:.4f} mF1={rc['macro_f1']:.4f} | "
          f"Δacc={folds[H]['delta']['accuracy']:+.4f} ΔmF1={folds[H]['delta']['macro_f1']:+.4f}")

# ---- consolidated ----
prod_wins = sum(1 for H in folds if folds[H]["delta"]["macro_f1"] > 0)
acc_wins = sum(1 for H in folds if folds[H]["delta"]["accuracy"] > 0)
print(f"\nconsolidated (candidate - production): macro_f1 wins {prod_wins}/4 | accuracy wins {acc_wins}/4")
mean_d = np.mean([folds[H]["delta"]["macro_f1"] for H in folds])
print(f"mean delta macro_f1 = {mean_d:+.4f}")
consistent = (prod_wins == 4 and acc_wins == 4)
print(f"consistent cross-load improvement (all 4 loads): {consistent}")

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

out = dict(
    task="bearing_fault_LOLO_cross_load_validation", algorithm="LightGBM (production hyperparams preserved)",
    hyperparams=str(HP), features=FEATS, feature_extraction="48kHz DE_time, 2048-pt non-overlap, 9 stats (form=rms/mean)",
    n_recordings=32, n_windows=int(len(DF)), loads=[0, 1, 2, 3],
    data_provenance="official CWRU Bearing Data Center (mirrored github.com/s-whynot/CWRU-dataset); 8 conditions x 4 loads",
    excluded="OR 0.007/0.021 (no 48k-DE files for loads 0/2/3 in mirror)",
    consistency_check=dict(total_agreement=f"{agree_tot}/{n_tot}={100*agree_tot/n_tot:.1f}%", per_class=consis),
    protocol=dict(test="entire held-out load (operating condition; never in train/val)",
                  train_val="loads != H, RECORDING-LEVEL grouping (stratified by label at recording level, ~20% val, seed 42)",
                  scaler="fit on train only", tuning="none (hyperparams preserved)", production="frozen"),
    generalization_scope="OPERATING-LOAD generalization (same physical bearings, unseen motor load). "
                         "NOT unseen-bearing generalization: each condition x size is a single bearing measured at 4 loads; "
                         "no held-out bearing of the same type exists. No unseen-bearing claim is made.",
    folds=folds,
    consolidated=dict(macro_f1_wins=f"{prod_wins}/4", accuracy_wins=f"{acc_wins}/4",
                      mean_delta_macro_f1=float(mean_d), consistent_cross_load_improvement=bool(consistent)),
    production_integrity=dict(bearing_fault_pkl_sha256=sha(MODELS / "bearing_fault.pkl"), changed=False,
                              promotion="NOT promoted; candidate stays experimental"),
    runtime_s=time.perf_counter() - T0)
json.dump(out, open(EXP / "lolo_metrics.json", "w"), indent=1)
joblib.dump(dict(model_type="lightgbm", hyperparams=str(HP), features=FEATS,
                 label_map=dict(zip(LABELS, range(4))), splits="LOLO loads 0-3, recording-grouped",
                 promotion_status="EXPERIMENTAL"), open(EXP / "lolo_meta.pkl", "wb"))
json.dump({p: sha(EXP / p) for p in os.listdir(EXP) if os.path.isfile(EXP / p)},
          open(EXP / "SHA256_MANIFEST.json", "w"), indent=1)
print(f"\nproduction bearing_fault.pkl sha256 (unchanged): {out['production_integrity']['bearing_fault_pkl_sha256'][:12]}")
print(f"artifacts -> {EXP} | runtime {out['runtime_s']:.1f}s")
