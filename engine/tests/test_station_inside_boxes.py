"""The Work-stations picture marks a body the moment it is inside a station.

`zone_ids` on a station overlay's body box carries the station ids it is
inside, from that frame's own reading - an empty list for a body in none.
"""
from datetime import datetime, timezone
from types import SimpleNamespace

from vg.features.stations import StationReading, StationsResult


def test_station_boxes_mark_bodies_inside(bare_live_store):
    store = bare_live_store
    reading = StationReading(
        station_id="st-1", state="away",
        since=datetime(2026, 1, 1, tzinfo=timezone.utc),
        people=1, inside=(1,))
    result = StationsResult(
        stations=(reading,),
        bodies=((0.1, 0.1, 0.2, 0.5), (0.5, 0.2, 0.2, 0.6)))
    store.stations_worker = SimpleNamespace(bodies_on=lambda cid: result)

    boxes = store._station_boxes("cam-a")

    assert len(boxes) == 2
    assert boxes[0].zone_ids == []
    assert boxes[1].zone_ids == ["st-1"]
    for box in boxes:
        assert 0 <= box.x <= 1 and 0 <= box.y <= 1
        assert 0 < box.w <= 1 and 0 < box.h <= 1
        assert box.label is None
