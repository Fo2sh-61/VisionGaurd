"""Rooms, the rules (spec 038 slice 2, S2-T003).

Plain numbers, no camera, no model. The worker tests use a fake detector and a
fake face pipeline; every time comes from `frame.captured_at`, so thirty seconds
is thirty seconds on every machine.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from vg.features import rooms as R
from vg.features.base import Result
from vg.features.rooms import (
    CountRange, EpisodeTracker, RoomBody, RoomsWorker, RoomSources, RoomSpec)
from vg.floor import Mark, RulerError, build_ruler, measure_cm
from vg.identity.gallery import Person
from vg.infer.persons import DetectedPerson
from vg.ingest.source import Frame

T0 = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
FLOOR = ((0.05, 0.4), (0.95, 0.4), (0.95, 0.98), (0.05, 0.98))


def at(sec):
    return T0 + timedelta(seconds=sec)


# A 170 cm person is 0.20 of the frame tall on row 0.5 and 0.40 on row 0.9.
RULER = build_ruler([Mark(0.9, 0.40, 170), Mark(0.5, 0.20, 170)])


def box_for(cm, foot_x, foot_y=0.7):
    """The box a person of `cm` makes on `foot_y` under RULER."""
    k = RULER.scale_at(foot_y)
    h = cm * k
    w = h / 2.5
    return (foot_x - w / 2, foot_y - h, w, h)


# ---------------------------------------------------------------------------
# the floor ruler
# ---------------------------------------------------------------------------

class TestRuler:
    def test_two_marks_build_a_ruler_whichever_order(self):
        assert RULER.marks[0].foot_y == 0.5 and RULER.marks[1].foot_y == 0.9

    def test_each_refusal_is_a_sentence(self):
        bad = [
            [Mark(0.5, 0.2, 170)],
            [Mark(0.5, 0.2, 170), Mark(0.6, 0.25, 170)],       # too close
            [Mark(0.5, 0.2, 170), Mark(0.9, 0.1, 170)],        # near looks smaller
            [Mark(0.5, 0.1, 170), Mark(0.9, 0.5, 170)],        # 5x change
            [Mark(0.5, 0.2, 50), Mark(0.9, 0.4, 170)],         # not believable
            [Mark(0.5, 0.2, 170), Mark(0.9, 0.4, 300)],
        ]
        for marks in bad:
            with pytest.raises(RulerError) as err:
                build_ruler(marks)
            assert str(err.value).endswith(".") and len(str(err.value)) > 20

    def test_a_body_inside_the_span_is_measured(self):
        x, y, w, h = box_for(170, 0.5, 0.7)
        assert measure_cm(RULER, x, y, w, h).cm == pytest.approx(170, abs=0.1)
        x, y, w, h = box_for(100, 0.5, 0.8)
        assert measure_cm(RULER, x, y, w, h).cm == pytest.approx(100, abs=0.1)

    def test_outside_the_span_is_not_measured(self):
        # span is 0.40 .. 1.00; feet at 0.35 are outside
        m = measure_cm(RULER, 0.4, 0.15, 0.08, 0.2)
        assert m.cm is None and "outside" in m.why

    def test_a_body_the_frame_cuts_is_not_measured(self):
        m = measure_cm(RULER, 0.4, 0.55, 0.1, 0.45)         # feet at 1.0
        assert m.cm is None and "cuts" in m.why

    def test_a_seated_shape_is_not_measured(self):
        m = measure_cm(RULER, 0.4, 0.6, 0.2, 0.2)
        assert m.cm is None and "standing" in m.why

    def test_aspect_is_read_in_pixels(self):
        # tall in fractions but a wide picture makes it squat in pixels
        x, y, w, h = box_for(170, 0.5)
        assert measure_cm(RULER, x, y, w, h, frame_aspect=3.0).cm is None


# ---------------------------------------------------------------------------
# the pure rules
# ---------------------------------------------------------------------------

class TestRanges:
    def test_fewer_than_three_checks_is_not_measured(self):
        assert R.people_in_view_range([(at(0), 3), (at(1), 3)], at(2)) is None

    def test_median_and_p90_of_the_last_ten_seconds(self):
        counts = [(at(i), n) for i, n in enumerate([4, 4, 4, 5, 5, 6, 4, 4, 4, 9])]
        assert R.people_in_view_range(counts, at(9)) == CountRange(4, 6)

    def test_old_checks_fall_out_of_the_window(self):
        counts = [(at(0), 9), (at(1), 9), (at(2), 9),
                  (at(20), 2), (at(21), 2), (at(22), 2)]
        assert R.people_in_view_range(counts, at(22)) == CountRange(2, 2)

    def test_nearest_rank_percentile(self):
        assert R.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.9) == 9
        assert R.percentile([5], 0.9) == 5


class TestSizeClass:
    def test_children_need_six_walking_checks_under_125(self):
        assert R.size_class([100.0] * 6) == "child"
        assert R.size_class([100.0] * 5) == "unsure"

    def test_adults_need_three_walking_checks_from_140(self):
        assert R.size_class([170.0] * 3) == "adult"
        assert R.size_class([170.0] * 2) == "unsure"

    def test_the_middle_is_unsure_and_p90_decides(self):
        assert R.size_class([130.0] * 10) == "unsure"
        assert R.size_class([100.0] * 9 + [150.0]) == "child"   # p90 is 100
        assert R.size_class([100.0] * 8 + [150.0] * 2) == "adult"

    def test_a_body_that_never_walked_is_unsure(self):
        assert R.size_class([]) == "unsure"


class TestWalking:
    def trail(self, *points):
        return [(at(t), x, y) for t, x, y in points]

    def test_feet_that_moved_are_walking(self):
        assert R.is_walking(self.trail((0, 0.30, 0.7)), at(2), 0.33, 0.7)

    def test_feet_that_did_not_are_still(self):
        assert not R.is_walking(self.trail((0, 0.30, 0.7)), at(2), 0.305, 0.7)

    def test_a_sample_too_fresh_or_too_old_is_not_a_reference(self):
        assert not R.is_walking(self.trail((1.9, 0.3, 0.7)), at(2), 0.4, 0.7)
        assert not R.is_walking(self.trail((0, 0.3, 0.7)), at(5), 0.4, 0.7)

    def test_matching_is_by_nearest_feet_and_never_shared(self):
        prev = [(0.2, 0.7), (0.5, 0.7)]
        assert R.match_nearest(prev, [(0.52, 0.7), (0.21, 0.7)]) == [1, 0]
        assert R.match_nearest(prev, [(0.9, 0.7)]) == [None]
        # two bodies, one remembered: only one can claim it
        assert R.match_nearest([(0.5, 0.7)], [(0.5, 0.7), (0.52, 0.7)]) == [0, None]


class TestByHeight:
    def test_children_and_the_unsure_make_the_range(self):
        r = R.by_height_range(["child", "child", "unsure", "adult"], staff=1)
        assert r == CountRange(2, 3)

    def test_staff_not_among_the_adults_come_off_both_ends(self):
        r = R.by_height_range(["child", "child", "child", "unsure"], staff=1)
        assert r == CountRange(2, 3)

    def test_it_never_goes_below_zero_or_crosses(self):
        assert R.by_height_range(["child"], staff=3) == CountRange(0, 0)
        assert R.by_height_range([], staff=2) == CountRange(0, 0)


class TestAgreement:
    def test_all_overlap_agree(self):
        assert R.agreement([CountRange(5, 5), CountRange(4, 6),
                            CountRange(5, 7)]) == "agree"

    def test_any_pair_apart_differ(self):
        assert R.agreement([CountRange(5, 5), CountRange(4, 6),
                            CountRange(8, 9)]) == "differ"

    def test_one_or_none(self):
        assert R.agreement([CountRange(5, 5)]) == "oneSource"
        assert R.agreement([]) == "none"

    def test_a_stale_teachers_number_is_left_out_by_the_caller(self):
        src = RoomSources(people_in_view=CountRange(4, 6))
        assert R.sources_agreement(None, src) == "oneSource"
        assert R.sources_agreement(5, src) == "agree"
        assert R.sources_agreement(12, src) == "differ"


class TestState:
    def decide(self, **kw):
        base = dict(why_not=None, staff_recent=False, no_body_for=0.0,
                    alone_candidate=False, alone_for=0.0, alert_after=30.0)
        base.update(kw)
        return R.decide_state(**base)

    def test_not_watched_beats_everything(self):
        assert self.decide(why_not="paused", staff_recent=True) == "notWatched"

    def test_a_staff_face_makes_with_teacher(self):
        assert self.decide(staff_recent=True, alone_candidate=True,
                           alone_for=99) == "withTeacher"

    def test_nobody_for_ten_seconds_is_no_one_seen(self):
        assert self.decide(no_body_for=10.0) == "noOneSeen"
        assert self.decide(no_body_for=9.9) == "cantConfirm"

    def test_alone_must_last_the_delay(self):
        assert self.decide(alone_candidate=True, alone_for=29.9) == "cantConfirm"
        assert self.decide(alone_candidate=True, alone_for=30.0) == "alone"

    def test_alone_needs_a_ruler_a_child_and_nobody_else(self):
        assert not R.is_alone_candidate(False, 3, 0)
        assert not R.is_alone_candidate(True, 0, 0)
        assert not R.is_alone_candidate(True, 3, 1)
        assert R.is_alone_candidate(True, 3, 0)

    def test_anything_else_is_cant_confirm_never_with_teacher(self):
        assert self.decide() == "cantConfirm"

    def test_a_staff_face_counts_for_sixty_seconds(self):
        assert R.staff_is_recent(at(0), at(59.9))
        assert not R.staff_is_recent(at(0), at(60))
        assert not R.staff_is_recent(None, at(1))


class TestBelowTarget:
    def test_more_children_than_the_staff_allow(self):
        assert R.below_target(CountRange(7, 8), 1, 6, "withTeacher")
        assert not R.below_target(CountRange(6, 8), 1, 6, "withTeacher")
        assert R.below_target(CountRange(7, 8), None, 6, "withTeacher")
        assert not R.below_target(CountRange(12, 14), 2, 6, "withTeacher")

    def test_only_while_with_a_teacher_and_only_when_measured(self):
        assert not R.below_target(CountRange(9, 9), 1, 6, "cantConfirm")
        assert not R.below_target(None, 1, 6, "withTeacher")


class TestEpisodes:
    def test_alone_raises_once_however_long_it_lasts(self):
        t = EpisodeTracker(0.0)
        events = [t.update(True, at(s))[0] for s in range(0, 100, 5)]
        assert events.count("raise") == 1

    def test_a_blink_stays_in_the_same_episode(self):
        t = EpisodeTracker(0.0)
        assert t.update(True, at(0)) == ("raise", at(0))
        assert t.update(False, at(5)) == (None, None)
        assert t.update(True, at(9)) == (None, None)
        assert t.update(False, at(20)) == (None, None)
        assert t.update(False, at(30)) == ("end", at(0))

    def test_it_ends_after_ten_seconds_and_a_new_one_raises_again(self):
        t = EpisodeTracker(0.0)
        t.update(True, at(0))
        assert t.update(False, at(1)) == (None, None)
        assert t.update(False, at(11)) == ("end", at(0))
        assert t.update(True, at(20)) == ("raise", at(20))

    def test_five_minutes_before_cant_confirm_raises(self):
        t = EpisodeTracker(300.0)
        assert t.update(True, at(0)) == (None, None)
        assert t.update(True, at(299)) == (None, None)
        assert t.update(True, at(300)) == ("raise", at(0))

    def test_an_episode_never_raised_ends_without_a_sound(self):
        t = EpisodeTracker(300.0)
        t.update(True, at(0))
        assert t.update(False, at(5)) == (None, None)
        assert t.update(False, at(20)) == (None, None)
        assert t.update(True, at(100)) == (None, None)
        assert t.started == at(100)


class TestWatching:
    def spec(self, **kw):
        base = dict(id="r1", camera_id="cam", polygon=FLOOR)
        base.update(kw)
        return RoomSpec(**base)

    def test_paused_and_hours_have_their_own_reasons(self):
        hours = R.HoursConfig()
        local = datetime(2026, 12, 15, 12, 0)
        assert R.watch_reason(self.spec(), local, hours) is None
        assert R.watch_reason(self.spec(paused=True), local, hours) == "paused"
        night = self.spec(hours_mode="custom", hours_from="18:00",
                          hours_to="20:00")
        assert R.watch_reason(night, local, hours) == "outsideHours"


class TestRulerMark:
    def body(self, x=0.4, y=0.4, w=0.1, h=0.3):
        return RoomBody(x, y, w, h, "unsure")

    def test_one_whole_standing_body_gives_its_feet_and_height(self):
        assert R.ruler_mark([self.body()]) == pytest.approx((0.7, 0.3))

    def test_every_other_case_is_a_sentence(self):
        for bodies in ([], [self.body(), self.body(x=0.6)],
                       [self.body(y=0.7)],            # feet at 1.0: cut off
                       [self.body(w=0.3)]):           # not standing
            answer = R.ruler_mark(bodies)
            assert isinstance(answer, str) and answer.endswith(".")
        assert "2 people in view" in R.ruler_mark([self.body(), self.body(x=.6)])
        assert "feet" in R.ruler_mark([self.body(y=0.7)])


# ---------------------------------------------------------------------------
# the worker
# ---------------------------------------------------------------------------

class NoBus:
    def subscribe(self, *a, **kw):  # pragma: no cover
        raise AssertionError("never started")


class Detector:
    def __init__(self):
        self.boxes = []
        self.asked = 0

    def detect(self, frame):
        self.asked += 1
        return [DetectedPerson(x=x, y=y, w=w, h=h, confidence=0.9)
                for x, y, w, h in self.boxes]


class Pipeline:
    """Every body crop yields these face widths (pixels)."""

    def __init__(self):
        self.faces = []
        self.calls = 0

    def observe(self, crop):
        self.calls += 1
        return [SimpleNamespace(face=SimpleNamespace(w=w),
                                embedding=np.ones(4, np.float32), model="m")
                for w in self.faces]


class Gallery:
    def __init__(self):
        self.person = None

    def match(self, embedding, model=None, kinds=None):
        return SimpleNamespace(person=self.person, score=0.9)


STAFF = Person("t1", "Layla", type="Staff")
CHILD = Person("c1", "Adam", type="Student")


class Rig:
    def __init__(self, ruler=RULER, alert_after=5.0, **spec):
        self.det, self.pipe, self.gal = Detector(), Pipeline(), Gallery()
        self.states, self.alerts, self.ends = [], [], []
        self.said = None
        self.spec = RoomSpec(id="r1", camera_id="cam", polygon=FLOOR,
                             ruler=ruler, alert_after_seconds=alert_after,
                             **spec)
        self.w = RoomsWorker(
            NoBus(), self.det, ["cam"], [self.spec], pipeline=self.pipe,
            gallery=self.gal,
            on_state=lambda *a: self.states.append(a),
            on_alert=lambda *a: self.alerts.append(a),
            on_alert_end=lambda *a: self.ends.append(a),
            teacher_said=lambda rid: self.said)
        self.i = 0
        self.now = 0.0
        self.result = None

    def frame(self, sec, stale=False):
        return Frame(camera_id="cam", image=np.zeros((100, 100, 3), np.uint8),
                     captured_at=at(sec), sequence=self.i, is_stale=stale)

    def run(self, seconds, children=0, adults=0, step=0.5, wrap=1000):
        """Walk bodies slowly along the floor for `seconds`; `wrap` sends them
        back to the start every that many checks (long runs)."""
        end = self.now + seconds
        while self.now < end:
            boxes = []
            for k in range(children + adults):
                cm = 170 if k >= children else 100
                boxes.append(box_for(cm, 0.1 + 0.15 * k + 0.008 * (self.i % wrap)))
            self.det.boxes = boxes
            self.result = self.w.analyse(self.frame(self.now))
            self.i += 1
            self.now += step
        return self.result

    @property
    def status(self):
        return self.w.status("r1")


class TestWorker:
    def test_a_paused_room_costs_no_detection(self):
        rig = Rig(paused=True)
        res = rig.run(3, children=2)
        assert rig.det.asked == 0 and res.watching is False
        assert rig.status.state == "notWatched"
        assert rig.status.why_not == "paused"

    def test_outside_its_hours_it_is_not_watched_either(self):
        rig = Rig(hours_mode="custom", hours_from="18:00", hours_to="20:00")
        rig.run(2, children=1)
        assert rig.det.asked == 0 and rig.status.why_not == "outsideHours"

    def test_the_first_seconds_are_starting(self):
        rig = Rig()
        rig.run(2, children=1)
        assert rig.status.state == "notWatched"
        assert rig.status.why_not == "starting"

    def test_a_stale_frame_reads_camera_offline(self):
        rig = Rig()
        rig.run(5, children=1)
        rig.det.asked = 0
        rig.w.analyse(rig.frame(5.0, stale=True))
        assert rig.status.why_not == "cameraOffline" and rig.det.asked == 0

    def test_children_walking_with_no_staff_face_turn_alone_after_the_delay(self):
        rig = Rig(alert_after=5.0)
        rig.run(8, children=2)
        assert rig.status.state == "cantConfirm"    # child-sized only just known
        rig.run(12, children=2)
        st = rig.status
        assert st.state == "alone"
        assert st.sources.by_height.lo == 2
        assert st.sources.by_height_note is None
        assert {b.size for b in st.bodies} == {"child"}
        assert [a[1] for a in rig.alerts] == ["alone"]

    def test_alone_alerts_once_per_episode_and_ends_when_a_teacher_is_back(self):
        rig = Rig(alert_after=5.0)
        rig.run(25, children=2)
        assert len(rig.alerts) == 1
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(2, children=2)
        assert rig.status.state == "withTeacher"
        rig.run(15, children=2)
        assert len(rig.alerts) == 1 and len(rig.ends) == 1
        assert rig.ends[0][1] == "alone"

    def test_the_state_changes_are_reported_in_order(self):
        rig = Rig(alert_after=5.0)
        rig.run(25, children=2)
        assert [(s[1], s[2]) for s in rig.states] == [
            (None, "notWatched"), ("notWatched", "cantConfirm"),
            ("cantConfirm", "alone")]

    def test_an_adult_with_no_face_is_cant_confirm_never_with_teacher(self):
        rig = Rig()
        rig.run(30, children=2, adults=1)
        st = rig.status
        assert st.state == "cantConfirm"
        assert st.sources.adults_unconfirmed == 1
        assert not any(s[2] == "withTeacher" for s in rig.states)

    def test_cant_confirm_raises_after_five_minutes_once(self):
        rig = Rig()
        rig.run(330, children=1, adults=1, wrap=40)
        assert [a[1] for a in rig.alerts] == ["unconfirmed"]

    def test_no_ruler_means_never_alone_and_children_not_measured(self):
        rig = Rig(ruler=None)
        rig.run(30, children=3)
        st = rig.status
        assert st.state == "cantConfirm" and st.children is None
        assert st.sources.by_height is None
        assert st.sources.by_height_note == "noRuler"
        assert st.sources.people_in_view == CountRange(3, 3)
        assert not rig.alerts

    def test_a_staff_face_makes_with_teacher_and_counts_staff(self):
        rig = Rig()
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, children=2, adults=1)
        st = rig.status
        assert st.state == "withTeacher"
        assert st.sources.staff_by_face == 1
        assert st.sources.adults_unconfirmed == 0

    def test_a_child_face_is_dropped_unnamed_unlogged_and_never_a_teacher(
            self, caplog):
        rig = Rig()
        rig.pipe.faces, rig.gal.person = [100], CHILD
        with caplog.at_level(logging.DEBUG):
            rig.run(20, children=2)
        st = rig.status
        assert st.state != "withTeacher" and st.sources.staff_by_face == 0
        assert rig.w._machines["r1"].staff == {}
        assert "Adam" not in caplog.text and "c1" not in caplog.text
        assert "Adam" not in repr(st) and "Adam" not in repr(rig.result)

    def test_a_face_under_eighty_pixels_is_not_used(self):
        rig = Rig()
        rig.pipe.faces, rig.gal.person = [79], STAFF
        rig.run(10, children=1, adults=1)
        assert rig.status.state != "withTeacher"

    def test_faces_are_looked_for_on_every_fifth_check_only(self):
        rig = Rig(ruler=None)
        rig.run(5, children=1)           # ten checks, one body, never alone
        assert rig.pipe.calls == 2       # checks 1 and 6

    def test_a_room_that_can_become_alone_looks_every_check(self):
        rig = Rig(alert_after=60.0)
        rig.run(12, children=1)
        before = rig.pipe.calls
        rig.run(2, children=1)           # alone-in-waiting by now
        assert rig.pipe.calls - before == 4

    def test_an_empty_room_reads_no_one_seen_after_ten_seconds(self):
        rig = Rig()
        rig.run(8)
        assert rig.status.state == "cantConfirm"
        rig.run(6)
        assert rig.status.state == "noOneSeen"
        assert rig.status.sources.people_in_view == CountRange(0, 0)

    def test_the_teachers_number_joins_the_agreement_and_never_changes_a_count(
            self):
        rig = Rig()
        rig.run(20, children=3)
        rig.said = 3
        assert rig.status.sources.agreement == "agree"
        rig.said = 12
        st = rig.status
        assert st.sources.agreement == "differ"
        assert st.children == CountRange(3, 3)
        rig.said = None
        assert rig.status.sources.agreement == "agree"

    def test_below_target_is_info_the_room_stays_with_teacher(self):
        rig = Rig(target_ratio=1)
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(20, children=2, adults=1)
        st = rig.status
        assert st.state == "withTeacher" and st.below_target is True
        assert st.children.lo == 2

    def test_below_target_alerts_after_five_minutes_once(self):
        rig = Rig(target_ratio=1)
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(330, children=2, adults=1, wrap=40)
        assert [a[1] for a in rig.alerts] == ["ratio"]

    def test_standing_still_bodies_are_unsure_and_block_alone(self):
        rig = Rig(alert_after=2.0)
        rig.det.boxes = [box_for(100, 0.4)]
        for i in range(60):
            rig.w.analyse(rig.frame(i * 0.5))
        st = rig.status
        assert st.state == "cantConfirm"
        assert st.sources.by_height == CountRange(0, 1)
        assert st.sources.by_height_note == "fewWalking"

    def test_bodies_off_the_ruler_are_reported_as_refused(self):
        rig = Rig()
        rig.det.boxes = [(0.4, 0.5, 0.2, 0.2)]        # seated shape: refused
        for i in range(20):
            rig.w.analyse(rig.frame(i * 0.5))
        assert rig.status.sources.by_height_note == "rulerRefused"
        assert rig.status.state == "cantConfirm"

    def test_a_gap_in_frames_closes_the_state_at_the_last_check(self):
        rig = Rig()
        rig.run(10, children=1)
        last = at(rig.now - 0.5)
        rig.now += 40
        rig.run(1, children=1)
        stalled = [s for s in rig.states if s[2] == "notWatched" and s[3] == last]
        assert len(stalled) == 1 and stalled[0][1] == "alone"

    def test_a_room_leaving_closes_its_state(self):
        rig = Rig()
        rig.run(10, children=1)
        rig.w.set_rooms([])
        rig.w.analyse(rig.frame(rig.now))
        assert rig.states[-1][2] == "notWatched"
        assert rig.w.status("r1") is None

    def test_the_overlay_bodies_carry_a_size_and_no_name(self):
        rig = Rig()
        res = rig.run(10, children=1, adults=1)
        bodies = res.rooms[0].bodies
        assert {b.size for b in bodies} == {"child", "adult"}
        assert all(set(vars(b)) == {"x", "y", "w", "h", "size"} for b in bodies)

    def test_the_ruler_mark_reads_the_one_body_on_the_floor(self):
        rig = Rig(ruler=None)
        rig.run(3, children=1)
        rig.w._results["cam"] = Result("cam", datetime.now(timezone.utc), rig.result)
        mark = rig.w.mark_for("r1")
        assert isinstance(mark, tuple) and mark[0] == pytest.approx(0.7)
        rig.run(3, children=2)
        rig.w._results["cam"] = Result("cam", datetime.now(timezone.utc), rig.result)
        assert "2 people in view" in rig.w.mark_for("r1")


class TestStallAndLeaving:
    def test_an_outage_ends_the_episode_and_the_next_one_raises_again(self):
        rig = Rig(alert_after=5.0)
        rig.run(25, children=2)
        assert len(rig.alerts) == 1 and rig.ends == []
        rig.now += 300                       # the camera went quiet
        rig.run(25, children=2)
        assert len(rig.alerts) == 2 and len(rig.ends) == 1
        assert rig.ends[0][1] == "alone"
        assert rig.alerts[1][2] > rig.alerts[0][2]      # a new start time

    def test_closing_a_room_ends_its_open_episodes(self):
        rig = Rig(alert_after=5.0)
        rig.run(25, children=2)
        rig.w.set_rooms([])
        rig.w.analyse(rig.frame(rig.now))
        assert [e[1] for e in rig.ends] == ["alone"]

    def test_an_episode_never_raised_is_not_ended_by_an_outage(self):
        rig = Rig(alert_after=5.0)
        rig.run(8, children=2)
        rig.now += 300
        rig.run(2, children=2)
        assert rig.ends == []

    def test_hours_that_are_over_close_the_segment_and_write_none(self):
        rig = Rig(hours_mode="custom", hours_from="08:00", hours_to="10:00")
        rig.run(12, children=2)
        before = len(rig.states)
        night = RoomSpec(id="r1", camera_id="cam", polygon=FLOOR, ruler=RULER,
                         alert_after_seconds=5.0, hours_mode="custom",
                         hours_from="18:00", hours_to="20:00")
        rig.w.set_rooms([night])
        rig.run(5, children=2)
        new = rig.states[before:]
        assert [(s[1], s[2]) for s in new] == [(new[0][1], None)]
        assert new[0][1] is not None
        assert rig.status.why_not == "outsideHours"
        rig.run(5, children=2)
        assert len(rig.states) == before + 1       # nothing more is written

    def test_a_room_that_starts_outside_its_hours_writes_nothing(self):
        rig = Rig(hours_mode="custom", hours_from="18:00", hours_to="20:00")
        rig.run(5, children=1)
        assert rig.states == []

    def test_a_paused_room_still_writes_its_not_watched_segment(self):
        rig = Rig(paused=True)
        rig.run(3, children=1)
        assert [(s[1], s[2]) for s in rig.states] == [(None, "notWatched")]


class TestRulerChange:
    def test_heights_from_the_old_ruler_are_dropped(self):
        rig = Rig(alert_after=5.0)
        rig.run(20, children=2)
        machine = rig.w._machines["r1"]
        assert any(f.walking_cm for f in machine.follows) and machine.heights
        other = build_ruler([Mark(0.9, 0.50, 170), Mark(0.5, 0.25, 170)])
        rig.w.set_rooms([RoomSpec(id="r1", camera_id="cam", polygon=FLOOR,
                                  ruler=other, alert_after_seconds=5.0)])
        rig.run(0.5, children=2)
        assert all(len(f.walking_cm) <= 1 for f in machine.follows)
        assert len(machine.heights) == 1


class TestMarkWhenNotWatched:
    def fresh(self, rig):
        rig.w._results["cam"] = Result("cam", datetime.now(timezone.utc),
                                       rig.result)

    def test_a_paused_room_says_it_is_paused_not_no_one_in_view(self):
        rig = Rig(paused=True)
        rig.run(3)
        self.fresh(rig)
        answer = rig.w.mark_for("r1")
        assert "paused" in answer and "No one is in view" not in answer

    def test_outside_hours_says_so(self):
        rig = Rig(hours_mode="custom", hours_from="18:00", hours_to="20:00")
        rig.run(3)
        self.fresh(rig)
        assert "watched hours" in rig.w.mark_for("r1")
