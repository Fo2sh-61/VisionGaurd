"""Insights and the daily and weekly reports, as `LiveStore` serves them
(spec 038, slice 5; `contracts/insights-api.md` is the single source of truth).

A mixin, like `IncidentsMixin`. **Everything is derived on read** from rows the
engine already keeps - room segments and alerts, the staff register, pickup
rows, danger scenes, incidents - plus one small write, `room_sample`
(children per room once a minute). No report is stored: it is rebuilt on every
open and says "figures as of" (`generated_at`).

Four promises the file keeps:

- **Unknown is not zero.** A figure with no source is `None`; a block whose
  source is not running says `unavailable` with a reason; one with too little
  history says `noData`. A measured zero is `0`.
- **A day counts only when its source recorded enough** (10 minutes of room
  time, a staff sighting, an arrival or pickup row). Period figures use
  recorded days; a comparison needs three of them.
- **No sentence crosses the API.** `insights_rules` returns keys and numbers;
  the console words them in English and Arabic.
- **Degradation is payload.** A missing store makes its block `unavailable`;
  the answer is still 200. `SubsystemUnavailable` (503) only when there is no
  room store, no alert store and no sighting store at all.

Children's names appear only in the two Manager-only reports, never in
`Insights`, never in an audit line.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone

from vg.alerts import events as alert_events
from vg.api import insights_rules as R
from vg.api import schemas as S
from vg.api.incidents import ALL_KINDS
from vg.api.store import SubsystemUnavailable

log = logging.getLogger(__name__)

DEFAULT_DAILY_TIME = "16:30"
DEFAULT_WEEKLY_TIME = "08:00"

#: The longest look-back for "the last 5 recorded days".
LOOKBACK_DAYS = 45
#: `GET /reports` never scans further back than this.
LIST_SCAN_DAYS = 200
MOST_ABSENT_CAP = 10
EXCEPTION_TIMES_CAP = 6
BUCKET_MINUTES = R.RUSH_BUCKET_MINUTES


# ---------------------------------------------------------------------------
# small value types
# ---------------------------------------------------------------------------

@dataclass
class _Day:
    """What each source recorded on one nursery day."""

    day: date
    rooms: bool = False
    with_s: float = 0.0
    alone_s: float = 0.0
    cant_s: float = 0.0
    measured_s: float = 0.0
    eps: int = 0
    staff: bool = False
    on: int = 0
    late: int = 0
    absent: int = 0
    excused: int = 0
    pick: bool = False
    picks: int = 0
    late_picks: int | None = 0          # None = the door stops before closing
    wrong: int = 0


@dataclass
class _Agg:
    """Several days added together (recorded days only)."""

    rooms_days: int = 0
    with_s: float = 0.0
    alone_s: float = 0.0
    cant_s: float = 0.0
    measured_s: float = 0.0
    eps: int = 0
    staff_days: int = 0
    on: int = 0
    late: int = 0
    absent: int = 0
    excused: int = 0
    pick_days: int = 0
    picks: int = 0
    late_picks: int | None = 0
    wrong: int = 0

    def supervision(self) -> float | None:
        base = self.with_s + self.alone_s + self.cant_s
        if not self.rooms_days or base <= 0:
            return None
        return _clamp(self.with_s / base)

    def alone_min(self) -> int | None:
        return R.round_minutes(self.alone_s) if self.rooms_days else None

    def staff_on_time(self) -> float | None:
        den = self.on + self.late + self.absent
        if not self.staff_days or den <= 0:
            return None
        return _clamp(self.on / den)

    def pickups(self) -> int | None:
        return self.picks if self.pick_days else None

    def late_pickups(self) -> int | None:
        return self.late_picks if self.pick_days else None

    def wrong_adult(self) -> int | None:
        return self.wrong if self.pick_days else None

    def gated(self) -> "_Agg":
        """For a comparison window: a source with fewer than `MIN_COMPARE_DAYS`
        recorded days gives no figure at all (it is not enough to compare to)."""
        return replace(
            self,
            rooms_days=self.rooms_days if R.enough(self.rooms_days) else 0,
            staff_days=self.staff_days if R.enough(self.staff_days) else 0,
            pick_days=self.pick_days if R.enough(self.pick_days) else 0)

    def values(self) -> dict[str, float | None]:
        return {"supervision": self.supervision(), "alone": self.alone_min(),
                "staffOnTime": self.staff_on_time(), "pickups": self.pickups(),
                "latePickups": self.late_picks_value()}

    def late_picks_value(self) -> float | None:
        return self.late_pickups()


def _clamp(value: float) -> float:
    return min(max(float(value), 0.0), 1.0)


def _frac(value: float | None) -> float | None:
    return None if value is None else _clamp(value)


class _Ctx:
    """One request's caches, so a month does not ask a question twice."""

    def __init__(self, store) -> None:
        self.s = store
        self.now = datetime.now(timezone.utc)
        self.today = date.fromisoformat(store.site_today())
        # Deleted rooms stay: a past day keeps the room that was there then.
        self.rooms = (list(store.room_store.list(include_deleted=True))
                      if store.room_store is not None else [])
        self.doors = (store.pickup_store.doors()
                      if store.pickup_store is not None else {})
        self.window = store.pickup_window("pickup")
        self.fig: dict = {}
        self.segs: dict = {}
        self.days: dict = {}
        self.hours: dict = {}
        self.regs: dict = {}
        self.pickup_rows: dict = {}
        self.rolls: dict = {}
        self.kids: dict = {}
        self.sample_rows: dict = {}
        self.groups: dict | None = None
        self._outages = None
        self.incident_rows: dict = {}

    @property
    def arrival_door(self) -> bool:
        return "arrival" in self.doors.values()

    @property
    def pickup_door(self) -> bool:
        return "pickup" in self.doors.values()

    def outages(self):
        if self._outages is None:
            store = self.s.alerts_store
            try:
                self._outages = store.outages() if store is not None else []
            except Exception:                              # noqa: BLE001
                log.exception("camera outages could not be read")
                self._outages = []
        return self._outages


def _time_of(text: str | None, fallback: str) -> time:
    try:
        hour, minute = str(text or fallback).split(":")[:2]
        return time(int(hour), int(minute))
    except (ValueError, TypeError):
        hour, minute = fallback.split(":")
        return time(int(hour), int(minute))


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _hm(value: time | datetime) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _mean_hm(values: list[int]) -> str | None:
    if not values:
        return None
    total = round(sum(values) / len(values))
    return f"{total // 60:02d}:{total % 60:02d}"


# ---------------------------------------------------------------------------
# the mixin
# ---------------------------------------------------------------------------

