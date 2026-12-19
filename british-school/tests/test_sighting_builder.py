"""T032 — SightingBuilder merges close-in-time same-camera detections,
splits UNCERTAIN, and sorts results chronologically."""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path

from tracking.sighting_builder import SightingBuilder


def _raw(camera_id: str, ts: datetime, score: float) -> dict:
    return {
        "camera_id": camera_id,
        "camera_display_name": camera_id.upper(),
        "timestamp": ts,
        "confidence_score": score,
        "box": (0, 0, 10, 20),
        "crop": None,
        "face_score": None,
        "body_score": None,
    }


def _builder(tmp_dir: Path) -> SightingBuilder:
    return SightingBuilder(sightings_dir=tmp_dir)


def test_build_merges_close_same_camera_splits_uncertain_and_sorts():
    with tempfile.TemporaryDirectory() as d:
        builder = _builder(Path(d))

        raw = [
            _raw("cam-a", datetime(2026, 4, 20, 8, 14, 0),  0.82),
            _raw("cam-a", datetime(2026, 4, 20, 8, 14, 2),  0.79),   # merges with above (gap<5s)
            _raw("cam-b", datetime(2026, 4, 20, 8, 17, 30), 0.65),
            _raw("cam-a", datetime(2026, 4, 20, 8, 20, 0),  0.35),   # UNCERTAIN
        ]

        confirmed, uncertain = builder.build(raw, query_id="test")

        assert len(confirmed) == 2, f"expected 2 confirmed, got {len(confirmed)}"
        assert len(uncertain) == 1, f"expected 1 uncertain, got {len(uncertain)}"
        assert confirmed[0].timestamp < confirmed[1].timestamp
        assert confirmed[0].confidence_label == "HIGH"
        # Merged group takes the highest-score detection (0.82 @ 08:14:00)
        assert confirmed[0].confidence_score == 0.82
        # Uncertain entry correctly flagged
        assert uncertain[0].is_uncertain is True
        assert uncertain[0].confidence_label == "UNCERTAIN"


def test_build_empty_input_returns_empty_lists():
    with tempfile.TemporaryDirectory() as d:
        builder = _builder(Path(d))
        confirmed, uncertain = builder.build([], query_id="q-empty")
    assert confirmed == []
    assert uncertain == []


def test_build_does_not_merge_across_cameras_even_within_gap():
    with tempfile.TemporaryDirectory() as d:
        builder = _builder(Path(d))
        raw = [
            _raw("cam-a", datetime(2026, 4, 20, 9, 0, 0), 0.70),
            _raw("cam-b", datetime(2026, 4, 20, 9, 0, 1), 0.70),  # different camera → separate
        ]
        confirmed, uncertain = builder.build(raw, query_id="q-cross")
    assert len(confirmed) == 2
    assert len(uncertain) == 0
    assert {s.camera_id for s in confirmed} == {"cam-a", "cam-b"}


def test_build_gap_beyond_threshold_does_not_merge():
    with tempfile.TemporaryDirectory() as d:
        builder = _builder(Path(d))
        raw = [
            _raw("cam-a", datetime(2026, 4, 20, 10, 0, 0), 0.75),
            _raw("cam-a", datetime(2026, 4, 20, 10, 0, 10), 0.75),  # 10s gap > 5s
        ]
        confirmed, _ = builder.build(raw, query_id="q-gap")
    assert len(confirmed) == 2
