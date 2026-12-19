"""T025 — AlertManager.beep() returns in under 50ms (non-blocking)."""

import time

from tracking.alert import AlertManager


def test_beep_returns_immediately():
    a = AlertManager()
    t0 = time.time()
    a.beep()
    elapsed = time.time() - t0
    assert elapsed < 0.05, f"beep() blocked for {elapsed*1000:.1f}ms"
