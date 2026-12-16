"""Insights and reports: the fixed rules (spec 038 slice 5, S5-T002).

Pure. No store, no clock, no camera: numbers in, `Comment(key, params)` out.
`contracts/insights-api.md` is the single source of truth; section numbers in
the comments below point at it.

Three promises the whole file keeps:

- **A rule never writes a sentence.** It returns a key and numbers; the
  console's `format.ts` and `i18n/v2/insights.ts` word them in English and
  Arabic. The same function feeds an Insights card and a report, so the two
  cannot disagree.
- **A rule never states a cause.** "Alone 10:00 to 10:30" is a fact the figures
  carry; "because of the toilet trip" is a guess the box cannot make.
- **Thin data gives `None`**, never a line built on a zero that was really
  "not measured". `None` in means `None` out (the line is simply absent).

Percentages inside a `Comment` are 0..100 with at most one decimal (a sentence
number, not a figure). Times are site-local `"HH:MM"` strings the caller built.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Collection, Iterable, Mapping, Sequence

# ---------------------------------------------------------------------------
# targets and thresholds (fixed in VG, owner decision; sent with each figure)
# ---------------------------------------------------------------------------

TARGET_SUPERVISED = 0.98          # at least
TARGET_ALONE_DAY_MIN = 0          # at most (minutes)
TARGET_ALONE_WEEK_MIN = 5         # at most (minutes); a month has no alone target
TARGET_STAFF_ON_TIME = 0.90       # at least
TARGET_LATE_PICKUPS_DAY = 1       # at most
TARGET_LATE_PICKUPS_WEEK = 3      # at most; a month has no late target
TARGET_WRONG_ADULT = 0            # at most, any period
ROOM_GOOD = 0.99                  # room colour: >= good is green
ROOM_LOW = 0.975                  # >= low is light green, below is amber

MIN_MEASURED_SECONDS = 600        # a room-day counts from 10 minutes measured
MIN_COMPARE_DAYS = 3              # a "usual" needs this many recorded days
USUAL_DAYS = 5                    # today's "usual" = the last 5 recorded days

CANT_CONFIRM_STATUS_SECONDS = 900   # room status "unconfirmed" from 15 min
CANT_CONFIRM_LINE_MIN = 15          # supervision.cantConfirmMost, day.cantConfirmRoom
CANT_CONFIRM_ATTN_MIN = 30          # attn.cantConfirm, fu.checkCameraRoom
RATIO_BAD = 0.10                    # share of samples below the ratio
HEAT_PEAK_SHARE = 0.60              # one 30-minute slot holds this much of the alone time
HEAT_MIN_TOTAL_MIN = 5              # and the total alone is at least this
HEAT_SLOT_MINUTES = 30
RUSH_MIN_TOTAL = 5                  # pickups before a "busiest 10 minutes" line
RUSH_BUCKET_MINUTES = 10
ROOM_FULL = 0.995                   # well.roomsCovered: every recorded day this good
ROOM_FULL_MIN_DAYS = 3
STAFF_UP_MIN = 0.01                 # well.staffUp: on time rose by this
ATTENDANCE_WELL = 0.90              # well.attendance
SLOW_ANSWER_SECONDS = 120           # attn.slowAnswer
OUTAGE_ATTN_MIN = 30                # attn.cameraOutage
ALONE_ROOM_MIN_EPISODES = 2         # attn.aloneRoom total, fu.lookAtRoom per room
STAFF_LATE_MIN_DAYS = 2             # attn.staffLate
LIST_CAP_ATTENTION = 5
LIST_CAP_WELL = 5
FOLLOW_UP_CAP = {"daily": 7, "weekly": 6}
TIMES_CAP = 3                       # `times` params carry at most three

#: Band inside which a figure counts as "usual" (section 3, `Usual`).
USUAL_BAND = {"supervision": 0.005, "staffOnTime": 0.03, "latePickups": 0.0}
USUAL_BAND_ALONE_MIN = {"today": 1.0, "week": 2.0, "month": 2.0}
USUAL_BAND_PICKUPS_SHARE = 0.10

# measure -> which direction is good
_HIGHER_BETTER = {"supervision", "staffOnTime"}
_LOWER_BETTER = {"alone", "latePickups"}
MEASURE_KEYS = ("supervision", "alone", "staffOnTime", "latePickups", "pickups")


# ---------------------------------------------------------------------------
# small shapes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Comment:
    """`{key, params}`: what the console words. Never a sentence."""

    key: str
    params: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"key": self.key, "params": dict(self.params)}


@dataclass(frozen=True)
class UsualResult:
    """The chip against "usual" (wire `Usual`). `noEarlier` carries no numbers."""

    state: str                       # better worse usual higher lower noEarlier
    usual: float | None = None
    diff: float | None = None


@dataclass(frozen=True)
class RoomFig:
    """One room's figures over the period. `None` means not measured."""

    id: str
    name: str
    places: int = 0
    target_ratio: int = 0
    supervised: float | None = None            # 0..1
    alone_seconds: float | None = None
    alone_episodes: int | None = None
    cant_confirm_seconds: float | None = None
    below_ratio: float | None = None           # needs room_sample
    avg_children: float | None = None
    peak_children: int | None = None
    daily_supervised: tuple = ()               # one per day, None = no data
    episode_times: tuple = ()                  # "HH:MM" of alone episode starts


