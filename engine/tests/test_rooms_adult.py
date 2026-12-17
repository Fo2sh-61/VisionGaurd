"""Rooms: a sure adult by the child/adult model (teacher in class).

Owner decisions of 16 Dec 2026: a room has a teacher when a staff face was seen
in the last 60 s OR a body the model is sure is an adult was seen in the last
20 s; "no teacher seen" raises after one minute; no size rule. The reader here
is a fake that returns fixed chances, so no GPU is needed.
"""

from __future__ import annotations

from test_rooms_core import STAFF, Rig, at

from vg.features import rooms as R


class FakeReader:
    """Ready, and answers `chances[i]` for body i (the last one repeats)."""

    def __init__(self, chances, ready=True, reason=None):
        self.values = list(chances)
        self.ready = ready
        self.reason = reason
        self.calls = []

    def chances(self, crops):
        self.calls.append(len(crops))
        if not self.ready:
            return [None] * len(crops)
        return [self.values[min(i, len(self.values) - 1)]
                for i in range(len(crops))]


def rig_with(reader, **kw):
    rig = Rig(**kw)
    rig.w.reader = reader
    return rig


def reads(*chances, start=0.0, step=1.0):
    return [(at(start + i * step), c) for i, c in enumerate(chances)]


class TestSureAdultRule:
    def test_two_reads_are_not_enough(self):
        assert not R.is_sure_adult(reads(0.01, 0.01), at(2))

    def test_three_reads_with_two_under_is_a_sure_adult(self):
        assert R.is_sure_adult(reads(0.05, 0.10, 0.60), at(2))

    def test_three_reads_with_one_under_is_not(self):
        assert not R.is_sure_adult(reads(0.05, 0.50, 0.60), at(2))

    def test_point_one_six_is_not_sure(self):
        assert not R.is_sure_adult(reads(0.16, 0.16, 0.16), at(2))
        assert not R.is_sure_adult(reads(0.15, 0.15, 0.15), at(2))

    def test_reads_older_than_ten_seconds_do_not_count(self):
        assert not R.is_sure_adult(reads(0.01, 0.01, 0.01), at(30))
        assert R.is_sure_adult(reads(0.01, 0.01, 0.01, start=20), at(30))

    def test_the_share_is_two_thirds_of_what_is_read(self):
        assert R.is_sure_adult(reads(0.05, 0.05, 0.05, 0.05, 0.9, 0.9), at(5))
        assert not R.is_sure_adult(reads(0.05, 0.05, 0.05, 0.9, 0.9, 0.9), at(5))

    def test_the_numbers_are_the_owners(self):
        assert (R.ADULT_BELOW, R.ADULT_MIN_READS) == (0.15, 3)
        assert R.ADULT_WINDOW_SECONDS == 10.0 and R.ADULT_HOLD_SECONDS == 20.0

    def test_the_adult_hold_is_twenty_seconds(self):
        assert R.adult_is_recent(at(0), at(19.9))
        assert not R.adult_is_recent(at(0), at(20))
        assert not R.adult_is_recent(None, at(1))

    def test_face_wins_the_teacher_by(self):
        assert R.teacher_by(True, True) == "face"
        assert R.teacher_by(True, False) == "face"
        assert R.teacher_by(False, True) == "model"
        assert R.teacher_by(False, False) is None

    def test_unconfirmed_raises_after_one_minute(self):
        assert R.ALERT_AFTER_SECONDS["unconfirmed"] == 60.0
        assert R.ALERT_AFTER_SECONDS["ratio"] == 300.0


