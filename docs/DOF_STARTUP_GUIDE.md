# DOF Startup Guide — Native (no-docker) Execution

Verified startup procedure for the DOF/OGIM product on a Linux host **without Docker** (no Kafka/Postgres/Timescale required for the demo stack). All commands below were executed and validated on 2026-12-02 (Python 3.12.16, Node v24.22.3, npm 11.19.1).

## 1. Required runtimes

| Runtime | Verified version | Used by |
|---|---|---|
| Python | 3.12.16 | auth-service, ml-inference-service, api-gateway |
| Node.js + npm | v24.22.3 / 11.19.1 | frontend (`frontend/web`, Vite + React 18 + TS) |
| Docker | **not required** for the demo stack | (repo also ships docker-compose files for the full 15-service topology) |

## 2. Environment preparation

Set these before starting services (all non-secret defaults; no credentials required):

```bash
export PYTHONPATH=/path/to/dof/backend          # lets services import the shared/ package
export OTEL_SDK_DISABLED=true                   # no OpenTelemetry collector in demo
export ENVIRONMENT=development                  # enables ensure_dev_tables() auto-create
export AUTO_CREATE_TABLES=true
export DATABASE_URL="sqlite:////path/to/dof/backend/dof_demo_dev.db"   # sqlite fallback (no postgres)
export AUTH_SERVICE_URL="http://127.0.0.1:8001" # gateway upstreams
export ML_INFERENCE_SERVICE_URL="http://127.0.0.1:8003"
```

Environment variables referenced by `backend/shared/config.py` (status in demo): `DATABASE_URL` (overridden → sqlite), `TIMESCALE_URL` (default; engine creation OK, table auto-create warns and continues), `REDIS_URL` (absent → in-memory fallbacks after the ping-guard fix), `MODEL_STORAGE_PATH` (default `/app/models` missing → service falls back to committed repo artifacts in `ml/models/`), `SECRET_KEY`/`DEFAULT_SECRET_KEY` (dev default used; **must be replaced in production**), `OTEL_EXPORTER_OTLP_ENDPOINT` (empty → tracing disabled).

## 3. Dependency installation

Python (installed into the active environment; versions are the sandbox-compatible resolution of the repo pins):

```bash
python -m pip install fastapi uvicorn[standard] pydantic pydantic-settings numpy scikit-learn \
    joblib pandas prometheus-client PyJWT "passlib[bcrypt]" bcrypt "python-jose[cryptography]" \
    pyotp python-multipart sqlalchemy==2.0.23 psycopg2-binary==2.9.9 email-validator qrcode \
    opentelemetry-sdk opentelemetry-exporter-otlp \
    opentelemetry-instrumentation-fastapi opentelemetry-instrumentation-httpx \
    opentelemetry-instrumentation-requests confluent-kafka==2.3.0 fastavro opcua==0.98.13 \
    mlflow tensorflow-cpu httpx pytest
```

Notes:
- `tensorflow` is pinned `2.15.0` in `backend/ml-inference-service/requirements.txt`, but no cp312 wheel exists for 2.15; `tensorflow-cpu` 2.22.0 was installed (same `tensorflow` import name, CPU-only). LSTM artifact loading and `/forecast` require it.
- `fastavro` and `opcua==0.98.13` are required transitively by `confluent_kafka.schema_registry` and `shared/opcua_client.py` respectively.
- `psycopg2-binary` is required because `backend/shared/database.py` creates the Timescale engine at import time (no connection is attempted unless used).

Frontend:

```bash
cd frontend/web
npm install
```

## 4. Seed the demo admin (development only)

Credentials mirror the repo's own test fixtures (`backend/tests/conftest.py`): **admin / adminpass123**, role `system_admin`. Isolated sqlite dev DB only.

```bash
python - <<'PY'
import os
os.environ.setdefault("DATABASE_URL", "sqlite:////path/to/dof/backend/dof_demo_dev.db")
import sys; sys.path.insert(0, "/path/to/dof/backend")
from shared.database import SessionLocal
from shared.models import User
from shared.security import get_password_hash
db = SessionLocal()
if not db.query(User).filter(User.username == "admin").first():
    db.add(User(username="admin", email="admin@example.com",
                hashed_password=get_password_hash("adminpass123"),
                role="system_admin", disabled=False))
    db.commit()
print("dev admin ready")
PY
```

## 5. Service startup (dependency order)

| Order | Service | Command (from `backend/<service>/`) | Port | Health check |
|---|---|---|---|---|
| 1 | auth-service | `python -m uvicorn main:app --host 127.0.0.1 --port 8001` | 8001 | `GET /health` → 200 `{"status": "healthy", "service": "auth-service"}` |
| 2 | ml-inference-service | `python -m uvicorn main:app --host 127.0.0.1 --port 8003` | 8003 | `GET /health` → 200 `{"status": "healthy"}`; startup log must show `Model load results: {'anomaly-detection': True, 'failure-prediction': True, 'time-series-forecast': True}` |
| 3 | api-gateway | `python -m uvicorn main:app --host 127.0.0.1 --port 8000` | 8000 | `GET /health` → 200 `{"status": "healthy"}` |
| 4 | frontend | from `frontend/web`: `npm run dev:offline` (or `npm run build && npm run preview:offline`) | 3000 | `GET /` → 200 |

Backend proxies: the Vite dev server forwards `/api/*` to the gateway (`vite.config.ts proxy`), the gateway routes `/api/auth/*` → 8001 and `/api/ml-inference/*` → 8003 with JWT enforcement.

## 6. Frontend login token

The web portal has no login page by design; it reads the JWT from `localStorage.access_token`. For backend-connected operation, obtain a token and inject it (e.g., browser console):

```js
localStorage.setItem("access_token", "<access_token from POST /api/auth/token>")
```

Without a token the portal runs in offline mode ("زنده آفلاین") with local data — a supported mode, but backend-backed pages will show fallback data.

## 7. Shutdown

Stop the uvicorn processes (PIDs recorded by the launcher script) and the Vite process: `kill <pids>`.

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: shared` | PYTHONPATH missing | export PYTHONPATH to `backend/` |
| auth `/token` → 500 with `redis.exceptions.ConnectionError` | Redis absent, old code | apply the ping-guard fix in `shared/{token_store,security_alerts,rate_limiter,advanced_rate_limiter}.py` (committed in this branch) |
| ml-inference fails to import `advanced_lstm_model` (NameError `Model`) | TF absent with eager annotations | apply the `from __future__ import annotations` fix (committed) |
| `/forecast` → 500 `MinMaxScaler is not defined` | sklearn imports inside the TF try-block | apply the import relocation fix (committed) |
| `Model load results: {...'time-series-forecast': False}` | tensorflow not installed | `pip install tensorflow-cpu` |
| pytest collection errors (`confluent_kafka`, `fastavro`, `opcua`) | missing declared deps | install per §3 |
| frontend 401 on `/api/...` | no/invalid token in localStorage | inject a real JWT (§6) |
