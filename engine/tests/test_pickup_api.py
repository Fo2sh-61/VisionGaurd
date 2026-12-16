"""People profile, links and the pickup log over the API (spec 038, slice 3;
contracts/pickup-api.md).

What can lie here: a child read as absent on a staff register, a link to
somebody who is not a child, a Teacher reading another day's rows, an audit
entry written after the check it records, a picture served after its
retention, a child's name in a Teacher's export, and a recogniser that names a
child on a camera that is not a door. Every vector is generated; no real face
is used.
"""

from __future__ import annotations

import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg import config as vgconfig
from vg.api import app as app_module
from vg.api.live import LiveStore
from fixture_store import MockStore
from vg.config import CameraConfig
from vg.events.pickups import PickupStore
from vg.events.sightings import SightingStore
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
    return [(e.action, e.subject) for e in reversed(store.audit(100))]


def decision(day, **over):
    base = dict(kind="pickup", camera_id="door-1",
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
                            ("driver", "Hany Driver", "Adult"),
                            ("teacher", "Sara Teacher", "Staff")):
        gallery.add_person(pid, name, kind, created_at=long_ago)
        gallery.add_embedding(pid, unit(abs(hash(pid)) % 1000), MODEL)
    registry = CameraRegistry([CameraConfig.parse(
        {"id": "door-1", "name": "Front door", "source": "webcam:0",
         "features": ["counting"]}, "door-1")])
    store = LiveStore(config=vgconfig.load(), registry=registry, gallery=gallery,
                      sightings=sightings, cameras=cameras,
                      pickup_store=pickups, links=links)
    yield SimpleNamespace(store=store, gallery=gallery, links=links,
                          pickups=pickups, root=root, sightings=sightings)
    for closer in (pickups.close, links.close, cameras.close, sightings.close,
                   gallery.close):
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


# ---------------------------------------------------------------------------
# profile and links
# ---------------------------------------------------------------------------

class TestProfile:
    def test_a_profile_is_saved_and_read_back(self, admin, parts):
        r = admin.patch("/people/mum/profile", json={
            "family": "Salem", "relation": "mother",
            "phones": ["0100 000 0000"]})
        assert r.status_code == 200, r.text
        body = r.json()
        assert (body["family"], body["relation"], body["phones"]) == \
            ("Salem", "mother", ["0100 000 0000"])
        assert admin.get("/people/mum/profile").json()["family"] == "Salem"
        assert ("person.profile", "mum") in audit(parts.store)

    def test_only_the_fields_sent_change_and_null_clears(self, admin):
        admin.patch("/people/mum/profile", json={"family": "Salem", "relation": "mother"})
        r = admin.patch("/people/mum/profile", json={"relation": None})
        assert (r.json()["family"], r.json()["relation"]) == ("Salem", None)

    def test_an_unknown_relation_is_422(self, admin):
        assert admin.patch("/people/mum/profile",
                           json={"relation": "friend"}).status_code == 422

    def test_nobody_is_404_and_a_teacher_is_403(self, admin, teacher):
        assert admin.get("/people/nobody/profile").status_code == 404
        assert teacher.get("/people/mum/profile").status_code == 403
        assert teacher.patch("/people/mum/profile", json={}).status_code == 403

    def test_the_profile_carries_no_made_up_fields(self, admin):
        keys = set(admin.get("/people/mum/profile").json())
        assert keys == {"id", "name", "type", "family", "roomId", "relation",
                        "phones", "mayCollect", "collectedBy", "photos",
                        "enrolledAt"}


