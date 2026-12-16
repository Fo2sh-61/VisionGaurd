"""Writes camera outages down, so "camera offline" is still an incident later.

Home derives a dark camera from the live workers and forgets it the moment the
camera returns. Incidents (spec 038, slice 4) keep every outage, so something
has to write the row. That is this thread, and it is separate from the alert
sender on purpose: sending can be switched off, and a camera that went dark
must still be kept (rule 9: a feature never needs another one switched on).

It uses the same two helpers Home and the sender use - `offline_cameras` and
`camera_item_id` - so a Home item and its incident carry one id, and one
acknowledgement answers both.

A restart in the middle of an outage: the engine cannot know when the camera
really went dark, so `since` falls back to the engine's own start (the same
as the sender today) and the new id is a new incident.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from vg.alerts.events import camera_item_id, offline_cameras

log = logging.getLogger(__name__)

#: How often the cameras are looked at. An outage only counts after
#: `camera_offline_minutes`, so half a minute is more than fine enough.
INTERVAL_SECONDS = 30.0


class OutageWriter:
    """One daemon thread. `tick(now)` is the whole job and is called by tests."""

    def __init__(self, store, workers: Callable[[], Mapping[str, Any]], minutes: float,
                 started_at: datetime | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._workers = workers
        self._minutes = float(minutes)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.started_at = started_at or self._clock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def tick(self, now: datetime | None = None) -> None:
        now = now or self._clock()
        workers = self._workers() or {}
        dark = offline_cameras(workers, now, self._minutes, self.started_at)
        for camera_id, since in dark.items():
            self._store.outage_open(camera_item_id(camera_id, since), camera_id,
                                    since, now)
        dark_ids = set(dark)
        for outage in self._store.open_outages():
            if outage.camera_id in dark_ids:
                # Still dark. A different `since` is a different outage id, so
                # an older open row for this camera is closed below only when
                # the camera is no longer dark at all.
                if outage.item_id == camera_item_id(
                        outage.camera_id, dark[outage.camera_id]):
                    continue
            worker = workers.get(outage.camera_id)
            if worker is None:
                # Removed from the roster: the outage is over, not "back".
                self._store.outage_close(outage.item_id, now)
                continue
            try:
                back = worker.status == "ok"
            except Exception:                     # torn down mid-read: look again later
                continue
            if back or outage.camera_id in dark_ids:
                self._store.outage_close(outage.item_id, now)

    @property
    def alive(self) -> bool:
        """The thread is running. False before `start` and after `stop`."""
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self) -> None:
        if self._thread is not None:
            return

        def run() -> None:
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception:                 # noqa: BLE001
                    log.exception("the camera outage writer failed")
                if self._stop.wait(INTERVAL_SECONDS):
                    break

        self._thread = threading.Thread(target=run, name="camera-outages", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=5.0)
