"""Insights and the two reports over the API (spec 038, slice 5;
contracts/insights-api.md).

What can lie here: a figure that is not in the records, a zero where nothing
was measured, a comparison built on two days, a percentage that is the mean of
room percentages, a child's name in Insights, a Teacher reading a report, an
audit entry written after the body, a week that is the last 7 days instead of
the nursery's working week, a late pickup invented where the door cannot see
one, and a 5xx where one source is simply not running. Every figure below comes
from a row a real store holds.

The records are on fixed past dates (the working week Sat 5 Dec - Thu 10 Dec
2026), so the tests do not depend on the day they run.
"""

from __future__ import annotations

import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg import config as vgconfig
from vg.alerts.store import AlertStore
from vg.api import app as app_module
from vg.api.live import LiveStore
from fixture_store import MockStore
from vg.areas import AreaStore
from vg.config import CameraConfig
from vg.events.pickups import PickupStore
from vg.events.rollcalls import RollCallStore
from vg.events.rooms import RoomRow, RoomStore
from vg.events.sightings import Sighting, SightingStore
from vg.events.zones import SceneStore
from vg.identity.gallery import FaceGallery
from vg.identity.links import PersonLinks
from vg.ingest.registry import CameraRegistry
from vg.ingest.store import CameraStore

MODEL = "sface-2021dec"
SAT, SUN, MON, TUE, WED, THU = ("2026-12-05", "2026-12-06", "2026-12-07",
                                "2026-12-08", "2026-12-09", "2026-12-10")
FRI = "2026-12-11"
BEFORE_SAT = "2026-11-28"


def unit(seed):
    v = np.random.default_rng(seed).normal(size=128).astype(np.float32)
    return v / np.linalg.norm(v)


def audit(store):
    return [(e.action, e.subject, e.detail) for e in reversed(store.audit(200))]


class Seed:
    """Helpers that put real rows in real stores, at a site-local time."""

    def __init__(self, store, cfg_timezone):
        self.store = store

    def at(self, day: str, hhmm: str) -> datetime:
        start, _ = self.store._day_bounds(day)
        h, m = hhmm.split(":")
        return start + timedelta(hours=int(h), minutes=int(m))


def decision(day, at, **over):
    base = dict(kind="pickup", camera_id="door-1", at=at, local_date=day,
                child_id="adam", child_name="Adam Salem", adult_id="mum",
                adult_name="Mona Salem", relation="mother", family="Salem",
                result="authorised", reason=None, reason_date=None, sure=True,
                child_score=0.9, adult_score=0.9, picture=None)
    base.update(over)
    return SimpleNamespace(**base)


@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    cfg = vgconfig.load()
    gallery = FaceGallery(root / "g.db", model=MODEL, threshold=0.363)
    links = PersonLinks(root / "g.db")
    pickups = PickupStore(root / "g.db", root / "clips" / "pickup")
    sightings = SightingStore(root / "s.db", clock=cfg.timezone)
    cameras = CameraStore(root / "cameras.db")
    cameras.add("door-1", "Front door", "webcam:0", features=("counting",))
    cameras.add("door-2", "Back door", "webcam:1", features=("counting",))
    long_ago = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for pid, name, kind in (("adam", "Adam Salem", "Child"),
                            ("lily", "Lily Hassan", "Child"),
                            ("mum", "Mona Salem", "Adult"),
                            ("ann", "Ann Teacher", "Teacher"),
                            ("bob", "Bob Teacher", "Teacher")):
        gallery.add_person(pid, name, kind, created_at=long_ago)
        gallery.add_embedding(pid, unit(abs(hash(pid)) % 1000), MODEL)
    alerts = AlertStore(root / "alerts.db")
    rooms = RoomStore(root / "rooms.db")
    areas = AreaStore(root / "areas.db")
    scenes = SceneStore(root / "scenes.db")
    rollcalls = RollCallStore(root / "g.db")
    sun = rooms.create(RoomRow(id="", name="Sunflowers", camera_id="door-1",
                               polygon=((0, 0), (1, 0), (1, 1)), places=12,
                               target_ratio=6), "admin")
    rose = rooms.create(RoomRow(id="", name="Roses", camera_id="door-2",
                                polygon=((0, 0), (1, 0), (1, 1)), places=10,
                                target_ratio=5), "admin")
    registry = CameraRegistry([CameraConfig.parse(
        {"id": "door-1", "name": "Front door", "source": "webcam:0",
         "features": ["counting"]}, "door-1")])
    store = LiveStore(config=cfg, registry=registry, gallery=gallery,
                      sightings=sightings, cameras=cameras, alerts_store=alerts,
                      room_store=rooms, area_store=areas, scenes=scenes,
                      pickup_store=pickups, rollcall_store=rollcalls, links=links)
    store.outage_writer = SimpleNamespace(alive=True)
    for w in ("rooms_worker", "zones_worker", "pickup_worker"):
        setattr(store, w, SimpleNamespace())
    pickups.set_door("door-1", "pickup", "admin")
    pickups.set_door("door-2", "arrival", "admin")
    yield SimpleNamespace(store=store, alerts=alerts, rooms=rooms, scenes=scenes,
                          pickups=pickups, sightings=sightings, sun=sun,
                          rose=rose, seed=Seed(store, cfg.timezone), root=root)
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


def watch(parts, room, day, plan):
    """`plan` = [(hh:mm, state), ...]; the last entry closes the day."""
    for hhmm, state in plan:
        parts.rooms.change_state(room.id, state, parts.seed.at(day, hhmm))


def watched_day(parts, room, day, alone=None):
    """08:00 - 12:00 with a teacher; `alone` = ("09:00", "09:06") a stretch alone."""
    plan = [("08:00", "withTeacher")]
    if alone:
        plan += [(alone[0], "alone"), (alone[1], "withTeacher")]
    plan.append(("12:00", "notWatched"))
    watch(parts, room, day, plan)


def seen(parts, pid, day, hhmm, camera="door-1"):
    parts.sightings.record(Sighting(
        person_id=pid, camera_id=camera, seen_at=parts.seed.at(day, hhmm),
        confidence=0.9, model=MODEL), force=True)


