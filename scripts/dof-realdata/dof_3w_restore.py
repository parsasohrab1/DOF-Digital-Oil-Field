#!/usr/bin/env python3 -I
"""M-01 mission: restore the verified Petrobras 3W observation files.

The committed observations_manifest.json pins sha256+bytes+source_url for all 24
instances. The raw parquets were absent from this environment (previous external
checkout lost to sandbox recycling), so this script re-acquires the SAME verified
files and rejects any byte mismatch. Downloads only files whose SHA does not
already verify. Also completes production-integrity preflight hashing.
"""
import hashlib
import json
import os
import sys
import time
import urllib.request

RAW = "/home/z/my-project/dof-exec/ml/datasets/external/3w_raw"
OBS = f"{RAW}/observations"
os.makedirs(OBS, exist_ok=True)


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


man = json.load(open(f"{RAW}/observations_manifest.json"))
print(f"manifest instances: {len(man)}", flush=True)


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


MAX_ROUNDS = 8          # global retry rounds (10 min sleep between rounds)
t0 = time.time()
fixed = 0
failed = []
for rnd in range(1, MAX_ROUNDS + 1):
    pending = [m for m in man
               if not (os.path.exists(f"{OBS}/{m['file']}")
                       and sha256(f"{OBS}/{m['file']}") == m["sha256"])]
    print(f"round {rnd}/{MAX_ROUNDS}: {len(pending)} files pending", flush=True)
    if not pending:
        break
    still = []
    for m in pending:
        path = f"{OBS}/{m['file']}"
        try:
            urllib.request.urlretrieve(m["source_url"], path)
            got = sha256(path)
            if got != m["sha256"] or os.path.getsize(path) != m["bytes"]:
                os.remove(path)
                still.append(m["file"])
                print(f"  SHA/size MISMATCH {m['file']}", flush=True)
            else:
                fixed += 1
        except Exception as exc:  # noqa: BLE001
            still.append(m["file"])
            print(f"  {m['file']}: {exc}", flush=True)
    failed = still
    if not failed:
        break
    if rnd < MAX_ROUNDS:
        print(f"  sleeping 600s before next round ({len(failed)} still pending)", flush=True)
        time.sleep(600)
dt = time.time() - t0
ok = len(man) - len(failed)
print(f"restored={fixed} ok_total={ok}/{len(man)} failed={len(failed)} in {dt:.1f}s", flush=True)
for f in failed:
    print("  FAILED:", f, flush=True)
if failed:
    sys.exit(1)

# full re-verification pass
bad = []
for m in man:
    p = f"{OBS}/{m['file']}"
    if not (os.path.exists(p) and sha256(p) == m["sha256"] and os.path.getsize(p) == m["bytes"]):
        bad.append(m["file"])
print(f"FINAL VERIFICATION: {'ALL 24 FILES VERIFIED (sha256+bytes)' if not bad else f'BAD: {bad}'}")

# per-instance row counts + class composition (real data ground truth)
import pandas as pd  # noqa: E402

rows = []
for m in man:
    df = pd.read_parquet(f"{OBS}/{m['file']}")
    n = len(df)
    n_anom_rows = int((df["class"].fillna(-1) != 0).sum())
    rows.append((m["instance_id"], m["well_id"], m["event_class"], n, n_anom_rows,
                 m["bytes"], m["sha256"][:16]))
print(f"{'instance':34s} {'well':>4s} {'ec':>2s} {'rows':>7s} {'anom_rows':>9s} {'bytes':>9s} sha16")
for r in rows:
    print(f"{r[0]:34s} {r[1]:4d} {r[2]:2d} {r[3]:7d} {r[4]:9d} {r[5]:9d} {r[6]}")
tot = sum(r[3] for r in rows)
anom_rows = sum(r[4] for r in rows)
print(f"TOTAL rows={tot} anomaly_rows={anom_rows} ({anom_rows/tot*100:.2f}%)")
json.dump({"verified": True, "n_instances": len(man),
           "rows": tot, "anomaly_rows": anom_rows,
           "instances": [{"instance_id": r[0], "well_id": r[1], "event_class": r[2],
                          "n_rows": r[3], "n_anom_rows": r[4], "sha256_prefix": r[6]}
                         for r in rows]},
          open(f"{RAW}/restore_verification.json", "w"), indent=1)
print("saved restore_verification.json")
