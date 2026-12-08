"""The trial's one thread: sweep timer, alert frames, outbox flush.

Shaped like `remote/report.py::Reporter`: a daemon thread that wakes every few
seconds, does one `tick()`, and keeps a small state for System Health. It
never raises, never holds shutdown up (daemon thread, 10 s timeout on every
call), and needs no other feature switched on (rule 9). Nothing here can
delay an edge alert: `alert()` only puts frames in the outbox and returns.

The states System Health shows (data-model.md):

* `off` - the trial is not switched on.
* `waiting_for_limits` - switched on, but nobody has entered the real free
  limits (gate G1), or the limits entered do not fit one sweep a day. Nothing
  is sent.
* `on` - working. Outside nursery hours it is still `on`, sending nothing.
* `paused_quota` - today's allowance is used on every sweep model. Says when it
  comes back: 00:00 Pacific.
* `cloud_unreachable` - the last call could not reach the provider. Says
  since when. Alert frames wait; stale sweeps are dropped.

Nothing is sent outside nursery hours (P37-FR-004, SC-001): no sweep is built,
no alert frames are queued, and the outbox is not flushed.
"""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

import numpy as np

from vg.cloud import guard as G
from vg.cloud import mosaic as M
from vg.cloud import outbox as O
from vg.cloud.describe import Describer, DescribeFailed
from vg.events.cloud_notes import CloudNote, CloudNoteStore

log = logging.getLogger(__name__)

OFF, WAITING, ON, PAUSED, UNREACHABLE = (
    "off", "waiting_for_limits", "on", "paused_quota", "cloud_unreachable")
STATES = (OFF, WAITING, ON, PAUSED, UNREACHABLE)

TICK_S = 15.0
#: A camera whose last frame is older than this is drawn as offline.
FRESH_S = 120.0
#: An item that fails with an unknown error this many times is given up on.
GIVE_UP_AFTER = 3
#: At most this many calls per tick, so one tick never runs for minutes.
PER_TICK = 12

#: Reasons that mean the call never reached the provider, or we cannot tell.
_NETWORK = ("offline", "timeout")


@dataclass(frozen=True)
class CloudStatus:
    state: str
    reason: str
    since: datetime | None = None          # cloud_unreachable: since when
    resets_at: datetime | None = None      # paused_quota (and always known): 00:00 Pacific
    used_today: int | None = None          # main model, Pacific day
    limit_today: int | None = None         # main model's real daily limit
    every_min: int | None = None           # the sweep interval in use
    reduced: bool = False                  # the interval was stretched to fit
    waiting_alerts: int = 0                # alert frames in the outbox


Tray = Callable[[str], "tuple[datetime, np.ndarray] | None"]
Cameras = Callable[[], "Sequence[tuple[str, str]]"]


