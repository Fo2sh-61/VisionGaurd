"""The emergency roll call: who is out, and how we know.

Spec 038, slice 4 (contract `contracts/incidents-api.md`). Three tables in the
shared database, the same shape as `events/pickups.py`:

- `rollcall`: one row per call. **One runs at a time**, enforced in a
  transaction and by a unique index. Ending is the one update a call takes
  (and a counter of unknown faces while it runs).
- `rollcall_member`: the list, fixed when the call starts (plus anybody added
  by hand). Names, room and team are **snapshots**, so the final list still
  reads right after somebody is removed from People.
- `rollcall_event`: **append only**. Somebody went out, or a hand mark was
  taken back; by a face at a door, by hand, or because the child had already
  been collected. A person's state is their **latest event**. Nothing is
  updated and nothing is deleted, so the record shows every tap and who made
  it. A wrong "out" tap is dangerous (a child shown safe while inside), so an
  undo is an event too and stays visible.

What this file must never do (AGENTS.md rules 1, 2, 4 and 5):

- **A face at a door is the evidence**, stored as an event with the camera and
  the match score. No tracker id, no clothing, nothing carried forward.
- **"Out" is not "inside".** Not out means "not seen at a door", never that
  somebody is in the building. A hand mark never reads as automatic: `how`
  says `hand`, and `by` says who.
- **No name in a log line.** Every message here carries counts and ids at
  most, and the audit entries the wire layer writes carry ids too.

The list rules are one pure function, `build_members`, so who is on the roll
is tested without a database.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from vg import db

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS rollcall (
    id            TEXT PRIMARY KEY,
    one           INTEGER NOT NULL DEFAULT 1,   -- constant: the unique index below
    local_date    TEXT NOT NULL,                -- the SITE's date
    started_at    TEXT NOT NULL,
    started_by    TEXT NOT NULL,
    ended_at      TEXT,
    ended_by      TEXT,
    unknown_seen  INTEGER NOT NULL DEFAULT 0
);
-- One running at a time: two people pressing at once get one call.
CREATE UNIQUE INDEX IF NOT EXISTS idx_rollcall_one
    ON rollcall(one) WHERE ended_at IS NULL;

CREATE TABLE IF NOT EXISTS rollcall_member (
    rollcall_id   TEXT NOT NULL REFERENCES rollcall(id),
    person_id     TEXT NOT NULL,
    kind          TEXT NOT NULL,                -- child | staff
    name          TEXT NOT NULL,                -- snapshot
    room_id       TEXT,
    room_name     TEXT,                         -- snapshot
    team          TEXT,
    seen_today    INTEGER NOT NULL DEFAULT 0,
    last_seen_at  TEXT,
    source        TEXT NOT NULL,                -- arrived | notSeen | staff | hand | pickedUp
    added_by      TEXT,                         -- who added it by hand
    PRIMARY KEY (rollcall_id, person_id)
);

CREATE TABLE IF NOT EXISTS rollcall_event (
    id           TEXT PRIMARY KEY,
    rollcall_id  TEXT NOT NULL,
    at           TEXT NOT NULL,
    person_id    TEXT NOT NULL,
    what         TEXT NOT NULL,                 -- out | undo
    how          TEXT NOT NULL,                 -- face | hand | pickedUp
    camera_id    TEXT,
    by_who       TEXT,
    score        REAL
);
CREATE INDEX IF NOT EXISTS idx_rollcall_event_person
    ON rollcall_event(rollcall_id, person_id);
"""

KINDS = ("child", "staff")
SOURCES = ("arrived", "notSeen", "staff", "hand", "pickedUp")
WHATS = ("out", "undo")
HOWS = ("face", "hand", "pickedUp")


class RollCallError(Exception):
    """A call that cannot take this. `why` is `running` (another call runs;
    `running_id` is its id), `ended`, `missing` or `notMember`. The wire layer
    turns `running` and `ended` into a 409 and the others into a 404."""

    def __init__(self, why: str, running_id: str | None = None) -> None:
        super().__init__(why)
        self.why = why
        self.running_id = running_id