class TestLinks:
    def test_an_adult_is_linked_to_a_child_and_both_profiles_say_so(self, admin, parts):
        r = admin.put("/people/mum/children/adam", json={"validUntil": "2027-06-30"})
        assert r.status_code == 200, r.text
        assert r.json()["mayCollect"] == [
            {"childId": "adam", "childName": "Adam Salem", "validUntil": "2027-06-30"}]
        child = admin.get("/people/adam/profile").json()
        assert [a["adultId"] for a in child["collectedBy"]] == ["mum"]
        assert ("person.link", "mum -> adam") in audit(parts.store)

    def test_saving_again_changes_the_end_date(self, admin):
        admin.put("/people/mum/children/adam", json={"validUntil": "2027-06-30"})
        r = admin.put("/people/mum/children/adam", json={"validUntil": None})
        assert r.json()["mayCollect"][0]["validUntil"] is None

    def test_only_an_adult_can_be_linked_to_a_child(self, admin):
        assert admin.put("/people/teacher/children/adam",
                         json={}).status_code == 422
        assert admin.put("/people/adam/children/jana", json={}).status_code == 422
        assert admin.put("/people/mum/children/driver", json={}).status_code == 422
        assert admin.put("/people/mum/children/nobody", json={}).status_code == 422

    def test_an_end_is_a_day_not_a_time(self, admin):
        r = admin.put("/people/mum/children/adam",
                      json={"validUntil": "2027-06-30T10:00:00Z"})
        assert r.status_code == 422

    def test_unlinking_removes_it_and_a_second_time_is_404(self, admin, parts):
        admin.put("/people/mum/children/adam", json={})
        assert admin.delete("/people/mum/children/adam").status_code == 204
        assert admin.get("/people/mum/profile").json()["mayCollect"] == []
        assert admin.delete("/people/mum/children/adam").status_code == 404
        assert ("person.unlink", "mum -> adam") in audit(parts.store)

    def test_a_teacher_cannot_link(self, teacher):
        assert teacher.put("/people/mum/children/adam", json={}).status_code == 403
        assert teacher.delete("/people/mum/children/adam").status_code == 403

    def test_the_audit_entry_is_written_before_the_link(self, admin, parts, monkeypatch):
        seen = []
        real = parts.links.link

        def link(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.links, "link", link)
        admin.put("/people/mum/children/adam", json={})
        assert ("person.link", "mum -> adam") in seen[0]

    def test_removing_a_child_erases_the_link_and_the_profile(self, admin, parts):
        admin.put("/people/mum/children/adam", json={})
        admin.patch("/people/adam/profile", json={"family": "Salem"})
        assert admin.delete("/people/adam").status_code == 204
        assert admin.get("/people/mum/profile").json()["mayCollect"] == []
        assert parts.links.extra("adam").family is None
        assert parts.links.all_links() == []

    def test_a_removed_childs_name_is_not_kept_on_a_tombstone(self, admin, parts):
        admin.delete("/people/adam")
        assert parts.store.ledger.removed_expected_on(
            today(parts), set()) == []

    def test_removing_an_adult_leaves_the_child_with_no_adults(self, admin):
        admin.put("/people/mum/children/adam", json={})
        admin.delete("/people/mum")
        assert admin.get("/people/adam/profile").json()["collectedBy"] == []


class TestEnding:
    def test_a_permission_ending_soon_is_listed_with_names(self, admin, parts):
        soon = (date.fromisoformat(today(parts)) + timedelta(days=5)).isoformat()
        admin.put("/people/mum/children/adam", json={"validUntil": soon})
        admin.put("/people/driver/children/adam", json={"validUntil": "2020-01-01"})
        admin.put("/people/mum/children/jana", json={"validUntil": None})
        rows = admin.get("/people/ending?days=30").json()
        assert rows == [{"adultId": "mum", "adultName": "Mona Salem",
                         "childId": "adam", "childName": "Adam Salem",
                         "validUntil": soon}]

    def test_a_longer_look_finds_more(self, admin, parts):
        far = (date.fromisoformat(today(parts)) + timedelta(days=60)).isoformat()
        admin.put("/people/mum/children/adam", json={"validUntil": far})
        assert admin.get("/people/ending?days=30").json() == []
        assert len(admin.get("/people/ending?days=90").json()) == 1


# ---------------------------------------------------------------------------
# the log
# ---------------------------------------------------------------------------

def seed(parts, **over):
    return parts.pickups.record(decision(today(parts), **over))


class TestLog:
    def test_a_manager_reads_any_day_a_teacher_only_today(self, admin, teacher, parts):
        seed(parts)
        old = decision("2026-01-05", at=datetime(2026, 1, 5, 14, tzinfo=timezone.utc))
        parts.pickups.record(old)
        assert len(admin.get("/pickups?date=2026-01-05").json()) == 1
        assert len(teacher.get("/pickups").json()) == 1
        assert len(teacher.get(f"/pickups?date={today(parts)}").json()) == 1
        r = teacher.get("/pickups?date=2026-01-05")
        assert r.status_code == 403 and r.json()["detail"] == "Teachers see today only."
        assert teacher.get("/pickups/summary?date=2026-01-05").status_code == 403

    def test_a_row_has_the_contract_fields_and_no_percent(self, admin, parts):
        seed(parts)
        row = admin.get("/pickups").json()[0]
        assert set(row) == {
            "id", "kind", "at", "cameraId", "childId", "childName", "childRemoved",
            "adultId", "adultName", "adultRemoved", "relation", "family",
            "result", "reason", "reasonDate", "sure", "hasPicture",
            "checkedBy", "checkedAt"}
        assert row["sure"] is True and row["childRemoved"] is False

    def test_a_removed_person_keeps_the_name_and_says_removed(self, admin, parts):
        seed(parts)
        admin.delete("/people/adam")
        row = admin.get("/pickups").json()[0]
        assert row["childName"] == "Adam Salem" and row["childRemoved"] is True
        assert row["adultRemoved"] is False

    def test_the_kind_and_the_search_filter(self, admin, parts):
        seed(parts)
        seed(parts, kind="arrival", child_id="jana", child_name="Jana Salem",
             at=datetime.now(timezone.utc) + timedelta(seconds=1))
        assert [r["kind"] for r in admin.get("/pickups?kind=arrival").json()] == ["arrival"]
        assert len(admin.get("/pickups?q=jana").json()) == 1
        assert len(admin.get("/pickups?q=salem").json()) == 2
        assert admin.get("/pickups?kind=sideways").status_code == 422

    def test_a_bad_date_is_422(self, admin):
        assert admin.get("/pickups?date=yesterday").status_code == 422

    def test_the_summary_counts_the_day(self, admin, parts):
        now = datetime.now(timezone.utc)
        seed(parts, at=now)
        seed(parts, child_id="jana", child_name="Jana Salem", result="notSure",
             reason="noAdult", adult_id=None, adult_name=None, sure=False,
             at=now + timedelta(seconds=1))
        seed(parts, kind="arrival", child_id="adam", at=now + timedelta(seconds=2),
             result="notAuthorised", reason="notLinked")
        s = admin.get("/pickups/summary").json()
        assert s == {"date": today(parts), "pickups": 2, "arrivals": 1,
                     "authorised": 1, "notAuthorised": 1, "notSure": 1,
                     "waitingCheck": 2, "childrenEnrolled": 2,
                     "childrenCollected": 1}

    def test_an_empty_day_is_zero_not_missing(self, admin, parts):
        s = admin.get("/pickups/summary").json()
        assert s["pickups"] == 0 and s["childrenEnrolled"] == 2


