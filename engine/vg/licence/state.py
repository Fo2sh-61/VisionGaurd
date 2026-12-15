"""Which plan this box is on, and what that lets run (spec 028).

Two plans. **Free** never expires: attendance, people counting and restricted
zones, Ask on the daily allowance, at most :data:`FREE_PLACES` switched-on
cameras. **Pro** runs every feature, Ask without a daily limit, and has no
licence camera limit. A Pro licence ends on a date:

    active ─▶ expiring (≤ 7 days left) ─▶ grace (ended, still runs 5 days)
           ─▶ expired (behaves as Free: Pro features paused, 10 places)

The record is the list of keys this box accepted (``licence_key``). It is
re-checked on every start — a key that no longer verifies, or was made for
another box (a restored database), counts for nothing and the licence says so.
``licence_mark`` holds the latest site day ever seen, so setting the box clock
back never makes a licence longer.

Nothing here raises into a caller that is reading: a broken database falls
back to memory and says so (constitution rules 7 and 8).
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from vg.licence import keys as K

log = logging.getLogger(__name__)

#: Camera features Free includes. Every other camera feature is Pro.
FREE_FEATURES = frozenset({"attendance", "counting", "intrusion", "pickup",
                           "rooms"})
#: Switched-on cameras Free allows. A recorder channel is one camera.
FREE_PLACES = 10
#: Days before the end that a Pro licence counts as ending - and the banner
#: starts warning (owner, 17 Nov 2026: "only when the end is close"; was 30).
EXPIRING_DAYS = 7
#: Days a Pro licence keeps everything running after it ends (owner, 16 Nov 2026).
GRACE_DAYS = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS licence_key (
    id          INTEGER PRIMARY KEY,
    key_text    TEXT NOT NULL,
    kind        TEXT NOT NULL,
    serial      TEXT NOT NULL,
    valid_until TEXT NOT NULL,
    accepted_at TEXT NOT NULL,
    accepted_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS licence_mark (
    name  TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

OUTCOMES = ("activated", "unchanged", "damaged", "other_box", "past_date",
            "does_not_fit", "no_serial")


def state_on(today: date, until: date) -> str:
    """active | expiring | grace | expired for a Pro licence ending on ``until``."""
    if today >= until + timedelta(days=GRACE_DAYS):
        return "expired"
    if today > until:
        return "grace"
    if (until - today).days <= EXPIRING_DAYS:
        return "expiring"
    return "active"


class LicenceStore:
    """Accepted keys and the latest day seen. Copy of ``AskUsageLedger``'s shape."""

    def __init__(self, database: Path | str | None = None) -> None:
        self._lock = threading.Lock()
        self._rows: list[dict] = []
        self._mark: str | None = None
        self._conn = None
        self.error: str | None = None
        if database is not None:
            try:
                from vg import db

                self._conn = db.connect(Path(database))
                self._conn.executescript(SCHEMA)
                self._conn.commit()
                # A copy in memory too: if the file fails later, the keys this
                # box already accepted must not be forgotten with it.
                self._rows = [dict(r) for r in self._conn.execute(
                    "SELECT * FROM licence_key ORDER BY id")]
                row = self._conn.execute(
                    "SELECT value FROM licence_mark WHERE name = 'latest_day'").fetchone()
                self._mark = row["value"] if row else None
            except sqlite3.Error as exc:
                self._fall_back(exc)

    @property
    def persistent(self) -> bool:
        return self._conn is not None

    def _fall_back(self, exc: Exception) -> None:
        log.exception("licence: the database failed, keeping the licence in memory (%s)", exc)
        self.error = f"the licence could not be saved ({exc}); it lasts until the engine restarts"
        conn, self._conn = self._conn, None
        try:
            if conn is not None:
                conn.close()
        except sqlite3.Error:
            pass

    def rows(self) -> list[dict]:
        with self._lock:
            if self._conn is not None:
                try:
                    self._rows = [dict(r) for r in self._conn.execute(
                        "SELECT * FROM licence_key ORDER BY id")]
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            return list(self._rows)

    def add(self, row: dict) -> None:
        with self._lock:
            self._rows.append(dict(row))
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO licence_key (key_text, kind, serial, valid_until,"
                            " accepted_at, accepted_by) VALUES (?, ?, ?, ?, ?, ?)",
                            (row["key_text"], row["kind"], row["serial"], row["valid_until"],
                             row["accepted_at"], row["accepted_by"]))
                except sqlite3.Error as exc:
                    self._fall_back(exc)

    def mark(self) -> str | None:
        with self._lock:
            if self._conn is not None:
                try:
                    row = self._conn.execute(
                        "SELECT value FROM licence_mark WHERE name = 'latest_day'").fetchone()
                    return row["value"] if row else None
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            return self._mark

    def set_mark(self, day: str) -> None:
        with self._lock:
            self._mark = day
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO licence_mark (name, value) VALUES ('latest_day', ?)"
                            " ON CONFLICT(name) DO UPDATE SET value = excluded.value", (day,))
                except sqlite3.Error as exc:
                    self._fall_back(exc)

    def close_db(self) -> None:
        with self._lock:
            conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass


