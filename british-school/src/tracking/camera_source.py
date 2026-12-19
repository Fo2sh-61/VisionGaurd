"""
CameraSource abstraction — uniform interface for webcam / IP camera / DVR channel.

Per data-model.md § CameraSource and research.md § D-004.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

import cv2

SourceType = Literal["webcam", "ip_camera", "dvr_channel"]

# FFmpeg options for all RTSP sources — inherited from poc2 (proven on school DVR).
# Research D-004 / poc2 config.
_RTSP_FFMPEG_OPTIONS = (
    "rtsp_transport;tcp"
    "|fflags;nobuffer"
    "|flags;low_delay"
    "|max_delay;0"
    "|reorder_queue_size;0"
    "|stimeout;5000000"
)


@dataclass
class CameraSource:
    source_type: SourceType
    source_value: int | str
    display_name: str
    camera_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    location_label: str | None = None
    is_preconfigured: bool = False
    last_validated_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.source_type == "webcam":
            if not isinstance(self.source_value, int) or self.source_value < 0:
                raise ValueError(
                    f"webcam source_value must be non-negative int, got {self.source_value!r}"
                )
        else:
            if not isinstance(self.source_value, str) or not self.source_value.startswith("rtsp://"):
                raise ValueError(
                    f"{self.source_type} source_value must be an rtsp:// URL, got {self.source_value!r}"
                )
        if not self.display_name:
            raise ValueError("display_name is required")

    def _is_rtsp(self) -> bool:
        return self.source_type in ("ip_camera", "dvr_channel")

    def open(self) -> cv2.VideoCapture:
        """Open the underlying cv2.VideoCapture. Caller owns lifetime."""
        if self._is_rtsp():
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = _RTSP_FFMPEG_OPTIONS
            return cv2.VideoCapture(str(self.source_value), cv2.CAP_FFMPEG)
        return cv2.VideoCapture(int(self.source_value))

    def validate(self) -> tuple[bool, str]:
        """
        Pre-flight check — opens the source, confirms it is reachable, then closes.
        Returns (ok, message). Never raises.
        """
        cap: cv2.VideoCapture | None = None
        try:
            cap = self.open()
            if cap is None or not cap.isOpened():
                return False, f"cannot open source {self.source_value!r}"
            ok, _frame = cap.read()
            if not ok:
                return False, f"opened source but read failed: {self.source_value!r}"
            self.last_validated_at = datetime.now()
            return True, "ok"
        except Exception as exc:
            return False, f"validation exception: {exc}"
        finally:
            if cap is not None:
                cap.release()
