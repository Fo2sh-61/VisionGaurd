"""Door cameras during an emergency roll call (spec 038 slice 4, S4-T003).

Fake face pipeline, real gallery of unit vectors, frame time only. What can
lie here: an exit door that works all day, a window that silences the doors in
an emergency, a pickup row or alert written in the middle of a fire drill, a
weak face that marks a child safe, a name in a log line, and an adult on the
roll.
"""

from __future__ import annotations

import logging
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg.clock import FixedClock
from vg.features.pickup import PickupWorker
from vg.identity.gallery import FaceGallery
from vg.identity.links import PersonLinks
from vg.ingest.source import Frame

T0 = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)    # 03:00: inside no window
MODEL = "sface"


def at(sec):
    return T0 + timedelta(seconds=sec)


def unit(seed, n=128):
    v = np.random.default_rng(seed).normal(size=n).astype(np.float32)
    return v / np.linalg.norm(v)


def blend(seed, score, other=9999):
    a, b = unit(seed), unit(other)
    b = b - a * float(a @ b)
    b /= np.linalg.norm(b)
    return (a * score + b * float(np.sqrt(1 - score ** 2))).astype(np.float32)


class NoBus:
    def subscribe(self, *a, **kw):  # pragma: no cover
        raise AssertionError("never started")


class FakePipeline:
    def __init__(self):
        self.faces = []
        self.observed = 0

    def observe(self, image, **kw):
        self.observed += 1
        return [SimpleNamespace(
            face=SimpleNamespace(x=x, y=y, w=size, h=size),
            embedding=vec, model=MODEL) for vec, x, y, size in self.faces]


@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name) / "vg.db"
    gallery = FaceGallery(path, MODEL, threshold=0.363)
    links = PersonLinks(path)
    try:
        yield SimpleNamespace(gallery=gallery, links=links)
    finally:
        links.close()
        gallery.close()
        tmp.cleanup()


def enrol(parts, pid, name, kind, seed):
    parts.gallery.add_person(pid, name, kind)
    parts.gallery.add_embedding(pid, unit(seed), MODEL)


class Gate:
    """One door camera. `calling` is the roll call switch."""

    def __init__(self, parts, kind="exit", windows=None):
        self.pipe = FakePipeline()
        self.kind = kind
        self.windows = windows if windows is not None else {}
        self.calling = False
        self.exits = []
        self.unknowns = []
        self.decisions = []
        self.w = PickupWorker(
            NoBus(), ["gate"], pipeline=self.pipe, gallery=parts.gallery,
            links=parts.links, clock=FixedClock(0),
            door_of=lambda cid: self.kind,
            window_of=lambda kind: self.windows.get(kind),
            on_pickup=self.decisions.append,
            rollcall_on=lambda: self.calling,
            on_exit_seen=lambda *a: self.exits.append(a),
            on_unknown_seen=lambda *a: self.unknowns.append(a))
        self.now = 0.0
        self.i = 0
        self.result = None

    def run(self, seconds, faces, step=0.5):
        end = self.now + seconds
        while self.now < end:
            self.pipe.faces = faces
            self.result = self.w.analyse(Frame(
                camera_id="gate", image=np.zeros((480, 640, 3), np.uint8),
                captured_at=at(self.now), sequence=self.i))
            self.i += 1
            self.now += step
        return self.result

    def ids(self):
        return [e[1] for e in self.exits]


def face(vec, x=100, size=100):
    return (vec, x, 100, size)


@pytest.fixture
def people(parts):
    enrol(parts, "adam", "Adam", "Child", 1)
    enrol(parts, "jana", "Jana", "Child", 2)
    enrol(parts, "mum", "Mum", "Adult", 3)
    enrol(parts, "sara", "Sara", "Staff", 5)
    parts.links.link("mum", "adam")
    return parts


# ---------------------------------------------------------------------------
# an exit door
# ---------------------------------------------------------------------------