# -- the list ---------------------------------------------------------------

@dataclass(frozen=True)
class ChildInfo:
    """An enrolled child, as People knows them now."""

    person_id: str
    name: str
    room_id: str | None = None
    room_name: str | None = None


@dataclass(frozen=True)
class StaffInfo:
    """A staff member seen today, with the last time they were seen."""

    person_id: str
    name: str
    team: str | None = None
    last_seen_at: datetime | None = None


@dataclass(frozen=True)
class MemberSeed:
    """One line of the list as the call starts. `out_how` is `pickedUp` for a
    child already collected today (they start out); otherwise None."""

    person_id: str
    kind: str
    name: str
    source: str
    room_id: str | None = None
    room_name: str | None = None
    team: str | None = None
    seen_today: bool = False
    last_seen_at: datetime | None = None
    out_how: str | None = None
    out_at: datetime | None = None
    added_by: str | None = None


_SOURCE_RANK = {"arrived": 0, "pickedUp": 1, "notSeen": 2, "staff": 3, "hand": 4}


def build_members(children: Iterable[ChildInfo],
                  arrived_today: Iterable[str],
                  picked_up_today: Mapping[str, datetime | None] | Iterable[str],
                  staff_seen_today: Iterable[StaffInfo]) -> list[MemberSeed]:
    """Who is on the roll when it starts (decision I-D10).

    - **Every enrolled child**, so nobody can be missing. One read at an
      arrival door today puts them first (`arrived`); the rest are `notSeen`
      ("not seen arriving today", never "absent").
    - A child with an **authorised pickup today** starts out, how `pickedUp`
      (`picked_up_today` is their ids, or ids with the time). A child whose
      pickup was not authorised or not sure is NOT passed in: they stay on the
      list as not out, the safe direction.
    - **Staff seen today**, with their last-seen time, so a doubt is visible.
      There is no "left the building" record, so "seen today" is all this says.

    Order: arrived, picked up, not seen, then staff; each by room and name.
    """
    arrived = set(arrived_today)
    if isinstance(picked_up_today, Mapping):
        picked = dict(picked_up_today)
    else:
        picked = {pid: None for pid in picked_up_today}
    seeds: list[MemberSeed] = []
    seen_ids: set[str] = set()
    for child in children:
        if child.person_id in seen_ids:
            continue
        seen_ids.add(child.person_id)
        was_seen = child.person_id in arrived
        gone = child.person_id in picked
        source = "pickedUp" if gone else ("arrived" if was_seen else "notSeen")
        seeds.append(MemberSeed(
            person_id=child.person_id, kind="child", name=child.name,
            source=source, room_id=child.room_id, room_name=child.room_name,
            seen_today=was_seen,
            out_how="pickedUp" if gone else None,
            out_at=picked.get(child.person_id) if gone else None))
    for person in staff_seen_today:
        if person.person_id in seen_ids:
            continue
        seen_ids.add(person.person_id)
        seeds.append(MemberSeed(
            person_id=person.person_id, kind="staff", name=person.name,
            source="staff", team=person.team, seen_today=True,
            last_seen_at=person.last_seen_at))
    seeds.sort(key=lambda m: (_SOURCE_RANK[m.source], (m.room_name or m.team or "").lower(),
                              m.name.lower()))
    return seeds


# -- rows ---------------------------------------------------------------------

@dataclass(frozen=True)
class RollCallRow:
    id: str
    local_date: str
    started_at: datetime
    started_by: str
    ended_at: datetime | None = None
    ended_by: str | None = None
    unknown_seen: int = 0

    @property
    def running(self) -> bool:
        return self.ended_at is None


@dataclass(frozen=True)
class RollMemberRow:
    """A member and where they stand now (their latest event)."""

    person_id: str
    kind: str
    name: str
    source: str
    room_id: str | None
    room_name: str | None
    team: str | None
    seen_today: bool
    last_seen_at: datetime | None
    added_by: str | None
    out: bool = False
    out_how: str | None = None             # face | hand | pickedUp
    out_at: datetime | None = None
    out_by: str | None = None              # who marked by hand
    out_camera: str | None = None          # camera id, for a face mark
    out_score: float | None = None