class InsightsMixin:
    """Methods of `LiveStore`. Relies on its stores and helpers."""

    # -- guards and small helpers ---------------------------------------------

    def _ix_guard(self) -> None:
        if (self.room_store is None and self.alerts_store is None
                and getattr(self, "sightings", None) is None):
            raise SubsystemUnavailable(
                "Insights need the room record, the alert database or the "
                "staff register, and none of them is open.")

    def _ix_inst(self, when):
        from vg.api.live import _instant

        return _instant(when, self.clock)

    def _ix_site_times(self) -> tuple[str, str]:
        saved = self._saved_site()
        daily = saved.get("daily_report_time") or DEFAULT_DAILY_TIME
        weekly = saved.get("weekly_report_time") or DEFAULT_WEEKLY_TIME
        return (_hm(_time_of(daily, DEFAULT_DAILY_TIME)),
                _hm(_time_of(weekly, DEFAULT_WEEKLY_TIME)))

    def _ix_hours(self, ctx: _Ctx, d: date):
        hit = ctx.hours.get(d)
        if hit is None:
            hit = ctx.hours[d] = self.hours_on(d.isoformat())
        return hit

    def _ix_nursery_days(self, ctx: _Ctx, first: date, last: date) -> list[date]:
        out, day = [], first
        while day <= last:
            if day.weekday() in self._ix_hours(ctx, day).working_days:
                out.append(day)
            day += timedelta(days=1)
        return out

    def _ix_anchor(self, ctx: _Ctx, text: str | None) -> date:
        if not text:
            return ctx.today
        try:
            anchor = date.fromisoformat(text)
        except ValueError:
            raise ValueError("date must be written YYYY-MM-DD") from None
        if anchor > ctx.today:
            raise ValueError("date must not be in the future")
        return anchor

    def _ix_local_dt(self, ctx: _Ctx, when: datetime) -> datetime:
        return self.clock.local(when)

    def _ix_site_now(self, ctx: _Ctx) -> datetime:
        return self.clock.local(ctx.now)

    # -- the day, from every source ---------------------------------------------

    def _ix_bounds(self, d: date) -> tuple[datetime, datetime]:
        return self._day_bounds(d.isoformat())

    def _ix_fig(self, ctx: _Ctx, room, d: date):
        key = (room.id, d)
        hit = ctx.fig.get(key)
        if hit is None:
            start, end = self._ix_bounds(d)
            hit = ctx.fig[key] = self.room_store.figures(
                room.id, start, end, ctx.now)
        return hit

    def _ix_segments(self, ctx: _Ctx, room, d: date):
        key = (room.id, d)
        hit = ctx.segs.get(key)
        if hit is None:
            start, end = self._ix_bounds(d)
            hit = ctx.segs[key] = self.room_store.segments(
                room.id, start, min(end, ctx.now))
        return hit

    @staticmethod
    def _ix_measured(fig) -> float:
        return fig.with_teacher + fig.alone + fig.cant_confirm + fig.no_one

    def _ix_rows(self, ctx: _Ctx, d: date) -> list:
        hit = ctx.pickup_rows.get(d)
        if hit is None:
            hit = ctx.pickup_rows[d] = (
                self.pickup_store.list_range(d.isoformat(), d.isoformat())
                if self.pickup_store is not None else [])
        return hit

    def _ix_staff_status(self, ctx: _Ctx, d: date, entry) -> str:
        """The register's word, as the wire spells it. Today, before the late
        cut-off, somebody not yet seen is not absent: nobody has missed
        anything yet."""
        if entry.status == "on_time":
            return "onTime"
        if (entry.status == "absent" and d == ctx.today and
                self._ix_site_now(ctx).time() <= self._ix_hours(ctx, d).late_cutoff):
            return "notRecorded"
        return entry.status

    def _ix_register(self, ctx: _Ctx, d: date):
        hit = ctx.regs.get(d)
        if hit is None:
            hit = ctx.regs[d] = self._register(d.isoformat())
        return hit

    def _ix_staff_recorded(self, ctx: _Ctx, d: date) -> bool:
        return (self.recognition_live and d <= ctx.today
                and self.sightings.has_day(d.isoformat()))

    def _ix_late_observable(self, ctx: _Ctx, d: date) -> bool:
        if ctx.window is None:
            return False
        return _time_of(ctx.window[1], "00:00") > self._ix_hours(ctx, d).end

    def _ix_day(self, ctx: _Ctx, d: date) -> _Day:
        hit = ctx.days.get(d)
        if hit is not None:
            return hit
        out = _Day(d)
        if self.room_store is not None and d <= ctx.today:
            for room in ctx.rooms:
                if not self._ix_room_on(room, d):
                    continue
                fig = self._ix_fig(ctx, room, d)
                measured = self._ix_measured(fig)
                if measured < R.MIN_MEASURED_SECONDS:
                    continue
                out.rooms = True
                out.with_s += fig.with_teacher
                out.alone_s += fig.alone
                out.cant_s += fig.cant_confirm
                out.measured_s += measured
                out.eps += fig.alone_episodes
        if self._ix_staff_recorded(ctx, d):
            entries = self._ix_register(ctx, d).entries
            for e in entries:
                word = self._ix_staff_status(ctx, d, e)
                if word == "onTime":
                    out.on += 1
                elif word == "late":
                    out.late += 1
                elif word == "absent":
                    out.absent += 1
                elif word == "excused":
                    out.excused += 1
            out.staff = True
        if self.pickup_store is not None and ctx.pickup_door and d <= ctx.today:
            rows = [r for r in self._ix_rows(ctx, d) if r.kind == "pickup"]
            if rows:
                out.pick = True
                out.picks = len(rows)
                out.wrong = sum(1 for r in rows if r.result == "notAuthorised")
                if self._ix_late_observable(ctx, d):
                    closing = self._ix_hours(ctx, d).end
                    out.late_picks = sum(
                        1 for r in rows if self.clock.local_time(r.at) > closing)
                else:
                    out.late_picks = None
        ctx.days[d] = out
        return out

    def _ix_agg(self, ctx: _Ctx, days: list[date]) -> _Agg:
        agg = _Agg()
        for d in days:
            one = self._ix_day(ctx, d)
            if one.rooms:
                agg.rooms_days += 1
                agg.with_s += one.with_s
                agg.alone_s += one.alone_s
                agg.cant_s += one.cant_s
                agg.measured_s += one.measured_s
                agg.eps += one.eps
            if one.staff:
                agg.staff_days += 1
                agg.on += one.on
                agg.late += one.late
                agg.absent += one.absent
                agg.excused += one.excused
            if one.pick:
                agg.pick_days += 1
                agg.picks += one.picks
                agg.wrong += one.wrong
                if one.late_picks is None or agg.late_picks is None:
                    agg.late_picks = None
                else:
                    agg.late_picks += one.late_picks
        return agg

    # -- block states -----------------------------------------------------------

    def _ix_rooms_state(self, ctx: _Ctx, days: list[date], rest: bool) -> S.Block:
        if self.room_store is None:
            return S.Block(state="unavailable", reason="roomsOff")
        if rest or not days:
            return S.Block(state="noData", reason="restDay", recorded_days=0)
        if not ctx.rooms:
            return S.Block(state="noData", reason="noRooms", recorded_days=0)
        recorded = sum(1 for d in days if self._ix_day(ctx, d).rooms)
        if recorded == 0:
            return S.Block(state="noData", reason="notEnoughRecorded",
                           recorded_days=0)
        return S.Block(state="live", recorded_days=recorded)

    def _ix_staff_state(self, ctx: _Ctx, days: list[date], rest: bool) -> S.Block:
        if not self.recognition_live:
            return S.Block(state="unavailable", reason="recognitionOff")
        if rest or not days:
            return S.Block(state="noData", reason="restDay", recorded_days=0)
        recorded = sum(1 for d in days if self._ix_day(ctx, d).staff)
        if recorded == 0:
            return S.Block(state="noData", reason="notEnoughRecorded",
                           recorded_days=0)
        return S.Block(state="live", recorded_days=recorded)

    def _ix_pickup_state(self, ctx: _Ctx, days: list[date], rest: bool) -> S.Block:
        if self.pickup_store is None or not ctx.pickup_door:
            return S.Block(state="unavailable", reason="noPickupDoor")
        if rest or not days:
            return S.Block(state="noData", reason="restDay", recorded_days=0)
        recorded = sum(1 for d in days if self._ix_day(ctx, d).pick)
        if recorded == 0:
            return S.Block(state="noData", reason="notEnoughRecorded",
                           recorded_days=0)
        return S.Block(state="live", recorded_days=recorded)

    def _ix_alerts_state(self, ctx: _Ctx, days: list[date], rest: bool) -> S.Block:
        if self.alerts_store is None:
            return S.Block(state="unavailable", reason="alertsOff")
        if rest or not days:
            return S.Block(state="noData", reason="restDay", recorded_days=0)
        recorded = len(self._ix_alert_days(ctx, days))
        if recorded == 0:
            return S.Block(state="noData", reason="notEnoughRecorded",
                           recorded_days=0)
        return S.Block(state="live", recorded_days=recorded)

    # -- the rooms --------------------------------------------------------------

    def _ix_samples(self, ctx: _Ctx, room, days: list[date]):
        """Samples of this room on the days it was recorded."""
        if self.room_store is None or not days:
            return []
        key = (room.id, days[0], days[-1])
        hit = ctx.sample_rows.get(key)
        if hit is None:
            start, _ = self._ix_bounds(days[0])
            _, end = self._ix_bounds(days[-1])
            hit = ctx.sample_rows[key] = self.room_store.samples(
                room.id, start, end)
        keep = {d.isoformat() for d in days}
        return [s for s in hit if self.clock.local_date(s.at) in keep]

    def _ix_room_on(self, room, d: date) -> bool:
        """Was this room still there on site day `d`? A room deleted later keeps
        its past days; it has none after the day it was deleted."""
        if room.deleted_at is not None and self.clock.local_date(
                room.deleted_at) < d.isoformat():
            return False
        return True

    def _ix_outage_start(self, ctx: _Ctx, camera_id: str, d: date) -> str | None:
        """When this camera first went dark inside the nursery hours of `d`
        (site time), or None."""
        day_start, _ = self._ix_bounds(d)
        hours = self._ix_hours(ctx, d)
        start = day_start + timedelta(hours=hours.start.hour,
                                      minutes=hours.start.minute)
        end = min(day_start + timedelta(hours=hours.end.hour,
                                        minutes=hours.end.minute), ctx.now)
        if end <= start:
            return None
        best = None
        for o in ctx.outages():
            if o.camera_id != camera_id or o.since >= end:
                continue
            if o.ended_at is not None and o.ended_at <= start:
                continue
            begin = max(o.since, start)
            best = begin if best is None else min(best, begin)
        return None if best is None else _hm(self.clock.local(best))

    def _ix_episode_times(self, ctx: _Ctx, room, d: date) -> tuple[str, ...]:
        start, _ = self._ix_bounds(d)
        return tuple(_hm(self.clock.local(s.started_at))
                     for s in self._ix_segments(ctx, room, d)
                     if s.state == "alone" and s.started_at >= start)

    def _ix_rooms(self, ctx: _Ctx, days: list[date], *, stop_day: date | None = None,
                  times_day: date | None = None):
        """`(wire rooms, rule figures)`, worst first."""
        have_samples = (self.room_store is not None
                        and self.room_store.first_sample_date() is not None)
        wired, figs = [], []
        for room in ctx.rooms:
            if not any(self._ix_room_on(room, d) for d in days):
                continue
            w = a = c = m = 0.0
            eps = 0
            rec: list[date] = []
            daily_sup: list[float | None] = []
            daily_alone: list[int | None] = []
            for d in days:
                fig = (self._ix_fig(ctx, room, d)
                       if d <= ctx.today and self._ix_room_on(room, d) else None)
                measured = self._ix_measured(fig) if fig is not None else 0.0
                if fig is None or measured < R.MIN_MEASURED_SECONDS:
                    daily_sup.append(None)
                    daily_alone.append(None)
                    continue
                rec.append(d)
                w += fig.with_teacher
                a += fig.alone
                c += fig.cant_confirm
                m += measured
                eps += fig.alone_episodes
                daily_sup.append(_frac(fig.supervised))
                daily_alone.append(int(round(fig.alone)))
            measured_ok = bool(rec)
            base = w + a + c
            supervised = _frac(w / base) if measured_ok and base > 0 else None
            sample_list = (self._ix_samples(ctx, room, rec)
                           if have_samples and rec else [])
            n = len(sample_list)
            below = (_frac(sum(1 for s in sample_list if s.low) / n)
                     if n else None)
            avg_c = (sum((s.children_lo + s.children_hi) / 2 for s in sample_list) / n
                     if n else None)
            avg_lo = sum(s.children_lo for s in sample_list) / n if n else None
            avg_hi = sum(s.children_hi for s in sample_list) / n if n else None
            peak = max((s.children_hi for s in sample_list), default=None)
            stopped = (self._ix_outage_start(ctx, room.camera_id, stop_day)
                       if stop_day is not None else None)
            times = (self._ix_episode_times(ctx, room, times_day)
                     if times_day is not None and measured_ok else ())
            status = R.room_status(
                m if measured_ok else None, stopped=stopped is not None,
                alone_episodes=eps if measured_ok else None,
                cant_confirm_seconds=c if measured_ok else None,
                below_ratio=below, supervised=supervised)
            wired.append(S.RoomInsight(
                id=room.id, name=room.name, places=room.places,
                target_ratio=room.target_ratio,
                state="live" if measured_ok else "noData",
                supervised=supervised,
                measured_seconds=int(round(m)) if measured_ok else None,
                alone_seconds=int(round(a)) if measured_ok else None,
                alone_episodes=eps if measured_ok else None,
                cant_confirm_seconds=int(round(c)) if measured_ok else None,
                below_ratio=below,
                avg_children=R.one_decimal(avg_c) if avg_c is not None else None,
                avg_lo=R.one_decimal(avg_lo) if avg_lo is not None else None,
                avg_hi=R.one_decimal(avg_hi) if avg_hi is not None else None,
                peak_children=peak, samples=n, daily_supervised=daily_sup,
                daily_alone_seconds=daily_alone, camera_stopped_at=stopped,
                status=status))
            figs.append(R.RoomFig(
                id=room.id, name=room.name, places=room.places,
                target_ratio=room.target_ratio, supervised=supervised,
                alone_seconds=a if measured_ok else None,
                alone_episodes=eps if measured_ok else None,
                cant_confirm_seconds=c if measured_ok else None,
                below_ratio=below, avg_children=avg_c, peak_children=peak,
                daily_supervised=tuple(daily_sup), episode_times=times))
        order = sorted(range(len(wired)), key=lambda i: (
            wired[i].supervised is None,
            wired[i].supervised if wired[i].supervised is not None else 0,
            wired[i].name))
        return [wired[i] for i in order], [figs[i] for i in order]

    # -- heat map -----------------------------------------------------------------

    def _ix_slots(self, ctx: _Ctx, days: list[date]) -> list[str]:
        if not days:
            return []
        opens = min(_minutes(self._ix_hours(ctx, d).start) for d in days)
        closes = max(_minutes(self._ix_hours(ctx, d).end) for d in days)
        return R.slot_labels(opens, closes)

    def _ix_heat(self, ctx: _Ctx, days: list[date], state: S.Block,
                 figs: list, period: str):
        """The heat block and the per-slot alone minutes the rules read."""
        slots = self._ix_slots(ctx, days)
        empty_total = S.Measure(value=None, unit="minutes")
        if state.state != "live":
            return S.HeatBlock(state=state.state, reason=state.reason,
                               recorded_days=state.recorded_days, slots=slots,
                               total_alone=empty_total), [], None
        rows, totals = [], [0.0] * len(slots)
        measured_any = [False] * len(slots)
        alone_total = 0.0
        eps_total = 0
        for room in ctx.rooms:
            if not any(self._ix_room_on(room, d) for d in days):
                continue
            alone_slot = [0.0] * len(slots)
            seen_slot = [0.0] * len(slots)
            for d in days:
                if d > ctx.today or not self._ix_room_on(room, d):
                    continue
                fig = self._ix_fig(ctx, room, d)
                if self._ix_measured(fig) < R.MIN_MEASURED_SECONDS:
                    continue
                start, end = self._ix_bounds(d)
                alone_iv, seen_iv = [], []
                for seg in self._ix_segments(ctx, room, d):
                    stop = self.room_store.effective_end(seg, ctx.now)
                    a, b = max(seg.started_at, start), min(stop, end)
                    if b <= a:
                        continue
                    if seg.state != "notWatched":
                        seen_iv.append((a, b))
                    if seg.state == "alone":
                        alone_iv.append((a, b))
                for i, v in enumerate(R.slot_seconds(alone_iv, start, slots)):
                    alone_slot[i] += v
                for i, v in enumerate(R.slot_seconds(seen_iv, start, slots)):
                    seen_slot[i] += v
                alone_total += fig.alone
                eps_total += fig.alone_episodes
            cells: list[int | None] = []
            for i in range(len(slots)):
                if seen_slot[i] <= 0:
                    cells.append(None)
                else:
                    cells.append(R.round_minutes(alone_slot[i]))
                    totals[i] += alone_slot[i]
                    measured_any[i] = True
            rows.append(S.HeatRow(room_id=room.id, name=room.name, minutes=cells))
        slot_minutes = [(totals[i] / 60 if measured_any[i] else None)
                        for i in range(len(slots))]
        total_min = R.round_minutes(alone_total)
        block = S.HeatBlock(
            state="live", recorded_days=state.recorded_days, slots=slots,
            rows=rows, total_alone=S.Measure(value=total_min, unit="minutes",
                                             n=state.recorded_days),
            episodes=eps_total,
            comment=_wire_comment(R.heat_comment(
                period, figs, slots, slot_minutes, total_min,
                alone_seconds=alone_total, alone_episodes=eps_total)))
        return block, slot_minutes, total_min

    # -- occupancy ----------------------------------------------------------------

    def _ix_occupancy(self, ctx: _Ctx, days: list[date], state: S.Block,
                      figs: list) -> S.OccupancyBlock:
        first = (self.room_store.first_sample_date()
                 if self.room_store is not None else None)
        since = self.clock.local_date(first) if first is not None else None
        if state.state != "live":
            return S.OccupancyBlock(state=state.state, reason=state.reason,
                                    recorded_days=state.recorded_days,
                                    samples_since=since)
        if first is None:
            return S.OccupancyBlock(state="noData", reason="samplesNotStarted",
                                    recorded_days=state.recorded_days)
        slots = self._ix_slots(ctx, days)
        recorded = [d for d in days
                    if d <= ctx.today and self._ix_day(ctx, d).rooms]
        minutes: dict[datetime, list[float]] = {}
        for room in ctx.rooms:
            for s in self._ix_samples(ctx, room, recorded):
                cell = minutes.setdefault(s.at, [0.0, 0.0])
                cell[0] += (s.children_lo + s.children_hi) / 2
                cell[1] += s.children_hi
        if not minutes:
            # Samples exist, but none on a day of this period. If the period
            # ended before the first sample, counting had not begun yet.
            before_start = since is not None and not any(
                d.isoformat() >= since for d in recorded)
            return S.OccupancyBlock(
                state="noData", reason="samplesNotStarted" if before_start
                else "notEnoughRecorded",
                reason_params={"since": since} if before_start else None,
                recorded_days=state.recorded_days, samples_since=since)
        sums = [0.0] * len(slots)
        counts = [0] * len(slots)
        peak, peak_at = -1.0, None
        for at, (mid, hi) in minutes.items():
            local = self.clock.local(at)
            index = (local.hour * 60 + local.minute
                     - (int(slots[0][:2]) * 60 + int(slots[0][3:]))) // 30 if slots else -1
            if 0 <= index < len(slots):
                sums[index] += mid
                counts[index] += 1
            if hi > peak:
                peak, peak_at = hi, at
        building = [R.one_decimal(sums[i] / counts[i]) if counts[i] else None
                    for i in range(len(slots))]
        local_peak = self.clock.local(peak_at)
        return S.OccupancyBlock(
            state="live", recorded_days=state.recorded_days, samples_since=since,
            slots=slots, building=building, peak=int(peak),
            peak_at=_hm(local_peak), peak_day=local_peak.date().isoformat(),
            comment=_wire_comment(R.occupancy_comment(figs)))

    # -- alerts and answers -------------------------------------------------------

    def _ix_incidents(self, ctx: _Ctx, days: list[date]):
        """`(items, unavailable kinds)` on the nursery days of the period."""
        if self.alerts_store is None or not days:
            return [], []
        key = (days[0], days[-1])
        hit = ctx.incident_rows.get(key)
        if hit is None:
            hit = ctx.incident_rows[key] = self.incidents(
                days[0].isoformat(), days[-1].isoformat())
        keep = {d.isoformat() for d in days}
        items = [i for i in hit.items
                 if self.clock.local_date(i.raised_at.utc) in keep]
        return items, list(hit.tiles.unavailable)

    def _ix_alert_days(self, ctx: _Ctx, days: list[date]) -> list[date]:
        """Days an alert figure may stand for: something recorded that day, or
        an alert itself was raised (which proves the watcher ran)."""
        items, _ = self._ix_incidents(ctx, days)
        raised = {self.clock.local_date(i.raised_at.utc) for i in items}
        return [d for d in days
                if d <= ctx.today
                and (d.isoformat() in raised or self._ix_any_recorded(ctx, d))]

    @staticmethod
    def _ix_answers(items: list) -> dict:
        """Answers over a set of incidents. A roll call is a drill: listed, but
        never counted in `total`, never "answered" and never "open"."""
        answered = [i for i in items if i.acknowledged is not None
                    and i.kind != "rollCall"]
        slowest = max(answered, key=lambda i: (i.acknowledged.seconds, i.id),
                      default=None)
        return {
            "total": sum(1 for i in items if i.kind != "rollCall"),
            "open": sum(1 for i in items
                        if i.status == "open" and i.kind != "rollCall"),
            "answered": len(answered),
            "avg": (round(sum(i.acknowledged.seconds for i in answered)
                          / len(answered)) if answered else None),
            "slowest": slowest,
        }

    def _ix_alerts_block(self, ctx: _Ctx, days: list[date], state: S.Block):
        no = S.AlertResponse()
        if state.state != "live":
            return S.AlertsBlock(state=state.state, reason=state.reason,
                                 recorded_days=state.recorded_days,
                                 response=no), [], {}
        items, unavailable = self._ix_incidents(ctx, days)
        ans = self._ix_answers(items)
        by_day = []
        proven = set(self._ix_alert_days(ctx, days))
        for d in days:
            iso = d.isoformat()
            if d not in proven:
                # Nothing proves the watcher ran: no count, not a zero.
                by_day.append(S.AlertDay(date=iso, by_kind={}))
                continue
            counts = {k: 0 for k in ALL_KINDS
                      if k != "rollCall" and k not in unavailable}
            for i in items:
                if self.clock.local_date(i.raised_at.utc) == iso and i.kind in counts:
                    counts[i.kind] += 1
            by_day.append(S.AlertDay(date=iso, by_kind=counts))
        by_kind = {k: sum(1 for i in items if i.kind == k) for k in ALL_KINDS}
        slow = ans["slowest"]
        response = S.AlertResponse(
            average_seconds=ans["avg"], answered=ans["answered"],
            slowest_seconds=slow.acknowledged.seconds if slow else None,
            slowest_day=(self.clock.local_date(slow.raised_at.utc)
                         if slow else None),
            slowest_place=slow.place_name if slow else None,
            slowest_kind=slow.kind if slow else None,
            total=ans["total"], open=ans["open"])
        block = S.AlertsBlock(
            state="live", recorded_days=state.recorded_days, by_day=by_day,
            kinds_present=[k for k in ALL_KINDS
                           if k != "rollCall" and by_kind[k] > 0],
            unavailable_kinds=unavailable, response=response,
            comment=_wire_comment(R.alerts_comment(
                ans["total"], ans["open"],
                {k: v for k, v in by_kind.items() if k != "rollCall"},
                live=True)),
            response_comment=_wire_comment(R.response_comment(
                ans["answered"], ans["avg"],
                slow.acknowledged.seconds if slow else None,
                ans["total"], ans["open"])))
        return block, items, ans

    # -- staff --------------------------------------------------------------------

    def _ix_roll(self, ctx: _Ctx, d: date) -> dict:
        hit = ctx.rolls.get(d)
        if hit is None:
            hit = ctx.rolls[d] = {r.id: r for r in self._roll_on(d.isoformat())}
        return hit

    def _ix_staff_people(self, ctx: _Ctx, days: list[date]) -> dict:
        """person id -> {late, absent, name, team} over recorded days."""
        out: dict = {}
        for d in days:
            if not self._ix_day(ctx, d).staff:
                continue
            roll = self._ix_roll(ctx, d)
            for e in self._ix_register(ctx, d).entries:
                word = self._ix_staff_status(ctx, d, e)
                who = roll.get(e.person_id)
                row = out.setdefault(e.person_id, {
                    "name": who.name if who else e.person_id,
                    "team": who.group if who else None,
                    "late": 0, "absent": 0, "late_min": None})
                if word == "late":
                    row["late"] += 1
                    # Only meaningful when there is exactly one late day.
                    row["late_min"] = e.minutes_late if row["late"] == 1 else None
                elif word == "absent":
                    row["absent"] += 1
        return out

    def _ix_staff_block(self, ctx: _Ctx, days: list[date], state: S.Block,
                        usual: S.Usual):
        empty = S.Measure(value=None, unit="fraction")
        if state.state != "live":
            return S.StaffBlock(state=state.state, reason=state.reason,
                                recorded_days=state.recorded_days, overall=empty,
                                vs_before=usual), None
        series = []
        by_day: dict[str, float | None] = {}
        for d in days:
            v = self._ix_agg(ctx, [d]).staff_on_time()
            series.append(S.Measure(value=v, unit="fraction"))
            by_day[d.isoformat()] = v
        agg = self._ix_agg(ctx, days)
        people = self._ix_staff_people(ctx, days)
        late_staff = sorted(
            (S.LateStaff(person_id=pid, name=p["name"], late=p["late"],
                         absent=p["absent"])
             for pid, p in people.items() if p["late"] or p["absent"]),
            key=lambda s: (-(s.late + s.absent), s.name))
        block = S.StaffBlock(
            state="live", recorded_days=state.recorded_days, on_time=series,
            overall=S.Measure(value=agg.staff_on_time(), unit="fraction",
                              n=state.recorded_days),
            vs_before=usual, late_staff=late_staff,
            comment=_wire_comment(R.staff_comment(
                by_day, agg.staff_on_time(), agg.late)))
        return block, people

    # -- pickups ------------------------------------------------------------------

    def _ix_buckets(self, ctx: _Ctx, step: int) -> list[str]:
        win = ctx.window
        if win is None:
            return []
        first = _minutes(_time_of(win[0], "00:00"))
        last = _minutes(_time_of(win[1], "00:00"))
        first -= first % step
        last = -(-last // step) * step
        return [f"{m // 60:02d}:{m % 60:02d}" for m in range(first, max(last, first + step), step)]

    def _ix_bucket_counts(self, ctx: _Ctx, days: list[date], step: int):
        starts = self._ix_buckets(ctx, step)
        counts = [0] * len(starts)
        if not starts:
            return starts, counts
        base = _minutes(_time_of(starts[0], "00:00"))
        for d in days:
            if not self._ix_day(ctx, d).pick:
                continue
            for row in self._ix_rows(ctx, d):
                if row.kind != "pickup":
                    continue
                at = self.clock.local(row.at)
                index = (at.hour * 60 + at.minute - base) // step
                if 0 <= index < len(counts):
                    counts[index] += 1
        return starts, counts

    def _ix_late_reason(self, ctx: _Ctx, d: date):
        win_end = _hm(_time_of(ctx.window[1], "00:00")) if ctx.window else None
        return {"windowEnd": win_end or "", "closing": _hm(self._ix_hours(ctx, d).end)}

    def _ix_pickups_block(self, ctx: _Ctx, days: list[date], state: S.Block,
                          anchor: date) -> S.PickupsBlock:
        closing = _hm(self._ix_hours(ctx, anchor).end)
        win_end = _hm(_time_of(ctx.window[1], "00:00")) if ctx.window else None
        empty = S.Measure(value=None, unit="count")
        if state.state != "live":
            return S.PickupsBlock(
                state=state.state, reason=state.reason,
                recorded_days=state.recorded_days, total=empty, late=empty,
                wrong_adult=empty, window_end=win_end, closing=closing)
        agg = self._ix_agg(ctx, days)
        starts, counts = self._ix_bucket_counts(ctx, days, BUCKET_MINUTES)
        late = agg.late_pickups()
        return S.PickupsBlock(
            state="live", recorded_days=state.recorded_days,
            bucket_starts=starts, counts=counts,
            total=S.Measure(value=agg.pickups(), unit="count",
                            n=state.recorded_days),
            late=S.Measure(value=late, unit="count"),
            late_reason="pickupWindowEndsEarly" if late is None else None,
            reason_params=(self._ix_late_reason(ctx, anchor)
                           if late is None else None),
            wrong_adult=S.Measure(value=agg.wrong_adult(), unit="count"),
            window_end=win_end, closing=closing,
            comment=_wire_comment(R.rush_comment(
                starts, counts, state.recorded_days)))

    # -- the live strip -------------------------------------------------------------

    def _ix_live(self) -> S.LiveStrip:
        if self.room_store is None or getattr(self, "rooms_worker", None) is None:
            return S.LiveStrip(state="unavailable", reason="roomsOff")
        rooms = self.rooms()
        if not rooms:
            return S.LiveStrip(state="noData", reason="noRooms")
        order = {"alone": 0, "unconfirmed": 1, "ratio": 2}
        found = []
        for r in rooms:
            if r.paused:
                continue
            why = ("alone" if r.state == "alone"
                   else "unconfirmed" if r.state == "cantConfirm"
                   else "ratio" if r.below_target else None)
            if why:
                found.append(S.LiveRoom(room_id=r.id, name=r.name, why=why,
                                        since=r.since))
        found.sort(key=lambda r: (order[r.why], r.name))
        return S.LiveStrip(state="live", rooms=found[:3])

    # -- measures -----------------------------------------------------------------

    def _ix_earlier(self, ctx: _Ctx, anchor: date) -> dict[str, list[date]]:
        """Per measure, the last five recorded nursery days before `anchor`."""
        found: dict[str, list[date]] = {k: [] for k in
                                        ("supervision", "alone", "staffOnTime",
                                         "pickups", "latePickups")}
        day = anchor
        for _ in range(LOOKBACK_DAYS):
            day -= timedelta(days=1)
            if day.weekday() not in self._ix_hours(ctx, day).working_days:
                continue
            for key, value in self._ix_agg(ctx, [day]).values().items():
                if value is not None and len(found[key]) < R.USUAL_DAYS:
                    found[key].append(day)
            if all(len(v) >= R.USUAL_DAYS for v in found.values()):
                break
        return {k: sorted(v) for k, v in found.items()}

    @staticmethod
    def _ix_usual(res: R.UsualResult) -> S.Usual:
        return S.Usual(state=res.state, usual=res.usual, diff=res.diff)

    def _ix_measures(self, ctx: _Ctx, kind: str, days: list[date], anchor: date,
                     before_days: list[date], states: dict, subs: dict,
                     *, with_before: bool = False):
        """The five measures. `kind` is `today`, `week` or `month` (the targets
        and the "usual" rule follow it). Returns `(measures, current agg,
        before agg)`."""
        cur = self._ix_agg(ctx, days)
        bef = self._ix_agg(ctx, before_days).gated()
        earlier = self._ix_earlier(ctx, anchor) if kind == "today" else {}
        units = {"supervision": "fraction", "alone": "minutes",
                 "staffOnTime": "fraction", "pickups": "count"}
        out = []
        for key in ("supervision", "alone", "staffOnTime", "pickups"):
            value = cur.values()[key]
            if kind == "today":
                days_used = earlier.get(key, [])
                vals = [self._ix_agg(ctx, [d]).values()[key] for d in days_used]
                usual, n = R.usual_mean(vals)
                series_days = days_used + [anchor]
                series = vals + [value]
            else:
                usual = bef.values()[key]
                n = sum(1 for d in before_days
                        if self._ix_agg(ctx, [d]).values()[key] is not None)
                series_days = list(days)
                series = [self._ix_agg(ctx, [d]).values()[key] for d in days]
            if kind != "today" and key in ("alone", "pickups"):
                # These two are sums. A sum over 2 recorded days is not
                # comparable with a sum over 4, so say "no earlier" rather
                # than call it better or worse.
                mine, theirs = ((cur.rooms_days, bef.rooms_days)
                                if key == "alone"
                                else (cur.pick_days, bef.pick_days))
                if mine != theirs:
                    usual = None
            chip = R.quality_chip(key, value, usual, n,
                                  "today" if kind == "today" else kind)
            state, reason = states[key][:2]
            if state == "live" and value is None:
                state, reason = "noData", "notEnoughRecorded"
            target = self._ix_target(key, kind, cur)
            out.append(S.ReportMeasure(
                key=key, state=state, reason=reason,
                value=S.Measure(value=_frac(value) if units[key] == "fraction"
                                else value, unit=units[key],
                                n=(states[key][2] if len(states[key]) > 2 else None)),
                usual=self._ix_usual(chip), target=target,
                series=[_frac(v) if units[key] == "fraction" and v is not None else v
                        for v in series],
                series_days=[d.isoformat() for d in series_days],
                sub=_wire_comment(subs.get(key)),
                before=(S.Measure(value=bef.values()[key], unit=units[key])
                        if with_before and bef.values()[key] is not None
                        else None)))
        out.append(S.ReportMeasure(
            key="unknownAdults", state="unavailable", reason="unknownAdultOff",
            value=S.Measure(value=None, unit="count"),
            usual=S.Usual(state="noEarlier")))
        return out, cur, bef

    def _ix_target(self, key: str, kind: str, agg: _Agg) -> S.Target | None:
        if key == "pickups":
            tf = R.target_for("latePickups", kind)
            if tf is None:
                return None
            late, wrong = agg.late_pickups(), agg.wrong_adult()
            if wrong is None:
                met = None
            elif wrong > R.TARGET_WRONG_ADULT:
                met = False
            elif late is None:
                met = None
            else:
                met = R.target_met(tf[0], late, tf[1])
            return S.Target(op=tf[0], value=tf[1], met=met)
        tf = R.target_for(key, kind)
        if tf is None:
            return None
        value = agg.values()[key]
        met = R.target_met(tf[0], value, tf[1])
        if key == "alone" and tf[1] == 0 and met:
            # "0 minutes alone" is not met by 20 seconds that round to 0.
            met = agg.alone_s <= 0 and agg.eps == 0
        return S.Target(op=tf[0], value=tf[1], met=met)

    @staticmethod
    def _ix_met(measures: list) -> tuple[int, int]:
        pairs = [m.target.met for m in measures
                 if m.target is not None and m.target.met is not None
                 and m.value.value is not None]
        return sum(1 for p in pairs if p), len(pairs)

    # -- insights -----------------------------------------------------------------

    def insights(self, period: str, on: str | None = None) -> S.Insights:
        if period not in ("today", "week", "month"):
            raise ValueError("period is today, week or month")
        self._ix_guard()
        ctx = _Ctx(self)
        anchor = self._ix_anchor(ctx, on)
        work = self._ix_hours(ctx, anchor).working_days
        rest = R.no_working_days(work)
        first, last = R.period_range(period, anchor, work)
        days = self._ix_nursery_days(ctx, first, last)
        if period == "today":
            before = []
        elif period == "week":
            start = R.previous_week_start(first)
            # A week so far is compared with the same number of days of the
            # week before, never with its whole.
            before = self._ix_nursery_days(
                ctx, start, start + timedelta(days=6))[:len(days)]
        else:
            b_first, b_last = R.previous_month_range(anchor)
            before = self._ix_nursery_days(ctx, b_first, b_last)

        rooms_state = self._ix_rooms_state(ctx, days, rest)
        staff_state = self._ix_staff_state(ctx, days, rest)
        pick_state = self._ix_pickup_state(ctx, days, rest)
        alert_state = self._ix_alerts_state(ctx, days, rest)
        wired, figs = (self._ix_rooms(ctx, days, times_day=anchor
                                      if period == "today" else None)
                       if rooms_state.state == "live" else ([], []))
        heat, slot_minutes, total_min = self._ix_heat(
            ctx, days, rooms_state, figs, period)
        occupancy = self._ix_occupancy(ctx, days, rooms_state, figs)
        alerts, items, ans = self._ix_alerts_block(ctx, days, alert_state)
        pickups_block_state = pick_state

        states = {
            "supervision": (rooms_state.state, rooms_state.reason,
                            rooms_state.recorded_days),
            "alone": (rooms_state.state, rooms_state.reason,
                      rooms_state.recorded_days),
            "staffOnTime": (staff_state.state, staff_state.reason,
                            staff_state.recorded_days),
            "pickups": (pick_state.state, pick_state.reason,
                        pick_state.recorded_days),
        }
        people = self._ix_staff_people(ctx, days) if staff_state.state == "live" else {}
        eps_by_room = {r.name: r.alone_episodes for r in wired if r.state == "live"}
        late_names = [p["name"] for p in people.values() if p["late"]]
        agg_now = self._ix_agg(ctx, days)
        subs = {
            "alone": (R.alone_sub(eps_by_room, sorted(t for f in figs
                                                      for t in f.episode_times))
                      if rooms_state.state == "live" else None),
            "staffOnTime": (R.staff_sub(
                agg_now.on, agg_now.on + agg_now.late + agg_now.absent,
                late_names,
                next((p["late_min"] for p in people.values() if p["late"]), None)
                if len(late_names) == 1 else None)
                if staff_state.state == "live" else None),
            "pickups": (R.pickups_sub(
                agg_now.wrong_adult(), agg_now.late_pickups(),
                [_hm(self.clock.local(r.at)) for d in days
                 for r in self._ix_rows(ctx, d)
                 if r.kind == "pickup" and self._ix_is_late(ctx, d, r)])
                if pick_state.state == "live" else None),
        }
        measures, cur, bef = self._ix_measures(
            ctx, period, days, anchor, before, states, subs)
        by_key = {m.key: m for m in measures}
        wired_sup = S.SupervisionBlock(
            state=rooms_state.state, reason=rooms_state.reason,
            recorded_days=rooms_state.recorded_days,
            overall=S.Measure(value=cur.supervision(), unit="fraction",
                              n=rooms_state.recorded_days),
            vs_before=by_key["supervision"].usual,
            measured_seconds=(int(round(cur.measured_s))
                              if rooms_state.state == "live" else None),
            rooms=wired,
            comment=_wire_comment(R.supervision_comment(
                figs, cur.supervision())) if rooms_state.state == "live" else None)
        ratio_state = self._ix_ratio_state(
            ctx, rooms_state, wired,
            [d for d in days if d <= ctx.today and self._ix_day(ctx, d).rooms])
        ratio = S.RatioBlock(
            state=ratio_state[0], reason=ratio_state[1],
            reason_params=ratio_state[2],
            recorded_days=rooms_state.recorded_days,
            comment=_wire_comment(R.ratio_comment(figs))
            if ratio_state[0] == "live" else None)
        staff_block, _people = self._ix_staff_block(
            ctx, days, staff_state, by_key["staffOnTime"].usual)
        pickups = self._ix_pickups_block(ctx, days, pickups_block_state, anchor)
        hours = self._ix_hours(ctx, anchor)
        return S.Insights(
            period=period, from_date=first.isoformat(), to_date=anchor.isoformat(),
            generated_at=self._ix_inst(ctx.now), hours_from=_hm(hours.start),
            hours_to=_hm(hours.end), days=[d.isoformat() for d in days],
            targets=S.Targets(), measures=measures, supervision=wired_sup,
            heat=heat, ratio=ratio, occupancy=occupancy, alerts=alerts,
            staff=staff_block, pickups=pickups, live=self._ix_live())

    def _ix_ratio_state(self, ctx: _Ctx, rooms_state: S.Block, wired: list,
                        recorded_days: list[date] = ()):
        if rooms_state.state != "live":
            return rooms_state.state, rooms_state.reason, None
        first = self.room_store.first_sample_date()
        if first is None:
            return "noData", "samplesNotStarted", None
        if not any(r.below_ratio is not None for r in wired):
            since = self.clock.local_date(first)
            if not any(d.isoformat() >= since for d in recorded_days):
                return "noData", "samplesNotStarted", {"since": since}
            return "noData", "notEnoughRecorded", None
        return "live", None, None

    def _ix_is_late(self, ctx: _Ctx, d: date, row) -> bool:
        return (self._ix_late_observable(ctx, d)
                and self.clock.local_time(row.at) > self._ix_hours(ctx, d).end)

    # -- children -----------------------------------------------------------------

    def _ix_group_room(self, ctx: _Ctx, group: str | None):
        """A child's filed group, as a room (id, name) when a room carries it."""
        if not group:
            return None, None
        for room in ctx.rooms:
            if room.name.strip().lower() == group.strip().lower():
                return room.id, room.name
        return None, group

    def _ix_child_groups(self, ctx: _Ctx) -> dict:
        if ctx.groups is None:
            ctx.groups = ({p.id: self._specific_group_of(p)
                           for p in self.gallery.people()}
                          if self.gallery is not None else {})
        return ctx.groups

    def _ix_children_on(self, ctx: _Ctx, d: date) -> dict:
        hit = ctx.kids.get(d)
        if hit is not None:
            return hit
        iso = d.isoformat()
        out: dict = {}
        for p in self.gallery.people():
            if p.type != "Child" or not p.photo_on_file:
                continue
            if (p.created_at is not None
                    and self.clock.local_date(p.created_at) > iso):
                continue
            out[p.id] = (p.name, self._specific_group_of(p))
        if d < ctx.today and self.ledger is not None:
            seen = {r.child_id for r in self._ix_rows(ctx, d)
                    if r.kind == "arrival" and r.child_id}
            for gone in self.ledger.removed_expected_on(iso, seen):
                if gone.type == "Child" and gone.person_id not in out:
                    out[gone.person_id] = (gone.name,
                                           self._specific_group(gone.group))
        ctx.kids[d] = out
        return out

    def _ix_arrivals(self, ctx: _Ctx, d: date) -> dict:
        """child id -> first arrival (UTC) that day."""
        first: dict = {}
        for r in sorted(self._ix_rows(ctx, d), key=lambda r: r.at):
            if r.kind == "arrival" and r.child_id and r.child_id not in first:
                first[r.child_id] = r.at
        return first

    def _ix_children(self, ctx: _Ctx, days: list[date], weekly: bool,
                     occupancy: S.OccupancyBlock, rest: bool):
        """`(section, info for the rules)`."""
        none = dict(came=None, expected=None, attendance=None)
        if self.gallery is None:
            return S.ChildrenSection(state="unavailable", reason="recognitionOff",
                                     occupancy=occupancy), none
        if self.pickup_store is None or not ctx.arrival_door:
            return S.ChildrenSection(state="unavailable", reason="noArrivalDoor",
                                     occupancy=occupancy), none
        if rest or not days:
            return S.ChildrenSection(state="noData", reason="restDay",
                                     recorded_days=0, occupancy=occupancy), none
        recorded = [d for d in days if d <= ctx.today
                    and self._ix_arrivals(ctx, d)]
        if not recorded:
            return S.ChildrenSection(state="noData", reason="noArrivalsRecorded",
                                     recorded_days=0, occupancy=occupancy), none
        arrivals = {d: self._ix_arrivals(ctx, d) for d in recorded}
        kids = {d: self._ix_children_on(ctx, d) for d in recorded}
        last = recorded[-1]
        slots_open = min(_minutes(self._ix_hours(ctx, d).start) for d in days)
        slots_close = max(_minutes(self._ix_hours(ctx, d).end) for d in days)
        times = [self.clock.local(at) for d in recorded for at in arrivals[d].values()]
        mins = [t.hour * 60 + t.minute for t in times]
        if mins:
            slots_open, slots_close = (min(slots_open, min(mins)),
                                       max(slots_close, max(mins) + 1))
        slots = R.slot_labels(slots_open, slots_close)
        base = int(slots[0][:2]) * 60 + int(slots[0][3:])
        per_slot = [0] * len(slots)
        for m in mins:
            per_slot[(m - base) // 30] += 1
        common = dict(
            state="live", recorded_days=len(recorded),
            avg_arrival=_mean_hm(mins),
            first_arrival=(f"{min(mins) // 60:02d}:{min(mins) % 60:02d}"
                           if mins else None),
            arrival_slots=slots, arrivals=per_slot, occupancy=occupancy,
            peak_at_once=occupancy.peak)
        came_days = {d: len(arrivals[d]) for d in recorded}
        if not weekly:
            enrolled = kids[last]
            seen = set(arrivals[last])
            absent_ids = [pid for pid in enrolled if pid not in seen]
            rooms: dict = {}
            for pid, (_name, group) in enrolled.items():
                rid, rname = self._ix_group_room(ctx, group)
                row = rooms.setdefault((rid, rname), {"enrolled": 0, "came": 0,
                                                      "first": None})
                row["enrolled"] += 1
                if pid in seen:
                    row["came"] += 1
                    local = self.clock.local(arrivals[last][pid])
                    stamp = local.hour * 60 + local.minute
                    row["first"] = stamp if row["first"] is None else min(row["first"], stamp)
            by_room = [S.ChildRoomRow(
                room_id=rid, room_name=rname, enrolled=v["enrolled"], came=v["came"],
                absent=v["enrolled"] - v["came"],
                first_in=(f"{v['first'] // 60:02d}:{v['first'] % 60:02d}"
                          if v["first"] is not None else None))
                for (rid, rname), v in sorted(
                    rooms.items(), key=lambda kv: (kv[0][1] is None, kv[0][1] or ""))]
            absent_list = [S.ChildRef(
                person_id=pid, name=enrolled[pid][0],
                room_name=self._ix_group_room(ctx, enrolled[pid][1])[1])
                for pid in sorted(absent_ids, key=lambda p: enrolled[p][0].lower())]
            section = S.ChildrenSection(
                enrolled=len(enrolled), came=len(seen),
                absent=len(absent_ids), by_room=by_room, absent_list=absent_list,
                **common)
            return section, dict(came=len(seen), expected=len(enrolled),
                                 attendance=None)
        expected_days = sum(len(kids[d]) for d in recorded)
        came_child_days = sum(len(set(arrivals[d]) & set(kids[d])) for d in recorded)
        absent_by: dict = {}
        of_days: dict = {}
        for d in recorded:
            for pid in kids[d]:
                of_days[pid] = of_days.get(pid, 0) + 1
                if pid not in arrivals[d]:
                    absent_by[pid] = absent_by.get(pid, 0) + 1
        names = {}
        for d in recorded:
            for pid, (name, group) in kids[d].items():
                names[pid] = (name, group)
        ranked = sorted(absent_by, key=lambda p: (-absent_by[p], names[p][0].lower()))
        shown = ranked[:MOST_ABSENT_CAP]
        gallery = {p.id: p for p in self.gallery.people()}
        first, final = days[0].isoformat(), days[-1].isoformat()
        joined = sum(1 for p in gallery.values()
                     if p.type == "Child" and p.created_at is not None
                     and first <= self.clock.local_date(p.created_at) <= final)
        attendance = (_frac(came_child_days / expected_days)
                      if expected_days > 0 else None)
        section = S.ChildrenSection(
            enrolled=len(kids[last]), came=len(
                {pid for d in recorded for pid in arrivals[d]}),
            attendance=attendance, absent_days=expected_days - came_child_days,
            came_by_day=[(came_days[d] if d in came_days else None) for d in days],
            joined=joined,
            most_absent=[S.MostAbsent(
                person_id=pid, name=names[pid][0],
                room_name=self._ix_group_room(ctx, names[pid][1])[1],
                days_absent=absent_by[pid], of_days=of_days[pid])
                for pid in shown],
            more=max(0, len(ranked) - len(shown)), **common)
        return section, dict(came=came_child_days, expected=expected_days,
                             attendance=attendance)

    # -- pickups section ------------------------------------------------------------

    def _ix_pickup_exception(self, ctx: _Ctx, d: date, row) -> S.PickupException:
        late = self._ix_is_late(ctx, d, row)
        closing = self._ix_hours(ctx, d).end
        local = self.clock.local(row.at)
        return S.PickupException(
            id=row.id, at=self._ix_inst(row.at), day=d.isoformat(),
            child_name=row.child_name,
            room_name=self._ix_group_room(
                ctx, self._ix_child_groups(ctx).get(row.child_id))[1],
            adult_name=row.adult_name, relation=row.relation, result=row.result,
            reason=row.reason,
            reason_date=row.reason_date.isoformat() if row.reason_date else None,
            late=late,
            minutes_late=(max(0, (local.hour * 60 + local.minute)
                              - _minutes(closing)) if late else None),
            checked_by=row.checked_by, checked_at=self._ix_inst(row.checked_at))

    def _ix_pickups_section(self, ctx: _Ctx, days: list[date], state: S.Block,
                            weekly: bool):
        empty = S.Measure(value=None, unit="count")
        if state.state != "live":
            return S.PickupsSection(
                state=state.state, reason=state.reason,
                recorded_days=state.recorded_days, wrong_adult=empty,
                late=empty), {}
        agg = self._ix_agg(ctx, days)
        rows = [(d, r) for d in days if self._ix_day(ctx, d).pick
                for r in sorted(self._ix_rows(ctx, d), key=lambda r: r.at)
                if r.kind == "pickup"]
        auth = [r for _d, r in rows if r.result == "authorised"]
        # `home` and `adults` count every pickup row, not only authorised ones:
        # a child collected by an adult nobody could confirm still went home.
        home = {r.child_id for _d, r in rows if r.child_id}
        adults = {r.adult_id for _d, r in rows if r.adult_id}
        starts, counts = self._ix_bucket_counts(ctx, days, 30)
        busiest = max(range(len(counts)), key=lambda i: (counts[i], -i)) if counts else None
        relation: dict = {}
        for r in auth:
            relation[r.relation or None] = relation.get(r.relation or None, 0) + 1
        late = agg.late_pickups()
        exceptions = [self._ix_pickup_exception(ctx, d, r) for d, r in rows
                      if r.result != "authorised" or self._ix_is_late(ctx, d, r)
                      or r.reason]
        late_list = [e for e in exceptions if e.late]
        section = S.PickupsSection(
            state="live", recorded_days=state.recorded_days, home=len(home),
            adults=len(adults),
            by_face=sum(1 for _d, r in rows if r.sure and not r.checked),
            by_staff=sum(1 for _d, r in rows if r.checked),
            wrong_adult=S.Measure(value=agg.wrong_adult(), unit="count"),
            late=S.Measure(value=late, unit="count"),
            late_reason="pickupWindowEndsEarly" if late is None else None,
            reason_params=(self._ix_late_reason(ctx, days[0])
                           if late is None else None),
            busiest_slot=(starts[busiest] if busiest is not None
                          and counts[busiest] > 0 else None),
            busiest_count=(counts[busiest] if busiest is not None
                           and counts[busiest] > 0 else None),
            slot_starts=starts, by_slot=counts,
            by_relation=[S.RelationCount(relation=k, count=v) for k, v in sorted(
                relation.items(), key=lambda kv: (-kv[1], kv[0] or ""))],
            exceptions=exceptions, late_list=late_list if weekly else [])
        info = dict(
            home=len(home), pickups_rows=len(rows),
            unchecked=sum(1 for _d, r in rows
                          if r.result in ("notAuthorised", "notSure")
                          and not r.checked),
            permission=tuple(
                R.PermissionEnded(adult=r.adult_name or "", child=r.child_name)
                for _d, r in rows if r.reason == "permissionEnded"),
            late_at=[_hm(self.clock.local(r.at)) for d, r in rows
                     if self._ix_is_late(ctx, d, r)])
        return section, info

    # -- staff section --------------------------------------------------------------

    def _ix_staff_section(self, ctx: _Ctx, days: list[date], state: S.Block,
                          weekly: bool):
        if state.state != "live":
            return S.StaffSection(state=state.state, reason=state.reason,
                                  recorded_days=state.recorded_days), ()
        agg = self._ix_agg(ctx, days)
        people = self._ix_staff_people(ctx, days)
        figs = tuple(R.StaffFig(name=p["name"], late=p["late"], absent=p["absent"])
                     for p in people.values())
        came_in, came_out, hours_total = [], [], 0
        rows, week_rows = [], []
        if not weekly:
            d = days[0]
            roll = self._ix_roll(ctx, d)
            for e in self._ix_register(ctx, d).entries:
                word = self._ix_staff_status(ctx, d, e)
                who = roll.get(e.person_id)
                seconds = (int((e.last_seen - e.first_seen).total_seconds())
                           if e.first_seen and e.last_seen else None)
                if e.first_seen is not None:
                    t = self.clock.local(e.first_seen)
                    came_in.append(t.hour * 60 + t.minute)
                if e.last_seen is not None:
                    t = self.clock.local(e.last_seen)
                    came_out.append(t.hour * 60 + t.minute)
                hours_total += seconds or 0
                rows.append(S.StaffRow(
                    person_id=e.person_id, name=who.name if who else e.person_id,
                    team=who.group if who else None,
                    first_in=_hm(self.clock.local(e.first_seen)) if e.first_seen else None,
                    last_out=_hm(self.clock.local(e.last_seen)) if e.last_seen else None,
                    hours_seconds=seconds, status=word,
                    late_minutes=e.minutes_late if word == "late" else None))
            rows.sort(key=lambda r: r.name.lower())
        else:
            cells: dict = {}
            names: dict = {}
            for d in days:
                recorded = self._ix_day(ctx, d).staff
                roll = self._ix_roll(ctx, d) if recorded else {}
                for pid, who in roll.items():
                    names[pid] = (who.name, who.group)
                if not recorded:
                    continue
                for e in self._ix_register(ctx, d).entries:
                    seconds = (int((e.last_seen - e.first_seen).total_seconds())
                               if e.first_seen and e.last_seen else 0)
                    cells.setdefault(e.person_id, {})[d] = (
                        self._ix_staff_status(ctx, d, e),
                        _hm(self.clock.local(e.first_seen)) if e.first_seen else None,
                        seconds)
                    if e.first_seen is not None:
                        t = self.clock.local(e.first_seen)
                        came_in.append(t.hour * 60 + t.minute)
                    if e.last_seen is not None:
                        t = self.clock.local(e.last_seen)
                        came_out.append(t.hour * 60 + t.minute)
                    hours_total += seconds
            for pid, mine in cells.items():
                name, team = names.get(pid, (people.get(pid, {}).get("name", pid), None))
                row_cells = [S.StaffCell(
                    day=d.isoformat(),
                    status=mine[d][0] if d in mine else "notRecorded",
                    first_in=mine[d][1] if d in mine else None) for d in days]
                week_rows.append(S.StaffWeekRow(
                    person_id=pid, name=name, team=team, cells=row_cells,
                    hours_seconds=sum(v[2] for v in mine.values()),
                    late=sum(1 for v in mine.values() if v[0] == "late"),
                    absent=sum(1 for v in mine.values() if v[0] == "absent")))
            week_rows.sort(key=lambda r: r.name.lower())
        section = S.StaffSection(
            state="live", recorded_days=state.recorded_days,
            came=agg.on + agg.late, expected=agg.on + agg.late + agg.absent,
            on_time=agg.on, late=agg.late, absent=agg.absent, excused=agg.excused,
            avg_in=_mean_hm(came_in), avg_out=_mean_hm(came_out),
            total_hours_seconds=hours_total, rows=rows, week_rows=week_rows,
            days_expected=([(self._ix_day(ctx, d).on + self._ix_day(ctx, d).late
                              + self._ix_day(ctx, d).absent)
                            if self._ix_day(ctx, d).staff else None for d in days]
                           if weekly else []))
        return section, figs

    # -- danger areas ---------------------------------------------------------------

    def _ix_danger(self, ctx: _Ctx, days: list[date], weekly: bool,
                   rest: bool) -> S.DangerSection:
        if self.scenes is None or getattr(self, "zones_worker", None) is None:
            return S.DangerSection(state="unavailable", reason="zonesOff")
        if rest or not days:
            return S.DangerSection(state="noData", reason="restDay", recorded_days=0)
        zone_rows = (self.area_store.list(kind="zone", include_deleted=True)
                     if self.area_store is not None else [])
        zones = {a.id: a.name for a in zone_rows}
        # A zone only existed from the day it was drawn to the day it was
        # deleted; outside that it has no figure (null), never a measured 0.
        life = {a.id: (self.clock.local_date(a.created_at) if a.created_at else None,
                       self.clock.local_date(a.deleted_at) if a.deleted_at else None)
                for a in zone_rows}

        def existed(zid: str, d: date) -> bool:
            made, gone = life.get(zid, (None, None))
            iso = d.isoformat()
            return (made is None or made <= iso) and (gone is None or iso <= gone)
        start, _ = self._ix_bounds(days[0])
        _, end = self._ix_bounds(days[-1])
        span = max(1, (datetime.now(timezone.utc) - start).days + 2)
        scenes = [s for s in self.scenes.recent(since_days=span)
                  if start <= s.started_at < end]
        keep = {d.isoformat() for d in days}
        per: dict = {}
        for s in scenes:
            local = self.clock.local(s.started_at)
            if local.date().isoformat() not in keep:
                continue
            zid = s.zone_id or s.camera_id
            per.setdefault(zid, []).append(local)
        for zid in zones:
            if any(existed(zid, d) for d in days):
                per.setdefault(zid, [])
        seen = {t.date() for stamps in per.values() for t in stamps}
        proven = [d for d in days
                  if d <= ctx.today and (d in seen or self._ix_any_recorded(ctx, d))]
        if not proven:
            return S.DangerSection(state="noData", reason="notEnoughRecorded",
                                   recorded_days=0)
        areas = []
        for zid, stamps in sorted(per.items(), key=lambda kv: zones.get(kv[0], kv[0])):
            name = zones.get(zid) or self._place_name(zid)
            stamps.sort()
            by_day = []
            for d in days:
                if d not in proven or (zid in life and not existed(zid, d)):
                    by_day.append(None)
                else:
                    by_day.append(sum(1 for t in stamps if t.date() == d))
            areas.append(S.DangerArea(
                zone_id=zid, name=name,
                entries=sum(1 for t in stamps if t.date() in proven
                            and (zid not in life or existed(zid, t.date()))),
                times=([_hm(t) for t in stamps][:EXCEPTION_TIMES_CAP]
                       if not weekly else []),
                by_day=by_day if weekly else []))
        return S.DangerSection(state="live", recorded_days=len(proven), areas=areas)

    # -- events ---------------------------------------------------------------------

    def _ix_events(self, ctx: _Ctx, days: list[date], items: list,
                   state: S.Block) -> S.EventsSection:
        if state.state != "live":
            return S.EventsSection(state=state.state, reason=state.reason,
                                   recorded_days=state.recorded_days)
        ans = self._ix_answers(items)
        slow = ans["slowest"]
        ordered = sorted(items, key=lambda i: (i.raised_at.utc, i.id))
        by_day = []
        for d in days:
            mine = [i for i in items if self.clock.local_date(i.raised_at.utc)
                    == d.isoformat() and i.acknowledged is not None
                    and i.kind != "rollCall"]
            by_day.append(round(sum(i.acknowledged.seconds for i in mine) / len(mine))
                          if mine else None)
        return S.EventsSection(
            state="live", recorded_days=state.recorded_days,
            items=[S.ReportEvent(
                id=i.id, at=i.raised_at,
                day=self.clock.local_date(i.raised_at.utc), kind=i.kind,
                status=i.status, place_name=i.place_name,
                acknowledged_by=i.acknowledged.by if i.acknowledged else None,
                seconds=i.acknowledged.seconds if i.acknowledged else None,
                note=i.note.text if i.note else None) for i in ordered],
            total=ans["total"], answered=ans["answered"], open=ans["open"],
            average_seconds=ans["avg"],
            slowest_seconds=slow.acknowledged.seconds if slow else None,
            by_day_average_seconds=by_day)

    def _ix_outages(self, ctx: _Ctx, days: list[date]) -> tuple:
        """Camera outages, cut to the report's days and the nursery hours, so
        the minutes and the clock time describe the days the report is about."""
        if self.alerts_store is None or not days:
            return ()
        windows = []
        for d in days:
            day_start, _ = self._ix_bounds(d)
            hours = self._ix_hours(ctx, d)
            lo = day_start + timedelta(hours=hours.start.hour,
                                       minutes=hours.start.minute)
            hi = min(day_start + timedelta(hours=hours.end.hour,
                                           minutes=hours.end.minute), ctx.now)
            if hi > lo:
                windows.append((lo, hi))
        out = []
        for o in ctx.outages():
            stop = o.ended_at or ctx.now
            seconds, first = 0.0, None
            for lo, hi in windows:
                a, b = max(o.since, lo), min(stop, hi)
                if b > a:
                    seconds += (b - a).total_seconds()
                    first = a if first is None else min(first, a)
            if first is None:
                continue
            out.append(R.Outage(
                place=self._place_name(o.camera_id),
                start=_hm(self.clock.local(first)),
                minutes=max(0, int(seconds // 60)),
                open=o.ended_at is None))
        return tuple(out)

    # -- reports --------------------------------------------------------------------

    def _ix_final(self, ctx: _Ctx, kind: str, start: date) -> bool:
        daily, weekly = self._ix_site_times()
        return alert_events.report_ready(
            kind, start, self._ix_site_now(ctx), daily, weekly,
            self._ix_hours(ctx, ctx.today).working_days)

    @staticmethod
    def _ix_sources(rooms: S.Block, staff: S.Block, children, pickups) -> list:
        out = []
        if rooms.state == "live":
            out.append("rooms")
        if staff.state == "live":
            out.append("staff")
        if children.state == "live":
            out.append("arrival")
        if pickups.state == "live":
            out.append("pickup")
        return out

    def _ix_report(self, ctx: _Ctx, kind: str, days: list[date], first: date,
                   last: date, before_days: list[date], anchor: date):
        weekly = kind == "weekly"
        rest = R.no_working_days(self._ix_hours(ctx, anchor).working_days)
        period = "week" if weekly else "today"
        rooms_state = self._ix_rooms_state(ctx, days, rest)
        staff_state = self._ix_staff_state(ctx, days, rest)
        pick_state = self._ix_pickup_state(ctx, days, rest)
        alert_state = self._ix_alerts_state(ctx, days, rest)
        wired, figs = (self._ix_rooms(
            ctx, days, stop_day=days[-1] if days else None,
            times_day=days[0] if (days and not weekly) else None)
            if rooms_state.state == "live" else ([], []))
        heat, slot_minutes, total_min = self._ix_heat(
            ctx, days, rooms_state, figs, "week" if weekly else "today")
        occupancy = self._ix_occupancy(ctx, days, rooms_state, figs)
        alerts, items, ans = self._ix_alerts_block(ctx, days, alert_state)
        children, kid = self._ix_children(ctx, days, weekly, occupancy, rest)
        pickups, pinfo = self._ix_pickups_section(ctx, days, pick_state, weekly)
        staff, staff_figs = self._ix_staff_section(ctx, days, staff_state, weekly)
        danger = self._ix_danger(ctx, days, weekly, rest)
        alert_events_block = self._ix_events(ctx, days, items, alert_state)
        states = {
            "supervision": (rooms_state.state, rooms_state.reason,
                            rooms_state.recorded_days),
            "alone": (rooms_state.state, rooms_state.reason,
                      rooms_state.recorded_days),
            "staffOnTime": (staff_state.state, staff_state.reason,
                            staff_state.recorded_days),
            "pickups": (pick_state.state, pick_state.reason,
                        pick_state.recorded_days)}
        agg_now = self._ix_agg(ctx, days)
        eps_by_room = {r.name: r.alone_episodes for r in wired if r.state == "live"}
        late_names = [s.name for s in staff_figs if s.late]
        late_min = None
        if not weekly and len(late_names) == 1 and staff.rows:
            late_min = next((r.late_minutes for r in staff.rows
                             if r.status == "late"), None)
        subs = {
            "alone": (R.alone_sub(eps_by_room, sorted(t for f in figs for t in f.episode_times)
                                  if not weekly else None)
                      if rooms_state.state == "live" else None),
            "staffOnTime": (R.staff_sub(
                agg_now.on, agg_now.on + agg_now.late + agg_now.absent,
                late_names, late_min) if staff_state.state == "live" else None),
            "pickups": (R.pickups_sub(
                agg_now.wrong_adult(), agg_now.late_pickups(),
                pinfo.get("late_at", ())) if pick_state.state == "live" else None),
        }
        measures, cur, bef = self._ix_measures(
            ctx, period, days, anchor, before_days, states, subs,
            with_before=weekly)
        by_key = {m.key: m for m in measures}
        met, of = self._ix_met(measures)
        before_met = before_of = None
        if weekly:
            before_measures = []
            for key in ("supervision", "alone", "staffOnTime", "pickups"):
                tgt = self._ix_target(key, "week", bef)
                v = bef.values()[key]
                if tgt is not None and tgt.met is not None and v is not None:
                    before_measures.append(tgt.met)
            before_of = len(before_measures)
            before_met = sum(1 for m in before_measures if m)
            if not before_of:
                before_met = before_of = None
        slow = ans.get("slowest") if ans else None
        figures = R.Figures(
            supervised=cur.supervision(), supervised_before=bef.supervision(),
            rooms=tuple(figs), alone_minutes=cur.alone_min(),
            alone_seconds=(cur.alone_s if cur.rooms_days else None),
            alone_episodes=(cur.eps if cur.rooms_days else None),
            heat_slots=tuple(heat.slots), heat_minutes=tuple(slot_minutes),
            incidents_total=ans["total"] if ans else None,
            incidents_answered=ans["answered"] if ans else None,
            incidents_open=ans["open"] if ans else None,
            avg_response_seconds=ans["avg"] if ans else None,
            slowest=(R.Slowest(slow.acknowledged.seconds,
                               self.clock.local_date(slow.raised_at.utc),
                               slow.place_name) if slow else None),
            staff_on_time=cur.staff_on_time(),
            staff_on_time_before=bef.staff_on_time(), staff=tuple(staff_figs),
            pickups_total=(pinfo.get("pickups_rows") if weekly else pinfo.get("home")),
            home=pinfo.get("home"), wrong_adult=cur.wrong_adult(),
            late_pickups=cur.late_pickups(),
            pickups_unchecked=pinfo.get("unchecked"),
            permission_ended=pinfo.get("permission", ()),
            attendance=kid.get("attendance"), came=kid.get("came"),
            expected=kid.get("expected"),
            outages=self._ix_outages(ctx, days),
            targets_met=met if of else None, targets_of=of if of else None,
            targets_met_before=before_met)
        return dict(
            rest=rest, rooms_state=rooms_state, wired=wired, figs=figs, heat=heat,
            children=children, pickups=pickups, staff=staff, danger=danger,
            events=alert_events_block, measures=measures, by_key=by_key,
            figures=figures, met=met, of=of, before_met=before_met,
            before_of=before_of, cur=cur, bef=bef, staff_state=staff_state,
            pick_state=pick_state, items=items, ans=ans)

    def _ix_base(self, ctx: _Ctx, kind: str, first: date, last: date,
                 days: list[date], parts: dict, summary: list, follow: list,
                 compared) -> dict:
        daily_time, weekly_time = self._ix_site_times()
        start_for_final = first
        work = self._ix_hours(ctx, ctx.today).working_days
        ref_day = first
        hours = self._ix_hours(ctx, days[0] if days else first)
        sources = self._ix_sources(parts["rooms_state"], parts["staff_state"],
                                   parts["children"], parts["pick_state"])
        name = self._site_name()
        return dict(
            kind=kind, ref=R.report_ref(kind, name, ref_day, work),
            nursery_name=name, initials=R.initials(name),
            date_from=first.isoformat(), date_to=last.isoformat(),
            compared_with=compared, hours_from=_hm(hours.start),
            hours_to=_hm(hours.end),
            final=self._ix_final(ctx, kind, start_for_final),
            generated_at=self._ix_inst(ctx.now), sources=sources,
            days=[d.isoformat() for d in days], targets=S.Targets(),
            measures=parts["measures"], summary=[_comment(c) for c in summary],
            rooms=parts["wired"], rooms_state=parts["rooms_state"],
            heat=parts["heat"] if kind == "weekly" else None,
            children=parts["children"], pickups=parts["pickups"],
            staff=parts["staff"], danger=parts["danger"], events=parts["events"],
            follow_ups=[S.FollowUp(action=_comment(f.action),
                                   why=_comment(f.why) if f.why else None)
                        for f in follow])

    def daily_report(self, on: str | None, actor: str) -> S.DailyReport:
        self._ix_guard()
        ctx = _Ctx(self)
        day = self._ix_anchor(ctx, on)
        # Audit first: the entry is written before the body is built. No name.
        self._log(actor, "report.view", f"daily {day.isoformat()}", "")
        days = self._ix_nursery_days(ctx, day, day)
        parts = self._ix_report(ctx, "daily", days, day, day, [], day)
        usual = self._ix_usual_for_summary(parts["by_key"])
        summary = R.day_summary(parts["figures"], usual)
        follow = R.follow_ups(parts["figures"], "daily")
        base = self._ix_base(ctx, "daily", day, day, days, parts, summary,
                             follow, None)
        start, end = self._ix_bounds(day)
        hours = self._ix_hours(ctx, day)
        stamp = lambda t: start + timedelta(hours=t.hour, minutes=t.minute)   # noqa: E731
        timelines = []
        if self.room_store is not None and days:
            for room in ctx.rooms:
                if not self._ix_room_on(room, day):
                    continue
                timelines.append(S.RoomTimeline(
                    room_id=room.id, name=room.name,
                    segments=self._wire_segments(room.id, start, end, ctx.now)))
        return S.DailyReport(
            timeline_from=self._ix_inst(stamp(hours.start)),
            timeline_to=self._ix_inst(stamp(hours.end)),
            timelines=timelines, **base)

    @staticmethod
    def _ix_usual_for_summary(by_key: dict) -> R.UsualResult:
        u = by_key["supervision"].usual
        return R.UsualResult(u.state, u.usual, u.diff)

    def weekly_report(self, start_text: str | None, actor: str) -> S.WeeklyReport:
        self._ix_guard()
        ctx = _Ctx(self)
        work = self._ix_hours(ctx, ctx.today).working_days
        if start_text:
            try:
                start = date.fromisoformat(start_text)
            except ValueError:
                raise ValueError("from must be written YYYY-MM-DD") from None
            if start > ctx.today:
                raise ValueError("from must not be in the future")
            if not R.is_week_start(start, work):
                right = R.week_start_on_or_before(start, work)
                raise ValueError(
                    f"{start.isoformat()} does not start a working week; the "
                    f"week that holds it starts on {right.isoformat()}")
        else:
            start = R.default_weekly_start(ctx.today, work)
        self._log(actor, "report.view", f"weekly {start.isoformat()}", "")
        end = start + timedelta(days=6)
        days = self._ix_nursery_days(ctx, start, end)
        before_start = R.previous_week_start(start)
        before_days = self._ix_nursery_days(
            ctx, before_start, before_start + timedelta(days=6))
        elapsed = sum(1 for d in days if d <= ctx.today)
        if elapsed < len(days):
            # The week is not over: compare with as many days of the earlier one.
            before_days = before_days[:elapsed]
        parts = self._ix_report(ctx, "weekly", days, start, end, before_days,
                                start)
        has_before = any(v is not None
                         for v in parts["bef"].values().values())
        compared = ((before_start.isoformat(),
                     (before_start + timedelta(days=6)).isoformat())
                    if has_before else None)
        usual = self._ix_usual_for_summary(parts["by_key"])
        fig = parts["figures"]
        summary = R.week_summary(fig, usual, parts["bef"].supervision())
        follow = R.follow_ups(fig, "weekly")
        base = self._ix_base(ctx, "weekly", start, end, days, parts, summary,
                             follow, compared)
        day_rows = [self._ix_day_row(ctx, i, d, parts) for i, d in enumerate(days)]
        week_row = self._ix_week_row(ctx, parts, days)
        return S.WeeklyReport(
            targets_met=S.TargetsMet(
                met=parts["met"], of=parts["of"], before_met=parts["before_met"],
                before_of=parts["before_of"]),
            day_rows=day_rows, week_row=week_row,
            went_well=[_comment(c) for c in R.went_well(fig)],
            needs_attention=[_comment(c) for c in R.needs_attention(fig)],
            **base)

    def _ix_danger_on(self, ctx: _Ctx, parts: dict, i: int, d: date) -> int | None:
        danger = parts["danger"]
        if danger.state != "live" or d > ctx.today:
            return None
        seen = [a.by_day[i] for a in danger.areas
                if i < len(a.by_day) and a.by_day[i] is not None]
        return sum(seen) if seen else None

    def _ix_day_row(self, ctx: _Ctx, i: int, d: date, parts: dict) -> S.DayRow:
        one = self._ix_agg(ctx, [d])
        children = parts["children"]
        came = (children.came_by_day[i]
                if children.state == "live" and i < len(children.came_by_day)
                else None)
        return S.DayRow(
            date=d.isoformat(), children_came=came,
            supervised=one.supervision(), alone_minutes=one.alone_min(),
            alone_episodes=one.eps if one.rooms_days else None,
            danger_entries=self._ix_danger_on(ctx, parts, i, d),
            staff_on_time=one.staff_on_time(), pickups=one.pickups(),
            late_pickups=one.late_pickups())

    def _ix_week_row(self, ctx: _Ctx, parts: dict, days: list[date]) -> S.DayRow:
        cur = parts["cur"]
        danger = [self._ix_danger_on(ctx, parts, i, d) for i, d in enumerate(days)]
        have = [v for v in danger if v is not None]
        return S.DayRow(
            date=None, children_came=parts["children"].came,
            supervised=cur.supervision(), alone_minutes=cur.alone_min(),
            alone_episodes=cur.eps if cur.rooms_days else None,
            danger_entries=sum(have) if have else None,
            staff_on_time=cur.staff_on_time(), pickups=cur.pickups(),
            late_pickups=cur.late_pickups())

    # -- the list ---------------------------------------------------------------------

    def _ix_any_recorded(self, ctx: _Ctx, d: date) -> bool:
        one = self._ix_day(ctx, d)
        return one.rooms or one.staff or one.pick or bool(
            self.pickup_store is not None and any(
                r.kind == "arrival" for r in self._ix_rows(ctx, d)))

    def _ix_notice(self, ctx: _Ctx, kind: str, start: date, final: bool,
                   ready_at) -> tuple[str, datetime | None]:
        if not final:
            return "notDue", None
        store = self.alerts_store
        key = f"report:{kind}:{start.isoformat()}"
        rows = []
        if store is not None:
            try:
                rows = store.outcomes_of(key)
            except Exception:                              # noqa: BLE001
                log.exception("the report notice log could not be read")
        if rows:
            stamps = [w for _o, w in rows if w is not None]
            when = max(stamps) if stamps else None
            outcomes = [o for o, _w in rows]
            if "sent" in outcomes:
                return "sent", when
            if all(o == "failed" for o in outcomes):
                return "failed", when
            if all(o == "skipped" for o in outcomes):
                return "skipped", when
            if "failed" in outcomes:
                return "failed", when
            if "queued" in outcomes or "skipped" not in outcomes:
                # Still waiting to be sent: not a skip, and not yet an answer.
                return "notRecorded", when
            return "skipped", when
        if store is None:
            return "notRecorded", None
        rule = store.rules().get("report")
        if rule is None or not (rule.email or rule.push):
            return "sendingOff", None
        try:
            recipients = [r for r in store.recipients() if r.enabled]
        except Exception:                                  # noqa: BLE001
            recipients = []
        if not recipients:
            return "noRecipients", None
        return "notRecorded", None

    def report_list(self, kind: str | None = None, limit: int = 14) -> S.ReportList:
        self._ix_guard()
        if kind not in (None, "daily", "weekly"):
            raise ValueError("kind is daily or weekly")
        if not 1 <= limit <= 60:
            raise ValueError("limit is between 1 and 60")
        ctx = _Ctx(self)
        daily_text, weekly_text = self._ix_site_times()
        work = self._ix_hours(ctx, ctx.today).working_days
        items: list[S.ReportListItem] = []

        def ready(kind_: str, start: date) -> datetime | None:
            if kind_ == "daily":
                at = datetime.combine(start, _time_of(daily_text, DEFAULT_DAILY_TIME))
            else:
                day = start + timedelta(days=7)
                if not work:
                    return None
                while day.weekday() not in work:
                    day += timedelta(days=1)
                at = datetime.combine(day, _time_of(weekly_text, DEFAULT_WEEKLY_TIME))
            utc = at - timedelta(minutes=self.clock.offset_minutes(
                datetime(at.year, at.month, at.day, tzinfo=timezone.utc)))
            return utc.replace(tzinfo=timezone.utc)

        def item(kind_: str, start: date, end: date) -> S.ReportListItem:
            final = self._ix_final(ctx, kind_, start)
            at = ready(kind_, start)
            notice, notice_at = self._ix_notice(ctx, kind_, start, final, at)
            return S.ReportListItem(
                kind=kind_, date_from=start.isoformat(), date_to=end.isoformat(),
                ref=R.report_ref(kind_, self._site_name(), start, work),
                final=final, ready_at=self._ix_inst(at),
                notice=notice, notice_at=self._ix_inst(notice_at))

        if kind in (None, "daily"):
            found = 0
            day = ctx.today
            for back in range(LIST_SCAN_DAYS):
                day = ctx.today - timedelta(days=back)
                if found >= limit:
                    break
                if back == 0 or (day.weekday() in self._ix_hours(ctx, day).working_days
                                 and self._ix_any_recorded(ctx, day)):
                    items.append(item("daily", day, day))
                    found += 1
        if kind in (None, "weekly"):
            found = 0
            start = R.week_start_on_or_before(ctx.today, work)
            for back in range(0, LIST_SCAN_DAYS // 7 + 1):
                week = start - timedelta(days=7 * back)
                if found >= limit:
                    break
                days = self._ix_nursery_days(ctx, week, week + timedelta(days=6))
                if back == 0 or any(self._ix_any_recorded(ctx, d) for d in days):
                    items.append(item("weekly", week, week + timedelta(days=6)))
                    found += 1
        items.sort(key=lambda i: (i.date_to, i.kind == "weekly"), reverse=True)
        return S.ReportList(items=items, daily_time=daily_text,
                            weekly_time=weekly_text)


def _comment(value) -> S.Comment:
    return S.Comment(key=value.key, params=dict(value.params))


def _wire_comment(value) -> S.Comment | None:
    return None if value is None else _comment(value)
