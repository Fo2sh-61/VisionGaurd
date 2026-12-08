"""How many calls the trial has made today, on the provider's own day.

Gemini's free allowance is counted per project per **Pacific** day: it resets
at 00:00 America/Los_Angeles, which is 10:00 in Cairo in winter and 10:00 or
11:00 depending on both countries' summer time. A count kept on the site's day
would hand back the allowance in the middle of the morning, or think it had
been handed back when it had not (spec 037, edge case "resets mid-morning").

One row per (Pacific day, model) in the engine's SQLite file, so a restart
does not hand the day's allowance back - copied from `ask/usage.py`, memory
fallback included. A guard with no limit for the main model refuses every
sweep: the free limits are not published, our own project once got 20 a day,
and guessing a number is how a trial runs out at 9 in the morning (gate G1).

Alerts get a reserve: sweeps stop `alert_reserve` requests short of the daily
limit of every model that may describe an alert (the main model and the second
Gemini pool), so the three frames behind a real alert still have room. The
last overflow model (Gemma) is for sweeps only and has no reserve.

Limits are config values, never constants here. Requests per minute and
tokens per minute are both checked when given (Gemma's 16K tokens a minute is
the tight one).
"""

from __future__ import annotations

import logging
import math
import sqlite3
import threading
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

PACIFIC = ZoneInfo("America/Los_Angeles")

SCHEMA = """
CREATE TABLE IF NOT EXISTS cloud_usage (
    day      TEXT NOT NULL,
    model    TEXT NOT NULL,
    requests INTEGER NOT NULL DEFAULT 0,
    tokens   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, model)
);
"""

SWEEP, ALERT = "sweep", "alert"

#: Why a call was refused. The stage turns these into sentences.
NO_LIMITS = "no_limits"     # nobody has entered the real limits (gate G1)
QUOTA = "quota"             # today's allowance is used
PER_MINUTE = "per_minute"   # wait a minute, not a day


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def pacific_day(now: datetime) -> str:
    """The provider's day for an instant, as YYYY-MM-DD."""
    return now.astimezone(PACIFIC).date().isoformat()


def resets_at(now: datetime) -> datetime:
    """The next 00:00 Pacific, in UTC."""
    local = now.astimezone(PACIFIC)
    midnight = datetime.combine(local.date() + timedelta(days=1), time(0), tzinfo=PACIFIC)
    return midnight.astimezone(timezone.utc)


@dataclass(frozen=True)
class Limit:
    """The real limits for one model, as read from our own project."""

    per_day: int
    per_minute: int | None = None
    tokens_per_minute: int | None = None


@dataclass(frozen=True)
class Decision:
    ok: bool
    reason: str | None = None


@dataclass(frozen=True)
class SweepPlan:
    """How often a sweep can run inside today's allowance (P37-FR-002)."""

    every_min: int          # the interval that will be used
    asked_min: int          # the interval in the config
    per_day: int            # requests the plan needs a day at `every_min`
    available: int          # requests sweeps may use a day (limit minus reserve)

    @property
    def reduced(self) -> bool:
        return self.every_min > self.asked_min


def plan_sweeps(mosaics: int, open_minutes: int, every_min: int, available: int,
                retry_share: float = 0.1) -> SweepPlan | None:
    """The sweep interval that fits `available` with `retry_share` kept for retries.

    None when not even one sweep a day fits."""
    every_min = max(1, int(every_min))
    budget = int(available * (1.0 - retry_share))
    if mosaics <= 0 or open_minutes <= 0:
        return SweepPlan(every_min, every_min, 0, available)
    if budget < mosaics:
        return None
    sweeps_fit = budget // mosaics
    needed_every = math.ceil(open_minutes / sweeps_fit)
    every = max(every_min, needed_every)
    return SweepPlan(every, every_min, mosaics * math.ceil(open_minutes / every), available)


