"""Incidents over the API (spec 038, slice 4; contracts/incidents-api.md).

What can lie here: an incident that names a child, a list that drops an alert
because somebody switched the bell off, a response time measured from the wrong
moment (or negative), an average over nothing, a Teacher reading another day,
a note or an export reached without being a Manager, an acknowledgement written
before its audit entry, a clip offered for a file that is not there, and a
"resolved" that nobody answered. Every row comes from a real store.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg import config as vgconfig
from vg.alerts.events import camera_item_id
from vg.alerts.store import AlertStore
from vg.api import app as app_module
from vg.api.incidents import seconds_between, status_of
from vg.api.live import LiveStore
from fixture_store import MockStore
from vg.areas import AreaStore
from vg.config import CameraConfig
from vg.events.pickups import PickupStore
from vg.events.rollcalls import RollCallStore
from vg.events.rooms import RoomRow, RoomStore
from vg.events.sightings import SightingStore
from vg.events.zones import SceneStore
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
    return [(e.action, e.subject) for e in reversed(store.audit(200))]


def decision(day, **over):
    base = dict(kind="pickup", camera_id="door-1",
                at=datetime.now(timezone.utc), local_date=day,
                child_id="adam", child_name="Adam Salem", adult_id="mum",
                adult_name="Mona Salem", relation="mother", family="Salem",
                result="notSure", reason="noAdult", reason_date=None, sure=False,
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
                            ("mum", "Mona Salem", "Adult")):
        gallery.add_person(pid, name, kind, created_at=long_ago)
        gallery.add_embedding(pid, unit(abs(hash(pid)) % 1000), MODEL)
    alerts = AlertStore(root / "alerts.db")
    rooms = RoomStore(root / "rooms.db")
    areas = AreaStore(root / "areas.db")
    scenes = SceneStore(root / "scenes.db")
    rollcalls = RollCallStore(root / "g.db")
    room = rooms.create(RoomRow(
        id="", name="Sunflowers", camera_id="door-1",
        polygon=((0, 0), (1, 0), (1, 1))), "admin")
    registry = CameraRegistry([CameraConfig.parse(
        {"id": "door-1", "name": "Front door", "source": "webcam:0",
         "features": ["counting"]}, "door-1")])
    store = LiveStore(config=vgconfig.load(), registry=registry, gallery=gallery,
                      sightings=sightings, cameras=cameras, alerts_store=alerts,
                      room_store=rooms, area_store=areas, scenes=scenes,
                      pickup_store=pickups, rollcall_store=rollcalls, links=links)
    store.outage_writer = SimpleNamespace(alive=True)      # the writer is running
    for w in ("rooms_worker", "zones_worker", "pickup_worker"):
        setattr(store, w, SimpleNamespace())               # the watchers are running
    yield SimpleNamespace(store=store, alerts=alerts, rooms=rooms, scenes=scenes,
                          pickups=pickups, rollcalls=rollcalls, room=room, root=root)
    for closer in (rollcalls.close, pickups.close, links.close, cameras.close,
                   sightings.close, rooms.close_db, areas.close_db,
                   scenes.close_db, alerts.close_db, gallery.close):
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


def recent(parts, seconds=120):
    """A moment `seconds` ago, but never before today's site midnight."""
    floor = parts.store._start_of_day() + timedelta(seconds=1)
    return max(datetime.now(timezone.utc) - timedelta(seconds=seconds), floor)


def room_alert(parts, kind="alone", seconds=120, ended=False):
    started = recent(parts, seconds)
    parts.rooms.raise_alert(parts.room.id, kind, started, started)
    if ended:
        parts.rooms.end_alert(parts.room.id, kind, started, started + timedelta(seconds=30))
    return f"room:{parts.room.id}:{kind}:{int(started.timestamp())}"


def pickup_row(parts, **over):
    return parts.pickups.record(decision(today(parts), at=recent(parts, 60), **over))


