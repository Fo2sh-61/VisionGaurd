"""Site settings an administrator can change from the console.

One small table, `site_setting`, in the engine's own SQLite file, beside the
alert tables. It holds **only the keys somebody has saved**. Anything not in it
comes from `engine.yaml`, which is the seed: Settings overlays the file, and
deleting a row would hand the file's value back.

`overlay()` is the one place that turns saved values into effective hours and
refuses combinations that cannot work. The store itself only keeps text; the
rules live in `HoursConfig.problem()` so startup and a save apply the same ones.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from vg import db
from vg.config import HoursConfig, _parse_time

log = logging.getLogger(__name__)

#: What may be saved. `name` is the school's name; the next six are
#: `HoursConfig`; then the site's time zone, how long event clips are kept,
#: and how alert emails are paced (quiet hours, one message per repeat window).
KEYS = ("name", "hours_from", "hours_to", "late_cutoff",
        "term_from", "term_to", "working_days",
        "timezone", "clip_retention_days",
        "quiet_on", "quiet_from", "quiet_to", "repeat_minutes",
        "arrival_window", "pickup_window", "unknown_picture_days",
        "daily_report_time", "weekly_report_time",
        "default_target_ratio") + tuple(f"parent_msg_{k}" for k in (
            "arrived", "picked_up", "new_at_pickup", "late_pickup",
            "not_arrived", "day_summary"))

#: What Settings offers. A list, not free text: a typo in a time zone would
#: put every time in the console hours out, and a retention nobody chose from
#: a list is a number nobody checked against the disk.
TIMEZONES = ("Africa/Cairo", "Asia/Riyadh", "Asia/Dubai", "Asia/Kuwait",
             "Asia/Qatar", "Asia/Amman", "Europe/Istanbul", "Europe/London", "UTC")
CLIP_DAYS = (7, 14, 30, 60, 90)
#: Children per teacher a new room starts with, until somebody changes it.
DEFAULT_TARGET_RATIO = 6
#: The messages a parent can get, with whether each is on until somebody
#: chooses. Nothing is sent yet (WhatsApp is not connected); these are the
#: choices, saved for real.
PARENT_MESSAGES = {"arrived": True, "picked_up": True, "new_at_pickup": True,
                   "late_pickup": True, "not_arrived": False, "day_summary": False}
REPEAT_MINUTES = (5, 15, 30, 60)
#: How long an unknown face's picture is kept (spec 038 slice 3). Rows stay.
PICTURE_DAYS = (7, 14, 30, 60, 90)
DEFAULT_PICTURE_DAYS = 30
#: When the daily report is final and its notice may go (spec 038 slice 5),
#: and when the weekly report is, on the first working day after its week.
DEFAULT_DAILY_REPORT_TIME = "16:30"
DEFAULT_WEEKLY_REPORT_TIME = "08:00"
#: Minutes the default arrival window stays open after opening, and how long
#: before closing the default pickup window opens.
ARRIVAL_MINUTES = 90
PICKUP_MINUTES = 180
#: Until somebody chooses: no quiet hours, and the same alert from the same
#: camera at most once every 15 minutes.
DEFAULT_REPEAT_MINUTES = 15


@dataclasses.dataclass(frozen=True)
class Delivery:
    """How alert emails are paced. Read by the sender on every event."""

    quiet_on: bool = False
    quiet_from: str = "22:00"
    quiet_to: str = "06:00"
    repeat_minutes: int = DEFAULT_REPEAT_MINUTES

    def quiet_at(self, local: datetime) -> bool:
        """Is this local wall-clock time inside the quiet hours?"""
        if not self.quiet_on or self.quiet_from == self.quiet_to:
            return False
        now = local.time()
        start = _parse_time(self.quiet_from, "quiet_from")
        end = _parse_time(self.quiet_to, "quiet_to")
        if start < end:
            return start <= now < end
        return now >= start or now < end      # across midnight: 22:00 to 06:00

    def quiet_ends(self, local: datetime) -> datetime:
        """The next local instant the quiet hours end, after `local`."""
        end = _parse_time(self.quiet_to, "quiet_to")
        at = local.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
        return at if at > local else at + timedelta(days=1)


def delivery(saved: dict) -> Delivery:
    """The pacing in force, from the saved rows. Bad rows fall back, never raise."""
    try:
        return Delivery(
            quiet_on=str(saved.get("quiet_on", "0")) == "1",
            quiet_from=str(saved.get("quiet_from", "22:00")),
            quiet_to=str(saved.get("quiet_to", "06:00")),
            repeat_minutes=int(saved.get("repeat_minutes", DEFAULT_REPEAT_MINUTES)))
    except (TypeError, ValueError):
        log.exception("saved alert pacing could not be read; using the defaults")
        return Delivery()


def default_target_ratio(saved: dict) -> int:
    """Children per teacher a new room starts with: what was saved, else 6."""
    try:
        return int(saved.get("default_target_ratio", DEFAULT_TARGET_RATIO))
    except (TypeError, ValueError):
        return DEFAULT_TARGET_RATIO


def parent_messages(saved: dict) -> dict[str, bool]:
    """Which messages to parents are on: what was saved, else the defaults."""
    return {k: (str(saved[f"parent_msg_{k}"]) == "1" if f"parent_msg_{k}" in saved
                else default) for k, default in PARENT_MESSAGES.items()}


def timezone_name(default: str, saved: dict) -> str:
    return str(saved.get("timezone") or default)


def clip_retention_days(default: int, saved: dict) -> int:
    try:
        return int(saved.get("clip_retention_days", default))
    except (TypeError, ValueError):
        return default


#: The clip retention in force, for the sweeps that run outside a request.
#: Set at start-up from what was saved and again by every save, so a change in
#: Settings reaches the next sweep without a restart. None means engine.yaml's.
_clip_days: int | None = None


def clip_days(default: int) -> int:
    return _clip_days if _clip_days is not None else default


def set_clip_days(days: int | None) -> None:
    global _clip_days
    _clip_days = days

def report_times(saved: dict) -> tuple[str, str]:
    """`(daily, weekly)` report times as "HH:MM": what was saved, else the
    defaults. A bad saved row falls back, never raises."""
    out = []
    for key, default in (("daily_report_time", DEFAULT_DAILY_REPORT_TIME),
                         ("weekly_report_time", DEFAULT_WEEKLY_REPORT_TIME)):
        try:
            out.append(_parse_time(str(saved.get(key) or default), key)
                       .strftime("%H:%M"))
        except (TypeError, ValueError):
            out.append(default)
    return out[0], out[1]


def picture_retention_days(saved: dict) -> int:
    """Days an unknown face's picture is kept: what was saved, else 30."""
    try:
        days = int(saved.get("unknown_picture_days", DEFAULT_PICTURE_DAYS))
    except (TypeError, ValueError):
        return DEFAULT_PICTURE_DAYS
    return days if days in PICTURE_DAYS else DEFAULT_PICTURE_DAYS


