"""The camera wall read (spec 027): one answer for every camera.

What is pinned here is what the design must never lie about: a picture that is
not current is not Live, a reading the engine cannot give says why instead of
showing zero, a ring comes from a real cause, the read carries no name, and
looking at a tile never raises a camera's analysis.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vg.api import schemas as S


@pytest.fixture
def stub_extras():
    return {"plates": {}, "unknown": {}, "zones": {}, "stations": {}}


def _config(**kw):
    base = dict(id="cam-a", name="Cam A", area="Lobby", fps=5.0, features=(),
                is_gate=False)
    base.update(kw)
    return SimpleNamespace(**base)


# --------------------------------------------------------------- the read ----

def test_no_registry_cameras_is_an_empty_wall(bare_live_store):
    wall = bare_live_store.camera_wall()
    assert wall.cameras == []
    assert wall.up == 0 and wall.total == 0


def test_every_configured_camera_appears_and_none_claims_to_be_up(live_ish_store):
    """Workers that never started have no picture: that is No signal, not Live."""
    wall = live_ish_store.camera_wall()
    configured = live_ish_store.registry.configs()
    assert len(wall.cameras) == len(configured)
    assert wall.up == sum(1 for e in wall.cameras if e.signal == "ok")
    assert wall.total == sum(1 for e in wall.cameras if e.signal != "off")
    for entry in wall.cameras:
        if entry.signal == "down":
            assert entry.ring is None
            assert entry.age_seconds is None or entry.age_seconds >= 0


def test_total_matches_the_top_bar(live_ish_store):
    """The wall and the top bar must say the same 'of N'."""
    assert live_ish_store.camera_wall().total == live_ish_store.site().cameras_total


def test_the_read_has_no_field_for_a_person():
    """By type: nothing here can hold a name, an attendance value or an
    identity-based count, so an IT account may read it."""
    forbidden = ("owner", "person", "identified", "attendance", "face", "who",
                 "assignee", "user")
    seen: set[str] = set()

    def walk(model):
        if model in seen:
            return
        seen.add(model)
        for name, field in model.model_fields.items():
            assert not any(word in name for word in forbidden), (
                f"{model.__name__}.{name} could carry an identity")
            for part in _models_in(field.annotation):
                walk(part)

    walk(S.CameraWall)
    assert S.WallPlate in seen and S.WallRing in seen


def _models_in(annotation):
    import typing
    found = []
    stack = [annotation]
    while stack:
        item = stack.pop()
        if isinstance(item, type) and issubclass(item, S.Wire):
            found.append(item)
        stack.extend(typing.get_args(item))
    return found


# ------------------------------------------------------------- the readings --

def test_a_down_camera_gives_no_reading_but_the_reason(bare_live_store, stub_extras):
    readings, ring = bare_live_store._wall_readings(
        _config(features=("counting",)), "down", ["counting"], stub_extras)
    assert [(r.kind, r.reason) for r in readings] == [("unavailable", "camera_down")]
    assert ring is None


def test_a_missing_subsystem_says_so_with_its_own_error(bare_live_store, stub_extras):
    bare_live_store.people_error = "model file missing"
    readings, _ = bare_live_store._wall_readings(
        _config(features=("counting",)), "ok", ["counting"], stub_extras)
    assert readings[0].kind == "unavailable"
    assert readings[0].reason == "subsystem_off"
    assert readings[0].detail == "model file missing"
    assert readings[0].count is None  # never a zero


def test_attendance_gives_no_reading_on_the_wall(bare_live_store, stub_extras):
    readings, _ = bare_live_store._wall_readings(
        _config(features=("attendance",)), "ok", ["attendance"], stub_extras)
    assert readings == []


def test_a_person_in_a_watched_zone_is_a_red_ring_that_clears(
        bare_live_store, stub_extras):
    bare_live_store.zones_worker = SimpleNamespace()
    stub_extras["zones"] = {"cam-a": [("personInZone", 2)]}
    readings, ring = bare_live_store._wall_readings(
        _config(), "ok", ["intrusion"], stub_extras)
    assert readings[0].kind == "zone" and readings[0].in_zone == 2
    assert ring is not None and ring.level == "red" and ring.cause == "zone_breach"

    stub_extras["zones"] = {"cam-a": [("clear", 0)]}
    readings, ring = bare_live_store._wall_readings(
        _config(), "ok", ["intrusion"], stub_extras)
    assert readings[0].in_zone == 0 and ring is None


def test_zones_that_are_paused_are_not_reported_as_clear(bare_live_store, stub_extras):
    bare_live_store.zones_worker = SimpleNamespace()
    stub_extras["zones"] = {"cam-a": [("paused", None)]}
    readings, ring = bare_live_store._wall_readings(
        _config(), "ok", ["intrusion"], stub_extras)
    assert readings[0].kind == "unavailable" and readings[0].reason == "not_watched"
    assert ring is None


def test_a_station_absent_is_red_and_away_is_amber(bare_live_store, stub_extras):
    bare_live_store.stations_worker = SimpleNamespace()
    stub_extras["stations"] = {"cam-a": [("away", None)]}
    _, ring = bare_live_store._wall_readings(_config(), "ok", ["stations"], stub_extras)
    assert ring.level == "amber" and ring.cause == "station_away"

    stub_extras["stations"] = {"cam-a": [("away", None), ("absent", None)]}
    readings, ring = bare_live_store._wall_readings(
        _config(), "ok", ["stations"], stub_extras)
    assert readings[0].station_state == "absent"
    assert ring.level == "red" and ring.cause == "station_absent"


def test_no_plate_yet_today_is_a_fact_not_a_zero(bare_live_store, stub_extras):
    bare_live_store.vehicle_store = SimpleNamespace()
    bare_live_store.vehicles_worker = SimpleNamespace()
    readings, ring = bare_live_store._wall_readings(
        _config(is_gate=True), "ok", ["vehicles"], stub_extras)
    assert readings[0].kind == "unavailable" and readings[0].reason == "none_today"
    assert ring is None


def test_an_unknown_plate_waiting_is_an_amber_ring(bare_live_store, stub_extras):
    from datetime import datetime, timezone
    bare_live_store.vehicle_store = SimpleNamespace()
    bare_live_store.vehicles_worker = SimpleNamespace()
    when = datetime.now(timezone.utc)
    stub_extras["plates"] = {"cam-a": SimpleNamespace(
        plate_display="س ص ع 1234", at=when, status="unknown")}
    stub_extras["unknown"] = {"cam-a": when}
    readings, ring = bare_live_store._wall_readings(
        _config(is_gate=True), "ok", ["vehicles"], stub_extras)
    assert readings[0].kind == "plate"
    assert readings[0].plate.plate_display == "س ص ع 1234"
    assert ring.level == "amber" and ring.cause == "unknown_plate"


# ------------------------------------------------------- viewing is not analysis

def test_a_tile_never_raises_a_cameras_analysis(bare_live_store):
    """`boost=false` leaves the zones worker's boost alone, `true` renews it."""
    calls: list[str] = []
    bare_live_store.zones_worker = SimpleNamespace(
        note_interest=calls.append, bodies_on=lambda cid: None)

    for n in range(20):
        bare_live_store._boxes(f"cam-{n}", "intrusion", None, False)
    assert calls == []

    bare_live_store._boxes("cam-0", "intrusion")
    assert calls == ["cam-0"]


