"""Room samples: one row a minute per watched room (spec 038 slice 5, S5-T003).

The store half needs a tempdir only; the worker half reuses the rig of
`test_rooms_core.py` (fake detector, times from `frame.captured_at`).
"""

from __future__ import annotations

import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vg.events.rooms import RoomStore
from test_rooms_core import STAFF, Rig, at

D0 = datetime(2026, 12, 15, 9, 0, 30, tzinfo=timezone.utc)


@pytest.fixture
def store():
    tmp = tempfile.TemporaryDirectory()
    s = RoomStore(Path(tmp.name) / "rooms.db")
    yield s
    s.close_db()                       # before the tempdir, or Windows fails
    tmp.cleanup()


class TestStore:
    def test_a_sample_is_cut_to_its_minute_and_read_back(self, store):
        store.add_sample("r1", D0, 3, 5, 1, False)
        rows = store.samples("r1", D0.replace(second=0), D0 + timedelta(minutes=1))
        assert len(rows) == 1
        r = rows[0]
        assert r.at == D0.replace(second=0)
        assert (r.children_lo, r.children_hi, r.staff, r.low) == (3, 5, 1, False)

    def test_unknown_staff_stays_null_not_zero(self, store):
        store.add_sample("r1", D0, 2, 2, None, True)
        row = store.samples("r1", D0 - timedelta(hours=1), D0 + timedelta(hours=1))[0]
        assert row.staff is None and row.low is True

    def test_the_same_minute_twice_keeps_the_first(self, store):
        store.add_sample("r1", D0, 3, 3, 1, False)
        store.add_sample("r1", D0 + timedelta(seconds=20), 9, 9, 1, True)
        rows = store.samples("r1", D0 - timedelta(hours=1), D0 + timedelta(hours=1))
        assert [(r.children_lo, r.low) for r in rows] == [(3, False)]

    def test_the_window_is_half_open_and_per_room(self, store):
        for i in range(3):
            store.add_sample("r1", D0 + timedelta(minutes=i), 1, 1, 1, False)
        store.add_sample("r2", D0, 4, 4, 1, False)
        start = D0.replace(second=0)
        got = store.samples("r1", start, start + timedelta(minutes=2))
        assert [r.at for r in got] == [start, start + timedelta(minutes=1)]
        assert len(store.samples("r2", start, start + timedelta(hours=1))) == 1

    def test_a_backwards_range_is_refused(self, store):
        with pytest.raises(ValueError):
            store.add_sample("r1", D0, 5, 3, 1, False)
        with pytest.raises(ValueError):
            store.add_sample("r1", D0, -1, 3, 1, False)

    def test_first_sample_date_is_none_before_the_first(self, store):
        assert store.first_sample_date() is None
        store.add_sample("r1", D0 + timedelta(days=1), 1, 1, 1, False)
        store.add_sample("r2", D0, 1, 1, 1, False)
        assert store.first_sample_date() == D0.replace(second=0)

    def test_nothing_in_the_store_ever_deletes_a_sample(self):
        source = (Path(__file__).parents[1] / "vg" / "events" / "rooms.py"
                  ).read_text(encoding="utf-8")
        assert not re.search(r"DELETE\s+FROM\s+room_sample", source, re.I)

    def test_a_sample_holds_no_child(self, store):
        cols = [r[1] for r in store._conn.execute("PRAGMA table_info(room_sample)")]
        assert cols == ["room_id", "at", "children_lo", "children_hi",
                        "staff", "low"]


class TestWorkerHook:
    def make(self, **spec):
        rig = Rig(**spec)
        rig.samples = []
        rig.w.on_sample = lambda *a: rig.samples.append(a)
        return rig

    def test_one_sample_a_minute_while_watched(self):
        rig = self.make()
        rig.run(200, children=2)
        n = len(rig.samples)
        assert 3 <= n <= 4                                # 200 s: first, +60, +120, +180
        times = [s[5] for s in rig.samples]
        assert all((b - a).total_seconds() >= 60 for a, b in zip(times, times[1:]))

    def test_the_sample_carries_the_range_the_staff_and_the_flag(self):
        rig = self.make()
        rig.run(30, children=2)
        room_id, lo, hi, staff, low, when = rig.samples[0]
        assert room_id == "r1" and 0 <= lo <= hi <= 2
        assert low is False and when >= at(3)
        assert staff is None or staff == 0                # no face check yet / none found

    def test_a_room_that_is_not_watched_writes_nothing(self):
        rig = self.make(paused=True)
        rig.run(130, children=2)
        assert rig.samples == []

    def test_the_starting_seconds_write_nothing(self):
        rig = self.make()
        rig.run(2, children=2)
        assert rig.samples == []

    def test_no_ruler_means_no_children_range_so_no_sample(self):
        rig = self.make(ruler=None)
        rig.run(130, children=3)
        assert rig.status.children is None
        assert rig.samples == []                          # unknown is not 0

    def test_no_hook_is_fine(self):
        rig = Rig()
        rig.run(70, children=2)                           # on_sample is None

    def test_a_failing_hook_costs_one_sample_not_the_worker(self):
        rig = Rig()
        calls = []

        def boom(*a):
            calls.append(a)
            raise RuntimeError("disk full")
        rig.w.on_sample = boom
        rig.run(130, children=2)
        assert len(calls) >= 2                            # it kept trying
        assert rig.status is not None                     # and the room kept going

    def test_below_ratio_is_sampled_as_low(self):
        rig = self.make(target_ratio=1)
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(70, children=2, adults=1, wrap=40)
        assert rig.status.below_target is True
        assert rig.samples[-1][4] is True
