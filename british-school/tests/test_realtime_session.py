"""T026 — RealtimeSession lifecycle + concurrent-session rejection."""

import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
import yaml

from tracking.camera_source import CameraSource
from tracking.enroll_db import EnrolledPerson
from tracking.realtime_session import (
    RealtimeSession,
    SessionBusyError,
    _SESSION_LOCK,
)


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


def _writable_users_yaml(tmp: Path, operator: str) -> Path:
    path = tmp / "users.yaml"
    path.write_text(
        yaml.safe_dump({"admins": [], "operators": [operator]}),
        encoding="utf-8",
    )
    return path


def _session_with_mocks(audit_path: Path) -> RealtimeSession:
    from tracking.audit_logger import AuditLogger

    detector = MagicMock()
    detector.detect_persons.return_value = []  # no people → no re-ID calls
    reid = MagicMock()
    display = MagicMock()
    display.update.return_value = -1  # never quit via key
    alert = MagicMock()
    audit = AuditLogger(audit_path)

    return RealtimeSession(
        detector=detector,
        reid_engine=reid,
        display=display,
        alert_manager=alert,
        audit_logger=audit,
    )


def _start_in_thread(session, users_path, cameras, profile):
    t = threading.Thread(
        target=session.run,
        kwargs={
            "cameras": cameras,
            "profile": profile,
            "operator": "op1",
            "users_path": users_path,
            "show_window": False,
        },
        daemon=True,
    )
    t.start()
    return t


def test_session_start_and_stop_clean():
    # Ensure lock is released between tests (paranoia).
    if _SESSION_LOCK.locked():
        try:
            _SESSION_LOCK.release()
        except RuntimeError:
            pass

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        users = _writable_users_yaml(tmp, "op1")
        audit = tmp / "audit.jsonl"
        profile = _mock_profile()

        session = _session_with_mocks(audit)
        # No real cameras — but session needs at least one CameraSource.
        # CameraSource init needs to pass validation of shape only, not open.
        cam = CameraSource(source_type="webcam", source_value=0, display_name="Mock")

        t = _start_in_thread(session, users, [cam], profile)
        time.sleep(0.3)
        session.stop()
        t.join(timeout=3.0)
        assert not t.is_alive(), "session did not stop within 3s"


def test_concurrent_session_rejected():
    if _SESSION_LOCK.locked():
        try:
            _SESSION_LOCK.release()
        except RuntimeError:
            pass

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        users = _writable_users_yaml(tmp, "op1")
        audit = tmp / "audit.jsonl"
        profile = _mock_profile()

        session_a = _session_with_mocks(audit)
        session_b = _session_with_mocks(audit)
        cam = CameraSource(source_type="webcam", source_value=0, display_name="Mock")

        t = _start_in_thread(session_a, users, [cam], profile)
        # Give session_a time to acquire the lock
        time.sleep(0.15)

        try:
            with pytest.raises(SessionBusyError):
                session_b.run(
                    cameras=[cam], profile=profile, operator="op1",
                    users_path=users, show_window=False,
                )
        finally:
            session_a.stop()
            t.join(timeout=3.0)
