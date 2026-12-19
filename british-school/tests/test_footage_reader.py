"""T031 — FootageReader.iter_frames_clip yields ≥25 frames at 1fps over a 30s clip."""

from __future__ import annotations

from datetime import datetime

import pytest

from tracking.footage_reader import FootageReader

from conftest import require_fixture


def test_iter_frames_clip_yields_ascending_timestamps():
    clip = require_fixture("test_clip_30s.mp4")
    reader = FootageReader()

    frames = list(
        reader.iter_frames_clip(
            clip,
            datetime(2026, 4, 20, 8, 0, 0),
            datetime(2026, 4, 20, 8, 0, 30),
            fps=1,
        )
    )

    assert len(frames) >= 25, f"expected >= 25 frames at 1fps over 30s, got {len(frames)}"
    assert frames[0][0] < frames[-1][0], "frame timestamps must be ascending"
    # All frames within the requested window
    for ts, _frame in frames:
        assert datetime(2026, 4, 20, 8, 0, 0) <= ts <= datetime(2026, 4, 20, 8, 0, 30)


def test_iter_frames_clip_rejects_zero_window(tmp_path):
    # Create a dummy file just so the existence check passes
    dummy = tmp_path / "x.mp4"
    dummy.write_bytes(b"not-a-real-clip")
    reader = FootageReader()

    with pytest.raises(ValueError):
        list(reader.iter_frames_clip(
            dummy,
            datetime(2026, 4, 20, 8, 0, 0),
            datetime(2026, 4, 20, 8, 0, 0),
            fps=1,
        ))


def test_iter_frames_rtsp_rejects_non_rtsp_url():
    reader = FootageReader()
    with pytest.raises(ValueError):
        list(reader.iter_frames_rtsp(
            "http://example.com/stream",
            datetime(2026, 4, 20, 8, 0, 0),
            datetime(2026, 4, 20, 9, 0, 0),
            fps=1,
        ))
