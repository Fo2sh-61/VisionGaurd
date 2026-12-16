"""What happened, as a message may say it - and nothing else.

An `AlertEvent` is the only thing the sender ever reads, and the catalogue
builds every word of every message from one. So the event's shape is where
"nothing about a minor leaves the building" is enforced (constitution IV,
spec P9-FR-008): `facts` accepts a short, fixed vocabulary, and a key outside
it is refused when the event is made. There is no field a student's name, a
face, a snapshot or a file path could travel in. Plate text and a staff
member's name are facts and are allowed by name.

Each event also carries the key the delivery log files it under. The log is
the ledger: an event whose key already has rows is not sent again, which is
what makes a restart harmless.

This module also holds the two rules that more than one caller needs - which
cameras have been dark long enough to say so, and which days are school
days - so that Home and the sender cannot disagree about either.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from types import MappingProxyType
from typing import Any, Mapping

#: The kinds an administrator can switch a channel on for. The last three
#: are the nursery rooms (spec 038): children alone, no teacher confirmed, and
#: more children than the target per teacher. The last two are the pickup
#: doors: a child with an adult who is not allowed to collect them, and a door
#: read the system could not settle. Neither carries a name.
KINDS: tuple[str, ...] = ("weapon", "intrusion", "vehicles", "camera",
                          "attendance", "station", "roomAlone",
                          "roomUnconfirmed", "roomRatio",
                          "pickupNotAllowed", "pickupNotSure", "report")

#: The channels that leave the building. In-app is not one: it is Home's list.
#: WhatsApp and SMS were removed on 11 Sep 2026. Push - a notification on a
#: registered phone - joined email with spec 020.
CHANNELS: tuple[str, ...] = ("email", "push")

#: Why a gate pass is an alert, as `VehicleStore` decides it.
GATE_REASONS: tuple[str, ...] = ("blacklist", "unknown", "expired")

#: Every fact a message may carry. Adding one here is adding something that
#: leaves the site: it needs a reason in the spec, not just a use.
ALLOWED_FACTS: frozenset[str] = frozenset({
    "confidence",   # 0..1 - the knife model's, or the plate reader's
    "verdict",      # confirmed | dismissed
    "reviewer",     # the staff account that decided
    "plate",        # plate text as displayed; a plate is not a person
    "gate",         # gate number
    "reason",       # blacklist | unknown | expired
    "weak_read",    # the plate reader was not sure of its reading
    "since",        # when an entry or an outage began
    "station",      # a work station's name (the area, not a detection)
    "assignee",     # the person a station is assigned to - an assignment, never
                    # a recognition; absent when the station has none
    "limit",        # minutes a station may be left empty
    "room",         # a room's name (a place, never a child)
})

#: What a phone notification may say (spec 020, P9-FR-102), narrower than
#: `ALLOWED_FACTS`: which kind of thing, on which camera, at what site time.
#: Never a name, a face, a picture, a plate, a confidence or a reviewer - it
#: is shown on a lock screen. `catalogue.build_push` uses these and no other.
PUSH_FACTS: tuple[str, ...] = ("kind", "camera", "time")


@dataclass(frozen=True)
class GroupCount:
    """One group's line in the noon report. A group, never a person."""

    name: str
    present: int
    late: int
    absent: int


@dataclass(frozen=True, eq=False)
class AlertEvent:
    """One thing that happened, in the only terms a message may use.

    `camera_name` is empty when the event is made - on a camera thread, where
    nothing but the id is at hand - and filled by the sender thread.
    `groups` is the report's counts; `None` means attendance is not being
    recorded, so there are no counts to send.
    """

    kind: str
    template: str
    event_key: str
    at: datetime
    camera_id: str | None = None
    camera_name: str | None = None
    facts: Mapping[str, Any] = field(default_factory=dict)
    groups: tuple[GroupCount, ...] | None = ()
    recipient_id: str | None = None
    #: The courier channels THIS event goes to, when the thing that raised it
    #: carries its own choice (a zone's or a station's Notify ticks). `None`
    #: means the kind's rule in Settings decides, as it always did. In-app is
    #: not a courier: Home reads that tick from the area itself.
    channels: frozenset[str] | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS and self.kind != "test":
            raise ValueError(f"unknown alert kind {self.kind!r}")
        stray = sorted(set(self.facts) - ALLOWED_FACTS)
        if stray:
            raise ValueError(
                f"facts {stray} are not allowed in a message; only "
                f"{sorted(ALLOWED_FACTS)} may leave the site")
        # Read-only from here on, so nothing can add a key after the check.
        object.__setattr__(self, "facts", MappingProxyType(dict(self.facts)))
        if self.groups is not None:
            object.__setattr__(self, "groups", tuple(self.groups))
        if self.channels is not None:
            object.__setattr__(self, "channels", frozenset(self.channels))


def stamp(when: datetime) -> str:
    """An instant as a compact UTC stamp: no colons, so keys split cleanly."""
    if when.tzinfo is not None:
        when = when.astimezone(timezone.utc)
    return when.strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------