def get_list(client, **params):
    r = client.get("/incidents", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def ids(listing):
    return [i["id"] for i in listing["items"]]


# ---------------------------------------------------------------------------
# the pure rules
# ---------------------------------------------------------------------------

class TestRules:
    def test_status_needs_an_answer_before_anything_else(self):
        assert status_of(False, False) == "open"
        assert status_of(False, True) == "open"       # over, but nobody answered
        assert status_of(True, False) == "acknowledged"
        assert status_of(True, True) == "resolved"

    def test_seconds_are_never_negative(self):
        a = datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc)
        assert seconds_between(a, a + timedelta(seconds=95)) == 95
        assert seconds_between(a, a - timedelta(seconds=40)) == 0


# ---------------------------------------------------------------------------
# the list
# ---------------------------------------------------------------------------

class TestList:
    def test_every_source_is_listed_with_its_real_time(self, admin, parts):
        alone = room_alert(parts)
        row = pickup_row(parts)
        scene_id = parts.scenes.open("door-1", recent(parts, 90))
        since = recent(parts, 300)
        parts.alerts.outage_open(camera_item_id("door-1", since), "door-1",
                                 since, since)
        call = parts.rollcalls.start("Sara", recent(parts, 30), today(parts), [])
        listing = get_list(admin)
        by_id = {i["id"]: i for i in listing["items"]}
        assert set(by_id) == {alone, f"pickup:{row.id}", f"intrusion:{scene_id}",
                              camera_item_id("door-1", since), f"rollcall:{call.id}"}
        assert by_id[alone]["kind"] == "alone"
        assert by_id[alone]["placeKind"] == "room"
        assert by_id[alone]["placeName"] == "Sunflowers"
        assert by_id[f"pickup:{row.id}"]["kind"] == "notSure"
        assert by_id[f"pickup:{row.id}"]["placeName"] == "Front door"
        assert by_id[f"intrusion:{scene_id}"]["kind"] == "danger"
        assert by_id[camera_item_id("door-1", since)]["kind"] == "camera"
        assert by_id[f"rollcall:{call.id}"]["kind"] == "rollCall"
        assert by_id[f"rollcall:{call.id}"]["rollcallId"] == call.id
        assert by_id[f"pickup:{row.id}"]["pickupId"] == row.id
        # newest first
        times = [i["raisedAt"]["utc"] for i in listing["items"]]
        assert times == sorted(times, reverse=True)

    def test_an_authorised_pickup_is_not_an_incident(self, admin, parts):
        pickup_row(parts, result="authorised", reason=None, sure=True)
        assert get_list(admin)["items"] == []

    def test_a_checked_pickup_row_stays_listed(self, admin, parts):
        row = pickup_row(parts)
        parts.pickups.check(row.id, "Sara")
        assert ids(get_list(admin)) == [f"pickup:{row.id}"]

    def test_the_in_app_tick_never_hides_an_incident(self, admin, parts):
        # Home and the bell obey the room's In-app tick; Incidents list every
        # alert that was raised (N4-FR-001).
        alone = room_alert(parts)
        with parts.rooms._lock:
            parts.rooms._conn.execute(
                "UPDATE room SET notify_in_app = 0 WHERE id = ?", (parts.room.id,))
            parts.rooms._conn.commit()
        assert alone not in [i.id for i in parts.store.attention()]
        assert alone in ids(get_list(admin))

    def test_an_ended_ratio_alert_is_still_an_incident(self, admin, parts):
        alert = room_alert(parts, "ratio", ended=True)
        item = {i["id"]: i for i in get_list(admin)["items"]}[alert]
        assert item["endedAt"] is not None and item["status"] == "open"

    def test_no_incident_carries_a_name(self, admin, parts):
        pickup_row(parts)
        text = admin.get("/incidents").text
        for name in ("Adam", "Mona", "Salem"):
            assert name not in text

    def test_filters_narrow_the_list_but_the_tiles_count_the_period(self, admin, parts):
        room_alert(parts)
        pickup_row(parts)
        one = get_list(admin, kind="notSure")
        assert [i["kind"] for i in one["items"]] == ["notSure"]
        assert one["tiles"]["byKind"]["alone"] == 1
        assert one["tiles"]["open"] == 2
        assert get_list(admin, status="resolved")["items"] == []
        assert len(get_list(admin, q="sunflowers")["items"]) == 1
        assert get_list(admin, place=parts.room.id)["items"][0]["kind"] == "alone"

    def test_a_bad_period_is_422(self, admin):
        assert admin.get("/incidents", params={"from": "tomorrow"}).status_code == 422
        assert admin.get("/incidents", params={
            "from": "2026-02-02", "to": "2026-02-01"}).status_code == 422
        assert admin.get("/incidents", params={
            "from": "2025-01-01", "to": "2026-06-01"}).status_code == 422

    def test_a_period_of_a_year_is_allowed(self, admin):
        assert admin.get("/incidents", params={
            "from": "2026-01-01", "to": "2026-12-31"}).status_code == 200

    def test_the_period_is_the_site_dates_asked_for(self, admin, parts):
        old = parts.pickups.record(decision(
            "2026-01-05", at=datetime(2026, 1, 5, 11, tzinfo=timezone.utc)))
        assert get_list(admin)["items"] == []
        past = get_list(admin, **{"from": "2026-01-05", "to": "2026-01-05"})
        assert ids(past) == [f"pickup:{old.id}"]
        assert past["fromDate"] == past["toDate"] == "2026-01-05"


