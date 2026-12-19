"""
HistoricalQuery — retrospective multi-camera person search (User Story 1).

Given one or more camera sources and a time window, scan footage via
`FootageReader` at 1fps (configurable), run `PersonDetector` +
`ReIDEngine` per frame against a single `EnrolledPerson`, then hand
raw detections to `SightingBuilder` for dedup / sort / UNCERTAIN split.

Concurrency contract: only one historical query may run at a time
(module-level `_QUERY_LOCK`). A second `.run(...)` while the lock is
held raises `QueryBusyError`.

Source dispatch:
  - `ip_camera` / `dvr_channel` → `FootageReader.iter_frames_rtsp(...)`
  - `webcam` → rejected (no time-seek support)
  - per-camera `clip_overrides` mapping (by `camera_id`) routes to
    `FootageReader.iter_frames_clip(...)` — used by tests and by
    operators running historical queries against exported clips.

Audit: exactly one entry is written at completion (or on access denial)
to `data/audit/audit.jsonl`, mirroring the RealtimeSession contract.
"""

from __future__ import annotations

import sys
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

import numpy as np
import yaml

from .audit_logger import AuditLogger
from .camera_source import CameraSource
from .detector import PersonDetector
from .enroll_db import EnrolledPerson
from .footage_reader import FootageReader
from .reid_engine import ReIDEngine
from .report_generator import ReportGenerator
from .roles import require_operator
from .sighting import Sighting
from .sighting_builder import SightingBuilder


_REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _REPO_ROOT / "config" / "tracking_config.yaml"
_DEFAULT_REPORTS_DIR = _REPO_ROOT / "data" / "reports"

_QUERY_LOCK = threading.Lock()


class QueryBusyError(RuntimeError):
    """Raised when a second historical query starts while one is running."""


@dataclass
class QueryResult:
    query_id: str
    operator: str
    person_profile_id: str
    camera_ids: list[str]
    time_window_start: datetime
    time_window_end: datetime
    submitted_at: datetime
    completed_at: datetime | None
    status: str
    confirmed: list[Sighting] = field(default_factory=list)
    uncertain: list[Sighting] = field(default_factory=list)
    report_path: Path | None = None


