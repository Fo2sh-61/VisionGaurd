"""
RealtimeSession — live multi-camera tracking orchestrator (User Story 1).

Starts one `CameraReader` thread per source (poc2 reader pattern), reads
the latest frame from each, runs detection + re-ID, draws the composite
display, beeps on confirmed (HIGH/MEDIUM) matches, and collects
`Sighting` objects. Single-session enforced by a module-level lock.

PDF generation at session end runs automatically when `reports_dir` is
set (default `data/reports/`). Thumbnails for each sighting are written
to `data/sightings/<session_id>/` during the loop so the report can
embed them. Callers may override both via constructor args or pass an
explicit `report_hook` to the `run(...)` call.
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import yaml

from .alert import AlertManager
from .audit_logger import AuditLogger
from .camera_source import CameraSource
from .detector import PersonDetector
from .display import TrackingDisplay
from .enroll_db import EnrolledPerson
from .reid_engine import ReIDEngine
from .report_generator import ReportGenerator
from .roles import require_operator
from .sighting import Sighting


_REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _REPO_ROOT / "config" / "tracking_config.yaml"
_DEFAULT_REPORTS_DIR = _REPO_ROOT / "data" / "reports"
_DEFAULT_SIGHTINGS_DIR = _REPO_ROOT / "data" / "sightings"

# Module-level single-session lock. Acquired by `run()`; released on exit.
_SESSION_LOCK = threading.Lock()

# FFmpeg options for RTSP readers (mirrors CameraSource.open).
_RTSP_FFMPEG_OPTIONS = (
    "rtsp_transport;tcp"
    "|fflags;nobuffer"
    "|flags;low_delay"
    "|max_delay;0"
    "|reorder_queue_size;0"
    "|stimeout;5000000"
)


class SessionBusyError(RuntimeError):
    """Raised when a second session is started while one is already running."""


# ------------------------------------------------------------------ reader


class CameraReader:
    """
    Reader thread for one camera. Holds the latest frame in a lock-
    protected buffer. Auto-reconnects on stream drop. Adapted from
    poc2/reader.py, bound to a CameraSource rather than a raw value.
    """

    def __init__(self, source: CameraSource, reconnect_backoff_s: float = 3.0):
        self.source = source
        self._frame: np.ndarray | None = None
        self._frame_captured_at: float | None = None  # monotonic
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._backoff = reconnect_backoff_s
        self._stop_event = threading.Event()

    def start(self) -> None:
        self._running = True
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"reader-{self.source.camera_id}"
        )
        self._thread.start()

    def stop(self, join_timeout: float = 2.0) -> None:
        self._running = False
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=join_timeout)

    def get_frame(self) -> tuple[np.ndarray | None, float | None]:
        """Return (latest_frame_copy_or_None, monotonic_capture_time_or_None)."""
        with self._lock:
            if self._frame is None:
                return None, None
            return self._frame.copy(), self._frame_captured_at

    def _connect(self) -> cv2.VideoCapture | None:
        if self.source.source_type in ("ip_camera", "dvr_channel"):
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = _RTSP_FFMPEG_OPTIONS
            cap = cv2.VideoCapture(str(self.source.source_value), cv2.CAP_FFMPEG)
        else:
            cap = cv2.VideoCapture(int(self.source.source_value))
        return cap if cap is not None and cap.isOpened() else None

    def _run(self) -> None:
        cap: cv2.VideoCapture | None = None
        while self._running:
            if cap is None or not cap.isOpened():
                cap = self._connect()
                if cap is None:
                    if self._stop_event.wait(timeout=self._backoff):
                        break
                    continue
            ok, frame = cap.read()
            if not ok:
                cap.release()
                cap = None
                if self._stop_event.wait(timeout=self._backoff):
                    break
                continue
            t = time.monotonic()
            with self._lock:
                self._frame = frame
                self._frame_captured_at = t
        if cap is not None:
            cap.release()


# ------------------------------------------------------------------ session


@dataclass
class SessionResult:
    session_id: str
    operator: str
    person_profile_id: str
    camera_ids: list[str]
    started_at: datetime
    stopped_at: datetime | None
    stop_reason: str
    status: str
    sightings: list[Sighting] = field(default_factory=list)
    latency_ms_median: float | None = None
    report_path: Path | None = None


def _load_config(path: Path = _CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


class RealtimeSession:
    """
    Orchestrates a live tracking session. One session may run at a time;
    attempting to start a second while one is running raises
    `SessionBusyError`.
    """

    def __init__(
        self,
        detector: PersonDetector | None = None,
        reid_engine: ReIDEngine | None = None,
        display: TrackingDisplay | None = None,
        alert_manager: AlertManager | None = None,
        audit_logger: AuditLogger | None = None,
        config_path: str | Path = _CONFIG_PATH,
        reports_dir: str | Path | None = _DEFAULT_REPORTS_DIR,
        sightings_dir: str | Path | None = _DEFAULT_SIGHTINGS_DIR,
    ):
        self.config_path = Path(config_path)
        self._cfg = _load_config(self.config_path)

        self._detector = detector
        self._reid = reid_engine
        self._display = display
        self._alert = alert_manager or AlertManager(self.config_path)
        self._audit = audit_logger or AuditLogger()
        self._reports_dir = Path(reports_dir) if reports_dir is not None else None
        self._sightings_dir = Path(sightings_dir) if sightings_dir is not None else None

        self._stop_event = threading.Event()
        self._running_flag = False
        self._result: SessionResult | None = None

    @property
    def sightings(self) -> list[Sighting]:
        return list(self._result.sightings) if self._result else []

    def stop(self) -> None:
        """Signal the run loop to exit. Idempotent."""
        self._stop_event.set()

    def is_running(self) -> bool:
        return self._running_flag

    # ----------------------------------------------------------- thumbnails

    def _save_thumbnail(
        self, session_id: str, sighting_id: str, crop: np.ndarray,
    ) -> Path | None:
        if self._sightings_dir is None or crop is None or crop.size == 0:
            return None
        out_dir = self._sightings_dir / session_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{sighting_id}.jpg"
        ok = cv2.imwrite(str(out_path), crop)
        return out_path if ok else None

    # ----------------------------------------------------------- report hook

    def _make_default_report_hook(
        self, profile: EnrolledPerson,
    ) -> Callable[[SessionResult], Path | None]:
        reports_dir = self._reports_dir

        def _hook(result: SessionResult) -> Path | None:
            if reports_dir is None:
                return None
            reports_dir.mkdir(parents=True, exist_ok=True)
            out = reports_dir / f"{result.session_id}.pdf"
            confirmed = [s for s in result.sightings if not s.is_uncertain]
            uncertain = [s for s in result.sightings if s.is_uncertain]
            return ReportGenerator().generate_report(
                result, profile, confirmed, uncertain, out,
            )

        return _hook

    # --------------------------------------------------------------- run

    def run(
        self,
        cameras: list[CameraSource],
        profile: EnrolledPerson,
        operator: str,
        timeout_min: int | None = None,
        *,
        users_path: str | Path | None = None,
        show_window: bool = True,
        report_hook: Callable[[SessionResult], Path | None] | None = None,
    ) -> SessionResult:
        """
        Start the session and block until stopped, timed out, or all
        camera readers die. Returns the `SessionResult`. Raises
        `SessionBusyError` if another session is running.
        """
        if not _SESSION_LOCK.acquire(blocking=False):
            raise SessionBusyError("another real-time session is already running")
        self._running_flag = True
        self._stop_event.clear()

        session_id = str(uuid.uuid4())
        started_at = datetime.now()
        stop_reason = "operator_stopped"
        status = "RUNNING"
        latencies_ms: list[float] = []
        sightings_so_far: list[Sighting] = []

        # Role check — failure writes an access_denied audit entry and exits.
        try:
            if users_path is not None:
                require_operator(operator, users_path)
            else:
                require_operator(operator)
        except Exception as exc:
            self._audit.write({
                "entry_id": str(uuid.uuid4()),
                "mode": "realtime",
                "parent_id": session_id,
                "operator": operator,
                "person_profile_id": profile.profile_id,
                "person_name": profile.name,
                "camera_ids": [c.camera_id for c in cameras],
                "started_at": started_at.isoformat(),
                "ended_at": datetime.now().isoformat(),
                "status": "FAILED",
                "confirmed_count": 0,
                "uncertain_count": 0,
                "export_triggered": False,
                "access_denied": True,
            })
            self._running_flag = False
            _SESSION_LOCK.release()
            raise

        if self._detector is None:
            self._detector = PersonDetector()
        if self._reid is None:
            self._reid = ReIDEngine()
        if self._display is None and show_window:
            self._display = TrackingDisplay()

        deadline = (
            time.monotonic() + float(timeout_min) * 60.0
            if timeout_min is not None else None
        )

        # Launch reader threads ------------------------------------------------
        readers = [CameraReader(c) for c in cameras]
        for r in readers:
            r.start()

        cross_cam_threshold = float(self._cfg["thresholds"]["cross_camera_match"])

        try:
            while not self._stop_event.is_set():
                if deadline is not None and time.monotonic() >= deadline:
                    stop_reason = "timeout"
                    break

                latest_frames: dict[str, np.ndarray] = {}
                capture_times: dict[str, float] = {}
                any_alive = False
                for reader in readers:
                    frame, ts = reader.get_frame()
                    if frame is None:
                        continue
                    any_alive = True
                    latest_frames[reader.source.camera_id] = frame
                    capture_times[reader.source.camera_id] = ts or time.monotonic()

                if not any_alive:
                    # Wait briefly for readers to produce first frames
                    time.sleep(0.05)
                    continue

                # Detection + re-ID per camera
                new_sightings: list[Sighting] = []
                for cam_id, frame in latest_frames.items():
                    source_obj = next(r.source for r in readers if r.source.camera_id == cam_id)
                    detections = self._detector.detect_persons(frame)
                    for det in detections:
                        x1, y1, x2, y2 = det["box"]
                        h, w = frame.shape[:2]
                        x1 = max(0, x1); y1 = max(0, y1)
                        x2 = min(w, x2); y2 = min(h, y2)
                        crop = frame[y1:y2, x1:x2]
                        if crop.size == 0:
                            continue
                        score, label = self._reid.score_person(crop, profile)
                        is_uncertain = score < cross_cam_threshold
                        sighting_id = str(uuid.uuid4())
                        thumb_path = self._save_thumbnail(
                            session_id, sighting_id, crop,
                        )
                        sighting = Sighting(
                            sighting_id=sighting_id,
                            parent_id=session_id,
                            camera_id=cam_id,
                            camera_display_name=source_obj.display_name,
                            timestamp=datetime.now(),
                            confidence_score=float(score),
                            confidence_label=label,
                            is_uncertain=is_uncertain,
                            thumbnail_path=thumb_path,
                            box=(x1, y1, x2, y2),
                        )
                        new_sightings.append(sighting)
                        sightings_so_far.append(sighting)

                        # Latency: capture-to-sighting event
                        cap_t = capture_times.get(cam_id)
                        if cap_t is not None:
                            latencies_ms.append((time.monotonic() - cap_t) * 1000.0)

                        # Alert on HIGH/MEDIUM only
                        if label in ("HIGH", "MEDIUM"):
                            self._alert.beep()

                # Render
                if self._display is not None:
                    key = self._display.update(latest_frames, sightings_so_far)
                    if key in (ord("q"), ord("Q")):
                        stop_reason = "operator_stopped"
                        break

        except Exception:
            status = "FAILED"
            stop_reason = "error"
            raise
        finally:
            for r in readers:
                r.stop()
            if self._display is not None:
                self._display.close()
            self._running_flag = False
            _SESSION_LOCK.release()

        stopped_at = datetime.now()
        status = "COMPLETE" if status != "FAILED" else "FAILED"

        median_latency = (
            float(sorted(latencies_ms)[len(latencies_ms) // 2])
            if latencies_ms else None
        )

        self._result = SessionResult(
            session_id=session_id,
            operator=operator,
            person_profile_id=profile.profile_id,
            camera_ids=[c.camera_id for c in cameras],
            started_at=started_at,
            stopped_at=stopped_at,
            stop_reason=stop_reason,
            status=status,
            sightings=sightings_so_far,
            latency_ms_median=median_latency,
        )

        # Report generation — explicit hook overrides default behaviour.
        effective_hook = report_hook
        if effective_hook is None and self._reports_dir is not None:
            effective_hook = self._make_default_report_hook(profile)
        if effective_hook is not None:
            try:
                self._result.report_path = effective_hook(self._result)
            except Exception:
                self._result.report_path = None

        confirmed = [s for s in sightings_so_far if not s.is_uncertain]
        uncertain = [s for s in sightings_so_far if s.is_uncertain]
        self._audit.write({
            "entry_id": str(uuid.uuid4()),
            "mode": "realtime",
            "parent_id": session_id,
            "operator": operator,
            "person_profile_id": profile.profile_id,
            "person_name": profile.name,
            "camera_ids": [c.camera_id for c in cameras],
            "started_at": started_at.isoformat(),
            "ended_at": stopped_at.isoformat(),
            "status": status,
            "confirmed_count": len(confirmed),
            "uncertain_count": len(uncertain),
            "export_triggered": self._result.report_path is not None,
            "access_denied": False,
        })

        return self._result
