"""T024 — build_frame composes side-by-side + preserves frame height."""

import numpy as np

from tracking.display import TrackingDisplay


def test_build_frame_hstacks_and_preserves_height():
    d = TrackingDisplay(window_name="test")
    f1 = np.zeros((480, 640, 3), dtype=np.uint8)
    f2 = np.zeros((480, 640, 3), dtype=np.uint8)
    combined = d.build_frame({"cam1": f1, "cam2": f2}, sightings=[])
    assert combined.shape[1] > 640        # hstacked wider than a single frame
    assert combined.shape[0] == 480        # height preserved


def test_build_frame_empty_input_returns_placeholder():
    d = TrackingDisplay(window_name="test")
    combined = d.build_frame({})
    assert combined.ndim == 3