class TestDayText:
    def test_a_loose_date_is_made_canonical_for_the_teacher_check(
            self, admin, teacher, parts):
        day = today(parts)
        compact = day.replace("-", "")
        assert teacher.get(f"/pickups?date={compact}").status_code == 200
        assert teacher.get(f"/pickups/summary?date={compact}").status_code == 200
        old = "20260105"
        assert teacher.get(f"/pickups?date={old}").status_code == 403

    def test_the_export_filename_uses_the_canonical_date(self, admin, parts):
        r = admin.get("/pickups/export?date=20260105")
        assert r.status_code == 200
        assert 'filename="pickups-2026-01-05.csv"' in r.headers["content-disposition"]

    def test_no_date_means_the_sites_today_for_both_roles(
            self, admin, teacher, parts):
        day = today(parts)
        assert admin.get("/pickups/summary").json()["date"] == day
        assert teacher.get("/pickups/summary").json()["date"] == day


class TestCheck:
    def test_a_teacher_checks_a_not_sure_row_and_it_is_audited(self, teacher, parts):
        row = seed(parts, result="notSure", reason="noAdult", adult_id=None,
                   adult_name=None, sure=False)
        r = teacher.post(f"/pickups/{row.id}/check")
        assert r.status_code == 200, r.text
        assert r.json()["checkedBy"] == "Test It" and r.json()["checkedAt"]
        assert ("pickup.check", row.id) in audit(parts.store)

    def test_the_audit_entry_is_written_before_the_check(self, teacher, parts, monkeypatch):
        row = seed(parts, result="notAuthorised", reason="notLinked")
        seen = []
        real = parts.pickups.check

        def check(*a, **kw):
            seen.append(audit(parts.store))
            return real(*a, **kw)

        monkeypatch.setattr(parts.pickups, "check", check)
        teacher.post(f"/pickups/{row.id}/check")
        assert ("pickup.check", row.id) in seen[0]

    def test_an_authorised_row_takes_no_check(self, admin, parts):
        row = seed(parts)
        r = admin.post(f"/pickups/{row.id}/check")
        assert r.status_code == 409
        assert ("pickup.check", row.id) not in audit(parts.store)

    def test_a_row_is_checked_once(self, teacher, parts):
        row = seed(parts, result="notSure", reason="noAdult", sure=False)
        assert teacher.post(f"/pickups/{row.id}/check").status_code == 200
        assert teacher.post(f"/pickups/{row.id}/check").status_code == 409

    def test_nothing_is_404_and_an_old_day_is_403_for_a_teacher(self, teacher, admin, parts):
        assert teacher.post("/pickups/nope/check").status_code == 404
        old = parts.pickups.record(decision(
            "2026-01-05", at=datetime(2026, 1, 5, 14, tzinfo=timezone.utc),
            result="notSure", reason="noAdult", sure=False))
        assert teacher.post(f"/pickups/{old.id}/check").status_code == 403
        assert admin.post(f"/pickups/{old.id}/check").status_code == 200

    def test_the_audit_never_holds_a_childs_name(self, teacher, parts):
        row = seed(parts, result="notSure", reason="noAdult", sure=False)
        teacher.post(f"/pickups/{row.id}/check")
        text = " ".join(f"{e.subject} {e.detail}" for e in parts.store.audit(100))
        assert "Adam" not in text and "Salem" not in text


