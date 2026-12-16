"""Rooms: what was drawn, what the room looked like, and what was typed.

A room is a floor drawn on one camera (spec 038, slice 2). Four tables:

- `room`: the drawn room and its settings. **Soft delete only**: a segment or
  an alert keeps the room's id, and the history still has to name it a month
  later.
- `room_segment`: one row per stretch of one state (`withTeacher`, `alone`,
  `cantConfirm`, `noOneSeen`, `notWatched`). Timelines, supervised time and
  history are one read over these rows. Time with no segment is *not
  measured*, never a state: a stopped engine writes nothing.
- `room_count`: the number a person typed ("children in the room"). A number
  and who typed it. Never a child.
- `room_alert`: one row per alert episode, with a unique key so an episode is
  alerted once.
- `room_sample`: about one row a minute per watched room, two numbers (children
  from .. to), the adults counted and whether the room was below its ratio.
  Occupancy and the true below-ratio share are read from it (slice 5). No row
  when the count is unknown: unknown is not 0.

**Nothing here can hold a child.** No name, no face, no picture, no id of a
body. The only person in these tables is the staff account that typed or drew.

**An open segment is confirmed, not assumed.** The worker refreshes
`checked_at` at most every `HEARTBEAT_SECONDS`. At start `close_orphans()` ends
every open row where it was last confirmed, so an engine that died does not
leave a room "with a teacher" for the whole outage.

Rows are never deleted. The copy of the pattern is `events/stations.py`.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from vg import db
from vg.areas import AreaError, parse_hhmm, validate_polygon

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS room (
    id                  TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    camera_id           TEXT NOT NULL,
    polygon             TEXT NOT NULL,          -- JSON [[x, y], ...], fractions
    places              INTEGER NOT NULL,
    target_ratio        INTEGER NOT NULL,
    hours_mode          TEXT NOT NULL,          -- working | custom
    hours_from          TEXT,
    hours_to            TEXT,
    alert_after_seconds REAL NOT NULL,
    notify_in_app       INTEGER NOT NULL DEFAULT 1,
    notify_email        INTEGER NOT NULL DEFAULT 0,
    paused              INTEGER NOT NULL DEFAULT 0,
    pause_reason        TEXT,
    paused_by           TEXT,
    paused_at           TEXT,
    ruler               TEXT,                   -- JSON [[foot_y, height, cm] x2]
    ruler_by            TEXT,
    ruler_at            TEXT,
    created_at          TEXT NOT NULL,
    created_by          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    deleted_at          TEXT,
    deleted_by          TEXT
);
CREATE INDEX IF NOT EXISTS idx_room_camera ON room(camera_id);

CREATE TABLE IF NOT EXISTS room_segment (
    id          TEXT PRIMARY KEY,
    room_id     TEXT NOT NULL,
    state       TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,                           -- NULL while open
    checked_at  TEXT NOT NULL                   -- last time the worker confirmed it
);
CREATE INDEX IF NOT EXISTS idx_room_segment ON room_segment(room_id, started_at);

CREATE TABLE IF NOT EXISTS room_count (
    id        TEXT PRIMARY KEY,
    room_id   TEXT NOT NULL,
    children  INTEGER NOT NULL,
    by_who    TEXT NOT NULL,
    at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_room_count ON room_count(room_id, at);

CREATE TABLE IF NOT EXISTS room_alert (
    id          TEXT PRIMARY KEY,
    room_id     TEXT NOT NULL,
    kind        TEXT NOT NULL,                  -- alone | unconfirmed | ratio
    started_at  TEXT NOT NULL,                  -- when the episode began
    raised_at   TEXT NOT NULL,
    ended_at    TEXT,
    alert_key   TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_room_alert ON room_alert(room_id, started_at);

CREATE TABLE IF NOT EXISTS room_sample (
    room_id      TEXT NOT NULL,
    at           TEXT NOT NULL,                 -- the UTC minute, seconds zero
    children_lo  INTEGER NOT NULL,
    children_hi  INTEGER NOT NULL,
    staff        INTEGER,                       -- adults the room counted; NULL = unknown
    low          INTEGER NOT NULL,              -- 1 = below its target ratio at that moment
    PRIMARY KEY (room_id, at)
);
CREATE INDEX IF NOT EXISTS idx_room_sample ON room_sample(room_id, at);
"""

