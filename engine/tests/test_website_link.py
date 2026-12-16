"""The box's own endpoints for the website link, and its System Health row (spec 033)."""

from __future__ import annotations

import logging
import urllib.error

import pytest
from fastapi.testclient import TestClient

from vg.auth.store import UserStore
from vg.remote import report
from website_support import (SECRET, Sent, close_box, keypair, make_code, open_box)

_, PUBLIC = keypair()
CODE = make_code(PUBLIC, url="http://127.0.0.1:9", site="s1")


@pytest.fixture
def users(tmp_path):
    store = UserStore(tmp_path / "auth.db")
    yield store
    store.close()


@pytest.fixture
def box(tmp_path, users):
    b = open_box(tmp_path, users)
    yield b
    close_box(b)


@pytest.fixture
def admin(box, sign_in):
    token = sign_in(box.app, "admin")
    return TestClient(box.app, headers={"Authorization": f"Bearer {token}"})


def put(client, code=CODE):
    return client.put("/remote/website", json={"code": code})


class TestSaving:
    def test_a_good_code_is_saved_and_reports_at_once(self, admin, box):
        answer = put(admin)
        assert answer.status_code == 200
        assert answer.json()["state"] == "connected"
        assert answer.json()["directory"] == "http://127.0.0.1:9"
        url, secret, body = box.sent.calls[0]
        assert url == "http://127.0.0.1:9/report" and secret == SECRET
        assert tuple(body) == report.REPORT_KEYS

    @pytest.mark.parametrize("code", ["", "hello", "vgl1.xxxx", "vgl2.abc",
                                      make_code(PUBLIC, url="http://dir.example.org"),
                                      make_code("12" * 5)])
    def test_a_bad_code_is_400_with_plain_words_and_saves_nothing(self, admin, box, code):
        answer = put(admin, code)
        assert answer.status_code == 400
        assert "not a link code" in answer.json()["detail"]
        assert box.settings.get_private("website_link") is None and box.sent.calls == []

    def test_a_missing_or_extra_field_is_422(self, admin):
        assert admin.put("/remote/website", json={}).status_code == 422
        assert admin.put("/remote/website", json={"code": CODE, "x": 1}).status_code == 422

    def test_the_audit_entry_is_written_before_the_code_is_kept(self, admin, box, monkeypatch):
        seen = []
        real = box.settings.put_private

        def spy(key, value):
            seen.append([e.action for e in box.store.audit(10)])
            real(key, value)
        monkeypatch.setattr(box.settings, "put_private", spy)
        put(admin)
        assert "website.link.set" in seen[0]

    def test_it_survives_a_restart(self, admin, box):
        put(admin)
        again = report.WebsiteLink(box.settings, lambda: {"v": 1}, 60.0, Sent())
        assert again.link() is not None and again.link().site == "s1"
        again.start()
        again.stop()

    def test_without_a_settings_database_saving_says_why(self, tmp_path, users, sign_in):
        b = open_box(tmp_path, users)
        b.store.site_settings = None
        b.app.state.website = report.WebsiteLink(None, lambda: {}, 60.0, Sent())
        token = sign_in(b.app, "admin")
        client = TestClient(b.app, headers={"Authorization": f"Bearer {token}"})
        try:
            answer = put(client)
            assert answer.status_code == 503 and "settings database" in answer.json()["detail"]
            assert client.get("/remote/website").json()["state"] == "not_set"
        finally:
            close_box(b)


class TestTheSecretStaysInside:
    def test_no_endpoint_ever_returns_it(self, admin, box):
        texts = [put(admin).text, admin.get("/remote/website").text,
                 admin.get("/settings").text, admin.get("/system/health").text,
                 admin.get("/audit").text, admin.get("/remote/link").text]
        for text in texts:
            assert SECRET not in text
        assert PUBLIC not in admin.get("/settings").text

    def test_settings_cannot_save_or_read_it_through_the_normal_door(self, box):
        assert "website_link" not in box.settings.get_all()
        with pytest.raises(ValueError):
            box.settings.save({"website_link": "x"}, "test")

    def test_it_is_not_in_the_log(self, admin, caplog):
        with caplog.at_level(logging.DEBUG):
            put(admin)
            admin.get("/system/health")
            admin.delete("/remote/website")
        assert SECRET not in caplog.text

    def test_a_failing_report_does_not_put_it_in_the_reason(self, admin, box):
        box.sent.answers = [urllib.error.URLError("cannot reach")]
        answer = put(admin)
        assert answer.json()["state"] == "cannot_reach" and SECRET not in answer.text


