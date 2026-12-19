"""
Multi-camera frame reader — one thread per camera.
"""

import os
import threading
import time

import cv2
import numpy as np

import config


class CameraReader:
    """Reads frames from a single camera source in a background thread."""

    def __init__(self, name: str, source):
        self.name   = name
        self.source = source
        self._frame: np.ndarray | None = None
        self._lock    = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None

        # Set FFmpeg options for RTSP
        if isinstance(source, str):
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = config.FFMPEG_OPTIONS

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"reader-{self.name}")
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def get_frame(self) -> np.ndarray | None:
        with self._lock:
            return self._frame

    def _run(self) -> None:
        cap = None
        while self._running:
            if cap is None or not cap.isOpened():
                cap = self._connect()
                if cap is None:
                    time.sleep(3)
                    continue

            ret, frame = cap.read()
            if not ret:
                print(f"[{self.name}] Frame drop — reconnecting...")
                cap.release()
                cap = None
                time.sleep(3)
                continue

            frame = cv2.resize(
                frame, (config.FRAME_W, config.FRAME_H),
                interpolation=cv2.INTER_LINEAR,
            )

            with self._lock:
                self._frame = frame

        if cap is not None:
            cap.release()

    def _connect(self) -> cv2.VideoCapture | None:
        print(f"[{self.name}] Connecting to {self.source}...")
        if isinstance(self.source, int):
            cap = cv2.VideoCapture(self.source)
        else:
            cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)

        if cap.isOpened():
            print(f"[{self.name}] Connected.")
            return cap

        print(f"[{self.name}] Connection failed.")
        return None