# ---------------------------------------------------------------------------
# tiles
# ---------------------------------------------------------------------------

class TestTiles:
    def test_unknown_adult_is_always_unavailable_and_nothing_means_none(self, admin):
        tiles = get_list(admin)["tiles"]
        assert "unknownAdult" in tiles["unavailable"]
        assert tiles["averageResponseSeconds"] is None
        assert tiles["answered"] == 0 and tiles["open"] == 0

    def test_the_average_is_over_the_answered_ones_only(self, admin, parts):
        first = room_alert(parts, "alone", seconds=100)
        room_alert(parts, "unconfirmed", seconds=500)       # never answered
        assert admin.post(f"/incidents/{first}/ack").status_code == 200
        tiles = get_list(admin)["tiles"]
        assert tiles["answered"] == 1
        assert 99 <= tiles["averageResponseSeconds"] <= 130
        assert tiles["open"] == 1

    def test_a_roll_call_is_not_part_of_the_average(self, admin, parts):
        call = parts.rollcalls.start("Sara", recent(parts, 200), today(parts), [])
        parts.rollcalls.end(call.id, "Sara", recent(parts, 10))
        tiles = get_list(admin)["tiles"]
        assert tiles["answered"] == 0 and tiles["averageResponseSeconds"] is None

    def test_a_missing_source_is_named_not_zeroed(self, admin, parts):
        parts.store.room_store = None
        parts.store.scenes = None
        parts.store.rollcall_store = None
        gone = set(get_list(admin)["tiles"]["unavailable"])
        assert {"alone", "unconfirmed", "ratio", "danger", "rollCall",
                "unknownAdult"} <= gone

    @pytest.mark.parametrize("worker,kinds", [
        ("rooms_worker", {"alone", "unconfirmed", "ratio"}),
        ("zones_worker", {"danger"}),
        ("pickup_worker", {"notAuthorised", "notSure"})])
    def test_a_store_without_its_worker_is_unavailable(self, admin, parts, worker, kinds):
        setattr(parts.store, worker, None)
        assert kinds <= set(get_list(admin)["tiles"]["unavailable"])
        (cap,) = [c for c in parts.store.capabilities() if c.key == "incidents"]
        assert "not running" in cap.reason

    def test_no_outage_writer_makes_camera_unavailable_and_says_why(self, admin, parts):
        parts.store.outage_writer = None
        parts.store.outage_error = "the alert database is not open"
        assert "camera" in get_list(admin)["tiles"]["unavailable"]
        (cap,) = [c for c in parts.store.capabilities() if c.key == "incidents"]
        assert "the alert database is not open" in cap.reason

    def test_a_running_outage_writer_leaves_camera_available(self, admin, parts):
        parts.store.outage_writer = SimpleNamespace(alive=True)
        assert "camera" not in get_list(admin)["tiles"]["unavailable"]
        (cap,) = [c for c in parts.store.capabilities() if c.key == "incidents"]
        assert cap.state.value == "live" and cap.reason is None

    def test_a_dead_outage_writer_thread_is_unavailable(self, admin, parts):
        parts.store.outage_writer = SimpleNamespace(alive=False)
        assert "camera" in get_list(admin)["tiles"]["unavailable"]


