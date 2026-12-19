"""T037 — ReportGenerator produces a non-trivial PDF for multi-sighting and
zero-sighting cases."""

from __future__ import annotations

import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from tracking.enroll_db import EnrolledPerson
from tracking.report_generator import ReportGenerator
from tracking.sighting import Sighting


def _write_thumbnail(dir_: Path, idx: int) -> Path:
    """Write a small synthetic JPEG so the PDF has embedded images."""
    dir_.mkdir(parents=True, exist_ok=True)
    path = dir_ / f"thumb_{idx}.jpg"
    img = np.full((200, 100, 3), (40 + idx * 20) % 256, dtype=np.uint8)
    cv2.imwrite(str(path), img)
    return path


# ---------------------------------------------------------------- fixtures


@dataclass
class _MockQueryResult:
    """Duck-typed stand-in for QueryResult / SessionResult."""
    query_id: str = "test-query-id"
    operator: str = "op1"
    person_profile_id: str = "test-pid"
    camera_ids: list[str] = field(default_factory=lambda: ["cam-a", "cam-b"])
    time_window_start: datetime = datetime(2026, 4, 20, 8, 0, 0)
    time_window_end: datetime = datetime(2026, 4, 20, 9, 0, 0)
    submitted_at: datetime = datetime(2026, 4, 20, 8, 0, 0)
    completed_at: datetime = datetime(2026, 4, 20, 8, 1, 0)
    status: str = "COMPLETE"


def _mock_person() -> EnrolledPerson:
    return EnrolledPerson(
        profile_id="test-pid",
        name="Ahmed Hassan",
        role="Teacher",
        department="Science",
        staff_student_id="ST-001",
        face_embeddings=[np.zeros(512, dtype=np.float32)],
        body_embeddings=[np.zeros(512, dtype=np.float32)],
        profile_photo_path=None,
    )


def _mock_sighting(
    camera_id: str,
    ts: datetime,
    score: float,
    label: str,
    *,
    parent_id: str = "test-query-id",
    is_uncertain: bool = False,
    thumbnail_path: Path | None = None,
) -> Sighting:
    return Sighting(
        sighting_id=str(uuid.uuid4()),
        parent_id=parent_id,
        camera_id=camera_id,
        camera_display_name=camera_id.upper(),
        timestamp=ts,
        confidence_score=score,
        confidence_label=label,
        is_uncertain=is_uncertain,
        thumbnail_path=thumbnail_path,
        box=(0, 0, 100, 200),
    )


# -------------------------------------------------------------------- tests


def test_generate_report_multi_sighting_produces_non_trivial_pdf():
    with tempfile.TemporaryDirectory() as d:
        thumbs_dir = Path(d) / "thumbs"
        t1, t2, t3, t4 = (_write_thumbnail(thumbs_dir, i) for i in range(4))

        confirmed = [
            _mock_sighting(
                "cam-a", datetime(2026, 4, 20, 8, 14, 0), 0.85, "HIGH",
                thumbnail_path=t1,
            ),
            _mock_sighting(
                "cam-b", datetime(2026, 4, 20, 8, 17, 30), 0.72, "MEDIUM",
                thumbnail_path=t2,
            ),
            _mock_sighting(
                "cam-c", datetime(2026, 4, 20, 8, 21, 5), 0.54, "LOW",
                thumbnail_path=t3,
            ),
        ]
        uncertain = [
            _mock_sighting(
                "cam-a", datetime(2026, 4, 20, 8, 30, 0), 0.32, "UNCERTAIN",
                is_uncertain=True, thumbnail_path=t4,
            ),
        ]

        out = Path(d) / "report.pdf"
        ReportGenerator().generate_report(
            _MockQueryResult(),
            _mock_person(),
            confirmed,
            uncertain,
            out,
        )
        assert out.exists(), f"expected PDF at {out}, not found"
        assert out.stat().st_size > 5000, (
            f"expected > 5KB PDF, got {out.stat().st_size} bytes"
        )
        header = out.read_bytes()[:5]
        assert header == b"%PDF-", f"not a valid PDF header: {header!r}"


def test_generate_report_zero_sightings_still_writes_pdf():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "report.pdf"
        ReportGenerator().generate_report(
            _MockQueryResult(),
            _mock_person(),
            [],  # no confirmed
            [],  # no uncertain
            out,
        )
        assert out.exists()
        assert out.stat().st_size > 1000, "zero-sighting PDF must still be non-empty"


def test_generate_report_session_result_variant():
    """Session variant — no query_id, uses session_id/started_at/stopped_at."""

    @dataclass
    class _MockSessionResult:
        session_id: str = "test-session-id"
        operator: str = "op2"
        person_profile_id: str = "test-pid"
        camera_ids: list[str] = field(default_factory=lambda: ["cam-x"])
        started_at: datetime = datetime(2026, 4, 20, 10, 0, 0)
        stopped_at: datetime = datetime(2026, 4, 20, 10, 5, 0)
        status: str = "COMPLETE"

    confirmed = [
        _mock_sighting(
            "cam-x", datetime(2026, 4, 20, 10, 2, 0), 0.81, "HIGH",
            parent_id="test-session-id",
        ),
    ]

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "session_report.pdf"
        ReportGenerator().generate_report(
            _MockSessionResult(), _mock_person(), confirmed, [], out,
        )
        assert out.exists()
        assert out.stat().st_size > 3000
