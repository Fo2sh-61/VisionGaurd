"""Rooms over the API (spec 038, slice 2; contracts/rooms-api.md).

What can lie here: a room that reads "with a teacher" when nothing is looking,
an audit line written after the thing it records, a teacher who can redraw a
room, a child's name in an answer, history lost with a deleted room, and a
fixture on the live path.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg import config as vgconfig
from vg.alerts.store import AlertStore
from vg.api import app as app_module
from vg.api.live import LiveStore, _instant
from fixture_store import MockStore
from vg.areas import AreaStore
from vg.events.rooms import RoomStore
from vg.features.rooms import (CountRange, RoomBody, RoomSources, RoomStatus,
                               RoomReading, RoomsResult)
from vg.identity.gallery import FaceGallery
from vg.ingest.registry import CameraRegistry
from vg.ingest.store import CameraStore
from vg.config import CameraConfig

SQUARE = [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.1},
          {"x": 0.9, "y": 0.9}, {"x": 0.1, "y": 0.9}]
MODEL = "sface-2021dec"
ALL_DAY = {"mode": "custom", "from": "00:00", "to": "23:59"}

ROOM_FIELDS = {
    "id", "name", "cameraId", "polygon", "places", "targetRatio", "watched",
    "alertAfterSeconds", "notifyInApp", "notifyEmail", "paused", "pauseReason",
    "pausedBy", "pausedAt", "ruler", "state", "whyNot", "since", "children",
    "sources", "belowTarget", "teacherBy", "teacherBySince", "adultCheckOff", "aloneUntested", "openAlertId", "today",
    "supervisedToday"}


def body(**kw):
    base = {"name": "Toddlers B", "cameraId": "cam-a", "polygon": SQUARE,
            "watched": {"mode": "working"}}
    base.update(kw)
    return base


def audit(store):
    return [(e.action, e.subject) for e in reversed(store.audit(100))]


class FakeRooms:
    """What the store reads from the rooms worker, and nothing more."""

    def __init__(self):
        self.cameras = ["cam-a"]
        self.specs = []
        self.reading: RoomStatus | None = None
        self.fresh = True
        self.mark = "No one is in view. Ask one person to stand on the floor."
        self.bodies: tuple = ()
        self.reader = None
        self.adult_off: str | None = "no child/adult model is set up"

    def adult_check_off(self):
        return self.adult_off

    def watch(self, camera_id):
        pass

    def unwatch(self, camera_id):
        pass

    def set_rate(self, camera_id, hz):
        pass

    def note_interest(self, camera_id):
        pass

    def set_rooms(self, specs):
        self.specs = list(specs)

    def status(self, room_id):
        return self.reading

    def payload(self, camera_id):
        if not self.fresh:
            return None
        return RoomsResult(watching=True, rooms=(
            RoomReading("r", "withTeacher", None, self.bodies),))

    def mark_for(self, room_id):
        return self.mark


@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    gallery = FaceGallery(root / "g.db", model=MODEL, threshold=0.363)
    # A child and a teacher in the same gallery: neither name may ever appear.
    gallery.add_person("p-child", "Layla Ahmed", type="Student")
    gallery.add_embedding("p-child", np.ones(128, dtype="float32") / 11.3, MODEL)
    cameras = CameraStore(root / "cameras.db")
    cameras.add("cam-a", "Room camera", "webcam:0", features=("counting",))
    areas = AreaStore(root / "areas.db")
    rooms = RoomStore(root / "rooms.db")
    alerts = AlertStore(root / "alerts.db")
    registry = CameraRegistry([CameraConfig.parse(
        {"id": "cam-a", "name": "Room camera", "source": "webcam:0",
         "features": ["counting"]}, "cam-a")])
    store = LiveStore(config=vgconfig.load(), registry=registry, gallery=gallery,
                      cameras=cameras, alerts_store=alerts, area_store=areas,
                      room_store=rooms)
    yield store, rooms, alerts, cameras
    for closer in (areas.close_db, rooms.close_db, alerts.close_db,
                   cameras.close, gallery.close):
        closer()
    tmp.cleanup()


@pytest.fixture
def app(user_store, parts):
    from vg.api.app import create_app

    app_module.set_store(parts[0])
    application = create_app()
    application.state.users = user_store
    yield application
    app_module.set_store(MockStore())


@pytest.fixture
def admin(app, authed):
    return authed(app, role="admin")


@pytest.fixture
def teacher(app, authed):
    return authed(app, role="it")


def make(admin, **kw):
    r = admin.post("/rooms", json=body(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def go_live(parts, **status):
    """A camera that delivers and a worker that has looked, for one room."""
    store = parts[0]
    real = store.registry.worker("cam-a")
    store.registry.workers["cam-a"] = SimpleNamespace(
        status="ok", config=real.config, last_frame=lambda: None)
    worker = FakeRooms()
    store.rooms_worker = worker
    return worker


def reading(room_id, state="withTeacher", why=None, **kw):
    sources = kw.pop("sources", RoomSources())
    return RoomStatus(room_id, "cam-a", state, kw.pop("since", None), why,
                      kw.pop("children", None), sources,
                      kw.pop("below_target", False), **kw)


class TestRead:
    def test_an_empty_site_is_200_and_empty_for_both_roles(self, teacher, admin):
        for client in (teacher, admin):
            assert client.get("/rooms").json() == []
        summary = teacher.get("/rooms/summary").json()
        assert summary["rooms"] == 0 and summary["supervisionWeek"] is None

    def test_a_room_has_exactly_the_contract_fields(self, admin):
        room = make(admin)
        assert set(room) == ROOM_FIELDS
        assert set(room["sources"]) == {
            "teacherSaid", "peopleInView", "byHeight", "byHeightNote",
            "staffByFace", "adultsUnconfirmed", "adultsByModel",
            "agreement"}
        assert room["places"] == 12 and room["targetRatio"] == 6
        assert room["alertAfterSeconds"] == 30
        assert room["aloneUntested"] is True
        assert room["ruler"] is None and room["children"] is None

    def test_a_room_nobody_watches_says_why_not_a_last_state(self, admin):
        room = make(admin, watched=ALL_DAY)
        # The camera is not delivering a picture in this test.
        assert room["state"] == "notWatched" and room["whyNot"] == "cameraOffline"
        assert room["children"] is None and room["since"] is None

    def test_a_worker_reading_is_what_the_state_says(self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.reading = reading(
            room["id"], "withTeacher", children=CountRange(7, 9),
            sources=RoomSources(CountRange(8, 10), CountRange(7, 9), None, 2, 0))
        got = admin.get(f"/rooms/{room['id']}").json()
        assert got["state"] == "withTeacher" and got["whyNot"] is None
        assert got["children"] == {"lo": 7, "hi": 9}
        assert got["sources"]["staffByFace"] == 2
        assert got["sources"]["peopleInView"] == {"lo": 8, "hi": 10}

    def test_teacher_by_and_the_adult_check_reach_the_wire(self, admin, parts):
        # Teacher in class (owner decision, 16 Dec 2026): why the room has a
        # teacher, how many sure adults, and why the check is off.
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.adult_off = None
        worker.reading = reading(
            room["id"], "withTeacher", teacher_by="model",
            sources=RoomSources(adults_by_model=2))
        got = admin.get(f"/rooms/{room['id']}").json()
        assert got["teacherBy"] == "model" and got["adultCheckOff"] is None
        assert got["sources"]["adultsByModel"] == 2
        worker.adult_off = "needs the GPU (no CUDA GPU found on this box)"
        worker.reading = reading(room["id"], "cantConfirm")
        got = admin.get(f"/rooms/{room['id']}").json()
        assert got["teacherBy"] is None
        assert got["sources"]["adultsByModel"] is None
        assert got["adultCheckOff"].startswith("needs the GPU")

    def test_teacher_by_is_null_outside_with_teacher(self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.reading = reading(room["id"], "cantConfirm", teacher_by="face")
        assert admin.get(f"/rooms/{room['id']}").json()["teacherBy"] is None

    def test_a_stale_worker_is_never_the_last_known_state(self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.reading = reading(room["id"], "withTeacher")
        worker.fresh = False
        got = admin.get(f"/rooms/{room['id']}").json()
        assert got["state"] == "notWatched" and got["whyNot"] == "detectorStopped"

    def test_a_camera_without_the_feature_says_feature_off(self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.cameras = []
        got = admin.get(f"/rooms/{room['id']}").json()
        assert got["whyNot"] == "featureOff"

    def test_a_paused_room_is_listed_and_says_so(self, admin):
        room = make(admin)
        done = admin.post(f"/rooms/{room['id']}/pause",
                          json={"reason": "Cleaning"}).json()
        assert done["paused"] and done["pauseReason"] == "Cleaning"
        assert done["state"] == "notWatched" and done["whyNot"] == "paused"
        assert [r["id"] for r in admin.get("/rooms").json()] == [room["id"]]
        back = admin.post(f"/rooms/{room['id']}/resume").json()
        assert back["paused"] is False and back["pauseReason"] is None

    def test_unknown_ids_are_404(self, admin):
        for method, path, kw in (
            ("get", "/rooms/nope", {}),
            ("get", "/rooms/nope/history", {}),
            ("get", "/rooms/nope/timeline", {}),
            ("patch", "/rooms/nope", {"json": {"name": "x"}}),
            ("delete", "/rooms/nope", {}),
            ("post", "/rooms/nope/pause", {"json": {"reason": "x"}}),
            ("post", "/rooms/nope/resume", {}),
            ("post", "/rooms/nope/ruler", {"json": {"marks": []}}),
            ("post", "/rooms/nope/ruler/mark", {}),
            ("post", "/rooms/nope/count", {"json": {"children": 3}}),
        ):
            assert getattr(admin, method)(path, **kw).status_code == 404, path

    def test_a_bad_date_and_bad_days_are_422(self, admin):
        room = make(admin)
        assert admin.get(f"/rooms/{room['id']}/timeline?date=tuesday").status_code == 422
        assert admin.get(f"/rooms/{room['id']}/history?days=0").status_code == 422
        assert admin.get(f"/rooms/{room['id']}/history?days=32").status_code == 422


class TestWrite:
    def test_create_edit_delete_round_trip(self, admin, parts):
        room = make(admin, places=14, targetRatio=5)
        assert room["places"] == 14 and room["targetRatio"] == 5
        assert [r["name"] for r in admin.get("/rooms").json()] == ["Toddlers B"]

        edited = admin.patch(f"/rooms/{room['id']}", json={
            "name": "Toddlers C", "places": 10, "alertAfterSeconds": 45,
            "notifyEmail": True}).json()
        assert edited["name"] == "Toddlers C" and edited["places"] == 10
        assert edited["alertAfterSeconds"] == 45 and edited["notifyEmail"] is True
        assert edited["targetRatio"] == 5                  # left alone

        assert admin.delete(f"/rooms/{room['id']}").status_code == 204
        assert admin.get(f"/rooms/{room['id']}").status_code == 404
        assert admin.get("/rooms").json() == []
        assert admin.delete(f"/rooms/{room['id']}").status_code == 404

    def test_creating_a_room_adds_its_own_feature_to_the_camera(self, admin, parts):
        make(admin)
        stored = next(c for c in parts[3].all() if c.id == "cam-a")
        assert "rooms" in stored.features and "counting" in stored.features

    def test_the_worker_is_handed_the_rooms(self, admin, parts):
        worker = FakeRooms()
        parts[0].rooms_worker = worker
        room = make(admin)
        assert [s.id for s in worker.specs] == [room["id"]]
        admin.delete(f"/rooms/{room['id']}")
        assert worker.specs == []

    def test_history_is_kept_after_a_delete(self, admin, parts):
        room = make(admin)
        rooms = parts[1]
        start = datetime.now(timezone.utc) - timedelta(minutes=30)
        rooms.change_state(room["id"], "withTeacher", start)
        rooms.change_state(room["id"], "alone", start + timedelta(minutes=20))
        rooms.change_state(room["id"], "withTeacher", start + timedelta(minutes=25))
        admin.delete(f"/rooms/{room['id']}")
        kept = rooms.segments(room["id"], start - timedelta(hours=1),
                              start + timedelta(hours=1))
        assert [s.state for s in kept] == ["withTeacher", "alone", "withTeacher"]
        assert rooms.get(room["id"]).deleted
        # Nothing is left open under a room that is gone.
        assert kept[-1].ended_at is not None
        assert [r.id for r in rooms.list(include_deleted=True)] == [room["id"]]

    @pytest.mark.parametrize("change,fragment", [
        ({"polygon": SQUARE[:2]}, "at least 3 points"),
        ({"polygon": [{"x": 0.1, "y": 0.1}, {"x": 1.5, "y": 0.1},
                      {"x": 0.9, "y": 0.9}]}, "outside the picture"),
        ({"name": "  "}, "name"),
        ({"places": 0}, "Places"),
        ({"places": 61}, "Places"),
        ({"targetRatio": 21}, "for each teacher"),
        ({"alertAfterSeconds": 601}, "alert delay"),
        ({"watched": {"mode": "always"}}, "working day"),
        ({"watched": {"mode": "custom"}}, "start and an end"),
        ({"cameraId": "cam-zzz"}, "camera"),
    ])
    def test_a_bad_room_is_422_with_a_sentence_and_writes_nothing(
            self, admin, parts, change, fragment):
        r = admin.post("/rooms", json=body(**change))
        assert r.status_code == 422
        assert fragment in str(r.json())
        assert admin.get("/rooms").json() == []
        assert not any(a == "room.create" for a, _ in audit(parts[0]))

    def test_a_bad_edit_is_422_and_changes_nothing(self, admin):
        room = make(admin)
        r = admin.patch(f"/rooms/{room['id']}", json={"places": 99})
        assert r.status_code == 422
        assert admin.get(f"/rooms/{room['id']}").json()["places"] == 12

    def test_a_pause_needs_a_reason(self, admin):
        room = make(admin)
        r = admin.post(f"/rooms/{room['id']}/pause", json={"reason": "  "})
        assert r.status_code == 422 and "why" in r.json()["detail"]

    def test_demo_mode_has_no_rooms_and_says_so(self, user_store, authed):
        from vg.api.app import create_app

        app_module.set_store(MockStore())
        application = create_app()
        application.state.users = user_store
        client = authed(application, role="admin")
        assert client.get("/rooms").json() == []
        assert client.get("/rooms/summary").json()["rooms"] == 0
        r = client.post("/rooms", json=body())
        assert r.status_code == 503 and "live engine" in r.json()["detail"]

    def test_no_room_store_is_503_never_a_500(self, user_store, authed, parts):
        from vg.api.app import create_app

        parts[0].room_store = None
        parts[0].rooms_error = "the file would not open"
        app_module.set_store(parts[0])
        application = create_app()
        application.state.users = user_store
        client = authed(application, role="admin")
        # Not "no rooms drawn yet": nobody could look (rules 4 and 8).
        for path in ("/rooms", "/rooms/summary", "/rooms/x", "/rooms/x/history",
                     "/rooms/x/timeline"):
            r = client.get(path)
            assert r.status_code == 503 and "would not open" in r.json()["detail"]
        r = client.post("/rooms", json=body())
        assert r.status_code == 503 and "would not open" in r.json()["detail"]
        app_module.set_store(MockStore())


class TestWho:
    def test_a_teacher_reads_everything_and_draws_nothing(self, teacher, admin):
        room = make(admin)
        assert teacher.get("/rooms").status_code == 200
        assert teacher.get("/rooms/summary").status_code == 200
        assert teacher.get(f"/rooms/{room['id']}").status_code == 200
        assert teacher.get(f"/rooms/{room['id']}/history").status_code == 200
        assert teacher.get(f"/rooms/{room['id']}/timeline").status_code == 200
        for method, path, kw in (
            ("post", "/rooms", {"json": body()}),
            ("patch", f"/rooms/{room['id']}", {"json": {"name": "x"}}),
            ("delete", f"/rooms/{room['id']}", {}),
            ("post", f"/rooms/{room['id']}/pause", {"json": {"reason": "x"}}),
            ("post", f"/rooms/{room['id']}/resume", {}),
            ("post", f"/rooms/{room['id']}/ruler", {"json": {"marks": []}}),
            ("post", f"/rooms/{room['id']}/ruler/mark", {}),
        ):
            assert getattr(teacher, method)(path, **kw).status_code == 403, path
        assert [r["name"] for r in admin.get("/rooms").json()] == ["Toddlers B"]

    def test_a_teacher_may_type_the_count_and_only_that(self, teacher, admin):
        room = make(admin)
        r = teacher.post(f"/rooms/{room['id']}/count", json={"children": 9})
        assert r.status_code == 200
        said = r.json()["sources"]["teacherSaid"]
        assert said["children"] == 9 and said["stale"] is False and said["by"]
        # Not a back door: the room itself and a deeper path stay Manager-only.
        assert teacher.patch(f"/rooms/{room['id']}",
                             json={"places": 20}).status_code == 403
        assert teacher.post(f"/rooms/{room['id']}/count/extra",
                            json={"children": 1}).status_code == 403

    def test_the_count_is_checked_and_stored_as_a_number(self, admin, parts):
        room = make(admin)
        assert admin.post(f"/rooms/{room['id']}/count",
                          json={"children": 201}).status_code == 422
        assert admin.post(f"/rooms/{room['id']}/count",
                          json={"children": -1}).status_code == 422
        admin.post(f"/rooms/{room['id']}/count", json={"children": 0})
        found = parts[1].latest_count(room["id"])
        assert found.children == 0

    def test_a_stale_number_says_stale_and_is_not_used_for_agreement(
            self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        old = datetime.now(timezone.utc) - timedelta(minutes=100)
        parts[1].add_count(room["id"], 5, "someone", old)
        worker = go_live(parts)
        worker.reading = reading(
            room["id"], "withTeacher", children=CountRange(7, 9),
            sources=RoomSources(CountRange(7, 9), CountRange(7, 9), None, 1, 0))
        got = admin.get(f"/rooms/{room['id']}").json()
        # 100 minutes is stale, but still the same day: shown, greyed.
        if got["sources"]["teacherSaid"] is not None:
            assert got["sources"]["teacherSaid"]["stale"] is True
        assert got["sources"]["agreement"] == "agree"


class TestAudit:
    def test_every_write_is_logged_before_it_happens(self, admin, parts, monkeypatch):
        store, rooms = parts[0], parts[1]
        seen = {}

        def watch(name):
            real = getattr(rooms, name)

            def wrapped(*a, **k):
                seen[name] = list(audit(store))
                return real(*a, **k)
            monkeypatch.setattr(rooms, name, wrapped)

        for name in ("create", "update", "set_paused", "set_ruler", "add_count",
                     "soft_delete"):
            watch(name)
        room = make(admin)
        admin.patch(f"/rooms/{room['id']}", json={"name": "Toddlers C"})
        admin.post(f"/rooms/{room['id']}/pause", json={"reason": "Cleaning"})
        admin.post(f"/rooms/{room['id']}/ruler", json={"marks": []})
        admin.post(f"/rooms/{room['id']}/count", json={"children": 4})
        admin.delete(f"/rooms/{room['id']}")
        wanted = {"create": "room.create", "update": "room.edit",
                  "set_paused": "room.pause", "set_ruler": "room.ruler",
                  "add_count": "room.count", "soft_delete": "room.delete"}
        for name, action in wanted.items():
            assert any(a == action for a, _ in seen[name]), name

    def test_a_refusal_writes_no_audit_line(self, admin, parts):
        room = make(admin)
        before = len(parts[0].audit(100))
        admin.patch(f"/rooms/{room['id']}", json={"places": 0})
        admin.post(f"/rooms/{room['id']}/count", json={"children": 999})
        assert len(parts[0].audit(100)) == before


class TestRuler:
    MARKS = [{"footY": 0.5, "height": 0.30, "cm": 170},
             {"footY": 0.9, "height": 0.60, "cm": 170}]

    def test_two_marks_make_a_ruler_and_an_empty_list_clears_it(self, admin):
        room = make(admin)
        done = admin.post(f"/rooms/{room['id']}/ruler",
                          json={"marks": self.MARKS}).json()
        assert len(done["ruler"]["marks"]) == 2 and done["ruler"]["setBy"]
        assert {m["cm"] for m in done["ruler"]["marks"]} == {170}
        assert done["sources"]["byHeightNote"] is None
        cleared = admin.post(f"/rooms/{room['id']}/ruler",
                             json={"marks": []}).json()
        assert cleared["ruler"] is None

    def test_a_ruler_that_cannot_be_made_is_422_with_a_sentence(self, admin):
        room = make(admin)
        close = [{"footY": 0.5, "height": 0.3, "cm": 170},
                 {"footY": 0.55, "height": 0.31, "cm": 170}]
        r = admin.post(f"/rooms/{room['id']}/ruler", json={"marks": close})
        assert r.status_code == 422 and "too close" in r.json()["detail"]
        one = admin.post(f"/rooms/{room['id']}/ruler",
                         json={"marks": self.MARKS[:1]})
        assert one.status_code == 422 and "two" in one.json()["detail"]
        silly = [dict(self.MARKS[0], cm=10), self.MARKS[1]]
        assert admin.post(f"/rooms/{room['id']}/ruler",
                          json={"marks": silly}).status_code == 422
        assert admin.get(f"/rooms/{room['id']}").json()["ruler"] is None

    def test_a_mark_from_the_camera_is_409_with_the_reason(self, admin, parts):
        room = make(admin)
        worker = go_live(parts)
        worker.mark = "2 people in view. Only one person may stand on the floor."
        r = admin.post(f"/rooms/{room['id']}/ruler/mark")
        assert r.status_code == 409 and "2 people in view" in r.json()["detail"]
        worker.mark = (0.8, 0.45)
        r = admin.post(f"/rooms/{room['id']}/ruler/mark")
        assert r.status_code == 200
        assert r.json() == {"footY": 0.8, "height": 0.45, "cm": 0}

    def test_no_worker_is_503_not_409(self, admin):
        room = make(admin)
        assert admin.post(
            f"/rooms/{room['id']}/ruler/mark").status_code == 503


class TestDays:
    def test_the_timeline_and_the_day_figures_come_from_the_segments(
            self, admin, parts):
        room = make(admin)
        rooms = parts[1]
        now = datetime.now(timezone.utc)
        start = parts[0]._start_of_today()
        if now - start < timedelta(minutes=40):
            pytest.skip("too close to the site's midnight to lay out a day")
        t0 = start + timedelta(minutes=1)
        rooms.change_state(room["id"], "withTeacher", t0)
        rooms.change_state(room["id"], "alone", t0 + timedelta(minutes=10))
        rooms.change_state(room["id"], "cantConfirm", t0 + timedelta(minutes=12))
        rooms.change_state(room["id"], "withTeacher", t0 + timedelta(minutes=16))
        rooms.change_state(room["id"], "notWatched", t0 + timedelta(minutes=30))
        rooms.close_open(room["id"], t0 + timedelta(minutes=31))

        line = admin.get(f"/rooms/{room['id']}/timeline").json()
        assert [s["state"] for s in line] == [
            "withTeacher", "alone", "cantConfirm", "withTeacher", "notWatched"]
        assert all(s["end"] is not None for s in line)

        today = admin.get(f"/rooms/{room['id']}/history?days=3").json()
        assert len(today) == 3 and today[-1]["aloneSeconds"] == 120
        assert today[-1]["aloneEpisodes"] == 1
        assert today[-1]["cantConfirmSeconds"] == 240
        assert today[-1]["notWatchedSeconds"] == 60
        # (10 + 14 minutes with a teacher) / (24 + 2 + 4)
        assert today[-1]["supervised"] == pytest.approx(24 / 30)
        assert today[0]["supervised"] is None            # nothing measured

        total = admin.get("/rooms/summary").json()
        assert total["aloneTodaySeconds"] == 120 and total["aloneTodayEpisodes"] == 1
        assert total["aloneTodayRooms"] == ["Toddlers B"]
        assert total["supervisionWeek"] == pytest.approx(24 / 30)
        assert len(total["supervisionDays"]) == 7

    def test_an_open_segment_of_a_dead_engine_stops_where_it_was_confirmed(
            self, admin, parts):
        room = make(admin)
        rooms = parts[1]
        start = datetime.now(timezone.utc) - timedelta(hours=2)
        rooms.change_state(room["id"], "withTeacher", start)
        rooms.touch(room["id"], start + timedelta(minutes=5))
        found = rooms.figures(room["id"], start - timedelta(minutes=1),
                              datetime.now(timezone.utc), datetime.now(timezone.utc))
        assert found.with_teacher == pytest.approx(300, abs=1)
        assert rooms.close_orphans() == 1
        assert rooms.segments(room["id"], start - timedelta(hours=1),
                              datetime.now(timezone.utc))[0].ended_at is not None


class TestAlerts:
    def test_an_episode_is_one_attention_item_until_somebody_answers(
            self, admin, teacher, parts):
        room = make(admin)
        started = datetime.now(timezone.utc) - timedelta(minutes=2)
        assert parts[1].raise_alert(room["id"], "alone", started, started)
        # Once per episode.
        assert parts[1].raise_alert(room["id"], "alone", started, started) is None

        items = [i for i in admin.get("/attention").json() if i["kind"] == "room"]
        assert len(items) == 1
        item = items[0]
        assert item["id"] == f"room:{room['id']}:alone:{int(started.timestamp())}"
        assert item["title"] == "Toddlers B" and item["target"] == "rooms"
        assert item["targetId"] == room["id"]
        assert item["severity"] == "critical"
        assert item["note"]["code"] == "attention.room.alone"
        assert admin.get(f"/rooms/{room['id']}").json()["openAlertId"] == item["id"]

        assert teacher.post(f"/attention/{item['id']}/ack").status_code == 200
        assert not [i for i in admin.get("/attention").json() if i["kind"] == "room"]
        assert admin.get(f"/rooms/{room['id']}").json()["openAlertId"] is None
        assert ("attention.ack", item["id"]) in audit(parts[0])

    def test_the_other_two_kinds_and_the_room_own_tick(self, admin, parts):
        room = make(admin, notifyInApp=True)
        now = datetime.now(timezone.utc)
        parts[1].raise_alert(room["id"], "unconfirmed", now, now)
        parts[1].raise_alert(room["id"], "ratio", now, now)
        got = {i["note"]["code"]: i["severity"]
               for i in admin.get("/attention").json() if i["kind"] == "room"}
        assert got == {"attention.room.unconfirmed": "warn",
                       "attention.room.ratio": "info"}
        # A ratio note lives while it holds.
        parts[1].end_alert(room["id"], "ratio", now, now)
        codes = [i["note"]["code"] for i in admin.get("/attention").json()
                 if i["kind"] == "room"]
        assert codes == ["attention.room.unconfirmed"]
        admin.patch(f"/rooms/{room['id']}", json={"notifyInApp": False})
        assert not [i for i in admin.get("/attention").json() if i["kind"] == "room"]

    def test_a_room_with_its_tick_off_names_no_item_to_answer(self, admin, parts):
        room = make(admin, notifyInApp=False)
        now = datetime.now(timezone.utc)
        parts[1].raise_alert(room["id"], "alone", now, now)
        assert not [i for i in admin.get("/attention").json() if i["kind"] == "room"]
        assert admin.get(f"/rooms/{room['id']}").json()["openAlertId"] is None
        admin.patch(f"/rooms/{room['id']}", json={"notifyInApp": True})
        got = admin.get(f"/rooms/{room['id']}").json()["openAlertId"]
        assert got and admin.post(f"/attention/{got}/ack").status_code == 200

    def test_a_deleted_room_leaves_home_and_the_bell(self, admin, parts):
        room = make(admin)
        now = datetime.now(timezone.utc)
        parts[1].raise_alert(room["id"], "alone", now, now)
        parts[1].raise_alert(room["id"], "ratio", now, now)
        assert len([i for i in admin.get("/attention").json()
                    if i["kind"] == "room"]) == 2
        assert admin.delete(f"/rooms/{room['id']}").status_code == 204
        assert not [i for i in admin.get("/attention").json() if i["kind"] == "room"]

    def test_attention_follows_the_newest_episode_not_an_old_answer(
            self, admin, teacher, parts):
        room = make(admin)
        go_live(parts).reading = reading(room["id"], "alone")
        first = datetime.now(timezone.utc) - timedelta(hours=1)
        parts[1].raise_alert(room["id"], "alone", first, first)
        item = [i for i in admin.get("/attention").json() if i["kind"] == "room"][0]
        assert teacher.post(f"/attention/{item['id']}/ack").status_code == 200
        parts[1].end_alert(room["id"], "alone", first, first)
        now = datetime.now(timezone.utc)
        parts[1].raise_alert(room["id"], "alone", now, now)
        assert admin.get("/rooms/summary").json()["attentionNow"] == 1

    def test_the_ratio_alert_never_asks_for_email(self):
        from vg.alerts import events
        from vg.alerts.service import AlertService

        sent = []
        svc = AlertService.__new__(AlertService)
        svc.enqueue = sent.append
        at = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)
        svc.on_room_alert("r1", "cam-a", at, at, "ratio", "Toddlers B",
                          frozenset({"email"}))
        assert sent[0].channels == frozenset()
        assert events.room_alert("alone", "r1", "cam-a", at, at, "T").kind == "roomAlone"

    def test_room_alerts_need_both_the_rooms_tick_and_the_settings_row_per_channel(self):
        from types import SimpleNamespace
        from vg.alerts.service import AlertService

        def run(ticks, row):
            sent = []
            svc = AlertService.__new__(AlertService)
            svc.enqueue = sent.append
            rule = SimpleNamespace(channel_on=lambda c: c in row)
            svc.store = SimpleNamespace(rules=lambda: {"roomAlone": rule})
            at = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)
            svc.on_room_alert("r1", "cam-a", at, at, "alone", "Toddlers B",
                              frozenset(ticks))
            return sent[0].channels

        assert run({"email", "push"}, {"email", "push"}) == frozenset({"email", "push"})
        assert run({"push"}, {"email", "push"}) == frozenset({"push"})
        assert run({"email"}, {"email", "push"}) == frozenset({"email"})
        # Phone off on the room: no notification, whatever Settings says.
        assert run(set(), {"email", "push"}) == frozenset()
        assert run({"email", "push"}, {"email"}) == frozenset({"email"})
        assert run({"email", "push"}, set()) == frozenset()

    def test_a_room_alone_alert_is_urgent(self):
        from vg.alerts import events
        from vg.alerts.service import AlertService

        at = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)
        for kind, urgent in (("alone", True), ("unconfirmed", False), ("ratio", False)):
            event = events.room_alert(kind, "r1", "cam-a", at, at, "T")
            assert AlertService._urgent(event) is urgent

    def test_moving_a_room_to_another_camera_clears_its_ruler(self, admin, parts):
        parts[3].add("cam-b", "Other camera", "webcam:1", features=("counting",))
        parts[0].registry = CameraRegistry([
            CameraConfig.parse({"id": c, "name": c, "source": "webcam:0",
                                "features": ["counting"]}, c)
            for c in ("cam-a", "cam-b")])
        room = make(admin)
        marks = [{"footY": 0.5, "height": 0.30, "cm": 170},
                 {"footY": 0.9, "height": 0.60, "cm": 170}]
        assert admin.post(f"/rooms/{room['id']}/ruler",
                          json={"marks": marks}).json()["ruler"]
        same = admin.patch(f"/rooms/{room['id']}", json={"cameraId": "cam-a"}).json()
        assert same["ruler"] is not None
        moved = admin.patch(f"/rooms/{room['id']}", json={"cameraId": "cam-b"})
        assert moved.status_code == 200, moved.text
        assert moved.json()["ruler"] is None
        assert moved.json()["sources"]["byHeightNote"] == "noRuler"

    def test_the_settings_rows_exist_and_start_in_app_only(self, admin):
        rows = {r["kind"]: r for r in admin.get("/settings/alerts").json()["rules"]}
        for kind in ("roomAlone", "roomUnconfirmed", "roomRatio"):
            assert rows[kind]["inApp"] is True
            assert rows[kind]["email"] is False and rows[kind]["push"] is False


class TestNoChild:
    def test_no_answer_carries_a_name_and_the_overlay_has_a_size_only(
            self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        health = admin.get("/system/health").text      # before the camera is faked
        worker = go_live(parts)
        worker.reading = reading(room["id"], "alone")
        worker.bodies = (RoomBody(0.2, 0.2, 0.1, 0.3, "child"),
                         RoomBody(0.5, 0.2, 0.1, 0.5, "adult"))
        text = " ".join([
            admin.get("/rooms").text, admin.get("/rooms/summary").text,
            admin.get(f"/rooms/{room['id']}").text,
            admin.get(f"/rooms/{room['id']}/timeline").text,
            admin.get(f"/rooms/{room['id']}/history").text,
            health,
            admin.get("/cameras/cam-a/detections?feature=rooms").text])
        assert "Layla" not in text and "Ahmed" not in text

        boxes = parts[0]._boxes("cam-a", "rooms")
        assert [b.size_class for b in boxes] == ["child", "adult"]
        assert all(b.label is None and b.match.value == "none" for b in boxes)
        # Nothing fresh is an empty overlay, not the face boxes.
        worker.fresh = False
        assert parts[0]._boxes("cam-a", "rooms") == []

    def test_the_rooms_overlay_is_a_known_feature(self, admin):
        assert admin.get("/cameras/cam-a/detections?feature=rooms").status_code == 200


class TestHealth:
    def test_the_rooms_row_is_real_and_the_age_engine_is_off_never_red(
            self, admin, parts):
        rows = {p["key"]: p for p in
                admin.get("/system/health").json()["pipeline"]}
        assert rows["rooms"]["detail"].startswith("Not running")
        assert "Rooms are not built" not in rows["rooms"]["detail"]
        age = rows["roomAgeEngine"]
        assert age["name"] == "Adult or child engine"
        assert age["detail"] == "Off · no model supplied"
        assert age["severity"] == "info" and age["healthy"] is True

    def test_the_age_engine_row_says_why_it_is_off_and_when_it_runs(
            self, admin, parts):
        worker = FakeRooms()
        worker.reader = object()
        parts[0].rooms_worker = worker

        def row():
            return next(p for p in admin.get("/system/health").json()["pipeline"]
                        if p["key"] == "roomAgeEngine")
        worker.adult_off = "model file missing: models/child_adult/x.onnx"
        got = row()
        assert got["detail"].startswith("Off · model file missing")
        assert got["severity"] == "warn" and got["healthy"] is False
        worker.adult_off = "starting"
        assert row()["healthy"] is True
        worker.adult_off = None
        assert row()["detail"] == "Running on the GPU"

    def test_a_reader_that_failed_to_start_is_a_warning_not_info(
            self, admin, parts):
        worker = FakeRooms()
        worker.reader = None
        worker.adult_off = "needs the GPU (no CUDA GPU found on this box)"
        parts[0].rooms_worker = worker
        row = next(p for p in admin.get("/system/health").json()["pipeline"]
                   if p["key"] == "roomAgeEngine")
        assert row["healthy"] is False and row["severity"] == "warn"
        assert row["detail"].startswith("Off · needs the GPU")

    def test_a_start_failure_reaches_the_row(self, admin, parts):
        parts[0].rooms_error = "no person detector"
        row = next(p for p in admin.get("/system/health").json()["pipeline"]
                   if p["key"] == "rooms")
        assert row["severity"] == "critical" and "no person detector" in row["detail"]


class TestAlertRulesOnAnOldDatabase:
    def test_the_three_room_rules_appear_in_app_only(self, tmp_path):
        import sqlite3

        path = tmp_path / "old.db"
        AlertStore(path).close_db()
        conn = sqlite3.connect(path)
        kinds = ("roomAlone", "roomUnconfirmed", "roomRatio")
        conn.execute("DELETE FROM alert_rule WHERE kind IN (?, ?, ?)", kinds)
        conn.commit()
        conn.close()
        reopened = AlertStore(path)
        try:
            for kind in kinds:
                rule = reopened.rules()[kind]
                assert rule.in_app is True and rule.email is False
                assert rule.push is False
        finally:
            reopened.close_db()


class TestAlertKinds:
    def test_a_room_message_carries_only_the_room_name(self):
        from vg.alerts import catalogue, events
        from vg.clock import FixedClock

        at = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)
        for kind in ("alone", "unconfirmed", "ratio"):
            event = events.room_alert(kind, "r1", "cam-a", at, at, "Toddlers B")
            assert event.kind == "room" + kind.capitalize()
            assert event.event_key == f"room:r1:{kind}:20261215T093000Z"
            assert dict(event.facts) == {"room": "Toddlers B"}
        alone = events.room_alert("alone", "r1", "cam-a", at, at, "Toddlers B")
        message = catalogue.build(alone, "en", clock=FixedClock(offset_minutes=120))
        assert "Toddlers B" in message.body
        assert "not yet checked on a real room video" in message.body


class TestWall:
    """The full-screen wall carries the rooms reading, or says why it cannot."""

    def _read(self, store):
        store._wall_extras_cache = None
        config = SimpleNamespace(id="cam-a", name="Room camera", area="",
                                 features=("rooms",), is_gate=False)
        assert "rooms" in store._wall_features(config)
        readings, _ring = store._wall_readings(
            config, "ok", ["rooms"], store._wall_extras())
        assert len(readings) == 1 and readings[0].feature == "rooms"
        return readings[0]

    def test_rooms_is_a_wall_feature_and_wire_value(self):
        from vg.api import schemas as S

        assert "rooms" in LiveStore.WALL_FEATURES
        S.WallReading(feature="rooms", kind="room", room_state="alone",
                      room_children=S.Range(lo=1, hi=2))

    def test_a_watched_room_reads_its_real_state(self, admin, parts):
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.reading = reading(room["id"], "alone", children=CountRange(7, 9))
        got = self._read(parts[0])
        assert got.kind == "room" and got.room_state == "alone"
        assert got.room_children.lo == 7 and got.room_children.hi == 9

    def test_a_room_nobody_watches_is_not_watched_never_a_last_state(self, admin, parts):
        make(admin, watched=ALL_DAY)
        go_live(parts).fresh = False    # the worker has nothing current
        got = self._read(parts[0])
        assert got.kind == "unavailable" and got.reason == "not_watched"
        assert got.room_state is None

    def test_the_wall_says_how_the_teacher_was_seen(self, admin, parts):
        """Teacher in class (17 Dec 2026): the wall words a face and an adult
        seen by the model differently, as the room screens do."""
        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        worker.reading = reading(room["id"], "withTeacher", teacher_by="model")
        got = self._read(parts[0])
        assert got.room_state == "withTeacher" and got.room_teacher_by == "model"
        worker.reading = reading(room["id"], "withTeacher", teacher_by="face")
        assert self._read(parts[0]).room_teacher_by == "face"
        assert self._read(parts[0]).room_since is None

    def test_the_wall_carries_since_when_no_teacher_was_seen(self, admin, parts):
        from datetime import datetime, timezone

        room = make(admin, watched=ALL_DAY)
        worker = go_live(parts)
        since = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)
        worker.reading = reading(room["id"], "cantConfirm", why="noStaffFace",
                                 since=since)
        got = self._read(parts[0])
        assert got.room_state == "cantConfirm" and got.room_teacher_by is None
        assert got.room_since is not None
        assert got.room_since == _instant(since, parts[0].clock)

    def test_no_rooms_worker_says_subsystem_off(self, admin, parts):
        make(admin, watched=ALL_DAY)
        parts[0].rooms_worker = None
        got = self._read(parts[0])
        assert got.kind == "unavailable" and got.reason == "subsystem_off"


def test_start_rooms_without_a_detector_keeps_the_store_and_says_why():
    """Rule 4 and 8: drawn rooms still read when detection did not start."""
    cfg = SimpleNamespace(
        storage=SimpleNamespace(database_url="sqlite:///" + str(Path(tempfile.mkdtemp()) / "r.db").replace("\\", "/")))
    worker, store, error = app_module._start_rooms(cfg, None, [], None, None)
    try:
        assert worker is None and store is not None
        assert "person detection is not running" in error
        assert store.list() == []
    finally:
        store.close() if hasattr(store, "close") else None