@dataclass(frozen=True)
class Slowest:
    seconds: int
    day: str
    place: str


@dataclass(frozen=True)
class StaffFig:
    name: str
    late: int = 0
    absent: int = 0                            # absent without an excuse


@dataclass(frozen=True)
class Outage:
    place: str
    start: str                                 # "HH:MM"
    minutes: int | None = None
    open: bool = False                         # still open at generatedAt


@dataclass(frozen=True)
class PermissionEnded:
    adult: str
    child: str


@dataclass(frozen=True)
class Figures:
    """Everything the summary, went-well, needs-attention and follow-up rules
    read. Any field may be `None` (no data): the rules then skip the line."""

    supervised: float | None = None            # overall, 0..1
    supervised_before: float | None = None
    rooms: tuple = ()                          # RoomFig
    alone_minutes: int | None = None
    alone_seconds: float | None = None         # unrounded: 20 s is 0 min but not "none"
    alone_episodes: int | None = None
    heat_slots: tuple = ()                     # "HH:MM"
    heat_minutes: tuple = ()                   # alone minutes per slot (None = not measured)
    incidents_total: int | None = None
    incidents_answered: int | None = None
    incidents_open: int | None = None
    avg_response_seconds: int | None = None
    slowest: Slowest | None = None
    staff_on_time: float | None = None
    staff_on_time_before: float | None = None
    staff: tuple = ()                          # StaffFig
    pickups_total: int | None = None           # rows (week) / children home (day)
    home: int | None = None
    wrong_adult: int | None = None
    late_pickups: int | None = None            # None = unobservable
    pickups_unchecked: int | None = None       # notSure / notAuthorised rows nobody checked
    permission_ended: tuple = ()               # PermissionEnded
    attendance: float | None = None
    came: int | None = None
    expected: int | None = None                # enrolled (day) / expected child-days (week)
    outages: tuple = ()                        # Outage
    targets_met: int | None = None
    targets_of: int | None = None
    targets_met_before: int | None = None


@dataclass(frozen=True)
class FollowUp:
    """A suggestion. The Owner and By columns are blank lines the console draws."""

    action: Comment
    why: Comment | None = None


# ---------------------------------------------------------------------------
# number helpers
# ---------------------------------------------------------------------------

def pct(fraction: float | None) -> float | None:
    """A fraction as a sentence number: 0..100, one decimal, half up."""
    if fraction is None:
        return None
    value = (Decimal(repr(float(fraction))) * 100).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(min(max(value, Decimal(0)), Decimal(100)))


def round_minutes(seconds: float | None) -> int | None:
    """Whole minutes from seconds, half up. Sum the seconds first, round once."""
    if seconds is None:
        return None
    return int((Decimal(repr(float(seconds))) / 60).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP))


def one_decimal(value: float | None) -> float | None:
    if value is None:
        return None
    return float(Decimal(repr(float(value))).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP))


def signed_points(diff: float | None) -> float | None:
    """A fraction difference as signed percentage points, one decimal."""
    if diff is None:
        return None
    return float((Decimal(repr(float(diff))) * 100).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP))


def enough(recorded_days: int | None, minimum: int = MIN_COMPARE_DAYS) -> bool:
    """Whether a comparison window recorded enough days to say anything."""
    return recorded_days is not None and recorded_days >= minimum


def _times(values: Iterable[str]) -> str:
    return ",".join(list(values)[:TIMES_CAP])


def _clock_add(hhmm: str, minutes: int) -> str:
    h, m = hhmm.split(":")
    total = int(h) * 60 + int(m) + minutes
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"


# ---------------------------------------------------------------------------
# targets, the chip against "usual", room colour and status
# ---------------------------------------------------------------------------

def target_for(measure: str, period: str) -> tuple[str, float] | None:
    """`(op, value)` for a measure in a period, or None when that period has no
    target (a month has no alone / late target). `period` is today|week|month."""
    if measure == "supervision":
        return ("atLeast", TARGET_SUPERVISED)
    if measure == "staffOnTime":
        return ("atLeast", TARGET_STAFF_ON_TIME)
    if measure == "wrongAdult":
        return ("atMost", TARGET_WRONG_ADULT)
    if period == "month":
        return None
    day = period == "today"
    if measure == "alone":
        return ("atMost", TARGET_ALONE_DAY_MIN if day else TARGET_ALONE_WEEK_MIN)
    if measure == "latePickups":
        return ("atMost",
                TARGET_LATE_PICKUPS_DAY if day else TARGET_LATE_PICKUPS_WEEK)
    return None


def target_met(op: str, value: float | None, target: float) -> bool | None:
    """None when there is no value: unknown is neither met nor missed."""
    if value is None:
        return None
    # Fractions are compared after rounding away float noise (0.98 vs 0.9800000001).
    value = round(float(value), 9)
    return value >= target if op == "atLeast" else value <= target