class TestWorker:
    def test_a_sure_adult_alone_makes_with_teacher_by_model(self):
        rig = rig_with(FakeReader([0.05]))
        rig.run(10, adults=1)
        st = rig.status
        assert st.state == "withTeacher" and st.teacher_by == "model"
        assert st.sources.adults_by_model == 1
        assert st.adult_check_off is None

    def test_one_batched_call_with_every_due_body_and_the_reading_cap(self):
        """The reading cap (17 Dec 2026): bodies are read together, and each
        at most once every 2.5 s, not on every check."""
        reader = FakeReader([0.9, 0.9, 0.05])
        rig = rig_with(reader)
        rig.run(10, children=2, adults=1)
        checks = rig.w._machines["r1"].checks
        assert reader.calls and set(reader.calls) == {3}
        assert checks == 20 and len(reader.calls) == 4     # 0, 2.5, 5, 7.5 s

    def test_the_cap_still_finds_a_sure_adult_within_ten_seconds(self):
        rig = rig_with(FakeReader([0.05]))
        rig.run(5.5, adults=1)                   # reads at 0, 2.5, 5 s
        assert rig.status.state == "withTeacher"
        assert rig.status.sources.adults_by_model == 1

    def test_between_reads_a_sure_adult_still_counts(self):
        rig = rig_with(FakeReader([0.05]))
        rig.run(5.5, adults=1)
        for _ in range(4):                       # checks with no read due
            rig.run(0.5, adults=1)
            assert rig.status.sources.adults_by_model == 1

    def test_no_reads_while_a_staff_face_is_fresh_and_not_a_zero(self):
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, adults=1)
        assert rig.status.teacher_by == "face"
        assert reader.calls == []               # the face already says it
        assert rig.status.sources.adults_by_model is None   # not measured now

    def test_reads_resume_before_the_face_hold_ends(self):
        """The face is gone at 10 s; reads resume 45 s after it, so the model
        has a sure adult before the face's 60 s hold runs out: no gap."""
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, adults=1)
        rig.pipe.faces = []
        seen = set()
        for _ in range(130):                     # 65 s, every check
            rig.run(0.5, adults=1, wrap=40)      # stays on the floor
            seen.add(rig.status.state)
        assert seen == {"withTeacher"}
        assert rig.status.teacher_by == "model"
        assert reader.calls                     # reading resumed

    def test_presence_by_model_holds_twenty_seconds_then_drops(self):
        rig = rig_with(FakeReader([0.05]))
        rig.run(10, adults=1)
        assert rig.status.state == "withTeacher"
        rig.run(15)                              # the adult has left
        assert rig.status.state == "withTeacher"
        rig.run(10)                              # 25 s since the last sure read
        assert rig.status.state != "withTeacher"
        assert rig.status.teacher_by is None

    def test_a_staff_face_wins_the_teacher_by(self):
        rig = rig_with(FakeReader([0.05]))
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, adults=1)
        assert rig.status.state == "withTeacher"
        assert rig.status.teacher_by == "face"

    def test_the_teacher_by_time_restarts_when_the_kind_changes(self):
        rig = rig_with(FakeReader([0.05]))
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, adults=1)
        first = rig.status
        assert first.teacher_by == "face" and first.teacher_by_since is not None
        rig.pipe.faces = []                      # the face is gone, the adult stays
        rig.run(65, adults=1, wrap=40)           # stays on the floor
        later = rig.status
        assert later.state == "withTeacher" and later.teacher_by == "model"
        assert later.since == first.since        # one stretch of withTeacher
        assert later.teacher_by_since > first.teacher_by_since

    def test_no_reader_means_face_only_and_says_why(self):
        rig = Rig()
        rig.run(30, children=1, adults=1)
        st = rig.status
        assert st.state == "cantConfirm" and st.teacher_by is None
        assert st.sources.adults_by_model is None
        assert st.adult_check_off and "model" in st.adult_check_off
        rig.w.reader_error = "needs the GPU (no CUDA GPU found on this box)"
        rig.run(1, children=1, adults=1)
        assert rig.status.adult_check_off.startswith("needs the GPU")

    def test_a_reader_that_is_not_ready_gives_its_reason_and_no_adults(self):
        reader = FakeReader([0.01], ready=False, reason="starting")
        rig = rig_with(reader)
        rig.run(30, adults=1)
        st = rig.status
        assert st.state == "cantConfirm"
        assert st.adult_check_off == "starting"
        assert st.sources.adults_by_model is None
        assert reader.calls == []              # never asked while not ready

    def test_reads_that_come_back_none_are_ignored(self):
        rig = rig_with(FakeReader([None]))
        rig.run(20, adults=1)
        assert rig.status.state == "cantConfirm"
        assert rig.status.sources.adults_by_model == 0

    def test_a_sure_adult_stops_the_alone_candidate(self):
        # Child-sized bodies walking, one of them read as a sure adult: the
        # room is not "alone", no alert is raised, and the clock is not running.
        rig = rig_with(FakeReader([0.9, 0.05]), alert_after=5.0)
        rig.run(25, children=2)
        assert rig.status.state == "withTeacher"
        assert rig.w._machines["r1"].alone_since is None
        assert not [a for a in rig.alerts if a[1] == "alone"]

    def test_children_only_never_make_with_teacher(self):
        # The owner's must-not-fail case: a room of children is never read as
        # having a teacher, whatever the model is unsure about.
        for chance in (0.9, 0.5, 0.2, 0.16):
            rig = rig_with(FakeReader([chance]), alert_after=5.0)
            rig.run(60, children=4)
            assert not any(s[2] == "withTeacher" for s in rig.states), chance
            assert rig.status.state in ("alone", "cantConfirm"), chance
            assert rig.status.teacher_by is None
            assert rig.status.sources.adults_by_model == 0

    def test_a_mixed_read_below_two_thirds_is_not_an_adult(self):
        class Flip(FakeReader):
            def chances(self, crops):
                self.calls.append(len(crops))
                n = len(self.calls)
                return [0.05 if n % 3 == 0 else 0.6 for _ in crops]
        rig = rig_with(Flip([0.0]))
        rig.run(20, adults=1)
        assert rig.status.state == "cantConfirm"

    def test_unconfirmed_raises_after_one_minute_once(self):
        rig = Rig()
        rig.run(55, children=1, adults=1, wrap=40)
        assert not rig.alerts
        rig.run(20, children=1, adults=1, wrap=40)
        assert [a[1] for a in rig.alerts] == ["unconfirmed"]

    def test_a_sure_adult_clears_the_unconfirmed_clock(self):
        reader = FakeReader([0.9, 0.05])
        rig = rig_with(reader)
        rig.run(120, children=1, adults=1, wrap=40)
        assert not rig.alerts
        assert rig.status.state == "withTeacher"

    def test_forgetting_a_room_forgets_the_adult(self):
        rig = rig_with(FakeReader([0.05]))
        rig.run(10, adults=1)
        m = rig.w._machines["r1"]
        assert m.last_adult_at is not None
        rig.now += 60                            # the camera went quiet
        rig.run(1, adults=1)
        assert m.last_adult_at is None or m.last_adult_at > at(60)
        assert rig.status.state != "withTeacher"    # starting again, from nothing

    def test_reads_live_on_the_followed_body_only(self):
        rig = rig_with(FakeReader([0.05]))
        rig.run(5, adults=1)
        m = rig.w._machines["r1"]
        assert all(len(f.reads) > 0 for f in m.current)
        assert not hasattr(m, "tracker_id")


