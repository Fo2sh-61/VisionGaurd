"""
TrackingDisplay — multi-camera side-by-side OpenCV window.

One named window shows all camera feeds hstacked. The camera display
name, any person bounding box + confidence label, and a right-hand
sidebar listing recent sightings are all drawn as overlays — no row
stacking, so the composite keeps each camera's native frame height.

Research D-002: promoted pattern from poc2/app.py.
"""

from __future__ import annotations

from datetime import datetime

import cv2
import numpy as np

from .sighting import Sighting


# OpenCV is BGR.
_COLOR_HIGH = (0, 200, 0)            # green
_COLOR_MEDIUM = (0, 200, 200)        # yellow
_COLOR_LOW = (0, 140, 255)           # orange
_COLOR_UNCERTAIN = (120, 120, 120)   # grey

_COLOR_HEADER_BG = (40, 40, 40)
_COLOR_HEADER_FG = (240, 240, 240)
_COLOR_SIDEBAR_BG = (20, 20, 20)
_COLOR_SIDEBAR_FG = (230, 230, 230)

_SIDEBAR_WIDTH = 320
_SIDEBAR_MAX_ENTRIES = 8


def _label_color(label: str) -> tuple[int, int, int]:
    return {
        "HIGH": _COLOR_HIGH,
        "MEDIUM": _COLOR_MEDIUM,
        "LOW": _COLOR_LOW,
    }.get(label, _COLOR_UNCERTAIN)


def annotate_frame(
    frame: np.ndarray,
    camera_display_name: str,
    sightings_for_frame: list[Sighting],
) -> np.ndarray:
    """
    Draw camera name (top-left header strip) + sighting bounding boxes /
    confidence labels as an overlay on a copy of `frame`. Frame height
    is preserved — everything is drawn within the original shape.
    """
    out = frame.copy()
    h, w = out.shape[:2]

    # Camera-name header strip (drawn ON the frame, not stacked)
    strip_h = 26
    cv2.rectangle(out, (0, 0), (w, strip_h), _COLOR_HEADER_BG, -1)
    cv2.putText(
        out, camera_display_name, (8, 18),
        cv2.FONT_HERSHEY_SIMPLEX, 0.55, _COLOR_HEADER_FG, 1, cv2.LINE_AA,
    )

    for s in sightings_for_frame:
        if s.box is None:
            continue
        x1, y1, x2, y2 = s.box
        color = _label_color(s.confidence_label)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        caption = f"{s.confidence_label} {s.confidence_score:.2f}"
        (tw, th), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        ty_top = max(strip_h, y1 - th - 6)
        cv2.rectangle(out, (x1, ty_top), (x1 + tw + 6, ty_top + th + 6), color, -1)
        cv2.putText(
            out, caption, (x1 + 3, ty_top + th + 2),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA,
        )
    return out


def _pad_to_height(frame: np.ndarray, target_h: int) -> np.ndarray:
    h, w = frame.shape[:2]
    if h == target_h:
        return frame
    if h > target_h:
        return frame[:target_h]
    pad = np.zeros((target_h - h, w, 3), dtype=np.uint8)
    return np.vstack([frame, pad])


def _build_sidebar(sightings: list[Sighting], height: int) -> np.ndarray:
    panel = np.full((height, _SIDEBAR_WIDTH, 3), _COLOR_SIDEBAR_BG, dtype=np.uint8)
    cv2.putText(
        panel, "RECENT SIGHTINGS", (10, 22),
        cv2.FONT_HERSHEY_SIMPLEX, 0.55, _COLOR_SIDEBAR_FG, 1, cv2.LINE_AA,
    )
    cv2.line(panel, (0, 30), (_SIDEBAR_WIDTH, 30), (80, 80, 80), 1)

    recent = sightings[-_SIDEBAR_MAX_ENTRIES:][::-1]  # newest first
    y = 52
    for s in recent:
        color = _label_color(s.confidence_label)
        ts = s.timestamp.strftime("%H:%M:%S") if isinstance(s.timestamp, datetime) else str(s.timestamp)
        line1 = f"[{s.confidence_label}] {s.confidence_score:.2f}  {ts}"
        line2 = f"  {s.camera_display_name}"
        cv2.putText(panel, line1, (10, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.46, color, 1, cv2.LINE_AA)
        cv2.putText(panel, line2, (10, y + 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, _COLOR_SIDEBAR_FG, 1, cv2.LINE_AA)
        y += 42
        if y > height - 20:
            break
    return panel


class TrackingDisplay:
    """Single named cv2 window for the multi-camera real-time view."""

    def __init__(self, window_name: str = "tracking"):
        self.window_name = window_name
        self._window_created = False

    def build_frame(
        self,
        frames: dict[str, np.ndarray],
        sightings: list[Sighting] | None = None,
    ) -> np.ndarray:
        """
        Compose a single frame: each camera's latest frame (with overlay
        header + bboxes) hstacked left-to-right, followed by a sidebar of
        recent sightings. All camera frames are padded to equal height;
        the composite preserves that height (no stacked rows).
        """
        if not frames:
            return np.zeros((1, 1, 3), dtype=np.uint8)

        sightings = sightings or []
        sightings_by_cam: dict[str, list[Sighting]] = {}
        for s in sightings:
            sightings_by_cam.setdefault(s.camera_id, []).append(s)

        annotated: list[np.ndarray] = []
        for cam_id, frame in frames.items():
            annotated.append(
                annotate_frame(frame, cam_id, sightings_by_cam.get(cam_id, []))
            )

        target_h = max(f.shape[0] for f in annotated)
        padded = [_pad_to_height(f, target_h) for f in annotated]
        row = np.hstack(padded)

        sidebar = _build_sidebar(sightings, row.shape[0])
        return np.hstack([row, sidebar])

    def show(self, composite: np.ndarray) -> int:
        """Display the composite frame and return the last key pressed (or -1)."""
        if not self._window_created:
            cv2.namedWindow(self.window_name, cv2.WINDOW_AUTOSIZE)
            self._window_created = True
        cv2.imshow(self.window_name, composite)
        return cv2.waitKey(1) & 0xFF

    def update(
        self,
        frames: dict[str, np.ndarray],
        sightings: list[Sighting] | None = None,
    ) -> int:
        return self.show(self.build_frame(frames, sightings))

    def close(self) -> None:
        if self._window_created:
            try:
                cv2.destroyWindow(self.window_name)
            except cv2.error:
                pass
            self._window_created = False


def build_frame(
    frames: dict[str, np.ndarray],
    sightings: list[Sighting] | None = None,
) -> np.ndarray:
    """Module-level convenience so tests can call without instantiating."""
    return TrackingDisplay().build_frame(frames, sightings)