@dataclass(frozen=True)
class Snapshot:
    """The licence on one day. Everything a caller decides with, read once."""

    plan: str                     # "free" | "pro"
    state: str | None             # None on free; active | expiring | grace | expired
    serial: str | None
    valid_until: date | None
    grace_until: date | None
    days_left: int | None
    problem: str | None
    today: date
    #: Spec 032: features switched on or off for this box in the developer
    #: console, as (feature, "on"|"off") pairs. Empty = as the plan says.
    modes: tuple[tuple[str, str], ...] = ()
    #: Spec 032: a camera limit set in the developer console, or None.
    limit: int | None = None

    @property
    def pro_running(self) -> bool:
        return self.plan == "pro" and self.state != "expired"

    def mode(self, feature: str) -> str | None:
        return dict(self.modes).get(feature)

    def included(self, feature: str) -> bool:
        mode = self.mode(feature)
        if mode is not None:
            return mode == "on"
        return feature in FREE_FEATURES or self.pro_running

    def paused(self, feature: str) -> bool:
        """Was running under a Pro licence that has now ended."""
        if self.mode(feature) is not None:
            return False
        return feature not in FREE_FEATURES and self.plan == "pro" and self.state == "expired"

    def status(self, feature: str) -> str:
        if self.included(feature):
            return "included"
        return "paused" if self.paused(feature) else "not_in_plan"

    @property
    def places_allowed(self) -> int | None:
        if self.limit is not None:
            return self.limit
        return None if self.pro_running else FREE_PLACES

    @property
    def ask_unlimited(self) -> bool:
        return self.pro_running


@dataclass(frozen=True)
class Attempt:
    """What one pasted key turned out to be."""

    outcome: str
    kind: str | None = None
    valid_until: date | None = None
    other_serial: str | None = None
    reason: str | None = None
    key: K.Key | None = field(default=None, repr=False)


