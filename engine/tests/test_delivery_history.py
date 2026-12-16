"""What was sent (spec 029, P14-FR-860..864): paging, totals, filters, and an
audited, undoable delete of the delivery log.

The rules these tests hold:

- totals are the engine's own counts over the visible log, never the length of
  a loaded page;
- hiding a row is a soft delete: the alert ledger (`has_rows`, `recipients_of`,
  `last_camera_events`) still sees it, so nothing is ever sent twice;
- a row a courier still holds (`queued`) is never hidden;
- every delete, clear and restore is audited BEFORE it happens, with counts
  only, and only an administrator may make one;
- nothing secret or personal reaches the audit entry.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vg.alerts.store import AlertStore
from vg.api.live import LiveStore
from fixture_store import MockStore

BASE = datetime(2026, 11, 10, 8, 0, tzinfo=timezone.utc)


def at(minutes: int) -> datetime:
    return BASE + timedelta(minutes=minutes)


@pytest.fixture
def db(tmp_path):
    store = AlertStore(tmp_path / "alerts.db")
    yield store
    store.close_db()


def fill(db: AlertStore):
    """Two people, 8 rows: 4 sent, 2 failed, 1 queued, plus one skipped that names nobody."""
    a = db.add_recipient("email", "a@school.example", "Ahmed", "en", True)
    b = db.add_recipient("email", "b@school.example", "Basma", "en", True)
    ids = {}
    plan = [("sent", a), ("sent", a), ("sent", b), ("sent", b),
            ("failed", a), ("failed", b), ("queued", a)]
    for n, (outcome, person) in enumerate(plan):
        ids[n] = db.add_row(f"weapon:s{n}:opened", "weapon", outcome, at=at(n),
                            channel="email", recipient=person,
                            reason="timeout" if outcome == "failed" else None,
                            provider_reason="mailbox full" if outcome == "failed" else None)
    ids["none"] = db.add_row("camera:c1:down:1", "camera", "skipped", at=at(20),
                             reason="no_recipients")
    return a, b, ids


# ---------------------------------------------------------------------------
# the store
# ---------------------------------------------------------------------------

class TestPagingAndTotals:
    def test_pages_are_newest_first_and_offset(self, db):
        fill(db)
        first = db.page(3, 0)
        second = db.page(3, 3)
        assert [r.event_key for r in first] == [
            "camera:c1:down:1", "weapon:s6:opened", "weapon:s5:opened"]
        assert [r.event_key for r in second] == [
            "weapon:s4:opened", "weapon:s3:opened", "weapon:s2:opened"]
        assert len(db.page(20, 6)) == 2

    def test_totals_are_the_whole_log_not_the_page(self, db):
        fill(db)
        total, outcomes, people = db.totals()
        assert total == 8
        assert outcomes == {"sent": 4, "failed": 2, "queued": 1, "skipped": 1}
        assert sum(count for _, _, count in people) == 8

    def test_the_outcome_filter_narrows_rows_and_recipient_counts(self, db):
        a, b, _ = fill(db)
        assert [r.outcome for r in db.page(20, 0, outcome="failed")] == ["failed"] * 2
        total, outcomes, people = db.totals(outcome="failed")
        assert total == 2
        # Outcome counts ignore the outcome filter: they are the filter's choices.
        assert outcomes["sent"] == 4
        assert {(who, n) for who, _, n in people} == {(a.id, 1), (b.id, 1)}

    def test_the_recipient_filter_narrows_rows_and_outcome_counts(self, db):
        a, _, _ = fill(db)
        rows = db.page(20, 0, recipient=a.id)
        assert {r.recipient_id for r in rows} == {a.id}
        total, outcomes, people = db.totals(recipient=a.id)
        assert total == 4 and outcomes == {"sent": 2, "failed": 1, "queued": 1}
        # Recipient counts ignore the recipient filter.
        assert len(people) == 3

    def test_a_dash_means_rows_with_nobody(self, db):
        fill(db)
        rows = db.page(20, 0, recipient="-")
        assert [r.kind for r in rows] == ["camera"]


class TestHidingIsASoftDelete:
    def test_hidden_rows_leave_the_log_totals_and_counts(self, db):
        _, _, ids = fill(db)
        assert db.hide([ids[0], ids[1]], at(60)) == [ids[0], ids[1]]
        assert all(r.id not in (ids[0], ids[1]) for r in db.page(20, 0))
        assert db.totals()[0] == 6
        assert all(r.id not in (ids[0], ids[1]) for r in db.recent(20))
        assert db.counts_since(at(-1)).get("sent") == 2

    def test_the_ledger_still_sees_hidden_rows(self, db):
        """If this fails an alert goes out twice after somebody clears the log."""
        a, _, ids = fill(db)
        db.hide(db.hideable(), at(60))
        assert db.page(20, 0) and all(r.outcome == "queued" for r in db.page(20, 0))
        assert db.has_rows("weapon:s0:opened")
        assert db.has_rows("camera:c1:down:1")
        assert ("email", a.id) in db.recipients_of("weapon:s0:opened")
        assert db.last_camera_events() == {"c1": "down"}

    def test_a_queued_row_is_never_hidden(self, db):
        _, _, ids = fill(db)
        assert db.hide([ids[6]], at(60)) == []
        assert ids[6] not in db.hideable()
        db.hide(db.hideable(), at(60))
        assert [r.outcome for r in db.page(20, 0)] == ["queued"]

    def test_unknown_and_repeated_ids_are_ignored(self, db):
        _, _, ids = fill(db)
        assert db.hide(["nope", ids[0], ids[0]], at(60)) == [ids[0]]
        assert db.hide([ids[0]], at(61)) == []
        assert db.restore(["nope"]) == []

    def test_restore_brings_a_row_back_in_its_place(self, db):
        _, _, ids = fill(db)
        before = [r.id for r in db.page(20, 0)]
        db.hide([ids[2]], at(60))
        assert db.restore([ids[2]]) == [ids[2]]
        assert [r.id for r in db.page(20, 0)] == before
        assert db.restore([ids[2]]) == []

    def test_a_hidden_row_is_kept_as_the_ledger_until_it_is_old(self, db):
        """Regression (review, 16 Nov): the sweep used to purge hidden rows of
        any age at once, so a hidden noon report was sent again after a restart."""
        _, _, ids = fill(db)
        db.hide([ids[0]], at(60))
        assert db.delete_older_than(at(-1000)) == 0   # nothing is that old
        assert db.row(ids[0]) is not None             # still the ledger entry
        assert db.has_rows(db.row(ids[0]).event_key)

    def test_the_daily_sweep_purges_hidden_rows_once_they_are_old(self, db):
        _, _, ids = fill(db)
        db.hide([ids[0]], at(60))
        assert db.delete_older_than(at(10_000)) >= 1
        assert db.row(ids[0]) is None
        assert db.restore([ids[0]]) == []             # gone for good: no Undo

    def test_an_old_database_gains_the_column_on_open(self, tmp_path):
        import sqlite3

        path = tmp_path / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE alert_delivery (
                id TEXT PRIMARY KEY, event_key TEXT NOT NULL, kind TEXT NOT NULL,
                channel TEXT, recipient_id TEXT, recipient_name TEXT, language TEXT,
                outcome TEXT NOT NULL, reason TEXT, provider_reason TEXT,
                provider_id TEXT, attempts INTEGER NOT NULL DEFAULT 0,
                queued_at TEXT NOT NULL, finished_at TEXT);
            INSERT INTO alert_delivery (id, event_key, kind, channel, outcome, queued_at)
            VALUES ('x', 'weapon:s:opened', 'weapon', 'email', 'sent',
                    '2026-11-10T08:00:00+00:00');
        """)
        conn.commit()
        conn.close()
        store = AlertStore(path)
        try:
            assert [r.id for r in store.page(20, 0)] == ["x"]
            assert store.hide(["x"], at(1)) == ["x"]
        finally:
            store.close_db()


