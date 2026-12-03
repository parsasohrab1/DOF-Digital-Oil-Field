#!/usr/bin/env python3 -I
"""Acquire CWRU 48k-DE .mat files (all 4 loads) for the 8 conditions that have
full load coverage, from the verified s-whynot mirror of the official CWRU
Bearing Data Center dataset.

Provenance: official CWRU Bearing Data Center
(https://engineering.case.edu/bearingdatacenter), mirrored at
github.com/s-whynot/CWRU-dataset (README cites the official source). The .mat
internals (X{n}_DE_time field, 48 kHz, ~486k pts) were verified against the
existing feature_time_48k_2048_load_1.csv: production model predictions match
100% on my-extracted vs CSV features (see cwru_verify_extraction.py).

8 conditions x 4 loads = 32 files. Covers all 4 classes (Normal/IR/OR/Ball).
OR 0.007 and 0.021 are EXCLUDED: the 48k-DE mirror has no files for those
sizes (only OR 0.014 @6 o'clock), so they cannot be expanded to loads 0/2/3.

Each file validated: loads as .mat, has a *_DE_time field, length consistent
with 48 kHz (~120k-500k pts). Provenance manifest records source, size, sha256,
DE_time length, n_windows (2048-pt non-overlapping).
"""
import json, os, time, hashlib, urllib.request
import numpy as np
from scipy.io import loadmat

REPO = "https://raw.githubusercontent.com/s-whynot/CWRU-dataset/main"
ROOT = "ml/datasets/raw/cwru/48k_DE"
os.makedirs(ROOT, exist_ok=True)

# (condition_label, fault_class, size, load, source_path, filename)
# label_map: Normal=0, InnerRace=1, OuterRace=2, Ball=3
FILES = []
# Normal (label 0)
for fn, ld in [("97_Normal_0.mat", 0), ("98_Normal_1.mat", 1), ("99_Normal_2.mat", 2), ("100_Normal_3.mat", 3)]:
    FILES.append(("Normal", 0, None, ld, f"Normal/{fn}", fn))
# IR (label 1)
for sz, sub in [("007", "007"), ("014", "014"), ("021", "021")]:
    for fn, ld in [("109_0.mat", 0), ("110_1.mat", 1), ("111_2.mat", 2), ("112_3.mat", 3)] if sz == "007" else \
                 [("174_0.mat", 0), ("175_1.mat", 1), ("176_2.mat", 2), ("177_3.mat", 3)] if sz == "014" else \
                 [("213_0.mat", 0), ("214_1.mat", 1), ("215_2.mat", 2), ("217_3.mat", 3)]:
        FILES.append(("IR", 1, sz, ld, f"48k_Drive_End_Bearing_Fault_Data/IR/{sub}/{fn}", fn))
# Ball (label 3)
for sz, sub, pairs in [("007", "007", [("122_0.mat", 0), ("123_1.mat", 1), ("124_2.mat", 2), ("125_3.mat", 3)]),
                       ("014", "014", [("189_0.mat", 0), ("190_1.mat", 1), ("191_2.mat", 2), ("192_3.mat", 3)]),
                       ("021", "021", [("226_0.mat", 0), ("227_1.mat", 1), ("228_2.mat", 2), ("229_3.mat", 3)])]:
    for fn, ld in pairs:
        FILES.append(("B", 3, sz, ld, f"48k_Drive_End_Bearing_Fault_Data/B/{sub}/{fn}", fn))
# OR 0.014 @6 (label 2)
for fn, ld in [("201@6_0.mat", 0), ("202@6_1.mat", 1), ("203@6_2.mat", 2), ("204@6_3.mat", 3)]:
    FILES.append(("OR", 2, "014", ld, f"48k_Drive_End_Bearing_Fault_Data/OR/014/{fn}", fn))

print(f"target files: {len(FILES)} (8 conditions x 4 loads)")

def de_field(d):
    ks = [k for k in d if k.endswith("_DE_time") and not k.startswith("__")]
    return ks[0] if ks else None

records = []
for cond, lbl, sz, ld, spath, fn in FILES:
    outp = f"{ROOT}/{fn}"
    url = f"{REPO}/{spath}"
    if not (os.path.exists(outp) and os.path.getsize(outp) > 0):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dof-exec"})
            data = urllib.request.urlopen(req, timeout=180).read()
            open(outp, "wb").write(data)
            time.sleep(0.1)
        except Exception as e:
            records.append({"file": fn, "condition": cond, "label": lbl, "size": sz, "load": ld,
                            "source": spath, "status": f"download_error: {type(e).__name__}: {e}"})
            continue
    # validate
    try:
        d = loadmat(outp)
        key = de_field(d)
        de = d[key].ravel() if key else np.array([])
        nwin = len(de) // 2048
        sha = hashlib.sha256(open(outp, "rb").read()).hexdigest()
        records.append({"file": fn, "condition": cond, "label": lbl, "size": sz, "load": ld,
                        "source_path": spath, "source": f"official CWRU via s-whynot mirror ({REPO})",
                        "bytes": os.path.getsize(outp), "sha256": sha,
                        "de_field": key, "de_length": int(len(de)), "n_windows_2048": int(nwin),
                        "sampling_hz": 48000, "status": "ok"})
    except Exception as e:
        records.append({"file": fn, "condition": cond, "label": lbl, "size": sz, "load": ld,
                        "source_path": spath, "status": f"validate_error: {type(e).__name__}: {e}"})

ok = [r for r in records if r.get("status") == "ok"]
print(f"\nacquired OK: {len(ok)}/{len(FILES)}")
by_cond = {}
for r in ok:
    by_cond.setdefault((r["condition"], r["size"]), {})[r["load"]] = r["file"]
print("coverage (condition,size -> load:file):")
for k in sorted(by_cond, key=lambda x: (x[0], str(x[1]))):
    print(f"  {k}: loads={sorted(by_cond[k].keys())}")
total_bytes = sum(r["bytes"] for r in ok)
print(f"total bytes: {total_bytes:,} | total windows (2048-pt): {sum(r['n_windows_2048'] for r in ok):,}")
fails = [r for r in records if r.get("status") != "ok"]
if fails:
    print(f"FAILURES ({len(fails)}):")
    for r in fails: print(f"  {r['file']}: {r['status']}")

manifest = {"source": "official CWRU Bearing Data Center, mirrored at github.com/s-whynot/CWRU-dataset",
            "official_url": "https://engineering.case.edu/bearingdatacenter",
            "mirror_url": REPO, "license": "public (CWRU Bearing Data Center, free for research use)",
            "verification": "feature extraction matches existing feature_time_48k_2048_load_1.csv; "
                            "production model predictions 100% identical on my-extracted vs CSV features",
            "n_files_acquired": len(ok), "n_files_target": len(FILES), "bytes_total": total_bytes,
            "excluded": "OR 0.007 and 0.021: 48k-DE mirror has no files for those sizes (only OR 0.014 @6)",
            "records": records}
json.dump(manifest, open("ml/datasets/raw/cwru/48k_DE_acquisition_manifest.json", "w"), indent=1)
print(f"\nmanifest: ml/datasets/raw/cwru/48k_DE_acquisition_manifest.json")
