"""Insights rules, no database (spec 038 slice 5, S5-T002).

Every comment rule: when it speaks, what it carries, and that thin data gives
`None` (the line is simply absent). Thresholds are tested exactly on the line.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from vg.api import insights_rules as R
from vg.api.insights_rules import (
    Comment, Figures, Outage, PermissionEnded, RoomFig, Slowest, StaffFig,
    UsualResult)

SAT_TO_THU = {5, 6, 0, 1, 2, 3}


def room(name="KG1", **kw):
    base = dict(id=name.lower(), name=name, places=12, target_ratio=6,
                supervised=1.0, alone_seconds=0, alone_episodes=0,
                cant_confirm_seconds=0)
    base.update(kw)
    return RoomFig(**base)


# -- numbers ------------------------------------------------------------------

class TestNumbers:
    def test_pct_rounds_half_up_to_one_decimal(self):
        assert R.pct(0.985) == 98.5
        assert R.pct(0.98251) == 98.3
        assert R.pct(0.9825) == 98.3
        assert R.pct(1.0) == 100.0 and R.pct(0) == 0.0
        assert R.pct(None) is None

    def test_pct_is_clamped(self):
        assert R.pct(1.2) == 100.0 and R.pct(-0.1) == 0.0

    def test_minutes_are_rounded_once_half_up(self):
        assert R.round_minutes(29) == 0 and R.round_minutes(30) == 1
        assert R.round_minutes(89) == 1 and R.round_minutes(90) == 2
        assert R.round_minutes(None) is None
        assert R.round_minutes(0) == 0

    def test_signed_points(self):
        assert R.signed_points(-0.012) == -1.2
        assert R.signed_points(0.0505) == 5.1
        assert R.signed_points(None) is None

    def test_enough_needs_three_days(self):
        assert not R.enough(2) and R.enough(3) and not R.enough(None)


# -- targets and the chip against usual ---------------------------------------

class TestTargets:
    def test_the_fixed_numbers(self):
        assert R.TARGET_SUPERVISED == 0.98 and R.TARGET_STAFF_ON_TIME == 0.90
        assert (R.TARGET_ALONE_DAY_MIN, R.TARGET_ALONE_WEEK_MIN) == (0, 5)
        assert (R.TARGET_LATE_PICKUPS_DAY, R.TARGET_LATE_PICKUPS_WEEK) == (1, 3)
        assert R.TARGET_WRONG_ADULT == 0
        assert (R.ROOM_GOOD, R.ROOM_LOW) == (0.99, 0.975)
        assert (R.MIN_MEASURED_SECONDS, R.MIN_COMPARE_DAYS) == (600, 3)

    def test_target_for_each_period(self):
        assert R.target_for("supervision", "month") == ("atLeast", 0.98)
        assert R.target_for("alone", "today") == ("atMost", 0)
        assert R.target_for("alone", "week") == ("atMost", 5)
        assert R.target_for("alone", "month") is None
        assert R.target_for("latePickups", "today") == ("atMost", 1)
        assert R.target_for("latePickups", "week") == ("atMost", 3)
        assert R.target_for("latePickups", "month") is None
        assert R.target_for("wrongAdult", "month") == ("atMost", 0)
        assert R.target_for("pickups", "today") is None

    def test_met_is_exact_on_the_line_and_none_without_a_value(self):
        assert R.target_met("atLeast", 0.98, 0.98) is True
        assert R.target_met("atLeast", 0.9799, 0.98) is False
        assert R.target_met("atLeast", 0.98 - 1e-12, 0.98) is True   # float noise
        assert R.target_met("atMost", 5, 5) is True
        assert R.target_met("atMost", 6, 5) is False
        assert R.target_met("atMost", None, 5) is None

    def test_room_colour_scale(self):
        assert R.room_tone(0.99) == "good" and R.room_tone(0.9899) == "light"
        assert R.room_tone(0.975) == "light" and R.room_tone(0.9749) == "low"
        assert R.room_tone(None) is None

    def test_room_status_precedence(self):
        s = R.room_status
        assert s(None) == "noData" and s(599) == "noData"
        assert s(600) == "good"
        assert s(5000, stopped=True, alone_episodes=3) == "notWatched"
        assert s(5000, whole_day_unwatched=True) == "notWatched"
        assert s(5000, alone_episodes=1, cant_confirm_seconds=5000) == "alone"
        assert s(5000, cant_confirm_seconds=899) == "good"
        assert s(5000, cant_confirm_seconds=900, below_ratio=0.5) == "unconfirmed"
        assert s(5000, below_ratio=0.0999) == "good"
        assert s(5000, below_ratio=0.10) == "overRatio"
        assert s(100, stopped=True) == "noData"

    def test_a_room_with_no_teacher_confirmed_never_reads_covered(self):
        # By-eye bug, 16 Dec: 0 % supervised, 899 s can't-confirm -> "Covered".
        s = R.room_status
        assert s(5000, cant_confirm_seconds=899, supervised=0.0) == "unconfirmed"
        assert s(90000, cant_confirm_seconds=60, supervised=0.995) == "good"
        assert s(5000, cant_confirm_seconds=0, supervised=0.5) == "good"


class TestChip:
    def chip(self, measure, value, usual, days=5, period="today"):
        return R.quality_chip(measure, value, usual, days, period)

    def test_fewer_than_three_recorded_days_is_no_earlier(self):
        r = self.chip("supervision", 0.99, 0.95, days=2)
        assert r == UsualResult("noEarlier") and r.diff is None and r.usual is None
        assert self.chip("supervision", 0.99, 0.95, days=3).state == "better"

    def test_no_value_or_no_usual_is_no_earlier(self):
        assert self.chip("supervision", None, 0.95).state == "noEarlier"
        assert self.chip("supervision", 0.95, None).state == "noEarlier"

    def test_supervision_band_is_half_a_point(self):
        assert self.chip("supervision", 0.985, 0.98).state == "usual"
        assert self.chip("supervision", 0.9851, 0.98).state == "better"
        assert self.chip("supervision", 0.975, 0.98).state == "usual"
        assert self.chip("supervision", 0.97, 0.98).state == "worse"

    def test_alone_lower_is_better_with_a_period_band(self):
        assert self.chip("alone", 3, 4).state == "usual"            # 1 min today
        assert self.chip("alone", 2, 4).state == "better"
        assert self.chip("alone", 6, 4).state == "worse"
        assert self.chip("alone", 6, 4, period="week").state == "usual"   # 2 min
        assert self.chip("alone", 7, 4, period="month").state == "worse"

    def test_staff_on_time_band_is_three_points(self):
        assert self.chip("staffOnTime", 0.93, 0.90).state == "usual"
        assert self.chip("staffOnTime", 0.94, 0.90).state == "better"
        assert self.chip("staffOnTime", 0.80, 0.90).state == "worse"

    def test_late_pickups_have_no_band(self):
        assert self.chip("latePickups", 2, 2).state == "usual"
        assert self.chip("latePickups", 3, 2).state == "worse"
        assert self.chip("latePickups", 1, 2).state == "better"

    def test_pickups_are_neutral_with_a_ten_percent_band(self):
        assert self.chip("pickups", 22, 20).state == "usual"
        assert self.chip("pickups", 23, 20).state == "higher"
        assert self.chip("pickups", 17, 20).state == "lower"

    def test_a_chip_carries_the_earlier_value_and_the_difference(self):
        r = self.chip("supervision", 0.99, 0.96)
        assert r.usual == 0.96 and r.diff == pytest.approx(0.03)

    def test_usual_mean_skips_missing_days(self):
        assert R.usual_mean([0.9, None, 1.0]) == (pytest.approx(0.95), 2)
        assert R.usual_mean([None]) == (None, 0)


# -- periods ------------------------------------------------------------------

class TestWorkWeek:
    def test_default_saturday_to_thursday_starts_on_saturday(self):
        assert R.work_week_start(SAT_TO_THU) == 5

    def test_sunday_to_thursday_starts_on_sunday(self):
        assert R.work_week_start({6, 0, 1, 2, 3}) == 6

    def test_monday_to_friday(self):
        assert R.work_week_start({0, 1, 2, 3, 4}) == 0

    def test_all_or_none_is_monday(self):
        assert R.work_week_start(set(range(7))) == 0
        assert R.work_week_start(set()) == 0
        assert R.no_working_days(set()) and not R.no_working_days({1})

    def test_several_gaps_take_the_one_after_the_longest_rest(self):
        # {0, 1, 5}: 0 follows one rest day (Sun); 5 follows three (Wed-Fri)
        assert R.work_week_start({0, 1, 5}) == 5

    def test_a_tie_goes_to_the_lowest_weekday(self):
        # {6, 0} and {3}: both start after two rest days
        assert R.work_week_start({0, 3, 6}) == 3

    def test_week_start_on_or_before(self):
        sun = date(2026, 12, 13)                      # a Sunday
        assert R.week_start_on_or_before(sun, SAT_TO_THU) == date(2026, 12, 12)
        sat = date(2026, 12, 12)
        assert R.week_start_on_or_before(sat, SAT_TO_THU) == sat
        fri = date(2026, 12, 18)
        assert R.week_start_on_or_before(fri, SAT_TO_THU) == date(2026, 12, 12)

    def test_is_week_start(self):
        assert R.is_week_start(date(2026, 12, 12), SAT_TO_THU)
        assert not R.is_week_start(date(2026, 12, 13), SAT_TO_THU)

    def test_a_working_week_is_seven_dates_with_its_nursery_days(self):
        start = date(2026, 12, 12)
        week = R.working_week(start)
        assert week[0] == start and week[-1] == date(2026, 12, 18) and len(week) == 7
        days = R.nursery_days(start, week[-1], SAT_TO_THU)
        assert [d.weekday() for d in days] == [5, 6, 0, 1, 2, 3]
        assert date(2026, 12, 18) not in days          # Friday rests

    def test_nursery_days_are_never_hard_coded_to_five(self):
        days = R.nursery_days(date(2026, 12, 7), date(2026, 12, 13), {0, 1})
        assert len(days) == 2

    def test_period_ranges(self):
        anchor = date(2026, 12, 15)                    # a Tuesday
        assert R.period_range("today", anchor, SAT_TO_THU) == (anchor, anchor)
        assert R.period_range("week", anchor, SAT_TO_THU) == (
            date(2026, 12, 12), anchor)
        assert R.period_range("month", anchor, SAT_TO_THU) == (
            date(2026, 12, 1), anchor)
        with pytest.raises(ValueError):
            R.period_range("year", anchor, SAT_TO_THU)

    def test_the_week_range_on_its_first_day_is_one_day(self):
        sat = date(2026, 12, 12)
        assert R.period_range("week", sat, SAT_TO_THU) == (sat, sat)

    def test_previous_month_clips_to_its_length(self):
        assert R.previous_month_range(date(2026, 3, 30)) == (
            date(2026, 2, 1), date(2026, 2, 28))
        assert R.previous_month_range(date(2026, 12, 15)) == (
            date(2026, 11, 1), date(2026, 11, 15))
        assert R.previous_month_range(date(2026, 1, 5)) == (
            date(2025, 12, 1), date(2025, 12, 5))

    def test_the_last_five_recorded_days_before_the_anchor(self):
        anchor = date(2026, 12, 15)
        rec = [anchor - timedelta(days=i) for i in range(0, 10)]
        got = R.earlier_recorded_days(anchor, rec)
        assert got == [anchor - timedelta(days=i) for i in range(5, 0, -1)]
        assert R.earlier_recorded_days(anchor, [anchor]) == []

    def test_the_default_weekly_report_is_the_last_full_week(self):
        tue = date(2026, 12, 15)
        assert R.default_weekly_start(tue, SAT_TO_THU) == date(2026, 12, 5)
        assert R.previous_week_start(date(2026, 12, 12)) == date(2026, 12, 5)


class TestRef:
    def test_initials(self):
        assert R.initials("Little Stars Nursery") == "LS"
        assert R.initials("Sunshine") == "S"
        assert R.initials("  ") == "VG" and R.initials(None) == "VG"
        assert R.initials("little stars") == "LS"

    def test_daily_ref(self):
        assert R.report_ref("daily", "Little Stars", date(2026, 12, 13)) \
            == "LS-D-2026-12-13"

    def test_weekly_ref_uses_the_iso_week_of_the_last_working_day(self):
        # week Sat 5 Dec .. Fri 11 Dec; last working day Thu 10 Dec = ISO week 50
        assert R.report_ref("weekly", "Little Stars", date(2026, 12, 5),
                            SAT_TO_THU) == "LS-W-2026-W50"

    def test_weekly_ref_with_no_working_day_uses_the_seventh(self):
        assert R.report_ref("weekly", "X", date(2026, 12, 7), set()) \
            == "X-W-2026-W50"

    def test_the_year_follows_the_iso_week(self):
        # week Sat 26 Dec 2026 .. Fri 1 Jan 2027; last working day Thu 31 Dec
        assert R.report_ref("weekly", "A B", date(2026, 12, 26), SAT_TO_THU) \
            == "AB-W-2026-W53"

    def test_a_bad_kind_is_refused(self):
        with pytest.raises(ValueError):
            R.report_ref("monthly", "A", date(2026, 1, 1))


class TestSlots:
    def test_labels_snap_outward_to_half_hours(self):
        got = R.slot_labels(7 * 60 + 40, 15 * 60 + 10)
        assert got[0] == "07:30" and got[-1] == "15:00" and len(got) == 16
        assert R.slot_labels(8 * 60, 9 * 60) == ["08:00", "08:30"]

    def test_overlap_is_clipped_to_each_slot(self):
        mid = datetime(2026, 12, 15, tzinfo=timezone.utc)
        iv = [(mid + timedelta(hours=10, minutes=20),
               mid + timedelta(hours=10, minutes=45))]
        secs = R.slot_seconds(iv, mid, ["10:00", "10:30", "11:00"])
        assert secs == [600.0, 900.0, 0.0]
        assert R.slot_minutes(iv, mid, ["10:00", "10:30"]) == [10.0, 15.0]


# -- the comment rules --------------------------------------------------------

class TestSupervision:
    def test_the_lowest_room(self):
        rooms = [room("KG1", supervised=0.95, alone_seconds=300,
                      cant_confirm_seconds=120), room("KG2", supervised=0.995)]
        c = R.supervision_comment(rooms, 0.97)
        assert c == Comment("supervision.lowest",
                            {"room": "KG1", "pct": 95.0, "min": 7})

    def test_cant_confirm_when_it_is_at_least_15_min_and_the_larger(self):
        rooms = [room("KG1", supervised=0.9, alone_seconds=600,
                      cant_confirm_seconds=900)]
        c = R.supervision_comment(rooms, 0.9)
        assert c.key == "supervision.cantConfirmMost"
        assert c.params == {"room": "KG1", "min": 15, "pct": 90.0}

    def test_cant_confirm_under_15_min_is_just_lowest(self):
        rooms = [room("KG1", supervised=0.9, alone_seconds=0,
                      cant_confirm_seconds=899)]
        assert R.supervision_comment(rooms, 0.9).key == "supervision.lowest"

    def test_cant_confirm_smaller_than_alone_is_just_lowest(self):
        rooms = [room("KG1", supervised=0.9, alone_seconds=1200,
                      cant_confirm_seconds=900)]
        assert R.supervision_comment(rooms, 0.9).key == "supervision.lowest"

    def test_all_covered_at_exactly_99(self):
        c = R.supervision_comment([room("A", supervised=0.99)], 0.995)
        assert c == Comment("supervision.allCovered", {"pct": 99.5})
        c = R.supervision_comment([room("A", supervised=0.9899)], 0.995)
        assert c.key == "supervision.lowest"

    def test_thin_data_is_none(self):
        assert R.supervision_comment([], 0.9) is None
        assert R.supervision_comment([room("A", supervised=None)], None) is None
        assert R.supervision_comment([room("A", supervised=1.0)], None) is None

    def test_unmeasured_rooms_are_ignored_for_the_lowest(self):
        rooms = [room("A", supervised=None), room("B", supervised=0.97)]
        assert R.supervision_comment(rooms, 0.97).params["room"] == "B"


SLOTS = ["10:00", "10:30", "11:00", "11:30"]


class TestHeat:
    def test_none_alone_when_measured_and_zero(self):
        assert R.heat_comment("week", [], SLOTS, [0, 0, 0, 0], 0) == Comment(
            "heat.noneAlone", {})

    def test_unmeasured_total_is_none(self):
        assert R.heat_comment("week", [], SLOTS, [None] * 4, None) is None

    def test_episodes_today_names_the_busiest_room_with_three_times_at_most(self):
        rooms = [room("KG1", alone_episodes=1, episode_times=("09:00",)),
                 room("KG2", alone_episodes=4,
                      episode_times=("10:00", "10:20", "11:00", "11:30"))]
        c = R.heat_comment("today", rooms, SLOTS, [2, 0, 0, 0], 2)
        assert c == Comment("heat.episodesToday", {
            "room": "KG2", "n": 4, "times": "10:00,10:20,11:00"})

    def test_episodes_today_needs_the_today_period(self):
        rooms = [room("KG2", alone_episodes=4)]
        c = R.heat_comment("week", rooms, SLOTS, [10, 0, 0, 0], 10)
        assert c.key == "heat.peakWindow"

    def test_peak_window_is_60_percent_and_5_minutes(self):
        c = R.heat_comment("week", [], SLOTS, [0, 6, 4, 0], 10)
        assert c == Comment("heat.peakWindow", {
            "from": "10:30", "to": "11:00", "sharePct": 60.0, "min": 6,
            "totalMin": 10})

    def test_just_under_60_percent_is_no_pattern(self):
        c = R.heat_comment("week", [], SLOTS, [0, 59, 41, 0], 100)
        assert c == Comment("heat.noPattern", {"totalMin": 100})

    def test_under_5_minutes_total_says_nothing(self):
        assert R.heat_comment("week", [], SLOTS, [0, 4, 0, 0], 4) is None

    def test_exactly_5_minutes_can_speak(self):
        assert R.heat_comment("week", [], SLOTS, [0, 5, 0, 0], 5).key \
            == "heat.peakWindow"

    def test_an_even_split_is_no_pattern(self):
        assert R.peak_window(SLOTS, [6, 6, 0, 0], 12) is None

    def test_hatched_cells_count_as_nothing(self):
        c = R.peak_window(SLOTS, [None, 8, None, 2], 10)
        assert c.params["from"] == "10:30" and c.params["sharePct"] == 80.0

    def test_midnight_wraps_the_end_clock(self):
        assert R._clock_add("23:30", 30) == "00:00"


class TestRatioOccupancy:
    def test_worst_room_at_10_percent(self):
        rooms = [room("A", below_ratio=0.0999, target_ratio=6),
                 room("B", below_ratio=0.10, target_ratio=5)]
        assert R.ratio_comment(rooms) == Comment(
            "ratio.worst", {"room": "B", "pct": 10.0, "target": 5})

    def test_fine_when_every_room_under(self):
        rooms = [room("A", below_ratio=0.0), room("B", below_ratio=0.05)]
        assert R.ratio_comment(rooms) == Comment("ratio.fine", {})

    def test_no_samples_is_none(self):
        assert R.ratio_comment([room("A", below_ratio=None)]) is None
        assert R.ratio_comment([]) is None

    def test_fullest_room_by_average_over_places(self):
        rooms = [room("A", places=10, avg_children=6.04, peak_children=9),
                 room("B", places=8, avg_children=6.0, peak_children=7),
                 room("C", places=20, avg_children=12.0, peak_children=14)]
        c = R.occupancy_comment(rooms)
        assert c == Comment("occupancy.fullest", {
            "room": "B", "avg": 6.0, "places": 8, "peakRoom": "C", "peak": 14})

    def test_occupancy_without_samples_is_none(self):
        assert R.occupancy_comment([room("A", avg_children=None)]) is None
        assert R.occupancy_comment([]) is None


class TestAlertsAndResponse:
    def test_summary_names_the_most_common_kind(self):
        c = R.alerts_comment(5, 2, {"alone": 3, "danger": 2, "pickup": 0})
        assert c == Comment("alerts.summary", {
            "total": 5, "open": 2, "kind": "alone", "n": 3})

    def test_a_tie_goes_to_the_first_kind_by_name(self):
        c = R.alerts_comment(4, 0, {"danger": 2, "alone": 2})
        assert c.params["kind"] == "alone"

    def test_none_only_when_the_block_is_live(self):
        assert R.alerts_comment(0, 0, {}, live=True) == Comment("alerts.none", {})
        assert R.alerts_comment(0, 0, {}, live=False) is None
        assert R.alerts_comment(None, None, None) is None

    def test_response_summary_needs_one_answered(self):
        c = R.response_comment(3, 42, 90, 4, 1)
        assert c == Comment("response.summary", {
            "avgSec": 42, "slowestSec": 90, "answered": 3})
        assert R.response_comment(1, None, None, 1, 0) is None

    def test_none_answered_carries_the_open_count(self):
        assert R.response_comment(0, None, None, 2, 2) == Comment(
            "response.noneAnswered", {"open": 2})
        assert R.response_comment(0, None, None, 0, 0) is None
        assert R.response_comment(None, None, None, None, None) is None


class TestStaffAndRush:
    def test_weakest_day(self):
        c = R.staff_comment({"2026-12-12": 1.0, "2026-12-13": 0.8,
                             "2026-12-14": None, "2026-12-15": 0.9}, 0.9, 3)
        assert c == Comment("staff.weakest", {
            "day": "2026-12-13", "pct": 80.0, "late": 3})

    def test_all_on_time(self):
        c = R.staff_comment({"2026-12-12": 1.0, "2026-12-13": 1.0}, 1.0, 0)
        assert c == Comment("staff.allOnTime", {"pct": 100.0})

    def test_nothing_recorded_is_none(self):
        assert R.staff_comment({"2026-12-12": None}, None, 0) is None
        assert R.staff_comment({}, None, None) is None

    def test_busiest_ten_minutes(self):
        starts = ["15:00", "15:10", "15:20", "15:30"]
        c = R.rush_comment(starts, [1, 6, 2, 1], 2)
        assert c == Comment("rush.busiest", {
            "from": "15:10", "to": "15:20", "n": 6, "perDay": 3.0})

    def test_under_five_pickups_says_nothing(self):
        assert R.rush_comment(["15:00", "15:10"], [2, 2], 1) is None
        assert R.rush_comment(["15:00", "15:10"], [3, 2], 1) is not None

    def test_no_recorded_days_says_nothing(self):
        assert R.rush_comment(["15:00"], [9], 0) is None
        assert R.rush_comment(["15:00"], [9], None) is None

    def test_unmeasured_buckets_count_as_nothing(self):
        c = R.rush_comment(["15:00", "15:10"], [None, 5], 2)
        assert c.params["from"] == "15:10" and c.params["perDay"] == 2.5


class TestSubLines:
    def test_alone_sub_names_the_room_only_when_there_is_one(self):
        assert R.alone_sub({"KG1": 2, "KG2": 0}, ["10:00", "10:20"]) == Comment(
            "m.alone.sub", {"n": 2, "room": "KG1", "times": "10:00,10:20"})
        c = R.alone_sub({"KG1": 1, "KG2": 1})
        assert c == Comment("m.alone.sub", {"n": 2})

    def test_zero_episodes_has_no_room_or_times(self):
        assert R.alone_sub({"KG1": 0}, ["10:00"]) == Comment(
            "m.alone.sub", {"n": 0})

    def test_unmeasured_is_none(self):
        assert R.alone_sub({}) is None
        assert R.alone_sub({"KG1": None}) is None

    def test_staff_sub(self):
        assert R.staff_sub(8, 9, ["Nour"], 22) == Comment(
            "m.staff.sub", {"onTime": 8, "expected": 9,
                            "lateName": "Nour", "lateMin": 22})
        assert R.staff_sub(7, 9, ["Nour", "Sara"], 22).params == {
            "onTime": 7, "expected": 9}
        assert R.staff_sub(None, 9) is None

    def test_pickups_sub(self):
        assert R.pickups_sub(0, 1, ["16:42"]).params == {
            "wrong": 0, "late": 1, "lateAt": "16:42"}
        assert R.pickups_sub(0, 2, ["16:42", "16:50"]).params == {
            "wrong": 0, "late": 2}
        assert R.pickups_sub(1, None).params == {"wrong": 1}
        assert R.pickups_sub(None, 0) is None


# -- lists --------------------------------------------------------------------

class TestNeedsAttention:
    def test_empty_figures_say_nothing(self):
        assert R.needs_attention(Figures()) == []
        assert R.went_well(Figures()) == []

    def test_severity_order_and_the_cap(self):
        f = Figures(
            wrong_adult=1, alone_minutes=9, alone_episodes=3,
            rooms=(room("KG1", alone_episodes=3, cant_confirm_seconds=2400,
                        below_ratio=0.2),),
            slowest=Slowest(150, "2026-12-15", "KG1"),
            staff=(StaffFig("Nour", late=3, absent=1),),
            late_pickups=4,
            permission_ended=(PermissionEnded("Hala", "Adam"),),
            outages=(Outage("Garden", "09:12", 45),))
        keys = [c.key for c in R.needs_attention(f)]
        assert keys == ["attn.wrongAdult", "attn.aloneTotal", "attn.aloneRoom",
                        "attn.slowAnswer", "attn.cantConfirm"]       # capped at 5

    def test_the_middle_of_the_order(self):
        f = Figures(
            alone_minutes=9, alone_episodes=1, heat_slots=("10:00", "10:30"),
            heat_minutes=(8, 1),
            rooms=(room("KG1", below_ratio=0.2),),
            staff=(StaffFig("Nour", late=3, absent=1),),
            late_pickups=4,
            permission_ended=(PermissionEnded("Hala", "Adam"),),
            outages=(Outage("Garden", "09:12", 45),))
        got = R.needs_attention(f)
        assert [c.key for c in got] == [
            "attn.aloneTotal", "attn.aloneWindow", "attn.ratio",
            "attn.staffLate", "attn.staffAbsent"]

    def test_the_tail_of_the_order(self):
        f = Figures(late_pickups=4, permission_ended=(PermissionEnded("H", "A"),),
                    outages=(Outage("Garden", "09:12", 45),))
        assert [c.key for c in R.needs_attention(f)] == [
            "attn.latePickups", "attn.permissionEnded", "attn.cameraOutage"]

    def test_params(self):
        f = Figures(wrong_adult=2, alone_minutes=9, alone_episodes=4,
                    rooms=(room("KG1", alone_episodes=3),
                           room("KG2", alone_episodes=1)))
        by = {c.key: c.params for c in R.needs_attention(f)}
        assert by["attn.wrongAdult"] == {"n": 2}
        assert by["attn.aloneTotal"] == {"min": 9, "n": 4}
        assert by["attn.aloneRoom"] == {"room": "KG1", "n": 3, "total": 4}

    def test_alone_window_carries_the_heat_figures(self):
        f = Figures(alone_minutes=10, heat_slots=("10:00", "10:30"),
                    heat_minutes=(1, 9))
        c = [c for c in R.needs_attention(f) if c.key == "attn.aloneWindow"][0]
        assert c.params == {"from": "10:30", "to": "11:00", "sharePct": 90.0,
                            "min": 9, "totalMin": 10}

    def test_alone_total_is_over_the_week_target_not_at_it(self):
        assert R.needs_attention(Figures(alone_minutes=5)) == []
        assert R.needs_attention(Figures(alone_minutes=6))[0].key == "attn.aloneTotal"

    def test_daily_uses_the_day_targets(self):
        assert R.needs_attention(Figures(alone_minutes=1), daily=True)[0].key \
            == "attn.aloneTotal"
        assert R.needs_attention(Figures(late_pickups=1), daily=True) == []
        assert R.needs_attention(Figures(late_pickups=2), daily=True)[0].params \
            == {"n": 2, "target": 1}
        assert R.needs_attention(Figures(late_pickups=3)) == []
        assert R.needs_attention(Figures(late_pickups=4))[0].params \
            == {"n": 4, "target": 3}

    def test_alone_room_needs_two_episodes_in_all(self):
        f = Figures(rooms=(room("KG1", alone_episodes=1),))
        assert R.needs_attention(f) == []
        f = Figures(rooms=(room("KG1", alone_episodes=1),
                           room("KG2", alone_episodes=1)))
        assert R.needs_attention(f)[0].key == "attn.aloneRoom"

    def test_the_lines_sit_exactly_on_their_thresholds(self):
        assert R.needs_attention(Figures(slowest=Slowest(119, "d", "p"))) == []
        assert R.needs_attention(
            Figures(slowest=Slowest(120, "d", "p")))[0].key == "attn.slowAnswer"
        assert R.needs_attention(
            Figures(rooms=(room(cant_confirm_seconds=1769),))) == []   # 29.5 min
        assert R.needs_attention(
            Figures(rooms=(room(cant_confirm_seconds=1800),)))[0].key \
            == "attn.cantConfirm"
        assert R.needs_attention(Figures(rooms=(room(below_ratio=0.0999),))) == []
        assert R.needs_attention(
            Figures(outages=(Outage("G", "09:00", 29),))) == []
        assert R.needs_attention(
            Figures(outages=(Outage("G", "09:00", 30),)))[0].key \
            == "attn.cameraOutage"
        assert R.needs_attention(Figures(staff=(StaffFig("N", late=1),))) == []
        assert R.needs_attention(
            Figures(staff=(StaffFig("N", late=2),)))[0].key == "attn.staffLate"

    def test_staff_lines_are_at_most_two_each_worst_first(self):
        staff = tuple(StaffFig(n, late=l, absent=a) for n, l, a in [
            ("A", 2, 0), ("B", 5, 0), ("C", 3, 0), ("D", 0, 1), ("E", 0, 2),
            ("F", 0, 3)])
        got = R.needs_attention(Figures(staff=staff))
        assert [(c.key, c.params["name"]) for c in got] == [
            ("attn.staffLate", "B"), ("attn.staffLate", "C"),
            ("attn.staffAbsent", "F"), ("attn.staffAbsent", "E")]

    def test_permission_rows_group_by_pair(self):
        f = Figures(permission_ended=(PermissionEnded("H", "A"),
                                      PermissionEnded("H", "A"),
                                      PermissionEnded("M", "B")))
        got = R.needs_attention(f)
        assert [c.params["n"] for c in got] == [2, 1]

    def test_a_missing_figure_never_makes_a_line(self):
        f = Figures(wrong_adult=None, alone_minutes=None, late_pickups=None,
                    slowest=None)
        assert R.needs_attention(f) == []
        assert R.needs_attention(Figures(wrong_adult=0, alone_minutes=0)) == []

    def test_the_cap_is_five(self):
        outages = tuple(Outage(f"C{i}", "09:00", 60) for i in range(10))
        assert len(R.needs_attention(Figures(outages=outages))) == 5


class TestWentWell:
    def test_in_order_and_capped_at_five(self):
        f = Figures(
            supervised=0.985, alone_minutes=0,
            rooms=(room("KG1", daily_supervised=(1.0, 0.996, 0.999)),),
            incidents_total=3, incidents_open=0, avg_response_seconds=40,
            pickups_total=20, wrong_adult=0,
            staff_on_time=0.95, staff_on_time_before=0.90,
            attendance=0.92, came=23, expected=25)
        got = R.went_well(f)
        assert [c.key for c in got] == [
            "well.supervisionMet", "well.roomsCovered", "well.noAlone",
            "well.allAnswered", "well.noWrongAdult"]

    def test_the_last_two_when_the_rest_are_absent(self):
        f = Figures(staff_on_time=0.95, staff_on_time_before=0.90,
                    attendance=0.92, came=23, expected=25)
        got = R.went_well(f)
        assert [c.key for c in got] == ["well.staffUp", "well.attendance"]
        assert got[0].params == {"pct": 95.0, "beforePct": 90.0}
        assert got[1].params == {"pct": 92.0, "came": 23, "expected": 25}

    def test_supervision_on_the_line(self):
        assert R.went_well(Figures(supervised=0.98))[0].key == "well.supervisionMet"
        assert R.went_well(Figures(supervised=0.9799)) == []

    def test_rooms_covered_needs_three_recorded_days_all_995(self):
        r1 = room("A", daily_supervised=(1.0, None, 0.995, 1.0))
        r2 = room("B", daily_supervised=(1.0, 1.0))                  # two days
        r3 = room("C", daily_supervised=(1.0, 0.994, 1.0))
        got = R.went_well(Figures(rooms=(r1, r2, r3)))
        assert got == [Comment("well.roomsCovered", {"rooms": "A", "n": 1})]

    def test_no_alone_needs_a_measured_zero(self):
        assert R.went_well(Figures(alone_minutes=0))[0].key == "well.noAlone"
        assert R.went_well(Figures(alone_minutes=None)) == []
        assert R.went_well(Figures(alone_minutes=1)) == []

    def test_all_answered_needs_one_incident_none_open(self):
        base = dict(avg_response_seconds=40)
        assert R.went_well(Figures(incidents_total=0, incidents_open=0, **base)) == []
        assert R.went_well(Figures(incidents_total=2, incidents_open=1, **base)) == []
        assert R.went_well(Figures(incidents_total=2, incidents_open=None, **base)) == []
        assert R.went_well(Figures(incidents_total=2, incidents_open=0, **base)
                           )[0].params == {"n": 2, "avgSec": 40}

    def test_no_wrong_adult_needs_pickups(self):
        assert R.went_well(Figures(pickups_total=0, wrong_adult=0)) == []
        assert R.went_well(Figures(pickups_total=5, wrong_adult=1)) == []
        assert R.went_well(Figures(pickups_total=5, wrong_adult=None)) == []
        assert R.went_well(Figures(pickups_total=5, wrong_adult=0))[0].params \
            == {"n": 5}

    def test_staff_up_needs_a_point(self):
        def f(a, b):
            return Figures(staff_on_time=a, staff_on_time_before=b)
        assert R.went_well(f(0.91, 0.90))[0].key == "well.staffUp"
        assert R.went_well(f(0.909, 0.90)) == []
        assert R.went_well(f(0.95, None)) == []

    def test_attendance_on_the_line(self):
        def f(a):
            return Figures(attendance=a, came=9, expected=10)
        assert R.went_well(f(0.90))[0].key == "well.attendance"
        assert R.went_well(f(0.899)) == []


class TestFollowUps:
    def test_no_owner_no_date_no_cause(self):
        f = Figures(rooms=(room("KG1", alone_episodes=2, cant_confirm_seconds=2400),),
                    outages=(Outage("Garden", "09:12", 45, open=True),))
        got = R.follow_ups(f, "daily")
        assert got
        for fu in got:
            assert set(vars(fu)) == {"action", "why"}
            assert set(fu.action.params).isdisjoint({"owner", "by", "date", "cause"})

    def test_each_action_in_severity_order(self):
        f = Figures(
            wrong_adult=1, pickups_unchecked=2, incidents_open=1,
            rooms=(room("KG1", alone_episodes=2, alone_seconds=300,
                        cant_confirm_seconds=2400),),
            staff=(StaffFig("Nour", absent=1),),
            permission_ended=(PermissionEnded("Hala", "Adam"),),
            outages=(Outage("Garden", "09:12", 45, open=True),
                     Outage("Gate", "08:00", 90, open=False)))
        got = R.follow_ups(f, "daily")
        assert [fu.action.key for fu in got] == [
            "fu.checkPickups", "fu.lookAtRoom", "fu.checkCameraRoom",
            "fu.staffAbsence", "fu.reviewPermission", "fu.fixCamera",
            "fu.openAlerts"]
        assert len(R.follow_ups(f, "weekly")) == 6
        by = {fu.action.key: fu for fu in got}
        assert by["fu.checkPickups"].action.params == {"n": 2}
        assert by["fu.checkPickups"].why == Comment("attn.wrongAdult", {"n": 1})
        assert by["fu.lookAtRoom"].action.params == {"room": "KG1", "n": 2}
        assert by["fu.lookAtRoom"].why == Comment(
            "day.aloneRoom", {"room": "KG1", "n": 2, "min": 5})
        assert by["fu.checkCameraRoom"].action.params == {"room": "KG1", "min": 40}
        assert by["fu.staffAbsence"].action.params == {"name": "Nour"}
        assert by["fu.reviewPermission"].action.params == {
            "adult": "Hala", "child": "Adam"}
        assert by["fu.reviewPermission"].why.key == "attn.permissionEnded"
        assert by["fu.fixCamera"].action.params == {
            "place": "Garden", "from": "09:12"}
        assert by["fu.fixCamera"].why.key == "attn.cameraOutage"
        assert by["fu.openAlerts"].why is None

    def test_a_closed_outage_is_not_a_follow_up(self):
        f = Figures(outages=(Outage("Gate", "08:00", 90, open=False),))
        assert R.follow_ups(f) == []

    def test_open_alerts(self):
        got = R.follow_ups(Figures(incidents_open=3), "daily")
        assert got == [R.FollowUp(Comment("fu.openAlerts", {"n": 3}), None)]

    def test_why_repeats_the_matching_line_with_the_same_params(self):
        f = Figures(rooms=(room("KG1", cant_confirm_seconds=2400),))
        fu = R.follow_ups(f, "daily")[0]
        assert fu.why == Comment("day.cantConfirmRoom", {"room": "KG1", "min": 40})
        fu = R.follow_ups(f, "weekly")[0]
        assert fu.why == Comment("attn.cantConfirm", {"room": "KG1", "min": 40})

    def test_weekly_look_at_room_points_at_the_attention_line(self):
        f = Figures(rooms=(room("KG1", alone_episodes=2),))
        fu = R.follow_ups(f, "weekly")[0]
        assert fu.why == Comment("attn.aloneRoom",
                                 {"room": "KG1", "n": 2, "total": 2})

    def test_thresholds(self):
        assert R.follow_ups(Figures(rooms=(room(alone_episodes=1),))) == []
        assert R.follow_ups(Figures(rooms=(room(alone_episodes=2),)))[0].action.key \
            == "fu.lookAtRoom"
        assert R.follow_ups(Figures(rooms=(room(cant_confirm_seconds=1769),))) == []
        assert R.follow_ups(Figures(pickups_unchecked=0)) == []
        assert R.follow_ups(Figures(incidents_open=0)) == []

    def test_caps_daily_seven_weekly_six(self):
        rooms = tuple(room(f"R{i}", alone_episodes=2) for i in range(10))
        assert len(R.follow_ups(Figures(rooms=rooms), "daily")) == 7
        assert len(R.follow_ups(Figures(rooms=rooms), "weekly")) == 6

    def test_nothing_known_gives_nothing(self):
        assert R.follow_ups(Figures(), "daily") == []


class TestSummaries:
    def good(self, **kw):
        base = dict(supervised=0.99, alone_episodes=0, incidents_open=0,
                    targets_met=4, targets_of=4)
        base.update(kw)
        return Figures(**base)

    def test_a_good_day(self):
        got = R.day_summary(self.good())
        assert [c.key for c in got] == ["day.good", "day.supervision"]

    def test_the_order_of_a_full_day(self):
        f = self.good(
            came=20, expected=24, home=19, wrong_adult=0, pickups_unchecked=0,
            incidents_total=2, incidents_answered=2, incidents_open=0,
            avg_response_seconds=30,
            rooms=(room("KG1", cant_confirm_seconds=1200),))
        usual = UsualResult("better", 0.97, 0.02)
        got = R.day_summary(f, usual)
        assert [c.key for c in got] == [
            "day.good", "day.attendance", "day.allPickupsListed",
            "day.supervision", "day.cantConfirmRoom", "day.alerts"]
        assert got[1].params == {"came": 20, "enrolled": 24}
        assert got[2].params == {"home": 19}
        assert got[3].params == {"pct": 99.0, "usualPct": 97.0, "diffPts": 2.0}
        assert got[4].params == {"room": "KG1", "min": 20}
        assert got[5].params == {"total": 2, "answered": 2, "open": 0, "avgSec": 30}

    def test_attention_counts_the_lines_and_never_invents_one(self):
        f = self.good(alone_episodes=2, alone_minutes=4, wrong_adult=1,
                      rooms=(room("KG1", alone_episodes=2, alone_seconds=240),))
        got = R.day_summary(f)
        assert got[0] == Comment("day.attention", {
            "n": len(R.needs_attention(f, daily=True))})
        assert got[0].params["n"] >= 2
        f = self.good(targets_met=3)                     # a missed target, no line
        assert all(c.key != "day.attention" for c in R.day_summary(f))
        f = self.good(supervised=0.97)                   # nothing listed to look at
        assert all(c.key not in ("day.attention", "day.good")
                   for c in R.day_summary(f))

    def test_good_needs_every_part(self):
        for kw in ({"supervised": 0.9799}, {"alone_episodes": 1},
                   {"incidents_open": 1}, {"targets_met": 3},
                   {"alone_episodes": None}, {"incidents_open": None},
                   {"targets_of": None}):
            assert R.day_summary(self.good(**kw))[0].key != "day.good", kw

    def test_no_data_day_writes_neither_good_nor_attention(self):
        assert R.day_summary(Figures()) == []

    def test_usual_is_left_off_without_an_earlier_day(self):
        got = R.day_summary(self.good(), UsualResult("noEarlier"))
        assert got[1].params == {"pct": 99.0}

    def test_all_pickups_listed_needs_no_unchecked_rows(self):
        assert R.day_summary(Figures(home=5, wrong_adult=0, pickups_unchecked=1)) == []
        assert R.day_summary(Figures(home=0, wrong_adult=0, pickups_unchecked=0)) == []
        assert R.day_summary(Figures(home=5, wrong_adult=0,
                                     pickups_unchecked=None)) == []
        assert R.day_summary(Figures(home=5, wrong_adult=0, pickups_unchecked=0)
                             )[0].key == "day.allPickupsListed"

    def test_cant_confirm_room_from_fifteen_minutes(self):
        f = Figures(rooms=(room(cant_confirm_seconds=869),))     # 14.48 -> 14
        assert [c.key for c in R.day_summary(f)] == []
        f = Figures(rooms=(room(cant_confirm_seconds=870),))     # 14.5 -> 15
        assert [c.key for c in R.day_summary(f)] == ["day.cantConfirmRoom"]

    def test_alone_lines_are_two_rooms_most_minutes_first(self):
        rooms = (room("A", alone_episodes=1, alone_seconds=60),
                 room("B", alone_episodes=2, alone_seconds=600),
                 room("C", alone_episodes=1, alone_seconds=300))
        got = [c for c in R.day_summary(Figures(rooms=rooms))
               if c.key == "day.aloneRoom"]
        assert [(c.params["room"], c.params["min"]) for c in got] == [
            ("B", 10), ("C", 5)]

    def test_alerts_line_leaves_avg_off_when_none_answered(self):
        f = Figures(incidents_total=2, incidents_answered=0, incidents_open=2)
        c = [c for c in R.day_summary(f) if c.key == "day.alerts"][0]
        assert c.params == {"total": 2, "answered": 0, "open": 2}
        assert not [c for c in R.day_summary(Figures(incidents_total=0))
                    if c.key == "day.alerts"]

    def test_week_summary(self):
        f = Figures(supervised=0.985, targets_met=4, targets_of=5,
                    targets_met_before=3, alone_minutes=7, alone_episodes=3,
                    home=40, late_pickups=2, wrong_adult=0,
                    staff_on_time=0.93, staff_on_time_before=0.9)
        got = R.week_summary(f, UsualResult("better", 0.97, 0.015), 0.97)
        assert [c.key for c in got] == [
            "week.supervision", "week.targets", "week.aloneTotal",
            "week.pickups", "week.staff"]
        assert got[0].params == {"pct": 98.5, "diffPts": 1.5, "beforePct": 97.0}
        assert got[1].params == {"met": 4, "of": 5, "beforeMet": 3}
        assert got[2].params == {"min": 7, "n": 3}
        assert got[3].params == {"home": 40, "late": 2, "wrong": 0}
        assert got[4].params == {"pct": 93.0, "beforePct": 90.0}

    def test_week_summary_skips_what_it_cannot_say(self):
        assert R.week_summary(Figures()) == []
        f = Figures(targets_met=0, targets_of=0, alone_minutes=3,
                    home=10, late_pickups=None, wrong_adult=None)
        got = R.week_summary(f)
        assert [c.key for c in got] == ["week.pickups"]    # no targets, no episodes
        assert got[0].params == {"home": 10}

    def test_week_has_no_good_or_attention(self):
        keys = {c.key for c in R.week_summary(self.good())}
        assert not keys & {"day.good", "day.attention"}


def test_a_comment_is_keys_and_numbers_never_a_sentence():
    c = R.supervision_comment([room("KG1", supervised=0.9)], 0.9)
    assert c.to_dict() == {"key": "supervision.lowest",
                           "params": {"room": "KG1", "pct": 90.0, "min": 0}}
    assert " " not in c.key


class TestHonestClaims:
    def test_none_alone_needs_no_seconds_and_no_episodes(self):
        none = R.heat_comment("week", [], SLOTS, [0] * 4, 0,
                              alone_seconds=0, alone_episodes=0)
        assert none == Comment("heat.noneAlone", {})
        assert R.heat_comment("week", [], SLOTS, [0] * 4, 0,
                              alone_seconds=20, alone_episodes=1) is None

    def test_went_well_no_alone_not_from_a_rounded_zero(self):
        assert "well.noAlone" in [c.key for c in R.went_well(
            Figures(alone_minutes=0, alone_seconds=0, alone_episodes=0))]
        for kw in ({"alone_seconds": 20}, {"alone_episodes": 1}):
            keys = [c.key for c in R.went_well(Figures(alone_minutes=0, **kw))]
            assert "well.noAlone" not in keys, kw

    def test_no_wrong_adult_needs_every_pickup_checked(self):
        f = Figures(pickups_total=5, wrong_adult=0, pickups_unchecked=1)
        assert "well.noWrongAdult" not in [c.key for c in R.went_well(f)]
        f = Figures(pickups_total=5, wrong_adult=0, pickups_unchecked=0)
        assert "well.noWrongAdult" in [c.key for c in R.went_well(f)]

    def test_week_supervision_has_only_its_contract_params(self):
        f = Figures(supervised=0.95)
        got = R.week_summary(f, UsualResult("worse", 0.97, -0.02), None)
        assert got[0].params == {"pct": 95.0}
        got = R.week_summary(f, UsualResult("worse", 0.97, -0.02), 0.97)
        assert got[0].params == {"pct": 95.0, "beforePct": 97.0, "diffPts": -2.0}


class TestRound3Rules:
    def test_day_attention_counts_every_line_not_the_capped_list(self):
        outages = tuple(Outage(f"C{i}", "09:00", 60) for i in range(8))
        f = Figures(outages=outages, wrong_adult=1)
        got = [c for c in R.day_summary(f) if c.key == "day.attention"]
        assert got and got[0].params["n"] == 9
        assert len(R.needs_attention(f)) == 5          # the weekly list stays capped
        assert len(R.needs_attention(f, cap=None)) == 9