# ---------------------------------------------------------------------------
# status, acknowledging, response time
# ---------------------------------------------------------------------------

class TestAcknowledge:
    def test_a_room_alert_goes_open_acknowledged(self, admin, parts):
        alone = room_alert(parts, seconds=150)
        before = admin.get(f"/incidents/{alone}").json()
        assert before["status"] == "open" and before["acknowledged"] is None
        r = admin.post(f"/incidents/{alone}/ack")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "acknowledged"          # the moment goes on
        assert body["acknowledged"]["by"] == "Test Admin" or body["acknowledged"]["by"]
        assert body["acknowledged"]["seconds"] >= 140

    def test_acknowledged_and_ended_is_resolved_automatically(self, admin, parts):
        alert = room_alert(parts, "ratio", ended=True)
        assert admin.get(f"/incidents/{alert}").json()["status"] == "open"
        done = admin.post(f"/incidents/{alert}/ack").json()
        assert done["status"] == "resolved"

    def test_there_is_no_resolve_endpoint(self, admin, parts):
        alone = room_alert(parts)
        assert admin.post(f"/incidents/{alone}/resolve").status_code in (404, 405)

    def test_a_second_acknowledgement_is_409(self, admin, parts):
        alone = room_alert(parts)
        assert admin.post(f"/incidents/{alone}/ack").status_code == 200
        assert admin.post(f"/incidents/{alone}/ack").status_code == 409

    def test_an_unknown_incident_is_404(self, admin):
        assert admin.get("/incidents/nope").status_code == 404
        assert admin.post("/incidents/nope/ack").status_code == 404
        assert admin.put("/incidents/nope/note", json={"text": "x"}).status_code == 404
        assert admin.get("/incidents/room:x:alone:abc").status_code == 404

    def test_the_audit_entry_is_written_before_the_acknowledgement(
            self, teacher, parts, monkeypatch):
        alone = room_alert(parts)
        seen = []
        real = parts.alerts.ack

        def ack(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.alerts, "ack", ack)
        teacher.post(f"/incidents/{alone}/ack")
        assert ("incident.ack", alone) in seen[0]

    def test_one_acknowledgement_answers_home_and_incidents(self, admin, parts):
        alone = room_alert(parts)
        assert alone in [i.id for i in parts.store.attention()]
        admin.post(f"/incidents/{alone}/ack")
        assert alone not in [i.id for i in parts.store.attention()]
        # ... and the other way round: Home's acknowledgement shows here.
        other = room_alert(parts, "unconfirmed", seconds=200)
        assert parts.store.acknowledge(other, "Sara") is not None
        item = admin.get(f"/incidents/{other}").json()
        assert item["acknowledged"]["by"] == "Sara"

    def test_a_response_before_the_alert_reads_zero_not_negative(self, admin, parts):
        alone = room_alert(parts, seconds=300)
        parts.alerts.ack(alone, "Sara", datetime.now(timezone.utc) - timedelta(hours=2))
        assert admin.get(f"/incidents/{alone}").json()["acknowledged"]["seconds"] == 0

    def test_a_pickup_check_counts_as_the_acknowledgement(self, admin, parts):
        row = pickup_row(parts)
        parts.pickups.check(row.id, "Sara")
        item = admin.get(f"/incidents/pickup:{row.id}").json()
        assert item["acknowledged"]["by"] == "Sara"
        assert item["status"] == "resolved"              # a pickup row ends when raised
        assert admin.post(f"/incidents/pickup:{row.id}/ack").status_code == 409

    def test_an_unchecked_pickup_can_be_acknowledged_here(self, teacher, parts):
        row = pickup_row(parts, result="notAuthorised", reason="notLinked")
        r = teacher.post(f"/incidents/pickup:{row.id}/ack")
        assert r.status_code == 200 and r.json()["status"] == "resolved"
        assert r.json()["kind"] == "notAuthorised"

    def test_a_running_roll_call_is_not_acknowledged_but_ended(self, admin, parts):
        call = parts.rollcalls.start("Sara", recent(parts, 60), today(parts), [])
        item = admin.get(f"/incidents/rollcall:{call.id}").json()
        assert item["status"] == "open" and item["endedAt"] is None
        assert admin.post(f"/incidents/rollcall:{call.id}/ack").status_code == 409
        parts.rollcalls.end(call.id, "Hana", datetime.now(timezone.utc))
        done = admin.get(f"/incidents/rollcall:{call.id}").json()
        assert done["status"] == "resolved"
        assert done["acknowledged"]["by"] == "Hana"
        assert admin.post(f"/incidents/rollcall:{call.id}/ack").status_code == 409

    def test_a_camera_outage_is_kept_after_the_camera_returns(self, admin, parts):
        since = recent(parts, 600)
        item_id = camera_item_id("door-1", since)
        parts.alerts.outage_open(item_id, "door-1", since, since)
        assert admin.get(f"/incidents/{item_id}").json()["endedAt"] is None
        parts.alerts.outage_close(item_id, since + timedelta(minutes=5))
        item = admin.get(f"/incidents/{item_id}").json()
        assert item["endedAt"] is not None and item["status"] == "open"
        done = admin.post(f"/incidents/{item_id}/ack").json()
        assert done["status"] == "resolved"
        assert done["placeKind"] == "camera" and done["placeName"] == "Front door"


