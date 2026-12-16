"""Pickup rows: who brought and who collected each child.

Spec 038, slice 3. Two tables in the shared database:

- `pickup_event`: one row per child per visit at an arrival or pickup door.
  Names are **snapshots** taken when the row was decided, so the log still
  reads right after a person is removed from People (the wire layer says
  "removed" when the id no longer exists). A teacher's check is separate
  columns: the original result is never overwritten, the log shows both.
- `pickup_door`: which camera is an `arrival` or a `pickup` door. A camera
  with no row recognises nobody (N3-FR-003).

**Rows are never deleted.** Only a picture expires: an unknown face's crop is
kept for the days set in Settings, then the file is removed and the row stays
with `has_picture` false (N3-FR-007). A picture is only ever a face, written
under one folder (`clips_dir/pickup`) so a sweep by age can never touch a file
an operator put elsewhere. File names are ASCII and carry no name: camera,
time, a short random tag.

Nothing here raises over a picture. A full disk, a permission error or a crop
that will not encode costs the picture, never the row. The copy of the
pattern is `events/rooms.py` and `VehicleStore.expire`.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from vg import db

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS pickup_event (
    id           TEXT PRIMARY KEY,
    kind         TEXT NOT NULL,                 -- arrival | pickup
    at           TEXT NOT NULL,                 -- the child's first look (UTC)
    local_date   TEXT NOT NULL,                 -- the SITE's date
    camera_id    TEXT NOT NULL,
    child_id     TEXT,
    child_name   TEXT NOT NULL,
    adult_id     TEXT,
    adult_name   TEXT,
    relation     TEXT,
    family       TEXT,
    result       TEXT NOT NULL,                 -- authorised | notAuthorised | notSure
    reason       TEXT,
    reason_date  TEXT,                          -- permissionEnded: the last valid day
    sure         INTEGER NOT NULL DEFAULT 0,
    child_score  REAL,
    adult_score  REAL,
    picture      TEXT,                          -- path of the kept face, NULL when none or expired
    checked_by   TEXT,
    checked_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_pickup_date ON pickup_event(local_date, at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pickup_key
    ON pickup_event(child_id, camera_id, at);

CREATE TABLE IF NOT EXISTS pickup_door (
    camera_id   TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,                  -- arrival | pickup | exit
    changed_by  TEXT NOT NULL,
    changed_at  TEXT NOT NULL
);
"""

#: What a pickup ROW can be. An `exit` door never writes a row.
KINDS = ("arrival", "pickup")
#: What a DOOR can be (slice 4): `exit` reads faces only while an emergency
#: roll call runs, and only ever marks somebody out; it makes no pickup row.
DOOR_KINDS = ("arrival", "pickup", "exit")
RESULTS = ("authorised", "notAuthorised", "notSure")
#: Results that wait for a teacher's check.
CHECKABLE = ("notAuthorised", "notSure")