# ---------------------------------------------------------------------------
# the endpoints
# ---------------------------------------------------------------------------

def live_store(tmp_path, alerts_db) -> LiveStore:
    from vg import config as vgconfig
    from vg.config import CameraConfig
    from vg.ingest.registry import CameraRegistry

    registry = CameraRegistry([
        CameraConfig.parse({"id": "cam-a", "name": "Main entrance",
                            "source": "webcam:0", "features": ["counting"]}, "cam-a")])
    config = vgconfig.load()
    object.__setattr__(config.storage, "clips_dir", Path(tmp_path) / "clips")
    return LiveStore(config, registry, alerts_store=alerts_db)


@pytest.fixture
def wired(tmp_path):
    from vg.api import app as app_module

    alerts_db = AlertStore(tmp_path / "alerts.db")
    store = live_store(tmp_path, alerts_db)
    yield store, alerts_db
    alerts_db.close_db()
    app_module.set_store(MockStore())


def client_for(store, authed, role: str = "admin"):
    from vg.api import app as app_module

    app_module.set_store(store)
    return authed(app_module.create_app(), role)


class TestEndpoints:
    def test_the_log_carries_true_totals_filters_and_keep_days(self, wired, authed):
        store, db = wired
        a, _, _ = fill(db)
        client = client_for(store, authed)
        body = client.get("/settings/alerts/deliveries?limit=3").json()
        assert body["available"] is True
        assert len(body["rows"]) == 3 and body["total"] == 8
        assert body["outcomes"]["sent"] == 4
        assert body["keepDays"] == store.config.alerts.log_retention_days
        assert all("recipientId" in row for row in body["rows"])
        failed = client.get("/settings/alerts/deliveries?outcome=failed").json()
        assert failed["total"] == 2
        mine = client.get(f"/settings/alerts/deliveries?recipient={a.id}&offset=3").json()
        assert mine["total"] == 4 and len(mine["rows"]) == 1
        assert client.get("/settings/alerts/deliveries?outcome=bogus").status_code == 422

    def test_delete_then_undo(self, wired, authed):
        store, db = wired
        _, _, ids = fill(db)
        client = client_for(store, authed)
        gone = client.post("/settings/alerts/deliveries/delete",
                           json={"ids": [ids[0], ids[1], "nope"]})
        assert gone.status_code == 200
        assert sorted(gone.json()["deleted"]) == sorted([ids[0], ids[1]])
        assert client.get("/settings/alerts/deliveries").json()["total"] == 6
        back = client.post("/settings/alerts/deliveries/restore",
                           json={"ids": [ids[0], ids[1]]})
        assert sorted(back.json()["restored"]) == sorted([ids[0], ids[1]])
        assert client.get("/settings/alerts/deliveries").json()["total"] == 8

    def test_clear_keeps_what_a_courier_still_holds(self, wired, authed):
        store, db = wired
        _, _, ids = fill(db)
        client = client_for(store, authed)
        cleared = client.post("/settings/alerts/deliveries/clear", json={}).json()
        assert len(cleared["deleted"]) == 7 and ids[6] not in cleared["deleted"]
        left = client.get("/settings/alerts/deliveries").json()
        assert left["total"] == 1 and left["rows"][0]["outcome"] == "queued"

    def test_it_account_is_refused_and_nothing_changes(self, wired, authed):
        store, db = wired
        _, _, ids = fill(db)
        manager = client_for(store, authed)
        client = client_for(store, authed, role="it")
        for path, body in [("delete", {"ids": [ids[0]]}), ("clear", {}),
                           ("restore", {"ids": [ids[0]]})]:
            assert client.post(f"/settings/alerts/deliveries/{path}",
                               json=body).status_code == 403
        assert manager.get("/settings/alerts/deliveries").json()["total"] == 8

    def test_the_audit_entry_is_written_before_the_rows_change(self, wired, authed):
        store, db = wired
        _, _, ids = fill(db)
        seen: list[int] = []
        real_log = store._log

        def spy(actor, action, subject, detail):
            if action.startswith("alerts.deliveries."):
                seen.append(db.totals()[0])      # how many rows are still visible
            return real_log(actor, action, subject, detail)

        store._log = spy
        client = client_for(store, authed)
        client.post("/settings/alerts/deliveries/delete", json={"ids": [ids[0], ids[1]]})
        client.post("/settings/alerts/deliveries/restore", json={"ids": [ids[0]]})
        client.post("/settings/alerts/deliveries/clear", json={})
        assert seen == [8, 6, 7]                 # before each change, not after

        entries = {e.action: e for e in store.audit(50)}
        assert entries["alerts.deliveries.delete"].detail == "2 message(s)"
        assert entries["alerts.deliveries.restore"].detail == "1 message(s)"
        assert entries["alerts.deliveries.clear"].detail == "6 message(s)"

    def test_the_audit_holds_counts_only(self, wired, authed):
        store, db = wired
        _, _, ids = fill(db)
        client = client_for(store, authed)
        client.post("/settings/alerts/deliveries/delete", json={"ids": [ids[4]]})
        client.post("/settings/alerts/deliveries/clear", json={})
        text = " ".join(str(e.model_dump()) for e in store.audit(50))
        for secret in ("mailbox full", "a@school.example", "b@school.example", "Ahmed"):
            assert secret not in text

    def test_no_store_is_a_503_and_the_log_still_answers_200(self, tmp_path, authed):
        from vg.api import app as app_module

        store = live_store(tmp_path, None)
        try:
            client = client_for(store, authed)
            assert client.get("/settings/alerts/deliveries").json()["available"] is False
            assert client.post("/settings/alerts/deliveries/clear", json={}).status_code == 503
            assert client.post("/settings/alerts/deliveries/delete",
                               json={"ids": ["x"]}).status_code == 503
        finally:
            app_module.set_store(MockStore())


class TestTheDemoTwin:
    def test_the_mock_hides_and_restores_on_its_demo_list(self):
        mock = MockStore()
        first = mock.deliveries(20)
        assert first.total == len(first.rows) >= 1
        row_id = first.rows[0].id
        assert mock.delete_deliveries([row_id], "Test Admin").deleted == [row_id]
        assert mock.deliveries(20).total == first.total - 1
        assert mock.restore_deliveries([row_id], "Test Admin").restored == [row_id]
        assert mock.deliveries(20).total == first.total
        assert len(mock.clear_deliveries("Test Admin").deleted) == first.total
        assert mock.deliveries(20).total == 0
