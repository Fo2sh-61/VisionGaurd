"""The running cloud trial on one box, and switching it on, off or over.

The trial is the developer's alone (owner, 8 Dec 2026): it is switched on and
its limits are set from the developer console on the owner's PC, through the
signed `/developer/cloud` command. A site's own admin never sees it. What the
developer saves is kept in the developer settings (`developer.get("cloud")`)
and laid over `engine.yaml`'s `cloud:` block, which is only the seed.

`CloudRuntime.apply(cloud)` stops whatever trial is running and builds the new
one, so a save takes effect at once, without restarting the engine. It needs
no other feature switched on (rule 9): it has its own frame tray on the bus
and reads enrolled names straight from the person table, so the name filter
works whether or not attendance is running.

Nothing here raises. A trial that cannot be built is `problem`, which the
developer console shows (rule 8).
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

KEY_ENV = "GEMINI_API_KEY"


def to_raw(cloud) -> dict[str, Any]:
    """A `CloudConfig` as the dict `CloudConfig.parse` reads."""
    limits = {}
    for model, limit in cloud.limits.items():
        entry: dict[str, int] = {"per_day": limit.per_day}
        if limit.per_minute:
            entry["per_minute"] = limit.per_minute
        if limit.tokens_per_minute:
            entry["tokens_per_minute"] = limit.tokens_per_minute
        limits[model] = entry
    return {
        "enabled": cloud.enabled,
        "hours": {"from": cloud.hours_from.strftime("%H:%M"),
                  "to": cloud.hours_to.strftime("%H:%M")},
        "sweep_every_min": cloud.sweep_every_min,
        "model": cloud.model,
        "second_model": cloud.second_model,
        "overflow_model": cloud.overflow_model,
        "alert_reserve": cloud.alert_reserve,
        "cameras": list(cloud.cameras),
        "limits": limits,
    }


def effective(seed, saved: dict | None):
    """`engine.yaml`'s cloud block with the developer's saved settings over it.

    A saved block that no longer parses (an older version, a hand edit) is
    ignored with a log line: the seed is safe, a half-read block is not."""
    from vg.config import CloudConfig, ConfigError

    if not saved:
        return seed
    try:
        return CloudConfig.parse({**to_raw(seed), **saved}, "developer cloud")
    except ConfigError:
        log.exception("cloud: the saved developer settings do not parse; using engine.yaml")
        return seed


def enrolled_names(database: Path | str) -> Callable[[], list[str]]:
    """Every enrolled person's name, read fresh each time, from the person table.

    Raising is the describer's cue to drop the note (it never risks one it
    could not check)."""
    def read() -> list[str]:
        from vg import db

        conn = db.connect(Path(database))
        try:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='person'").fetchone()
            if not exists:
                return []
            return [r["name"] for r in conn.execute("SELECT name FROM person") if r["name"]]
        finally:
            conn.close()
    return read


class CloudRuntime:
    """Holds the one running `CloudTrial` and replaces it on `apply`."""

    def __init__(self, database: Path | str | None, bus, registry, site_timezone: str,
                 names: Callable[[], list[str]] | None = None,
                 describer_factory: Callable[[Any], Any] | None = None,
                 clock: Callable[[], datetime] | None = None,
                 start_threads: bool = True) -> None:
        self._database = database
        self._bus = bus
        self._registry = registry
        self._tz_name = site_timezone
        self._names = names or (enrolled_names(database) if database else (lambda: []))
        self._describer_factory = describer_factory or self._default_describer
        self._clock = clock
        self._start_threads = start_threads
        self._lock = threading.Lock()
        self.trial = None
        self.tray = None
        self.config = None
        self._problem: str | None = None

    # -- building -----------------------------------------------------------

    def _default_describer(self, cloud):
        from vg.cloud.describe import Describer

        key = os.getenv(KEY_ENV, "").strip()
        if not key:
            return None                    # the trial says "no key", sends nothing
        return Describer(cloud.model, key, names=self._names)

    def _cameras(self, cloud) -> Callable[[], list[tuple[str, str]]]:
        """Trial cameras that are switched on, in roster order, with their names."""
        def read() -> list[tuple[str, str]]:
            workers = getattr(self._registry, "workers", {}) or {}
            on = [(cid, w.config.name or cid) for cid, w in workers.items()]
            if cloud.cameras:
                wanted = set(cloud.cameras)
                on = [c for c in on if c[0] in wanted]
            return on
        return read

    def apply(self, cloud) -> None:
        """Stop the running trial and start `cloud`. Never raises."""
        with self._lock:
            self._stop_locked()
            self.config = cloud
            self._problem = None
            if not cloud.enabled:
                return
            try:
                from vg.cloud import guard as G
                from vg.cloud.outbox import Outbox
                from vg.cloud.uploader import CloudTrial
                from vg.events.cloud_notes import CloudNoteStore
                from vg.features.cloud_describe import CloudFrameTray

                cameras = self._cameras(cloud)
                tray = CloudFrameTray(self._bus, [c for c, _ in cameras()])
                clock = self._clock or G.utc_now
                db = self._database
                notes_db = db if db is not None else ":memory:"
                trial = CloudTrial(
                    cloud, ZoneInfo(self._tz_name),
                    G.QuotaGuard.from_config(cloud, db, clock),
                    Outbox(db), CloudNoteStore(notes_db),
                    self._describer_factory(cloud), cameras, tray.latest, clock)
                if self._start_threads:
                    tray.start()
                    trial.start()
                self.tray, self.trial = tray, trial
                log.info("cloud trial started on %d camera(s)", len(cameras()))
            except Exception as exc:                        # noqa: BLE001 - rule 8
                log.exception("cloud trial failed to start")
                self._problem = f"The cloud trial failed to start ({type(exc).__name__}: {exc})."

    def _stop_locked(self) -> None:
        trial, tray = self.trial, self.tray
        self.trial = self.tray = None
        if trial is not None:
            trial.stop()
            for part in (trial.guard, trial.outbox, trial.notes):
                try:
                    part.close_db()
                except Exception:                           # noqa: BLE001
                    pass
        if tray is not None:
            tray.stop()

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    # -- reading ------------------------------------------------------------

    @property
    def problem(self) -> str | None:
        """Why the trial could not start, or what its last tick hit."""
        trial = self.trial
        return self._problem or (trial.problem if trial is not None else None)

    def status(self):
        """The running trial's status, or why there is none."""
        from vg.cloud.uploader import OFF, CloudStatus

        trial = self.trial
        if trial is not None:
            return trial.status()
        if self._problem:
            return CloudStatus(OFF, self._problem)
        return CloudStatus(OFF, "The cloud trial is switched off.")