class QuotaGuard:
    """Requests per model per Pacific day, a per-minute window, a reserve."""

    def __init__(self, database: Path | str | None, limits: Mapping[str, Limit],
                 main_model: str, alert_reserve: int = 0,
                 clock: Callable[[], datetime] = utc_now,
                 alert_models: Iterable[str] = ()) -> None:
        self._lock = threading.Lock()
        self._limits = dict(limits)
        self.main_model = main_model
        #: Models that may describe alert frames: the main one, then any second
        #: Gemini pool. Never the last overflow model (P37-FR-008).
        self.alert_models = (main_model,) + tuple(m for m in alert_models
                                                   if m and m != main_model)
        self.alert_reserve = max(0, int(alert_reserve))
        self._clock = clock
        self._memory: dict[tuple[str, str], int] = {}
        self._minute: dict[str, deque[tuple[datetime, int]]] = {}
        self._conn = None
        if database is not None:
            from vg import db

            self._conn = db.connect(Path(database))
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    @classmethod
    def from_config(cls, cloud, database: Path | str | None,
                    clock: Callable[[], datetime] = utc_now) -> "QuotaGuard":
        """The guard for a `config.CloudConfig`: its limits, its reserve, and
        alerts allowed on the main model and the second pool only."""
        return cls(database, cloud.limits, cloud.model, cloud.alert_reserve, clock,
                   alert_models=(cloud.second_model,))

    # -- what is known --------------------------------------------------------

    @property
    def persistent(self) -> bool:
        return self._conn is not None

    @property
    def configured(self) -> bool:
        """True once the main model's real limits have been entered."""
        return self.limit(self.main_model) is not None

    def limit(self, model: str) -> Limit | None:
        found = self._limits.get(model)
        return found if found is not None and found.per_day > 0 else None

    def now(self) -> datetime:
        return self._clock()

    def resets_at(self, now: datetime | None = None) -> datetime:
        return resets_at(now or self._clock())

    def reserve_for(self, model: str, kind: str) -> int:
        return self.alert_reserve if (kind == SWEEP and model in self.alert_models) else 0

    def sweep_allowance(self, model: str | None = None) -> int:
        """Requests sweeps may use a day on `model` (default: the main one)."""
        model = model or self.main_model
        limit = self.limit(model)
        return max(0, limit.per_day - self.reserve_for(model, SWEEP)) if limit else 0

    # -- the count ------------------------------------------------------------

    def _fall_back(self, exc: Exception) -> None:
        log.exception("cloud usage: the database failed, counting in memory (%s)", exc)
        conn, self._conn = self._conn, None
        try:
            if conn is not None:
                conn.close()
        except sqlite3.Error:
            pass

    def _used_locked(self, day: str, model: str) -> int:
        if self._conn is not None:
            try:
                row = self._conn.execute(
                    "SELECT requests FROM cloud_usage WHERE day = ? AND model = ?",
                    (day, model)).fetchone()
                return int(row["requests"]) if row else 0
            except sqlite3.Error as exc:
                self._fall_back(exc)
        return self._memory.get((day, model), 0)

    def used(self, model: str, now: datetime | None = None) -> int:
        with self._lock:
            return self._used_locked(pacific_day(now or self._clock()), model)

    def record(self, model: str, tokens: int = 0, now: datetime | None = None) -> int:
        """One request made. Returns the day's new count for `model`.

        Called for every request that reached the provider, answered or not:
        a refused call still used the allowance."""
        now = now or self._clock()
        day = pacific_day(now)
        tokens = max(0, int(tokens or 0))
        with self._lock:
            self._minute.setdefault(model, deque()).append((now, tokens))
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO cloud_usage (day, model, requests, tokens)"
                            " VALUES (?, ?, 1, ?) ON CONFLICT(day, model) DO UPDATE SET"
                            " requests = requests + 1, tokens = tokens + excluded.tokens",
                            (day, model, tokens))
                    return self._used_locked(day, model)
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            self._memory[(day, model)] = self._memory.get((day, model), 0) + 1
            return self._memory[(day, model)]

    def exhaust(self, model: str, now: datetime | None = None) -> None:
        """The provider said the allowance is used (429) before our count did.

        Its word wins: the count is raised to the limit, so nothing more is
        tried on this model until the Pacific day turns over."""
        limit = self.limit(model)
        if limit is None:
            return
        day = pacific_day(now or self._clock())
        with self._lock:
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO cloud_usage (day, model, requests, tokens)"
                            " VALUES (?, ?, ?, 0) ON CONFLICT(day, model) DO UPDATE SET"
                            " requests = MAX(requests, excluded.requests)",
                            (day, model, limit.per_day))
                    return
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            self._memory[(day, model)] = max(self._memory.get((day, model), 0), limit.per_day)

    # -- the decision ---------------------------------------------------------

    def allow(self, model: str, kind: str, now: datetime | None = None) -> Decision:
        """May one more `kind` request go to `model` right now?"""
        now = now or self._clock()
        if kind == ALERT and model not in self.alert_models:
            # P37-FR-008: the overflow model never describes an alert.
            return Decision(False, NO_LIMITS)
        limit = self.limit(model)
        if limit is None or not self.configured:
            return Decision(False, NO_LIMITS)
        if self.used(model, now) >= limit.per_day - self.reserve_for(model, kind):
            return Decision(False, QUOTA)
        with self._lock:
            window = self._minute.setdefault(model, deque())
            while window and (now - window[0][0]).total_seconds() >= 60:
                window.popleft()
            if limit.per_minute and len(window) >= limit.per_minute:
                return Decision(False, PER_MINUTE)
            if (limit.tokens_per_minute
                    and sum(t for _, t in window) >= limit.tokens_per_minute):
                return Decision(False, PER_MINUTE)
        return Decision(True)

    def close_db(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