# one constructor per event, so a key is spelled in exactly one place
# ---------------------------------------------------------------------------

def weapon_opened(scene_id: str, camera_id: str, at: datetime,
                  confidence: float) -> AlertEvent:
    return AlertEvent(
        kind="weapon", template="weapon.opened",
        event_key=f"weapon:{scene_id}:opened", at=at, camera_id=camera_id,
        facts={"confidence": float(confidence)},
    )


def weapon_verdict(scene_id: str, camera_id: str, at: datetime, verdict: str,
                   reviewer: str, since: datetime | None = None) -> AlertEvent:
    if verdict not in ("confirmed", "dismissed"):
        raise ValueError(f"a verdict is confirmed or dismissed, not {verdict!r}")
    facts: dict[str, Any] = {"verdict": verdict, "reviewer": reviewer}
    if since is not None:
        facts["since"] = since
    return AlertEvent(
        kind="weapon", template=f"weapon.{verdict}",
        event_key=f"weapon:{scene_id}:verdict", at=at, camera_id=camera_id,
        facts=facts,
    )


def opening_key(verdict: AlertEvent) -> str:
    """The key of the "awaiting review" message a verdict follows."""
    return verdict.event_key.rsplit(":", 1)[0] + ":opened"


def intrusion_opened(scene_id: str, camera_id: str, at: datetime,
                     channels: frozenset[str] | None = None) -> AlertEvent:
    return AlertEvent(
        kind="intrusion", template="intrusion.opened",
        event_key=f"intrusion:{scene_id}", at=at, camera_id=camera_id,
        channels=channels,
    )


def station_absent(station_id: str, camera_id: str, at: datetime,
                   away_since: datetime, station: str, limit_minutes: int,
                   assignee: str | None = None,
                   channels: frozenset[str] | None = None) -> AlertEvent:
    """A work station has been empty longer than its limit.

    The key names the absence by when it began, so a repeat attempt for the
    same absence sends nothing. A restart in the middle of one starts a new
    absence with a restarted Away clock, which can alert again after another
    limit.
    """
    facts: dict[str, Any] = {"station": station, "limit": int(limit_minutes)}
    if assignee:
        facts["assignee"] = assignee
    return AlertEvent(
        kind="station", template="station.absent",
        event_key=f"station:{station_id}:{stamp(away_since)}", at=at,
        camera_id=camera_id, facts=facts, channels=channels,
    )


def room_alert(kind: str, room_id: str, camera_id: str, at: datetime,
               started: datetime, room: str,
               channels: frozenset[str] | None = None) -> AlertEvent:
    """A room episode: `alone`, `unconfirmed` or `ratio`.

    The only fact that leaves the box is the room's name. One key per episode,
    so a repeat attempt sends nothing.
    """
    if kind not in ("alone", "unconfirmed", "ratio"):
        raise ValueError(f"a room alert is alone, unconfirmed or ratio, not {kind!r}")
    name = "room" + kind.capitalize()
    return AlertEvent(
        kind=name, template=f"room.{kind}",
        event_key=f"room:{room_id}:{kind}:{stamp(started)}", at=at,
        camera_id=camera_id, facts={"room": room}, channels=channels,
    )


def pickup_alert(kind: str, row_id: str, camera_id: str, at: datetime,
                 channels: frozenset[str] | None = None) -> AlertEvent:
    """A pickup row that needs a teacher: `notAllowed` or `notSure`.

    No facts at all: the message says the door (the camera's name, filled in by
    the sender) and the time. A child's or an adult's name never leaves the
    building. One key per row, so a repeat attempt sends nothing.
    """
    if kind not in ("notAllowed", "notSure"):
        raise ValueError(f"a pickup alert is notAllowed or notSure, not {kind!r}")
    return AlertEvent(
        kind="pickup" + kind[0].upper() + kind[1:], template=f"pickup.{kind}",
        event_key=f"pickup:{row_id}:{kind}", at=at,
        camera_id=camera_id, facts={}, channels=channels,
    )


def gate_alert(pass_id: str, camera_id: str, at: datetime, plate: str,
               gate: int, reason: str, confidence: float,
               weak_read: bool) -> AlertEvent:
    if reason not in GATE_REASONS:
        raise ValueError(f"a gate alert is one of {GATE_REASONS}, not {reason!r}")
    return AlertEvent(
        kind="vehicles", template=f"vehicles.{reason}",
        event_key=f"vehicles:{pass_id}", at=at, camera_id=camera_id,
        facts={"plate": plate, "gate": int(gate), "reason": reason,
               "confidence": float(confidence), "weak_read": bool(weak_read)},
    )


def camera_down(camera_id: str, since: datetime) -> AlertEvent:
    return AlertEvent(
        kind="camera", template="camera.down",
        event_key=f"camera:{camera_id}:down:{stamp(since)}", at=since,
        camera_id=camera_id, facts={"since": since},
    )