@pytest.fixture
def week(parts):
    """A working week of records. Rooms were watched Mon - Thu (4 days, one
    6-minute stretch alone on Tue); staff were seen Mon - Thu; the doors read
    two children arriving on Tue and one on Wed and two pickups on Tue."""
    for day in (MON, TUE, WED, THU):
        watched_day(parts, parts.sun, day,
                    alone=("09:00", "09:06") if day == TUE else None)
    # The second room has 5 minutes on Thursday: under the 10-minute floor.
    watch(parts, parts.rose, THU, [("10:00", "withTeacher"), ("10:05", "notWatched")])

    for day, (ann, bob) in {MON: ("07:45", "07:50"), TUE: ("07:45", "08:30"),
                            WED: ("07:40", None), THU: ("07:45", "07:50")}.items():
        seen(parts, "ann", day, ann)
        if bob:
            seen(parts, "bob", day, bob)

    for hhmm, lo, hi, low in (("08:10", 4, 6, 0), ("08:11", 5, 7, 1), ("08:12", 5, 5, 0)):
        parts.rooms.add_sample(parts.sun.id, parts.seed.at(THU, hhmm), lo, hi, 1, bool(low))

    arr = lambda day, hhmm, pid, name: parts.pickups.record(decision(    # noqa: E731
        day, parts.seed.at(day, hhmm), kind="arrival", camera_id="door-2",
        child_id=pid, child_name=name, adult_id=None, adult_name=None,
        relation=None, family=None))
    arr(TUE, "07:50", "adam", "Adam Salem")
    arr(TUE, "08:10", "lily", "Lily Hassan")
    arr(WED, "07:55", "adam", "Adam Salem")
    parts.pickups.record(decision(TUE, parts.seed.at(TUE, "14:40")))
    parts.pickups.record(decision(
        TUE, parts.seed.at(TUE, "14:50"), child_id="lily", child_name="Lily Hassan",
        adult_id=None, adult_name=None, relation=None, result="notAuthorised",
        reason="noAdult", sure=False))

    started = parts.seed.at(TUE, "09:00")
    parts.rooms.raise_alert(parts.sun.id, "alone", started, started)
    parts.rooms.end_alert(parts.sun.id, "alone", started, started + timedelta(minutes=6))
    parts.alerts.ack(f"room:{parts.sun.id}:alone:{int(started.timestamp())}",
                     "Sara", started + timedelta(seconds=90))
    parts.scenes.open("door-1", parts.seed.at(WED, "10:00"))
    return parts