def quality_chip(measure: str, value: float | None, usual: float | None,
                 recorded_days: int | None,
                 period: str = "today") -> UsualResult:
    """The better / worse / usual chip.

    `usual` is the earlier value in the figure's own unit (today: the mean of
    the last 5 recorded days' daily values; week and month: the whole earlier
    window). `recorded_days` is how many recorded days it rests on: under
    `MIN_COMPARE_DAYS` the answer is `noEarlier`, with no numbers.
    `pickups` is neutral: it says higher / lower, never better / worse.
    """
    if value is None or usual is None or not enough(recorded_days):
        return UsualResult("noEarlier")
    diff = round(float(value) - float(usual), 9)
    if measure == "pickups":
        band = USUAL_BAND_PICKUPS_SHARE * float(usual)
    elif measure == "alone":
        band = USUAL_BAND_ALONE_MIN.get(period, 2.0)
    else:
        band = USUAL_BAND[measure]
    if abs(diff) <= round(band, 9):
        return UsualResult("usual", float(usual), diff)
    if measure in _HIGHER_BETTER:
        state = "better" if diff > 0 else "worse"
    elif measure in _LOWER_BETTER:
        state = "better" if diff < 0 else "worse"
    else:
        state = "higher" if diff > 0 else "lower"
    return UsualResult(state, float(usual), diff)


def usual_mean(values: Iterable[float | None]) -> tuple[float | None, int]:
    """Mean of the values that exist, and how many there were."""
    have = [float(v) for v in values if v is not None]
    return (sum(have) / len(have) if have else None), len(have)


def room_tone(supervised: float | None) -> str | None:
    """The one room colour scale: good (green), light (light green), low (amber)."""
    if supervised is None:
        return None
    value = round(float(supervised), 9)
    if value >= ROOM_GOOD:
        return "good"
    return "light" if value >= ROOM_LOW else "low"


def room_status(measured_seconds: float | None, *, stopped: bool = False,
                whole_day_unwatched: bool = False, alone_episodes: int | None = None,
                cant_confirm_seconds: float | None = None,
                below_ratio: float | None = None,
                supervised: float | None = None) -> str:
    """Precedence: noData > notWatched > alone > unconfirmed > overRatio > good.

    "good" reads "Covered", so a room below `ROOM_GOOD` that had any time with
    no teacher confirmed is "unconfirmed" even under the 15-minute line: a room
    at 0 % supervised must never read "Covered".
    """
    if measured_seconds is None or measured_seconds < MIN_MEASURED_SECONDS:
        return "noData"
    if stopped or whole_day_unwatched:
        return "notWatched"
    if (alone_episodes or 0) > 0:
        return "alone"
    if (cant_confirm_seconds or 0) >= CANT_CONFIRM_STATUS_SECONDS:
        return "unconfirmed"
    if (supervised is not None and supervised < ROOM_GOOD
            and (cant_confirm_seconds or 0) > 0):
        return "unconfirmed"
    if below_ratio is not None and round(below_ratio, 9) >= RATIO_BAD:
        return "overRatio"
    return "good"


# ---------------------------------------------------------------------------
# periods: the nursery's working week (section 2)
# ---------------------------------------------------------------------------

def work_week_start(working_days: Collection[int]) -> int:
    """The weekday (Monday = 0) a working week starts on.

    The working day whose previous weekday is a rest day. Several gaps: the one
    after the longest run of rest days, ties to the lowest weekday. All days
    working, or none: Monday.
    """
    work = {d % 7 for d in working_days}
    if not work or len(work) == 7:
        return 0
    best: tuple[int, int] | None = None
    for d in sorted(work):
        if (d - 1) % 7 in work:
            continue
        run, back = 0, (d - 1) % 7
        while back not in work:
            run += 1
            back = (back - 1) % 7
        key = (-run, d)
        if best is None or key < best:
            best = key
    return best[1]


def no_working_days(working_days: Collection[int]) -> bool:
    """Every block says `restDay` when no weekday is a working day."""
    return not {d % 7 for d in working_days}


def week_start_on_or_before(day: date, working_days: Collection[int]) -> date:
    start = work_week_start(working_days)
    return day - timedelta(days=(day.weekday() - start) % 7)


def is_week_start(day: date, working_days: Collection[int]) -> bool:
    return day.weekday() == work_week_start(working_days)


def working_week(start: date) -> list[date]:
    """The 7 calendar dates `start .. start + 6`."""
    return [start + timedelta(days=i) for i in range(7)]


def nursery_days(first: date, last: date,
                 working_days: Collection[int]) -> list[date]:
    """Dates in `first .. last` whose weekday is a working day."""
    work = {d % 7 for d in working_days}
    out, day = [], first
    while day <= last:
        if day.weekday() in work:
            out.append(day)
        day += timedelta(days=1)
    return out


def period_range(period: str, anchor: date,
                 working_days: Collection[int]) -> tuple[date, date]:
    """Insights `from .. to`: today, this working week so far, this month so far."""
    if period == "today":
        return anchor, anchor
    if period == "week":
        return week_start_on_or_before(anchor, working_days), anchor
    if period == "month":
        return anchor.replace(day=1), anchor
    raise ValueError(f"period is today, week or month, not {period!r}")


def previous_month_range(anchor: date) -> tuple[date, date]:
    """The month comparison window: the previous calendar month, days
    `1 .. min(n, its length)` where `n` is the anchor's day number."""
    last_of_prev = anchor.replace(day=1) - timedelta(days=1)
    first = last_of_prev.replace(day=1)
    return first, first + timedelta(days=min(anchor.day, last_of_prev.day) - 1)


def previous_week_start(start: date) -> date:
    return start - timedelta(days=7)