def camera_up(camera_id: str, at: datetime) -> AlertEvent:
    return AlertEvent(
        kind="camera", template="camera.up",
        event_key=f"camera:{camera_id}:up:{stamp(at)}", at=at, camera_id=camera_id,
    )


def camera_item_id(camera_id: str, since: datetime) -> str:
    """Home's id for one outage. A new outage is a new item."""
    return f"camera:{camera_id}:{stamp(since)}"


def attendance_report(day: str, at: datetime,
                      groups: tuple[GroupCount, ...] | None) -> AlertEvent:
    return AlertEvent(
        kind="attendance", template="attendance.report",
        event_key=f"attendance:{day}", at=at, groups=groups,
    )


def daily_report_ready(day: str, at: datetime) -> AlertEvent:
    """The daily report for `day` can be read. Nothing but the date: no
    number, no name, no picture (spec 038 N5-FR-003)."""
    return AlertEvent(
        kind="report", template="report.daily",
        event_key=f"report:daily:{day}", at=at, groups=None,
    )


def weekly_report_ready(week_start: str, at: datetime) -> AlertEvent:
    """The weekly report of the working week starting `week_start` can be
    read. The date only, as for the daily one."""
    return AlertEvent(
        kind="report", template="report.weekly",
        event_key=f"report:weekly:{week_start}", at=at, groups=None,
    )


def test_message(recipient_id: str, at: datetime) -> AlertEvent:
    return AlertEvent(
        kind="test", template="test",
        event_key=f"test:{recipient_id}:{uuid.uuid4().hex}", at=at,
        recipient_id=recipient_id,
    )


# ---------------------------------------------------------------------------
# rules more than one caller needs
# ---------------------------------------------------------------------------

def offline_cameras(workers: Mapping[str, Any], now: datetime, minutes: float,
                    started_at: datetime) -> dict[str, datetime]:
    """Cameras showing NO SIGNAL for at least `minutes`, and since when.

    `status` is the camera's own word; anything but `ok` is dark. The outage
    is timed from the last frame that arrived - or from `started_at` when none
    has since the engine started - so `since` stays put while the camera stays
    dark. A `since` that moved would make every tick a new outage.
    """
    out: dict[str, datetime] = {}
    for camera_id, worker in workers.items():
        try:
            if worker.status == "ok":
                continue
            health = getattr(getattr(worker, "source", None), "health", None)
            last = getattr(health, "last_frame_at", None) or started_at
        except Exception:     # a worker being torn down mid-read is not an outage
            continue
        if (now - last).total_seconds() >= minutes * 60:
            out[camera_id] = last
    return out


def _term(term_from: str, term_to: str) -> tuple[date, date] | None:
    try:
        start = date.fromisoformat(str(term_from).strip()) if term_from else None
        end = date.fromisoformat(str(term_to).strip()) if term_to else None
    except ValueError:
        return None
    if start is None or end is None:
        return None
    return start, end


def report_state(day: date, term_from: str, term_to: str) -> str:
    """Why the noon report will or will not go out, in one word Settings words.

    `scheduled` | `no_term_dates` | `before_term` | `after_term`.
    """
    term = _term(term_from, term_to)
    if term is None:
        return "no_term_dates"
    if day < term[0]:
        return "before_term"
    if day > term[1]:
        return "after_term"
    return "scheduled"


def is_school_day(day: date, term_from: str, term_to: str,
                  working_days: frozenset[int]) -> bool:
    """One of the working days, inside the term. No term dates: no school day.

    The days are Settings' (`HoursConfig.working_days`), not a constant here.
    """
    return (report_state(day, term_from, term_to) == "scheduled"
            and day.weekday() in working_days)


def _clock_time(value: "time | str") -> time:
    if isinstance(value, time):
        return value
    hour, minute = str(value).split(":")[:2]
    return time(int(hour), int(minute))


def report_ready(kind: str, day: date, now_local: datetime,
                 daily_time: "time | str", weekly_time: "time | str",
                 working_days) -> bool:
    """Whether a report is final (spec 038 slice 5, contract section 2).

    One gate for the endpoints, the notice sender and the bell, so they cannot
    disagree. Pure: `now_local` is the site's wall clock, naive.

    - daily: a past date; or today, a working day, at or after `daily_time`.
    - weekly: `day` is the week's start; ready from `weekly_time` on the first
      working day on or after `day + 7`. No working day at all: never.
    """
    work = {d % 7 for d in working_days}
    today = now_local.date()
    if kind == "daily":
        if day < today:
            return True
        return (day == today and today.weekday() in work
                and now_local.time() >= _clock_time(daily_time))
    if kind == "weekly":
        if not work:
            return False
        ready = day + timedelta(days=7)
        while ready.weekday() not in work:
            ready += timedelta(days=1)
        return now_local >= datetime.combine(ready, _clock_time(weekly_time))
    raise ValueError(f"a report is daily or weekly, not {kind!r}")
