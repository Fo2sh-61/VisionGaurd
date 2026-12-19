"""In-app and Push are one channel, "Phone" (design, Dec 2026).

What these tests hold:

- an old database is merged once: where a kind offered in-app, in-app and push
  both say "on if either was on"; the report (no in-app) keeps its push;
- a second open never undoes a later edit, and a fresh database keeps its seeds;
- one change can write both switches, so the console's one chip is atomic;
- an area or room with Phone off sends no notification either;
- the sent log can be filtered by channel, and the MockStore answers alike.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from vg.alerts.store import AlertStore
from vg.areas import notify_channels
from fixture_store import MockStore
from test_delivery_history import client_for, live_store

BASE = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)


def old_database(path) -> None:
    """A database from before the merge: in-app and push set apart."""
    with sqlite3.connect(path) as old:
        old.execute(
            "CREATE TABLE alert_rule (kind TEXT PRIMARY KEY, in_app INTEGER,"
            " email INTEGER NOT NULL DEFAULT 0, push INTEGER NOT NULL DEFAULT 0,"
            " vehicle_blacklist INTEGER, vehicle_unknown INTEGER,"
            " vehicle_expired INTEGER)")
        rows = [("weapon", 1, 1, 0), ("intrusion", 0, 0, 1), ("camera", 1, 0, 1),
                ("station", 0, 0, 0), ("report", None, 0, 1), ("attendance", None, 0, 0)]
        for kind, in_app, email, push in rows:
            old.execute("INSERT INTO alert_rule (kind, in_app, email, push)"
                        " VALUES (?, ?, ?, ?)", (kind, in_app, email, push))


class TestTheMerge:
    def test_an_old_database_is_merged_to_on_if_either_was_on(self, tmp_path):
        path = tmp_path / "old.db"
        old_database(path)
        store = AlertStore(path)
        try:
            rules = store.rules()
            for kind, phone in (("weapon", True), ("intrusion", True),
                                ("camera", True), ("station", False)):
                assert (rules[kind].in_app, rules[kind].push) == (phone, phone), kind
            # No in-app on the report: its push stands as it was.
            assert rules["report"].in_app is None and rules["report"].push is True
            assert rules["attendance"].push is False
            # Email is untouched.
            assert rules["weapon"].email is True
        finally:
            store.close_db()

    def test_a_second_open_changes_nothing_and_never_undoes_an_edit(self, tmp_path):
        path = tmp_path / "old.db"
        old_database(path)
        first = AlertStore(path)
        first.update_rule("weapon", in_app=False, push=False)
        first.update_rule("station", in_app=True, push=True)
        first.close_db()
        again = AlertStore(path)
        try:
            rules = again.rules()
            assert (rules["weapon"].in_app, rules["weapon"].push) == (False, False)
            assert (rules["station"].in_app, rules["station"].push) == (True, True)
        finally:
            again.close_db()

    def test_a_fresh_database_keeps_its_seeded_defaults_on_every_open(self, tmp_path):
        path = tmp_path / "fresh.db"
        AlertStore(path).close_db()
        again = AlertStore(path)
        try:
            weapon = again.rules()["weapon"]
            assert (weapon.in_app, weapon.push) == (True, False)
        finally:
            again.close_db()

    def test_one_change_writes_both_switches(self, tmp_path):
        store = AlertStore(tmp_path / "alerts.db")
        try:
            rule = store.update_rule("weapon", in_app=True, push=True)
            assert (rule.in_app, rule.push) == (True, True)
            rule = store.update_rule("weapon", in_app=False, push=False)
            assert (rule.in_app, rule.push) == (False, False)
            # The report offers no in-app: Phone there is push alone.
            assert store.update_rule("report", push=True).push is True
            with pytest.raises(ValueError):
                store.update_rule("report", in_app=True, push=True)
        finally:
            store.close_db()

    def test_the_rule_endpoint_takes_both_in_one_patch(self, tmp_path, authed):
        from vg.api import app as app_module

        db = AlertStore(tmp_path / "alerts.db")
        store = live_store(tmp_path, db)
        try:
            client = client_for(store, authed)
            reply = client.patch("/settings/alerts/rules/camera",
                                 json={"inApp": True, "push": True})
            assert reply.status_code == 200, reply.text
            assert (reply.json()["inApp"], reply.json()["push"]) == (True, True)
        finally:
            db.close_db()
            app_module.set_store(MockStore())


class TestPhoneOffMeansNoNotification:
    def test_the_phone_tick_decides_the_push_for_zones_and_stations(self):
        assert notify_channels(True, True) == frozenset({"push", "email"})
        assert notify_channels(True, False) == frozenset({"push"})
        assert notify_channels(False, True) == frozenset({"email"})
        assert notify_channels(False, False) == frozenset()

    def test_a_room_with_phone_off_sends_no_push_whatever_settings_say(self):
        from vg.alerts.service import AlertService

        def run(ticks):
            sent = []
            svc = AlertService.__new__(AlertService)
            svc.enqueue = sent.append
            rule = SimpleNamespace(channel_on=lambda c: True)
            svc.store = SimpleNamespace(rules=lambda: {"roomAlone": rule})
            svc.on_room_alert("r1", "cam-a", BASE, BASE, "alone", "Room", frozenset(ticks))
            return sent[0].channels

        assert run({"email"}) == frozenset({"email"})
        assert run({"push"}) == frozenset({"push"})
        assert run(set()) == frozenset()


class TestTheSentLogChannelFilter:
    def fill(self, db: AlertStore):
        a = db.add_recipient("email", "a@school.example", "Ahmed", "en", True)
        for n, channel in enumerate(("email", "email", "push", "push", "push")):
            db.add_row(f"weapon:s{n}:opened", "weapon", "sent",
                       at=BASE + timedelta(minutes=n), channel=channel, recipient=a)

    def test_the_store_filters_pages_and_counts_by_channel(self, tmp_path):
        db = AlertStore(tmp_path / "alerts.db")
        try:
            self.fill(db)
            assert len(db.page(20, 0)) == 5
            assert {r.channel for r in db.page(20, 0, channel="push")} == {"push"}
            assert len(db.page(20, 0, channel="push")) == 3
            assert db.totals(channel="email")[0] == 2
            assert db.totals(channel="push")[1] == {"sent": 3}
            assert db.totals()[0] == 5
        finally:
            db.close_db()

    def test_the_endpoint_takes_channel_and_refuses_a_channel_that_does_not_exist(
            self, tmp_path, authed):
        from vg.api import app as app_module

        db = AlertStore(tmp_path / "alerts.db")
        store = live_store(tmp_path, db)
        try:
            self.fill(db)
            client = client_for(store, authed)
            body = client.get("/settings/alerts/deliveries?channel=push").json()
            assert body["total"] == 3
            assert {r["channel"] for r in body["rows"]} == {"push"}
            assert client.get("/settings/alerts/deliveries?channel=email").json()["total"] == 2
            assert client.get("/settings/alerts/deliveries").json()["total"] == 5
            assert client.get("/settings/alerts/deliveries?channel=whatsapp").status_code == 422
        finally:
            db.close_db()
            app_module.set_store(MockStore())

    def test_the_mock_store_filters_alike(self):
        mock = MockStore()
        everything = mock.deliveries(20)
        assert everything.total >= 1
        phone = mock.deliveries(20, channel="push")
        email = mock.deliveries(20, channel="email")
        assert phone.total + email.total == everything.total
        assert all(r.channel == "push" for r in phone.rows)
        assert all(r.channel == "email" for r in email.rows)
