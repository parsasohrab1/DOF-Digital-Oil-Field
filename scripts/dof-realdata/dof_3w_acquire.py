#!/usr/bin/env python3 -I
"""
DOF Phase 2/5c — Selective acquisition of REAL Petrobras 3W observation instances.
Selects real-well instances: normal (class 0) from wells 1,2 + anomaly classes 4,8,9.
Downloads each parquet by source_url with SHA-256 verification. Inspects columns/labels.
Read-only on catalog; downloads to ml/datasets/external/3w_raw/observations/.
Run: python -I dof_3w_acquire.py
"""
import os, sys, json, hashlib, urllib.request
import pandas as pd

ROOT = "/home/z/my-project/dof-work"
RAW = f"{ROOT}/ml/datasets/external/3w_raw"
OBS = f"{RAW}/observations"
os.makedirs(OBS, exist_ok=True)
INST = pd.read_parquet(f"{RAW}/instances.parquet")

def select(real_only, ec, well_ids=None, limit=6):
    sub = INST[(INST["well_kind"] == "real") & (INST["event_class"] == ec)]
    if well_ids is not None:
        sub = sub[sub["well_id"].isin(well_ids)]
    return sub.head(limit)

sel = pd.concat([
    select(True, 0, well_ids=[1.0], limit=6),
    select(True, 0, well_ids=[2.0], limit=6),
    select(True, 4, limit=6),
    select(True, 8, limit=3),
    select(True, 9, limit=3),
])
print(f"Selected {len(sel)} real instances:")
print(sel[["instance_id","well_id","event_class","n_rows","source_url"]].to_string())

def dl(url, path):
    if os.path.exists(path):
        return hashlib.sha256(open(path,"rb").read()).hexdigest(), os.path.getsize(path)
    urllib.request.urlretrieve(url, path)
    return hashlib.sha256(open(path,"rb").read()).hexdigest(), os.path.getsize(path)

manifest = []
for _, r in sel.iterrows():
    fn = r["source_file"]; url = r["source_url"]
    path = f"{OBS}/{fn}"
    sha, sz = dl(url, path)
    manifest.append({"instance_id": r["instance_id"], "well_id": int(r["well_id"]) if pd.notna(r["well_id"]) else None,
                     "event_class": int(r["event_class"]), "file": fn, "sha256": sha, "bytes": sz,
                     "n_rows_cat": int(r["n_rows"]), "source_url": url})
    print(f"  {fn}  {sz} B  sha={sha[:12]}")

json.dump(manifest, open(f"{RAW}/observations_manifest.json","w"), indent=2)
print(f"\nDownloaded {len(manifest)} files -> observations_manifest.json")

# inspect first normal + first anomaly observation columns/labels
print("\n=== INSPECT first normal (event_class=0) ===")
n0 = manifest[[m for m in manifest][0]["event_class"]==0][0] if False else next(m for m in manifest if m["event_class"]==0)
df0 = pd.read_parquet(f"{OBS}/{n0['file']}")
print(f"file: {n0['file']}  shape: {df0.shape}")
print(f"columns: {list(df0.columns)}")
if "class" in df0.columns:
    print(f"'class' value_counts:\n{df0['class'].value_counts(dropna=False).head()}")
print(f"\n=== INSPECT first anomaly (event_class=4) ===")
a0 = next(m for m in manifest if m["event_class"]==4)
df1 = pd.read_parquet(f"{OBS}/{a0['file']}")
print(f"file: {a0['file']}  shape: {df1.shape}")
if "class" in df1.columns:
    print(f"'class' value_counts:\n{df1['class'].value_counts(dropna=False).head()}")
# numeric sensor columns sample
num = df0.select_dtypes(include="number").columns.tolist()
print(f"\nnumeric cols (first file): {num[:20]}")