class NotCheckable(Exception):
    """A row that cannot take a check. `why` is `missing`, `wrongResult` or
    `already`; the wire layer turns the last two into a 409."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


@dataclass(frozen=True)
class PickupEventRow:
    id: str
    kind: str
    at: datetime
    local_date: str
    camera_id: str
    child_id: str | None
    child_name: str
    adult_id: str | None
    adult_name: str | None
    relation: str | None
    family: str | None
    result: str
    reason: str | None
    reason_date: date | None
    sure: bool
    child_score: float | None
    adult_score: float | None
    picture: str | None
    checked_by: str | None = None
    checked_at: datetime | None = None

    @property
    def has_picture(self) -> bool:
        """A crop is kept and the file is still there."""
        return bool(self.picture) and Path(self.picture).is_file()

    @property
    def checked(self) -> bool:
        return self.checked_at is not None

    @property
    def waiting_check(self) -> bool:
        return self.result in CHECKABLE and not self.checked


@dataclass(frozen=True)
class DaySummary:
    """One site date, from its rows. Enrolled-children counts are the
    gallery's to give, not this store's."""

    date: str
    pickups: int = 0
    arrivals: int = 0
    authorised: int = 0
    not_authorised: int = 0
    not_sure: int = 0
    waiting_check: int = 0
    #: distinct children collected by an authorised adult at a pickup door.
    children_collected: int = 0


class PickupStore:
    """Every pickup and arrival decided, and each door's kind."""

    def __init__(self, database: Path | str, pictures_dir: Path | str) -> None:
        self.path = Path(database)
        self.pictures_dir = Path(pictures_dir)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        #: Called after a row is committed, with the `PickupEventRow`, when it
        #: is `notAuthorised` or `notSure`. Alert delivery sets it; it must
        #: only hand the row over, and its failure never loses the row.
        self.on_alert = None

    # -- doors -------------------------------------------------------------------

    def set_door(self, camera_id: str, kind: str, actor: str,
                 now: datetime | None = None) -> None:
        if kind not in DOOR_KINDS:
            raise ValueError(f"a door is one of {DOOR_KINDS}, not {kind!r}")
        with self._lock:
            self._conn.execute(
                "INSERT INTO pickup_door (camera_id, kind, changed_by, "
                "changed_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(camera_id) DO UPDATE SET kind=excluded.kind, "
                "changed_by=excluded.changed_by, changed_at=excluded.changed_at",
                (camera_id, kind, actor, _iso(now or datetime.now(timezone.utc))))
            self._conn.commit()

    def door_kind(self, camera_id: str) -> str | None:
        """`arrival`, `pickup`, `exit`, or None when the camera's door is not set."""
        with self._lock:
            row = self._conn.execute(
                "SELECT kind FROM pickup_door WHERE camera_id = ?",
                (camera_id,)).fetchone()
        return row["kind"] if row else None

    def doors(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT camera_id, kind FROM pickup_door").fetchall()
        return {r["camera_id"]: r["kind"] for r in rows}

    def remove_door(self, camera_id: str) -> bool:
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM pickup_door WHERE camera_id = ?", (camera_id,))
            self._conn.commit()
        return cursor.rowcount > 0

    # -- writing -----------------------------------------------------------------

    def record(self, decision) -> PickupEventRow | None:
        """Write one decided row. `decision` is a `PickupDecision`
        (`features/pickup.py`), read by attribute so this file imports nothing
        from the worker. A repeat of the same child, door and first look
        returns the row already there. The alert hook is called after the
        commit. Never raises over a picture."""
        d = decision
        picture = self._save_picture(d.picture, d.camera_id, d.at) \
            if getattr(d, "picture", None) else None
        row_id = uuid.uuid4().hex
        try:
            with self._lock:
                cursor = self._conn.execute(
                    "INSERT INTO pickup_event (id, kind, at, local_date, camera_id, "
                    "child_id, child_name, adult_id, adult_name, relation, family, "
                    "result, reason, reason_date, sure, child_score, adult_score, "
                    "picture) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(child_id, camera_id, at) DO NOTHING",
                    (row_id, d.kind, _iso(d.at), d.local_date, d.camera_id,
                     d.child_id, d.child_name, d.adult_id, d.adult_name,
                     d.relation, d.family, d.result, d.reason,
                     d.reason_date.isoformat() if d.reason_date else None,
                     int(bool(d.sure)), d.child_score, d.adult_score, picture))
                self._conn.commit()
                fresh = cursor.rowcount > 0
        except Exception:
            # No row names this file, so the retention sweep would never find it.
            _unlink(picture)
            raise
        if not fresh:
            _unlink(picture)                  # a repeat keeps the first picture
            with self._lock:
                row = self._conn.execute(
                    "SELECT * FROM pickup_event WHERE child_id = ? AND "
                    "camera_id = ? AND at = ?",
                    (d.child_id, d.camera_id, _iso(d.at))).fetchone()
            return _to_row(row) if row else None
        row = self.get(row_id)
        if row is not None and row.result in CHECKABLE and self.on_alert:
            try:
                self.on_alert(row)
            except Exception:
                log.exception("a pickup alert hook failed")
        return row

    def check(self, row_id: str, actor: str,
              now: datetime | None = None) -> PickupEventRow:
        """A teacher's check. Only a `notSure` or `notAuthorised` row takes
        one, once. Raises `NotCheckable`. The caller writes the audit entry
        BEFORE calling this."""
        with self._lock:
            row = self.get(row_id)
            if row is None:
                raise NotCheckable("missing")
            if row.result not in CHECKABLE:
                raise NotCheckable("wrongResult")
            if row.checked:
                raise NotCheckable("already")
            self._conn.execute(
                "UPDATE pickup_event SET checked_by = ?, checked_at = ? "
                "WHERE id = ? AND checked_at IS NULL",
                (actor, _iso(now or datetime.now(timezone.utc)), row_id))
            self._conn.commit()
        return self.get(row_id)

    # -- reading -----------------------------------------------------------------

    def get(self, row_id: str) -> PickupEventRow | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM pickup_event WHERE id = ?", (row_id,)).fetchone()
        return _to_row(row) if row else None

    def list(self, local_date: str | None = None, kind: str | None = None,
             q: str | None = None, waiting_only: bool = False,
             limit: int = 1000) -> list[PickupEventRow]:
        """Newest first. `q` is part of a child's or an adult's name."""
        query, params = "SELECT * FROM pickup_event WHERE 1=1", []
        if local_date:
            query += " AND local_date = ?"
            params.append(local_date)
        if kind:
            query += " AND kind = ?"
            params.append(kind)
        if waiting_only:
            query += " AND result IN ('notAuthorised', 'notSure') " \
                     "AND checked_at IS NULL"
        with self._lock:
            rows = self._conn.execute(
                query + " ORDER BY at DESC, rowid DESC", params).fetchall()
        out = [_to_row(r) for r in rows]
        needle = (q or "").strip().lower()
        if needle:
            out = [r for r in out
                   if needle in r.child_name.lower()
                   or needle in (r.adult_name or "").lower()]
        return out[:limit]

    def list_range(self, from_date: str, to_date: str) -> list[PickupEventRow]:
        """Every row on the site dates `from_date`..`to_date` inclusive, newest
        first. One query; Incidents reads this for a week or a month."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM pickup_event WHERE local_date >= ? AND local_date <= ? "
                "ORDER BY at DESC, rowid DESC", (from_date, to_date)).fetchall()
        return [_to_row(r) for r in rows]

    def summary(self, local_date: str) -> DaySummary:
        rows = self.list(local_date, limit=100000)
        collected = {r.child_id for r in rows
                     if r.kind == "pickup" and r.result == "authorised"
                     and r.child_id}
        return DaySummary(
            date=local_date,
            pickups=sum(1 for r in rows if r.kind == "pickup"),
            arrivals=sum(1 for r in rows if r.kind == "arrival"),
            authorised=sum(1 for r in rows if r.result == "authorised"),
            not_authorised=sum(1 for r in rows if r.result == "notAuthorised"),
            not_sure=sum(1 for r in rows if r.result == "notSure"),
            waiting_check=sum(1 for r in rows if r.waiting_check),
            children_collected=len(collected))

    def waiting(self) -> list[PickupEventRow]:
        """Every row still waiting for a teacher's check, newest first."""
        return self.list(waiting_only=True)

    # -- pictures ----------------------------------------------------------------

    def picture_path(self, row_id: str) -> Path | None:
        """The kept face of this row, or None when there is none, it expired,
        or its path is not inside the pictures folder."""
        row = self.get(row_id)
        if row is None or not row.picture:
            return None
        path = Path(row.picture)
        try:
            path.resolve().relative_to(self.pictures_dir.resolve())
        except ValueError:
            return None
        return path if path.is_file() else None

    def expire(self, older_than: datetime) -> int:
        """Delete pictures of rows older than `older_than`. **Rows are
        kept**: the time, the door, the names and the result are the record.
        Returns how many pictures were cleared."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, picture FROM pickup_event "
                "WHERE at < ? AND picture IS NOT NULL",
                (_iso(older_than),)).fetchall()
            for row in rows:
                _unlink(row["picture"])
                self._conn.execute(
                    "UPDATE pickup_event SET picture = NULL WHERE id = ?",
                    (row["id"],))
            self._conn.commit()
        return len(rows)

    def _save_picture(self, data: bytes, camera_id: str,
                      at: datetime) -> str | None:
        """Write JPEG bytes under the pictures folder. **Never raises.** The
        name is ASCII and holds no person: camera, time, a random tag."""
        try:
            safe = "".join(c if c.isascii() and (c.isalnum() or c in "-_")
                           else "-" for c in camera_id) or "camera"
            stamp = at.astimezone(timezone.utc).strftime("%Y%m%d-%H%M%S")
            path = self.pictures_dir / f"{safe}-{stamp}-{uuid.uuid4().hex[:8]}.jpg"
            self.pictures_dir.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return str(path)
        except Exception:  # noqa: BLE001 - the row matters, the picture does not
            log.warning("a pickup picture could not be saved", exc_info=False)
            return None

    # -- plumbing ----------------------------------------------------------------

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "PickupStore":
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


def _unlink(path: str | None) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        log.warning("a pickup picture could not be deleted", exc_info=False)


def _to_row(row: sqlite3.Row) -> PickupEventRow:
    try:
        until = date.fromisoformat(row["reason_date"]) if row["reason_date"] else None
    except ValueError:
        until = None
    return PickupEventRow(
        id=row["id"], kind=row["kind"], at=_parse(row["at"]),
        local_date=row["local_date"], camera_id=row["camera_id"],
        child_id=row["child_id"], child_name=row["child_name"],
        adult_id=row["adult_id"], adult_name=row["adult_name"],
        relation=row["relation"], family=row["family"], result=row["result"],
        reason=row["reason"], reason_date=until, sure=bool(row["sure"]),
        child_score=row["child_score"], adult_score=row["adult_score"],
        picture=row["picture"], checked_by=row["checked_by"],
        checked_at=_parse(row["checked_at"]))