#: The picture retention in force, for sweeps that run outside a request. Set
#: at start-up and by every save, like `_clip_days`. None means the default.
_picture_days: int | None = None


def picture_days() -> int:
    return _picture_days if _picture_days is not None else DEFAULT_PICTURE_DAYS


def set_picture_days(days: int | None) -> None:
    global _picture_days
    _picture_days = days


def _minutes(text: str) -> int:
    t = _parse_time(text, "window")
    return t.hour * 60 + t.minute


def _clock_text(minutes: int) -> str:
    minutes = max(0, min(minutes, 23 * 60 + 59))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_window(text: str, key: str = "window") -> tuple[str, str]:
    """`"HH:MM-HH:MM"` as two `"HH:MM"`. ValueError says what is wrong."""
    parts = str(text).split("-")
    if len(parts) != 2:
        raise ValueError(f"{key}: use two times, like 07:30-09:00")
    start = _parse_time(parts[0].strip(), key).strftime("%H:%M")
    end = _parse_time(parts[1].strip(), key).strftime("%H:%M")
    if start >= end:
        raise ValueError(f"{key} must end after it starts")
    return start, end


def windows(hours: HoursConfig, saved: dict) -> dict[str, tuple[str, str]]:
    """The arrival and pickup windows in force: what was saved, else from the
    nursery's hours - arrival is opening to 90 minutes later, pickup is the
    last 180 minutes before closing."""
    opening, closing = _minutes(hours.start.strftime("%H:%M")), \
        _minutes(hours.end.strftime("%H:%M"))
    out = {
        "arrival": (_clock_text(opening), _clock_text(opening + ARRIVAL_MINUTES)),
        "pickup": (_clock_text(closing - PICKUP_MINUTES), _clock_text(closing)),
    }
    for kind in ("arrival", "pickup"):
        text = saved.get(f"{kind}_window")
        if text:
            try:
                out[kind] = parse_window(text, f"{kind}_window")
            except ValueError:
                log.warning("saved %s window could not be read; using the default",
                            kind)
    return out