class TestPicture:
    def jpeg(self, parts, days_old=0):
        at = datetime.now(timezone.utc) - timedelta(days=days_old)
        return seed(parts, result="notSure", reason="unknownFace", adult_id=None,
                    adult_name=None, sure=False, at=at,
                    picture=b"\xff\xd8fake-jpeg")

    def test_a_picture_is_served_unstored_and_the_view_is_audited(self, admin, teacher, parts):
        row = self.jpeg(parts)
        for client in (admin, teacher):
            r = client.get(f"/pickups/{row.id}/picture")
            assert r.status_code == 200 and r.content == b"\xff\xd8fake-jpeg"
            assert r.headers["cache-control"] == "no-store"
        assert audit(parts.store).count(("pickup.picture", row.id)) == 2

    def test_a_row_with_no_picture_is_404(self, admin, parts):
        row = seed(parts)
        r = admin.get(f"/pickups/{row.id}/picture")
        assert r.status_code == 404
        assert r.json()["detail"] == "This row has no picture."

    def test_after_retention_the_picture_is_gone_and_the_row_stays(self, admin, parts):
        row = self.jpeg(parts, days_old=31)
        r = admin.get(f"/pickups/{row.id}/picture")
        assert r.status_code == 404
        assert r.json()["detail"] == (
            "The picture has passed its retention and been deleted. "
            "The row is kept.")
        kept = [x for x in admin.get("/pickups").json() if x["id"] == row.id]
        assert kept and kept[0]["hasPicture"] is False

    def test_a_fresh_picture_survives_the_sweep(self, admin, parts):
        row = self.jpeg(parts, days_old=29)
        assert admin.get(f"/pickups/{row.id}/picture").status_code == 200

    def test_the_retention_in_settings_moves_the_line(self, admin, parts):
        from vg import settings_store
        from vg.settings_store import SiteSettingsStore

        parts.store.site_settings = SiteSettingsStore(parts.root / "settings.db")
        try:
            assert admin.patch("/settings/site", json={
                "unknownPictureDays": 7}).status_code == 200
            row = self.jpeg(parts, days_old=8)
            assert admin.get(f"/pickups/{row.id}/picture").status_code == 404
        finally:
            settings_store.set_picture_days(None)
            parts.store.site_settings.close_db()

    def test_a_teacher_gets_todays_pictures_only(self, teacher, parts):
        old = parts.pickups.record(decision(
            "2026-01-05", at=datetime.now(timezone.utc) - timedelta(days=1),
            result="notSure", reason="unknownFace", sure=False,
            picture=b"\xff\xd8x"))
        assert teacher.get(f"/pickups/{old.id}/picture").status_code == 403


class TestExport:
    def test_a_manager_gets_a_csv_with_the_names(self, admin, parts):
        seed(parts)
        r = admin.get("/pickups/export")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/csv")
        assert "pickups-" in r.headers["content-disposition"]
        assert "Adam Salem" in r.text and "Mona Salem" in r.text
        assert ("pickup.export", today(parts)) in audit(parts.store)

    def test_a_teacher_cannot_export(self, teacher, parts):
        seed(parts)
        assert teacher.get("/pickups/export").status_code == 403

    def test_a_name_that_looks_like_a_formula_is_text(self, admin, parts):
        seed(parts, adult_name="=HYPERLINK(1)")
        assert "'=HYPERLINK" in admin.get("/pickups/export").text


class TestUnavailable:
    def test_with_no_log_it_is_503_not_an_empty_list(self, parts, user_store, authed):
        from vg.api.app import create_app

        bare = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]))
        app_module.set_store(bare)
        try:
            application = create_app()
            application.state.users = user_store
            c = authed(application, role="admin")
            for path in ("/pickups", "/pickups/summary", "/pickups/export",
                         "/people/mum/profile", "/people/ending"):
                assert c.get(path).status_code == 503, path
            assert c.put("/cameras/door-1/door",
                         json={"kind": "pickup"}).status_code == 503
        finally:
            app_module.set_store(MockStore())

    def test_demo_mode_has_no_children_and_says_so_when_writing(self, user_store, authed):
        from vg.api.app import create_app

        app_module.set_store(MockStore())
        application = create_app()
        application.state.users = user_store
        c = authed(application, role="admin")
        assert c.get("/pickups").json() == []
        assert c.put("/people/a/children/b", json={}).status_code == 503


# ---------------------------------------------------------------------------
# the door
# ---------------------------------------------------------------------------

