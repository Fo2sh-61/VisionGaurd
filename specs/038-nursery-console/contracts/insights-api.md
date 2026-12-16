# Contract: Insights, the Daily and Weekly reports, and search (slice 5)

Single source of truth for the engine (`api/insights.py`, `api/insights_rules.py`) and the console
(`pages/Insights.tsx`, report reader, search). Where a note disagrees, this file wins; where this
file disagrees with the plan or an owner decision, fix this file.

Wire rules as always: `Wire` models, camelCase out, `extra="forbid"`, times are `Instant` built
with `_instant`, dates are site dates `YYYY-MM-DD`. Plain clock times inside a `Comment` param or a
`...At` string are site-local 24 h `"HH:MM"`, built by the engine's clock. **Every fraction on the
wire is 0..1 (`Fraction`, clamped before sending, or the response 500s). Every `*Pct` param inside a
`Comment` is 0..100 with at most one decimal** (a sentence number, not a figure). `null` means "no
data", never 0. The engine sends numbers, enums and keys; **no sentence crosses the API** (the
console's `format.ts` and `i18n/v2/insights.ts` build English and Arabic). Dict keys such as
`byKind` and the keys of a `Comment.params` are literal camelCase strings.

## 1. Rules that apply everywhere

1. **Read-only, derived on read.** No stored report, no new store for figures. One new write:
   `room_sample` (section 8). A report is rebuilt on every open; `generatedAt` is the "figures as of".
2. **Nothing is faked.** A figure with no source is not in this contract (section 11). A figure
   whose source is not running is a `Block` with `state: "unavailable"` and a `reason`. A figure
   without enough history is `noData`. A measured zero is `0`; an unmeasured one is `null`.
3. **Recorded day.** A day counts for a block when its source recorded enough: rooms = at least one
   room with `MIN_MEASURED_SECONDS = 600` measured seconds; staff = `sightings.has_day(date)`;
   children / pickups = at least one arrival (children) or pickup (pickups) row that day. A
   period figure uses recorded days only. A comparison ("usual", "before") needs
   `MIN_COMPARE_DAYS = 3` recorded days in the comparison window, else `Usual.state = "noEarlier"`.
4. **Nursery days** are the dates inside the period whose weekday is in Settings `working_days`
   (`hours_on(d).working_days`, Python weekday, Monday = 0), up to and including the anchor day.
   Never hard-code five.
5. **Degradation is payload.** Both endpoint families answer 200 with blocks in `unavailable` /
   `noData`. 503 (`SubsystemUnavailable`) only when no room store, no alert store and no sighting
   store exist at all.
6. **Children's names may appear** in report sections (owner decision), only in the Manager-only
   reports. Never in `Insights`, never in an audit line, never in the notice. Room cameras never
   name a child (unchanged).
7. **Manager only, by path** (section 10). A Teacher is 403 on every route here, with a typed address too.

## 2. Period rules

`workWeekStart(workingDays)`: the working weekday whose previous weekday (cyclic) is not a working
day. If several gaps exist, take the one that follows the longest run of rest days; ties go to the
lowest weekday number in Monday-first order. If every day is a working day: Monday. If none is:
Monday, and every block says `reason: "restDay"`. Default Saturday to Thursday gives Saturday.

A **working week** = the 7 calendar dates `start .. start+6` where `start` is a date with that
weekday. Its nursery days are the working days inside it.

| Where | Period | `from` .. `to` |
|---|---|---|
| Insights `today` | the anchor day | `anchor .. anchor` |
| Insights `week` | this working week so far | latest week start `<= anchor` .. `anchor` |
| Insights `month` | this calendar month so far | the 1st .. `anchor` |
| Daily report | one date | `date .. date` |
| Weekly report | one working week | `start .. start+6` (the current week is allowed: `final: false`, `to` stays `start+6`, days after the anchor are simply not recorded) |

`anchor` = site today unless `date=` is given (never in the future).