SCHEMA = """
CREATE TABLE IF NOT EXISTS site_setting (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);
"""


class SiteSettingsStore:
    """Key/value rows. One connection, one lock, like every store here."""

    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close_db(self) -> None:
        with self._lock:
            self._conn.close()

    def get_all(self) -> dict:
        """Every saved key. `working_days` comes back as a list of ints."""
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM site_setting").fetchall()
        saved: dict = {}
        for row in rows:
            if row["key"] not in KEYS:
                continue
            saved[row["key"]] = (json.loads(row["value"])
                                 if row["key"] == "working_days" else row["value"])
        return saved

    # Rows that hold a secret (the website link code, spec 033). They live in
    # the same table but are NOT in `KEYS`, so `get_all()` - and with it
    # `GET /settings` - can never return them.
    PRIVATE_KEYS = ("website_link", "supabase_jwks", "website_accounts")

    def get_private(self, key: str) -> str | None:
        if key not in self.PRIVATE_KEYS:
            raise ValueError(f"not a private setting: {key}")
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM site_setting WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def put_private(self, key: str, value: str) -> None:
        if key not in self.PRIVATE_KEYS:
            raise ValueError(f"not a private setting: {key}")
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO site_setting (key, value, updated_at, updated_by)"
                " VALUES (?, ?, ?, 'engine')"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value,"
                " updated_at = excluded.updated_at",
                (key, value, datetime.now(timezone.utc).isoformat()))

    def delete_private(self, key: str) -> None:
        if key not in self.PRIVATE_KEYS:
            raise ValueError(f"not a private setting: {key}")
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM site_setting WHERE key = ?", (key,))

    def save(self, values: dict, actor: str) -> None:
        """Write these keys, all or none. Unknown keys are refused."""
        unknown = [k for k in values if k not in KEYS]
        if unknown:
            raise ValueError(f"not a site setting: {', '.join(sorted(unknown))}")
        at = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn:
            for key, value in values.items():
                text = json.dumps(sorted(set(value))) if key == "working_days" else str(value)
                self._conn.execute(
                    "INSERT INTO site_setting (key, value, updated_at, updated_by)"
                    " VALUES (?, ?, ?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value = excluded.value,"
                    " updated_at = excluded.updated_at,"
                    " updated_by = excluded.updated_by",
                    (key, text, at, actor))