# ------------------------------------------------------------------ the door --

def test_the_endpoint_answers_for_it_and_carries_camel_case(
        live_ish_store, authed):
    from vg.api import app as app_module
    from vg.api.app import create_app

    app_module.set_store(live_ish_store)
    client = authed(create_app(), role="it")
    response = client.get("/cameras/wall")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"cameras", "up", "total", "at"}
    if body["cameras"]:
        assert "pictureEverySeconds" in body["cameras"][0]


def test_demo_mode_says_it_has_no_cameras_instead_of_inventing_some(authed):
    from vg.api import app as app_module
    from vg.api.app import create_app
    from fixture_store import MockStore

    app_module.set_store(MockStore())
    client = authed(create_app())
    response = client.get("/cameras/wall")
    assert response.status_code == 503


def test_detections_accepts_boost_false(authed):
    from vg.api import app as app_module
    from vg.api.app import create_app
    from fixture_store import MockStore

    app_module.set_store(MockStore())
    client = authed(create_app())
    response = client.get("/cameras/cam-laptop/detections?feature=counting&boost=false")
    assert response.status_code == 200


def test_face_overlay_is_empty_for_an_it_account(authed):
    from vg.api import app as app_module
    from vg.api.app import create_app
    from fixture_store import MockStore

    app_module.set_store(MockStore())
    client = authed(create_app(), role="it")
    for query in ("", "?feature=attendance", "?feature=track"):
        response = client.get(f"/cameras/cam-laptop/detections{query}")
        assert response.status_code == 200
        assert response.json()["boxes"] == []


# ------------------------------------------------------- the stream address --

@pytest.mark.parametrize("raw, hidden", [
    ("rtsp://admin:hunter2@10.0.0.4/stream1", "hunter2"),
    ("rtsp://abc123token@10.0.0.4/stream1", "abc123token"),
    ("rtsp://10.0.0.4/stream1?token=s3cret&channel=1", "s3cret"),
    ("rtsp://admin:pw1@10.0.0.4/s?password=pw2", "pw2"),
    ("rtsp://admin:p@ss@10.0.0.4/s", "p@ss"),
])
def test_no_secret_survives_in_the_stream_address(raw, hidden):
    from vg.config import redact_source
    assert hidden not in redact_source(raw)


def test_an_address_without_a_secret_is_left_alone():
    from vg.config import redact_source
    assert redact_source("rtsp://10.0.0.4/stream1?channel=1") == (
        "rtsp://10.0.0.4/stream1?channel=1")
    assert redact_source("webcam:0") == "webcam:0"