@dataclass(frozen=True)
class RollEventRow:
    id: str
    rollcall_id: str
    at: datetime
    person_id: str
    what: str
    how: str
    camera_id: str | None
    by: str | None
    score: float | None


# -- the store ------------------------------------------------------------------

class RollCallStore:
    """Every roll call, its list and its events."""

    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        # In memory so the door worker can ask on every frame for nothing.
        # The engine is the only writer, so the flag cannot go stale.
        self._running_id: str | None = self._read_running()
        # The audit entry for a write the door worker makes (`audit(actor,
        # action, subject, detail)`). Set by the app to the store's `_log`.
        # It runs BEFORE the row is written; if it raises, nothing is written.
        self.audit: Callable[[str, str, str | None, str | None], Any] | None = None

    # -- is one running ----------------------------------------------------------

    def _read_running(self) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM rollcall WHERE ended_at IS NULL").fetchone()
        return row["id"] if row else None

    def running_id(self) -> str | None:
        return self._running_id

    def is_running(self) -> bool:
        """Cheap: the door worker's `rollcall_on`."""
        return self._running_id is not None

    # -- writing ---------------------------------------------------------------------

    def start(self, by: str, now: datetime, local_date: str,
              members: Iterable[MemberSeed]) -> RollCallRow:
        """Start a call with its list. `RollCallError("running", id)` when one
        already runs. Children already collected start out (`pickedUp`). The
        caller writes the audit entry BEFORE calling this."""
        call_id = uuid.uuid4().hex
        with self._lock:
            running = self._read_running()
            if running is not None:
                raise RollCallError("running", running)
            try:
                with self._conn:
                    self._conn.execute(
                        "INSERT INTO rollcall (id, local_date, started_at, started_by) "
                        "VALUES (?, ?, ?, ?)", (call_id, local_date, _iso(now), by))
                    for seed in members:
                        self._insert_member(call_id, seed)
                        if seed.out_how:
                            self._insert_event(
                                call_id, seed.out_at or now, seed.person_id,
                                "out", seed.out_how, None, None, None)
            except sqlite3.IntegrityError:
                # The unique index: somebody else's call got in first.
                raise RollCallError("running", self._read_running()) from None
            self._running_id = call_id
        return self.get(call_id)

    def add_member(self, call_id: str, seed: MemberSeed, by: str,
                   now: datetime) -> bool:
        """Put somebody on a running call's list by hand. False when they are
        already on it. The audit entry comes first, in the caller."""
        with self._lock:
            self._need_running(call_id)
            with self._conn:
                cursor = self._conn.execute(
                    "INSERT OR IGNORE INTO rollcall_member (rollcall_id, person_id, "
                    "kind, name, room_id, room_name, team, seen_today, last_seen_at, "
                    "source, added_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'hand', ?)",
                    (call_id, seed.person_id, seed.kind, seed.name, seed.room_id,
                     seed.room_name, seed.team, int(seed.seen_today),
                     _iso(seed.last_seen_at), by))
        return cursor.rowcount == 1

    def mark_hand(self, call_id: str, person_id: str, out: bool, by: str,
                  now: datetime) -> bool:
        """A hand mark (`out=True`) or taking one back (`out=False`). Returns
        whether anything changed: marking somebody already out, or undoing
        somebody not out, writes nothing. The audit entry comes first."""
        with self._lock:
            self._need_running(call_id)
            self._need_member(call_id, person_id)
            if self._latest_out(call_id, person_id) == out:
                return False
            with self._conn:
                self._insert_event(call_id, now, person_id,
                                   "out" if out else "undo", "hand", None, by, None)
        return True

    def mark_face(self, call_id: str, person_id: str, camera_id: str,
                  at: datetime, score: float | None = None) -> bool:
        """A sure face at a door. **Once per person per call**: a person who
        already has a face event is never marked again (so a teacher's undo is
        not fought), and somebody already out stays as they were. A person not
        on the list, or a call that ended, writes nothing. The
        event row is the record, and the audit entry (ids and camera only,
        never a name) is written first through `audit`."""
        with self._lock:
            row = self._conn.execute(
                "SELECT ended_at FROM rollcall WHERE id = ?", (call_id,)).fetchone()
            if row is None or row["ended_at"] is not None:
                return False
            if not self._is_member(call_id, person_id):
                return False
            if self._conn.execute(
                    "SELECT 1 FROM rollcall_event WHERE rollcall_id = ? AND "
                    "person_id = ? AND how = 'face'", (call_id, person_id)).fetchone():
                return False
            if self._latest_out(call_id, person_id):
                return False
            if self.audit is not None:
                self.audit("door camera", "rollcall.face", call_id,
                           f"one person out by face at {camera_id}")
            with self._conn:
                self._insert_event(call_id, at, person_id, "out", "face",
                                   camera_id, None, score)
        return True

    def mark_face_current(self, camera_id: str, person_id: str, at: datetime,
                          score: float | None = None) -> bool:
        """`mark_face` on whichever call runs: the door worker's `on_exit_seen`."""
        call_id = self._running_id
        return call_id is not None and self.mark_face(
            call_id, person_id, camera_id, at, score)

    def count_unknown(self, call_id: str | None = None) -> bool:
        """One more unknown face held at a door. A count, nothing else: no
        picture, no name. Does nothing when no call runs."""
        call_id = call_id or self._running_id
        if call_id is None:
            return False
        with self._lock:
            if self.audit is not None and self._conn.execute(
                    "SELECT 1 FROM rollcall WHERE id = ? AND ended_at IS NULL",
                    (call_id,)).fetchone():
                self.audit("door camera", "rollcall.unknown", call_id,
                           "one more unknown face counted")
            with self._conn:
                cursor = self._conn.execute(
                    "UPDATE rollcall SET unknown_seen = unknown_seen + 1 "
                    "WHERE id = ? AND ended_at IS NULL", (call_id,))
        return cursor.rowcount == 1

    def count_unknown_current(self, camera_id: str, at: datetime) -> bool:
        """The door worker's `on_unknown_seen`."""
        return self.count_unknown()

    def end(self, call_id: str, by: str, now: datetime) -> RollCallRow:
        """End a call, once. `RollCallError("ended")` the second time,
        `("missing")` for an unknown id. The audit entry comes first."""
        with self._lock:
            with self._conn:
                cursor = self._conn.execute(
                    "UPDATE rollcall SET ended_at = ?, ended_by = ? "
                    "WHERE id = ? AND ended_at IS NULL", (_iso(now), by, call_id))
            if cursor.rowcount == 0:
                row = self.get(call_id)
                raise RollCallError("missing" if row is None else "ended")
            if self._running_id == call_id:
                self._running_id = None
        return self.get(call_id)

    # -- reading ----------------------------------------------------------------------

    def get(self, call_id: str) -> RollCallRow | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM rollcall WHERE id = ?", (call_id,)).fetchone()
        return _to_call(row) if row else None

    def current(self) -> RollCallRow | None:
        call_id = self._running_id
        return self.get(call_id) if call_id else None

    def list_calls(self, from_date: str | None = None,
                   to_date: str | None = None) -> list[RollCallRow]:
        """Newest first, optionally by site date (inclusive)."""
        query, params = "SELECT * FROM rollcall WHERE 1=1", []
        if from_date:
            query += " AND local_date >= ?"
            params.append(from_date)
        if to_date:
            query += " AND local_date <= ?"
            params.append(to_date)
        with self._lock:
            rows = self._conn.execute(
                query + " ORDER BY started_at DESC, rowid DESC", params).fetchall()
        return [_to_call(r) for r in rows]

    def members(self, call_id: str) -> list[RollMemberRow]:
        """The list with each person's state: their latest event."""
        with self._lock:
            members = self._conn.execute(
                "SELECT * FROM rollcall_member WHERE rollcall_id = ? ORDER BY rowid",
                (call_id,)).fetchall()
            events = self._conn.execute(
                "SELECT * FROM rollcall_event WHERE rollcall_id = ? ORDER BY rowid",
                (call_id,)).fetchall()
        latest: dict[str, sqlite3.Row] = {}
        for event in events:                        # rowid order: the last one wins
            latest[event["person_id"]] = event
        out: list[RollMemberRow] = []
        for m in members:
            row = RollMemberRow(
                person_id=m["person_id"], kind=m["kind"], name=m["name"],
                source=m["source"], room_id=m["room_id"], room_name=m["room_name"],
                team=m["team"], seen_today=bool(m["seen_today"]),
                last_seen_at=_parse(m["last_seen_at"]), added_by=m["added_by"])
            event = latest.get(m["person_id"])
            if event is not None and event["what"] == "out":
                row = replace(
                    row, out=True, out_how=event["how"], out_at=_parse(event["at"]),
                    out_by=event["by_who"], out_camera=event["camera_id"],
                    out_score=event["score"])
            out.append(row)
        return out

    def events(self, call_id: str) -> list[RollEventRow]:
        """Every event in the order it was written: the whole record."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM rollcall_event WHERE rollcall_id = ? ORDER BY rowid",
                (call_id,)).fetchall()
        return [RollEventRow(
            id=r["id"], rollcall_id=r["rollcall_id"], at=_parse(r["at"]),
            person_id=r["person_id"], what=r["what"], how=r["how"],
            camera_id=r["camera_id"], by=r["by_who"], score=r["score"])
            for r in rows]

    # -- plumbing -----------------------------------------------------------------------

    def _need_running(self, call_id: str) -> None:
        row = self._conn.execute(
            "SELECT ended_at FROM rollcall WHERE id = ?", (call_id,)).fetchone()
        if row is None:
            raise RollCallError("missing")
        if row["ended_at"] is not None:
            raise RollCallError("ended")

    def _is_member(self, call_id: str, person_id: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM rollcall_member WHERE rollcall_id = ? AND person_id = ?",
            (call_id, person_id)).fetchone() is not None

    def _need_member(self, call_id: str, person_id: str) -> None:
        if not self._is_member(call_id, person_id):
            raise RollCallError("notMember")

    def _latest_out(self, call_id: str, person_id: str) -> bool:
        row = self._conn.execute(
            "SELECT what FROM rollcall_event WHERE rollcall_id = ? AND person_id = ? "
            "ORDER BY rowid DESC LIMIT 1", (call_id, person_id)).fetchone()
        return row is not None and row["what"] == "out"

    def _insert_member(self, call_id: str, seed: MemberSeed) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO rollcall_member (rollcall_id, person_id, kind, "
            "name, room_id, room_name, team, seen_today, last_seen_at, source, "
            "added_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (call_id, seed.person_id, seed.kind, seed.name, seed.room_id,
             seed.room_name, seed.team, int(seed.seen_today),
             _iso(seed.last_seen_at), seed.source, seed.added_by))

    def _insert_event(self, call_id: str, at: datetime, person_id: str, what: str,
                      how: str, camera_id: str | None, by: str | None,
                      score: float | None) -> None:
        self._conn.execute(
            "INSERT INTO rollcall_event (id, rollcall_id, at, person_id, what, how, "
            "camera_id, by_who, score) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, call_id, _iso(at), person_id, what, how,
             camera_id, by, score))

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "RollCallStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _iso(when: datetime | None) -> str | None:
    return when.astimezone(timezone.utc).isoformat() if when else None


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _to_call(row: sqlite3.Row) -> RollCallRow:
    return RollCallRow(
        id=row["id"], local_date=row["local_date"],
        started_at=_parse(row["started_at"]), started_by=row["started_by"],
        ended_at=_parse(row["ended_at"]), ended_by=row["ended_by"],
        unknown_seen=row["unknown_seen"])
