"""Incidents, the small stores under them (spec 038 slice 4, S4-T001/T002).

A Manager's note, the camera outage rows and the writer thread's tick, the
danger-scene `alerted_at`, and `PickupStore.list_range` / the exit door kind.
What can lie here: an outage that vanishes when the camera comes back, a log
purge that eats one, a note that cannot be cleared, an alert time that is the
entry time, and a door kind that makes a pickup row.
"""

from __future__ import annotations

import re
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from vg.alerts import store as alert_store_module
from vg.alerts.events import camera_item_id
from vg.alerts.outages import OutageWriter
from vg.alerts.store import AlertStore
from vg.events.pickups import DOOR_KINDS, KINDS, PickupStore
from vg.events.zones import SceneStore

T0 = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)


def at(seconds):
    return T0 + timedelta(seconds=seconds)


@pytest.fixture
def store(tmp_path):
    s = AlertStore(tmp_path / "vg.db")
    yield s
    s.close_db()


# ---------------------------------------------------------------------------
# notes and acknowledgements
# ---------------------------------------------------------------------------

class TestNotes:
    def test_a_note_is_written_replaced_and_cleared_never_deleted(self, store):
        assert store.note("room:r:alone:1") is None
        store.set_note("room:r:alone:1", "Parent called", "Sara", at(0))
        n = store.note("room:r:alone:1")
        assert (n.text, n.by, n.at) == ("Parent called", "Sara", at(0))
        store.set_note("room:r:alone:1", "Sorted", "Omar", at(60))
        assert store.note("room:r:alone:1").text == "Sorted"
        assert store.note("room:r:alone:1").by == "Omar"
        store.set_note("room:r:alone:1", "", "Omar", at(90))
        assert store.note("room:r:alone:1") is None
        assert store.notes() == {}
        # the row is still there: clearing stores an empty text
        conn = sqlite3.connect(store.path)
        assert conn.execute("SELECT COUNT(*) FROM incident_note").fetchone()[0] == 1
        conn.close()

    def test_notes_by_id_skip_the_cleared(self, store):
        store.set_note("a", "one", "S", at(0))
        store.set_note("b", "two", "S", at(0))
        store.set_note("b", "", "S", at(1))
        assert list(store.notes()) == ["a"]

    def test_acks_carry_who_and_when(self, store):
        assert store.acks() == {}
        assert store.ack("camera:c:1", "Sara", at(30)) is True
        assert store.ack("camera:c:1", "Omar", at(40)) is False
        assert store.acks() == {"camera:c:1": ("Sara", at(30))}
        assert store.acked() == {"camera:c:1"}


# ---------------------------------------------------------------------------
# camera outages
# ---------------------------------------------------------------------------

class TestOutages:
    def test_an_outage_is_opened_once_and_closed_once(self, store):
        assert store.outage_open("camera:c:1", "c", at(0), at(300)) is True
        assert store.outage_open("camera:c:1", "c", at(0), at(330)) is False
        (o,) = store.open_outages()
        assert (o.camera_id, o.since, o.seen_at, o.ended_at) == ("c", at(0), at(300), None)
        assert store.outage_close("camera:c:1", at(900)) is True
        assert store.outage_close("camera:c:1", at(1000)) is False
        assert store.open_outages() == []
        (o,) = store.outages()
        assert o.ended_at == at(900)

    def test_the_range_keeps_what_overlaps_it(self, store):
        store.outage_open("a", "c", at(0), at(1))
        store.outage_close("a", at(100))
        store.outage_open("b", "c", at(1000), at(1001))          # still dark
        assert [o.item_id for o in store.outages(at(50), at(60))] == ["a"]
        assert [o.item_id for o in store.outages(at(200), at(900))] == []
        assert [o.item_id for o in store.outages(at(200), at(5000))] == ["b"]
        assert [o.item_id for o in store.outages()] == ["a", "b"]

    def test_the_log_purge_never_touches_an_outage(self, store):
        store.outage_open("camera:c:1", "c", at(0), at(300))
        store.outage_close("camera:c:1", at(600))
        store.delete_older_than(at(10 ** 7))
        assert [o.item_id for o in store.outages()] == ["camera:c:1"]

    def test_neither_new_table_is_ever_deleted_from(self):
        source = Path(alert_store_module.__file__).read_text(encoding="utf-8")
        assert not re.search(
            r"DELETE\s+FROM\s+(incident_note|camera_outage)", source, re.I)
        assert not re.search(r"DROP\s+TABLE", source, re.I)

    def test_a_database_without_the_tables_gains_them(self, tmp_path):
        path = tmp_path / "old.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE attention_ack (item_id TEXT PRIMARY KEY,"
                     " by_who TEXT NOT NULL, at TEXT NOT NULL)")
        conn.execute("INSERT INTO attention_ack VALUES ('x', 'Sara', "
                     "'2026-12-16T09:00:00+00:00')")
        conn.commit()
        conn.close()
        s = AlertStore(path)
        try:
            assert s.acks()["x"][0] == "Sara"
            assert s.outages() == []
        finally:
            s.close_db()


