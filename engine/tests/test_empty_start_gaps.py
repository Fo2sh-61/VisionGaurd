"""Empty-start gaps: an empty box must not read as faulty or invented."""
from __future__ import annotations

from pathlib import Path

from vg.events.vehicles import template_csv


def test_vehicle_template_has_no_invented_person():
    lines = template_csv().decode("utf-8-sig").splitlines()
    assert len(lines) == 1
    assert "Tarek" not in "".join(lines)


def test_dev_tool_docstrings_name_no_removed_cameras():
    tools = Path(__file__).resolve().parents[1] / "tools"
    for name in ("record.py", "measure_track.py"):
        text = (tools / name).read_text(encoding="utf-8")
        assert "cam-laptop" not in text and "cam-clip" not in text


def test_empty_box_ingest_reads_healthy(bare_live_store):
    health = bare_live_store.health()
    ingest = next(s for s in health.pipeline if s.key == "ingest")
    assert ingest.healthy is True
    assert ingest.detail == "No cameras connected yet"


def test_unset_capacity_says_not_set_never_zero(bare_live_store):
    result = bare_live_store.count(bare_live_store.ALL_PLACES, "now")
    metric = next(m for m in result.metrics if m.key == "capacity")
    assert metric.value is None
    assert metric.text == "Not set"