def get(client, path, **params):
    r = client.get(path, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def block_reasons(doc):
    return {k: (doc[k]["state"], doc[k].get("reason"))
            for k in ("supervision", "heat", "ratio", "occupancy", "alerts",
                      "staff", "pickups", "live")}


# ---------------------------------------------------------------------------
# Insights: every figure from the records
# ---------------------------------------------------------------------------

class TestInsightsWeek:
    def test_the_week_is_the_working_week_so_far(self, admin, week):
        doc = get(admin, "/insights", period="week", date=THU)
        assert doc["fromDate"] == SAT and doc["toDate"] == THU
        # Saturday to Thursday: the nursery's working days, never "last 7 days".
        assert doc["days"] == [SAT, SUN, MON, TUE, WED, THU]
        assert doc["period"] == "week"
        assert doc["targets"]["supervised"] == 0.98
        assert doc["targets"]["aloneWeekMinutes"] == 5

    def test_supervision_is_summed_seconds_not_a_mean_of_percentages(self, admin, week):
        doc = get(admin, "/insights", period="week", date=THU)
        sup = doc["supervision"]
        assert sup["state"] == "live" and sup["recordedDays"] == 4
        # 4 days x 4 h with a teacher, minus 6 minutes alone, over the same.
        assert sup["overall"]["value"] == pytest.approx((4 * 240 - 6) / (4 * 240))
        assert sup["overall"]["unit"] == "fraction"
        sunflowers = next(r for r in sup["rooms"] if r["name"] == "Sunflowers")
        assert sunflowers["aloneSeconds"] == 360
        assert sunflowers["aloneEpisodes"] == 1
        assert sunflowers["measuredSeconds"] == 4 * 4 * 3600
        # One value per nursery day; the days nothing was recorded are null.
        assert sunflowers["dailySupervised"][:2] == [None, None]
        assert sunflowers["dailySupervised"][2] == 1.0
        assert sunflowers["dailySupervised"][3] == pytest.approx(234 / 240)
        assert sunflowers["dailyAloneSeconds"] == [None, None, 0, 360, 0, 0]

    def test_a_room_under_ten_minutes_is_not_measured_not_perfect(self, admin, week):
        sup = get(admin, "/insights", period="week", date=THU)["supervision"]
        roses = next(r for r in sup["rooms"] if r["name"] == "Roses")
        assert roses["state"] == "noData"
        assert roses["supervised"] is None
        assert roses["aloneSeconds"] is None            # unmeasured, never 0
        assert roses["status"] == "noData"
        assert sup["rooms"][-1]["name"] == "Roses"      # nulls last

    def test_the_heat_map_puts_the_alone_minutes_in_their_slot(self, admin, week):
        heat = get(admin, "/insights", period="week", date=THU)["heat"]
        assert heat["state"] == "live"
        assert heat["totalAlone"] == {"value": 6, "unit": "minutes", "n": 4}
        assert heat["episodes"] == 1
        sun = next(r for r in heat["rows"] if r["name"] == "Sunflowers")
        i = heat["slots"].index("09:00")
        assert sun["minutes"][i] == 6
        # 07:00 was never watched: hatched (null), not 0.
        assert sun["minutes"][heat["slots"].index("07:00")] is None
        assert heat["comment"]["key"] == "heat.peakWindow"
        assert heat["comment"]["params"]["from"] == "09:00"
        assert heat["comment"]["params"]["totalMin"] == 6

    def test_the_five_measures_carry_value_target_and_series(self, admin, week):
        doc = get(admin, "/insights", period="week", date=THU)
        by = {m["key"]: m for m in doc["measures"]}
        assert list(by) == ["supervision", "alone", "staffOnTime", "pickups",
                            "unknownAdults"]
        assert by["alone"]["value"] == {"value": 6, "unit": "minutes", "n": 4}
        assert by["alone"]["target"] == {"op": "atMost", "value": 5, "met": False}
        assert by["supervision"]["target"]["met"] is True        # 0.99375 >= 0.98
        assert by["staffOnTime"]["value"]["value"] == pytest.approx(0.75)
        assert by["staffOnTime"]["target"]["met"] is False
        assert by["pickups"]["value"]["value"] == 2
        assert by["pickups"]["series"] == [None, None, None, 2, None, None]
        assert by["alone"]["series"] == [None, None, 0, 6, 0, 0]
        assert by["alone"]["seriesDays"] == doc["days"]
        # Nothing was recorded the week before: no comparison, no invented one.
        assert by["supervision"]["usual"] == {"state": "noEarlier", "usual": None,
                                              "diff": None}
        # The owner's model is not installed: always unavailable, never counted.
        unknown = by["unknownAdults"]
        assert unknown["state"] == "unavailable"
        assert unknown["reason"] == "unknownAdultOff"
        assert unknown["value"]["value"] is None and unknown["target"] is None

    def test_staff_on_time_and_who_was_late(self, admin, week):
        staff = get(admin, "/insights", period="week", date=THU)["staff"]
        assert staff["state"] == "live" and staff["recordedDays"] == 4
        # 8 expected, 6 on time, Bob late once and absent once.
        assert staff["overall"]["value"] == pytest.approx(0.75)
        assert [m["value"] for m in staff["onTime"]] == [
            None, None, 1.0, 0.5, 0.5, 1.0]
        assert staff["lateStaff"] == [{"personId": "bob", "name": "Bob Teacher",
                                       "late": 1, "absent": 1}]
        assert staff["comment"]["key"] == "staff.weakest"

    def test_pickups_and_the_late_one_the_door_cannot_see(self, admin, week):
        pickups = get(admin, "/insights", period="week", date=THU)["pickups"]
        assert pickups["state"] == "live" and pickups["recordedDays"] == 1
        assert pickups["total"]["value"] == 2
        assert pickups["wrongAdult"]["value"] == 1
        # The door stops watching at closing, so a late pickup is unobservable:
        # null with a reason, never "0 late".
        assert pickups["late"]["value"] is None
        assert pickups["lateReason"] == "pickupWindowEndsEarly"
        assert pickups["reasonParams"] == {"windowEnd": "16:00", "closing": "16:00"}
        assert pickups["closing"] == "16:00"
        assert sum(pickups["counts"]) == 2
        assert pickups["bucketStarts"][0] == "13:00"

    def test_alerts_by_day_response_and_the_kinds_not_running(self, admin, week):
        alerts = get(admin, "/insights", period="week", date=THU)["alerts"]
        assert alerts["state"] == "live"
        assert [d["date"] for d in alerts["byDay"]] == [SAT, SUN, MON, TUE, WED, THU]
        tue = alerts["byDay"][3]["byKind"]
        assert tue["alone"] == 1 and tue["notAuthorised"] == 1
        assert "unknownAdult" not in tue                     # never drawn as 0
        assert alerts["unavailableKinds"] == ["unknownAdult"]
        assert set(alerts["kindsPresent"]) == {"alone", "notAuthorised", "danger"}
        assert alerts["response"]["answered"] == 1
        assert alerts["response"]["averageSeconds"] == 90
        assert alerts["response"]["slowestSeconds"] == 90
        assert alerts["response"]["slowestPlace"] == "Sunflowers"
        assert alerts["response"]["total"] == 3
        assert alerts["response"]["open"] == 2               # the pickup and the scene
        assert alerts["comment"]["key"] == "alerts.summary"
        assert alerts["responseComment"]["key"] == "response.summary"

    def test_occupancy_and_ratio_come_from_the_samples(self, admin, week):
        doc = get(admin, "/insights", period="week", date=THU)
        occ = doc["occupancy"]
        assert occ["state"] == "live" and occ["scope"] == "rooms"
        assert occ["peak"] == 7 and occ["peakDay"] == THU and occ["peakAt"] == "08:11"
        assert occ["samplesSince"] == THU
        sun = next(r for r in doc["supervision"]["rooms"] if r["name"] == "Sunflowers")
        assert sun["samples"] == 3
        assert sun["belowRatio"] == pytest.approx(1 / 3)
        assert sun["avgChildren"] == pytest.approx(5.3)
        assert sun["peakChildren"] == 7
        assert doc["ratio"]["state"] == "live"
        assert doc["ratio"]["comment"]["key"] == "ratio.worst"

    def test_the_month_is_the_calendar_month_so_far(self, admin, week):
        doc = get(admin, "/insights", period="month", date=THU)
        assert doc["fromDate"] == "2026-12-01" and doc["toDate"] == THU
        assert doc["days"][0] == "2026-12-01"
        by = {m["key"]: m for m in doc["measures"]}
        # A month has no alone target and no late-pickup target.
        assert by["alone"]["target"] is None and by["pickups"]["target"] is None
        assert by["supervision"]["target"] is not None

    def test_no_child_name_anywhere_in_insights(self, admin, week):
        text = json.dumps(get(admin, "/insights", period="week", date=THU))
        for name in ("Adam", "Lily", "Salem", "Hassan", "Mona"):
            assert name not in text
        assert "Bob Teacher" in text       # staff names are the Manager's own page


class TestThinHistory:
    def test_a_day_nothing_recorded_on_is_no_data_never_zero(self, admin, week):
        doc = get(admin, "/insights", period="today", date=SUN)
        assert doc["days"] == [SUN]
        assert doc["supervision"]["state"] == "noData"
        assert doc["supervision"]["reason"] == "notEnoughRecorded"
        assert doc["supervision"]["overall"]["value"] is None
        assert doc["staff"]["state"] == "noData"
        assert doc["pickups"]["state"] == "noData"
        for m in doc["measures"]:
            assert m["value"]["value"] is None
            assert m["usual"]["state"] == "noEarlier"
        assert doc["heat"]["totalAlone"]["value"] is None

    def test_two_earlier_days_is_not_a_usual(self, admin, week):
        # Thursday's "usual" would be Mon, Tue, Wed = 3 recorded days: enough.
        thu = {m["key"]: m for m in get(admin, "/insights", period="today",
                                        date=THU)["measures"]}
        assert thu["supervision"]["usual"]["state"] != "noEarlier"
        assert thu["supervision"]["usual"]["usual"] == pytest.approx(
            (1.0 + 234 / 240 + 1.0) / 3)
        # Wednesday has two earlier recorded days only (Mon, Tue): no usual.
        wed = {m["key"]: m for m in get(admin, "/insights", period="today",
                                        date=WED)["measures"]}
        assert wed["supervision"]["usual"] == {"state": "noEarlier", "usual": None,
                                               "diff": None}

    def test_a_rest_day_says_so_on_every_block(self, admin, week):
        doc = get(admin, "/insights", period="today", date=FRI)
        assert doc["days"] == []
        for key in ("supervision", "staff", "pickups", "alerts"):
            assert doc[key]["state"] == "noData"
            assert doc[key]["reason"] == "restDay"

    def test_samples_not_started_before_the_first_one(self, user_store, parts, authed):
        # Rooms were watched, but no minute was ever sampled.
        watched_day(parts, parts.sun, MON)
        from vg.api.app import create_app

        app_module.set_store(parts.store)
        application = create_app()
        application.state.users = user_store
        doc = get(authed(application), "/insights", period="today", date=MON)
        assert doc["occupancy"]["state"] == "noData"
        assert doc["occupancy"]["reason"] == "samplesNotStarted"
        assert doc["ratio"]["reason"] == "samplesNotStarted"
        room = doc["supervision"]["rooms"][0]
        assert room["belowRatio"] is None and room["avgChildren"] is None
        app_module.set_store(MockStore())


class TestDegradation:
    def test_a_missing_source_is_a_block_not_a_5xx(self, user_store, authed, tmp_path):
        alerts = AlertStore(tmp_path / "alerts.db")
        store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]),
                          alerts_store=alerts)
        app_module.set_store(store)
        from vg.api.app import create_app

        application = create_app()
        application.state.users = user_store
        try:
            doc = get(authed(application), "/insights", period="today")
        finally:
            app_module.set_store(MockStore())
            alerts.close_db()
        assert doc["supervision"] == {**doc["supervision"], "state": "unavailable",
                                      "reason": "roomsOff"}
        assert doc["staff"]["reason"] == "recognitionOff"
        assert doc["pickups"]["reason"] == "noPickupDoor"
        assert doc["live"]["reason"] == "roomsOff"
        assert doc["alerts"]["state"] in ("live", "noData")
        by = {m["key"]: m for m in doc["measures"]}
        assert by["supervision"]["state"] == "unavailable"
        assert by["supervision"]["value"]["value"] is None

    def test_503_only_when_nothing_at_all_can_be_read(self, admin, bare_live_store):
        app_module.set_store(bare_live_store)
        try:
            for path in ("/insights?period=today", "/reports/daily",
                         "/reports/weekly", "/reports"):
                assert admin.get(path).status_code == 503, path
        finally:
            app_module.set_store(MockStore())

    def test_demo_mode_has_no_sample_report(self, user_store, authed):
        from vg.api.app import create_app

        app_module.set_store(MockStore())
        application = create_app()
        application.state.users = user_store
        client = authed(application)
        assert client.get("/insights?period=today").status_code == 503
        assert client.get("/reports/daily").status_code == 503

    def test_the_capability_is_live_when_a_record_is_open(self, admin, parts):
        caps = {c["key"]: c for c in get(admin, "/system/capabilities")}
        assert caps["insights"]["state"] == "live"