class TestDoor:
    def test_a_manager_marks_a_door_and_the_camera_says_so(self, admin, parts):
        r = admin.put("/cameras/door-1/door", json={"kind": "pickup"})
        assert r.status_code == 200, r.text
        assert r.json() == {"cameraId": "door-1", "kind": "pickup"}
        assert parts.pickups.door_kind("door-1") == "pickup"
        assert ("camera.door", "Front door") in audit(parts.store)
        source = next(s for s in admin.get("/sources").json() if s["id"] == "door-1")
        assert source["doorKind"] == "pickup"
        assert "pickup" in source["features"]

    def test_changing_it_replaces_the_kind(self, admin, parts):
        admin.put("/cameras/door-1/door", json={"kind": "pickup"})
        admin.put("/cameras/door-1/door", json={"kind": "arrival"})
        assert parts.pickups.door_kind("door-1") == "arrival"

    def test_a_camera_with_no_door_reports_none(self, admin):
        source = next(s for s in admin.get("/sources").json() if s["id"] == "door-1")
        assert source["doorKind"] is None

    def test_a_teacher_reads_the_door_kind_on_the_camera_board(
            self, admin, teacher):
        def kind(client):
            wall = client.get("/cameras/wall").json()
            return next(c for c in wall["cameras"]
                        if c["id"] == "door-1")["doorKind"]
        assert kind(teacher) is None
        admin.put("/cameras/door-1/door", json={"kind": "arrival"})
        assert kind(teacher) == "arrival"
        assert kind(admin) == "arrival"

    def test_a_bad_kind_and_an_unknown_camera(self, admin):
        assert admin.put("/cameras/door-1/door",
                         json={"kind": "side"}).status_code == 422
        assert admin.put("/cameras/nope/door",
                         json={"kind": "pickup"}).status_code == 404

    def test_a_teacher_cannot_mark_a_door(self, teacher):
        assert teacher.put("/cameras/door-1/door",
                           json={"kind": "pickup"}).status_code == 403

    def test_the_door_overlay_draws_no_name(self, parts):
        from vg.features.pickup import DoorBox, PickupReading

        class Worker:
            def note_interest(self, camera_id):
                pass

            def payload(self, camera_id):
                return PickupReading(True, None, "pickup", 2, (
                    DoorBox(0.1, 0.1, 0.2, 0.2, "sure"),
                    DoorBox(0.5, 0.1, 0.2, 0.2, "unknown")))

        parts.store.pickup_worker = Worker()
        boxes = parts.store._boxes("door-1", "pickup")
        assert [b.match.value for b in boxes] == ["face", "none"]
        assert all(b.label is None and b.track_id is None for b in boxes)

    def test_pickup_is_a_known_overlay(self):
        from vg.api import schemas

        assert "pickup" in schemas.OVERLAY_FEATURES


class TestWindows:
    def test_the_defaults_come_from_the_nursery_hours(self, admin, parts):
        s = admin.get("/settings/school").json()
        hours = parts.store.hours()
        opening = hours.start.hour * 60 + hours.start.minute
        closing = hours.end.hour * 60 + hours.end.minute

        def text(m):
            return f"{m // 60:02d}:{m % 60:02d}"

        assert s["arrivalWindow"] == {"from": text(opening), "to": text(opening + 90)}
        assert s["pickupWindow"] == {"from": text(closing - 180), "to": text(closing)}
        assert s["unknownPictureDays"] == 30
        assert s["unknownPictureChoices"] == [7, 14, 30, 60, 90]

    def test_a_saved_window_replaces_the_default_and_the_worker_reads_it(self, admin, parts):
        # no site_settings store here, so build one the way the lifespan does
        from vg.settings_store import SiteSettingsStore

        parts.store.site_settings = SiteSettingsStore(parts.root / "settings.db")
        try:
            r = admin.patch("/settings/site", json={
                "arrivalWindow": {"from": "07:00", "to": "08:30"},
                "pickupWindow": {"from": "14:00", "to": "16:00"}})
            assert r.status_code == 200, r.text
            assert r.json()["arrivalWindow"] == {"from": "07:00", "to": "08:30"}
            assert parts.store.pickup_window("arrival") == ("07:00", "08:30")
            assert parts.store.pickup_window("pickup") == ("14:00", "16:00")
        finally:
            parts.store.site_settings.close_db()

    def test_a_window_must_end_after_it_starts(self, admin, parts):
        from vg.settings_store import SiteSettingsStore

        parts.store.site_settings = SiteSettingsStore(parts.root / "settings.db")
        try:
            assert admin.patch("/settings/site", json={
                "pickupWindow": {"from": "16:00", "to": "14:00"}}).status_code == 422
            assert admin.patch("/settings/site", json={
                "pickupWindow": {"from": "xx", "to": "14:00"}}).status_code == 422
        finally:
            parts.store.site_settings.close_db()

    def test_picture_days_must_be_one_of_the_choices(self, admin, parts):
        from vg import settings_store
        from vg.settings_store import SiteSettingsStore

        parts.store.site_settings = SiteSettingsStore(parts.root / "settings.db")
        try:
            assert admin.patch("/settings/site", json={
                "unknownPictureDays": 31}).status_code == 422
            assert admin.patch("/settings/site", json={
                "unknownPictureDays": 14}).json()["unknownPictureDays"] == 14
        finally:
            settings_store.set_picture_days(None)
            parts.store.site_settings.close_db()


