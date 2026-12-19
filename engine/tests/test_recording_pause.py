"""Pause/continue and the 10 GB storage guard (8 Dec 2026)."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

import pytest

from vg.ingest import recorder as rec_mod
from vg.ingest.framebus import FrameBus
from vg.ingest.recorder import NotEnoughSpace, Recorder


def test_paused_time_is_not_counted(monkeypatch):
    monkeypatch.setattr(rec_mod, "free_bytes", lambda d: 10**15)
    with tempfile.TemporaryDirectory() as tmp:
        r = Recorder(FrameBus(), Path(tmp), clock=180)
        rec = r.start("cam", "tester")
        time.sleep(0.2)
        assert r.pause("cam").paused
        time.sleep(0.5)
        before = rec.seconds
        time.sleep(0.3)
        assert rec.seconds == pytest.approx(before, abs=0.05)  # frozen while paused
        assert not r.resume("cam").paused
        assert rec.paused_seconds >= 0.7
        r.stop("cam", "tester")


def test_pause_without_a_recording_says_so():
    with tempfile.TemporaryDirectory() as tmp:
        r = Recorder(FrameBus(), Path(tmp), clock=180)
        assert r.pause("cam") is None
        assert r.resume("cam") is None


def test_start_refused_when_storage_is_at_the_reserve(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        r = Recorder(FrameBus(), Path(tmp), clock=180)
        monkeypatch.setattr(rec_mod, "free_bytes", lambda d: rec_mod.RESERVE_BYTES)
        with pytest.raises(NotEnoughSpace):
            r.start("cam", "tester")
        assert r.running() == []