def earlier_recorded_days(anchor: date, recorded: Iterable[date],
                          count: int = USUAL_DAYS) -> list[date]:
    """Today's comparison window: the last `count` recorded nursery days before
    the anchor, oldest first."""
    before = sorted({d for d in recorded if d < anchor})
    return before[-count:]


def default_weekly_start(today: date, working_days: Collection[int]) -> date:
    """The last full working week: the one before the week holding `today`."""
    return previous_week_start(week_start_on_or_before(today, working_days))


def week_last_working_day(start: date, working_days: Collection[int]) -> date:
    days = nursery_days(start, start + timedelta(days=6), working_days)
    return days[-1] if days else start + timedelta(days=6)


# ---------------------------------------------------------------------------
# report reference
# ---------------------------------------------------------------------------

def initials(nursery_name: str | None) -> str:
    """First letter of each of the first two words, upper-cased; one word: one
    letter; nothing: `VG`."""
    words = (nursery_name or "").split()
    if not words:
        return "VG"
    return "".join(w[0] for w in words[:2]).upper()


def report_ref(kind: str, nursery_name: str | None, day: date,
               working_days: Collection[int] = ()) -> str:
    """`XX-D-YYYY-MM-DD` for a day, `XX-W-YYYY-Wnn` for a working week starting
    on `day` (`nn` = ISO week of the week's last working day)."""
    mark = initials(nursery_name)
    if kind == "daily":
        return f"{mark}-D-{day.isoformat()}"
    if kind == "weekly":
        last = week_last_working_day(day, working_days)
        iso = last.isocalendar()
        return f"{mark}-W-{iso[0]}-W{iso[1]:02d}"
    raise ValueError(f"a report is daily or weekly, not {kind!r}")


# ---------------------------------------------------------------------------
# heat map slots
# ---------------------------------------------------------------------------

