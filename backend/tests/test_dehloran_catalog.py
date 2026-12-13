"""Tag catalog ids match the frontend sensor id shape."""

from shared.dehloran_catalog import seed_dehloran_tags, sensor_tag_id
from shared.models import Tag


def test_seed_is_idempotent_and_uses_canonical_ids(test_db):
    created = seed_dehloran_tags(test_db)
    assert created > 0
    tag = test_db.query(Tag).filter(Tag.tag_id == sensor_tag_id("DEH-01", "thp")).one()
    assert tag.well_name == "DEH-01"
    assert tag.unit == "psi"
    assert seed_dehloran_tags(test_db) == 0