# ---------------------------------------------------------------------------
# enrolment with a profile
# ---------------------------------------------------------------------------

class TestEnrolmentProfile:
    def test_a_bad_profile_is_refused_before_anybody_is_enrolled(self, parts):
        from vg.identity.links import LinkError

        store = parts.store
        with pytest.raises(LinkError):
            store.check_enrolment_profile("Adult", {"relation": "friend"})
        with pytest.raises(LinkError):
            store.check_enrolment_profile("Child", {"children": [
                {"child_id": "adam", "valid_until": None}]})
        with pytest.raises(LinkError):
            store.check_enrolment_profile("Adult", {"children": [
                {"child_id": "driver", "valid_until": None}]})
        with pytest.raises(LinkError):
            store.check_enrolment_profile("Adult", {"children": [
                {"child_id": "adam", "valid_until": "2027-06-30T00:00:00Z"}]})
        store.check_enrolment_profile("Adult", {"family": "Salem", "children": [
            {"child_id": "adam", "valid_until": "2027-06-30"}]})

    def test_the_profile_and_links_are_saved_with_the_person(self, parts):
        store = parts.store
        store.apply_enrolment_profile("driver", {
            "family": "Salem", "relation": "driver", "phones": ["0100"],
            "children": [{"child_id": "adam", "valid_until": "2027-06-30"},
                         {"child_id": "jana", "valid_until": None}]}, "Test Admin")
        extra = parts.links.extra("driver")
        assert (extra.family, extra.relation, extra.phones) == \
            ("Salem", "driver", ("0100",))
        assert {(k.child_id, k.valid_until) for k in parts.links.children_of("driver")} \
            == {("adam", date(2027, 6, 30)), ("jana", None)}
        assert ("person.profile", "driver") in audit(store)

    def test_an_enrolment_over_the_api_carries_the_profile_to_commit(self, admin, parts, app):
        from vg.identity.enrolment import EnrolmentService, StagedPhoto

        service = EnrolmentService(parts.gallery, SimpleNamespace(model_name=MODEL))
        app.state.enrolment = service
        r = admin.post("/enrolment/sessions", json={
            "name": "Nanny Nour", "type": "Adult", "personId": "nour",
            "profile": {"family": "Salem", "relation": "nanny",
                        "children": [{"childId": "adam", "validUntil": "2027-01-31"}]}})
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        session = service.session(sid)
        for i in range(5):
            session.photos.append(StagedPhoto(
                id=f"p{i}", usable=True, score=90.0, face_pixels=120,
                confidence=0.9, similarity=0.1, yaw=0.0, note="x",
                vector=unit(100 + i)))
        done = admin.post(f"/enrolment/sessions/{sid}/commit")
        assert done.status_code == 200, done.text
        assert done.json()["type"] == "Adult"
        profile = admin.get("/people/nour/profile").json()
        assert profile["relation"] == "nanny" and profile["family"] == "Salem"
        assert profile["mayCollect"] == [{"childId": "adam", "childName": "Adam Salem",
                                          "validUntil": "2027-01-31"}]

    def test_a_profile_that_cannot_be_saved_enrols_nobody(self, admin, parts, app):
        from vg.identity.enrolment import EnrolmentService, StagedPhoto

        service = EnrolmentService(parts.gallery, SimpleNamespace(model_name=MODEL))
        app.state.enrolment = service
        sid = admin.post("/enrolment/sessions", json={
            "name": "Nobody New", "type": "Adult", "personId": "newbie",
            "profile": {"children": [{"childId": "driver"}]}}).json()["id"]
        for i in range(5):
            service.session(sid).photos.append(StagedPhoto(
                id=f"p{i}", usable=True, score=90.0, face_pixels=120,
                confidence=0.9, similarity=0.1, yaw=0.0, note="x",
                vector=unit(200 + i)))
        assert admin.post(f"/enrolment/sessions/{sid}/commit").status_code == 422
        assert parts.gallery.person("newbie") is None


# ---------------------------------------------------------------------------
# staff only where children must not be named
# ---------------------------------------------------------------------------