class TestAccess:
    PATHS = ("/insights?period=today", "/reports", "/reports/daily",
             "/reports/weekly")

    @pytest.mark.parametrize("path", PATHS)
    def test_a_teacher_is_refused_by_path(self, teacher, week, path):
        assert teacher.get(path).status_code == 403
        assert teacher.get(path, headers={"X-Role": "admin"}).status_code == 403

    @pytest.mark.parametrize("path", PATHS)
    def test_a_manager_reads_them(self, admin, week, path):
        assert admin.get(path).status_code == 200

    @pytest.mark.parametrize("path", PATHS)
    def test_nobody_without_a_session_reads_them(self, app, path):
        from fastapi.testclient import TestClient

        assert TestClient(app).get(path).status_code == 401

    @pytest.mark.parametrize("path", ("/insights", "/reports/daily", "/reports"))
    def test_nothing_here_writes(self, admin, path):
        for method in ("post", "put", "delete"):
            assert getattr(admin, method)(path).status_code in (404, 405)


class TestQueryChecks:
    @pytest.mark.parametrize("query", [
        "/insights", "/insights?period=year", "/insights?period=today&date=nope",
        "/insights?period=today&date=2999-01-01",
        "/reports/daily?date=2026-13-45", "/reports/daily?date=2999-01-01",
        "/reports/weekly?from=nope", "/reports/weekly?from=2999-01-01",
        "/reports?kind=monthly", "/reports?limit=0", "/reports?limit=61",
    ])
    def test_bad_input_is_a_422(self, admin, week, query):
        assert admin.get(query).status_code == 422

    def test_a_weekly_report_must_start_on_the_working_weeks_start(self, admin, week):
        r = admin.get("/reports/weekly", params={"from": SUN})
        assert r.status_code == 422
        assert SAT in r.json()["detail"]           # the message names the right start


# ---------------------------------------------------------------------------
# The daily report
# ---------------------------------------------------------------------------

