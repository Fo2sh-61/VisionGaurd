"""Spec 038, slice 1: Teacher paths, closed sign-up, `POST /users`."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from vg.api.app import create_app
from vg.auth import deps
from vg.api.live import LiveStore
from vg import config as vgconfig
from vg.api import app as app_module
from fixture_store import MockStore
from vg.ingest.registry import CameraRegistry

PASSWORD = "a-long-enough-test-password"


@pytest.fixture
def app(user_store):
    app = create_app()
    app.state.users = user_store
    return app


@pytest.fixture
def live(user_store):
    """A LiveStore with real accounts, installed for the app; the mock is put back."""
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]))
    store.users_store = user_store
    app_module.set_store(store)
    yield store
    app_module.set_store(MockStore())


@pytest.fixture
def teacher(app, authed):
    return authed(app, "it")


@pytest.fixture
def manager(app, authed):
    return authed(app, "admin")


# ------------------------------------------------------------- Teacher paths

@pytest.mark.parametrize("path", [
    "/system/health", "/audit", "/settings/alerts", "/path", "/count",
])
def test_a_teacher_is_refused_the_managers_pages(teacher, path):
    assert teacher.get(path).status_code == 403


@pytest.mark.parametrize("path", [
    "/attention", "/zones", "/settings/school", "/system/capabilities",
])
def test_a_teacher_still_reads_what_every_page_needs(teacher, path):
    assert teacher.get(path).status_code == 200


def test_a_manager_is_not_refused_by_the_role_gate(manager):
    for path in ("/system/health", "/audit", "/settings/alerts"):
        assert manager.get(path).status_code != 403, path


def test_the_two_open_paths_stay_open_by_rule():
    assert not deps.requires_admin("GET", "/system/capabilities")
    assert not deps.requires_admin("GET", "/settings/school")


# ----------------------------------------------------------- sign-up closed

def test_open_sign_up_is_gone(app):
    anon = TestClient(app)
    r = anon.post("/auth/register", json={"name": "N", "email": "n@x.com",
                                          "password": PASSWORD})
    assert r.status_code == 401
    assert not deps.is_public("/auth/register")


# --------------------------------------------------------------- POST /users

NEW = {"name": "New Teacher", "email": "new@x.com", "role": "it", "password": PASSWORD}


def test_a_teacher_cannot_make_an_account(teacher):
    assert teacher.post("/users", json=NEW).status_code == 403


def test_a_manager_makes_an_account_that_can_sign_in(app, manager, live):
    r = manager.post("/users", json=NEW)
    assert r.status_code == 201
    assert r.json()["email"] == "new@x.com" and r.json()["role"] == "it"
    assert "password" not in r.text
    login = TestClient(app).post("/auth/login", json={"email": "new@x.com",
                                                      "password": PASSWORD})
    assert login.status_code == 200


def test_a_duplicate_address_is_409(manager, live):
    assert manager.post("/users", json=NEW).status_code == 201
    again = manager.post("/users", json={**NEW, "email": "NEW@x.com"})
    assert again.status_code == 409


@pytest.mark.parametrize("patch", [
    {"password": "short"},
    {"email": "not-an-email"},
    {"name": "  "},
    {"role": "owner"},
])
def test_a_bad_request_is_422(manager, live, patch):
    assert manager.post("/users", json={**NEW, **patch}).status_code == 422


def test_no_accounts_service_is_503(manager):
    live = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]))
    app_module.set_store(live)
    try:
        r = manager.post("/users", json=NEW)
    finally:
        app_module.set_store(MockStore())
    assert r.status_code == 503


def test_the_audit_entry_is_written_before_the_account(tmp_path, user_store):
    cfg = vgconfig.load()
    store = LiveStore(config=cfg, registry=CameraRegistry([]))
    store.users_store = user_store
    seen = {}
    real = user_store.create_user

    def spy(**kw):
        seen["entries_before"] = [e.action for e in store._audit]
        return real(**kw)

    user_store.create_user = spy
    store.create_user("Boss", name="N", email="n@x.com", role="it", password=PASSWORD)
    assert seen["entries_before"][-1] == "user.create"
    entry = store._audit[-1]
    assert (entry.actor, entry.subject) == ("Boss", "n@x.com")
    assert PASSWORD not in (entry.detail or "")


def test_a_refused_duplicate_is_still_on_the_record(user_store):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]))
    store.users_store = user_store
    store.create_user("Boss", name="N", email="n@x.com", role="it", password=PASSWORD)
    with pytest.raises(Exception):
        store.create_user("Boss", name="N", email="n@x.com", role="it", password=PASSWORD)
    assert [e.action for e in store._audit].count("user.create") == 2


# ------------------------------------------- Ask is the developer app's switch
# (owner, 14 Dec: only the owner switches Ask, from the developer app.)

class _Modes:
    """What `DeveloperStore.get` gives back, for a test."""

    def __init__(self, ask=None):
        self.modes = {"ask": ask} if ask else {}

    def get(self, key, default=None):
        if key == "feature_modes" and self.modes:
            return self.modes
        return default


@pytest.mark.parametrize("mode,shown", [("off", False), ("on", True), ("plan", True)])
def test_the_licence_says_whether_ask_is_on(manager, live, mode, shown):
    live.developer = _Modes(mode)
    answer = manager.get("/licence")
    assert answer.status_code == 200
    assert answer.json()["askOn"] is shown


def test_ask_on_when_the_developer_never_set_it(manager, live):
    assert manager.get("/licence").json()["askOn"] is True


def test_ask_off_answers_unavailable_not_a_5xx(manager, live):
    live.developer = _Modes("off")
    reply = manager.post("/ask", json={"question": "hello"})
    assert reply.status_code == 200
    assert reply.json()["outcome"] == "unavailable"


def test_ask_off_refuses_refresh_and_clips_with_a_503(manager, live):
    live.developer = _Modes("off")
    refresh = manager.post("/ask/refresh", json={"query": "headcount", "params": {}})
    assert refresh.status_code == 503
    assert "switched off" in refresh.json()["detail"]
    clip = manager.post("/ask/clips", json={
        "cameraId": "x", "start": "2026-12-14T08:00:00Z", "end": "2026-12-14T08:00:10Z"})
    assert clip.status_code == 503
    assert "switched off" in clip.json()["detail"]


def test_the_site_settings_have_no_ask_field(manager, live):
    assert manager.patch("/settings/site", json={"askShown": False}).status_code == 422


def test_a_pickup_camera_saves_and_its_wall_reading_says_why_not():
    from vg.config import CameraConfig

    cfg = CameraConfig.parse({"id": "door", "name": "Door", "source": "webcam:99",
                              "features": ["pickup"]}, "c")
    assert "pickup" in cfg.features
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([cfg]))
    notes = store._apply_features(cfg)
    note = next(n for n in notes if n.feature == "pickup")
    assert note.running is False
    # No worker on this bare store: it says so, in the engine's own words.
    assert note.reason == "This feature is not running on this engine."
    entry = next(e for e in store.camera_wall().cameras if e.id == "door")
    assert "pickup" in entry.features
    reading = next(r for r in entry.readings if r.feature == "pickup")
    assert reading.kind == "unavailable"


def test_health_has_the_four_nursery_rows_and_stays_200(manager, live):
    reply = manager.get("/system/health")
    assert reply.status_code == 200
    rows = {s["key"]: s for s in reply.json()["pipeline"]}
    for key in ("rooms", "intrusion", "attendance", "pickup"):
        assert key in rows
    # With no door camera set up the row says so plainly (spec 038, slice 3):
    # the worker is real now, so "not built yet" is no longer true.
    assert "not built yet" not in rows["pickup"]["detail"]
    assert rows["pickup"]["detail"].startswith("Not running")
    assert "recognition" not in rows
    assert "vehicles" not in rows and "stations" not in rows
    names = {s["name"] for s in rows.values()}
    assert "Plate reading" not in names and "Work stations" not in names


# ------------------------------------------------- staff attendance (T005)

def _staff_store():
    """A LiveStore over a throwaway gallery: two staff and one child.

    Copy of the `store` fixture in test_groups.py. The caller closes the
    gallery and the sightings BEFORE the temporary folder, or Windows fails the
    teardown.
    """
    import tempfile
    from datetime import datetime, timedelta, timezone
    from pathlib import Path

    import numpy as np

    from vg.events.sightings import Sighting, SightingStore
    from vg.identity.gallery import FaceGallery

    cairo, model = 180, "sface-2021dec"
    tmp = tempfile.TemporaryDirectory()
    gallery = FaceGallery(Path(tmp.name) / "g.db", model=model, threshold=0.363)
    sightings = SightingStore(Path(tmp.name) / "s.db", clock=cairo)

    def at(day: int, hour: int, minute: int = 0) -> datetime:
        return datetime(2026, 8, day, hour, minute, tzinfo=timezone.utc) - timedelta(
            minutes=cairo)

    for pid, name, kind, group in [
        ("p-nour", "Nour Hassan", "Staff", "Toddlers"),
        ("p-omar", "Omar Khaled", "Staff", "Babies"),
        ("p-kid", "Kid Child", "Student", "Toddlers"),
    ]:
        gallery.add_person(pid, name, type=kind, group=group,
                           created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
        rng = np.random.default_rng(abs(hash(pid)) % (2**32))
        v = rng.standard_normal(128).astype("float32")
        gallery.add_embedding(pid, v / float(np.linalg.norm(v)), model)

    def seen(pid: str, when: datetime) -> None:
        sightings.record(Sighting(pid, "door", when, 0.9, model), force=True)

    # Monday 17 Aug: Nour 07:30-15:30 (8 h). The child came too.
    seen("p-nour", at(17, 7, 30)); seen("p-nour", at(17, 15, 30))
    seen("p-kid", at(17, 7, 40))
    # Tuesday 18 Aug: Nour 07:30-14:00 (6.5 h).
    seen("p-nour", at(18, 7, 30)); seen("p-nour", at(18, 14, 0))
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]),
                      gallery=gallery, sightings=sightings)
    return store, tmp, gallery, sightings


@pytest.fixture
def staff_store():
    store, tmp, gallery, sightings = _staff_store()
    yield store
    sightings.close()
    gallery.close()
    tmp.cleanup()


def test_type_staff_counts_only_staff(staff_store):
    everyone = staff_store.attendance("group", "Everyone", "2026-08-17")
    assert everyone.expected == 3
    staff = staff_store.attendance("group", "Everyone", "2026-08-17", type="Staff")
    assert {r.person.name for r in staff.records} == {"Nour Hassan", "Omar Khaled"}
    # Counted again from the rows kept: one came, one did not.
    assert (staff.expected, staff.present, staff.absent, staff.late) == (2, 1, 1, 0)
    here = next(m for m in staff.metrics if m.key == "present")
    assert (here.value, here.total) == (1, 2)


def test_timesheet_hours_are_last_minus_first_seen_summed(staff_store):
    sheet = staff_store.timesheet("2026-08-17", "2026-08-18", type="Staff")
    assert sheet.working_days == ["2026-08-17", "2026-08-18"]
    assert [p.name for p in sheet.people] == ["Nour Hassan", "Omar Khaled"]
    nour, omar = sheet.people
    assert nour.seen_hours == 14.5          # 8 h + 6.5 h
    assert [d.status for d in nour.days] == ["onTime", "onTime"]
    assert omar.seen_hours == 0 and omar.absent == 2
    assert "Kid Child" not in {p.name for p in sheet.people}
    wire = sheet.model_dump(by_alias=True)
    assert wire["from"] == "2026-08-17" and "seenHours" in wire["people"][0]


def test_timesheet_filters_by_team(staff_store):
    sheet = staff_store.timesheet("2026-08-17", "2026-08-18", type="Staff", group="Babies")
    assert [p.name for p in sheet.people] == ["Omar Khaled"]


def test_a_day_nothing_was_recorded_on_is_not_absent(staff_store):
    # Wednesday 19 Aug has no sighting at all: the system was not watching.
    sheet = staff_store.timesheet("2026-08-19", "2026-08-19", type="Staff")
    assert {d.status for p in sheet.people for d in p.days} == {"notRecorded"}
    assert all(p.absent == 0 for p in sheet.people)


def test_a_range_over_31_days_is_refused(staff_store):
    with pytest.raises(ValueError):
        staff_store.timesheet("2026-08-01", "2026-09-01")      # 32 days
    staff_store.timesheet("2026-08-01", "2026-08-31")           # 31 days is fine
    with pytest.raises(ValueError):
        staff_store.timesheet("2026-08-18", "2026-08-17")


def test_the_excuse_reason_is_in_the_audit_detail(staff_store):
    staff_store.excuse("p-omar", "2026-08-17", "Test Admin", "doctor's appointment")
    entry = next(e for e in staff_store.audit(10) if e.action == "attendance.excuse")
    assert entry.subject == "Omar Khaled"
    assert "doctor's appointment" in entry.detail
    assert entry.detail.startswith("2026-08-17")
    staff_store.excuse("p-omar", "2026-08-18", "Test Admin")     # no reason is fine
    detail = [e.detail for e in staff_store.audit(10) if e.action == "attendance.excuse"]
    assert "2026-08-18" in detail


@pytest.mark.parametrize("method,path", [
    ("get", "/attendance/timesheet?from=2026-08-17&to=2026-08-18"),
    ("get", "/attendance?type=Staff&subject=Everyone"),
    ("get", "/attendance/export?type=Staff&subject=Everyone"),
    ("post", "/attendance/excused"),
])
def test_staff_attendance_refuses_a_teacher(teacher, method, path):
    reply = (teacher.post(path, json={"personId": "p", "date": "2026-08-17"})
             if method == "post" else teacher.get(path))
    assert reply.status_code == 403


def test_the_timesheet_endpoint_says_422_for_a_long_range_and_503_when_off(manager, live):
    assert manager.get("/attendance/timesheet",
                       params={"from": "2026-08-01", "to": "2026-09-01"}).status_code == 422
    reply = manager.get("/attendance/timesheet",
                        params={"from": "2026-08-17", "to": "2026-08-18"})
    assert reply.status_code == 503


def test_the_excuse_request_refuses_a_reason_over_200_characters(manager, live):
    reply = manager.post("/attendance/excused", json={
        "personId": "p", "date": "2026-08-17", "reason": "x" * 201})
    assert reply.status_code == 422
