"""T027 — end-to-end capture-to-sighting latency from a virtual camera.

Plays `tests/fixtures/test_clip_30s.mp4` as a file-backed cv2.VideoCapture,
runs a RealtimeSession with a mock detector that returns one bbox per
frame and a mock reid_engine that returns a HIGH match, and asserts the
median capture-to-sighting latency is ≤ 2000ms.

Requires an enrolled fixture face+body combo; skipped if the clip is
absent. The mp4 path is dropped into the CameraSource as if it were an
RTSP URL — cv2.VideoCapture transparently accepts local files too.
"""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import yaml

from conftest import require_fixture
from tracking.camera_source import CameraSource
from tracking.enroll_db import EnrolledPerson
from tracking.realtime_session import RealtimeSession, _SESSION_LOCK


def _mock_profile() -> EnrolledPerson:
    return EnrolledPerson(
        profile_id="test-pid",
        name="Latency Test",
        role="Teacher",
        department="Science",
        staff_student_id="ST-100",
        face_embeddings=[np.zeros(512, dtype=np.float32)],
        body_embeddings=[np.zeros(512, dtype=np.float32)],
    )


def _mp4_camera_source(mp4_path: Path) -> CameraSource:
    """
    Build a CameraSource that opens an mp4. We bypass the constructor
    validator (which requires rtsp://) by setting attributes directly.
    """
    cs = CameraSource.__new__(CameraSource)
    cs.source_type = "ip_camera"
    cs.source_value = str(mp4_path)
    cs.display_name = "Latency Clip"
    cs.camera_id = "latency-clip"
    cs.location_label = None
    cs.is_preconfigured = False
    cs.last_validated_at = None
    return cs


def test_median_latency_under_2s():
    clip = require_fixture("test_clip_30s.mp4")

    if _SESSION_LOCK.locked():
        try:
            _SESSION_LOCK.release()
        except RuntimeError:
            pass

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        users = tmp / "users.yaml"
        users.write_text(
            yaml.safe_dump({"admins": [], "operators": ["op1"]}),
            encoding="utf-8",
        )

        # Mock detector returns one bbox per call — small CPU work only.
        detector = MagicMock()
        detector.detect_persons.side_effect = lambda frame: [
            {"box": [10, 10, min(200, frame.shape[1] - 1), min(300, frame.shape[0] - 1)],
             "confidence": 0.9}
        ]
        # Mock reid returns a high score → will beep (beep is already mocked)
        reid = MagicMock()
        reid.score_person.return_value = (0.92, "HIGH")

        display = MagicMock()
        display.update.return_value = -1
        alert = MagicMock()

        from tracking.audit_logger import AuditLogger
        audit = AuditLogger(tmp / "audit.jsonl")

        session = RealtimeSession(
            detector=detector, reid_engine=reid,
            display=display, alert_manager=alert, audit_logger=audit,
        )

        cam = _mp4_camera_source(clip)

        thread = threading.Thread(
            target=session.run,
            kwargs={
                "cameras": [cam], "profile": _mock_profile(),
                "operator": "op1", "users_path": users,
                "show_window": False,
            },
            daemon=True,
        )
        thread.start()

        # Let the clip play for a few seconds — long enough to collect
        # many sightings but short enough not to hang CI.
        time.sleep(5.0)
        session.stop()
        thread.join(timeout=4.0)

    result = session._result
    assert result is not None
    assert result.latency_ms_median is not None, "no latency samples collected"
    assert result.latency_ms_median <= 2000.0, (
        f"median latency {result.latency_ms_median:.0f}ms exceeds 2000ms"
    )
