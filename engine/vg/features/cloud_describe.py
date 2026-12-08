"""The cloud trial's per-camera part: keep each camera's latest frame (spec 037).

The description itself spans nine cameras at once, so it lives in the
subsystem (`vg.cloud.uploader`). This worker only holds one recent frame per
camera in a tray for the next sweep to pick up. No model, no network, no
identity: it never looks at what is in the frame.

The tray is kept here rather than as the worker's `Result`, because
`RESULT_TTL_SECONDS` (3 s) is right for boxes on a live view and wrong for a
picture taken once a minute and used up to ten minutes later. The sweep
decides what is too old (`uploader.FRESH_S`), and an old frame is drawn as an
offline tile, never described as if it were now.
"""

from __future__ import annotations

import threading
from datetime import datetime

import numpy as np

from vg.features.base import FeatureWorker
from vg.ingest.framebus import FrameBus
from vg.ingest.source import Frame

#: One frame a minute: fresh enough for a 10-minute sweep, nearly free.
RATE_HZ = 1.0 / 60.0


class CloudFrameTray(FeatureWorker[None]):
    """Latest frame per camera, for the cloud trial's sweep."""

    def __init__(self, bus: FrameBus, cameras: list[str], rate_hz: float = RATE_HZ) -> None:
        super().__init__("cloud_describe", bus, cameras, rate_hz=rate_hz, boost_hz=0.0)
        self.device = "cpu"
        self._tray: dict[str, tuple[datetime, np.ndarray]] = {}
        self._tray_lock = threading.Lock()

    def analyse(self, frame: Frame) -> None:
        # A copy: the bus may hand the same array to other workers.
        with self._tray_lock:
            self._tray[frame.camera_id] = (frame.captured_at, frame.image.copy())
        return None

    def latest(self, camera_id: str) -> tuple[datetime, np.ndarray] | None:
        with self._tray_lock:
            return self._tray.get(camera_id)

    def _closing(self, camera_id: str) -> None:
        super()._closing(camera_id)
        with self._tray_lock:
            self._tray.pop(camera_id, None)
