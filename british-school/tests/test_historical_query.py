"""T033 — HistoricalQuery end-to-end with mocked detector/reid.

Covers:
  - positive path: matching reid scores → ≥1 confirmed sighting
  - negative path: all below-threshold scores → 0 confirmed sightings
  - validation: end <= start raises ValueError
  - busy: a second concurrent run raises QueryBusyError
  - auth:   unauthorized operator → AccessDeniedError + access_denied=True audit
"""

from __future__ import annotations

import json
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
import yaml

from tracking.audit_logger import AuditLogger
from tracking.camera_source import CameraSource
from tracking.enroll_db import EnrolledPerson
from tracking.historical_query import (
    HistoricalQuery,
    QueryBusyError,
    _QUERY_LOCK,
)
from tracking.roles import AccessDeniedError


# ---------------------------------------------------------------- fixtures


def _mock_profile() -> EnrolledPerson:
    return EnrolledPerson(
        profile_id="test-pid",
        name="Test Person",
        role="Teacher",
        department="Science",
        staff_student_id="ST-001",
        face_embeddings=[np.zeros(512, dtype=np.float32)],
        body_embeddings=[np.zeros(512, dtype=np.float32)],
    )


def _users_yaml(tmp: Path, operator: str) -> Path:
    path = tmp / "users.yaml"
    path.write_text(
        yaml.safe_dump({"admins": [], "operators": [operator]}),
        encoding="utf-8",
    )
    return path


def _rtsp_camera() -> CameraSource:
    # A syntactically valid rtsp source — never opened because frames_iter_fn is injected.
    return CameraSource(
        source_type="ip_camera",
        source_value="rtsp://0.0.0.0:554/test",
        display_name="Test Cam",
        camera_id="cam-test",
    )


def _release_lock_if_held() -> None:
    if _QUERY_LOCK.locked():
        try:
            _QUERY_LOCK.release()
        except RuntimeError:
            pass


def _synthetic_frames(n: int) -> list[tuple[datetime, np.ndarray]]:
    base = datetime(2026, 4, 20, 8, 0, 0)
    return [
        (base + timedelta(seconds=i), np.zeros((480, 640, 3), dtype=np.uint8))
        for i in range(n)
    ]


def _make_query(
    audit_path: Path,
    *,
    reid_score: float,
    sightings_dir: Path,
) -> HistoricalQuery:
    detector = MagicMock()
    detector.detect_persons.return_value = [
        {"box": [10, 20, 100, 200], "confidence": 0.9},
    ]
    reid = MagicMock()
    reid.score_person.return_value = (reid_score, "HIGH" if reid_score >= 0.80 else "LOW")

    audit = AuditLogger(audit_path)
    q = HistoricalQuery(
        detector=detector,
        reid_engine=reid,
        audit_logger=audit,
    )
    # Redirect sighting thumbnails to a tmp dir so tests don't touch the real data/.
    q._builder._sightings_root = sightings_dir  # type: ignore[attr-defined]
    return q


# -------------------------------------------------------------------- tests


def test_positive_match_produces_confirmed_sighting():
    _release_lock_if_held()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        q = _make_query(
            audit_path=tmp / "audit.jsonl",
            reid_score=0.82,
            sightings_dir=tmp / "sightings",
        )
        users = _users_yaml(tmp, "op1")

        frames = _synthetic_frames(5)

        def frames_iter_fn(_cam, _s, _e, _fps):
            return iter(frames)

        result = q.run(
            cameras=[_rtsp_camera()],
            profile=_mock_profile(),
            time_window_start=datetime(2026, 4, 20, 8, 0, 0),
            time_window_end=datetime(2026, 4, 20, 8, 0, 30),
            operator="op1",
            users_path=users,
            frames_iter_fn=frames_iter_fn,
        )

    assert result.status == "COMPLETE"
    assert len(result.confirmed) >= 1
    assert result.confirmed[0].confidence_label == "HIGH"