def _load_config(path: Path = _CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


FramesIterFn = Callable[
    [CameraSource, datetime, datetime, float],
    Iterator[tuple[datetime, np.ndarray]],
]


class HistoricalQuery:
    """Orchestrator for Historical Search Mode."""

    def __init__(
        self,
        detector: PersonDetector | None = None,
        reid_engine: ReIDEngine | None = None,
        footage_reader: FootageReader | None = None,
        sighting_builder: SightingBuilder | None = None,
        audit_logger: AuditLogger | None = None,
        config_path: str | Path = _CONFIG_PATH,
        reports_dir: str | Path | None = _DEFAULT_REPORTS_DIR,
    ):
        self.config_path = Path(config_path)
        self._cfg = _load_config(self.config_path)

        self._detector = detector
        self._reid = reid_engine
        self._reader = footage_reader or FootageReader()
        self._builder = sighting_builder or SightingBuilder(config_path=self.config_path)
        self._audit = audit_logger or AuditLogger()
        self._reports_dir = Path(reports_dir) if reports_dir is not None else None

        self._result: QueryResult | None = None

    @property
    def result(self) -> QueryResult | None:
        return self._result

    # ----------------------------------------------------------- report hook

    def _make_default_report_hook(
        self, profile: EnrolledPerson,
    ) -> Callable[[QueryResult], Path | None]:
        reports_dir = self._reports_dir

        def _hook(result: QueryResult) -> Path | None:
            if reports_dir is None:
                return None
            reports_dir.mkdir(parents=True, exist_ok=True)
            out = reports_dir / f"{result.query_id}.pdf"
            return ReportGenerator().generate_report(
                result, profile, result.confirmed, result.uncertain, out,
            )

        return _hook

    # --------------------------------------------------------------- dispatch

    def _default_frames_iter(
        self,
        camera: CameraSource,
        start_dt: datetime,
        end_dt: datetime,
        fps: float,
        clip_overrides: dict[str, str] | None,
    ) -> Iterator[tuple[datetime, np.ndarray]]:
        if clip_overrides and camera.camera_id in clip_overrides:
            return self._reader.iter_frames_clip(
                clip_overrides[camera.camera_id], start_dt, end_dt, fps,
            )
        if camera.source_type == "webcam":
            raise ValueError(
                f"camera {camera.camera_id!r} is a webcam — historical mode "
                f"requires an RTSP source with time-seek or a local clip override"
            )
        return self._reader.iter_frames_rtsp(
            str(camera.source_value), start_dt, end_dt, fps,
        )

    # --------------------------------------------------------------------- run

    def run(
        self,
        cameras: list[CameraSource],
        profile: EnrolledPerson,
        time_window_start: datetime,
        time_window_end: datetime,
        operator: str,
        *,
        users_path: str | Path | None = None,
        clip_overrides: dict[str, str] | None = None,
        frames_iter_fn: FramesIterFn | None = None,
        progress_stream=None,
        report_hook: Callable[[QueryResult], Path | None] | None = None,
    ) -> QueryResult:
        """
        Execute the historical scan synchronously. Returns a `QueryResult`
        with confirmed + uncertain Sightings populated. Raises
        `QueryBusyError` if another query is already running.
        """
        if time_window_end <= time_window_start:
            raise ValueError(
                "time_window_end must be strictly greater than time_window_start"
            )

        if not _QUERY_LOCK.acquire(blocking=False):
            raise QueryBusyError("another historical query is already running")

        query_id = str(uuid.uuid4())
        submitted_at = datetime.now()
        status = "RUNNING"
        camera_ids = [c.camera_id for c in cameras]

        # Role check — failure writes an access_denied audit entry and exits.
        try:
            if users_path is not None:
                require_operator(operator, users_path)
            else:
                require_operator(operator)
        except Exception:
            self._audit.write({
                "entry_id": str(uuid.uuid4()),
                "mode": "historical",
                "parent_id": query_id,
                "operator": operator,
                "person_profile_id": profile.profile_id,
                "person_name": profile.name,
                "camera_ids": camera_ids,
                "started_at": submitted_at.isoformat(),
                "ended_at": datetime.now().isoformat(),
                "status": "FAILED",
                "confirmed_count": 0,
                "uncertain_count": 0,
                "export_triggered": False,
                "access_denied": True,
            })
            _QUERY_LOCK.release()
            raise

        if self._detector is None:
            self._detector = PersonDetector()
        if self._reid is None:
            self._reid = ReIDEngine()

        fps = float(self._cfg["historical"]["frames_per_second"])
        progress = progress_stream if progress_stream is not None else sys.stderr

        raw_detections: list[dict] = []

        try:
            total_cams = len(cameras) or 1
            for cam_idx, camera in enumerate(cameras, start=1):
                print(
                    f"[historical] camera {cam_idx}/{total_cams} "
                    f"({camera.display_name}) — scanning "
                    f"{time_window_start.isoformat()} → {time_window_end.isoformat()}",
                    file=progress,
                    flush=True,
                )
                iterator: Iterator[tuple[datetime, np.ndarray]]
                if frames_iter_fn is not None:
                    iterator = frames_iter_fn(
                        camera, time_window_start, time_window_end, fps,
                    )
                else:
                    iterator = self._default_frames_iter(
                        camera, time_window_start, time_window_end, fps,
                        clip_overrides,
                    )

                window_seconds = max(
                    1.0, (time_window_end - time_window_start).total_seconds(),
                )
                last_pct = -1
                for frame_ts, frame in iterator:
                    detections = self._detector.detect_persons(frame)
                    for det in detections:
                        x1, y1, x2, y2 = det["box"]
                        h, w = frame.shape[:2]
                        x1 = max(0, x1); y1 = max(0, y1)
                        x2 = min(w, x2); y2 = min(h, y2)
                        crop = frame[y1:y2, x1:x2]
                        if crop.size == 0:
                            continue
                        score, _label = self._reid.score_person(crop, profile)
                        raw_detections.append({
                            "camera_id": camera.camera_id,
                            "camera_display_name": camera.display_name,
                            "timestamp": frame_ts,
                            "confidence_score": float(score),
                            "box": (x1, y1, x2, y2),
                            "crop": crop.copy(),
                            "face_score": None,
                            "body_score": None,
                        })

                    # Progress indicator: percentage of window processed.
                    elapsed = (frame_ts - time_window_start).total_seconds()
                    pct = min(100, int(100 * elapsed / window_seconds))
                    if pct > last_pct and pct % 10 == 0:
                        print(
                            f"[historical] {camera.display_name}: {pct}%",
                            file=progress, flush=True,
                        )
                        last_pct = pct

            confirmed, uncertain = self._builder.build(raw_detections, query_id)
            status = "COMPLETE"
        except Exception:
            status = "FAILED"
            confirmed, uncertain = [], []
            completed_at = datetime.now()
            self._result = QueryResult(
                query_id=query_id,
                operator=operator,
                person_profile_id=profile.profile_id,
                camera_ids=camera_ids,
                time_window_start=time_window_start,
                time_window_end=time_window_end,
                submitted_at=submitted_at,
                completed_at=completed_at,
                status=status,
                confirmed=confirmed,
                uncertain=uncertain,
            )
            self._audit.write({
                "entry_id": str(uuid.uuid4()),
                "mode": "historical",
                "parent_id": query_id,
                "operator": operator,
                "person_profile_id": profile.profile_id,
                "person_name": profile.name,
                "camera_ids": camera_ids,
                "started_at": submitted_at.isoformat(),
                "ended_at": completed_at.isoformat(),
                "status": status,
                "confirmed_count": 0,
                "uncertain_count": 0,
                "export_triggered": False,
                "access_denied": False,
            })
            raise
        finally:
            _QUERY_LOCK.release()

        completed_at = datetime.now()
        self._result = QueryResult(
            query_id=query_id,
            operator=operator,
            person_profile_id=profile.profile_id,
            camera_ids=camera_ids,
            time_window_start=time_window_start,
            time_window_end=time_window_end,
            submitted_at=submitted_at,
            completed_at=completed_at,
            status=status,
            confirmed=confirmed,
            uncertain=uncertain,
        )

        effective_hook = report_hook
        if effective_hook is None and self._reports_dir is not None:
            effective_hook = self._make_default_report_hook(profile)
        if effective_hook is not None:
            try:
                self._result.report_path = effective_hook(self._result)
            except Exception:
                self._result.report_path = None

        self._audit.write({
            "entry_id": str(uuid.uuid4()),
            "mode": "historical",
            "parent_id": query_id,
            "operator": operator,
            "person_profile_id": profile.profile_id,
            "person_name": profile.name,
            "camera_ids": camera_ids,
            "started_at": submitted_at.isoformat(),
            "ended_at": completed_at.isoformat(),
            "status": status,
            "confirmed_count": len(confirmed),
            "uncertain_count": len(uncertain),
            "export_triggered": self._result.report_path is not None,
            "access_denied": False,
        })

        return self._result
