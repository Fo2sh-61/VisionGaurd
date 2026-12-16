"""Empty start: knife, plate and bag workers exist before any camera does.

On a fresh install `cameras: []`. These three used to return no worker and a
sentence ("No camera is set ...") when nobody had the feature at boot, so the
first camera added with `weapons`, a gate or `lostitems` was analysed by
nothing until a restart - and the add answer blamed a missing camera.
"""
from __future__ import annotations

from types import SimpleNamespace

from vg import config as vgconfig


class _Stub:
    def __init__(self, *a, **kw):
        self.device = "cpu"
        self.version = "stub"
        self.form = "stub"

    def detect(self, *a, **kw):
        return []


class _Bus:
    def subscribe(self, *a, **kw):
        raise KeyError("no such camera in this test")


def _registry():
    return SimpleNamespace(bus=_Bus(), configs=lambda: [])


def test_bag_watch_starts_idle_with_no_camera(monkeypatch):
    from vg.api import app as app_module
    from vg.infer import bags as bags_module

    monkeypatch.setattr(bags_module, "BagDetector", _Stub)
    watch, error = app_module._start_lost(vgconfig.load(), _registry(), [])
    try:
        assert error is None and watch is not None
        watch.watch("cam-new")
        assert watch.serves("cam-new")
    finally:
        if watch is not None:
            watch.stop()


def test_knife_worker_starts_idle_and_takes_a_camera_later(monkeypatch, tmp_path):
    from vg.api import app as app_module
    from vg.infer import weapons as weapons_module

    monkeypatch.setattr(weapons_module, "WeaponDetector", _Stub)
    monkeypatch.setattr(app_module, "_database", lambda _c: tmp_path / "w.db")
    cfg = vgconfig.load()
    worker, scenes, error = app_module._start_weapons(
        cfg, _registry(), [], _Stub())
    try:
        assert error is None and worker is not None
        worker.watch("cam-new")
        assert "cam-new" in worker.cameras
    finally:
        if worker is not None:
            worker.stop()


def test_plate_worker_starts_idle_and_reads_a_gate_added_later(
        monkeypatch, tmp_path):
    from vg.api import app as app_module
    from vg.infer import plates as plates_module

    monkeypatch.setattr(plates_module, "PlateReader", _Stub)
    monkeypatch.setattr(app_module, "_database", lambda _c: tmp_path / "v.db")
    cfg = vgconfig.load()
    worker, store, error = app_module._start_vehicles(cfg, _registry(), [])
    try:
        assert error is None and worker is not None
        worker.watch("gate-new")
        assert "gate-new" in worker.cameras
    finally:
        if worker is not None:
            worker.stop()
        if store is not None:
            store.close_db()
