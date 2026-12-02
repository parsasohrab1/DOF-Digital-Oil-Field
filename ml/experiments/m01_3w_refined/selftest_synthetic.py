#!/usr/bin/env python3 -I
"""Logic self-test for dof_m01_3w_refined on synthetic parquet data in /tmp.
Validates windowing, featurize wiring, split construction, evaluate() shapes.
NO real data involved; nothing written to the repo."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "/home/z/my-project/dof-exec/scripts/dof-realdata")
import dof_m01_3w_refined as E  # noqa: E402

tmp = Path("/tmp/m01_selftest/3w_raw/observations")
tmp.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(0)
man = []
# 10 normal instances (wells 1,2) + 3 anomaly (classes 4,8,9 across wells 10,19)
specs = [(f"WELL-0000{1 if i < 8 else 2}_2026010{i:02d}000000", 1 if i < 8 else 2, 0)
         for i in range(10)]
specs += [("WELL-00019_20260101000000", 19, 4), ("WELL-00019_20260102000000", 19, 8),
          ("WELL-00010_20260101000000", 10, 9)]
for k, (iid, well, ec) in enumerate(specs):
    n = 900
    idx = pd.date_range("2026-01-01", periods=n, freq="1s")
    df = pd.DataFrame({"timestamp": idx,
                       "P-PDG": rng.normal(10, 0.5, n).cumsum() * 0.01 + 10,
                       "T-TPT": rng.normal(80, 2, n),
                       "ESTADO-W1": rng.integers(0, 2, n).astype(float)})
    df["class"] = 0.0
    if ec != 0:  # inject anomaly signature in the middle third
        a, b = n // 3, 2 * n // 3
        df.iloc[a:b, df.columns.get_loc("P-PDG")] += rng.normal(0, 3, b - a).cumsum()
        df.iloc[a:b, df.columns.get_loc("class")] = float(ec)
    f = f"SYN-{k}.parquet"
    df.to_parquet(tmp / f)
    man.append({"instance_id": iid, "well_id": well, "event_class": ec, "file": f,
                "sha256": "0" * 64, "bytes": 0, "n_rows_cat": n,
                "source_url": "synthetic://selftest"})

# monkey-patch paths to the synthetic fixture
E.OBS = tmp
E.RAW = tmp.parent
json.dump(man, open(tmp.parent / "observations_manifest.json", "w"))

rows = E.build_windows()
print("windows built:", len(rows))
assert len(rows) > 0
assert all(r["delay_s"] >= 0 for r in rows)
assert all(r["win_start_offset_s"] >= E.CTX for r in rows)  # full-context only
lbl = sum(r["label"] for r in rows)
print("anomaly windows:", lbl, "normal:", len(rows) - lbl)

DF = pd.DataFrame([{k: r[k] for k in ("instance", "well_id", "event_class", "label",
                                      "win_start_offset_s", "delay_s")} for r in rows])
normal_insts = [m["instance_id"] for m in man if m["event_class"] == 0]
anom_insts = [m["instance_id"] for m in man if m["event_class"] != 0]
tr_n = DF.index[DF.instance.isin(normal_insts[:8]) & (DF.label == 0)].values
va_n = DF.index[DF.instance.isin(normal_insts[8:10]) & (DF.label == 0)].values
va_a = DF.index[DF.instance.isin([anom_insts[0]]) & (DF.label == 1)].values
te = DF.index[DF.instance.isin(anom_insts[1:])].values
print(f"splits: tr={len(tr_n)} va_n={len(va_n)} va_a={len(va_a)} te={len(te)}")

X, names = E.featurize(rows, "f60_300_est")
print(f"f60_300_est dim={len(names)} (incl. estado: "
      f"{sum(1 for n in names if 'on_frac300' in n or 'trans300' in n)})")
assert not np.isnan(X).any()
sc = E.StandardScaler().fit(X[tr_n])
iso = E.IsolationForest(n_estimators=200, contamination="auto", random_state=42, n_jobs=-1)
iso.fit(sc.transform(X[tr_n]))
thr = float(np.quantile(iso.decision_function(sc.transform(X[va_n])), 0.05))
res = E.evaluate(iso.decision_function(sc.transform(X[te])), thr,
                 DF.iloc[te].reset_index(drop=True), None)
print("eval keys:", sorted(res.keys()))
print("test metrics:", {k: res[k] for k in ("precision", "recall", "f1",
                                            "false_alarm_rate", "instances_detected",
                                            "instances_total")})
print("per_well:", res["per_well"], "| per_class:", res["per_class"])
print("SELF-TEST OK")