STATES = ("withTeacher", "alone", "cantConfirm", "noOneSeen", "notWatched")
ALERT_KINDS = ("alone", "unconfirmed", "ratio")
HOURS_MODES = ("working", "custom")

#: How often an open segment's `checked_at` is refreshed at most.
HEARTBEAT_SECONDS = 10.0

NAME_MAX = 80
PLACES = (1, 60)
TARGET_RATIO = (1, 20)
ALERT_AFTER = (0.0, 600.0)
COUNT_MAX = 200
PAUSE_REASON_MAX = 200

#: A typed number counts as "today's" only the same site day; it greys after.
COUNT_STALE_MINUTES = 90


@dataclass(frozen=True)
class RoomRow:
    """One drawn room. Duck-typed for `areas.watching_at` (deleted, paused,
    hours_mode, hours_from, hours_to)."""

    id: str
    name: str
    camera_id: str
    polygon: tuple[tuple[float, float], ...]
    places: int = 12
    target_ratio: int = 6
    hours_mode: str = "working"
    hours_from: str | None = None
    hours_to: str | None = None
    alert_after_seconds: float = 30.0
    notify_in_app: bool = True
    notify_email: bool = False
    paused: bool = False
    pause_reason: str | None = None
    paused_by: str | None = None
    paused_at: datetime | None = None
    #: ((foot_y, height, cm), (foot_y, height, cm)), far first; None = no ruler.
    ruler: tuple[tuple[float, float, int], ...] | None = None
    ruler_by: str | None = None
    ruler_at: datetime | None = None
    created_at: datetime | None = None
    created_by: str = ""
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
    deleted_by: str | None = None

    @property
    def deleted(self) -> bool:
        return self.deleted_at is not None


@dataclass(frozen=True)
class SegmentRow:
    id: str
    room_id: str
    state: str
    started_at: datetime
    ended_at: datetime | None
    checked_at: datetime


@dataclass(frozen=True)
class CountRow:
    room_id: str
    children: int
    by_who: str
    at: datetime


@dataclass(frozen=True)
class AlertRow:
    id: str
    room_id: str
    kind: str
    started_at: datetime
    raised_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True)
class SampleRow:
    """One minute of one room: how many children (a range), how many adults,
    and whether it was below its ratio. Never a child."""

    room_id: str
    at: datetime
    children_lo: int
    children_hi: int
    staff: int | None
    low: bool


@dataclass(frozen=True)
class DayFigures:
    """One room's time in one window, from its segments."""

    with_teacher: float = 0.0
    alone: float = 0.0
    cant_confirm: float = 0.0
    no_one: float = 0.0
    not_watched: float = 0.0
    alone_episodes: int = 0

    @property
    def supervised(self) -> float | None:
        """withTeacher over (withTeacher + alone + cantConfirm); None when the
        room had none of those minutes."""
        base = self.with_teacher + self.alone + self.cant_confirm
        return (self.with_teacher / base) if base > 0 else None


