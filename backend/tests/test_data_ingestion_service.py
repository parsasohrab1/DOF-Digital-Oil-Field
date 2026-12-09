import importlib.util
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

MODULE_PATH = Path(__file__).resolve().parents[1] / "data-ingestion-service" / "main.py"
spec = importlib.util.spec_from_file_location(
    "data_ingestion_service_main", MODULE_PATH
)
data_ingestion_service_main = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(data_ingestion_service_main)

app = data_ingestion_service_main.app
require_ingest_read = data_ingestion_service_main.require_ingest_read
require_ingest_write = data_ingestion_service_main.require_ingest_write
require_ingest_admin = data_ingestion_service_main.require_ingest_admin

from shared.database import get_db, get_timescale_db
from shared.models import Tag


def override_get_db(test_db):
    def _override():
        try:
            yield test_db
        finally:
            pass

    return _override


def override_get_tsdb(test_db):
    def _override():
        try:
            yield test_db
        finally:
            pass

    return _override


@pytest.fixture
def client(test_db, test_user, admin_user, monkeypatch):
    app.dependency_overrides[get_db] = override_get_db(test_db)
    app.dependency_overrides[get_timescale_db] = override_get_tsdb(test_db)
    app.dependency_overrides[require_ingest_read] = lambda: {
        "sub": test_user.username,
        "role": test_user.role,
    }
    app.dependency_overrides[require_ingest_write] = lambda: {
        "sub": admin_user.username,
        "role": "data_engineer",
    }
    app.dependency_overrides[require_ingest_admin] = lambda: {
        "sub": admin_user.username,
        "role": admin_user.role,
    }
    monkeypatch.setattr(data_ingestion_service_main, "kafka_producer", None)
    monkeypatch.setattr(data_ingestion_service_main, "opcua_client", None)
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def sample_tag(test_db):
    tag = Tag(
        tag_id="WELL-1-pressure",
        well_name="WELL-1",
        equipment_type="pump",
        sensor_type="pressure",
        unit="psi",
        valid_range_min=0.0,
        valid_range_max=500.0,
        status="active",
    )
    test_db.add(tag)
    test_db.commit()
    return tag


def test_ingest_valid_record(client, sample_tag):
    payload = {
        "source": "test-source",
        "records": [
            {
                "timestamp": datetime.utcnow().isoformat(),
                "well_name": sample_tag.well_name,
                "equipment_type": sample_tag.equipment_type,
                "sensor_type": sample_tag.sensor_type,
                "value": 120.5,
                "unit": sample_tag.unit,
                "sensor_id": sample_tag.tag_id,
                "data_quality": "good",
            }
        ],
    }

    response = client.post("/ingest", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["records_ingested"] == 1
    assert body["data_origin"] == "test"


def test_ingest_invalid_range(client, sample_tag):
    payload = {
        "source": "test-source",
        "records": [
            {
                "timestamp": datetime.utcnow().isoformat(),
                "well_name": sample_tag.well_name,
                "equipment_type": sample_tag.equipment_type,
                "sensor_type": sample_tag.sensor_type,
                "value": 1000.0,
                "unit": sample_tag.unit,
                "sensor_id": sample_tag.tag_id,
                "data_quality": "good",
            }
        ],
    }

    response = client.post("/ingest", json=payload)
    assert response.status_code == 422


def test_sensor_data_returns_ingested_records(client, sample_tag):
    ts = datetime.utcnow().isoformat()
    ingest = client.post(
        "/ingest",
        json={
            "source": "test-source",
            "records": [
                {
                    "timestamp": ts,
                    "well_name": sample_tag.well_name,
                    "equipment_type": sample_tag.equipment_type,
                    "sensor_type": sample_tag.sensor_type,
                    "value": 77.0,
                    "unit": sample_tag.unit,
                    "sensor_id": sample_tag.tag_id,
                }
            ],
        },
    )
    assert ingest.status_code == 200

    response = client.get("/sensor-data", params={"well_name": "WELL-1", "limit": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["records"][0]["sensor_id"] == sample_tag.tag_id
    assert body["records"][0]["well_name"] == "WELL-1"
    assert body["records"][0]["value"] == 77.0
    assert body["records"][0]["data_origin"] == "test"

    assert client.get("/sensor-data", params={"well_name": "NOPE"}).json()["count"] == 0


def test_health_without_startup_does_not_500(client):
    """mqtt_client/lorawan_client must exist even when startup failed early."""
    assert client.get("/health").status_code == 200


def test_explicit_simulated_origin_and_pipeline_status(client, sample_tag):
    response = client.post(
        "/ingest",
        json={
            "source": "opc-ua-pad-a",
            "data_origin": "simulated",
            "records": [
                {
                    "timestamp": datetime.utcnow().isoformat(),
                    "well_name": sample_tag.well_name,
                    "equipment_type": sample_tag.equipment_type,
                    "sensor_type": sample_tag.sensor_type,
                    "value": 10.0,
                    "unit": sample_tag.unit,
                    "sensor_id": sample_tag.tag_id,
                }
            ],
        },
    )
    assert response.status_code == 200
    assert response.json()["data_origin"] == "simulated"

    status = client.get("/pipeline/status")
    assert status.status_code == 200
    body = status.json()
    assert body["status"] in {"receiving", "degraded"}
    assert body["last_origin"] == "simulated"
    assert "records_by_origin" in body["timescale"]
    assert body["tag_catalog"]["tags"] >= 1
    assert "gateway_publish_url" in body


def test_unknown_data_origin_rejected(client, sample_tag):
    response = client.post(
        "/ingest",
        json={
            "source": "opc-ua-pad-a",
            "data_origin": "guess",
            "records": [
                {
                    "timestamp": datetime.utcnow().isoformat(),
                    "well_name": sample_tag.well_name,
                    "equipment_type": sample_tag.equipment_type,
                    "sensor_type": sample_tag.sensor_type,
                    "value": 10.0,
                    "unit": sample_tag.unit,
                    "sensor_id": sample_tag.tag_id,
                }
            ],
        },
    )
    assert response.status_code == 422


def test_sensor_data_accepts_internal_service_token(test_db):
    from shared.config import settings

    app.dependency_overrides[get_db] = override_get_db(test_db)
    app.dependency_overrides[get_timescale_db] = override_get_tsdb(test_db)
    try:
        isolated = TestClient(app)
        ok = isolated.get(
            "/sensor-data",
            headers={"X-Internal-Token": settings.INTERNAL_SERVICE_TOKEN},
        )
        assert ok.status_code == 200
        denied = isolated.get("/sensor-data", headers={"X-Internal-Token": "nope"})
        assert denied.status_code == 401
    finally:
        app.dependency_overrides.clear()
