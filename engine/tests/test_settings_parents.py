"""Settings > General and Parents (041): the default ratio, the retention
choices, the six messages to parents, and the list of parents who get them.

Real saves, checked together: a ratio outside 1..20 is refused, a retention
outside the list is refused, a number needs "+" and a country code, and a
parent without a number is offered in the Add form but never listed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg import config as vgconfig  # noqa: E402
from vg import settings_store as site_store  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api import schemas as S  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402
from vg.settings_store import SiteSettingsStore  # noqa: E402

import test_pickup_api as base  # noqa: E402

audit = base.audit
parts, app, admin, teacher = base.parts, base.app, base.admin, base.teacher


@pytest.fixture
def site_store_db(tmp_path):
    store = SiteSettingsStore(tmp_path / "site.db")
    yield store
    store.close_db()


@pytest.fixture
def live_site(user_store, site_store_db):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]),
                      users=user_store, site_settings=site_store_db)
    app_module.set_store(store)
    yield store
    site_store.set_clip_days(None)


class TestSiteSettings:
    def test_defaults(self, live_site):
        p = live_site.school_profile()
        assert p.default_target_ratio == 6
        assert [p.parent_msg_arrived, p.parent_msg_picked_up,
                p.parent_msg_new_at_pickup, p.parent_msg_late_pickup,
                p.parent_msg_not_arrived, p.parent_msg_day_summary] == \
            [True, True, True, True, False, False]
        assert p.clip_retention_choices == [7, 14, 30, 60, 90]
        assert p.clip_retention_days == 30

    def test_round_trip(self, live_site):
        p = live_site.save_site_settings("a", S.SiteSettingsUpdate(
            default_target_ratio=8, parent_msg_arrived=False,
            parent_msg_day_summary=True, clip_retention_days=14))
        assert (p.default_target_ratio, p.parent_msg_arrived,
                p.parent_msg_day_summary, p.clip_retention_days) == (8, False, True, 14)
        again = live_site.school_profile()
        assert again.default_target_ratio == 8 and again.parent_msg_picked_up

    @pytest.mark.parametrize("change", [
        {"default_target_ratio": 0}, {"default_target_ratio": 21},
        {"clip_retention_days": 180}])
    def test_bad_values_are_refused(self, live_site, change):
        with pytest.raises(ValueError):
            live_site.save_site_settings("a", S.SiteSettingsUpdate(**change))

    def test_a_saved_value_outside_the_list_still_loads(self, live_site, site_store_db):
        site_store_db._conn.execute(
            "INSERT INTO site_setting (key, value, updated_at, updated_by)"
            " VALUES ('clip_retention_days', '180', 'x', 'x')")
        p = live_site.school_profile()
        assert p.clip_retention_days == 180 and 180 in p.clip_retention_choices

    def test_admin_only_over_the_api(self, live_site, authed, user_store):
        from vg.api.app import create_app

        application = create_app()
        application.state.users = user_store
        assert authed(application, role="it").patch(
            "/settings/site", json={"defaultTargetRatio": 7}).status_code == 403
        r = authed(application).patch("/settings/site", json={"defaultTargetRatio": 7})
        assert r.status_code == 200 and r.json()["defaultTargetRatio"] == 7


class TestParents:
    def make(self, parts, number=None):
        parts.gallery.add_person("dad", "Karim Salem", "Adult")
        parts.gallery.add_person("nan", "Nadia Nanny", "Adult")
        parts.links.set_extra("adam", room_id="kg2")
        parts.links.set_extra("mum", relation="mother", phones=["+201001234567"])
        parts.links.set_extra("dad", relation="father")
        parts.links.set_extra("nan", relation="nanny", phones=["+201009999999"])
        for adult in ("mum", "dad", "nan"):
            parts.links.link(adult, "adam")
        parts.links.link("dad", "jana")

    def test_parents_come_from_links_and_need_a_number(self, admin, parts):
        self.make(parts)
        body = admin.get("/settings/parents").json()
        assert [p["id"] for p in body["parents"]] == ["mum"]
        assert body["parents"][0]["relation"] == "mother"
        assert body["parents"][0]["number"] == "+201001234567"
        assert body["parents"][0]["language"] == "en"
        assert body["parents"][0]["receiving"] is True
        assert [c["name"] for c in body["parents"][0]["children"]] == ["Adam Salem"]
        # no number: offered in the form; a nanny is not a parent; no children
        assert [p["id"] for p in body["withoutNumber"]] == ["dad"]
        assert [c["name"] for c in body["withoutNumber"][0]["children"]] == \
            ["Adam Salem", "Jana Salem"]

    def test_pause_and_language(self, admin, parts):
        self.make(parts)
        r = admin.patch("/settings/parents/mum", json={"receiving": False, "language": "ar"})
        assert r.status_code == 200, r.text
        assert (r.json()["receiving"], r.json()["language"]) == (False, "ar")
        assert admin.get("/settings/parents").json()["parents"][0]["receiving"] is False
        assert ("parent.messages", "mum") in audit(parts.store)

    def test_a_number_with_a_country_code_is_saved(self, admin, parts):
        self.make(parts)
        r = admin.post("/settings/parents/dad/number",
                       json={"number": "+20 100 555-1212", "language": "ar"})
        assert r.status_code == 200, r.text
        assert (r.json()["number"], r.json()["language"], r.json()["receiving"]) == \
            ("+201005551212", "ar", True)
        body = admin.get("/settings/parents").json()
        assert [p["id"] for p in body["parents"]] == ["dad", "mum"]
        assert body["withoutNumber"] == []
        assert ("parent.number", "dad") in audit(parts.store)

    @pytest.mark.parametrize("number", ["01001234567", "+20", "+2010012", "+abc12345678",
                                        "+2010012345678901", ""])
    def test_a_number_without_a_country_code_is_400(self, admin, parts, number):
        self.make(parts)
        r = admin.post("/settings/parents/dad/number", json={"number": number})
        assert r.status_code == 400 and "country code" in r.json()["detail"]
        assert admin.get("/settings/parents").json()["withoutNumber"][0]["id"] == "dad"

    def test_unknown_parent_is_404(self, admin, parts):
        self.make(parts)
        assert admin.post("/settings/parents/nobody/number",
                          json={"number": "+201001234567"}).status_code == 404
        assert admin.patch("/settings/parents/dad",
                           json={"receiving": False}).status_code == 404

    def test_a_teacher_cannot_read_or_change(self, teacher, parts):
        self.make(parts)
        assert teacher.get("/settings/parents").status_code == 403
        assert teacher.patch("/settings/parents/mum", json={"receiving": False}).status_code == 403
        assert teacher.post("/settings/parents/dad/number",
                            json={"number": "+201001234567"}).status_code == 403

    def test_an_old_database_gets_the_new_columns(self, tmp_path):
        import sqlite3
        from vg.identity.links import PersonLinks

        path = tmp_path / "old.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE person (id TEXT PRIMARY KEY, name TEXT, type TEXT)")
        conn.execute("CREATE TABLE person_extra (person_id TEXT PRIMARY KEY, room_id TEXT,"
                     " family TEXT, relation TEXT, phones TEXT NOT NULL DEFAULT '[]')")
        conn.commit()
        conn.close()
        with PersonLinks(path) as links:
            assert links.messages_of("x") == ("en", False)

