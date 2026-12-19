"""
FootageReader — seekable retrospective video source for Historical Mode.

Two input kinds:
  - Local `.mp4`/`.avi`/`.mov`/`.mkv` clip on disk (`iter_frames_clip`).
  - RTSP stream with Hikvision-style time-seek parameters
    (`iter_frames_rtsp`).

Both yield `(frame_datetime, frame_bgr)` tuples sampled at `fps`
(default 1fps per `tracking_config.yaml → historical.frames_per_second`).

For clips, frame timestamps are interpolated between `start_dt` and the
clip's intrinsic duration using the container's FPS metadata.

For RTSP, timestamps are interpolated over the requested wall-clock
window — the school DVR's embedded frame clock is not accessible from
the client, so we treat the stream as a uniform progression from
`start_dt` to `end_dt`.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np


_RTSP_FFMPEG_OPTIONS = (
    "rtsp_transport;tcp"
    "|fflags;nobuffer"
    "|flags;low_delay"
    "|max_delay;0"
    "|reorder_queue_size;0"
    "|stimeout;5000000"
)


def _hikvision_seek_url(base_url: str, start_dt: datetime, end_dt: datetime) -> str:
    """Append Hikvision `starttime` / `endtime` query parameters to an RTSP URL."""
    starttime = start_dt.strftime("%Y%m%dT%H%M%SZ")
    endtime = end_dt.strftime("%Y%m%dT%H%M%SZ")
    sep = "&" if "?" in base_url else "?"
    return f"{base_url}{sep}starttime={starttime}&endtime={endtime}"


class FootageReader:
    """Seekable video reader for Historical Mode."""

    def iter_frames_clip(
        self,
        path: str | Path,
        start_dt: datetime,
        end_dt: datetime,
        fps: float = 1.0,
    ) -> Iterator[tuple[datetime, np.ndarray]]:
        """
        Iterate frames from a local clip, sampling at `fps` frames per second.

        The yielded `frame_datetime` is `start_dt + frame_position_in_clip`;
        iteration ends when the clip is exhausted OR when the projected
        timestamp exceeds `end_dt`.
        """
        if end_dt <= start_dt:
            raise ValueError("end_dt must be strictly greater than start_dt")

        clip_path = str(path)
        if not Path(clip_path).exists():
            raise FileNotFoundError(f"clip not found: {clip_path}")

        cap = cv2.VideoCapture(clip_path)
        if not cap.isOpened():
            raise RuntimeError(f"cannot open clip: {clip_path}")

        try:
            orig_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            if orig_fps <= 0:
                orig_fps = 30.0
            step = max(1, int(round(orig_fps / float(fps))))
            frame_idx = 0
            while True:
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                if frame_idx % step == 0:
                    offset_s = frame_idx / orig_fps
                    ts = start_dt + timedelta(seconds=offset_s)
                    if ts > end_dt:
                        break
                    yield ts, frame
                frame_idx += 1
        finally:
            cap.release()

    def iter_frames_rtsp(
        self,
        rtsp_url: str,
        start_dt: datetime,
        end_dt: datetime,
        fps: float = 1.0,
    ) -> Iterator[tuple[datetime, np.ndarray]]:
        """
        Iterate frames from an RTSP source with Hikvision time-seek query
        parameters (`?starttime=...&endtime=...`), sampling at `fps`.

        Timestamps are interpolated uniformly across the requested window.
        """
        if end_dt <= start_dt:
            raise ValueError("end_dt must be strictly greater than start_dt")
        if not rtsp_url.startswith("rtsp://"):
            raise ValueError(f"rtsp_url must start with rtsp://, got {rtsp_url!r}")

        url = _hikvision_seek_url(rtsp_url, start_dt, end_dt)
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = _RTSP_FFMPEG_OPTIONS
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        if not cap.isOpened():
            raise RuntimeError(f"cannot open rtsp source: {rtsp_url}")

        window_seconds = (end_dt - start_dt).total_seconds()
        sample_interval_s = 1.0 / float(fps)
        deadline = time.monotonic() + window_seconds + 5.0  # safety margin

        try:
            next_sample_offset = 0.0
            stream_start = time.monotonic()
            while True:
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                elapsed = time.monotonic() - stream_start
                if elapsed < next_sample_offset:
                    continue
                ts = start_dt + timedelta(seconds=min(elapsed, window_seconds))
                if ts > end_dt:
                    break
                yield ts, frame
                next_sample_offset = elapsed + sample_interval_s
                if time.monotonic() > deadline:
                    break
        finally:
            cap.release()