class TestDailyReport:
    def test_a_day_of_records(self, admin, week):
        doc = get(admin, "/reports/daily", date=TUE)
        assert doc["kind"] == "daily" and doc["dateFrom"] == doc["dateTo"] == TUE
        assert doc["ref"] == "VG-D-2026-12-08" or doc["ref"].endswith("-D-2026-12-08")
        assert doc["days"] == [TUE]
        assert doc["final"] is True                       # a past date
        assert doc["comparedWith"] is None
        assert doc["sources"] == ["rooms", "staff", "arrival", "pickup"]
        assert doc["generatedAt"]["utc"]
        assert doc["heat"] is None                        # weekly page 2 only
        by = {m["key"]: m for m in doc["measures"]}
        assert by["alone"]["value"]["value"] == 6
        assert by["alone"]["target"] == {"op": "atMost", "value": 0, "met": False}
        assert by["alone"]["sub"] == {"key": "m.alone.sub", "params": {
            "n": 1, "room": "Sunflowers", "times": "09:00"}}
        assert by["staffOnTime"]["sub"]["key"] == "m.staff.sub"
        assert by["staffOnTime"]["sub"]["params"]["lateName"] == "Bob Teacher"
        assert by["staffOnTime"]["sub"]["params"]["lateMin"] == 30
        assert by["pickups"]["sub"]["params"] == {"wrong": 1}

    def test_the_summary_lines_are_rule_keys_and_numbers(self, admin, week):
        doc = get(admin, "/reports/daily", date=TUE)
        keys = [c["key"] for c in doc["summary"]]
        assert keys[0] == "day.attention"
        assert "day.attendance" in keys and "day.supervision" in keys
        assert "day.aloneRoom" in keys and "day.alerts" in keys
        attendance = next(c for c in doc["summary"] if c["key"] == "day.attendance")
        assert attendance["params"] == {"came": 2, "enrolled": 2}
        alerts = next(c for c in doc["summary"] if c["key"] == "day.alerts")
        assert alerts["params"]["total"] == 2 and alerts["params"]["open"] == 1
        for c in doc["summary"]:
            assert all(not isinstance(v, str) or len(v) < 40
                       for v in c["params"].values())    # no sentence in a param

    def test_children_come_from_the_arrival_door(self, admin, week):
        tue = get(admin, "/reports/daily", date=TUE)["children"]
        assert tue["state"] == "live"
        assert (tue["enrolled"], tue["came"], tue["absent"]) == (2, 2, 0)
        assert tue["firstArrival"] == "07:50"
        assert tue["avgArrival"] == "08:00"
        assert tue["absentList"] == []
        wed = get(admin, "/reports/daily", date=WED)["children"]
        assert (wed["enrolled"], wed["came"], wed["absent"]) == (2, 1, 1)
        assert wed["absentList"] == [{"personId": "lily", "name": "Lily Hassan",
                                      "roomName": None}]
        # Monday had a door but nobody was read: not "absent", just not measured.
        mon = get(admin, "/reports/daily", date=MON)["children"]
        assert mon["state"] == "noData" and mon["reason"] == "noArrivalsRecorded"
        assert mon["enrolled"] is None and mon["absent"] is None

    def test_pickups_and_exceptions_name_the_child_in_the_report(self, admin, week):
        pk = get(admin, "/reports/daily", date=TUE)["pickups"]
        assert pk["state"] == "live"
        # Both children went home: the one collected by an authorised adult
        # and Lily, whose row is "not authorised". `home` counts every row.
        assert pk["home"] == 2 and pk["adults"] == 1
        assert pk["wrongAdult"]["value"] == 1
        assert pk["late"]["value"] is None
        assert pk["lateReason"] == "pickupWindowEndsEarly"
        assert pk["unknownAdults"] == "off"
        assert pk["byRelation"] == [{"relation": "mother", "count": 1}]
        assert [e["childName"] for e in pk["exceptions"]] == ["Lily Hassan"]
        assert pk["exceptions"][0]["result"] == "notAuthorised"
        assert pk["exceptions"][0]["late"] is False

    def test_staff_rows_for_the_day(self, admin, week):
        staff = get(admin, "/reports/daily", date=TUE)["staff"]
        assert staff["state"] == "live"
        assert (staff["came"], staff["expected"], staff["onTime"], staff["late"],
                staff["absent"]) == (2, 2, 1, 1, 0)
        rows = {r["name"]: r for r in staff["rows"]}
        assert rows["Bob Teacher"]["status"] == "late"
        assert rows["Bob Teacher"]["lateMinutes"] == 30
        assert rows["Bob Teacher"]["firstIn"] == "08:30"
        assert rows["Ann Teacher"]["status"] == "onTime"

    def test_events_log_has_the_answer_and_never_a_person(self, admin, week):
        events = get(admin, "/reports/daily", date=TUE)["events"]
        assert events["state"] == "live"
        assert (events["total"], events["answered"], events["open"]) == (2, 1, 1)
        assert events["averageSeconds"] == 90
        kinds = [(e["kind"], e["placeName"], e["status"]) for e in events["items"]]
        assert ("alone", "Sunflowers", "resolved") in kinds
        assert ("notAuthorised", "Front door", "open") in kinds
        alone = next(e for e in events["items"] if e["kind"] == "alone")
        assert alone["acknowledgedBy"] == "Sara" and alone["seconds"] == 90

    def test_danger_areas_count_entries(self, admin, week):
        wed = get(admin, "/reports/daily", date=WED)["danger"]
        assert wed["state"] == "live"
        assert [(a["entries"], a["times"]) for a in wed["areas"]] == [(1, ["10:00"])]
        # No area was entered on Tuesday and none is drawn: no area is listed,
        # and the block is live (a watched day with nothing to say).
        tue = get(admin, "/reports/daily", date=TUE)["danger"]
        assert tue["state"] == "live" and tue["areas"] == []

    def test_timelines_and_hours(self, admin, week):
        doc = get(admin, "/reports/daily", date=TUE)
        names = [t["name"] for t in doc["timelines"]]
        assert set(names) == {"Sunflowers", "Roses"}
        sun = next(t for t in doc["timelines"] if t["name"] == "Sunflowers")
        states = [s["state"] for s in sun["segments"] if s["state"] != "notWatched"]
        assert states == ["withTeacher", "alone", "withTeacher"]
        assert doc["hoursFrom"] == "06:30" and doc["hoursTo"] == "16:00"
        assert doc["timelineTo"]["utc"] > doc["timelineFrom"]["utc"]

    def test_follow_ups_are_suggestions_with_no_owner_and_no_cause(self, admin, week):
        ups = get(admin, "/reports/daily", date=TUE)["followUps"]
        keys = [u["action"]["key"] for u in ups]
        assert "fu.checkPickups" in keys and "fu.openAlerts" in keys
        for u in ups:
            assert set(u) == {"action", "why"}                   # no owner, no date

    def test_a_day_with_no_records_is_still_a_200(self, admin, week):
        doc = get(admin, "/reports/daily", date=SUN)
        assert doc["sources"] == []
        assert doc["rooms"] == [] or all(r["state"] == "noData" for r in doc["rooms"])
        assert doc["roomsState"]["state"] == "noData"
        assert doc["summary"] == []
        assert all(m["value"]["value"] is None for m in doc["measures"])

    def test_today_is_not_final_before_the_report_time(self, admin, parts):
        doc = get(admin, "/reports/daily")
        today = parts.store.site_today()
        assert doc["dateFrom"] == today
        site_now = parts.store.clock.local(datetime.now(timezone.utc))
        hours = parts.store.hours()
        ready = (site_now.weekday() in hours.working_days
                 and site_now.strftime("%H:%M") >= "16:30")
        assert doc["final"] is ready


# ---------------------------------------------------------------------------
# The weekly report
# ---------------------------------------------------------------------------