class TestStaffOnly:
    """The recogniser on a camera that is not a door never names a child."""

    def test_the_staff_recogniser_asks_the_gallery_about_staff_only(self):
        from vg.features.recognition import RecognitionWorker
        from vg.ingest.source import Frame

        asked = []

        class Gallery:
            def match(self, embedding, model=None, kinds=None):
                asked.append(kinds)
                return SimpleNamespace(person=None, score=0.0, runner_up=0.0,
                                       reason="below threshold")

        class Pipeline:
            model_name = MODEL

            def observe(self, image, **kw):
                return [SimpleNamespace(
                    face=SimpleNamespace(
                        x=10, y=10, w=120, h=120, confidence=0.99,
                        to_fractions=lambda fw, fh: (0.1, 0.1, 0.2, 0.4)),
                    embedding=unit(1), model=MODEL)]

        class Nowhere:
            def subscribe(self, *a, **kw):
                raise AssertionError("not started")

        worker = RecognitionWorker(Nowhere(), Gallery(), SimpleNamespace(),
                                   pipeline=Pipeline(), cameras=["cam-1"])
        worker.analyse(Frame(camera_id="cam-1",
                             image=np.full((120, 160, 3), 90, np.uint8),
                             captured_at=datetime.now(timezone.utc), sequence=0))
        assert asked and all(k is not None and tuple(k) == ("Staff",) for k in asked)

    def test_a_child_is_not_named_by_a_staff_only_match(self, parts):
        from vg.identity.gallery import STAFF_ONLY

        child = unit(abs(hash("adam")) % 1000)
        assert parts.gallery.match(child, MODEL).person.id == "adam"
        refused = parts.gallery.match(child, MODEL, kinds=STAFF_ONLY)
        assert refused.person is None or refused.person.type == "Staff"


class TestAttendanceIsStaffOnly:
    def test_children_and_adults_are_not_on_the_directory_register(self, parts):
        people = {p.id: p for p in parts.store.people()}
        assert people["adam"].attendance_today is None
        assert people["mum"].attendance_today is None
        assert people["teacher"].attendance_today is not None
        assert people["adam"].last_seen is None

    def test_a_childs_own_attendance_is_not_applicable_not_zero_days(self, parts):
        on = parts.store._today_str()
        for who in ("adam", "Adam Salem", "mum"):
            r = parts.store.attendance("person", who, on)
            assert (r.expected, r.present, r.late, r.absent) == (0, 0, 0, 0)
            assert r.days == [] if hasattr(r, "days") else True
            assert [m.key for m in r.metrics] == ["source"]
            assert "not kept" in r.metrics[0].text
        staff = parts.store.attendance("person", "teacher", on)
        assert "not kept" not in " ".join(m.text or "" for m in staff.metrics)

    def test_a_childs_history_card_is_not_applicable(self, parts):
        for who in ("adam", "mum"):
            h = parts.store.history(who)
            assert h.person.id == who
            assert (h.present_days, h.total_days) == (0, 0)
            assert h.period_label == "Not applicable"
            assert h.trend == [] and h.flags == []

    def test_the_register_expects_staff_only(self, parts):
        on = parts.store._today_str()
        assert [r.id for r in parts.store._roll_on(on)] == ["teacher"]

    def test_teams_count_staff_only(self, parts):
        counts = {g.name: g.people for g in parts.store.groups()}
        assert counts == {"Everyone": 1}

    def test_the_group_register_lists_no_child(self, parts):
        result = parts.store.attendance("group", "", parts.store._today_str())
        assert result.expected == 1
        assert [r.person.id for r in result.records] == ["teacher"]

    def test_the_noon_counts_cover_staff_only(self, parts):
        (everyone,) = parts.store._attendance_counts(parts.store._today_str())
        assert everyone.present + everyone.late + everyone.absent == 1

    def test_a_removed_child_does_not_come_back_on_a_past_register(self, parts):
        parts.store.remove_person("adam", "Test Admin")
        past = (date.fromisoformat(parts.store._today_str())
                - timedelta(days=3)).isoformat()
        assert "adam" not in [r.id for r in parts.store._roll_on(past)]


class TestPaths:
    """Permissions are decided by path (`auth/deps.py`), never a decorator."""

    def test_the_check_is_open_to_both_roles_and_nothing_wider_is(self):
        from vg.auth.deps import requires_admin

        assert requires_admin("POST", "/pickups/abc/check") is False
        assert requires_admin("POST", "/pickups/abc/check/") is False
        assert requires_admin("POST", "/pickups/abc/check/extra") is True
        assert requires_admin("POST", "/pickups/abc") is True
        assert requires_admin("PUT", "/pickups/abc/check") is True
        assert requires_admin("GET", "/pickups") is False
        assert requires_admin("GET", "/pickups/abc/picture") is False
        assert requires_admin("GET", "/pickups/summary") is False

    def test_the_export_and_the_people_paths_are_a_managers(self):
        from vg.auth.deps import requires_admin

        assert requires_admin("GET", "/pickups/export") is True
        for path in ("/people/ending", "/people/mum/profile",
                     "/people/mum/children/adam"):
            assert requires_admin("GET", path) is True
        assert requires_admin("PUT", "/cameras/door-1/door") is True