class TestExitDoor:
    def test_it_does_no_work_at_all_without_a_call(self, people):
        g = Gate(people, "exit")
        reading = g.run(10, [face(unit(1))])
        assert g.pipe.observed == 0                       # no model call, ever
        assert (reading.watching, reading.why, reading.kind) == (False, "noRollCall", "exit")
        assert g.exits == [] and g.decisions == []

    def test_it_reads_during_a_call_at_any_hour_and_marks_a_child_out_once(self, people):
        g = Gate(people, "exit")
        g.calling = True
        reading = g.run(5, [face(unit(1))])
        assert reading.watching and reading.kind == "exit" and reading.faces == 1
        assert g.pipe.observed > 0
        assert len(g.exits) == 1
        camera, person, when, score = g.exits[0]
        assert (camera, person) == ("gate", "adam")
        assert at(0) <= when <= at(5) and score > 0.99
        g.run(10, [face(unit(1))])
        assert len(g.exits) == 1                          # once per person per call

    def test_it_never_pairs_and_never_writes_a_pickup_row(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(60, [face(unit(1), 100), face(unit(3), 300)])       # a child with a linked adult
        assert g.decisions == []
        assert g.ids() == ["adam"]                         # the adult is not on the roll

    def test_staff_are_marked_out_but_only_during_a_call(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(5, [face(unit(5))])
        assert g.ids() == ["sara"]

    def test_the_next_call_starts_clean(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(5, [face(unit(1))])
        g.calling = False
        g.run(2, [face(unit(1))])
        g.calling = True
        g.run(5, [face(unit(1))])
        assert g.ids() == ["adam", "adam"]

    def test_the_call_ending_makes_it_idle_again(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(5, [face(unit(1))])
        seen = g.pipe.observed
        g.calling = False
        reading = g.run(5, [face(unit(1))])
        assert g.pipe.observed == seen and reading.why == "noRollCall"

    def test_a_stale_frame_reads_nothing_even_in_a_call(self, people):
        g = Gate(people, "exit")
        g.calling = True
        reading = g.w.analyse(Frame(camera_id="gate", image=np.zeros((9, 9, 3), np.uint8),
                                    captured_at=at(0), sequence=0, is_stale=True))
        assert reading.why == "cameraOffline" and g.pipe.observed == 0


# ---------------------------------------------------------------------------
# sure, or nobody
# ---------------------------------------------------------------------------

class TestSure:
    def test_a_weak_match_marks_nobody(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(10, [face(blend(1, 0.50))])                  # matched, but below the sure line
        assert g.exits == []

    def test_a_face_seen_once_is_not_held(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(0.5, [face(unit(1))])
        assert g.exits == []

    def test_a_small_face_is_never_read(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(5, [face(unit(1), size=40)])
        assert g.exits == []

    def test_a_removed_person_is_not_marked(self, people):
        g = Gate(people, "exit")
        g.calling = True
        people.gallery.remove_person("adam")
        g.run(5, [face(unit(1))])
        assert g.exits == []

    def test_unknown_faces_are_counted_not_kept(self, people):
        g = Gate(people, "exit")
        g.calling = True
        g.run(5, [face(unit(77))])
        assert g.exits == []
        assert len(g.unknowns) == 1                        # one held face, one count
        assert all(u.crop is None for d in g.w._doors.values() for u in d.unknowns)

    def test_unknown_faces_outside_a_call_are_not_counted(self, people):
        g = Gate(people, "arrival", {"arrival": ("07:00", "09:00")})
        g.run(5, [face(unit(77))])                          # 03:00, no call
        assert g.unknowns == [] and g.pipe.observed == 0


# ---------------------------------------------------------------------------
# arrival and pickup doors during a call
# ---------------------------------------------------------------------------

class TestOtherDoors:
    def test_outside_its_window_a_door_is_idle_without_a_call(self, people):
        g = Gate(people, "pickup", {"pickup": ("13:30", "16:30")})
        reading = g.run(5, [face(unit(1))])
        assert (reading.watching, reading.why) == (False, "outsideWindow")
        assert g.pipe.observed == 0

    def test_a_call_opens_every_door_outside_its_window_and_no_window_at_all(self, people):
        for kind, windows in (("pickup", {"pickup": ("13:30", "16:30")}),
                              ("arrival", {"arrival": ("07:30", "09:00")}),
                              ("arrival", {})):             # noWindow
            g = Gate(people, kind, windows)
            g.calling = True
            reading = g.run(5, [face(unit(1))])
            assert reading.watching and reading.kind == kind
            assert g.ids() == ["adam"]

    def test_outside_the_window_it_only_reads_it_writes_no_pickup_row(self, people):
        g = Gate(people, "pickup", {"pickup": ("13:30", "16:30")})
        g.calling = True
        g.run(60, [face(unit(1), 100), face(unit(3), 300)])
        assert g.decisions == []                           # no row, so no alert in a drill
        assert g.ids() == ["adam"]

    def test_inside_the_window_pairing_goes_on_and_the_exit_is_reported_too(self, people):
        g = Gate(people, "pickup", {"pickup": ("02:00", "04:00")})
        g.calling = True
        g.run(12, [face(unit(1), 100), face(unit(3), 300)])
        assert [d.result for d in g.decisions] == ["authorised"]
        assert g.ids() == ["adam"]

    def test_inside_the_window_without_a_call_nothing_is_reported(self, people):
        g = Gate(people, "pickup", {"pickup": ("02:00", "04:00")})
        g.run(12, [face(unit(1), 100), face(unit(3), 300)])
        assert len(g.decisions) == 1 and g.exits == [] and g.unknowns == []

    def test_staff_at_a_door_are_still_ignored_when_no_call_runs(self, people):
        g = Gate(people, "pickup", {"pickup": ("02:00", "04:00")})
        reading = g.run(5, [face(unit(5))])
        assert reading.faces == 0 and g.exits == []

    def test_a_window_closing_mid_call_still_decides_the_child_held(self, people):
        g = Gate(people, "pickup", {"pickup": ("02:00", "04:00")})
        g.calling = True
        g.run(5, [face(unit(1), 100), face(unit(3), 300)])
        assert g.decisions == []
        g.windows.clear()                                  # the window is gone
        g.run(5, [face(unit(1), 100), face(unit(3), 300)])
        assert len(g.decisions) == 1                       # flushed when pairing stopped
        assert g.ids() == ["adam"]


# ---------------------------------------------------------------------------
# slice 3 is untouched, and nothing about a child is logged
# ---------------------------------------------------------------------------

class TestSafety:
    def test_a_worker_without_the_hooks_behaves_as_before(self, people):
        w = PickupWorker(NoBus(), ["gate"], pipeline=FakePipeline(),
                         gallery=people.gallery, links=people.links,
                         clock=FixedClock(0), door_of=lambda c: "exit",
                         window_of=lambda k: None)
        reading = w.analyse(Frame(camera_id="gate", image=np.zeros((9, 9, 3), np.uint8),
                                  captured_at=at(0), sequence=0))
        assert reading.watching is False and reading.why == "noRollCall"

    def test_a_switch_that_fails_means_no_call(self, people):
        g = Gate(people, "exit")

        def boom():
            raise RuntimeError("db is down")
        g.w.rollcall_on = boom
        reading = g.run(3, [face(unit(1))])
        assert reading.why == "noRollCall" and g.pipe.observed == 0

    def test_a_failing_mark_is_tried_again_and_never_breaks_the_frame(self, people):
        g = Gate(people, "exit")
        g.calling = True
        calls = []

        def flaky(*a):
            calls.append(a)
            if len(calls) == 1:
                raise RuntimeError("database is locked")
        g.w.on_exit_seen = flaky
        g.run(6, [face(unit(1))])
        assert len(calls) == 2                             # the second frame retried

    def test_nothing_about_anybody_reaches_a_log_line(self, people, caplog):
        caplog.set_level(logging.DEBUG)
        g = Gate(people, "exit")
        g.calling = True
        g.w.on_exit_seen = lambda *a: (_ for _ in ()).throw(RuntimeError("x"))
        g.w.on_unknown_seen = lambda *a: (_ for _ in ()).throw(RuntimeError("x"))
        g.run(6, [face(unit(1)), face(unit(5), 300), face(unit(77), 450)])
        text = " ".join(r.getMessage() for r in caplog.records).lower()
        for word in ("adam", "sara", "jana", "mum"):
            assert word not in text
        for pid in ("adam", "sara", "jana", "mum"):
            assert pid not in text
