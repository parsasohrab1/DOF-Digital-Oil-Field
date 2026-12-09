"""Canonical Dehloran tag ids shared by the tag catalog and ingestion.

Frontend sensor ids use the same shape: ``{well_id}.{variable_key}``
(for example ``DEH-01.thp``). Ingestion rejects a reading whose sensor_id
is not in this catalog, so the catalog has to exist before data can land.
"""

import os
from typing import Dict, Iterable, List

from sqlalchemy.orm import Session

from .config import settings
from .database import SessionLocal
from .logging_config import setup_logging
from .models import Tag

logger = setup_logging("dehloran-catalog")

WELL_IDS = [f"DEH-{index:02d}" for index in range(1, 17)]

# key, sensor_type, equipment_type, unit, min, max, description
WELL_VARIABLES = [
    ("thp", "pressure", "wellhead", "psi", 0.0, 5000.0, "فشار سرچاهی"),
    ("tht", "temperature", "wellhead", "°C", 0.0, 200.0, "دمای سرچاهی"),
    ("chp", "pressure", "wellhead", "psi", 0.0, 5000.0, "فشار غلاف"),
    ("oil_rate", "flow", "production", "bbl/d", 0.0, 20000.0, "دبی نفت"),
    ("gas_rate", "flow", "production", "Mscf/d", 0.0, 50000.0, "دبی گاز"),
    ("water_rate", "flow", "production", "bbl/d", 0.0, 20000.0, "دبی آب"),
    ("water_cut", "ratio", "production", "%", 0.0, 100.0, "درصد آب تولیدی"),
    ("gor", "ratio", "production", "scf/bbl", 0.0, 5000.0, "نسبت گاز به نفت"),
    ("esp_current", "current", "esp", "A", 0.0, 200.0, "جریان پمپ"),
    ("esp_vibration", "vibration", "esp", "mm/s", 0.0, 50.0, "لرزش پمپ"),
    ("esp_temp", "temperature", "esp", "°C", 0.0, 250.0, "دمای موتور پمپ"),
    ("choke_pos", "position", "control", "%", 0.0, 100.0, "موقعیت شیر کنترل جریان"),
    ("esp_hz", "frequency", "esp", "Hz", 0.0, 120.0, "فرکانس پمپ"),
    ("esp_amp", "current", "esp", "A", 0.0, 200.0, "جریان پمپ درون‌چاهی"),
    ("esd", "status", "safety", "bool", 0.0, 1.0, "تریپ توقف اضطراری"),
    ("manifold_p", "pressure", "facility", "psi", 0.0, 5000.0, "فشار منیفولد"),
    ("separator_p", "pressure", "facility", "psi", 0.0, 2000.0, "فشار جداکننده"),
    ("separator_l", "level", "facility", "%", 0.0, 100.0, "سطح مایع جداکننده"),
    ("pipeline_p", "pressure", "facility", "psi", 0.0, 5000.0, "فشار خط لوله"),
]

FACILITY_TAGS = [
    ("FAC.MANIFOLD_P", "pressure", "facility", "psi", 0.0, 5000.0, "فشار منیفولد"),
    ("FAC.SEP_P", "pressure", "facility", "psi", 0.0, 2000.0, "فشار جداکننده"),
    ("FAC.SEP_LEVEL", "level", "facility", "%", 0.0, 100.0, "سطح مایع جداکننده"),
    ("FAC.EXPORT_OIL", "flow", "facility", "bbl/d", 0.0, 50000.0, "دبی صادرات نفت"),
    ("FAC.PIPELINE_P", "pressure", "facility", "psi", 0.0, 5000.0, "فشار خط لوله"),
]


def sensor_tag_id(well_id: str, variable_key: str) -> str:
    return f"{well_id}.{variable_key}"


def iter_dehloran_tag_specs() -> Iterable[Dict]:
    for well_id in WELL_IDS:
        for key, sensor_type, equipment, unit, low, high, description in WELL_VARIABLES:
            yield {
                "tag_id": sensor_tag_id(well_id, key),
                "well_name": well_id,
                "equipment_type": equipment,
                "sensor_type": sensor_type,
                "unit": unit,
                "valid_range_min": low,
                "valid_range_max": high,
                "description": description,
                "location": "Dehloran",
                "status": "active",
            }
    for tag_id, sensor_type, equipment, unit, low, high, description in FACILITY_TAGS:
        yield {
            "tag_id": tag_id,
            "well_name": "FAC",
            "equipment_type": equipment,
            "sensor_type": sensor_type,
            "unit": unit,
            "valid_range_min": low,
            "valid_range_max": high,
            "description": description,
            "location": "Dehloran",
            "status": "active",
        }


def seed_dehloran_tags(db: Session) -> int:
    """Insert missing canonical tags. Existing rows are left unchanged."""
    existing = {row[0] for row in db.query(Tag.tag_id).all()}
    created = 0
    pending: List[Tag] = []
    for spec in iter_dehloran_tag_specs():
        if spec["tag_id"] in existing:
            continue
        pending.append(Tag(**spec))
        existing.add(spec["tag_id"])
        created += 1
    if pending:
        db.add_all(pending)
        db.commit()
    return created


def seed_dehloran_tags_if_enabled() -> int:
    """Seed on service startup in development. Never during pytest."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return 0
    if not settings.SEED_DEHLORAN_TAGS:
        return 0
    db = SessionLocal()
    try:
        created = seed_dehloran_tags(db)
        logger.info("Dehloran tag catalog seed created %s tags", created)
        return created
    except Exception as exc:
        db.rollback()
        logger.warning("Dehloran tag catalog seed skipped: %s", exc)
        return 0
    finally:
        db.close()
