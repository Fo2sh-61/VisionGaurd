"""Removing a camera that came from engine.yaml survives a restart.

Regression, 26 Nov 2026: on the production Jetson, cameras removed in the
console came back at every start. Removal wrote `removed_at` on the camera's
stored row, but cameras seeded by engine.yaml have no stored row, so nothing
was written and the yaml brought them back. The database is the source of
truth; engine.yaml is only the seed.
"""

from __future__ import annotations

import gc
import tempfile
from pathlib import Path
from types import SimpleNamespace

from vg.api.live import LiveStore
from vg.config import CameraConfig
from vg.ingest.store import CameraStore


def _yaml_camera(camera_id: str) -> CameraConfig:
    return CameraConfig.parse({"id": camera_id, "name": camera_id, "source": "0"}, camera_id)


def test_a_removed_yaml_camera_stays_removed_after_a_restart():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "vg.db"
        store = CameraStore(db)
        store.forget_configured("cam-laptop")
        store.close()

        again = CameraStore(db)                       # the next start
        try:
            assert again.removed_configured() == {"cam-laptop"}
        finally:
            again.close()
        gc.collect()


def test_adding_the_camera_back_clears_the_removal():
    with tempfile.TemporaryDirectory() as tmp:
        store = CameraStore(Path(tmp) / "vg.db")
        try:
            store.forget_configured("cam-laptop")
            store.add(camera_id="cam-laptop", name="Laptop", source="0")
            assert store.removed_configured() == set()
            assert [c.id for c in store.all()] == ["cam-laptop"]
        finally:
            store.close()
        gc.collect()


def test_remove_camera_remembers_a_yaml_camera(bare_live_store):
    """The console's remove path writes the removal for a yaml camera."""
    with tempfile.TemporaryDirectory() as tmp:
        store = CameraStore(Path(tmp) / "vg.db")
        try:
            live: LiveStore = bare_live_store
            live.cameras = store
            live.config = SimpleNamespace(cameras=(_yaml_camera("cam-laptop"),))
            live.registry = SimpleNamespace(remove=lambda cid: False, workers={}, disabled={})
            live._unwatch_everywhere = lambda cid: None
            live._reconcile_roster = lambda: None
            live._log = lambda *a, **k: None
            assert live.remove_camera("cam-laptop", "admin") is True
            assert store.removed_configured() == {"cam-laptop"}
        finally:
            store.close()
        gc.collect()