# ---------------------------------------------------------------------------
# danger areas and clips
# ---------------------------------------------------------------------------

class TestDanger:
    @pytest.fixture
    def clips_dir(self, parts, tmp_path, monkeypatch):
        directory = tmp_path / "zone-clips"
        directory.mkdir()
        monkeypatch.setattr(type(parts.store.config.storage), "zone_clips_dir",
                            property(lambda self: directory))
        return directory

    def test_the_response_starts_at_the_alert_not_the_entry(self, admin, parts):
        entered = recent(parts, 400)
        scene_id = parts.scenes.open("door-1", entered, alert_now=False)
        raised = recent(parts, 100)
        assert parts.scenes.alert(scene_id, raised)
        item = admin.get(f"/incidents/intrusion:{scene_id}").json()
        assert item["raisedAt"]["utc"].startswith(raised.strftime("%Y-%m-%dT%H:%M"))
        done = admin.post(f"/incidents/intrusion:{scene_id}/ack").json()
        assert 95 <= done["acknowledged"]["seconds"] <= 130      # not 400

    def test_a_saved_clip_is_offered(self, admin, parts, clips_dir):
        clip = clips_dir / "door-1_1.mp4"
        clip.write_bytes(b"pretend mp4")
        scene_id = parts.scenes.open("door-1", recent(parts, 90))
        parts.scenes.attach_clip(scene_id, clip)
        item = admin.get(f"/incidents/intrusion:{scene_id}").json()
        assert item["clip"]["url"] == f"/breaches/{scene_id}/clip"
        assert item["clipReason"] is None

    def test_a_clip_whose_file_is_gone_is_not_offered(self, admin, parts, clips_dir):
        clip = clips_dir / "gone.mp4"
        clip.write_bytes(b"x")
        scene_id = parts.scenes.open("door-1", recent(parts, 90))
        parts.scenes.attach_clip(scene_id, clip)
        clip.unlink()
        item = admin.get(f"/incidents/intrusion:{scene_id}").json()
        assert item["clip"] is None and item["clipReason"]

    def test_no_clip_says_why(self, admin, parts, clips_dir):
        scene_id = parts.scenes.open("door-1", recent(parts, 90))
        item = admin.get(f"/incidents/intrusion:{scene_id}").json()
        assert item["clip"] is None and item["clipReason"]

    def test_other_kinds_never_carry_a_clip(self, admin, parts):
        room_alert(parts)
        pickup_row(parts)
        for item in get_list(admin)["items"]:
            assert item["clip"] is None