class CloudTrial:
    """The subsystem. Built once at engine start; off unless configured on."""

    def __init__(self, config, site_tz: tzinfo, guard: G.QuotaGuard, outbox: O.Outbox,
                 notes: CloudNoteStore, describer: Describer | None,
                 cameras: Cameras, tray: Tray,
                 clock: Callable[[], datetime] = G.utc_now,
                 tick_s: float = TICK_S) -> None:
        self.config = config                # a config.CloudConfig
        self._tz = site_tz
        self.guard = guard
        self.outbox = outbox
        self.notes = notes
        self.describer = describer
        self._cameras = cameras
        self._tray = tray
        self._clock = clock
        self._tick_s = tick_s
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_sweep: datetime | None = None
        self._unreachable_since: datetime | None = None
        self._unreachable_why: str | None = None
        self.problem: str | None = None     # set when a tick itself failed

    # -- time ---------------------------------------------------------------

    def in_hours(self, now: datetime) -> bool:
        local = now.astimezone(self._tz).time()
        return self.config.hours_from <= local < self.config.hours_to

    def _open_minutes(self) -> int:
        start = self.config.hours_from.hour * 60 + self.config.hours_from.minute
        end = self.config.hours_to.hour * 60 + self.config.hours_to.minute
        return max(0, end - start)

    def plan(self) -> G.SweepPlan | None:
        """The sweep interval that fits today's allowance: every sweep model's,
        less the alert reserve on the models that also describe alerts."""
        mosaics = math.ceil(len(self._cameras()) / M.PER_MOSAIC)
        available = sum(self.guard.sweep_allowance(m) for m in self._models(G.SWEEP))
        return G.plan_sweeps(mosaics, self._open_minutes(), self.config.sweep_every_min,
                             available)

    # -- state --------------------------------------------------------------

    def _models(self, kind: str) -> list[str]:
        """In order of preference: the main model, the second Gemini pool,
        then - sweeps only - the last overflow model."""
        order = [self.guard.main_model, self.config.second_model]
        if kind == G.SWEEP:
            order.append(self.config.overflow_model)
        return [m for m in order if m]

    def _pick(self, kind: str, now: datetime) -> tuple[str | None, str | None]:
        """The model a `kind` request may use now, and why not if none.

        QUOTA only when every model is used up for the day; a model that is
        merely busy this minute makes the answer PER_MINUTE (try again soon)."""
        reasons = []
        for model in self._models(kind):
            decision = self.guard.allow(model, kind, now)
            if decision.ok:
                return model, None
            reasons.append(decision.reason)
        if G.PER_MINUTE in reasons:
            return None, G.PER_MINUTE
        return None, reasons[0] if reasons else G.NO_LIMITS

    def _sweep_model(self, now: datetime) -> tuple[str | None, str | None]:
        return self._pick(G.SWEEP, now)

    def status(self) -> CloudStatus:
        now = self._clock()
        if not self.config.enabled:
            return CloudStatus(OFF, "The cloud trial is switched off.")
        resets = self.guard.resets_at(now)
        limit = self.guard.limit(self.guard.main_model)
        common = dict(resets_at=resets,
                      used_today=self.guard.used(self.guard.main_model, now),
                      limit_today=limit.per_day if limit else None,
                      waiting_alerts=self.outbox.count(O.ALERT_FRAMES))
        if self.describer is None:
            return CloudStatus(WAITING, "No Gemini key is set (GEMINI_API_KEY in "
                               "engine/.env). Nothing is sent.", **common)
        if not self.guard.configured:
            return CloudStatus(WAITING, "Waiting for the real free limits to be entered. "
                               "Nothing is sent until then.", **common)
        plan = self.plan()
        if plan is None:
            return CloudStatus(WAITING, "The limits entered do not fit even one sweep a "
                               "day. Nothing is sent.", **common)
        common.update(every_min=plan.every_min, reduced=plan.reduced)
        with self._lock:
            since, why = self._unreachable_since, self._unreachable_why
        if since is not None:
            return CloudStatus(UNREACHABLE, f"The AI service cannot be reached ({why}).",
                               since=since, **common)
        model, reason = self._sweep_model(now)
        if model is None and reason == G.QUOTA:
            return CloudStatus(PAUSED, "Cloud description paused: free quota used.",
                               **common)
        if not self.in_hours(now):
            return CloudStatus(ON, "Outside nursery hours: nothing is sent.", **common)
        if model is not None and model != self.guard.main_model:
            return CloudStatus(ON, f"Using {model} for sweeps: the main model's "
                               "allowance is used.", **common)
        return CloudStatus(ON, "Describing.", **common)

    # -- alert frames -------------------------------------------------------

    def alert(self, alert_id: str, camera_id: str, frames: Sequence[object],
              at: datetime) -> bool:
        """Queue up to three frames behind an alert the box raised.

        Returns at once and never raises: the alert itself has already gone
        out and must not wait for, or be changed by, this (P37-FR-005)."""
        try:
            if not self.config.enabled or not self.in_hours(at):
                return False
            blobs = []
            for frame in list(frames)[:3]:
                if isinstance(frame, (bytes, bytearray)):
                    blobs.append(bytes(frame))
                elif isinstance(frame, np.ndarray):
                    blobs.append(M.encode_frame(frame))
            if not blobs:
                return False
            self.outbox.put(O.ALERT_FRAMES, {"alert_id": str(alert_id),
                                             "camera_id": str(camera_id),
                                             "at": at.isoformat()}, blobs, at)
            return True
        except Exception:                                   # noqa: BLE001
            log.exception("cloud: alert frames could not be queued")
            return False

    # -- the sweep ----------------------------------------------------------

    def _build_sweep(self, now: datetime) -> int:
        cameras = list(self._cameras())
        labels = dict(cameras)
        made = 0
        for group in M.plan_sweep([c for c, _ in cameras]):
            inputs = []
            for camera_id in group:
                image = None
                got = self._tray(camera_id)
                if got is not None:
                    at, img = got
                    if (now - at).total_seconds() <= FRESH_S:
                        image = img
                inputs.append(M.TileInput(camera_id, labels.get(camera_id) or camera_id, image))
            mosaic = M.build_mosaic(inputs)
            self.outbox.put(O.SWEEP, {"tiles": [
                {"number": t.number, "camera_id": t.camera_id, "label": t.label,
                 "offline": t.offline} for t in mosaic.tiles]}, [mosaic.jpeg], now)
            made += 1
        return made

    def _sweep_due(self, now: datetime, every_min: int) -> bool:
        return self._last_sweep is None or \
            now - self._last_sweep >= timedelta(minutes=every_min)

    # -- one tick -----------------------------------------------------------

    def tick(self) -> CloudStatus:
        """Build a sweep if due, drop stale ones, send what may go. Never raises."""
        try:
            self._tick()
            self.problem = None
        except Exception as exc:                            # noqa: BLE001
            log.exception("cloud: a tick failed")
            self.problem = f"The cloud trial hit an error ({type(exc).__name__})."
        return self.status()

    def _tick(self) -> None:
        now = self._clock()
        if not self.config.enabled or self.describer is None or not self.guard.configured:
            return
        plan = self.plan()
        if plan is None:
            return
        every_s = plan.every_min * 60
        self.outbox.drop_stale_sweeps(now, every_s)
        if not self.in_hours(now):
            return
        model, _ = self._sweep_model(now)
        if model is not None and self._sweep_due(now, plan.every_min):
            self._build_sweep(now)
            self._last_sweep = now
        self._flush(now)

    def _flush(self, now: datetime) -> None:
        skipped: set[int] = set()
        for _ in range(PER_TICK):
            item = next((i for i in self.outbox.items() if i.id not in skipped), None)
            if item is None:
                return
            if item.kind == O.ALERT_FRAMES:
                model, _ = self._pick(G.ALERT, now)
                if model is None:
                    skipped.add(item.id)        # waits; sweeps may still use Gemma
                    continue
            else:
                model, _ = self._sweep_model(now)
                if model is None:
                    skipped.add(item.id)
                    continue
            full = self.outbox.get(item.id)
            if full is None:
                continue
            if not self._send(full, model, now):
                return                           # the provider is unreachable: stop here

    def _send(self, item: O.Item, model: str, now: datetime) -> bool:
        """One call. False only when the provider could not be reached."""
        try:
            if item.kind == O.ALERT_FRAMES:
                answer = self.describer.alert(item.payload["camera_id"], item.blobs, model)
                at = datetime.fromisoformat(item.payload["at"])
                alert_id = item.payload["alert_id"]
                source = "alert"
            else:
                mosaic = M.Mosaic(item.blobs[0] if item.blobs else b"", tuple(
                    M.Tile(t["number"], t["camera_id"], t["label"], t["offline"])
                    for t in item.payload["tiles"]))
                answer = self.describer.sweep(mosaic, model)
                at, alert_id, source = item.created_at, None, "sweep"
        except DescribeFailed as failed:
            return self._failed(item, model, failed.reason, now)
        self.guard.record(model, answer.tokens, now)
        for note in answer.notes:
            self.notes.add(CloudNote(note.camera_id, at, source, answer.model,
                                     note.text, note.reason, alert_id))
        self.outbox.done(item.id)
        with self._lock:
            self._unreachable_since = self._unreachable_why = None
        return True

    def _failed(self, item: O.Item, model: str, reason: str, now: datetime) -> bool:
        if reason != "offline":
            # It may have reached the provider; a call that might have counted
            # is counted, so the guard errs towards stopping early.
            self.guard.record(model, 0, now)
        if reason in _NETWORK:
            self.outbox.failed(item.id, reason)
            with self._lock:
                if self._unreachable_since is None:
                    self._unreachable_since = now
                self._unreachable_why = reason
            return False
        with self._lock:
            self._unreachable_since = self._unreachable_why = None
        if reason == "busy":
            self.guard.exhaust(model, now)      # the provider's word beats our count
            self.outbox.failed(item.id, reason)
            return True
        if reason == "refused" or item.attempts + 1 >= GIVE_UP_AFTER:
            why = "refused" if reason == "refused" else "failed"
            for camera_id, at, source, alert_id in self._targets(item):
                self.notes.add(CloudNote(camera_id, at, source, model, None, why, alert_id))
            self.outbox.done(item.id)
            return True
        self.outbox.failed(item.id, reason)
        return True

    @staticmethod
    def _targets(item: O.Item):
        if item.kind == O.ALERT_FRAMES:
            yield (item.payload["camera_id"], datetime.fromisoformat(item.payload["at"]),
                   "alert", item.payload["alert_id"])
        else:
            for t in item.payload["tiles"]:
                yield t["camera_id"], item.created_at, "sweep", None

    # -- the thread ---------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="cloud-trial", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(self._tick_s):
            self.tick()