class TestForgetting:
    def test_delete_forgets_stops_and_audits_first(self, admin, box):
        put(admin)
        answer = admin.delete("/remote/website")
        assert answer.status_code == 200 and answer.json()["state"] == "not_set"
        assert box.settings.get_private("website_link") is None
        actions = [e.action for e in box.store.audit(10)]
        assert actions.index("website.link.remove") < actions.index("website.link.set")  # newest first
        before = len(box.sent.calls)
        assert admin.get("/remote/website").json()["state"] == "not_set"
        assert len(box.sent.calls) == before

    def test_deleting_when_nothing_is_set_is_fine(self, admin):
        assert admin.delete("/remote/website").json()["state"] == "not_set"


class TestWhoMayDoWhat:
    def test_signed_out_is_401_everywhere_on_the_link(self, box):
        client = TestClient(box.app)
        box.app.state.users = box.app.state.users            # a store exists, nobody is signed in
        assert client.get("/remote/website").status_code == 401
        assert client.put("/remote/website", json={"code": CODE}).status_code == 401
        assert client.delete("/remote/website").status_code == 401

    def test_it_cannot_read_save_or_remove(self, box, sign_in):
        token = sign_in(box.app, "it")
        client = TestClient(box.app, headers={"Authorization": f"Bearer {token}"})
        assert client.get("/remote/website").status_code == 403
        assert put(client).status_code == 403
        assert client.delete("/remote/website").status_code == 403
        assert box.settings.get_private("website_link") is None and box.sent.calls == []

    def test_an_administrator_can(self, admin):
        assert admin.get("/remote/website").status_code == 200

    def test_the_ticket_door_is_public_and_the_link_is_not(self):
        from vg.auth import deps
        assert deps.is_public("/auth/website") and deps.is_public("/auth/website/")
        assert not deps.is_public("/remote/website")
        assert deps.requires_admin("GET", "/remote/website")


class TestSystemHealthRow:
    def row(self, admin):
        answer = admin.get("/system/health")
        assert answer.status_code == 200
        return answer.json()["website"]

    def test_not_set(self, admin):
        row = self.row(admin)
        assert row["state"] == "not_set" and row["reason"] is None

    def test_connected_with_the_time_of_the_last_report(self, admin):
        put(admin)
        row = self.row(admin)
        assert row["state"] == "connected" and row["lastOkAt"]["utc"]

    def test_cannot_reach_says_since_when_and_why(self, admin, box):
        box.sent.answers = [urllib.error.URLError("name not known")]
        put(admin)
        row = self.row(admin)
        assert row["state"] == "cannot_reach" and "name not known" in row["reason"]
        assert row["since"]["utc"]

    def test_a_5xx_from_the_directory_is_cannot_reach(self, admin, box):
        box.sent.answers = [503]
        put(admin)
        row = self.row(admin)
        assert row["state"] == "cannot_reach" and "503" in row["reason"]

    def test_rejected(self, admin, box):
        box.sent.answers = [401]
        put(admin)
        assert self.row(admin)["state"] == "rejected"

    def test_the_page_stays_200_even_if_the_row_cannot_be_read(self, admin, box, monkeypatch):
        def broken():
            raise RuntimeError("boom")
        monkeypatch.setattr(box.website, "state", broken)
        row = self.row(admin)
        assert row["state"] == "cannot_reach" and "could not be read" in row["reason"]

    def test_a_row_exists_on_the_demo_store_too(self, sign_in):
        from vg.api import app as app_module
        from fixture_store import MockStore
        app_module.set_store(MockStore())
        app = app_module.create_app()
        token = sign_in(app, "admin")
        client = TestClient(app, headers={"Authorization": f"Bearer {token}"})
        answer = client.get("/system/health")
        assert answer.status_code == 200 and answer.json()["website"]["state"] == "not_set"


class TestNeedsNothingElse:
    def test_the_reporter_runs_with_no_relay_no_features_and_no_licence(self, tmp_path, users):
        b = open_box(tmp_path, users)
        try:
            b.website.save(report.parse_code(CODE), before=lambda: None)
            body = b.sent.calls[0][2]
            assert body["relay"] is None and body["licence"]["plan"] is None
            assert body["cameras"]["configured"] == 0
        finally:
            close_box(b)