class Cam:
    def __init__(self, status="ok", last=None):
        self.status = status
        self.source = SimpleNamespace(health=SimpleNamespace(last_frame_at=last))


class TestOutageWriter:
    def make(self, store, workers, minutes=5.0):
        return OutageWriter(store, lambda: workers, minutes, started_at=at(0))

    def test_a_camera_dark_long_enough_is_written_with_home_s_id(self, store):
        workers = {"cam": Cam("no signal", at(0))}
        w = self.make(store, workers)
        w.tick(at(200))                                  # under five minutes
        assert store.outages() == []
        w.tick(at(400))
        (o,) = store.open_outages()
        assert o.item_id == camera_item_id("cam", at(0))   # the same id Home shows
        assert (o.since, o.seen_at) == (at(0), at(400))
        w.tick(at(430))
        assert len(store.outages()) == 1                  # not a new one each tick

    def test_it_is_closed_when_the_camera_is_back_and_kept(self, store):
        workers = {"cam": Cam("no signal", at(0))}
        w = self.make(store, workers)
        w.tick(at(400))
        workers["cam"].status = "ok"
        w.tick(at(460))
        assert store.open_outages() == []
        (o,) = store.outages()
        assert o.ended_at == at(460)

    def test_a_camera_removed_from_the_roster_closes_its_outage(self, store):
        workers = {"cam": Cam("no signal", at(0))}
        w = self.make(store, workers)
        w.tick(at(400))
        workers.clear()
        w.tick(at(500))
        assert store.open_outages() == []

    def test_a_worker_failing_to_answer_leaves_it_open_not_closed(self, store):
        class Broken(Cam):
            @property
            def status(self):
                raise RuntimeError("being torn down")

            @status.setter
            def status(self, value):
                pass
        workers = {"cam": Cam("no signal", at(0))}
        w = self.make(store, workers)
        w.tick(at(400))
        workers["cam"] = Broken()
        w.tick(at(460))
        assert len(store.open_outages()) == 1

    def test_it_needs_no_alert_sender(self, store):
        # the writer takes the store and a worker map, nothing else
        w = OutageWriter(store, lambda: {}, 5.0)
        w.tick()
        w.start()
        w.stop()


# ---------------------------------------------------------------------------
# danger scenes: when the alert was raised
# ---------------------------------------------------------------------------