class TestWeeklyReport:
    def test_a_working_week_against_the_one_before(self, admin, week):
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        assert doc["kind"] == "weekly"
        assert doc["dateFrom"] == SAT and doc["dateTo"] == THU[:8] + "11"
        assert doc["days"] == [SAT, SUN, MON, TUE, WED, THU]
        assert doc["ref"].endswith("-W-2026-W50")
        assert doc["final"] is True
        assert doc["comparedWith"] is None            # nothing recorded before it
        assert len(doc["dayRows"]) == 6
        assert doc["dayRows"][0]["supervised"] is None
        assert doc["dayRows"][3]["aloneMinutes"] == 6
        assert doc["dayRows"][3]["childrenCame"] == 2
        assert doc["dayRows"][3]["pickups"] == 2
        assert doc["dayRows"][4]["dangerEntries"] == 1
        assert doc["dayRows"][5]["dangerEntries"] == 0
        week_row = doc["weekRow"]
        assert week_row["date"] is None
        assert week_row["aloneMinutes"] == 6 and week_row["pickups"] == 2
        assert week_row["staffOnTime"] == pytest.approx(0.75)

    def test_targets_met_counts_only_figures_that_exist(self, admin, week):
        tm = get(admin, "/reports/weekly", **{"from": SAT})["targetsMet"]
        # supervision met, alone missed (6 > 5), staff missed, pickups missed (wrong 1).
        assert (tm["met"], tm["of"]) == (1, 4)
        assert tm["beforeMet"] is None and tm["beforeOf"] is None

    def test_went_well_and_needs_attention_are_keys(self, admin, week):
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        well = [c["key"] for c in doc["wentWell"]]
        attn = [c["key"] for c in doc["needsAttention"]]
        assert "well.supervisionMet" in well
        assert attn[0] == "attn.wrongAdult"
        assert "attn.aloneTotal" in attn and "attn.staffLate" not in attn
        assert len(attn) <= 5 and len(well) <= 5
        assert [c["key"] for c in doc["summary"]][0] == "week.supervision"

    def test_the_week_sections(self, admin, week):
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        assert doc["heat"]["state"] == "live"
        assert doc["heat"]["totalAlone"]["value"] == 6
        children = doc["children"]
        assert children["state"] == "live" and children["recordedDays"] == 2
        assert children["attendance"] == pytest.approx(3 / 4)
        assert children["absentDays"] == 1
        assert children["cameByDay"] == [None, None, None, 2, 1, None]
        assert children["mostAbsent"] == [{
            "personId": "lily", "name": "Lily Hassan", "roomName": None,
            "daysAbsent": 1, "ofDays": 2}]
        assert children["peakAtOnce"] == 7
        staff = doc["staff"]
        week_rows = {r["name"]: r for r in staff["weekRows"]}
        assert [c["status"] for c in week_rows["Bob Teacher"]["cells"]] == [
            "notRecorded", "notRecorded", "onTime", "late", "absent", "onTime"]
        assert week_rows["Bob Teacher"]["late"] == 1
        assert staff["daysExpected"] == [None, None, 2, 2, 2, 2]
        assert doc["events"]["byDayAverageSeconds"] == [None, None, None, 90, None, None]
        assert [a["byDay"] for a in doc["danger"]["areas"]] == [[None, None, 0, 0, 1, 0]]   # Sat/Sun: nothing recorded

    def test_the_default_is_the_last_full_working_week(self, admin, parts):
        doc = get(admin, "/reports/weekly")
        today = date.fromisoformat(parts.store.site_today())
        start = date.fromisoformat(doc["dateFrom"])
        assert start.weekday() == 5                       # Saturday: the week's start
        assert start < today - timedelta(days=0) and (today - start).days <= 13
        assert date.fromisoformat(doc["dateTo"]) == start + timedelta(days=6)

    def test_the_current_week_is_allowed_and_not_final(self, admin, parts):
        today = date.fromisoformat(parts.store.site_today())
        start = today - timedelta(days=(today.weekday() - 5) % 7)
        doc = get(admin, "/reports/weekly", **{"from": start.isoformat()})
        assert doc["final"] is False
        assert doc["dateTo"] == (start + timedelta(days=6)).isoformat()

    def test_the_week_before_is_compared_when_it_was_recorded(self, user_store, week, authed):
        # Give the week before three recorded room days: now there is a "before".
        # The week itself has four recorded room days, so the week before
        # needs four too, or a sum of alone minutes is not comparable.
        for day in ("2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"):
            watched_day(week, week.sun, day, alone=("09:00", "09:30"))
        from vg.api.app import create_app

        app_module.set_store(week.store)
        application = create_app()
        application.state.users = user_store
        doc = get(authed(application), "/reports/weekly", **{"from": SAT})
        assert doc["comparedWith"] == [BEFORE_SAT, "2026-12-04"]
        by = {m["key"]: m for m in doc["measures"]}
        assert by["supervision"]["before"]["value"] == pytest.approx(210 / 240)
        assert by["supervision"]["usual"]["state"] == "better"
        assert by["alone"]["before"]["value"] == 120
        assert by["alone"]["usual"]["state"] == "better"
        assert doc["targetsMet"]["beforeOf"] is not None
        app_module.set_store(MockStore())


# ---------------------------------------------------------------------------
# Audit, and the list of reports
# ---------------------------------------------------------------------------

class TestAudit:
    def test_opening_a_report_is_audited_before_the_body_is_built(self, admin, week, monkeypatch):
        store = week.store
        seen_in_audit = []
        real = store._ix_report

        def spy(*args, **kwargs):
            seen_in_audit.append(audit(store))
            return real(*args, **kwargs)

        monkeypatch.setattr(store, "_ix_report", spy)
        get(admin, "/reports/daily", date=TUE)
        get(admin, "/reports/weekly", **{"from": SAT})
        assert ("report.view", "daily 2026-12-08", "") in seen_in_audit[0]
        assert ("report.view", "weekly 2026-12-05", "") in seen_in_audit[1]

    def test_the_entry_holds_no_name_and_insights_and_the_list_write_none(self, admin, week):
        get(admin, "/insights", period="week", date=THU)
        get(admin, "/reports")
        assert [a for a in audit(week.store) if a[0] == "report.view"] == []
        get(admin, "/reports/daily", date=TUE)
        entries = [a for a in audit(week.store) if a[0] == "report.view"]
        assert entries == [("report.view", "daily 2026-12-08", "")]

    def test_a_refused_date_writes_nothing(self, admin, week):
        admin.get("/reports/daily", params={"date": "2999-01-01"})
        admin.get("/reports/weekly", params={"from": SUN})
        # The route refuses before the body; whatever is written holds no name.
        for _a, subject, detail in audit(week.store):
            assert "Adam" not in (subject or "") + (detail or "")


class TestReportList:
    def test_recorded_days_newest_first_with_today(self, admin, week, parts):
        doc = get(admin, "/reports", kind="daily", limit=60)
        dates = [i["dateFrom"] for i in doc["items"]]
        assert dates == sorted(dates, reverse=True)
        assert parts.store.site_today() in dates              # today is always listed
        for d in (MON, TUE, WED, THU):
            assert d in dates
        assert SUN not in dates and FRI not in dates          # nothing recorded
        tue = next(i for i in doc["items"] if i["dateFrom"] == TUE)
        assert tue["final"] is True and tue["kind"] == "daily"
        assert tue["dateTo"] == TUE
        assert tue["readyAt"] is not None
        assert doc["dailyTime"] == "16:30" and doc["weeklyTime"] == "08:00"

    def test_weekly_items_and_the_notice_states(self, admin, week):
        doc = get(admin, "/reports", kind="weekly", limit=3)
        sat = next(i for i in doc["items"] if i["dateFrom"] == SAT)
        assert sat["dateTo"] == "2026-12-11" and sat["final"] is True
        # Nothing was sent and no rule is on: said plainly, never "sent".
        assert sat["notice"] == "sendingOff"
        assert all(i["kind"] == "weekly" for i in doc["items"])

    def test_a_logged_row_decides_the_notice(self, admin, week):
        week.alerts.add_row("report:daily:2026-12-08", "report", "sent",
                            at=datetime.now(timezone.utc), channel="email")
        week.alerts.add_row("report:daily:2026-12-09", "report", "skipped",
                            at=datetime.now(timezone.utc), reason="reportMissed")
        items = {i["dateFrom"]: i for i in get(admin, "/reports", kind="daily",
                                               limit=60)["items"]}
        assert items[TUE]["notice"] == "sent" and items[TUE]["noticeAt"] is not None
        assert items[WED]["notice"] == "skipped"
        assert items[THU]["notice"] != "sent"

    def test_the_list_writes_no_audit_entry(self, admin, week):
        get(admin, "/reports")
        assert not [a for a in audit(week.store) if a[0].startswith("report")]