class TestWhereItRuns:
    def test_only_bodies_inside_the_floor_are_read(self):
        from test_rooms_core import box_for
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        # Two bodies on the floor and one with its feet above the floor's top
        # edge (y 0.4): the batch must hold only the two.
        for k in range(6):
            rig.det.boxes = [box_for(170, 0.3), box_for(170, 0.6),
                             box_for(170, 0.8, foot_y=0.3)]
            rig.w.analyse(rig.frame(k * 0.5))
        assert reader.calls and set(reader.calls) == {2}

    def test_a_camera_with_no_room_never_calls_the_reader(self):
        from test_rooms_core import Frame, np
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        other = Frame(camera_id="other", image=np.zeros((100, 100, 3), np.uint8),
                      captured_at=at(0), sequence=0, is_stale=False)
        res = rig.w.analyse(other)
        assert res.watching is False and reader.calls == []


class TestAdultReadsDoNotCarryOver:
    def test_a_child_taking_an_adults_place_is_not_a_sure_adult(self):
        reader = FakeReader([0.05])              # adult reads at 0, 2.5, 5 s ...
        rig = rig_with(reader)
        rig.run(5.5, adults=1)
        assert rig.w._machines["r1"].last_adult_at is not None
        reader.values = [0.9]                    # ... then a child at 5.5 s, same spot
        rig.run(10, adults=1)
        last = rig.w._machines["r1"].last_adult_at
        # The cap's only lag: the next read is due at 7.5 s, so the last
        # refresh is the check before it, less than one cap after the swap.
        assert 0 <= (last - at(5.5)).total_seconds() < R.ADULT_READ_EVERY_SECONDS
        assert rig.status.sources.adults_by_model == 0

    def test_one_stray_adult_read_from_a_child_is_not_a_sure_adult(self):
        """An adult's older reads stay on the followed spot; a child who takes
        the spot gives high reads and then ONE low one. Still not an adult."""
        class Script(FakeReader):
            def __init__(self):
                super().__init__([0.05])
                self.queue = []

            def chances(self, crops):
                v = self.queue.pop(0) if self.queue else self.values[-1]
                return [v for _ in crops]
        reader = Script()
        rig = rig_with(reader)
        rig.run(10, adults=1)
        assert rig.w._machines["r1"].last_adult_at is not None
        reader.values = [0.9]
        reader.queue = [0.9, 0.9, 0.05]          # two child reads, one stray low
        while reader.queue:
            rig.run(0.5, adults=1)
        last = rig.w._machines["r1"].last_adult_at
        rig.run(0.5, adults=1)                   # right after the stray read
        assert rig.w._machines["r1"].last_adult_at == last
        assert rig.status.sources.adults_by_model == 0


