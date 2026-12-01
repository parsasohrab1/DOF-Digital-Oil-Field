#!/usr/bin/env python3 -I
"""Safely inspect DOF model metadata pickles WITHOUT unpickling/executing.
Uses pickletools.dis (disassembly only) and extracts algorithm/type strings.
Run: python -I inspect_model_metas.py <worktree>
"""
import pickletools, io, sys, glob, os

WORKTREE = sys.argv[1] if len(sys.argv) > 1 else "/home/z/my-project/dof-work"
META_DIR = os.path.join(WORKTREE, "ml", "models")

KEYS = ("model_type", "algorithm", "estimator", "model", "task", "target",
        "feature_names", "data_origin", "n_train", "n_test", "metrics",
        "random_forest", "gradient_boosting", "xgboost", "lightgbm",
        "ExtraTrees", "RandomForest", "IsolationForest", "XGB", "LGBM",
        "Keras", "LSTM", "LogisticRegression", " Ridge", "SVC", "MLP")

for p in sorted(glob.glob(os.path.join(META_DIR, "*_meta.pkl"))):
    name = os.path.basename(p)
    try:
        b = open(p, "rb").read()
        buf = io.StringIO()
        pickletools.dis(b, out=buf)
        txt = buf.getvalue()
    except Exception as e:
        print(f"\n=== {name} === ERROR: {e}")
        continue
    # Extract SHORT_BINUNICODE / UNICODE string literals
    strings = []
    for line in txt.splitlines():
        for tag in ("SHORT_BINUNICODE", "BINUNICODE", "UNICODE"):
            if tag in line:
                # value is the quoted tail after the opcode
                idx = line.find(tag)
                val = line[idx + len(tag):].strip()
                # strip leading length hex like '\x8c ' -- take after last space-ish
                # Actually format: "   85: \x8c     SHORT_BINUNICODE 'model_type'"
                q = line.find("'")
                if q != -1:
                    val = line[q:].strip()
                    val = eval(val) if val.startswith("'") and val.endswith("'") else val
                    strings.append(val)
    hits = [s for s in strings if any(k in str(s) for k in KEYS)]
    print(f"\n=== {name} ===")
    seen = set()
    for s in hits:
        if s not in seen:
            print(f"  {s}")
            seen.add(s)
