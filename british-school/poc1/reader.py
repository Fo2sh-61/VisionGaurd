"""
reader.py — FrameReader
Single responsibility: keep a fresh raw frame slot from the RTSP stream.

Design:
  • cap.grab() in a tight loop — no decode overhead, drains DVR buffer
  • cap.retrieve() on every iteration — latest decoded frame always ready
  • Lock + reference swap (not a Queue) — simpler, sufficient at single-camera scale
  • Auto-reconnect with 3 s backoff on any grab() failure
  • get_frame() returns None while disconnected — inference shows placeholder
"""

import os
import threading
import time

import cv2
import numpy as np

import config


class FrameReader:
    def __init__(self) -> None:
        self._frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        # FFmpeg low-latency options only apply to RTSP URLs, not local webcams
        if isinstance(config.RTSP_URL, str):
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = config.FFMPEG_OPTIONS
        self._running = True
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="frame-reader"
        )
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def get_frame(self) -> np.ndarray | None:
        """Return the latest raw BGR frame, or None if not yet connected."""
        with self._lock:
            return self._frame

    # ── Internal ──────────────────────────────────────────────────────────────

    def _run(self) -> None:
        """Outer reconnect loop — runs for the lifetime of the reader thread."""
        while self._running:
            print("[CAM] Connecting...")
            # Use default backend for webcam (int), CAP_FFMPEG for RTSP
            backend = cv2.CAP_FFMPEG if isinstance(config.RTSP_URL, str) else cv2.CAP_ANY
            cap = cv2.VideoCapture(config.RTSP_URL, backend)

            if not cap.isOpened():
                print("[CAM] Failed to open stream — retrying in 3 s")
                cap.release()
                time.sleep(3)
                continue

            # Drain stale DVR buffer frames on connect (skip for local webcam)
            if isinstance(config.RTSP_URL, str):
                for _ in range(8):
                    cap.grab()

            print("[CAM] Connected. Streaming at ~15 fps")

            self._inner_loop(cap)

            cap.release()
            # Null the slot so inference shows "Reconnecting..." placeholder
            with self._lock:
                self._frame = None

            if self._running:
                print("[CAM] Disconnected — retrying in 3 s")
                time.sleep(3)

    def _inner_loop(self, cap: cv2.VideoCapture) -> None:
        """Inner grab loop — exits on grab failure or stop() call."""
        while self._running:
            if not cap.grab():
                # grab() failure = stream dropped; outer loop handles reconnect
                return

            ret, frame = cap.retrieve()
            if not ret or frame is None:
                continue

            # Resize to inference resolution if DVR delivers a different size
            if frame.shape[1] != config.FRAME_W or frame.shape[0] != config.FRAME_H:
                frame = cv2.resize(
                    frame,
                    (config.FRAME_W, config.FRAME_H),
                    interpolation=cv2.INTER_LINEAR,
                )

            with self._lock:
                self._frame = frame   # atomic reference swap
