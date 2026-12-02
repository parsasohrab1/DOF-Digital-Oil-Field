# DOF Demonstration Guide — 10-Minute Product Demo

Target audience: Knowledge-Based Company evaluation team. Everything below was executed and verified on 2026-12-02 (evidence in `docs/reports/evidence/`). The demo shows the REAL product with REAL committed ML artifacts and REAL (laboratory/industrial-benchmark) data — no simulated results presented as operational data.

## 0. Presentation objective

Demonstrate that DOF (OGIM — هوشمندسازی میادین نفت و گاز، میدان دهلران) is an executable product: a React/Vite field-operations portal, a FastAPI microservice backend with JWT-secured API gateway, and working ML inference integration over three committed production model artifacts.

## 1. Prerequisites

- Startup guide (`docs/DOF_STARTUP_GUIDE.md`) completed: auth :8001, ml-inference :8003, gateway :8000, frontend :3000 all healthy; dev admin seeded.
- Browser available; a real JWT injected into `localStorage.access_token` (§6 of the startup guide) for backend-connected pages.

## 2. Exact startup sequence (rehearse once, ~2 min)

1. `bash` launcher (auth → ml → gateway), verify three `200 /health`.
2. `cd frontend/web && npm run dev:offline`.
3. Browser → `http://127.0.0.1:3000`.

## 3. Exact user workflow with expected outputs

| Minute | Action | Expected genuine output |
|---|---|---|
| 0–1 | Intro slide of architecture: Portal (:3000) → Gateway (:8000, JWT) → auth (:8001) / ML inference (:8003) → committed artifacts in `ml/models/` | (static) |
| 1–3 | Open dashboard `/` — KPIs for Dehloran Field (wells=16, field oil rate, water cut, active alerts), smart-operator panel, live/offline badge | Screenshot `01_dashboard.png` |
| 3–6 | Wells `/wells` (well list + status) and Alerts `/alerts` (alert workflow) | Screenshots `05_wells.png`, `06_alerts.png` |
| 6–8 | ML page `/ml-models` — shows **live backend registry state** (anomaly_detection / failure_prediction / time_series_forecast = "ready", loaded from committed artifacts); Predictive maintenance `/maintenance` — RUL list for 12 field equipment | Screenshots `03_ml_models_backend_connected.png`, `04_maintenance.png` |
| 8–9 | Live inference via API (terminal): login at `POST /api/auth/token`, then `POST /api/ml-inference/infer` (failure_prediction with the 7 ESP features) and `POST /api/ml-inference/forecast` (60-point pump series → 3-step forecast) | JSON responses printed; failure probability ≈ 0.014 for a Normal ESP row; derived confidence ≈ 0.795 |
| 9–10 | Test evidence: 214/214 backend pytest PASS, 100% coverage on security modules; limitations disclosure | (static) |

## 4. Data provenance (mandatory disclosure)

| Demo element | Dataset | Type |
|---|---|---|
| failure_prediction_v1 inference input | `ml/datasets/cleaned/esp_features_clean.csv` — 7 vibration features, 11 ESP devices | **Laboratory ESP data — NOT live oilfield data** |
| time_series_forecast_v1 input | `ml/datasets/cleaned/pump_forecast_series.csv` (from `pump_sensor_clean.csv.gz`, sensor_00) | Real industrial pump sensor series (benchmark), 10-min resampled |
| anomaly_detection_v1 input | same pump sensor dataset (`sensor_00…` schema) | Real industrial benchmark — not Dehloran live telemetry |
| Dashboard KPIs / wells / RUL list | frontend offline-live dataset (local demo data shipped in the portal) | Demo/visualization data — not field telemetry |

Known model-quality caveat (from the audited history): the random-split Macro-F1 0.884 for failure_prediction is inflated by device leakage; device-grouped Macro-F1 ≈ 0.61–0.72. The demo presents the integration, not scientific accuracy claims.

## 5. Known limitations (disclose during the demo)

1. No Docker in the demo environment → 2 of 15 services launched natively (auth, ml-inference) + gateway; Kafka/Postgres/Timescale-backed services (alert, data-ingestion, command-control, …) are not running; their UI pages show the offline fallback.
2. Redis absent → auth uses the code's documented in-memory fallback (single-process).
3. sqlite instead of Postgres/Timescale (dev auto-create tables) — fine for the demo; production must use Alembic migrations + Postgres.
4. The portal has no login page; tokens are injected into localStorage (production design).
5. ML model quality claims are limited by the device-leakage audit (see `DOF_M02_DEVICE_GENERALIZATION_EXPERIMENT.md`).

## 6. Recovery steps if a demonstration step fails

- Service down → re-run launcher section; check `run_logs/<service>.log`.
- Gateway 401 on frontend → re-inject fresh JWT (tokens expire).
- `/forecast` 503 → verify tensorflow installed and the startup log shows `time-series-forecast: True`; restart ml-inference.
- Vite port busy → `npm run dev:offline -- --port 3001` and use that URL.