# ---------------------------------------------------------------------------
# Teacher
# ---------------------------------------------------------------------------

class TestTeacher:
    def test_today_is_open_and_another_day_is_403(self, teacher, parts):
        room_alert(parts)
        assert len(get_list(teacher)["items"]) == 1
        assert teacher.get("/incidents", params={"from": today(parts),
                                                 "to": today(parts)}).status_code == 200
        r = teacher.get("/incidents", params={"from": "2026-01-05", "to": "2026-01-05"})
        assert r.status_code == 403 and "today only" in r.json()["detail"]
        assert teacher.get("/incidents", params={
            "from": "2026-01-05", "to": today(parts)}).status_code == 403

    def test_an_old_incident_is_403_for_a_teacher_and_open_to_a_manager(
            self, teacher, admin, parts):
        old = parts.pickups.record(decision(
            "2026-01-05", at=datetime(2026, 1, 5, 11, tzinfo=timezone.utc)))
        assert teacher.get(f"/incidents/pickup:{old.id}").status_code == 403
        assert teacher.post(f"/incidents/pickup:{old.id}/ack").status_code == 403
        assert admin.get(f"/incidents/pickup:{old.id}").status_code == 200

    def test_a_teacher_may_acknowledge_but_not_note_or_export(self, teacher, parts):
        alone = room_alert(parts)
        assert teacher.post(f"/incidents/{alone}/ack").status_code == 200
        assert teacher.put(f"/incidents/{alone}/note",
                           json={"text": "x"}).status_code == 403
        assert teacher.get("/incidents/export").status_code == 403

    def test_a_teacher_in_the_audit_line_is_a_person_not_a_child(self, teacher, parts):
        pickup_row(parts)
        alone = room_alert(parts)
        teacher.post(f"/incidents/{alone}/ack")
        text = " ".join(str(e) for e in parts.store.audit(200))
        assert "Salem" not in text and "Adam" not in text


# ---------------------------------------------------------------------------
# note
# ---------------------------------------------------------------------------

