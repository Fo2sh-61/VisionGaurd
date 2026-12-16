"""The emergency roll call over the API (spec 038, slice 4; contracts/incidents-api.md).

What can lie here: a list that misses a child, a child shown safe who was not
collected by an adult anybody vouched for, a second call started on top of a
running one, a mark after the call ended, a Teacher reading a past call, a
name in the audit trail, an audit entry written after the thing it records,
and a screen that implies faces are being read when nothing is.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg import config as vgconfig
from vg.alerts.store import AlertStore
from vg.api import app as app_module
from vg.api.live import LiveStore
from fixture_store import MockStore
from vg.config import CameraConfig
from vg.events.pickups import PickupStore
from vg.events.rollcalls import RollCallStore
from vg.events.rooms import RoomRow, RoomStore
from vg.events.sightings import Sighting, SightingStore
from vg.identity.gallery import FaceGallery
from vg.identity.links import PersonLinks
from vg.ingest.registry import CameraRegistry
from vg.ingest.store import CameraStore

MODEL = "sface-2021dec"
CAIRO = 180


def unit(seed):
    v = np.random.default_rng(seed).normal(size=128).astype(np.float32)
    return v / np.linalg.norm(v)


def audit(store):
    return [(e.action, e.subject) for e in reversed(store.audit(300))]


def decision(day, **over):
    base = dict(kind="arrival", camera_id="door-1",
                at=datetime.now(timezone.utc), local_date=day,
                child_id="adam", child_name="Adam Salem", adult_id="mum",
                adult_name="Mona Salem", relation="mother", family="Salem",
                result="authorised", reason=None, reason_date=None, sure=True,
                child_score=0.8, adult_score=0.8, picture=None)
    base.update(over)
    return SimpleNamespace(**base)


@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    gallery = FaceGallery(root / "g.db", model=MODEL, threshold=0.363)
    links = PersonLinks(root / "g.db")
    pickups = PickupStore(root / "g.db", root / "clips" / "pickup")
    sightings = SightingStore(root / "s.db", clock=CAIRO)
    cameras = CameraStore(root / "cameras.db")
    cameras.add("door-1", "Front door", "webcam:0", features=("counting",))
    long_ago = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for pid, name, kind in (("adam", "Adam Salem", "Child"),
                            ("jana", "Jana Salem", "Child"),
                            ("mum", "Mona Salem", "Adult"),
                            ("sara", "Sara Teacher", "Staff"),
                            ("noor", "Noor Cook", "Staff")):
        gallery.add_person(pid, name, kind, created_at=long_ago)
        gallery.add_embedding(pid, unit(abs(hash(pid)) % 1000), MODEL)
    alerts = AlertStore(root / "alerts.db")
    rooms = RoomStore(root / "rooms.db")
    rollcalls = RollCallStore(root / "g.db")
    room = rooms.create(RoomRow(
        id="", name="Sunflowers", camera_id="door-1",
        polygon=((0, 0), (1, 0), (1, 1))), "admin")
    links.set_extra("adam", room_id=room.id)
    registry = CameraRegistry([CameraConfig.parse(
        {"id": "door-1", "name": "Front door", "source": "webcam:0",
         "features": ["counting"]}, "door-1")])
    store = LiveStore(config=vgconfig.load(), registry=registry, gallery=gallery,
                      sightings=sightings, cameras=cameras, alerts_store=alerts,
                      room_store=rooms, pickup_store=pickups,
                      rollcall_store=rollcalls, links=links)
    yield SimpleNamespace(store=store, gallery=gallery, pickups=pickups,
                          rollcalls=rollcalls, sightings=sightings, room=room,
                          alerts=alerts, root=root)
    for closer in (rollcalls.close, pickups.close, links.close, cameras.close,
                   sightings.close, rooms.close_db, alerts.close_db, gallery.close):
        closer()
    tmp.cleanup()


@pytest.fixture
def app(user_store, parts):
    from vg.api.app import create_app

    app_module.set_store(parts.store)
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


def today(parts):
    return parts.store.site_today()


def see_staff(parts, person_id):
    parts.sightings.record(Sighting(person_id, "door-1", datetime.now(timezone.utc),
                                    0.9, MODEL), force=True)


def start(client):
    r = client.post("/rollcalls")
    assert r.status_code == 200, r.text
    return r.json()


def member(call, person_id):
    return next(m for m in call["members"] if m["personId"] == person_id)


# ---------------------------------------------------------------------------
# the list at the start
# ---------------------------------------------------------------------------

class TestStart:
    def test_nothing_runs_at_first(self, admin):
        r = admin.get("/rollcalls/current")
        assert r.status_code == 200 and r.json() is None

    def test_every_enrolled_child_is_on_the_list(self, admin, parts):
        call = start(admin)
        ids = {m["personId"] for m in call["members"] if m["kind"] == "child"}
        assert ids == {"adam", "jana"}                         # nobody missing
        assert member(call, "adam")["roomName"] == "Sunflowers"
        assert member(call, "jana")["roomName"] is None
        assert all(m["out"] is False for m in call["members"])

    def test_a_child_read_at_a_door_today_is_marked_seen_and_listed_first(self, admin, parts):
        parts.pickups.record(decision(today(parts), at=datetime.now(timezone.utc)))
        call = start(admin)
        assert member(call, "adam")["seenToday"] is True
        assert member(call, "jana")["seenToday"] is False
        children = [m["personId"] for m in call["members"] if m["kind"] == "child"]
        assert children[0] == "adam"

    def test_staff_seen_today_are_listed_with_the_time_and_others_are_not(self, admin, parts):
        see_staff(parts, "sara")
        call = start(admin)
        staff = [m for m in call["members"] if m["kind"] == "staff"]
        assert [m["personId"] for m in staff] == ["sara"]
        assert staff[0]["lastSeenAt"] is not None
        assert staff[0]["seenToday"] is True

    def test_staff_read_fine_means_no_staff_note(self, admin, parts):
        see_staff(parts, "sara")
        assert start(admin)["staffNote"] is None

    def test_staff_that_could_not_be_read_say_so_and_still_start(self, admin, parts, monkeypatch):
        def broken(day):
            raise RuntimeError("db gone")
        monkeypatch.setattr(parts.sightings, "people_seen_on", broken)
        call = start(admin)
        assert "by hand" in call["staffNote"]
        assert {m["personId"] for m in call["members"]} == {"adam", "jana"}
        # still said on the next poll, and not once the call has ended
        assert admin.get("/rollcalls/current").json()["staffNote"] == call["staffNote"]

    def test_the_timer_comes_from_the_box_clock_and_stops_at_the_end(self, admin, parts):
        call = start(admin)
        assert 0 <= call["elapsedSeconds"] < 60
        done = admin.post(f"/rollcalls/{call['id']}/end").json()
        assert done["endedAt"] is not None and 0 <= done["elapsedSeconds"] < 60

    def test_no_sightings_store_says_so(self, admin, parts):
        parts.store.sightings = None
        call = start(admin)
        assert "by hand" in call["staffNote"]

    def test_an_adult_is_never_on_the_roll(self, admin, parts):
        call = start(admin)
        assert "mum" not in {m["personId"] for m in call["members"]}

    def test_a_child_collected_by_an_authorised_adult_starts_out(self, admin, parts):
        parts.pickups.record(decision(today(parts), kind="pickup"))
        call = start(admin)
        adam = member(call, "adam")
        assert adam["out"] is True and adam["outHow"] == "pickedUp"
        assert adam["outBy"] is None

    def test_a_pickup_nobody_vouched_for_leaves_the_child_not_out(self, admin, parts):
        parts.pickups.record(decision(
            today(parts), kind="pickup", result="notAuthorised",
            reason="notLinked", sure=False))
        assert member(start(admin), "adam")["out"] is False

    def test_the_call_records_who_started_it_and_shows_as_current(self, teacher, parts):
        call = start(teacher)
        assert call["startedBy"] and call["endedAt"] is None
        assert teacher.get("/rollcalls/current").json()["id"] == call["id"]

    def test_a_second_start_is_409_and_names_the_running_one(self, admin, teacher):
        call = start(admin)
        r = teacher.post("/rollcalls")
        assert r.status_code == 409 and call["id"] in r.json()["detail"]

    def test_the_audit_entry_is_written_before_the_call(self, admin, parts, monkeypatch):
        seen = []
        real = parts.rollcalls.start

        def start_call(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.rollcalls, "start", start_call)
        admin.post("/rollcalls")
        assert ("rollcall.start", "rollcall") in seen[0]


# ---------------------------------------------------------------------------
# marks
# ---------------------------------------------------------------------------

class TestMarks:
    def test_a_hand_mark_and_its_undo(self, teacher, parts):
        call = start(teacher)
        out = teacher.post(f"/rollcalls/{call['id']}/mark",
                           json={"personId": "adam", "out": True}).json()
        adam = member(out, "adam")
        assert adam["out"] is True and adam["outHow"] == "hand"
        assert adam["outBy"] and adam["outCamera"] is None
        back = teacher.post(f"/rollcalls/{call['id']}/mark",
                            json={"personId": "adam", "out": False}).json()
        assert member(back, "adam")["out"] is False

    def test_a_face_mark_names_the_camera_not_automatic_for_a_hand_mark(self, admin, parts):
        call = start(admin)
        parts.rollcalls.mark_face(call["id"], "jana", "door-1",
                                  datetime.now(timezone.utc), 0.91)
        shown = admin.get("/rollcalls/current").json()
        jana = member(shown, "jana")
        assert jana["outHow"] == "face" and jana["outCamera"] == "Front door"
        admin.post(f"/rollcalls/{call['id']}/mark",
                   json={"personId": "adam", "out": True})
        assert member(admin.get("/rollcalls/current").json(), "adam")["outHow"] == "hand"

    def test_somebody_not_on_the_list_is_404(self, admin):
        call = start(admin)
        r = admin.post(f"/rollcalls/{call['id']}/mark",
                       json={"personId": "ghost", "out": True})
        assert r.status_code == 404

    def test_an_unknown_call_is_404(self, admin):
        assert admin.post("/rollcalls/nope/mark",
                          json={"personId": "adam", "out": True}).status_code == 404

    def test_the_audit_entry_is_written_before_the_mark(self, admin, parts, monkeypatch):
        call = start(admin)
        seen = []
        real = parts.rollcalls.mark_hand

        def mark(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.rollcalls, "mark_hand", mark)
        admin.post(f"/rollcalls/{call['id']}/mark",
                   json={"personId": "adam", "out": True})
        assert ("rollcall.mark", call["id"]) in seen[0]

    def test_no_audit_line_holds_a_childs_name(self, admin, parts):
        see_staff(parts, "sara")
        call = start(admin)
        admin.post(f"/rollcalls/{call['id']}/mark",
                   json={"personId": "adam", "out": True})
        admin.post(f"/rollcalls/{call['id']}/end")
        text = " ".join(str(e) for e in parts.store.audit(300))
        for name in ("Adam", "Jana", "Salem", "Sara Teacher"):
            assert name not in text


# ---------------------------------------------------------------------------
# add and end
# ---------------------------------------------------------------------------

class TestAddAndEnd:
    def test_somebody_enrolled_later_can_be_added_by_hand(self, teacher, parts):
        call = start(teacher)
        parts.gallery.add_person("omar", "Omar Late", "Child")
        r = teacher.post(f"/rollcalls/{call['id']}/add", json={"personId": "omar"})
        assert r.status_code == 200
        omar = member(r.json(), "omar")
        assert omar["out"] is False and omar["kind"] == "child"
        # adding again changes nothing and is not an error
        again = teacher.post(f"/rollcalls/{call['id']}/add", json={"personId": "omar"})
        assert again.status_code == 200
        assert [m["personId"] for m in again.json()["members"]].count("omar") == 1

    def test_a_staff_member_not_seen_today_can_be_added(self, admin, parts):
        call = start(admin)
        r = admin.post(f"/rollcalls/{call['id']}/add", json={"personId": "noor"})
        noor = member(r.json(), "noor")
        assert noor["kind"] == "staff" and noor["seenToday"] is False

    def test_the_picker_lists_children_and_staff_not_yet_on_the_call(self, teacher, parts):
        call = start(teacher)
        parts.gallery.add_person("omar", "Omar Late", "Child")
        r = teacher.get(f"/rollcalls/{call['id']}/candidates")
        assert r.status_code == 200, r.text
        got = {c["personId"]: c for c in r.json()}
        assert set(got) == {"omar", "noor", "sara"} - set(
            m["personId"] for m in call["members"])
        assert got["omar"]["kind"] == "child"
        assert "mum" not in got and "adam" not in got
        # once added, they are no longer offered
        teacher.post(f"/rollcalls/{call['id']}/add", json={"personId": "omar"})
        again = teacher.get(f"/rollcalls/{call['id']}/candidates").json()
        assert "omar" not in {c["personId"] for c in again}

    def test_the_picker_is_read_only_and_not_audited(self, admin, parts):
        call = start(admin)
        before = audit(parts.store)
        assert admin.get(f"/rollcalls/{call['id']}/candidates").status_code == 200
        assert audit(parts.store) == before

    def test_the_picker_is_404_for_an_unknown_call_and_409_once_ended(self, admin):
        assert admin.get("/rollcalls/nope/candidates").status_code == 404
        call = start(admin)
        admin.post(f"/rollcalls/{call['id']}/end")
        assert admin.get(f"/rollcalls/{call['id']}/candidates").status_code == 409

    def test_an_adult_or_a_stranger_cannot_be_added(self, admin):
        call = start(admin)
        assert admin.post(f"/rollcalls/{call['id']}/add",
                          json={"personId": "mum"}).status_code == 409
        assert admin.post(f"/rollcalls/{call['id']}/add",
                          json={"personId": "ghost"}).status_code == 404

    def test_ending_stops_the_call_and_freezes_the_list(self, teacher, admin, parts):
        call = start(admin)
        done = teacher.post(f"/rollcalls/{call['id']}/end")
        assert done.status_code == 200
        assert done.json()["endedAt"] and done.json()["endedBy"]
        assert teacher.get("/rollcalls/current").json() is None
        for path, body in ((f"/rollcalls/{call['id']}/mark",
                            {"personId": "adam", "out": True}),
                           (f"/rollcalls/{call['id']}/add", {"personId": "noor"}),
                           (f"/rollcalls/{call['id']}/end", None)):
            r = teacher.post(path, json=body) if body else teacher.post(path)
            assert r.status_code == 409, path
        assert not parts.rollcalls.is_running()

    def test_ending_with_people_not_out_is_allowed_and_audited_by_count(self, admin, parts):
        call = start(admin)
        assert admin.post(f"/rollcalls/{call['id']}/end").status_code == 200
        assert ("rollcall.end", call["id"]) in audit(parts.store)

    def test_a_new_call_can_start_after_the_last_one_ended(self, admin):
        first = start(admin)
        admin.post(f"/rollcalls/{first['id']}/end")
        assert start(admin)["id"] != first["id"]

    def test_the_audit_entry_is_written_before_the_end(self, admin, parts, monkeypatch):
        call = start(admin)
        seen = []
        real = parts.rollcalls.end

        def end(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.rollcalls, "end", end)
        admin.post(f"/rollcalls/{call['id']}/end")
        assert ("rollcall.end", call["id"]) in seen[0]

    def test_the_ended_call_is_a_resolved_incident(self, admin):
        call = start(admin)
        running = admin.get("/incidents").json()["items"]
        assert running[0]["kind"] == "rollCall" and running[0]["status"] == "open"
        admin.post(f"/rollcalls/{call['id']}/end")
        done = admin.get("/incidents").json()["items"][0]
        assert done["status"] == "resolved" and done["endedAt"] is not None


# ---------------------------------------------------------------------------
# a past call
# ---------------------------------------------------------------------------

class TestPast:
    def test_a_manager_reads_a_past_call_and_a_teacher_may_not(self, admin, teacher):
        call = start(admin)
        admin.post(f"/rollcalls/{call['id']}/end")
        assert admin.get(f"/rollcalls/{call['id']}").json()["endedAt"]
        r = teacher.get(f"/rollcalls/{call['id']}")
        assert r.status_code == 403
        assert admin.get("/rollcalls/nope").status_code == 404

    def test_current_is_not_read_as_an_id(self, teacher):
        assert teacher.get("/rollcalls/current").status_code == 200


# ---------------------------------------------------------------------------
# doors and reading, said plainly
# ---------------------------------------------------------------------------

class TestDoors:
    def test_no_door_says_only_hand_marks_work(self, admin):
        call = start(admin)
        assert call["doors"] == [] and call["reading"] is False
        assert "No door camera" in call["readingReason"]

    def test_a_marked_door_is_listed_with_its_state(self, admin, parts):
        parts.pickups.set_door("door-1", "exit", "admin")
        call = start(admin)
        (door,) = call["doors"]
        assert door["cameraId"] == "door-1" and door["name"] == "Front door"
        assert door["kind"] == "exit" and door["online"] is False

    def test_doors_without_a_running_reader_say_it_is_not_running(self, admin, parts):
        parts.pickups.set_door("door-1", "arrival", "admin")
        call = start(admin)
        assert call["reading"] is False
        assert "not running" in call["readingReason"]

    def test_a_reader_that_failed_to_start_says_why(self, admin, parts):
        parts.pickups.set_door("door-1", "exit", "admin")
        parts.store.pickup_error = "model file missing"
        call = start(admin)
        assert call["reading"] is False and "model file missing" in call["readingReason"]

    def test_a_reader_without_the_family_list_still_reads_faces(self, admin, parts):
        """Rule 9: a roll call needs the face pipeline and gallery, not the
        pickup family links. The worker runs; `pickup_error` only says pickups
        are not being decided."""
        parts.pickups.set_door("door-1", "exit", "admin")

        class Reader:
            rollcall_on = staticmethod(lambda: True)

        parts.store.pickup_worker = Reader()
        parts.store.pickup_error = "the list of who may collect whom is not open"
        parts.store._stats_of = lambda worker: {"cameras": 1}
        call = start(admin)
        assert call["reading"] is True and call["readingReason"] is None

    def test_a_door_mark_by_face_is_in_the_audit_without_a_name(self, admin, parts):
        parts.rollcalls.audit = parts.store._log
        call = start(admin)
        assert parts.rollcalls.mark_face(
            call["id"], "adam", "door-1", datetime.now(timezone.utc), 0.8)
        entries = [e for e in parts.store.audit(300) if e.action == "rollcall.face"]
        assert len(entries) == 1
        text = " ".join(filter(None, (entries[0].subject, entries[0].detail)))
        assert "door-1" in text and "adam" not in text and "Adam" not in text

    def test_unknown_faces_are_only_counted(self, admin, parts):
        call = start(admin)
        parts.rollcalls.count_unknown(call["id"])
        parts.rollcalls.count_unknown(call["id"])
        assert admin.get("/rollcalls/current").json()["unknownSeen"] == 2

    def test_a_working_reader_reads_true(self, admin, parts):
        parts.pickups.set_door("door-1", "exit", "admin")

        class Reader:
            rollcall_on = staticmethod(lambda: True)

            def stats(self):
                return {"cameras": 1}

        parts.store.pickup_worker = Reader()
        parts.store._stats_of = lambda worker: {"cameras": 1}
        call = start(admin)
        assert call["reading"] is True and call["readingReason"] is None


class TestMissingStore:
    def test_current_is_null_and_writes_are_503_not_500(self, admin, parts):
        parts.store.rollcall_store = None
        assert admin.get("/rollcalls/current").json() is None
        assert admin.post("/rollcalls").status_code == 503
        assert admin.get("/rollcalls/x").status_code == 503

    def test_no_enrolled_faces_is_503_with_the_reason(self, admin, parts):
        parts.store.gallery = None
        r = admin.post("/rollcalls")
        assert r.status_code == 503 and "enrolled" in r.json()["detail"]


# ---------------------------------------------------------------------------
# review fixes: no names in audit, staff means Staff
# ---------------------------------------------------------------------------

class TestReviewFixes:
    def test_audit_lines_never_hold_a_person_id(self, admin, parts):
        parts.gallery.add_person("omar-hassan", "Omar Hassan", "Child")
        call = start(admin)
        admin.post(f"/rollcalls/{call['id']}/add", json={"personId": "omar-hassan"})
        admin.post(f"/rollcalls/{call['id']}/mark",
                   json={"personId": "omar-hassan", "out": True})
        admin.post(f"/rollcalls/{call['id']}/mark",
                   json={"personId": "omar-hassan", "out": False})
        parts.rollcalls.mark_face(call["id"], "jana", "door-1",
                                  datetime.now(timezone.utc), 0.9)
        text = " ".join(str(e) for e in parts.store.audit(300))
        assert "omar" not in text and "jana" not in text and "adam" not in text

    def test_a_visitor_or_student_is_not_staff(self, admin, parts):
        parts.gallery.add_person("vis", "Some Visitor", "Visitor")
        parts.gallery.add_person("stu", "Some Student", "Student")
        see_staff(parts, "vis")
        see_staff(parts, "stu")
        call = start(admin)
        assert not {"vis", "stu"} & {m["personId"] for m in call["members"]}
        got = {c["personId"] for c in admin.get(
            f"/rollcalls/{call['id']}/candidates").json()}
        assert not {"vis", "stu"} & got
        assert admin.post(f"/rollcalls/{call['id']}/add",
                          json={"personId": "vis"}).status_code == 409
