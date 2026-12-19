"""
Per-track frame buffer with sharpness-based selection.

Each tracked person gets a rolling buffer of their last N frames.
When a crossing event fires, we pick the sharpest frame from the buffer
instead of using the exact crossing frame (which is often motion-blurred).

Sharpness metric: variance of the Laplacian — higher = sharper.
"""

from collections import deque

import cv2
import numpy as np


BUFFER_SIZE = 10  # frames kept per track


def sharpness(frame: np.ndarray) -> float:
    """
    Laplacian variance of a centre crop — higher means sharper.
    Uses a 128×128 centre crop so cost is fixed and fast (~0.3ms).
    """
    h, w = frame.shape[:2]
    cy, cx = h // 2, w // 2
    r = 64
    crop = frame[max(cy-r,0):cy+r, max(cx-r,0):cx+r]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


class FrameBuffer:
    """
    Maintains a rolling buffer of recent frames for each track_id.
    Sharpness is computed once at push time — best() is O(n) read only.
    Thread-safe for single writer + single reader (inference + recognition threads).
    """

    def __init__(self, maxlen: int = BUFFER_SIZE):
        self.maxlen = maxlen
        # stores (sharpness_score, frame) tuples
        self._buffers: dict[int, deque] = {}

    def push(self, track_id: int, frame: np.ndarray) -> None:
        """Score and add a frame to this track's buffer."""
        if track_id not in self._buffers:
            self._buffers[track_id] = deque(maxlen=self.maxlen)
        score = sharpness(frame)
        self._buffers[track_id].append((score, frame))

    def best(self, track_id: int) -> np.ndarray | None:
        """
        Return the sharpest frame from this track's buffer.
        O(n) scan of pre-computed scores — fast.
        Returns None if the track has no frames.
        """
        buf = self._buffers.get(track_id)
        if not buf:
            return None
        return max(buf, key=lambda x: x[0])[1]

    def remove(self, track_id: int) -> None:
        """Drop a track's buffer (called when tracker loses the ID)."""
        self._buffers.pop(track_id, None)

    def active_tracks(self) -> list[int]:
        return list(self._buffers.keys())