class TestNote:
    def test_a_manager_adds_changes_and_clears_a_note(self, admin, parts):
        alone = room_alert(parts)
        r = admin.put(f"/incidents/{alone}/note", json={"text": "Door was ajar."})
        assert r.status_code == 200
        assert r.json()["note"]["text"] == "Door was ajar."
        assert r.json()["note"]["by"]
        assert admin.get("/incidents").json()["items"][0]["note"]["text"] == "Door was ajar."
        r = admin.put(f"/incidents/{alone}/note", json={"text": ""})
        assert r.json()["note"] is None

    def test_a_note_works_on_any_status(self, admin, parts):
        alert = room_alert(parts, "ratio", ended=True)
        admin.post(f"/incidents/{alert}/ack")
        assert admin.get(f"/incidents/{alert}").json()["status"] == "resolved"
        r = admin.put(f"/incidents/{alert}/note", json={"text": "Late cover."})
        assert r.status_code == 200 and r.json()["status"] == "resolved"

    def test_a_note_over_a_thousand_characters_is_422(self, admin, parts):
        alone = room_alert(parts)
        assert admin.put(f"/incidents/{alone}/note",
                         json={"text": "x" * 1001}).status_code == 422
        assert admin.put(f"/incidents/{alone}/note",
                         json={"text": "x" * 1000}).status_code == 200

    def test_the_audit_entry_is_first_and_never_holds_the_words(
            self, admin, parts, monkeypatch):
        alone = room_alert(parts)
        seen = []
        real = parts.alerts.set_note

        def set_note(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.alerts, "set_note", set_note)
        admin.put(f"/incidents/{alone}/note", json={"text": "Adam was upset"})
        assert ("incident.note", alone) in seen[0]
        assert "Adam" not in " ".join(str(e) for e in parts.store.audit(50))


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------

class TestExport:
    def test_the_csv_is_a_managers_audited_and_has_no_child(self, admin, parts):
        alone = room_alert(parts)
        pickup_row(parts)
        admin.post(f"/incidents/{alone}/ack")
        admin.put(f"/incidents/{alone}/note", json={"text": "=cmd"})
        r = admin.get("/incidents/export")
        assert r.status_code == 200
        day = today(parts)
        assert f"incidents-{day}_{day}.csv" in r.headers["content-disposition"]
        lines = r.text.strip().splitlines()
        assert lines[0].split(",") == [
            "id", "kind", "place", "raised", "ended", "status",
            "acknowledged_by", "acknowledged_at", "seconds", "note"]
        assert len(lines) == 3
        for name in ("Adam", "Mona", "Salem"):
            assert name not in r.text
        assert "'=cmd" in r.text                     # a formula is text
        assert ("incident.export", f"{day}_{day}") in audit(parts.store)

    def test_a_missing_alert_store_is_503_not_500(self, admin, parts):
        parts.store.alerts_store = None
        assert admin.get("/incidents").status_code == 503
        assert admin.get("/incidents/export").status_code == 503

    def test_the_demo_store_lists_nothing_and_invents_nothing(self, user_store, authed):
        from vg.api.app import create_app

        app_module.set_store(MockStore())
        application = create_app()
        application.state.users = user_store
        client = authed(application, role="admin")
        listing = client.get("/incidents").json()
        assert listing["items"] == [] and listing["tiles"]["open"] == 0
        tiles = listing["tiles"]
        assert set(tiles["unavailable"]) == set(tiles["byKind"]) and tiles["byKind"]
        assert not any(tiles["byKind"].values())
        assert client.get("/incidents/x").status_code == 404
        assert client.get("/rollcalls/current").json() is None


class TestCapability:
    def test_the_incidents_capability_says_what_is_running(self, parts):
        (cap,) = [c for c in parts.store.capabilities() if c.key == "incidents"]
        assert cap.state.value == "live"
        parts.store.alerts_store = None
        (cap,) = [c for c in parts.store.capabilities() if c.key == "incidents"]
        assert cap.state.value == "unavailable" and cap.reason


class TestReviewFixes:
    def test_a_crafted_room_id_is_404_not_500(self, admin, parts):
        for bad in ("99999999999999999999", "99999999999"):
            assert admin.get(f"/incidents/room:r1:alone:{bad}").status_code == 404
            assert admin.post(f"/incidents/room:r1:alone:{bad}/ack").status_code == 404

    def test_an_outage_that_ended_today_opens_for_a_teacher(self, parts):
        from types import SimpleNamespace
        now = datetime.now(timezone.utc)
        raw = SimpleNamespace(kind="camera", raised=now - timedelta(hours=30), ended=now)
        assert parts.store._today_view(raw) is True
        raw.ended = now - timedelta(hours=29)
        assert parts.store._today_view(raw) is False
