"""The zone picture's truth: which bodies are inside which zone, and since when.

The browser draws white brackets on every body, red ones on a body whose feet
are inside a watched zone, and "ENTERED ZONE" for the first couple of seconds.
It decides none of that itself. The decision is the zones feature's - feet in
the polygon, with the zone's pause and hours applied - and these tests hold the
fields that carry it to the screen.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from test_zones_areas import DESK, FEET_IN, Standing, zone
from test_zones_live import frame, worker
from vg.api import schemas as S
from vg.api.live import LiveStore
from vg.clock import clock_for
from vg.events.zones import SceneStore

# feet at (0.9, 0.9): outside DESK
OUTSIDE = (0.85, 0.5, 0.1, 0.4)


@pytest.fixture
def scenes(tmp_path):
    store = SceneStore(tmp_path / "scenes.db")
    yield store
    store.close_db()


def step(zw, at, boxes, detector):
    detector.boxes = boxes
    result = zw.analyse(frame("cam-a", at=at, sequence=int(at * 10)))
    zw.payload = lambda camera_id, _r=result: _r
    return result


def live_boxes(zw):
    """What the API would send: the real `_zone_boxes` over this worker."""
    fake = SimpleNamespace(
        zones_worker=zw, clock=clock_for(0), _person_boxes=lambda cid: [])
    return LiveStore._zone_boxes(fake, "cam-a")


class TestWhoIsInside:
    def test_a_body_with_feet_inside_carries_the_zone(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        result = step(zw, 0.0, [FEET_IN, OUTSIDE], d)
        inside, outside = result.bodies
        assert inside.zone_ids == ("z1",) and inside.entered_at is not None
        assert outside.zone_ids == () and outside.entered_at is None

    def test_the_wire_boxes_validate_as_fractions(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        step(zw, 0.0, [FEET_IN, OUTSIDE], d)
        boxes = live_boxes(zw)
        assert [b.zone_ids for b in boxes] == [["z1"], []]
        assert boxes[0].entered_at is not None and boxes[1].entered_at is None
        for box in boxes:
            S.Box.model_validate(box.model_dump())
            assert box.kind == "person" and box.label is None

    def test_a_body_running_out_of_shot_is_cut_to_the_frame(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        step(zw, 0.0, [(0.2, -0.2, 0.1, 1.4)], d)
        (box,) = live_boxes(zw)
        assert 0 <= box.y <= 1 and 0 <= box.h <= 1 and box.y + box.h <= 1.0 + 1e-9

    def test_a_paused_zone_flags_nobody(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK, paused=True)])
        step(zw, 0.0, [FEET_IN], d)
        # Nothing was watching, so nothing looked: the boxes fall back to the
        # people worker's and carry no zone fields at all.
        assert zw.bodies_on("cam-a") is None
        fake = SimpleNamespace(
            zones_worker=zw, clock=clock_for(0),
            _person_boxes=lambda cid: [S.Box(x=0.2, y=0.2, w=0.1, h=0.6)])
        (box,) = LiveStore._zone_boxes(fake, "cam-a")
        assert box.zone_ids is None and box.entered_at is None

    def test_a_paused_zone_beside_a_watched_one(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[
            zone("on", DESK), zone("off", DESK, paused=True)])
        (body,) = step(zw, 0.0, [FEET_IN], d).bodies
        assert body.zone_ids == ("on",)


class TestSinceWhen:
    def test_the_entry_time_holds_while_the_body_stays(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        first = step(zw, 0.0, [FEET_IN], d).bodies[0].entered_at
        later = step(zw, 1.0, [(0.21, 0.2, 0.1, 0.6)], d).bodies[0].entered_at
        assert later == first

    def test_one_missed_frame_is_not_a_second_entry(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        first = step(zw, 0.0, [FEET_IN], d).bodies[0].entered_at
        step(zw, 0.5, [], d)
        again = step(zw, 1.0, [FEET_IN], d).bodies[0].entered_at
        assert again == first

    def test_somebody_gone_for_long_then_back_enters_again(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        first = step(zw, 0.0, [FEET_IN], d).bodies[0].entered_at
        step(zw, 4.0, [], d)
        again = step(zw, 6.0, [FEET_IN], d).bodies[0].entered_at
        assert again > first

    def test_a_second_body_stepping_in_gets_its_own_time(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        step(zw, 0.0, [FEET_IN], d)
        other = (0.3, 0.2, 0.08, 0.6)  # feet at (0.34, 0.8): inside, far from the first
        bodies = step(zw, 1.0, [FEET_IN, other], d).bodies
        assert bodies[0].entered_at < bodies[1].entered_at


class TestOnTheWire:
    def test_the_fields_cross_as_camel_case_and_fractions(self, scenes):
        d = Standing()
        zw = worker(scenes, detector=d, areas=[zone("z1", DESK)])
        step(zw, 0.0, [FEET_IN], d)
        payload = S.CameraDetections(camera_id="cam-a", boxes=live_boxes(zw))
        sent = payload.model_dump(by_alias=True, mode="json")["boxes"][0]
        assert sent["zoneIds"] == ["z1"]
        assert sent["enteredAt"]["utc"]
        assert all(0 <= sent[k] <= 1 for k in ("x", "y", "w", "h"))

    def test_a_pixel_value_is_refused(self):
        with pytest.raises(ValueError):
            S.Box(x=640, y=0.1, w=0.1, h=0.1, zone_ids=["z1"])