def overlay(base: HoursConfig, saved: dict) -> HoursConfig:
    """`base` with the saved values laid over it. ValueError says what is wrong."""
    changes: dict = {}
    for key, field in (("hours_from", "start"), ("hours_to", "end"),
                       ("late_cutoff", "late_cutoff")):
        if key in saved:
            changes[field] = _parse_time(saved[key], key)
    for key in ("term_from", "term_to"):
        if key in saved:
            text = str(saved[key]).strip()
            if text:
                try:
                    date.fromisoformat(text)
                except ValueError:
                    raise ValueError(f"{key}: {text!r} is not a date (YYYY-MM-DD)") from None
            changes[key] = text
    if "working_days" in saved:
        changes["working_days"] = frozenset(saved["working_days"])
    hours = dataclasses.replace(base, **changes)
    reason = hours.problem()
    if reason:
        raise ValueError(reason)
    return hours


def checked_changes(base: HoursConfig, saved: dict, changes: dict) -> dict:
    """The changes to store, after checking them against what is already saved.

    Raises ValueError with the reason; nothing is touched. The name is trimmed
    and may not be blank, because a blank one would hide the school's own name
    in the top bar.
    """
    changes = dict(changes)
    if "name" in changes:
        changes["name"] = str(changes["name"]).strip()
        if not changes["name"]:
            raise ValueError("the site name cannot be blank")
    if "timezone" in changes and changes["timezone"] not in TIMEZONES:
        raise ValueError(f"{changes['timezone']!r} is not one of the time zones offered")
    if "timezone" in changes:
        try:
            from zoneinfo import ZoneInfo

            ZoneInfo(changes["timezone"])
        except Exception as exc:
            raise ValueError(f"this machine cannot read the time zone "
                             f"{changes['timezone']!r} ({exc}); install tzdata") from None
    if "clip_retention_days" in changes:
        changes["clip_retention_days"] = int(changes["clip_retention_days"])
        if changes["clip_retention_days"] not in CLIP_DAYS:
            raise ValueError("event clips can be kept for "
                             + ", ".join(str(d) for d in CLIP_DAYS) + " days")
    if "repeat_minutes" in changes:
        changes["repeat_minutes"] = int(changes["repeat_minutes"])
        if changes["repeat_minutes"] not in REPEAT_MINUTES:
            raise ValueError("the same alert can repeat every "
                             + ", ".join(str(m) for m in REPEAT_MINUTES) + " minutes")
    if "unknown_picture_days" in changes:
        changes["unknown_picture_days"] = int(changes["unknown_picture_days"])
        if changes["unknown_picture_days"] not in PICTURE_DAYS:
            raise ValueError("an unknown face's picture can be kept for "
                             + ", ".join(str(d) for d in PICTURE_DAYS) + " days")
    if "default_target_ratio" in changes:
        from vg.events.rooms import TARGET_RATIO
        try:
            changes["default_target_ratio"] = int(changes["default_target_ratio"])
        except (TypeError, ValueError):
            raise ValueError("the default ratio is a whole number") from None
        if not TARGET_RATIO[0] <= changes["default_target_ratio"] <= TARGET_RATIO[1]:
            raise ValueError(f"the default ratio is {TARGET_RATIO[0]} to "
                             f"{TARGET_RATIO[1]} children per teacher")
    for key in [k for k in changes if k.startswith("parent_msg_")]:
        changes[key] = "1" if changes[key] in (True, "1", 1) else "0"
    for key in ("arrival_window", "pickup_window"):
        if key in changes:
            start, end = parse_window(changes[key], key)
            changes[key] = f"{start}-{end}"
    if "quiet_on" in changes:
        changes["quiet_on"] = "1" if changes["quiet_on"] in (True, "1", 1) else "0"
    for key in ("quiet_from", "quiet_to", "daily_report_time", "weekly_report_time"):
        if key in changes:
            changes[key] = _parse_time(str(changes[key]), key).strftime("%H:%M")
    pacing = delivery({**saved, **changes})
    if pacing.quiet_on and pacing.quiet_from == pacing.quiet_to:
        raise ValueError("quiet hours must start and end at different times")
    overlay(base, {**saved, **changes})
    return changes