def test_negative_match_returns_zero_confirmed():
    _release_lock_if_held()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        q = _make_query(
            audit_path=tmp / "audit.jsonl",
            reid_score=0.20,      # below 0.48 threshold → UNCERTAIN
            sightings_dir=tmp / "sightings",
        )
        users = _users_yaml(tmp, "op1")

        frames = _synthetic_frames(3)

        def frames_iter_fn(_cam, _s, _e, _fps):
            return iter(frames)

        result = q.run(
            cameras=[_rtsp_camera()],
            profile=_mock_profile(),
            time_window_start=datetime(2026, 4, 20, 8, 0, 0),
            time_window_end=datetime(2026, 4, 20, 8, 0, 30),
            operator="op1",
            users_path=users,
            frames_iter_fn=frames_iter_fn,
        )

    assert result.status == "COMPLETE"
    assert len(result.confirmed) == 0
    assert len(result.uncertain) >= 1


def test_rejects_zero_or_negative_window():
    _release_lock_if_held()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        q = _make_query(
            audit_path=tmp / "audit.jsonl",
            reid_score=0.9,
            sightings_dir=tmp / "sightings",
        )
        users = _users_yaml(tmp, "op1")

        with pytest.raises(ValueError):
            q.run(
                cameras=[_rtsp_camera()],
                profile=_mock_profile(),
                time_window_start=datetime(2026, 4, 20, 9, 0, 0),
                time_window_end=datetime(2026, 4, 20, 9, 0, 0),
                operator="op1",
                users_path=users,
                frames_iter_fn=lambda *_: iter([]),
            )


def test_concurrent_query_rejected():
    _release_lock_if_held()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        users = _users_yaml(tmp, "op1")

        # Build a query A whose iterator blocks so we can observe the lock.
        block = threading.Event()
        release = threading.Event()

        def slow_iter(_cam, _s, _e, _fps):
            block.set()
            release.wait(timeout=3.0)
            return iter([])

        q_a = _make_query(
            audit_path=tmp / "audit_a.jsonl",
            reid_score=0.9,
            sightings_dir=tmp / "sightings_a",
        )
        q_b = _make_query(
            audit_path=tmp / "audit_b.jsonl",
            reid_score=0.9,
            sightings_dir=tmp / "sightings_b",
        )

        t = threading.Thread(
            target=q_a.run,
            kwargs={
                "cameras": [_rtsp_camera()],
                "profile": _mock_profile(),
                "time_window_start": datetime(2026, 4, 20, 8, 0, 0),
                "time_window_end": datetime(2026, 4, 20, 8, 0, 30),
                "operator": "op1",
                "users_path": users,
                "frames_iter_fn": slow_iter,
            },
            daemon=True,
        )
        t.start()
        assert block.wait(timeout=3.0), "slow iter never started — lock semantics broken"

        try:
            with pytest.raises(QueryBusyError):
                q_b.run(
                    cameras=[_rtsp_camera()],
                    profile=_mock_profile(),
                    time_window_start=datetime(2026, 4, 20, 8, 0, 0),
                    time_window_end=datetime(2026, 4, 20, 8, 0, 30),
                    operator="op1",
                    users_path=users,
                    frames_iter_fn=lambda *_: iter([]),
                )
        finally:
            release.set()
            t.join(timeout=3.0)


def test_unauthorized_operator_writes_access_denied_audit():
    _release_lock_if_held()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        audit_path = tmp / "audit.jsonl"
        q = _make_query(
            audit_path=audit_path,
            reid_score=0.9,
            sightings_dir=tmp / "sightings",
        )
        users = _users_yaml(tmp, "someone-else")

        with pytest.raises(AccessDeniedError):
            q.run(
                cameras=[_rtsp_camera()],
                profile=_mock_profile(),
                time_window_start=datetime(2026, 4, 20, 8, 0, 0),
                time_window_end=datetime(2026, 4, 20, 8, 0, 30),
                operator="intruder",
                users_path=users,
                frames_iter_fn=lambda *_: iter([]),
            )

        lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["access_denied"] is True
        assert entry["mode"] == "historical"
        assert entry["status"] == "FAILED"
