"""Models & speed (spec 032, P32-FR-040…044)."""

from __future__ import annotations

import threading

import pytest

from vg import config as vgconfig
from vg.api.app import _developer_tuned, create_app
from vg.developer import models
from vg.developer.store import DeveloperStore


@pytest.fixture
def cfg():
    return vgconfig.load()


def test_tuning_reaches_the_person_and_plate_models_only(cfg):
    tuned = models.tuned_config(cfg, {"person": 0.5, "plate": 0.6, "face": 0.4})
    assert tuned.models["person"].conf == 0.5
    assert tuned.models["plates"].conf == 0.6
    assert tuned.models["weapons"].conf == cfg.models["weapons"].conf


def test_out_of_range_tuning_is_ignored(cfg):
    tuned = models.tuned_config(cfg, {"person": 1.5})
    assert tuned.models["person"].conf == cfg.models["person"].conf


def test_the_ask_settings_reach_the_config(cfg, tmp_path):
    store = DeveloperStore(tmp_path / "d.db")
    try:
        store.put("ask", {"device": "cpu", "daily_tokens": 80_000})
        tuned = _developer_tuned(cfg, store)
        assert tuned.ask.local.device == "cpu" and tuned.ask.daily_tokens == 80_000
    finally:
        store.close_db()


def test_every_model_row_says_how_it_runs(cfg):
    rows = models.model_rows(cfg)
    assert {r["id"] for r in rows} == set(cfg.models)
    face = next(r for r in rows if r["id"] == "face")
    assert face["canRebuild"] is False and face["why"]


def test_the_camera_limit_maths():
    readings = iter([{"cameras": 4, "gpu_ms_per_s": 400.0, "cpu_ms_per_s": 2000.0, "cores": 6}] * 3)
    found = models.measure(lambda: next(readings), seconds=0, sleep=lambda s: None)
    # 100 ms of graphics chip per camera -> 8 cameras at 85 %; processor allows 10.
    assert found["limit"] == 8 and "85 %" in found["basis"]


def test_no_running_camera_cannot_be_measured():
    with pytest.raises(RuntimeError, match="no camera"):
        models.measure(lambda: {"cameras": 0}, seconds=0, sleep=lambda s: None)


def test_one_job_at_a_time():
    jobs = models.Jobs()
    gate = threading.Event()
    finished = threading.Event()
    jobs.start("rebuild", "person", lambda: gate.wait(5) and "done", lambda o: finished.set())
    with pytest.raises(RuntimeError, match="already running"):
        jobs.start("measure", "camera limit", lambda: None, lambda o: None)
    gate.set()
    assert finished.wait(5)
    assert jobs.busy() is None and jobs.last["outcome"] == "done"


@pytest.fixture
def app(user_store):
    app = create_app()
    app.state.users = user_store
    return app


def test_face_tuning_is_live_and_logged(app, dev_client):
    class Gallery:
        threshold = 0.363

    app.state.gallery = Gallery()
    client = dev_client(app)
    r = client.post("/developer/tuning", json={"face": 0.42})
    assert r.status_code == 200, r.text
    assert app.state.gallery.threshold == 0.42
    face = next(t for t in r.json()["tuning"] if t["id"] == "face")
    assert face["value"] == 0.42 and face["live"] is True
    assert app.state.developer.recent(1)[0]["action"] == "tuning"


def test_tuning_out_of_range_changes_nothing(app, dev_client):
    r = dev_client(app).post("/developer/tuning", json={"person": 0.99})
    assert r.status_code == 422
    assert app.state.developer.get("tuning") is None


def test_measure_without_cameras_is_a_409(app, dev_client):
    r = dev_client(app).post("/developer/measure")
    assert r.status_code == 409 and "No camera" in r.json()["detail"]