# ---------------------------------------------------------------------------
# Honest claims: rounding, drills, thin comparison windows (slice 5, round 1)
# ---------------------------------------------------------------------------

def _watch_with_blip(parts, room, day, seconds=20):
    """08:00 - 12:00 with a teacher and one stretch alone of `seconds`."""
    at = parts.seed.at(day, "09:00")
    parts.rooms.change_state(room.id, "withTeacher", parts.seed.at(day, "08:00"))
    parts.rooms.change_state(room.id, "alone", at)
    parts.rooms.change_state(room.id, "withTeacher", at + timedelta(seconds=seconds))
    parts.rooms.change_state(room.id, "notWatched", parts.seed.at(day, "12:00"))


class TestRoundedZeroIsNotNone:
    def test_twenty_seconds_alone_is_not_none_alone(self, admin, parts):
        _watch_with_blip(parts, parts.sun, MON)
        doc = get(admin, "/reports/daily", date=MON)
        alone = next(m for m in doc["measures"] if m["key"] == "alone")
        assert alone["value"]["value"] == 0                  # rounds to 0 minutes
        assert alone["target"]["met"] is False               # but 0 min is not met
        assert "well.noAlone" not in [c["key"] for c in doc["summary"]]
        ins = get(admin, "/insights", period="today", date=MON)
        assert (ins["heat"]["comment"] or {}).get("key") != "heat.noneAlone"

    def test_a_clean_day_still_says_none_alone(self, admin, parts):
        watched_day(parts, parts.sun, MON)
        ins = get(admin, "/insights", period="today", date=MON)
        assert ins["heat"]["comment"]["key"] == "heat.noneAlone"
        alone = next(m for m in ins["measures"] if m["key"] == "alone")
        assert alone["target"]["met"] is True


class TestDrillsAreNotAlerts:
    def test_roll_call_is_not_in_the_alert_total(self):
        from vg.api.insights import InsightsMixin

        def item(kind, status, sec):
            return SimpleNamespace(
                kind=kind, status=status, id=f"{kind}{sec}",
                acknowledged=SimpleNamespace(seconds=sec) if sec else None)

        ans = InsightsMixin._ix_answers([item("alone", "closed", 30),
                                         item("rollCall", "open", None)])
        assert (ans["total"], ans["answered"], ans["open"]) == (1, 1, 0)


class TestThinBefore:
    def _before(self, parts, days):
        for day in days:
            _watch_with_blip(parts, parts.sun, day, seconds=600)   # 10 min alone
            seen(parts, "ann", day, "07:45")

    def test_two_earlier_days_give_no_before_figures(self, admin, week):
        self._before(week, ("2026-11-30", "2026-12-01"))
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        assert doc["comparedWith"] is None
        for m in doc["measures"]:
            assert m["before"] is None, m["key"]
        assert doc["targetsMet"]["beforeMet"] is None
        assert doc["targetsMet"]["beforeOf"] is None
        for c in doc["summary"]:
            assert "beforePct" not in c["params"] and "beforeMet" not in c["params"]
        assert "well.staffUp" not in [c["key"] for c in doc["wentWell"]]

    def test_three_earlier_days_do(self, admin, week):
        self._before(week, ("2026-11-30", "2026-12-01", "2026-12-02"))
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        assert doc["comparedWith"] == ["2026-11-28", "2026-12-04"]
        sup = next(m for m in doc["measures"] if m["key"] == "supervision")
        assert sup["before"]["value"] is not None

    def test_a_week_so_far_is_compared_with_as_many_earlier_days(self, admin, week):
        self._before(week, ("2026-11-28", "2026-11-29", "2026-11-30",
                            "2026-12-01", "2026-12-02", "2026-12-03"))
        for day in (SAT, SUN):      # four recorded days on each side
            watched_day(week, week.sun, day)
        doc = get(admin, "/insights", period="week", date=TUE)
        assert doc["days"] == [SAT, SUN, MON, TUE]
        alone = next(m for m in doc["measures"] if m["key"] == "alone")
        assert alone["usual"]["usual"] == 40.0            # four days, not all six