class RoomStore:
    """Every room ever drawn, and everything that happened in it."""

    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        self._touched: dict[str, datetime] = {}
        #: Called after an episode's row is committed, with
        #: `(room_id, kind, started_at, at)`. Alert delivery sets it; it must
        #: only hand the event over.
        self.on_alert = None

    # -- the shape of a room ------------------------------------------------

    @staticmethod
    def check(room: RoomRow) -> RoomRow:
        """The room with its fields normalised, or `AreaError` in words."""
        name = (room.name or "").strip()
        if not name:
            raise AreaError("Give the room a name.")
        if len(name) > NAME_MAX:
            raise AreaError(f"The name can be at most {NAME_MAX} characters.")
        if not (room.camera_id or "").strip():
            raise AreaError("Choose a camera.")
        polygon = validate_polygon(room.polygon)
        if not PLACES[0] <= room.places <= PLACES[1]:
            raise AreaError(
                f"Places is how many children the room is made for, "
                f"from {PLACES[0]} to {PLACES[1]}.")
        if not TARGET_RATIO[0] <= room.target_ratio <= TARGET_RATIO[1]:
            raise AreaError(
                f"Children for each teacher is a number from "
                f"{TARGET_RATIO[0]} to {TARGET_RATIO[1]}.")
        after = room.alert_after_seconds
        if not (isinstance(after, (int, float)) and math.isfinite(after)
                and ALERT_AFTER[0] <= after <= ALERT_AFTER[1]):
            raise AreaError(
                f"The alert delay is a number of seconds from "
                f"{int(ALERT_AFTER[0])} to {int(ALERT_AFTER[1])}.")
        if room.hours_mode not in HOURS_MODES:
            raise AreaError(
                f"Watched hours for a room are one of: {', '.join(HOURS_MODES)}.")
        hours_from, hours_to = None, None
        if room.hours_mode == "custom":
            if not room.hours_from or not room.hours_to:
                raise AreaError("Custom hours need both a start and an end time.")
            start, end = parse_hhmm(room.hours_from), parse_hhmm(room.hours_to)
            if start == end:
                raise AreaError(
                    "The start and the end of the hours are the same time.")
            hours_from, hours_to = f"{start:%H:%M}", f"{end:%H:%M}"
        return replace(
            room, name=name, camera_id=room.camera_id.strip(),
            polygon=polygon, alert_after_seconds=float(after),
            hours_from=hours_from, hours_to=hours_to)

    # -- rooms --------------------------------------------------------------

    def create(self, room: RoomRow, actor: str,
               now: datetime | None = None) -> RoomRow:
        """Write a room that `check` already passed. Gives it an id."""
        now = now or datetime.now(timezone.utc)
        row = replace(room, id=uuid.uuid4().hex, created_at=now,
                      created_by=actor, updated_at=now)
        with self._lock:
            self._conn.execute(
                "INSERT INTO room (id, name, camera_id, polygon, places, "
                "target_ratio, hours_mode, hours_from, hours_to, "
                "alert_after_seconds, notify_in_app, notify_email, created_at, "
                "created_by, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (row.id, row.name, row.camera_id, json.dumps(row.polygon),
                 row.places, row.target_ratio, row.hours_mode, row.hours_from,
                 row.hours_to, row.alert_after_seconds,
                 int(row.notify_in_app), int(row.notify_email), _iso(now),
                 actor, _iso(now)))
            self._conn.commit()
        return row

    def update(self, room_id: str, now: datetime | None = None,
               **changes) -> RoomRow:
        """Change settings on a room. `check` the new row first."""
        row = replace(self._require(room_id), **changes,
                      updated_at=now or datetime.now(timezone.utc))
        with self._lock:
            self._conn.execute(
                "UPDATE room SET name = ?, camera_id = ?, polygon = ?, "
                "places = ?, target_ratio = ?, hours_mode = ?, hours_from = ?, "
                "hours_to = ?, alert_after_seconds = ?, notify_in_app = ?, "
                "notify_email = ?, updated_at = ? WHERE id = ?",
                (row.name, row.camera_id, json.dumps(row.polygon), row.places,
                 row.target_ratio, row.hours_mode, row.hours_from, row.hours_to,
                 row.alert_after_seconds, int(row.notify_in_app),
                 int(row.notify_email), _iso(row.updated_at), room_id))
            self._conn.commit()
        return row

    def set_paused(self, room_id: str, paused: bool, actor: str,
                   reason: str | None = None,
                   now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        with self._lock:
            self._conn.execute(
                "UPDATE room SET paused = ?, pause_reason = ?, paused_by = ?, "
                "paused_at = ?, updated_at = ? WHERE id = ?",
                (int(paused), reason if paused else None,
                 actor if paused else None, _iso(now) if paused else None,
                 _iso(now), room_id))
            self._conn.commit()

    def set_ruler(self, room_id: str, marks, actor: str,
                  now: datetime | None = None) -> None:
        """`marks` is ((foot_y, height, cm), (...)) or None to clear."""
        now = now or datetime.now(timezone.utc)
        with self._lock:
            self._conn.execute(
                "UPDATE room SET ruler = ?, ruler_by = ?, ruler_at = ?, "
                "updated_at = ? WHERE id = ?",
                (json.dumps(marks) if marks else None,
                 actor if marks else None, _iso(now) if marks else None,
                 _iso(now), room_id))
            self._conn.commit()

    def soft_delete(self, room_id: str, actor: str,
                    now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        with self._lock:
            self._conn.execute(
                "UPDATE room SET deleted_at = ?, deleted_by = ?, updated_at = ? "
                "WHERE id = ? AND deleted_at IS NULL",
                (_iso(now), actor, _iso(now), room_id))
            self._conn.commit()

    def get(self, room_id: str) -> RoomRow | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM room WHERE id = ?", (room_id,)).fetchone()
        return _to_room(row) if row else None

    def _require(self, room_id: str) -> RoomRow:
        row = self.get(room_id)
        if row is None:
            raise KeyError(room_id)
        return row

    def list(self, include_deleted: bool = False) -> list[RoomRow]:
        query = "SELECT * FROM room"
        if not include_deleted:
            query += " WHERE deleted_at IS NULL"
        with self._lock:
            rows = self._conn.execute(query + " ORDER BY created_at, id").fetchall()
        return [_to_room(r) for r in rows]

    # -- the typed number ---------------------------------------------------

    def add_count(self, room_id: str, children: int, by_who: str,
                  at: datetime) -> None:
        if not 0 <= int(children) <= COUNT_MAX:
            raise AreaError(
                f"The number of children is from 0 to {COUNT_MAX}.")
        with self._lock:
            self._conn.execute(
                "INSERT INTO room_count (id, room_id, children, by_who, at) "
                "VALUES (?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, room_id, int(children), by_who, _iso(at)))
            self._conn.commit()

    def latest_count(self, room_id: str,
                     since: datetime | None = None) -> CountRow | None:
        """The newest typed number, no older than `since` when given."""
        query = "SELECT * FROM room_count WHERE room_id = ?"
        params: list = [room_id]
        if since is not None:
            query += " AND at >= ?"
            params.append(_iso(since))
        with self._lock:
            row = self._conn.execute(
                query + " ORDER BY at DESC, rowid DESC LIMIT 1", params
            ).fetchone()
        if row is None:
            return None
        return CountRow(row["room_id"], row["children"], row["by_who"],
                        _parse(row["at"]))

    # -- segments -----------------------------------------------------------

    def change_state(self, room_id: str, state: str, at: datetime) -> None:
        """Close the open segment at `at` and open the next one."""
        if state not in STATES:
            raise ValueError(f"a state is one of {STATES}, not {state!r}")
        with self._lock:
            self._conn.execute(
                "UPDATE room_segment SET ended_at = ?, checked_at = ? "
                "WHERE room_id = ? AND ended_at IS NULL",
                (_iso(at), _iso(at), room_id))
            self._conn.execute(
                "INSERT INTO room_segment "
                "(id, room_id, state, started_at, checked_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, room_id, state, _iso(at), _iso(at)))
            self._conn.commit()
        self._touched[room_id] = at

    def close_open(self, room_id: str, at: datetime) -> None:
        """End a room's open segment (the room was deleted). Changes nothing
        when none is open."""
        with self._lock:
            self._conn.execute(
                "UPDATE room_segment SET ended_at = ?, checked_at = ? "
                "WHERE room_id = ? AND ended_at IS NULL",
                (_iso(at), _iso(at), room_id))
            self._conn.commit()
        self._touched.pop(room_id, None)

    def touch(self, room_id: str, at: datetime) -> bool:
        """The worker still sees this room's open segment. Written at most
        every `HEARTBEAT_SECONDS`; returns whether it wrote."""
        last = self._touched.get(room_id)
        if last is not None and (at - last).total_seconds() < HEARTBEAT_SECONDS:
            return False
        with self._lock:
            self._conn.execute(
                "UPDATE room_segment SET checked_at = ? "
                "WHERE room_id = ? AND ended_at IS NULL AND checked_at < ?",
                (_iso(at), room_id, _iso(at)))
            self._conn.commit()
        self._touched[room_id] = at
        return True

    def close_orphans(self) -> int:
        """End every open segment where it was last confirmed, and every open
        episode where it was raised. At start only."""
        with self._lock:
            cursor = self._conn.execute(
                "UPDATE room_segment SET ended_at = checked_at "
                "WHERE ended_at IS NULL")
            self._conn.execute(
                "UPDATE room_alert SET ended_at = raised_at "
                "WHERE ended_at IS NULL")
            self._conn.commit()
        self._touched.clear()
        return cursor.rowcount

    def segments(self, room_id: str, start: datetime,
                 end: datetime) -> list[SegmentRow]:
        """Segments that overlap [start, end), oldest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM room_segment WHERE room_id = ? "
                "AND started_at < ? AND (ended_at IS NULL OR ended_at > ?) "
                "ORDER BY started_at", (room_id, _iso(end), _iso(start))
            ).fetchall()
        return [SegmentRow(r["id"], r["room_id"], r["state"],
                           _parse(r["started_at"]), _parse(r["ended_at"]),
                           _parse(r["checked_at"])) for r in rows]

    @staticmethod
    def effective_end(seg: SegmentRow, until: datetime) -> datetime:
        """Where a segment really ended: its end, or, when still open, `until`
        while it was confirmed recently and its last confirmation otherwise
        (the engine may be down)."""
        if seg.ended_at is not None:
            return seg.ended_at
        if (until - seg.checked_at).total_seconds() <= 2 * HEARTBEAT_SECONDS:
            return until
        return seg.checked_at

    def figures(self, room_id: str, start: datetime, end: datetime,
                until: datetime) -> DayFigures:
        """The room's time in [start, min(end, until)), by state."""
        end = min(end, until)
        if end <= start:
            return DayFigures()
        totals = {s: 0.0 for s in STATES}
        episodes = 0
        for seg in self.segments(room_id, start, end):
            a = max(seg.started_at, start)
            b = min(self.effective_end(seg, until), end)
            if b <= a:
                continue
            totals[seg.state] += (b - a).total_seconds()
            if seg.state == "alone" and seg.started_at >= start:
                episodes += 1
        return DayFigures(
            with_teacher=totals["withTeacher"], alone=totals["alone"],
            cant_confirm=totals["cantConfirm"], no_one=totals["noOneSeen"],
            not_watched=totals["notWatched"], alone_episodes=episodes)

    # -- alert episodes -----------------------------------------------------

    def raise_alert(self, room_id: str, kind: str, started_at: datetime,
                    at: datetime) -> str | None:
        """Record one episode, once. None when it was already recorded. The
        hook runs after the commit: a failing hook costs a message, never the
        record."""
        if kind not in ALERT_KINDS:
            raise ValueError(f"an alert is one of {ALERT_KINDS}, not {kind!r}")
        alert_id = uuid.uuid4().hex
        key = f"room:{room_id}:{kind}:{_iso(started_at)}"
        with self._lock:
            try:
                self._conn.execute(
                    "INSERT INTO room_alert (id, room_id, kind, started_at, "
                    "raised_at, alert_key) VALUES (?, ?, ?, ?, ?, ?)",
                    (alert_id, room_id, kind, _iso(started_at), _iso(at), key))
            except sqlite3.IntegrityError:
                self._conn.rollback()
                return None
            self._conn.commit()
        if self.on_alert is not None:
            try:
                self.on_alert(room_id, kind, started_at, at)
            except Exception:
                log.exception("room %s: the alert hook failed", room_id[:8])
        return alert_id

    def end_alert(self, room_id: str, kind: str, started_at: datetime,
                  at: datetime) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE room_alert SET ended_at = ? WHERE room_id = ? "
                "AND kind = ? AND started_at = ? AND ended_at IS NULL",
                (_iso(at), room_id, kind, _iso(started_at)))
            self._conn.commit()

    def alerts_since(self, since: datetime,
                     room_id: str | None = None) -> list[AlertRow]:
        """Episodes raised since `since`, newest first."""
        query = "SELECT * FROM room_alert WHERE raised_at >= ?"
        params: list = [_iso(since)]
        if room_id is not None:
            query += " AND room_id = ?"
            params.append(room_id)
        with self._lock:
            rows = self._conn.execute(
                query + " ORDER BY raised_at DESC", params).fetchall()
        return [AlertRow(r["id"], r["room_id"], r["kind"],
                         _parse(r["started_at"]), _parse(r["raised_at"]),
                         _parse(r["ended_at"])) for r in rows]

    # -- samples --------------------------------------------------------------

    def add_sample(self, room_id: str, at: datetime, lo: int, hi: int,
                   staff: int | None, low: bool) -> None:
        """One minute of one room. `at` is cut to its minute; a second row for
        the same minute is ignored. Rows are never deleted."""
        lo, hi = int(lo), int(hi)
        if lo < 0 or hi < lo:
            raise ValueError("children is a range, 0 <= lo <= hi")
        minute = at.astimezone(timezone.utc).replace(second=0, microsecond=0)
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO room_sample "
                "(room_id, at, children_lo, children_hi, staff, low) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (room_id, _iso(minute), lo, hi,
                 None if staff is None else int(staff), 1 if low else 0))
            self._conn.commit()

    def samples(self, room_id: str, start: datetime,
                end: datetime) -> list[SampleRow]:
        """Samples with `start <= at < end`, oldest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM room_sample WHERE room_id = ? "
                "AND at >= ? AND at < ? ORDER BY at",
                (room_id, _iso(start), _iso(end))).fetchall()
        return [SampleRow(r["room_id"], _parse(r["at"]), r["children_lo"],
                          r["children_hi"], r["staff"], bool(r["low"]))
                for r in rows]

    def first_sample_date(self) -> datetime | None:
        """When the first sample was taken (UTC), or None before the first.
        The caller turns it into a site date: "history starts on ..."."""
        with self._lock:
            row = self._conn.execute(
                "SELECT MIN(at) AS first FROM room_sample").fetchone()
        return _parse(row["first"]) if row and row["first"] else None

    def close_db(self) -> None:
        with self._lock:
            self._conn.close()


# ---------------------------------------------------------------------------
# helpers - the same ISO form as events/stations.py
# ---------------------------------------------------------------------------

def _iso(when: datetime | None) -> str | None:
    return when.astimezone(timezone.utc).isoformat() if when else None


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _to_room(row: sqlite3.Row) -> RoomRow:
    ruler = json.loads(row["ruler"]) if row["ruler"] else None
    return RoomRow(
        id=row["id"], name=row["name"], camera_id=row["camera_id"],
        polygon=tuple((float(x), float(y)) for x, y in json.loads(row["polygon"])),
        places=row["places"], target_ratio=row["target_ratio"],
        hours_mode=row["hours_mode"], hours_from=row["hours_from"],
        hours_to=row["hours_to"], alert_after_seconds=row["alert_after_seconds"],
        notify_in_app=bool(row["notify_in_app"]),
        notify_email=bool(row["notify_email"]), paused=bool(row["paused"]),
        pause_reason=row["pause_reason"], paused_by=row["paused_by"],
        paused_at=_parse(row["paused_at"]),
        ruler=(tuple((float(y), float(h), int(cm)) for y, h, cm in ruler)
               if ruler else None),
        ruler_by=row["ruler_by"], ruler_at=_parse(row["ruler_at"]),
        created_at=_parse(row["created_at"]), created_by=row["created_by"],
        updated_at=_parse(row["updated_at"]),
        deleted_at=_parse(row["deleted_at"]), deleted_by=row["deleted_by"])
