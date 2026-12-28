# DOF maturity level 5 — public-data validation

Reproducible anomaly-screening study for **DOF – Digital Oil Field** on real public production streams.

## Datasets (mutex vs iLift / OGIM / declinecal)

| Role | Source | Licence | Notes |
|------|--------|---------|-------|
| Primary | NSTA UKCS PPRS field monthly production | OGL v3.0 | Not Volve / NOD / 3W |
| External | EIA crude oil field production by PAD/state | US public domain | Jurisdictional aggregates |

Checksums and download timestamps: `data/download_manifest.json`.

## One command

```bash
bash validation/run_maturity5.sh
```

This downloads public data, builds features, writes `results.json` + `figures/`, and runs pytest.

## Headline metrics (from executed `results.json`)

See repository root README section **Maturity level 5 evidence** and `validation/results.json`.
