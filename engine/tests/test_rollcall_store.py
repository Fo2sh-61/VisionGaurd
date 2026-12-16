"""The emergency roll call's store and list rules (spec 038 slice 4, S4-T003).

What can lie here: a list with somebody missing, a child shown out because of a
wrong tap that cannot be seen again, two calls running at once, a face mark
that fights a teacher's undo, and a record that can be edited afterwards.
"""

from __future__ import annotations

import re
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vg.events import rollcalls as module
from vg.events.rollcalls import (
    ChildInfo, MemberSeed, RollCallError, RollCallStore, StaffInfo, build_members)

T0 = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)


def at(seconds):
    return T0 + timedelta(seconds=seconds)


def child(pid, name, room="r1", room_name="Sunflowers"):
    return ChildInfo(pid, name, room, room_name)


# ---------------------------------------------------------------------------
# the list rules (pure)
# ---------------------------------------------------------------------------

class TestBuildMembers:
    def test_every_enrolled_child_is_on_the_list_seen_ones_first(self):
        members = build_members(
            [child("a", "Adam"), child("b", "Bana"), child("c", "Carl")],
            arrived_today={"b"}, picked_up_today=set(), staff_seen_today=[])
        assert [(m.person_id, m.source, m.seen_today) for m in members] == [
            ("b", "arrived", True), ("a", "notSeen", False), ("c", "notSeen", False)]
        assert all(m.kind == "child" and m.out_how is None for m in members)

    def test_a_child_collected_today_starts_out_by_pickup(self):
        members = build_members(
            [child("a", "Adam"), child("b", "Bana")], {"a", "b"},
            {"a": at(-3600)}, [])
        a = next(m for m in members if m.person_id == "a")
        assert (a.out_how, a.out_at, a.source, a.seen_today) == \
            ("pickedUp", at(-3600), "pickedUp", True)
        b = next(m for m in members if m.person_id == "b")
        assert b.out_how is None

    def test_a_collected_child_never_read_arriving_is_still_listed(self):
        (m,) = build_members([child("a", "Adam")], set(), {"a"}, [])
        assert (m.out_how, m.seen_today) == ("pickedUp", False)

    def test_a_pickup_nobody_checked_is_the_callers_to_leave_out(self):
        # the caller passes only AUTHORISED pickups; one left out stays not out
        (m,) = build_members([child("a", "Adam")], {"a"}, set(), [])
        assert m.out_how is None

    def test_staff_seen_today_carry_the_last_seen_time_and_team(self):
        members = build_members(
            [child("a", "Adam")], set(), set(),
            [StaffInfo("t1", "Sara", "Sunflowers team", at(-600))])
        s = members[-1]
        assert (s.kind, s.source, s.team, s.last_seen_at, s.seen_today) == \
            ("staff", "staff", "Sunflowers team", at(-600), True)
        assert s.room_id is None

    def test_a_person_listed_twice_is_listed_once(self):
        members = build_members(
            [child("a", "Adam"), child("a", "Adam")], set(), set(),
            [StaffInfo("a", "Adam", None, None)])
        assert len(members) == 1

    def test_the_order_is_arrived_collected_not_seen_then_staff_by_room_and_name(self):
        members = build_members(
            [child("1", "Zed", "r2", "Bees"), child("2", "Amy", "r1", "Ants"),
             child("3", "Cal", "r1", "Ants"), child("4", "Dan", "r1", "Ants")],
            arrived_today={"1", "2"}, picked_up_today={"3"},
            staff_seen_today=[StaffInfo("s", "Sara")])
        assert [m.person_id for m in members] == ["2", "1", "3", "4", "s"]

    def test_no_children_and_no_staff_is_an_empty_list_not_an_error(self):
        assert build_members([], set(), set(), []) == []


# ---------------------------------------------------------------------------
# the store
# ---------------------------------------------------------------------------

@pytest.fixture
def calls():
    tmp = tempfile.TemporaryDirectory()
    s = RollCallStore(Path(tmp.name) / "vg.db")
    try:
        yield s
    finally:
        s.close()
        tmp.cleanup()


def seeds():
    return build_members(
        [child("a", "Adam"), child("b", "Bana"), child("c", "Carl")],
        {"a", "b"}, {"c": at(-100)},
        [StaffInfo("t", "Sara", "Team", at(-50))])


@pytest.fixture
def call(calls):
    return calls.start("Sara", at(0), "2026-12-16", seeds())


