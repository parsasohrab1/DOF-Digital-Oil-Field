#!/usr/bin/env python3 -I
"""Verify CWRU .mat feature extraction matches the existing feature_time_48k_2048_load_1.csv.

Downloads 110_1.mat (IR 0.007", load 1, 48k DE) from the s-whynot mirror, inspects
its internal structure (DE_time channel, length, sampling), extracts the 9
time-domain features over 2048-pt windows, and compares to the existing
cwru_bearing_clean.csv IR_007_1 rows. If the values match, the extraction
methodology is consistent with the existing pipeline and loads 0/2/3 can be
extracted the same way. If not, the precise incompatibility is reported.
"""
import json, os, urllib.request
import numpy as np
import pandas as pd
from scipy.io import loadmat
from scipy.stats import skew, kurtosis

REPO = "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/main"
RAW = "ml/datasets/raw/cwru/48k_DE"
os.makedirs(RAW, exist_ok=True)

def feat_block(x):
    """9 time-domain stats over a 2048-pt block (matches existing feature names)."""
    x = np.asarray(x, dtype=np.float64)
    mx, mn = float(x.max()), float(x.min())
    mean = float(x.mean())
    sd = float(x.std())              # population std (ddof=0)
    rms = float(np.sqrt(np.mean(x ** 2)))
    sk = float(skew(x, bias=True))
    kt = float(kurtosis(x, fisher=True, bias=True))   # excess kurtosis
    crest = float(np.max(np.abs(x)) / rms)
    form = float(rms / mean)         # FIX: existing pipeline uses rms/signed-mean (verified: 0.28122/0.021=13.39)
    return [mx, mn, mean, sd, rms, sk, kt, crest, form]

def de_time_field(d):
    keys = [k for k in d if k.endswith("_DE_time") and not k.startswith("__")]
    return keys[0] if keys else None

# download 110_1.mat (IR 0.007", load 1)
fn = "110_1.mat"
url = f"{REPO}/48k_Drive_End_Bearing_Fault_Data/IR/007/{fn}"
outp = f"{RAW}/{fn}"
if not os.path.exists(outp):
    req = urllib.request.Request(url, headers={"User-Agent": "dof-exec"})
    open(outp, "wb").write(urllib.request.urlopen(req, timeout=120).read())
    print(f"downloaded {fn}: {os.path.getsize(outp)}B")
else:
    print(f"reuse {fn}: {os.path.getsize(outp)}B")

d = loadmat(outp)
print("\n.mat fields:", [k for k in d if not k.startswith("__")])
key = de_time_field(d)
print(f"DE field: {key}")
de = d[key].ravel()
print(f"DE_time length: {len(de)}  (at 48kHz -> {len(de)/48000:.2f}s)")
# also check RPM / FE / BA presence
for k in d:
    if not k.startswith("__"):
        v = d[k]
        print(f"  field {k}: shape={getattr(v,'shape',None)} dtype={getattr(v,'dtype',None)}")

# existing CSV IR_007_1 rows
df_csv = pd.read_csv("ml/datasets/cleaned/cwru_bearing_clean.csv")
feats = ["max","min","mean","sd","rms","skewness","kurtosis","crest","form"]
ref = df_csv[df_csv["fault"] == "IR_007_1"][feats].reset_index(drop=True)
print(f"\nexisting CSV IR_007_1 rows: {len(ref)}  (expected windows per condition = 230)")
print("first ref row:", ref.iloc[0].round(5).tolist())

# extract 2048-pt NON-overlapping windows from start
n = len(de); W = 2048
nwin_nonoverlap = n // W
ext_non = np.array([feat_block(de[i*W:(i+1)*W]) for i in range(nwin_nonoverlap)])
print(f"\nnon-overlapping 2048-pt windows from {n} pts: {nwin_nonoverlap}")
print("first extracted row:", np.round(ext_non[0], 5).tolist())

# also try overlapping (50% = stride 1024) to see if 230 windows come from overlap
stride_half = W // 2
nwin_half = (n - W) // stride_half + 1
print(f"50%-overlap windows (stride 1024): {nwin_half}")
# what stride gives exactly 230 windows?
if len(ref) > 0:
    need = len(ref)
    stride_for_need = (n - W) // (need - 1) if need > 1 else W
    print(f"stride yielding exactly {need} windows: {stride_for_need} (overlap={W-stride_for_need}/{W}={100*(W-stride_for_need)/W:.0f}%)")

# compare first ref row to first non-overlap extracted row
print("\n=== match check (first 5 windows, form fixed) ===")
for w in range(5):
    diff = np.abs(ext_non[w] - ref.iloc[w].values)
    print(f"  win{w}: max_abs_diff={float(diff.max()):.6f}  form(ref={ref.iloc[w]['form']:.4f} ext={ext_non[w][8]:.4f})  kt(ref={ref.iloc[w]['kurtosis']:.4f} ext={ext_non[w][6]:.4f})")

# kurtosis variant sweep on window 0
print("\n=== kurtosis variant sweep (window 0) ===")
x0 = de[:W]
import scipy.stats as st
for bias in (True, False):
    for fisher in (True, False):
        v = st.kurtosis(x0, fisher=fisher, bias=bias)
        print(f"  fisher={fisher} bias={bias}: {v:.5f}  (ref={ref.iloc[0]['kurtosis']:.5f})")

# DEFINITIVE check: production model predictions on CSV IR_007_1 vs my-extracted IR_007_1
print("\n=== DEFINITIVE: production model prediction consistency ===")
import joblib
iso = joblib.load("ml/models/bearing_fault.pkl")
sc = joblib.load("ml/models/bearing_fault_scaler.pkl")
feats = ["max","min","mean","sd","rms","skewness","kurtosis","crest","form"]
X_csv = df_csv[df_csv["fault"]=="IR_007_1"][feats].values
pred_csv = iso.predict(sc.transform(X_csv))
# my-extracted: take first 230 non-overlap windows (same count as CSV) for direct comparison
ext230 = ext_non[:230]
pred_ext = iso.predict(sc.transform(ext230))
agree = int((pred_csv == pred_ext).sum())
print(f"  CSV IR_007_1: {len(X_csv)} windows, predictions dist={np.bincount(pred_csv, minlength=4).tolist()}")
print(f"  ext IR_007_1 (first 230): {len(ext230)} windows, predictions dist={np.bincount(pred_ext, minlength=4).tolist()}")
print(f"  prediction agreement: {agree}/{len(pred_csv)} = {100*agree/len(pred_csv):.1f}%")
print(f"  true label (IR_007_1 = InnerRace = 1)")
# feature-space distance between CSV and extracted (mean abs rel diff per feature)
md = np.abs(ext230 - X_csv) / (np.abs(X_csv) + 1e-9)
print(f"  mean rel diff per feature: {np.round(md.mean(axis=0),4).tolist()}")