class TestStart:
    """`_start_pickup`: the log always opens, the worker only with faces."""

    def cfg(self, root):
        from vg.config import AnchorGates

        return SimpleNamespace(
            timezone="Africa/Cairo",
            storage=SimpleNamespace(pickup_images_dir=root / "clips" / "pickup"),
            tracking=SimpleNamespace(identity=AnchorGates()))

    def test_with_no_face_model_the_log_opens_and_the_page_is_told_why(
            self, parts, monkeypatch):
        monkeypatch.setattr(app_module, "_database", lambda cfg: parts.root / "g.db")
        worker, store, error, stop = app_module._start_pickup(
            self.cfg(parts.root), CameraRegistry([]), [], (None, None), None)
        try:
            assert worker is None and store is not None
            assert "face recognition is not running" in error
            assert store.doors() == {}
        finally:
            stop.set()
            store.close()

    def test_with_faces_the_worker_starts_on_the_pickup_cameras_only(
            self, parts, monkeypatch):
        monkeypatch.setattr(app_module, "_database", lambda cfg: parts.root / "g.db")
        roster = [CameraConfig.parse(
            {"id": "door-1", "name": "Front door", "source": "webcam:0",
             "features": ["pickup"], "fps": 5}, "door-1"),
            CameraConfig.parse(
                {"id": "hall", "name": "Hall", "source": "webcam:1",
                 "features": ["counting"]}, "hall")]
        registry = CameraRegistry([])
        worker, store, error, stop = app_module._start_pickup(
            self.cfg(parts.root), registry, roster,
            (SimpleNamespace(), parts.gallery), parts.links)
        try:
            assert error is None and worker is not None
            assert list(worker.cameras) == ["door-1"]
            # until the store hands it Settings' windows, nothing is watched
            assert worker.window_of("pickup") is None
            assert worker.on_pickup == store.record
        finally:
            stop.set()
            worker.stop()
            store.close()

    def test_without_the_family_list_the_worker_still_starts_for_a_roll_call(
            self, parts, monkeypatch):
        """Rule 9: reading exit-door faces needs the pipeline and gallery only."""
        monkeypatch.setattr(app_module, "_database", lambda cfg: parts.root / "g.db")
        roster = [CameraConfig.parse(
            {"id": "door-1", "name": "Front door", "source": "webcam:0",
             "features": ["pickup"], "fps": 5}, "door-1")]
        worker, store, error, stop = app_module._start_pickup(
            self.cfg(parts.root), CameraRegistry([]), roster,
            (SimpleNamespace(), parts.gallery), None)
        try:
            assert worker is not None
            assert "who may collect whom" in error      # still said, not hidden
        finally:
            stop.set()
            worker.stop()
            store.close()


# ---------------------------------------------------------------------------
# engine gaps, round 1
# ---------------------------------------------------------------------------

class TestEngineGaps:
    def test_the_not_allowed_message_does_not_claim_a_collection(self):
        from vg.alerts.catalogue import TEMPLATES

        text = TEMPLATES["pickup.notAllowed"]["en"]
        assert "collected" not in text
        assert "{camera}" in text and "{time}" in text

    def test_only_staff_can_be_assigned_to_a_station(self, parts):
        from vg.areas import AreaError

        for pid in ("adam", "mum"):
            with pytest.raises(AreaError, match="staff"):
                parts.store._check_assignee(pid)
        parts.store._check_assignee("teacher")

    def test_the_recognition_row_counts_staff_only(self, parts):
        stage = parts.store._recognition_stage()
        assert "1 staff enrolled" in stage.detail
        # children and adults alone are nobody to this recogniser
        parts.gallery.remove_person("teacher")
        stage = parts.store._recognition_stage()
        assert not stage.healthy and "no staff member" in stage.detail

    def test_removing_a_camera_drops_its_door(self, parts):
        parts.store.set_door("door-1", "arrival", "Test Admin")
        assert parts.pickups.door_kind("door-1") == "arrival"
        parts.store.remove_camera("door-1", "Test Admin")
        assert parts.pickups.door_kind("door-1") is None

    def test_enrolling_over_somebody_of_another_type_is_refused(self, parts):
        from vg.identity.enrolment import EnrolmentService

        service = EnrolmentService(parts.gallery, SimpleNamespace(model_name=MODEL))
        with pytest.raises(ValueError, match="already enrolled as Staff"):
            service.start("Sara Teacher", type="Child", person_id="teacher")
        # the same type is a re-enrolment and still allowed
        service.start("Sara Teacher", type="Staff", person_id="teacher")
        assert parts.gallery.person("teacher").type == "Staff"

    def test_a_failed_insert_leaves_no_picture_behind(self, parts):
        d = decision(today(parts), result="notSure", picture=b"\xff\xd8jpeg")
        folder = parts.root / "clips" / "pickup"
        parts.pickups._conn.execute("DROP TABLE pickup_event")
        with pytest.raises(Exception):
            parts.pickups.record(d)
        assert folder.exists(), "the picture was written first"
        assert not list(folder.rglob("*.jpg"))