def state(calls, call_id):
    return {m.person_id: m for m in calls.members(call_id)}


class TestStart:
    def test_a_call_is_one_row_with_a_fixed_list_and_the_collected_start_out(self, calls, call):
        assert (call.started_by, call.local_date, call.running, call.unknown_seen) == \
            ("Sara", "2026-12-16", True, 0)
        m = state(calls, call.id)
        assert set(m) == {"a", "b", "c", "t"}
        assert (m["c"].out, m["c"].out_how, m["c"].out_at) == (True, "pickedUp", at(-100))
        assert (m["a"].out, m["t"].out) == (False, False)
        assert m["a"].name == "Adam" and m["a"].room_name == "Sunflowers"
        assert calls.running_id() == call.id and calls.is_running()
        assert calls.current().id == call.id

    def test_a_second_call_while_one_runs_is_refused_with_the_running_id(self, calls, call):
        with pytest.raises(RollCallError) as err:
            calls.start("Omar", at(5), "2026-12-16", seeds())
        assert (err.value.why, err.value.running_id) == ("running", call.id)
        assert len(calls.list_calls()) == 1

    def test_the_database_itself_refuses_two_running_rows(self, calls, call):
        with pytest.raises(sqlite3.IntegrityError):
            with calls._conn:
                calls._conn.execute(
                    "INSERT INTO rollcall (id, local_date, started_at, started_by) "
                    "VALUES ('x', 'd', 't', 'b')")

    def test_two_people_pressing_at_once_make_one_call(self, calls):
        results = []

        def press(who):
            try:
                results.append(calls.start(who, at(0), "2026-12-16", seeds()).id)
            except RollCallError as err:
                results.append(err.why)
        threads = [threading.Thread(target=press, args=(w,)) for w in ("A", "B", "C")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert sorted(r == "running" for r in results) == [False, True, True]
        assert len(calls.list_calls()) == 1

    def test_a_new_call_may_start_once_the_last_ended(self, calls, call):
        calls.end(call.id, "Sara", at(60))
        assert not calls.is_running() and calls.current() is None
        second = calls.start("Omar", at(120), "2026-12-16", seeds())
        assert second.id != call.id and calls.running_id() == second.id

    def test_a_restart_finds_the_call_still_running(self, tmp_path):
        s = RollCallStore(tmp_path / "vg.db")
        first = s.start("Sara", at(0), "2026-12-16", seeds())
        s.close()
        s = RollCallStore(tmp_path / "vg.db")
        try:
            assert s.running_id() == first.id
            assert state(s, first.id)["c"].out_how == "pickedUp"
        finally:
            s.close()


class TestHandMarks:
    def test_a_hand_mark_says_who_and_how_and_never_face(self, calls, call):
        assert calls.mark_hand(call.id, "a", True, "Sara", at(10)) is True
        a = state(calls, call.id)["a"]
        assert (a.out, a.out_how, a.out_by, a.out_at, a.out_camera) == \
            (True, "hand", "Sara", at(10), None)

    def test_marking_somebody_already_out_writes_nothing(self, calls, call):
        calls.mark_hand(call.id, "a", True, "Sara", at(10))
        assert calls.mark_hand(call.id, "a", True, "Omar", at(11)) is False
        assert state(calls, call.id)["a"].out_by == "Sara"
        assert len(calls.events(call.id)) == 2          # the pickup + one mark

    def test_an_undo_is_an_event_and_stays_in_the_record(self, calls, call):
        calls.mark_hand(call.id, "a", True, "Sara", at(10))
        assert calls.mark_hand(call.id, "a", False, "Omar", at(20)) is True
        assert state(calls, call.id)["a"].out is False
        trail = [(e.person_id, e.what, e.how, e.by) for e in calls.events(call.id)
                 if e.person_id == "a"]
        assert trail == [("a", "out", "hand", "Sara"), ("a", "undo", "hand", "Omar")]

    def test_an_undo_of_somebody_not_out_writes_nothing(self, calls, call):
        assert calls.mark_hand(call.id, "a", False, "Sara", at(10)) is False
        assert not any(e.person_id == "a" for e in calls.events(call.id))

    def test_a_collected_child_can_be_taken_back_by_hand(self, calls, call):
        assert calls.mark_hand(call.id, "c", False, "Sara", at(10)) is True
        assert state(calls, call.id)["c"].out is False

    def test_somebody_not_on_the_list_is_refused(self, calls, call):
        with pytest.raises(RollCallError) as err:
            calls.mark_hand(call.id, "stranger", True, "Sara", at(10))
        assert err.value.why == "notMember"

    def test_an_ended_or_unknown_call_takes_no_marks(self, calls, call):
        calls.end(call.id, "Sara", at(60))
        with pytest.raises(RollCallError) as err:
            calls.mark_hand(call.id, "a", True, "Sara", at(70))
        assert err.value.why == "ended"
        with pytest.raises(RollCallError) as err:
            calls.mark_hand("nope", "a", True, "Sara", at(70))
        assert err.value.why == "missing"


class TestFaceMarks:
    def test_a_face_marks_out_with_the_camera_and_the_score(self, calls, call):
        assert calls.mark_face(call.id, "a", "gate", at(15), 0.71) is True
        a = state(calls, call.id)["a"]
        assert (a.out, a.out_how, a.out_camera, a.out_score, a.out_by, a.out_at) == \
            (True, "face", "gate", 0.71, None, at(15))

    def test_once_per_person_per_call(self, calls, call):
        assert calls.mark_face(call.id, "a", "gate", at(15), 0.7) is True
        assert calls.mark_face(call.id, "a", "gate2", at(16), 0.9) is False
        assert sum(e.person_id == "a" for e in calls.events(call.id)) == 1

    def test_a_face_does_not_fight_a_teachers_undo(self, calls, call):
        calls.mark_face(call.id, "a", "gate", at(15), 0.7)
        calls.mark_hand(call.id, "a", False, "Sara", at(20))       # wrong, put back
        assert calls.mark_face(call.id, "a", "gate", at(25), 0.8) is False
        assert state(calls, call.id)["a"].out is False

    def test_a_face_does_not_overwrite_a_hand_mark(self, calls, call):
        calls.mark_hand(call.id, "a", True, "Sara", at(10))
        assert calls.mark_face(call.id, "a", "gate", at(15), 0.7) is False
        assert state(calls, call.id)["a"].out_how == "hand"

    def test_a_collected_child_seen_again_stays_out_by_pickup(self, calls, call):
        assert calls.mark_face(call.id, "c", "gate", at(15), 0.7) is False
        assert state(calls, call.id)["c"].out_how == "pickedUp"

    def test_a_face_after_a_hand_undo_of_a_pickup_is_allowed(self, calls, call):
        calls.mark_hand(call.id, "c", False, "Sara", at(10))
        assert calls.mark_face(call.id, "c", "gate", at(15), 0.7) is True
        assert state(calls, call.id)["c"].out_how == "face"

    def test_a_person_not_on_the_list_or_a_finished_call_writes_nothing(self, calls, call):
        assert calls.mark_face(call.id, "stranger", "gate", at(15), 0.7) is False
        assert calls.mark_face("nope", "a", "gate", at(15), 0.7) is False
        calls.end(call.id, "Sara", at(60))
        assert calls.mark_face(call.id, "a", "gate", at(70), 0.7) is False

    def test_the_worker_hook_marks_the_call_that_runs(self, calls):
        assert calls.mark_face_current("gate", "a", at(1), 0.7) is False     # none runs
        call = calls.start("Sara", at(0), "2026-12-16", seeds())
        assert calls.mark_face_current("gate", "a", at(1), 0.7) is True
        assert state(calls, call.id)["a"].out_how == "face"

    def test_staff_are_marked_like_children(self, calls, call):
        assert calls.mark_face(call.id, "t", "gate", at(15), 0.66) is True
        assert state(calls, call.id)["t"].out_how == "face"


class TestAddAndUnknown:
    def test_somebody_added_by_hand_is_listed_with_who_added_them(self, calls, call):
        seed = MemberSeed("z", "child", "Zed", "hand", room_id="r2", room_name="Bees")
        assert calls.add_member(call.id, seed, "Sara", at(30)) is True
        z = state(calls, call.id)["z"]
        assert (z.source, z.added_by, z.out, z.seen_today, z.room_name) == \
            ("hand", "Sara", False, False, "Bees")
        assert calls.add_member(call.id, seed, "Omar", at(31)) is False      # already on it
        assert state(calls, call.id)["z"].added_by == "Sara"

    def test_adding_to_an_ended_call_is_refused(self, calls, call):
        calls.end(call.id, "Sara", at(60))
        with pytest.raises(RollCallError) as err:
            calls.add_member(call.id, MemberSeed("z", "child", "Zed", "hand"), "S", at(61))
        assert err.value.why == "ended"

    def test_unknown_faces_are_counted_only_while_a_call_runs(self, calls):
        assert calls.count_unknown() is False
        call = calls.start("Sara", at(0), "2026-12-16", seeds())
        assert calls.count_unknown_current("gate", at(1)) is True
        assert calls.count_unknown(call.id) is True
        assert calls.get(call.id).unknown_seen == 2
        calls.end(call.id, "Sara", at(60))
        assert calls.count_unknown(call.id) is False
        assert calls.get(call.id).unknown_seen == 2


class TestEnd:
    def test_ending_is_recorded_once(self, calls, call):
        done = calls.end(call.id, "Omar", at(300))
        assert (done.ended_by, done.ended_at, done.running) == ("Omar", at(300), False)
        with pytest.raises(RollCallError) as err:
            calls.end(call.id, "Sara", at(400))
        assert err.value.why == "ended"
        assert calls.get(call.id).ended_by == "Omar"
        with pytest.raises(RollCallError) as err:
            calls.end("nope", "Sara", at(400))
        assert err.value.why == "missing"

    def test_ending_with_people_not_out_is_allowed_and_the_final_list_keeps_them(self, calls, call):
        calls.end(call.id, "Sara", at(60))
        final = state(calls, call.id)
        assert not final["a"].out and not final["t"].out and final["c"].out

    def test_history_is_newest_first_and_filters_by_date(self, calls):
        first = calls.start("Sara", at(0), "2026-12-15", seeds())
        calls.end(first.id, "Sara", at(60))
        second = calls.start("Omar", at(100), "2026-12-16", seeds())
        assert [c.id for c in calls.list_calls()] == [second.id, first.id]
        assert [c.id for c in calls.list_calls("2026-12-16", "2026-12-16")] == [second.id]


class TestAppendOnly:
    def test_the_source_never_deletes_and_updates_only_the_call_row(self):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert not re.search(r"\bDELETE\b", source)
        updates = re.findall(r"UPDATE\s+(\w+)", source)
        assert set(updates) == {"rollcall"}
        assert not re.search(r"UPDATE\s+rollcall_(member|event)", source)
        assert not re.search(r"INSERT OR REPLACE", source, re.I)


class TestDoorAudit:
    """Round 1: a face mark and an unknown count write an audit entry first,
    with ids and the camera only."""

    def test_a_face_mark_is_audited_before_the_row_with_ids_only(self, calls, call):
        seen = []

        def audit(actor, action, subject, detail):
            seen.append((action, subject, detail, state(calls, call.id)["a"].out))

        calls.audit = audit
        assert calls.mark_face(call.id, "a", "gate", at(15), 0.7) is True
        (action, subject, detail, out_before) = seen[0]
        assert (action, subject) == ("rollcall.face", call.id)
        assert out_before is False                      # not written yet
        assert "gate" in detail and "Adam" not in detail and "person a " not in detail

    def test_no_audit_when_nothing_is_written(self, calls, call):
        calls.mark_face(call.id, "a", "gate", at(15), 0.7)
        seen = []
        calls.audit = lambda *a: seen.append(a)
        assert calls.mark_face(call.id, "a", "gate", at(16), 0.7) is False
        assert calls.mark_face(call.id, "nobody", "gate", at(16), 0.7) is False
        calls.end(call.id, "Sara", at(60))
        assert calls.mark_face(call.id, "b", "gate", at(61), 0.7) is False
        assert calls.count_unknown(call.id) is False
        assert seen == []

    def test_a_failing_audit_means_no_row(self, calls, call):
        def boom(*a):
            raise RuntimeError("audit down")

        calls.audit = boom
        with pytest.raises(RuntimeError):
            calls.mark_face(call.id, "a", "gate", at(15), 0.7)
        assert state(calls, call.id)["a"].out is False

    def test_an_unknown_count_is_audited_first(self, calls, call):
        seen = []
        calls.audit = lambda actor, action, subject, detail: seen.append(
            (action, subject, calls.get(call.id).unknown_seen))
        assert calls.count_unknown_current("gate", at(1)) is True
        assert seen == [("rollcall.unknown", call.id, 0)]
        assert calls.get(call.id).unknown_seen == 1