def slot_labels(open_minute: int, close_minute: int) -> list[str]:
    """30-minute slot starts "HH:MM" from the earliest opening to the latest
    closing (minutes since midnight), snapped outward to :00 / :30."""
    first = (open_minute // HEAT_SLOT_MINUTES) * HEAT_SLOT_MINUTES
    last = -(-close_minute // HEAT_SLOT_MINUTES) * HEAT_SLOT_MINUTES
    return [f"{m // 60:02d}:{m % 60:02d}"
            for m in range(first, max(last, first + HEAT_SLOT_MINUTES),
                           HEAT_SLOT_MINUTES)]


def slot_seconds(intervals: Iterable[tuple[datetime, datetime]],
                 day_start: datetime, slots: Sequence[str]) -> list[float]:
    """Seconds of overlap of each `(start, end)` interval with each 30-minute
    slot of the day that begins at the (local) midnight `day_start`."""
    spans = []
    for label in slots:
        h, m = label.split(":")
        begin = day_start + timedelta(hours=int(h), minutes=int(m))
        spans.append((begin, begin + timedelta(minutes=HEAT_SLOT_MINUTES)))
    out = [0.0] * len(spans)
    for start, end in intervals:
        for i, (a, b) in enumerate(spans):
            lo, hi = max(start, a), min(end, b)
            if hi > lo:
                out[i] += (hi - lo).total_seconds()
    return out


def slot_minutes(intervals: Iterable[tuple[datetime, datetime]],
                 day_start: datetime, slots: Sequence[str]) -> list[float]:
    """`slot_seconds` in minutes (not rounded: sum seconds, round once)."""
    return [s / 60 for s in slot_seconds(intervals, day_start, slots)]


# ---------------------------------------------------------------------------
# the comment rules (section 5): each returns a Comment or None
# ---------------------------------------------------------------------------

def _sec(value) -> float:
    return float(value) if value is not None else 0.0


def supervision_comment(rooms: Sequence[RoomFig],
                        overall: float | None) -> Comment | None:
    measured = [r for r in rooms if r.supervised is not None]
    if not measured:
        return None
    lowest = min(measured, key=lambda r: (r.supervised, r.name))
    if round(lowest.supervised, 9) >= ROOM_GOOD:
        if overall is None:
            return None
        return Comment("supervision.allCovered", {"pct": pct(overall)})
    cant, alone = _sec(lowest.cant_confirm_seconds), _sec(lowest.alone_seconds)
    if cant >= CANT_CONFIRM_STATUS_SECONDS and cant >= alone:
        return Comment("supervision.cantConfirmMost", {
            "room": lowest.name, "min": round_minutes(cant),
            "pct": pct(lowest.supervised)})
    return Comment("supervision.lowest", {
        "room": lowest.name, "pct": pct(lowest.supervised),
        "min": round_minutes(alone + cant)})


def densest_slot(slots: Sequence[str], minutes: Sequence[float | None]
                 ) -> tuple[str, float, float] | None:
    """`(slot, minutes, share)` of the slot holding most alone time (earliest
    on a tie), or None when there is no alone time."""
    cells = [(m or 0) for m in minutes]
    total = sum(cells)
    if total <= 0 or not slots:
        return None
    best = max(range(len(cells)), key=lambda i: (cells[i], -i))
    return slots[best], cells[best], cells[best] / total


def peak_window(slots: Sequence[str], minutes: Sequence[float | None],
                total_alone_minutes: int | None) -> Comment | None:
    """The `heat.peakWindow` rule, shared by `attn.aloneWindow`."""
    if total_alone_minutes is None or total_alone_minutes < HEAT_MIN_TOTAL_MIN:
        return None
    found = densest_slot(slots, minutes)
    if found is None:
        return None
    slot, mins, share = found
    if round(share, 9) < HEAT_PEAK_SHARE:
        return None
    return Comment("heat.peakWindow", {
        "from": slot, "to": _clock_add(slot, HEAT_SLOT_MINUTES),
        "sharePct": pct(share), "min": round_minutes(mins * 60),
        "totalMin": total_alone_minutes})


def heat_comment(period: str, rooms: Sequence[RoomFig],
                 slots: Sequence[str], minutes: Sequence[float | None],
                 total_alone_minutes: int | None,
                 alone_seconds: float | None = None,
                 alone_episodes: int | None = None) -> Comment | None:
    """One line for the heat map. Order: none alone, episodes today (period
    `today` only), the peak window, no pattern. "None alone" is said only when
    there was no alone time at all, not when it rounds to 0 minutes."""
    if total_alone_minutes is None:
        return None
    if (total_alone_minutes == 0 and not (alone_seconds or 0)
            and not (alone_episodes or 0)):
        return Comment("heat.noneAlone", {})
    if period == "today":
        with_eps = [r for r in rooms if (r.alone_episodes or 0) >= 1]
        if with_eps:
            top = min(with_eps, key=lambda r: (-(r.alone_episodes), r.name))
            return Comment("heat.episodesToday", {
                "room": top.name, "n": top.alone_episodes,
                "times": _times(top.episode_times)})
    window = peak_window(slots, minutes, total_alone_minutes)
    if window is not None:
        return window
    if total_alone_minutes >= HEAT_MIN_TOTAL_MIN:
        return Comment("heat.noPattern", {"totalMin": total_alone_minutes})
    return None


def ratio_comment(rooms: Sequence[RoomFig]) -> Comment | None:
    have = [r for r in rooms if r.below_ratio is not None]
    if not have:
        return None
    worst = min(have, key=lambda r: (-r.below_ratio, r.name))
    if round(worst.below_ratio, 9) >= RATIO_BAD:
        return Comment("ratio.worst", {
            "room": worst.name, "pct": pct(worst.below_ratio),
            "target": worst.target_ratio})
    return Comment("ratio.fine", {})


def occupancy_comment(rooms: Sequence[RoomFig]) -> Comment | None:
    have = [r for r in rooms if r.avg_children is not None and r.places > 0]
    if not have:
        return None
    fullest = min(have, key=lambda r: (-(r.avg_children / r.places), r.name))
    peaks = [r for r in rooms if r.peak_children is not None]
    if not peaks:
        return None
    top = min(peaks, key=lambda r: (-r.peak_children, r.name))
    return Comment("occupancy.fullest", {
        "room": fullest.name, "avg": one_decimal(fullest.avg_children),
        "places": fullest.places, "peakRoom": top.name,
        "peak": top.peak_children})


def alerts_comment(total: int | None, open_n: int | None,
                   by_kind: Mapping[str, int] | None,
                   live: bool = True) -> Comment | None:
    if total is None:
        return None
    if total == 0:
        return Comment("alerts.none", {}) if live else None
    counts = {k: v for k, v in (by_kind or {}).items() if v > 0}
    if not counts or open_n is None:
        return None
    kind = min(counts, key=lambda k: (-counts[k], k))
    return Comment("alerts.summary", {
        "total": total, "open": open_n, "kind": kind, "n": counts[kind]})


def response_comment(answered: int | None, avg_seconds: int | None,
                     slowest_seconds: int | None, total: int | None,
                     open_n: int | None) -> Comment | None:
    if answered is not None and answered >= 1:
        if avg_seconds is None or slowest_seconds is None:
            return None
        return Comment("response.summary", {
            "avgSec": avg_seconds, "slowestSec": slowest_seconds,
            "answered": answered})
    if answered == 0 and total is not None and total >= 1 and open_n is not None:
        return Comment("response.noneAnswered", {"open": open_n})
    return None


def staff_comment(on_time_by_day: Mapping[str, float | None],
                  overall: float | None,
                  late_total: int | None) -> Comment | None:
    recorded = {d: v for d, v in on_time_by_day.items() if v is not None}
    if not recorded or late_total is None:
        return None
    weakest = min(recorded, key=lambda d: (recorded[d], d))
    if round(recorded[weakest], 9) < 1.0:
        return Comment("staff.weakest", {
            "day": weakest, "pct": pct(recorded[weakest]), "late": late_total})
    if overall is not None and round(overall, 9) == 1.0:
        return Comment("staff.allOnTime", {"pct": 100.0})
    return None


def rush_comment(bucket_starts: Sequence[str],
                 counts: Sequence[int | None],
                 recorded_days: int | None) -> Comment | None:
    if not recorded_days or recorded_days < 1:
        return None
    cells = [(c or 0) for c in counts]
    if sum(cells) < RUSH_MIN_TOTAL or not bucket_starts:
        return None
    best = max(range(len(cells)), key=lambda i: (cells[i], -i))
    start = bucket_starts[best]
    return Comment("rush.busiest", {
        "from": start, "to": _clock_add(start, RUSH_BUCKET_MINUTES),
        "n": cells[best], "perDay": one_decimal(cells[best] / recorded_days)})


# -- measure sub lines ------------------------------------------------------

def alone_sub(episodes_by_room: Mapping[str, int | None],
              times: Sequence[str] | None = None) -> Comment | None:
    """`m.alone.sub`. `room` only when every episode is in one room; `times`
    only for a single day. Needs the rooms to have been measured."""
    if not episodes_by_room or any(v is None for v in episodes_by_room.values()):
        return None
    n = sum(episodes_by_room.values())
    params: dict = {"n": n}
    having = [r for r, v in episodes_by_room.items() if v > 0]
    if n > 0 and len(having) == 1:
        params["room"] = having[0]
    if n > 0 and times:
        params["times"] = _times(times)
    return Comment("m.alone.sub", params)


def staff_sub(on_time: int | None, expected: int | None,
              late_names: Sequence[str] = (),
              late_minutes: int | None = None) -> Comment | None:
    if on_time is None or expected is None:
        return None
    params: dict = {"onTime": on_time, "expected": expected}
    if len(late_names) == 1:
        params["lateName"] = late_names[0]
        if late_minutes is not None:
            params["lateMin"] = late_minutes
    return Comment("m.staff.sub", params)


def pickups_sub(wrong: int | None, late: int | None,
                late_at: Sequence[str] = ()) -> Comment | None:
    if wrong is None:
        return None
    params: dict = {"wrong": wrong}
    if late is not None:
        params["late"] = late
        if late == 1 and len(late_at) == 1:
            params["lateAt"] = late_at[0]
    return Comment("m.pickups.sub", params)


# ---------------------------------------------------------------------------
# lists: needs attention, went well, follow-ups
# ---------------------------------------------------------------------------

def _top_room(rooms: Sequence[RoomFig], field_name: str) -> RoomFig | None:
    have = [r for r in rooms if getattr(r, field_name) is not None]
    if not have:
        return None
    return min(have, key=lambda r: (-getattr(r, field_name), r.name))


def _alone_total_episodes(rooms: Sequence[RoomFig]) -> int | None:
    have = [r.alone_episodes for r in rooms if r.alone_episodes is not None]
    return sum(have) if have else None


def _permission_groups(f: Figures) -> list[tuple[str, str, int]]:
    seen: dict[tuple[str, str], int] = {}
    for p in f.permission_ended:
        seen[(p.adult, p.child)] = seen.get((p.adult, p.child), 0) + 1
    return [(a, c, n) for (a, c), n in seen.items()]


def _staff_ranked(f: Figures, field_name: str, floor: int) -> list[StaffFig]:
    return sorted((s for s in f.staff if getattr(s, field_name) >= floor),
                  key=lambda s: (-getattr(s, field_name), s.name))[:2]


def needs_attention(f: Figures, daily: bool = False,
                    cap: int | None = LIST_CAP_ATTENTION) -> list[Comment]:
    """The lines a Manager should look at, most severe first, at most 5. A line
    needs its figure to exist. `daily` uses the day targets (0 min alone, 1
    late pickup) instead of the week's."""
    alone_target = TARGET_ALONE_DAY_MIN if daily else TARGET_ALONE_WEEK_MIN
    late_target = TARGET_LATE_PICKUPS_DAY if daily else TARGET_LATE_PICKUPS_WEEK
    out: list[Comment] = []

    if f.wrong_adult is not None and f.wrong_adult >= 1:                     # 1
        out.append(Comment("attn.wrongAdult", {"n": f.wrong_adult}))

    total_eps = (f.alone_episodes if f.alone_episodes is not None
                 else _alone_total_episodes(f.rooms))                         # 2
    if f.alone_minutes is not None and f.alone_minutes > alone_target:
        out.append(Comment("attn.aloneTotal", {
            "min": f.alone_minutes, "n": total_eps or 0}))
    window = peak_window(f.heat_slots, f.heat_minutes, f.alone_minutes)
    if window is not None:
        p = window.params
        out.append(Comment("attn.aloneWindow", dict(p)))
    top_alone = _top_room(f.rooms, "alone_episodes")
    if (top_alone is not None and total_eps is not None
            and total_eps >= ALONE_ROOM_MIN_EPISODES):
        out.append(Comment("attn.aloneRoom", {
            "room": top_alone.name, "n": top_alone.alone_episodes,
            "total": total_eps}))
    if f.slowest is not None and f.slowest.seconds >= SLOW_ANSWER_SECONDS:
        out.append(Comment("attn.slowAnswer", {
            "day": f.slowest.day, "sec": f.slowest.seconds,
            "place": f.slowest.place}))

    top_cant = _top_room(f.rooms, "cant_confirm_seconds")                    # 3
    if top_cant is not None and (
            round_minutes(top_cant.cant_confirm_seconds) >= CANT_CONFIRM_ATTN_MIN):
        out.append(Comment("attn.cantConfirm", {
            "room": top_cant.name,
            "min": round_minutes(top_cant.cant_confirm_seconds)}))

    top_ratio = _top_room(f.rooms, "below_ratio")                            # 4
    if top_ratio is not None and round(top_ratio.below_ratio, 9) >= RATIO_BAD:
        out.append(Comment("attn.ratio", {
            "room": top_ratio.name, "pct": pct(top_ratio.below_ratio),
            "target": top_ratio.target_ratio}))

    for s in _staff_ranked(f, "late", STAFF_LATE_MIN_DAYS):                  # 5
        out.append(Comment("attn.staffLate", {"name": s.name, "n": s.late}))
    for s in _staff_ranked(f, "absent", 1):
        out.append(Comment("attn.staffAbsent", {"name": s.name, "n": s.absent}))

    if f.late_pickups is not None and f.late_pickups > late_target:          # 6
        out.append(Comment("attn.latePickups", {
            "n": f.late_pickups, "target": late_target}))
    for adult, child, n in _permission_groups(f):
        out.append(Comment("attn.permissionEnded", {
            "adult": adult, "child": child, "n": n}))

    for o in f.outages:                                                      # 7
        if o.minutes is not None and o.minutes >= OUTAGE_ATTN_MIN:
            out.append(Comment("attn.cameraOutage", {
                "place": o.place, "from": o.start, "min": o.minutes}))
    return out if cap is None else out[:cap]


def went_well(f: Figures) -> list[Comment]:
    """What went well, at most 5, in a fixed order. A line needs its figure."""
    out: list[Comment] = []
    if f.supervised is not None and round(f.supervised, 9) >= TARGET_SUPERVISED:
        out.append(Comment("well.supervisionMet", {"pct": pct(f.supervised)}))
    covered = []
    for r in f.rooms:
        days = [v for v in r.daily_supervised if v is not None]
        if (len(days) >= ROOM_FULL_MIN_DAYS
                and all(round(v, 9) >= ROOM_FULL for v in days)):
            covered.append(r.name)
    if covered:
        out.append(Comment("well.roomsCovered", {
            "rooms": ", ".join(covered), "n": len(covered)}))
    if (f.alone_minutes is not None and f.alone_minutes == 0
            and not (f.alone_seconds or 0) and not (total_or_none(f) or 0)):
        out.append(Comment("well.noAlone", {}))
    if (f.incidents_total is not None and f.incidents_total >= 1
            and f.incidents_open == 0 and f.avg_response_seconds is not None):
        out.append(Comment("well.allAnswered", {
            "n": f.incidents_total, "avgSec": f.avg_response_seconds}))
    if (f.pickups_total is not None and f.pickups_total >= 1
            and f.wrong_adult == 0 and not (f.pickups_unchecked or 0)):
        out.append(Comment("well.noWrongAdult", {"n": f.pickups_total}))
    if (f.staff_on_time is not None and f.staff_on_time_before is not None
            and round(f.staff_on_time - f.staff_on_time_before, 9)
            >= STAFF_UP_MIN):
        out.append(Comment("well.staffUp", {
            "pct": pct(f.staff_on_time), "beforePct": pct(f.staff_on_time_before)}))
    if (f.attendance is not None and f.came is not None
            and f.expected is not None
            and round(f.attendance, 9) >= ATTENDANCE_WELL):
        out.append(Comment("well.attendance", {
            "pct": pct(f.attendance), "came": f.came, "expected": f.expected}))
    return out[:LIST_CAP_WELL]


def follow_ups(f: Figures, kind: str = "daily") -> list[FollowUp]:
    """Suggested actions only: no owner, no date, never a cause. Severity order:
    pickups to check, rooms to look at, cameras to check, absent staff,
    permissions, cameras to fix, open alerts. Capped at 7 (daily) / 6 (weekly)."""
    daily = kind == "daily"
    out: list[FollowUp] = []
    attn = {(c.key, tuple(sorted(c.params.items()))): c
            for c in needs_attention(f, daily=daily)}

    def why(key: str, params: dict) -> Comment | None:
        return attn.get((key, tuple(sorted(params.items()))))

    if f.pickups_unchecked is not None and f.pickups_unchecked >= 1:
        out.append(FollowUp(Comment("fu.checkPickups", {"n": f.pickups_unchecked}),
                            why("attn.wrongAdult", {"n": f.wrong_adult})
                            if f.wrong_adult else None))
    total_eps = (f.alone_episodes if f.alone_episodes is not None
                 else _alone_total_episodes(f.rooms))
    for r in sorted(f.rooms, key=lambda r: (-(r.alone_episodes or 0), r.name)):
        if (r.alone_episodes or 0) >= ALONE_ROOM_MIN_EPISODES:
            reason = (Comment("day.aloneRoom", {
                "room": r.name, "n": r.alone_episodes,
                "min": round_minutes(r.alone_seconds) or 0})
                if daily and r.alone_seconds is not None else
                Comment("attn.aloneRoom", {
                    "room": r.name, "n": r.alone_episodes,
                    "total": total_eps}) if not daily else None)
            out.append(FollowUp(Comment("fu.lookAtRoom", {
                "room": r.name, "n": r.alone_episodes}), reason))
    for r in sorted(f.rooms, key=lambda r: (-_sec(r.cant_confirm_seconds), r.name)):
        mins = round_minutes(r.cant_confirm_seconds)
        if mins is not None and mins >= CANT_CONFIRM_ATTN_MIN:
            key = "day.cantConfirmRoom" if daily else "attn.cantConfirm"
            out.append(FollowUp(Comment("fu.checkCameraRoom", {
                "room": r.name, "min": mins}),
                Comment(key, {"room": r.name, "min": mins})))
    for s in _staff_ranked(f, "absent", 1):
        out.append(FollowUp(Comment("fu.staffAbsence", {"name": s.name}),
                            None if daily else Comment(
                                "attn.staffAbsent", {"name": s.name, "n": s.absent})))
    for adult, child, n in _permission_groups(f):
        out.append(FollowUp(Comment("fu.reviewPermission",
                                    {"adult": adult, "child": child}),
                            Comment("attn.permissionEnded", {
                                "adult": adult, "child": child, "n": n})))
    for o in f.outages:
        if o.open:
            reason = (Comment("attn.cameraOutage", {
                "place": o.place, "from": o.start, "min": o.minutes})
                if o.minutes is not None and o.minutes >= OUTAGE_ATTN_MIN
                else None)
            out.append(FollowUp(Comment("fu.fixCamera", {
                "place": o.place, "from": o.start}), reason))
    if f.incidents_open is not None and f.incidents_open >= 1:
        out.append(FollowUp(Comment("fu.openAlerts", {"n": f.incidents_open}),
                            None))
    return out[:FOLLOW_UP_CAP["daily" if daily else "weekly"]]


# ---------------------------------------------------------------------------
# summary lines
# ---------------------------------------------------------------------------

def _supervision_params(f: Figures, usual: UsualResult | None) -> dict:
    params: dict = {"pct": pct(f.supervised)}
    if usual is not None and usual.state != "noEarlier":
        params["usualPct"] = pct(usual.usual)
        params["diffPts"] = signed_points(usual.diff)
    return params


def day_summary(f: Figures, usual: UsualResult | None = None) -> list[Comment]:
    """`DailyReport.summary`, in the contract's order; absent lines skipped."""
    out: list[Comment] = []
    lines = needs_attention(f, daily=True, cap=None)
    good = (f.supervised is not None
            and round(f.supervised, 9) >= TARGET_SUPERVISED
            and f.alone_episodes == 0 and f.incidents_open == 0
            and f.targets_of is not None and f.targets_met == f.targets_of)
    if good:
        out.append(Comment("day.good", {}))
    elif lines:
        out.append(Comment("day.attention", {"n": len(lines)}))
    if f.came is not None and f.expected is not None:
        out.append(Comment("day.attendance", {
            "came": f.came, "enrolled": f.expected}))
    if (f.home is not None and f.home >= 1 and f.wrong_adult == 0
            and f.pickups_unchecked == 0):
        out.append(Comment("day.allPickupsListed", {"home": f.home}))
    if f.supervised is not None:
        out.append(Comment("day.supervision", _supervision_params(f, usual)))
    top_cant = _top_room(f.rooms, "cant_confirm_seconds")
    if top_cant is not None and (
            round_minutes(top_cant.cant_confirm_seconds) >= CANT_CONFIRM_LINE_MIN):
        out.append(Comment("day.cantConfirmRoom", {
            "room": top_cant.name,
            "min": round_minutes(top_cant.cant_confirm_seconds)}))
    aloners = sorted((r for r in f.rooms if (r.alone_episodes or 0) >= 1),
                     key=lambda r: (-_sec(r.alone_seconds), r.name))[:2]
    for r in aloners:
        out.append(Comment("day.aloneRoom", {
            "room": r.name, "n": r.alone_episodes,
            "min": round_minutes(r.alone_seconds) or 0}))
    if f.incidents_total is not None and f.incidents_total >= 1:
        params: dict = {"total": f.incidents_total,
                        "answered": f.incidents_answered or 0,
                        "open": f.incidents_open or 0}
        if (f.incidents_answered or 0) >= 1 and f.avg_response_seconds is not None:
            params["avgSec"] = f.avg_response_seconds
        out.append(Comment("day.alerts", params))
    return out


def week_summary(f: Figures, usual: UsualResult | None = None,
                 before_supervised: float | None = None) -> list[Comment]:
    """`WeeklyReport.summary`: supervision, targets met, alone total, pickups,
    staff. `day.good` / `day.attention` do not exist for a week."""
    out: list[Comment] = []
    if f.supervised is not None:
        params = {"pct": pct(f.supervised)}
        if before_supervised is not None:
            params["beforePct"] = pct(before_supervised)
            params["diffPts"] = signed_points(
                round(f.supervised - before_supervised, 9))
        out.append(Comment("week.supervision", params))
    if f.targets_of is not None and f.targets_of >= 1 and f.targets_met is not None:
        params = {"met": f.targets_met, "of": f.targets_of}
        if f.targets_met_before is not None:
            params["beforeMet"] = f.targets_met_before
        out.append(Comment("week.targets", params))
    if f.alone_minutes is not None and total_or_none(f) is not None:
        out.append(Comment("week.aloneTotal", {
            "min": f.alone_minutes, "n": total_or_none(f)}))
    if f.home is not None:
        params = {"home": f.home}
        if f.late_pickups is not None:
            params["late"] = f.late_pickups
        if f.wrong_adult is not None:
            params["wrong"] = f.wrong_adult
        out.append(Comment("week.pickups", params))
    if f.staff_on_time is not None:
        params = {"pct": pct(f.staff_on_time)}
        if f.staff_on_time_before is not None:
            params["beforePct"] = pct(f.staff_on_time_before)
        out.append(Comment("week.staff", params))
    return out


def total_or_none(f: Figures) -> int | None:
    """Alone episodes for the period, from the figure or the rooms."""
    return (f.alone_episodes if f.alone_episodes is not None
            else _alone_total_episodes(f.rooms))