class TestReadingCapEdges:
    """The reading cap's edges (review of 17 Dec 2026)."""

    class ByHeight(FakeReader):
        """Answers per body, from the crop's height: tall crops are adults.
        So a result given to the wrong body shows."""

        def __init__(self):
            super().__init__([0.05])
            self.heights = []

        def chances(self, crops):
            self.calls.append(len(crops))
            self.heights.append([c.shape[0] for c in crops])
            return [0.05 if c.shape[0] > 20 else 0.9 for c in crops]

    def test_a_body_that_arrives_mid_run_is_read_at_once_alone(self):
        reader = self.ByHeight()
        rig = rig_with(reader)
        rig.run(6, children=1)                   # the child: reads at 0, 2.5, 5 s
        assert reader.calls == [1, 1, 1]
        rig.run(0.5, children=1, adults=1)       # the adult walks in at 6 s
        assert reader.calls[-1] == 1             # read at once, the child waits
        assert reader.heights[-1][0] > 20        # ... and it was the adult's crop
        rig.run(1.5, children=1, adults=1)       # 7.5 s: the child alone is due
        assert reader.calls[-1] == 1 and reader.heights[-1][0] <= 20
        rig.run(5, children=1, adults=1)
        assert rig.status.sources.adults_by_model == 1   # the adult, not the child
        assert rig.status.state == "withTeacher"

    def test_due_but_unreadable_drops_the_old_adult_reads(self):
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        rig.run(5.5, adults=1)                   # sure: reads at 0, 2.5, 5 s
        assert rig.status.sources.adults_by_model == 1
        reader.values = [None]                   # too small from now on
        rig.run(2.5, adults=1)                   # the read due at 7.5 s
        assert rig.status.sources.adults_by_model == 0
        last = rig.w._machines["r1"].last_adult_at
        assert last < at(7.5)                    # not refreshed on old reads

    def test_a_reader_that_raises_is_throttled_and_counts_no_adult(self):
        class Boom(FakeReader):
            def chances(self, crops):
                self.calls.append(len(crops))
                raise RuntimeError("cuda hiccup")
        reader = Boom([0.05])
        rig = rig_with(reader)
        rig.run(5, adults=1)
        assert len(reader.calls) == 2            # 0 and 2.5 s, not every check
        assert rig.status.sources.adults_by_model == 0

    def test_reading_pauses_45_seconds_after_the_last_staff_face(self):
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, adults=1, wrap=40)
        rig.pipe.faces = []
        last_face = rig.w._machines["r1"].last_staff_at
        assert last_face is not None and reader.calls == []
        first_read = None
        for _ in range(110):                     # 55 s
            before = len(reader.calls)
            sent_at = rig.now
            rig.run(0.5, adults=1, wrap=40)
            if first_read is None and len(reader.calls) > before:
                first_read = sent_at
        gap = first_read - (last_face - at(0)).total_seconds()
        assert R.ADULT_PAUSE_FOR_FACE_SECONDS <= gap < R.ADULT_PAUSE_FOR_FACE_SECONDS + 0.5