class TestRoundTwoHonesty:
    def test_unequal_recorded_days_give_no_usual_for_a_summed_figure(self, admin, week):
        # Mon, Tue recorded this week so far (2 days); the week before has 4.
        for day in ("2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"):
            _watch_with_blip(week, week.sun, day, seconds=600)
        doc = get(admin, "/insights", period="week", date=TUE)
        alone = next(m for m in doc["measures"] if m["key"] == "alone")
        assert alone["usual"]["state"] == "noEarlier"

    def test_danger_and_alerts_say_no_data_when_nothing_was_recorded(self, admin, week):
        doc = get(admin, "/insights", period="today", date=SAT)
        assert doc["alerts"]["state"] == "noData"
        assert doc["alerts"]["reason"] == "notEnoughRecorded"
        rep = get(admin, "/reports/daily", date=SAT)
        assert rep["danger"]["state"] == "noData"
        assert rep["danger"]["reason"] == "notEnoughRecorded"

    def test_week_alerts_count_only_recorded_days(self, admin, week):
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        danger = doc["danger"]
        assert danger["recordedDays"] == 4          # Mon - Thu, not all six
        assert doc["events"]["recordedDays"] == 4

    def test_samples_that_began_later_say_when(self, admin, week):
        # Rooms were watched on Tue; the first sample is Thursday's.
        doc = get(admin, "/insights", period="today", date=TUE)
        assert doc["occupancy"]["reason"] == "samplesNotStarted"
        assert doc["occupancy"]["reasonParams"] == {"since": THU}
        assert doc["ratio"]["reason"] == "samplesNotStarted"
        assert doc["ratio"]["reasonParams"] == {"since": THU}

    def test_a_pickup_by_someone_not_authorised_still_counts_as_home(self, admin, week):
        pk = get(admin, "/reports/weekly", **{"from": SAT})["pickups"]
        assert pk["home"] == 2

    def test_one_late_person_on_two_days_has_no_single_minutes(self, admin, week):
        seen(week, "bob", WED, "08:20")                         # late again
        doc = get(admin, "/insights", period="week", date=THU)
        by = {m["key"]: m for m in doc["measures"]}
        assert "lateMin" not in by["staffOnTime"]["sub"]["params"]

    def test_outages_are_cut_to_the_report_days_and_hours(self, week):
        from vg.api.insights import _Ctx

        ctx = _Ctx(week.store)
        day_start, _ = week.store._ix_bounds(date.fromisoformat(TUE))
        hours = week.store._ix_hours(ctx, date.fromisoformat(TUE))
        open_from = day_start - timedelta(days=3)               # before the report
        end = day_start + timedelta(hours=hours.end.hour, minutes=hours.end.minute)
        ctx._outages = [SimpleNamespace(camera_id="door-1", since=open_from,
                                        ended_at=end + timedelta(days=2))]
        ctx.now = end + timedelta(days=5)
        out = week.store._ix_outages(ctx, [date.fromisoformat(TUE)])
        assert len(out) == 1
        span = (hours.end.hour * 60 + hours.end.minute
                - hours.start.hour * 60 - hours.start.minute)
        assert out[0].minutes == span                           # that day's hours only
        assert out[0].start == f"{hours.start.hour:02d}:{hours.start.minute:02d}"

    def test_a_notice_still_queued_is_not_called_skipped(self, week):
        from vg.api.insights import _Ctx

        for rows, want in ((["queued", "queued"], "notRecorded"),
                           (["queued", "skipped"], "notRecorded"),
                           (["skipped", "skipped"], "skipped"),
                           (["queued", "failed"], "failed")):
            week.store.alerts_store.outcomes_of = lambda key, rows=rows: [
                (o, None) for o in rows]
            got, _when = week.store._ix_notice(
                _Ctx(week.store), "daily", date.fromisoformat(MON), True, None)
            assert got == want, rows


class TestRound3Engine:
    def test_zones_have_no_figure_outside_the_days_they_existed(self, admin, week):
        mk = lambda name, at: week.store.area_store.create(    # noqa: E731
            kind="zone", name=name, camera_id="door-1",
            polygon=((0, 0), (1, 0), (1, 1)), hours_mode="always",
            actor="admin", now=week.seed.at(*at))
        mk("Pool", (WED, "08:00"))
        gone = mk("Shed", (TUE, "08:00"))
        week.store.area_store.soft_delete(
            gone.id, "admin", now=week.seed.at(WED, "12:00"))
        mk("Later zone", ("2026-12-11", "08:00"))          # drawn after the week
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        by = {a["name"]: a for a in doc["danger"]["areas"]}
        assert "Later zone" not in by
        assert by["Pool"]["byDay"] == [None, None, None, None, 0, 0]
        assert by["Pool"]["entries"] == 0
        assert by["Shed"]["byDay"] == [None, None, None, 0, 0, None]

    def test_roll_call_drill_is_not_an_alert_bar_or_legend_entry(self, admin, week):
        week.rollcalls = week.store.rollcall_store
        call = week.rollcalls.start("Sara", week.seed.at(MON, "10:00"), MON, [])
        week.rollcalls.end(call.id, "Sara", week.seed.at(MON, "10:05"))
        alerts = get(admin, "/insights", period="week", date=THU)["alerts"]
        assert "rollCall" not in alerts["kindsPresent"]
        assert all("rollCall" not in d["byKind"] for d in alerts["byDay"])

    def test_alone_times_are_in_time_order_across_rooms(self, admin, week):
        # A later episode in the first-ranked room must not push out an earlier
        # one in the second room.
        from vg.api import insights_rules as R
        seen = {}
        orig = R.alone_sub
        def spy(eps, times=None):
            seen["t"] = times
            return orig(eps, times)
        R.alone_sub = spy
        try:
            get(admin, "/reports/daily", date=TUE)
        finally:
            R.alone_sub = orig
        assert seen["t"] is not None and list(seen["t"]) == sorted(seen["t"])

    def test_the_delivery_log_holds_report_notices(self, admin, week):
        week.alerts.add_row("report:daily:2026-12-08", "report", "sent",
                            at=datetime.now(timezone.utc), channel="email")
        week.alerts.add_row("report:daily:2026-12-09", "report", "skipped",
                            at=datetime.now(timezone.utc), reason="reportMissed")
        r = admin.get("/settings/alerts/deliveries")
        assert r.status_code == 200, r.text
        rows = r.json()["rows"]
        assert {(x["kind"], x["outcome"], x["reason"]) for x in rows} == {
            ("report", "sent", None), ("report", "skipped", "reportMissed")}


class TestEngineFixesRound5:
    def test_a_day_nobody_recorded_danger_on_is_none_not_zero(self, admin, week):
        doc = get(admin, "/reports/weekly", **{"from": SAT})
        assert doc["dayRows"][0]["dangerEntries"] is None       # Saturday
        assert doc["dayRows"][1]["dangerEntries"] is None       # Sunday

    def test_an_outage_outside_the_hours_does_not_stop_the_room(self, week):
        from vg.api.insights import _Ctx

        ctx = _Ctx(week.store)
        day = date.fromisoformat(TUE)
        day_start, _ = week.store._ix_bounds(day)
        night = day_start + timedelta(hours=2)
        ctx._outages = [SimpleNamespace(camera_id="door-1", since=night,
                                        ended_at=night + timedelta(minutes=5))]
        assert week.store._ix_outage_start(ctx, "door-1", day) is None
        morning = day_start + timedelta(hours=9)
        ctx._outages = [SimpleNamespace(camera_id="door-1", since=morning,
                                        ended_at=morning + timedelta(minutes=5))]
        assert week.store._ix_outage_start(ctx, "door-1", day) == "09:00"

    def test_a_deleted_room_keeps_its_past_days(self, admin, week):
        before = get(admin, "/reports/weekly", **{"from": SAT})
        week.rooms.soft_delete(week.sun.id, "admin")
        after = get(admin, "/reports/weekly", **{"from": SAT})
        assert after["dayRows"][3]["aloneMinutes"] == 6
        assert after["dayRows"][3]["supervised"] == before["dayRows"][3]["supervised"]
        assert after["weekRow"]["aloneMinutes"] == before["weekRow"]["aloneMinutes"]