class Licence:
    """The licence service. One per engine; thread-safe."""

    def __init__(self, store: LicenceStore, serial: tuple[str | None, str | None],
                 today: Callable[[], str], public_key=None) -> None:
        self._lock = threading.RLock()
        self.store = store
        self.serial, self.serial_problem = serial
        self._today = today
        self._public = public_key
        self._until: date | None = None
        self._ignored: str | None = None
        self._last: tuple | None = None
        self._clock_behind: date | None = None
        #: Spec 032: returns what the developer console applied to this box
        #: (`DeveloperStore.all_settings`), or None. Set by the lifespan.
        self.overrides: Callable[[], dict] | None = None
        self._load()

    # -- reading ---------------------------------------------------------

    def _load(self) -> None:
        until: date | None = None
        ignored = None
        for row in self.store.rows():
            try:
                key = K.read(row["key_text"], self._public)
            except K.KeyDamaged as exc:
                ignored = f"a stored licence key no longer checks ({exc})"
                continue
            if key.serial != self.serial:
                ignored = (f"the stored licence was made for {key.serial}; "
                           f"this box is {self.serial or 'unknown'}")
                continue
            if key.kind == "pro" and (until is None or key.until > until):
                until = key.until
            elif key.kind == "renew" and until is not None:
                until = key.until
        self._until = until
        self._ignored = ignored if until is None else None

    def clock_today(self) -> date:
        """The site clock's own date, whatever the box has seen before."""
        try:
            return date.fromisoformat(self._today())
        except Exception:  # a clock that cannot answer must not stop a read
            log.exception("licence: the site clock failed; using UTC")
            return datetime.now(timezone.utc).date()

    def today(self) -> date:
        """Site today, never earlier than the latest day this box has seen —
        so setting the clock back never makes a licence longer."""
        now = self.clock_today()
        mark = self.store.mark()
        try:
            seen = date.fromisoformat(mark) if mark else None
        except ValueError:
            log.error("licence: the stored latest day %r is unreadable; starting again", mark)
            seen = None
        self._clock_behind = seen if seen is not None and seen > now + timedelta(days=1) else None
        if seen is not None and seen > now:
            return seen
        if seen is None or now > seen:
            self.store.set_mark(now.isoformat())
        return now

    def _developer(self) -> dict:
        """What the developer console applied, or {} (never raises)."""
        if self.overrides is None:
            return {}
        try:
            return self.overrides() or {}
        except Exception:  # noqa: BLE001 - a broken read leaves the licence as it is
            log.exception("licence: the developer settings could not be read")
            return {}

    def snapshot(self) -> Snapshot:
        dev = self._developer()
        modes = tuple(sorted(
            (feature, mode) for feature, mode in (dev.get("feature_modes") or {}).items()
            if mode in ("on", "off")))
        limit = dev.get("camera_limit")
        limit = int(limit) if isinstance(limit, int) and limit >= 1 else None
        snap = self._snapshot()
        plan = dev.get("plan")
        if isinstance(plan, dict) and plan.get("plan") in ("free", "pro"):
            # Set in the developer console, without a key. The site sees the
            # plan it is on, not how it was set (spec 032, P32-FR-010).
            if plan["plan"] == "free":
                snap = Snapshot("free", None, snap.serial, None, None, None, snap.problem, snap.today)
            else:
                try:
                    until = date.fromisoformat(str(plan.get("until")))
                except ValueError:
                    until = snap.today + timedelta(days=36500)
                state = state_on(snap.today, until)
                grace = until + timedelta(days=GRACE_DAYS)
                days_left = ((until - snap.today).days if state == "expiring"
                             else (grace - snap.today).days if state == "grace" else None)
                snap = Snapshot("pro", state, snap.serial, until, grace, days_left,
                                snap.problem, snap.today)
        if modes or limit is not None:
            snap = replace(snap, modes=modes, limit=limit)
        return snap

    def _snapshot(self) -> Snapshot:
        with self._lock:
            today = self.today()
            until = self._until
            problem = self.serial_problem or self._ignored or self.store.error
            if problem is None and self._clock_behind is not None:
                problem = (f"the box clock reads {self.clock_today()}, earlier than the latest "
                           f"day it has seen ({self._clock_behind}); the licence counts from "
                           "that day until a new key is pasted")
            if self._public is None and problem is None:
                problem = "this engine has no licence public key built in, so no key can be accepted"
            if until is None:
                return Snapshot("free", None, self.serial, None, None, None, problem, today)
            state = state_on(today, until)
            grace = until + timedelta(days=GRACE_DAYS)
            days_left = ((until - today).days if state == "expiring"
                         else (grace - today).days if state == "grace" else None)
            return Snapshot("pro", state, self.serial, until, grace, days_left, problem, today)

    def tick(self) -> bool:
        """Re-read the calendar. True when the plan or state changed since last time."""
        snap = self.snapshot()
        now = (snap.plan, snap.state)
        with self._lock:
            changed = self._last is not None and now != self._last
            self._last = now
        return changed

    # -- activating ------------------------------------------------------

    def check(self, text: str) -> Attempt:
        """What ``text`` would do, without doing it."""
        if self.serial is None:
            return Attempt("no_serial", reason=self.serial_problem)
        try:
            key = K.read(text, self._public)
        except K.KeyDamaged as exc:
            return Attempt("damaged", reason=str(exc))
        if key.serial != self.serial:
            return Attempt("other_box", key.kind, key.until, other_serial=key.serial, key=key)
        # The clock's own date, not the latest day seen: a box whose clock once
        # ran into the future must still be able to take a good key. Only a
        # key signed by VisionGuard gets this far.
        if key.until < self.clock_today():
            return Attempt("past_date", key.kind, key.until, key=key)
        current = self._until
        if key.kind == "renew" and current is None:
            return Attempt("does_not_fit", key.kind, key.until,
                           reason="this is a renewal, and this box has no Pro licence to renew",
                           key=key)
        if current is not None and key.until == current:
            return Attempt("unchanged", key.kind, key.until, key=key)
        if current is not None and key.until < current:
            return Attempt("does_not_fit", key.kind, key.until,
                           reason=f"it ends on {key.until}, before the licence in force ({current})",
                           key=key)
        return Attempt("activated", key.kind, key.until, key=key)

    def activate(self, text: str, actor: str,
                 before_change: Callable[[Attempt], None] | None = None) -> Attempt:
        """Check ``text`` and, if it fits, apply it.

        ``before_change`` is called with the verdict before anything changes —
        the audit entry is written there (constitution: audit first). If it
        raises, nothing is applied.
        """
        with self._lock:
            attempt = self.check(text)
            if before_change is not None:
                before_change(attempt)
            if attempt.outcome == "activated" and attempt.key is not None:
                self.store.add({
                    "key_text": K.normalise(text),
                    "kind": attempt.key.kind,
                    "serial": attempt.key.serial,
                    "valid_until": attempt.key.until.isoformat(),
                    "accepted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "accepted_by": actor,
                })
                # A new signed key also clears a latest-day mark left by a
                # clock that once ran ahead.
                self.store.set_mark(self.clock_today().isoformat())
                self._load()
            return attempt


def open_licence(database: Path | str | None, today: Callable[[], str],
                 serial: tuple[str | None, str | None] | None = None,
                 public_key=None) -> Licence:
    """The engine's licence. Never raises: anything wrong becomes ``problem``."""
    from vg.licence.serial import read_serial

    store = LicenceStore(database)
    if public_key is None:
        try:
            public_key = K.built_in_public_key()
        except Exception:
            log.exception("licence: the built-in public key is unreadable")
            public_key = None
    return Licence(store, serial if serial is not None else read_serial(), today, public_key)