class TestAlertedAt:
    @pytest.fixture
    def scenes(self, tmp_path):
        s = SceneStore(tmp_path / "scenes.db")
        yield s
        s.close_db()

    def test_an_alert_at_the_entry_is_stamped_with_the_entry(self, scenes):
        sid = scenes.open("cam", at(0), zone_id="pool")
        scene = scenes.get(sid)
        assert scene.alerted is True and scene.alerted_at == at(0)

    def test_a_late_alert_is_stamped_when_it_was_raised_not_at_the_entry(self, scenes):
        sid = scenes.open("cam", at(0), zone_id="pool", alert_now=False)
        assert scenes.get(sid).alerted_at is None
        assert scenes.alert(sid, at(45)) is True
        scene = scenes.get(sid)
        assert (scene.alerted, scene.started_at, scene.alerted_at) == (True, at(0), at(45))
        assert scenes.alert(sid, at(90)) is False           # once
        assert scenes.get(sid).alerted_at == at(45)

    def test_a_continuation_never_alerts(self, scenes):
        sid = scenes.open("cam", at(0), continues=True)
        scene = scenes.get(sid)
        assert scene.alerted is False and scene.alerted_at is None

    def test_an_old_database_gains_the_column_and_keeps_its_alerted_rows(self, tmp_path):
        path = tmp_path / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE zone_scene (
                id TEXT PRIMARY KEY, camera_id TEXT NOT NULL,
                started_at TEXT NOT NULL, ended_at TEXT,
                peak_people INTEGER NOT NULL DEFAULT 1, clip_path TEXT,
                clip_state TEXT NOT NULL DEFAULT 'none', clip_reason TEXT,
                end_reason TEXT, zone_id TEXT, alerted INTEGER NOT NULL DEFAULT 0);
            INSERT INTO zone_scene (id, camera_id, started_at, alerted)
                VALUES ('s1', 'cam', '2026-12-01T08:00:00+00:00', 1);
        """)
        conn.commit()
        conn.close()
        s = SceneStore(path)
        try:
            scene = s.get("s1")
            assert scene.alerted is True and scene.alerted_at is None   # reader falls back
        finally:
            s.close_db()


# ---------------------------------------------------------------------------
# pickup rows by range, and the exit door kind
# ---------------------------------------------------------------------------

def decision(**over):
    base = dict(
        kind="pickup", camera_id="door", at=at(0), local_date="2026-12-16",
        child_id="adam", child_name="Adam", adult_id=None, adult_name=None,
        relation=None, family=None, result="notSure", reason="noAdult",
        reason_date=None, sure=False, child_score=0.8, adult_score=None,
        picture=None)
    base.update(over)
    return SimpleNamespace(**base)


class TestPickupAdditions:
    @pytest.fixture
    def pickups(self):
        tmp = tempfile.TemporaryDirectory()
        s = PickupStore(Path(tmp.name) / "vg.db", Path(tmp.name) / "clips")
        yield s
        s.close()
        tmp.cleanup()

    def test_list_range_is_inclusive_and_newest_first(self, pickups):
        pickups.record(decision(local_date="2026-12-14", at=at(-86400 * 2), child_id="a"))
        pickups.record(decision(local_date="2026-12-15", at=at(-86400), child_id="b"))
        pickups.record(decision(local_date="2026-12-16", at=at(0), child_id="c"))
        pickups.record(decision(local_date="2026-12-17", at=at(86400), child_id="d"))
        got = pickups.list_range("2026-12-15", "2026-12-16")
        assert [r.child_id for r in got] == ["c", "b"]
        assert pickups.list_range("2026-12-16", "2026-12-16")[0].child_id == "c"
        assert pickups.list_range("2027-01-01", "2027-01-02") == []

    def test_exit_is_a_door_kind_and_never_a_row_kind(self, pickups):
        assert "exit" in DOOR_KINDS and "exit" not in KINDS
        pickups.set_door("gate", "exit", "Mohamed")
        assert pickups.door_kind("gate") == "exit"
        assert pickups.doors() == {"gate": "exit"}
        with pytest.raises(ValueError):
            pickups.set_door("gate", "garden", "Mohamed")


class TestOutageWriterSharesHomesStart:
    def test_a_camera_dark_since_boot_has_homes_id(self, store):
        """Never delivered a frame: `since` is the engine start, so the writer
        must be given the one Home uses or the ids differ by seconds."""
        workers = {"c": Cam("nosignal", None)}
        home_started = at(0)
        writer = OutageWriter(store, lambda: workers, 5.0, started_at=home_started)
        writer.tick(at(400))
        (o,) = store.open_outages()
        assert o.item_id == camera_item_id("c", home_started)

    def test_the_writer_reports_whether_its_thread_runs(self, store):
        writer = OutageWriter(store, lambda: {}, 5.0, started_at=at(0))
        assert writer.alive is False
        writer.start()
        try:
            assert writer.alive is True
        finally:
            writer.stop()
        assert writer.alive is False


    def test_the_app_hands_the_writer_the_start_home_uses(self, store):
        from vg.api import app as app_module

        cfg = SimpleNamespace(alerts=SimpleNamespace(camera_offline_minutes=5.0))
        registry = SimpleNamespace(workers={})
        writer, error = app_module._start_outages(cfg, registry, store, at(7))
        try:
            assert error is None and writer.started_at == at(7)
        finally:
            writer.stop()

    def test_a_writer_that_cannot_start_says_why(self):
        from vg.api import app as app_module

        writer, error = app_module._start_outages(
            SimpleNamespace(), SimpleNamespace(workers={}), None)
        assert writer is None and "alert database" in error