**Comparison window ("before")**: today -> the last 5 recorded nursery days before the anchor
(a daily figure's "usual" = the mean of their daily values); week -> the whole working week before;
month -> the previous calendar month, days `1 .. min(n, its length)` where `n` is the anchor's day
number. Daily report: same as `today`. Weekly report: the working week before (`start-7`).

**Trimmed and gated (round 1)**: a week not yet over (Insights `week`, or a Weekly report whose
week still has days to come) is compared with the SAME NUMBER of working days from the start of
the earlier week, never its whole. A comparison source (rooms, staff, pickups) with fewer than
`MIN_COMPARE_DAYS` recorded days in the window gives no "before" figure at all: `ReportMeasure.before`
= null, no `beforePct` / `beforeMet` params, no `well.staffUp`, `TargetsMet.before_*` = null, and
`compared_with` = null when no source passes.

The daily `alone` target (0 min) is met only when the alone SECONDS are 0 and there was no episode: a
value of `0` with `target.met = false` means a stretch under 30 s that rounds to 0 minutes.

**Default Weekly report** = the last full working week = the week before the one that contains
site today. **Ref** (header, `ref`): `XX-D-YYYY-MM-DD` and `XX-W-YYYY-Wnn`; `XX` = the first letter
of each of the first two words of the nursery name, upper-cased (one word: one letter; empty
name: `VG`); `nn` = ISO week number (two digits) of the week's last working day.

**`final`** is one gate used by the endpoints, the notice sender and the bell, so they cannot
disagree: `report_ready(kind, date_or_week_start, now_local, daily_time, weekly_time, working_days)`
in `alerts/events.py` (pure):
- daily: `true` when `date < today`, or `date == today` and today is a working day and
  `now_local.time() >= daily_time`; else `false`.
- weekly: `true` when `now_local >= (readyDay at weekly_time)`, `readyDay` = the first working day
  `>= start+7`; else `false`.
`final: false` is not an error: the console says "so far, as at HH:MM".

## 3. Shared types

```python
BlockState  = Literal["live", "unavailable", "noData"]
BlockReason = Literal[
    "roomsOff",            # no room store / the rooms feature is not running
    "noRooms",             # none set up
    "restDay",             # the period has no nursery day
    "notEnoughRecorded",   # no recorded day in the period (rooms: no 600 s measured)
    "samplesNotStarted",   # room_sample has no row yet; params {since: date|absent}
    "recognitionOff",      # staff register cannot be read
    "noArrivalDoor",       # no door of kind arrival
    "noPickupDoor",        # no door of kind pickup
    "noArrivalsRecorded",  # an arrival door is set but nothing was read that day
    "alertsOff",           # alert / incident source absent
    "zonesOff",            # danger scenes absent
    "unknownAdultOff",     # owner's adult-or-child model not installed (always)
    "pickupWindowEndsEarly",  # params {windowEnd: "HH:MM", closing: "HH:MM"}
    "timesheetCapped",     # staff history clamped to 31 days; params {days: int}
]
Params = dict[str, str | int | float]

class Block(Wire):
    state: BlockState
    reason: BlockReason | None = None
    reason_params: Params | None = None
    recorded_days: int | None = None       # how many of `days` this block had data for

class Measure(Wire):                        # a figure that may not exist
    value: float | None                     # None = no data; never 0 for unknown
    unit: Literal["fraction", "minutes", "count", "seconds"]
    n: int | None = None                    # "average of n" / the base the figure is over
    # minutes are whole numbers: seconds are summed first, rounded once (half up)

class Usual(Wire):
    state: Literal["better", "worse", "usual", "higher", "lower", "noEarlier"]
    usual: float | None = None              # the earlier value, same unit as the Measure
    diff: float | None = None               # value - usual, same unit; None when noEarlier
    # better/worse for directed measures; higher/lower only for the neutral one (pickups count).
    # "usual" = |diff| <= band: supervision 0.005, alone 1 min (today) / 2 min (week, month),
    # staff on time 0.03, late pickups 0, pickups count 10 % of usual.

class Target(Wire):
    op: Literal["atLeast", "atMost"]
    value: float                            # same unit as the Measure
    met: bool | None = None                 # None = no value, or no target for this period (month)

class Targets(Wire):                        # fixed in VG (owner); sent so no number is retyped
    supervised: float = 0.98                # atLeast
    alone_day_minutes: int = 0              # atMost
    alone_week_minutes: int = 5             # atMost (week; month has no alone / late target)
    staff_on_time: float = 0.90             # atLeast
    late_pickups_day: int = 1               # atMost
    late_pickups_week: int = 3              # atMost
    wrong_adult: int = 0                    # atMost, any period
    room_good: float = 0.99                 # room colour: >= good green, >= low light green,
    room_low: float = 0.975                 #   below low amber (one scale for Insights and reports)

class Comment(Wire):
    key: str                                # one of section 5; the console words it
    params: Params
```

## 4. Insights

```python
InsightsPeriod = Literal["today", "week", "month"]

class RoomInsight(Wire):                    # also used by both reports
    id: str; name: str
    places: int; target_ratio: int          # children per adult, from the room
    state: BlockState                       # "noData" = not measured in the period
    supervised: Fraction | None             # with / (with + alone + cantConfirm), summed
    measured_seconds: int | None
    alone_seconds: int | None               # None = not measured; 0 = measured and none
    alone_episodes: int | None
    cant_confirm_seconds: int | None
    below_ratio: Fraction | None            # low samples / samples (needs room_sample, else None)
    avg_children: float | None              # mean of (lo+hi)/2 over samples, "about"
    avg_lo: float | None; avg_hi: float | None
    peak_children: int | None               # max hi
    samples: int
    daily_supervised: list[Fraction | None] # one per entry of `days`; None = no data that day
    daily_alone_seconds: list[int | None]
    camera_stopped_at: str | None           # "HH:MM" first outage start in the period's last day (reports)
    status: Literal["good", "alone", "unconfirmed", "overRatio", "notWatched", "noData"]
    # status precedence: noData (measured_seconds None or < 600) > notWatched (camera_stopped_at set
    # or whole day unwatched) > alone (episodes > 0) > unconfirmed (cant_confirm >= 900 s) >
    # overRatio (below_ratio >= 0.10) > good.

class SupervisionBlock(Block):
    overall: Measure                        # fraction; sum(with) / sum(with+alone+cantConfirm)
                                            # over rooms and days, NOT the mean of room percentages
    vs_before: Usual
    measured_seconds: int | None
    rooms: list[RoomInsight]                # worst first, nulls last
    comment: Comment | None                 # supervision.*

class HeatRow(Wire):
    room_id: str; name: str
    minutes: list[int | None]               # alone minutes per slot summed over recorded days;
                                            # None = never measured in that slot (hatched, not 0)
class HeatBlock(Block):
    slots: list[str]                        # 30-minute slot starts "HH:MM", from the earliest
                                            # opening to the latest closing in the period,
                                            # snapped to :00 / :30
    rows: list[HeatRow]
    total_alone: Measure                    # minutes, from seconds (may differ from the sum of cells by rounding)
    episodes: int | None
    comment: Comment | None                 # heat.*

class RatioBlock(Block):                    # share of samples with the room below its target ratio
    # the per-room figure is SupervisionBlock.rooms[].below_ratio; this block carries state + comment
    comment: Comment | None                 # ratio.*

class OccupancyBlock(Block):
    scope: Literal["rooms"] = "rooms"       # children seen in rooms, not the whole building
    samples_since: str | None               # first sample date, for "history starts on"
    slots: list[str]                        # same slots as the heat map
    building: list[float | None]            # mean children per slot (section 8 rule); None = no sample
    peak: int | None; peak_at: str | None; peak_day: str | None
    comment: Comment | None                 # occupancy.*

class AlertDay(Wire):
    date: str
    by_kind: dict[IncidentKind, int]        # all nine kinds that have a source

class Response(Wire):
    average_seconds: int | None; answered: int
    slowest_seconds: int | None
    slowest_day: str | None; slowest_place: str | None; slowest_kind: IncidentKind | None
    total: int; open: int

class AlertsBlock(Block):
    by_day: list[AlertDay]                  # one per entry of `days`
    kinds_present: list[IncidentKind]       # legend: only kinds with a count > 0
    unavailable_kinds: list[IncidentKind]   # not running (unknownAdult always); never drawn as 0
    response: Response
    comment: Comment | None                 # alerts.*
    response_comment: Comment | None        # response.*

class LateStaff(Wire):
    person_id: str; name: str               # Manager-only page
    late: int; absent: int                  # days late; days absent without an excuse
class StaffBlock(Block):
    on_time: list[Measure]                  # fraction per entry of `days`; None = day not recorded
    overall: Measure; vs_before: Usual
    late_staff: list[LateStaff]             # late >= 1 or absent >= 1, worst first
    comment: Comment | None                 # staff.*
    # on time = onTime / (onTime + late + absent); excused and notRecorded are out. Staff means
    # every staff type, not only teachers.

class PickupsBlock(Block):
    bucket_starts: list[str]                # 10-minute buckets "HH:MM", pickup window (Settings),
                                            # else the last 3 h of opening
    counts: list[int | None]                # pickups per bucket summed over recorded days
    recorded_days: int | None
    total: Measure                          # count
    late: Measure                           # count after closing; None + late_reason when unobservable
    late_reason: BlockReason | None         # "pickupWindowEndsEarly" (params in reason_params)
    wrong_adult: Measure                    # rows with result notAuthorised
    window_end: str | None; closing: str
    comment: Comment | None                 # rush.*

class LiveRoom(Wire):
    room_id: str; name: str
    why: Literal["alone", "unconfirmed", "ratio"]
    since: Instant | None
class LiveStrip(Block):                     # always now, whatever the period; <= 3, worst first
    rooms: list[LiveRoom]                   # empty + state live = all rooms fine (strip hidden)

class Insights(Wire):
    period: InsightsPeriod
    from_date: str; to_date: str            # site dates; to_date = anchor
    generated_at: Instant
    hours_from: str; hours_to: str          # nursery hours "HH:MM" on the anchor day
    days: list[str]                         # nursery days in the period up to the anchor
    targets: Targets
    measures: list[ReportMeasure]           # the five (section 6), so Home and reports cannot disagree
    supervision: SupervisionBlock
    heat: HeatBlock
    ratio: RatioBlock
    occupancy: OccupancyBlock
    alerts: AlertsBlock
    staff: StaffBlock
    pickups: PickupsBlock
    live: LiveStrip
```

`late_staff` carries staff names and nothing else personal. No child name anywhere in `Insights`.

`GET /insights?period=today|week|month&date=` (Manager). `period` required (422 if missing or
unknown); `date` optional anchor, 422 if malformed or in the future. Ranges never exceed 31 days,
so the staff timesheet cap (31 days) is never hit; a month of 31 days is fine.

Console links out (all exist today): room row -> `/rooms?room=`; heat cell with minutes ->
Incidents with period/kind/room (the Incidents page must read `period`, `kind`, `room`, `sort`
from the URL); alert bar -> Incidents; response card -> Incidents `sort=slowest`; staff bar ->
`/attendance`; late pickups -> `/pickup?period=week`. A target that cannot take an input still opens.

## 5. Comments: every key, its params and the rule behind it

All rules are pure functions in `api/insights_rules.py`, return `Comment | None`, and return
`None` (the line is simply absent) when an input is `None` or too thin. Thresholds are named
constants. The same function feeds a card and a report, so they cannot disagree. No rule states
a cause. Params use these names: `room`, `name` (display strings); `n`, `min`, `sec` (ints);
`pct` (0..100); `at`, `from`, `to` (`"HH:MM"`); `day` (`YYYY-MM-DD`); `times` (comma-joined `"HH:MM"`,
at most 3); `kind` (an `IncidentKind`).

| Key | Params | Emitted when |
|---|---|---|
| `supervision.cantConfirmMost` | room, min, pct | lowest room (by `supervised`, below `room_good` 0.99) has `cant_confirm_seconds >= 900` and `>= alone_seconds` |
| `supervision.lowest` | room, pct, min | lowest room below 0.99 otherwise (`min` = its alone + cantConfirm minutes) |
| `supervision.allCovered` | pct | every measured room `>= 0.99` |
| `heat.episodesToday` | room, n, times | period `today`; the room with most alone episodes has `n >= 1` |
| `heat.peakWindow` | from, to, sharePct, min, totalMin | total alone `>= 5` min and the densest 30-minute slot holds `>= 60 %` of it (`HEAT_PEAK_SHARE`) |
| `heat.noPattern` | totalMin | total alone `>= 5` min and no slot reaches 60 % |
| `heat.noneAlone` | none | measured, total alone = 0 minutes AND 0 seconds AND no alone episode |
| `ratio.worst` | room, pct, target | highest `below_ratio >= 0.10` (`RATIO_BAD`); `target` = its `target_ratio` |
| `ratio.fine` | none | samples exist and every room `< 0.10` |
| `occupancy.fullest` | room, avg, places, peakRoom, peak | samples exist; fullest by `avg_children / places`; `peak` = the largest `peak_children` |
| `alerts.summary` | total, open, kind, n | `total >= 1`; `kind` / `n` = most common kind and its count |
| `alerts.none` | none | block live and `total = 0` |
| `response.summary` | avgSec, slowestSec, answered | `answered >= 1` |
| `response.noneAnswered` | open | incidents `>= 1`, none answered |
| `staff.weakest` | day, pct, late | some recorded day `< 1.0`; `late` = late arrivals in the period |
| `staff.allOnTime` | pct | overall `= 1.0` |
| `rush.busiest` | from, to, n, perDay | total pickups `>= 5`; the busiest 10-minute bucket; `perDay` = `n / recorded_days` (1 decimal) |

Daily **summary lines** (`DailyReport.summary`, in this order, absent ones skipped):

| Key | Params | Emitted when |
|---|---|---|
| `day.good` | none | supervision `>= 0.98`, no alone episode, no open incident, every measure with a value met its target |
| `day.attention` | n | otherwise, only when the day has `>= 1` `needsAttention` line; `n` = that number. With none, neither `day.good` nor `day.attention` is sent |
| `day.attendance` | came, enrolled | arrival block live |
| `day.allPickupsListed` | home | pickup block live, `home >= 1`, zero `notAuthorised`, zero unchecked `notSure` |
| `day.supervision` | pct, usualPct?, diffPts? | supervision value exists; the last two only when `Usual.state != noEarlier`; `diffPts` signed, 1 decimal |
| `day.cantConfirmRoom` | room, min | the room with the most cantConfirm minutes, `>= 15` |
| `day.aloneRoom` | room, n, min | one line per room with episodes, at most 2, most minutes first |
| `day.alerts` | total, answered, open, avgSec? | incidents `>= 1`; `avgSec` only if `answered >= 1`. `open > 0` means the console must NOT say "all answered" |

Weekly **summary lines** (`WeeklyReport.summary`): `week.supervision` {pct, beforePct?, diffPts?} (`diffPts` = pct minus beforePct; no `usualPct`),
`week.targets` {met, of, beforeMet?} (only when `of >= 1`), `week.aloneTotal` {min, n} (measured),
`week.pickups` {home, late, wrong}, `week.staff` {pct, beforePct?}. `day.good`/`day.attention` do
not exist for the week.

**Measure sub lines** (`ReportMeasure.sub`): `m.alone.sub` {n, room?, times?} (`room` only when
every episode is in one room; `times` only for a day), `m.staff.sub` {onTime, expected, lateName?,
lateMin?} (`lateName` only when exactly one person is late), `m.pickups.sub` {wrong, late,
lateAt?} (`lateAt` when exactly one late pickup).

**`wentWell`** (weekly; evaluated in this order, at most 5; a line needs its figure to exist):
`well.supervisionMet` {pct} (value `>= 0.98`) ; `well.roomsCovered` {rooms (comma-joined names), n}
(rooms with `>= 3` recorded days all `>= 0.995`, `ROOM_FULL`) ; `well.noAlone` {} (measured, alone
seconds = 0 and no alone episode; 20 s that round to 0 minutes do NOT qualify) ; `well.allAnswered` {n, avgSec} (incidents `>= 1`, none open) ;
`well.noWrongAdult` {n} (pickups `>= 1`, zero `notAuthorised`, and none left unchecked; `n` = pickups) ; `well.staffUp`
{pct, beforePct} (on time rose by `>= 0.01`) ; `well.attendance` {pct, came, expected} (attendance
`>= 0.90`).

**`needsAttention`** (weekly; at most 5; severity order, most severe first; one line per figure
that has a value): 1 `attn.wrongAdult` {n} (`notAuthorised >= 1`) ; 2 `attn.aloneTotal` {min, n}
(alone `>` the week target 5) then `attn.aloneWindow` {from, to, sharePct, min, totalMin}
(same rule as `heat.peakWindow`) then `attn.aloneRoom` {room, n, total} (room with most episodes,
total episodes `>= 2`) then `attn.slowAnswer` {day, sec, place} (slowest acknowledgement `>= 120` s) ;
3 `attn.cantConfirm` {room, min} (largest `>= 30` min) ; 4 `attn.ratio` {room, pct, target}
(`below_ratio >= 0.10`) ; 5 `attn.staffLate` {name, n} (late `>= 2`, at most 2 lines) and
`attn.staffAbsent` {name, n} (absent without excuse `>= 1`, at most 2 lines) ; 6
`attn.latePickups` {n, target} (late `>` week target 3) and `attn.permissionEnded` {adult, child,
n} (rows with `reason == "permissionEnded"`) ; 7 `attn.cameraOutage` {place, from, min} (an
outage `>= 30` min). The daily report has no such lists; its summary and follow-ups cover it.

**Follow-ups** (`followUps`, both reports; suggestions only; the Owner and By columns are blank
lines the console draws; at most 7 daily, 6 weekly; severity order as above; never a cause):
`FollowUp = {action: Comment, why: Comment | None}`. `action.key` is one of `fu.checkCameraRoom`
{room, min} (cantConfirm `>= 30` min in a room), `fu.lookAtRoom` {room, n} (`>= 2` alone episodes),
`fu.reviewPermission` {adult, child} (a pickup row with `reason == "permissionEnded"`),
`fu.fixCamera` {place, from} (an outage still open at `generatedAt`), `fu.checkPickups` {n}
(`notSure` / `notAuthorised` rows unchecked), `fu.openAlerts` {n} (incidents still open),
`fu.staffAbsence` {name} (absent without excuse). `why` repeats the matching `attn.*` / `day.*`
Comment (same params) or is `None`.

## 6. Reports

```python
class ReportMeasure(Wire):                  # the five measures, one definition everywhere
    key: Literal["supervision", "alone", "staffOnTime", "pickups", "unknownAdults"]
    state: BlockState; reason: BlockReason | None = None
    value: Measure                          # supervision fraction | alone minutes | staff fraction |
                                            # pickups count | unknownAdults: value None, unavailable
    usual: Usual                            # daily/today: vs last 5 recorded days; week/month: vs before
    target: Target | None                   # pickups: the LATE limit; its `met` also needs wrong == 0
    series: list[float | None]              # daily: the 5 earlier recorded nursery days then the day
                                            # (<= 6); weekly: one per nursery day of the week
    series_days: list[str]
    sub: Comment | None
    before: Measure | None = None           # weekly report only: the week before
```
`unknownAdults` is always `unavailable`, reason `unknownAdultOff`, no target drawn, never counted
as met or missed.

```python
class ReportBase(Wire):
    kind: Literal["daily", "weekly"]
    ref: str
    nursery_name: str; initials: str        # initials as in `ref`
    date_from: str; date_to: str            # daily: equal
    compared_with: tuple[str, str] | None   # weekly: the week before (from, to); None when no earlier week
    hours_from: str; hours_to: str
    final: bool                             # section 2; false = "so far, as at HH:MM"
    generated_at: Instant                   # "figures as of"
    sources: list[Literal["rooms", "staff", "arrival", "pickup"]]   # blocks that were live: the
                                            # footer says "built from ..." only for these
    days: list[str]                         # nursery days of the report
    targets: Targets
    measures: list[ReportMeasure]
    summary: list[Comment]
    rooms: list[RoomInsight]                # + camera_stopped_at; weekly: daily_supervised per day
    rooms_state: Block
    heat: HeatBlock | None                  # weekly page 2 only; null in the daily report
    children: ChildrenSection
    pickups: PickupsSection
    staff: StaffSection
    danger: DangerSection
    events: EventsSection
    follow_ups: list[FollowUp]
```
(`DailyReport` and `WeeklyReport` extend `ReportBase`.)

```python
class ChildRoomRow(Wire):
    room_id: str | None; room_name: str | None     # None = no group set
    enrolled: int; came: int; absent: int; first_in: str | None
class ChildRef(Wire):
    person_id: str; name: str; room_name: str | None
class MostAbsent(Wire):
    person_id: str; name: str; room_name: str | None; days_absent: int; of_days: int

class ChildrenSection(Block):               # reason noArrivalDoor / noArrivalsRecorded
    enrolled: int | None                    # on the last day: gallery children created <= date, plus
                                            # children removed that day's expectation (ledger)
    came: int | None                        # distinct child_id with an arrival row ("seen arriving")
    absent: int | None                      # enrolled, no arrival row, the door read someone that day
                                            # ("not seen arriving"; there is no reason column)
    attendance: Fraction | None             # weekly: came child-days / expected child-days
    absent_days: int | None                 # weekly
    avg_arrival: str | None; first_arrival: str | None
    arrival_slots: list[str]                # half-hour slot starts
    arrivals: list[int]                     # arrivals per slot (daily and weekly, summed)
    came_by_day: list[int | None]           # weekly, per entry of days
    joined: int | None                      # weekly: children added during the week
    by_room: list[ChildRoomRow]             # daily
    absent_list: list[ChildRef]             # daily
    most_absent: list[MostAbsent]           # weekly, <= 10, then `more`
    more: int
    occupancy: OccupancyBlock               # weekly: "children in the building" line and peak at once
    peak_at_once: int | None                # weekly: building peak from room_sample

class PickupException(Wire):
    id: str; at: Instant; day: str
    child_name: str; room_name: str | None
    adult_name: str | None; relation: str | None
    result: Literal["authorised", "notAuthorised", "notSure"]
    reason: str | None                      # as stored on the row (e.g. "permissionEnded")
    reason_date: str | None
    late: bool; minutes_late: int | None
    checked_by: str | None; checked_at: Instant | None   # a teacher's check
    # exception = result != authorised, or late, or reason set. outcome words are the console's.
class RelationCount(Wire):
    relation: str | None; count: int        # None = "not set"
class PickupsSection(Block):                # reason noPickupDoor
    home: int | None                        # distinct children with a pickup row
    adults: int | None                      # distinct identified adults
    by_face: int | None                     # rows `sure` and unchecked
    by_staff: int | None                    # rows with a teacher's check
    wrong_adult: Measure; late: Measure     # late: reason pickupWindowEndsEarly when unobservable
    late_reason: BlockReason | None
    busiest_slot: str | None; busiest_count: int | None
    slot_starts: list[str]; by_slot: list[int]            # half hour
    by_relation: list[RelationCount]
    exceptions: list[PickupException]       # daily: that day; weekly: the late and permission ones too
    late_list: list[PickupException]        # weekly
    unknown_adults: Literal["off"] = "off"  # always: the console says "not running"

class StaffRow(Wire):
    person_id: str; name: str; team: str | None
    first_in: str | None; last_out: str | None          # "HH:MM", first to last seen
    hours_seconds: int | None               # first to last seen, never payroll
    status: Literal["onTime", "late", "absent", "excused", "notRecorded"]
    late_minutes: int | None
class StaffCell(Wire):
    day: str
    status: Literal["onTime", "late", "absent", "excused", "notRecorded"]
    first_in: str | None
class StaffWeekRow(Wire):
    person_id: str; name: str; team: str | None
    cells: list[StaffCell]                  # one per entry of days
    hours_seconds: int | None; late: int; absent: int
class StaffSection(Block):                  # reason recognitionOff
    came: int | None; expected: int | None  # expected = on the register minus excused
    on_time: int | None; late: int | None; absent: int | None; excused: int | None
    avg_in: str | None; avg_out: str | None
    total_hours_seconds: int | None
    rows: list[StaffRow]                    # daily
    week_rows: list[StaffWeekRow]           # weekly
    days_expected: list[int | None]         # weekly footer: expected per day

class DangerArea(Wire):
    zone_id: str; name: str
    entries: int | None                     # measured zero is 0
    times: list[str]                        # "HH:MM", daily, <= 6
    by_day: list[int | None]                # weekly
class DangerSection(Block):                 # reason zonesOff
    areas: list[DangerArea]                 # no split into child / staff: the record has none

class ReportEvent(Wire):
    id: str                                 # the incident id (links to Incidents)
    at: Instant; day: str
    kind: IncidentKind; status: IncidentStatus
    place_name: str                         # never a person
    acknowledged_by: str | None; seconds: int | None
    note: str | None                        # the Manager's own incident note; the console labels it
class EventsSection(Block):                 # reason alertsOff
    items: list[ReportEvent]                # by time; no row cap (the reader adds sheets)
    total: int; answered: int; open: int    # `total` counts alerts only: roll-call drills are listed in `items` but never counted
    average_seconds: int | None; slowest_seconds: int | None
    by_day_average_seconds: list[int | None]   # weekly "answer time" bars, per entry of days
```

```python
class DayRow(Wire):                         # weekly "day by day"; the Week row has date None
    date: str | None
    children_came: int | None
    supervised: Fraction | None
    alone_minutes: int | None; alone_episodes: int | None
    danger_entries: int | None
    staff_on_time: Fraction | None
    pickups: int | None; late_pickups: int | None
    # no unknown-adult column: the source is off

class RoomTimeline(Wire):
    room_id: str; name: str; segments: list[RoomSegment]   # existing wire type; gaps = not measured

class DailyReport(ReportBase):
    timeline_from: Instant; timeline_to: Instant       # nursery hours of the day
    timelines: list[RoomTimeline]           # page 1 section 3

class TargetsMet(Wire):
    met: int; of: int                       # of = measures that have a value and a target
    before_met: int | None; before_of: int | None

class WeeklyReport(ReportBase):
    targets_met: TargetsMet
    day_rows: list[DayRow]; week_row: DayRow
    went_well: list[Comment]; needs_attention: list[Comment]
```

**Print and length.** Sheets are the console's: four designed sheets minimum, a long table
(staff, events, exceptions) continues on extra sheets and "Page n of N" counts them. The engine
never paginates.

## 7. Endpoints

| Method path | Who | Query | Reply | Errors |
|---|---|---|---|---|
| `GET /insights` | Manager | `period` (required), `date` | `Insights` | 422 bad/missing `period`, bad or future `date` |
| `GET /reports/daily` | Manager | `date` (default today) | `DailyReport` | 422 malformed or future date |
| `GET /reports/weekly` | Manager | `from` (a working-week start; default = last full working week) | `WeeklyReport` | 422 malformed, future, or not a week start (message names the right start) |
| `GET /reports` | Manager | `kind=daily\|weekly` (optional), `limit` (default 14, max 60; applies PER KIND, so no `kind` can return up to twice `limit`, which keeps `limit=2` giving the bell the newest final of each kind) | `ReportList` | 422 bad `kind` / `limit` |

All: 401 without a session, 403 for a Teacher (path rule), 200 with degraded blocks otherwise,
503 only per rule 5 of section 1. No POST, PUT or DELETE exists in this slice.

```python
NoticeState = Literal["sent", "failed", "skipped", "noRecipients", "sendingOff", "notDue", "notRecorded"]
class ReportListItem(Wire):
    kind: Literal["daily", "weekly"]
    date_from: str; date_to: str; ref: str
    final: bool
    ready_at: Instant | None                # when the gate turned (or will): date + report time
    notice: NoticeState; notice_at: Instant | None
class ReportList(Wire):
    items: list[ReportListItem]             # newest first; today's (final false) included
    daily_time: str; weekly_time: str       # "HH:MM", Settings
```
`items` = dates (daily) / week starts (weekly) up to today with at least one recorded day for any
block, plus today / the current week. `notice` is read from the delivery log by event key
`report:daily:{date}` / `report:weekly:{start}`: `sent` any row sent; `failed` all failed;
`skipped` only skipped rows (a logged skip, e.g. `reportMissed`); `noRecipients` /
`sendingOff` when the rule row has no recipient or its channels are off and nothing was
logged; `notDue` when `final` is false; `notRecorded` when `final` and no row (rows are purged
after `log_retention_days`; never read as "sent"). `GET /reports` writes no audit entry.

## 8. Data: `room_sample`

Table in `events/rooms.py`:
`room_sample(room_id TEXT NOT NULL, at TEXT NOT NULL, children_lo INTEGER NOT NULL,
children_hi INTEGER NOT NULL, staff INTEGER, low INTEGER NOT NULL, PRIMARY KEY (room_id, at))`,
index `(room_id, at)`. `at` = the UTC minute (ISO, seconds zero). `staff` = adults the room
counted, `NULL` when unknown. `low` = 1 when the worker's `below_target()` was true at that
moment. No child, no face, no body id. **No DELETE anywhere** (a test greps for it).

- `RoomStore.add_sample(room_id, at, lo, hi, staff, low)`: `INSERT OR IGNORE`.
- `RoomStore.samples(room_id, start, end) -> list[...]`, `RoomStore.first_sample_date()`.
- Hook: `RoomsWorker.on_sample(room_id, lo, hi, staff, low, at)`, called at most once per
  `SAMPLE_SECONDS = 60` per room, only when the room's state is not `notWatched` and the
  children range exists (no row when it is `None`: unknown is not 0). Wired in `api/app.py` next
  to `on_state` / `on_alert`. A failing hook costs one sample (the worker's `_call` swallows
  and logs).
- Reading: `avg_children` = mean of `(lo+hi)/2`; `avg_lo`/`avg_hi` = means of `lo`/`hi`; `peak_children`
  = max `hi`; `below_ratio` = sum(`low`) / count of samples over the period's recorded days.
  Building line: per minute, sum over rooms that have a sample that minute of `(lo+hi)/2`;
  a slot = mean over those minutes across days (1 decimal); `peak` = max over minutes of the sum of
  `hi`. Before the first row: `OccupancyBlock.state = "noData"`, `reason = "samplesNotStarted"`;
  `below_ratio`, `avg_*`, `peak_children` are `None`; `RatioBlock` the same.

Late pickup = a pickup row whose local time is after `hours_on(day).end` (closing). Observable
only when the pickup window ends after closing; else `late` is `None` with
`pickupWindowEndsEarly` {windowEnd, closing}, never 0. `minutes_late` = row time - closing.

## 9. Settings, the `report` alert kind, and the notice

- `settings_store.KEYS` gains `daily_report_time` (default `"16:30"`) and `weekly_report_time`
  (default `"08:00"`); `HH:MM` checked beside `quiet_from`, else 422. `SchoolProfile` gains
  `daily_report_time: str` and `weekly_report_time: str`; `SiteSettingsUpdate` the same, optional.
  Saved through `PATCH /settings/site` (audit first, already so). There is no weekly weekday key:
  the weekly report is ready on the first working day after the week.
- `AlertKind` gains `"report"`; `alerts/events.py` `KINDS` too. Constructors
  `daily_report_ready(day, at)` and `weekly_report_ready(week_start, at)`: `template`
  `report.daily` / `report.weekly`, `event_key` `report:daily:{day}` / `report:weekly:{start}`, `groups=None`,
  **no facts at all**. Pure gate `report_ready` (section 2) lives there.
- `alerts/catalogue.py`: `LABELS["report"]`, `PAGES["report"] = "insights"` (the email link is
  `{console_url}/report/daily?date=...` or `/report/weekly?from=...`), `TEMPLATES` and
  `PUSH_TITLES` for both templates, EN and AR, plus a `{date}` field. The message carries the date
  and a link only: no number, no child's name, no picture (N5-FR-003). A test renders both
  languages and the push body and asserts none of the seeded child / adult / staff names appears.
- `alerts/store.py`: `DEFAULT_RULES` gains `("report", None, 0, 0, None, None, None)`
  (email 0, push 0, in-app not offered): nothing is sent until a Manager ticks email in Settings.
  Recipients are the existing alert recipients (no per-kind list).
- `alerts/service.py` `_tick_reports(now)` next to `_tick_report`: fires the daily notice when
  `report_ready("daily", today, ...)` is true and `has_rows("report:daily:{today}")` is false;
  the weekly the same for the last full week. **Window: until midnight site time**; after that a
  logged skip row `reportMissed` (never sent late into the next day). Times are read through a
  callable like `AlertService.hours`, so a Settings save applies on the next tick.
- **Bell** (Manager): no new `AttentionItem` kind (it would change parity tables). The console
  builds one row from `GET /reports?limit=2` for the newest `final` report, linking to the
  reader; "seen" is console-local (`localStorage` key `vg.report.seen` = last opened `ref`).
  It is the in-app notice and does not depend on email or the sender (rule 9).
- Console routes: Insights `/insights` (same path as the API, so in dev it must be reached by
  clicking from `/`); the reader is **`/report/daily?date=`** and **`/report/weekly?from=`**
  (singular, so the dev proxy for `/reports` does not swallow the page). `API_PATHS` in
  `web/vite.config.ts` gains `'/insights'` and `'/reports'`.

## 10. Auth and audit

- `auth/deps.py`: `"/insights"` and `"/reports"` in `ADMIN_PREFIXES` (all methods). No
  operator pattern. `tests/test_authorisation.py` tables: Teacher GET on all four routes is 403;
  Manager 200.
- Audit: `GET /reports/daily` and `/reports/weekly` call `self._log(actor, "report.view",
  "daily 2026-12-13" | "weekly 2026-12-06", "")` **before the body is built**. Detail is empty;
  no name ever. `/insights` and `/reports` (list) write none.
- `LiveStore`: `InsightsMixin` in `api/insights.py` (`insights`, `daily_report`, `weekly_report`,
  `report_list`); `MockStore` stubs raise `SubsystemUnavailable`. Pure rules, constants and
  `report_ref`, `work_week_start`, `slot_minutes`, `enough` in `api/insights_rules.py`.

## 11. Search (console only, no endpoint)

Opens with Ctrl K / Cmd K from the TopBar for both roles; off while a roll call runs. One fetch
when first opened, cached 60 s, filtering local (case-insensitive substring, trimmed, minimum 2
characters). A 403 on a source silently drops its group; any other failure shows one line
"could not search {group}" (never an empty "nothing found"). Caps: incidents 4, every other group 5.
Results are never a face picture; no room-camera result carries a child's name.

| Group | Manager | Teacher | Source | Opens |
|---|---|---|---|---|
| Rooms | yes | yes | `GET /rooms` | `/rooms?room=<id>` |
| Staff | yes | no | `GET /people` (type staff) | `/attendance?person=<id>` |
| Children | yes | only children named in today's pickup log | Manager `GET /people` (type child); Teacher `GET /pickups` (today) | Manager `/people?query=<name>`; Teacher `/pickup?pickup=<id>` |
| Authorised adults | yes | no | `GET /people` (type adult) | `/people?query=<name>` |
| Incidents | last 7 days | today only | `GET /incidents?from&to` (kind label or place name; no child name exists in it) | `/incidents?incident=<id>` |
| Pages | all | Home, Rooms, Incidents, Pickup log only | static list | the route |

Pages for a Manager: Home, Rooms, Incidents, Pickup log, Insights, Staff attendance, People,
Settings, Settings > Reports, Weekly and Daily report (openers for today / last full week). No
"payroll" keyword. A Teacher never receives a Manager-only page, even by keyword.

## 12. Dropped on purpose (no source, or would claim more than the box knows)

| Design item | Why it is not in the contract |
|---|---|
| Parents messaged / not delivered | No WhatsApp (out of scope); N1-FR-008 |
| Absence reasons, "reported or not", "mother called" | Nothing stores them |
| Outdoor minutes | Design mixes door and room data; no clean source |
| Matched at door / "0 unrecognised" | Mixes two things; a child with no match is not counted anywhere |
| Teacher names per room (daily rooms table) | Segments store no names |
| Last week's actions; Owner and By values; Reviewed / Approved names | No action store; people write them on paper |
| Causes ("toilet time", "teacher in the reading corner") | A rule cannot know a cause; the Manager's incident note is printed as theirs |
| Unknown adults figure, "stopped at the door", "child not released" | Switched off until the owner's model (always `unavailable`); VG informs, never decides |
| Danger area "child / staff" split | The scene record has none |
| Excusal reasons | Written to the audit log only |
| Design sample data (Little Stars, the named people, every number, trends, verdicts, "Wednesday", "15:20") | N0-FR-003 |
| Phone pages | No phone design; R-D11 |
| Export PDF made by the box | No PDF library; the reader prints (`window.print()`), Insights "Export PDF" opens the reader (Today -> Daily, Week -> Weekly, Month -> hidden) |

## Round 2 clarifications (engine)

- `PickupsSection.home` / `adults` count every pickup row (authorised or not); `byRelation` counts authorised rows only.
- Week and month `Usual` for the summed figures (`alone`, `pickups`) is `noEarlier` when the two windows have a different number of recorded days.
- `danger` and `alerts` count a day as recorded only when some source recorded it (or an alert/zone entry exists that day). No such day gives `noData` / `notEnoughRecorded`. Unrecorded days: `byDay` entry `null` (danger) and `byKind: {}` (alerts). A zone has `null` on days before it was drawn or after it was deleted, and is left out when it existed on no day of the period. Roll-call drills are never an alert bar or legend entry. `day.attention.n` counts every line (the 5-line cap is the weekly list only). `DeliveryRow.kind` includes `report` and `reason` includes `reportMissed`.
- `occupancy` and `ratio` give `samplesNotStarted` with `reasonParams {since}` when the period ended before the first sample.
- Outage minutes and `from` are clipped to the report's days and the nursery hours.
- `lateMin` in the staff sub is sent only when the one late person was late on exactly one day.
- A notice whose delivery rows are still `queued` reads `notRecorded`, never `skipped`.
