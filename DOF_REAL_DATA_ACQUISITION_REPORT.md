# DOF Real-Data Acquisition Report

**Date:** 2026-12-01 · **Acquisition agent:** execution agent · **Basis commit:** `7028dbd`

## 1. Acquired datasets (this session)

### A. Petrobras 3W (real oilfield anomaly data)
- **Official source:** https://github.com/petrobras/3w (CC BY 4.0 data / Apache 2.0 code)
- **Acquired via:** petrodb.ocortez.com mirror → HuggingFace `oskrgab/petrodb`
- **Selective acquisition (per task requirement):** downloaded the 103 kB `instances.parquet` catalog first, filtered to `well_kind='real'`, then downloaded only the observation parquet files needed (24 real instances). No bulk 2.4 GB download.
- **Real/simulated/drawn separation:** the `well_kind` column tags every instance. Catalog counts: real=1,119; simulated=1,089; drawn=20. **Only `real` instances used** for primary validation.
- **Subset selected (24 real instances):** normal (event_class 0) from wells 1,2 (12 instances) + anomaly event_class 4 (6), 8 (3), 9 (3).
- **Catalog files (SHA-256 verified):**
  - `event_types.parquet` — sha256 `66c83962…` — 1,464 B
  - `wells.parquet` — sha256 `e4ce35ee…` — 1,932 B
  - `instances.parquet` — sha256 `3aa80296…` — 102,842 B
  - `observations/_files.json` — sha256 `19875470…` — 106,917 B
- **Observation files:** 24 parquet files, each SHA-256 verified in `ml/datasets/external/3w_raw/observations_manifest.json`. Total ~37 MB.
- **Observation schema (33 cols):** ABER-CKGL/CKP (choke %), ESTADO-* (valve states), P-ANULAR/P-PDG/P-TPT/PT-P (pressures, Pa), QBS/QGL (flows, m³/s), T-TPT/T-PDG (temps, °C), `class` (0=normal, event_class=steady anomaly, NaN=warmup), `timestamp`, `instance_id`, `well_id`, `well_kind`.
- **Cleaned rows:** 1,098,524 raw → 907,512 labeled+clean (after dropping warmup NaN-class rows, per-instance ffill/bfill, dropna on well-populated features).
- **Provenance:** Real measured oilfield well observations (Petrobras 3W, 2012-2018). NOT simulated, NOT drawn.

### B. Volve production (real oilfield production data)
- **Official source:** https://www.equinor.com/energy/volve-data-sharing (CC BY 4.0)
- **Acquired via:** petrodb.ocortez.com → HuggingFace `oskrgab/petrodb`
- **Files (SHA-256 verified):**
  - `daily_production.parquet` — sha256 `7d77c002…` — 874,657 B — 15,634 rows × 18 cols, 7 wells, 2007-09-01 → 2016-12-01
  - `monthly_production.parquet` — sha256 `5796b058…` — 18,230 B
- **Schema:** date, npd_wellbore_code, on_stream_hours, avg_downhole_pressure, avg_dp_tubing, avg_annulus_pressure, avg_wellhead_pressure, avg_downhole_temperature, avg_wellhead_temperature, avg_choke_size_percent, oil_volume, gas_volume, water_volume, flow_kind, well_type (OP/WI), …
- **Cleaned (OP producers only):** 15,634 raw → 7,862 producing-days (5 OP wells: 5351, 5599, 7078, 7289, 7405). Shut-in days and zero-production rows dropped.
- **Provenance:** Real historical measured oilfield production (Equinor Volve). NOT live.

### C. MetroPT-3
- **Status:** BLOCKED. Industrial compressor dataset (NOT oilfield); the previous partial archive (~51 MB of 218 MB) was lost to a sandbox recycle, and the UCI server ignores HTTP Range (verified earlier), so resumption is impossible. No compatible existing DOF model (it is not oilfield sensor/production/ESP/bearing data). Per task instruction, not pursued further; existing scripts/reports preserved.

## 2. Acquisition rules honored
- No fabricated data; no synthetic substitution.
- Real observations used for primary real-world metrics; simulated/drawn 3W records excluded.
- Source datasets kept immutable under `ml/datasets/external/`; processed datasets saved separately under `ml/datasets/cleaned/`.
- Every transformation documented in per-dataset manifests (`volve_dataset_manifest.json`, `dof3w_dataset_manifest.json`).
- SHA-256 recorded for every raw file.

## 3. Dataset manifests
- `ml/datasets/cleaned/volve_dataset_manifest.json`
- `ml/datasets/cleaned/dof3w_dataset_manifest.json`
- `ml/datasets/external/3w_raw/observations_manifest.json` (per-file SHA-256 + provenance)