class TestNoBodySizeRule:
    def test_a_small_far_away_body_still_counts_as_a_sure_adult(self):
        """Far people look shorter (owner, 16 Dec): presence must not depend
        on body size. The box is small but above the reader's 24 px floor."""
        from test_rooms_core import Frame, np
        seen = []

        class Keep(FakeReader):
            def chances(self, crops):
                seen.extend(c.shape for c in crops if c is not None)
                return super().chances(crops)

        rig = rig_with(Keep([0.05]))
        box = (0.45, 0.42, 0.08, 0.12)          # 32 x 48 px on a 400 px frame
        for k in range(12):
            rig.det.boxes = [box]
            rig.w.analyse(Frame(
                camera_id="cam", image=np.zeros((400, 400, 3), np.uint8),
                captured_at=at(k * 0.5), sequence=k, is_stale=False))
        assert seen and all(h >= 24 and w >= 24 for h, w, _ in seen)
        st = rig.status
        assert st.state == "withTeacher" and st.teacher_by == "model"
        assert st.sources.adults_by_model == 1


def test_the_alone_alert_is_still_immediate_and_ratio_unchanged():
    assert R.ALERT_AFTER_SECONDS["alone"] == 0.0
    assert R.ALERT_AFTER_SECONDS["ratio"] == 300.0


class TestTeacherInClassFixes:
    def test_the_model_is_given_the_box_exactly_as_it_is(self):
        """No pad: the model was measured on unpadded boxes, and a pad pulls in
        the body standing next to it."""
        from test_rooms_core import Frame, np, box_for

        got = []

        class Keep(FakeReader):
            def chances(self, crops):
                got.extend(crops)
                return super().chances(crops)

        rig = rig_with(Keep([0.05]))
        box = box_for(170, 0.5)
        rig.det.boxes = [box]
        image = np.arange(100 * 100 * 3, dtype=np.uint32).reshape(100, 100, 3)
        image = (image % 251).astype(np.uint8)
        rig.w.analyse(Frame(camera_id="cam", image=image, captured_at=at(0),
                            sequence=0, is_stale=False))
        rig.det.boxes = [box]
        rig.w.analyse(Frame(camera_id="cam", image=image, captured_at=at(1),
                            sequence=1, is_stale=False))
        assert got, "the reader was never asked"
        bx, by, bw, bh = box
        x0, y0 = max(0, int(bx * 100)), max(0, int(by * 100))
        x1, y1 = min(100, int((bx + bw) * 100)), min(100, int((by + bh) * 100))
        assert got[-1].shape == (y1 - y0, x1 - x0, 3)
        assert np.array_equal(got[-1], image[y0:y1, x0:x1])

    def test_a_check_that_has_stopped_never_keeps_claiming_an_adult(self):
        reader = FakeReader([0.05])
        rig = rig_with(reader)
        rig.run(10, adults=1)
        assert rig.status.state == "withTeacher"
        assert rig.status.teacher_by == "model"
        reader.ready, reader.reason = False, "stopped while reading"
        rig.run(2, adults=1)                     # well inside the 20 s hold
        st = rig.status
        assert st.state != "withTeacher" and st.teacher_by is None
        assert st.adult_check_off == "stopped while reading"

    def test_a_staff_face_still_gives_teacher_in_class_with_no_reader(self):
        rig = Rig()
        rig.pipe.faces, rig.gal.person = [100], STAFF
        rig.run(10, adults=1)
        st = rig.status
        assert st.state == "withTeacher" and st.teacher_by == "face"
        assert st.adult_check_off
        assert st.sources.adults_by_model is None

    def test_the_unconfirmed_alert_says_one_minute_not_five(self):
        from vg.alerts.catalogue import TEMPLATES
        en = TEMPLATES["room.unconfirmed"]["en"]
        ar = TEMPLATES["room.unconfirmed"]["ar"]
        assert "1 minute" in en and "5" not in en
        assert "\u062f\u0642\u064a\u0642\u0629" in ar
        assert "5" not in ar and "\u0663" not in ar
