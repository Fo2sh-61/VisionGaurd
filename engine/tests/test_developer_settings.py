"""Plan & features (spec 032, P32-FR-010…014): the licence follows what the
developer applied, nothing changes before Apply, IT's hidden pages are refused."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from vg.api.app import create_app
from vg.developer.store import DeveloperStore
from vg.licence import open_licence


@pytest.fixture
def licence(tmp_path):
    lic = open_licence(None, lambda: "2026-11-26", serial=("VG-0000-0001", None))
    yield lic
    lic.store.close_db()


@pytest.fixture
def dev_store(tmp_path):
    store = DeveloperStore(tmp_path / "dev.db")
    yield store
    store.close_db()


# ------------------------------------------------------- the licence follows

def test_no_developer_settings_leaves_the_licence_as_it_is(licence, dev_store):
    licence.overrides = dev_store.all_settings
    snap = licence.snapshot()
    assert snap.plan == "free" and snap.places_allowed == 10
    assert not snap.included("vehicles") and snap.included("attendance")


def test_pro_set_by_the_developer_reads_as_pro_with_its_date(licence, dev_store):
    licence.overrides = dev_store.all_settings
    dev_store.put("plan", {"plan": "pro", "until": "2027-11-30"})
    snap = licence.snapshot()
    assert snap.plan == "pro" and snap.valid_until == date(2027, 11, 30)
    assert snap.included("vehicles") and snap.places_allowed is None


def test_a_camera_limit_caps_the_places_whatever_the_plan(licence, dev_store):
    licence.overrides = dev_store.all_settings
    dev_store.put("plan", {"plan": "pro", "until": "2027-11-30"})
    dev_store.put("camera_limit", 3)
    assert licence.snapshot().places_allowed == 3


def test_a_feature_switched_on_or_off_beats_the_plan(licence, dev_store):
    licence.overrides = dev_store.all_settings
    dev_store.put("feature_modes", {"vehicles": "on", "attendance": "off"})
    snap = licence.snapshot()
    assert snap.plan == "free"
    assert snap.included("vehicles") and not snap.paused("vehicles")
    assert not snap.included("attendance")


def test_a_broken_settings_read_never_changes_the_licence(licence):
    def broken():
        raise RuntimeError("disk")
    licence.overrides = broken
    assert licence.snapshot().plan == "free"


# --------------------------------------------------------------- the API

class _Site:
    """A stand-in site store: two cameras, edits recorded."""

    def __init__(self):
        from vg.api import schemas as S

        self.edits = []
        self.reconciled = 0
        self._sources = [
            S.CameraSource(id="cam-1", name="Main gate", type="RTSP", ip="x", channels=1,
                           status="ok", features=["attendance"]),
            S.CameraSource(id="cam-2", name="Lobby", type="RTSP", ip="x", channels=1,
                           status="ok", features=["counting"]),
        ]

    def sources(self):
        return self._sources

    def edit_camera(self, camera_id, req, actor="unknown"):
        self.edits.append((camera_id, sorted(req.features), actor))
        for s in self._sources:
            if s.id == camera_id:
                s.features = list(req.features)

    def reconcile_all(self):
        self.reconciled += 1

    def health(self):
        raise RuntimeError("not needed")


@pytest.fixture
def app(user_store, licence, monkeypatch):
    from vg.api import app as app_module

    site = _Site()
    monkeypatch.setattr(app_module, "_store", site)
    app = create_app()
    app.state.users = user_store
    app.state.licence = licence
    app.state.site = site
    return app


@pytest.fixture
def dev(app, dev_client):
    """A signed client, with the licence wired to the developer settings as
    the lifespan does on a real box."""
    client = dev_client(app)
    app.state.licence.overrides = app.state.developer.all_settings
    return client


def _apply(client, **changes):
    body = {"plan": "keys", "until": None, "cameraLimit": None,
            "features": [], "cameras": [], "itPages": []}
    body.update(changes)
    return client.post("/developer/apply", json=body)


def test_the_view_shows_plan_features_cameras_and_it_pages(app, dev):
    view = dev.get("/developer/plan").json()
    assert view["plan"] == "free" and view["placesAllowed"] == 10
    assert [f["id"] for f in view["features"]] == [
        "attendance", "counting", "vehicles", "intrusion", "stations", "pickup", "rooms",
        "alerts", "ask"]
    vehicles = next(f for f in view["features"] if f["id"] == "vehicles")
    assert vehicles["inPlan"] is False and vehicles["on"] is False
    assert [c["id"] for c in view["cameras"]] == ["cam-1", "cam-2"]
    assert all(p["visible"] for p in view["itPages"])


def test_nothing_changes_until_apply(app, dev):
    client = dev
    client.get("/developer/plan")
    assert app.state.developer.all_settings() == {}
    assert app.state.licence.snapshot().plan == "free"


def test_apply_sets_everything_in_one_step_and_logs_it_first(app, dev):
    client = dev
    r = _apply(client, plan="pro", until="2027-11-30", cameraLimit=4,
               features=[{"id": "vehicles", "mode": "on"}, {"id": "ask", "mode": "off"}],
               cameras=[{"id": "cam-1", "features": ["attendance", "vehicles"]},
                        {"id": "cam-2", "features": ["counting"]}],
               itPages=[{"id": "stations", "visible": False}])
    assert r.status_code == 200, r.text
    view = r.json()
    assert view["plan"] == "pro" and view["until"] == "2027-11-30" and view["placesAllowed"] == 4
    assert app.state.site.edits == [("cam-1", ["attendance", "vehicles"], "—")]
    assert app.state.site.reconciled == 1
    entry = app.state.developer.recent(1)[0]
    assert entry["action"] == "apply" and "vehicles on" in entry["detail"]
    assert entry["outcome"] == "done"


def test_keys_hands_the_plan_back_to_the_licence_keys(app, dev):
    client = dev
    _apply(client, plan="pro", until="2027-11-30")
    _apply(client, plan="keys")
    assert app.state.licence.snapshot().plan == "free"


@pytest.mark.parametrize("change", [
    {"plan": "gold"}, {"cameraLimit": 0}, {"plan": "pro", "until": "next year"},
    {"features": [{"id": "fights", "mode": "on"}]},
    {"cameras": [{"id": "cam-1", "features": ["ask"]}]},
])
def test_a_bad_apply_changes_nothing(app, dev, change):
    r = _apply(dev, **change)
    assert r.status_code == 422
    assert app.state.developer.all_settings() == {}


def test_a_hidden_page_is_refused_to_it_and_open_to_admin(app, dev, sign_in):
    _apply(dev, itPages=[{"id": "stations", "visible": False},
                                     {"id": "plates", "visible": False}])
    it = TestClient(app, headers={"Authorization": f"Bearer {sign_in(app, 'it')}"})
    admin = TestClient(app, raise_server_exceptions=False,
                       headers={"Authorization": f"Bearer {sign_in(app, 'admin', 'a2@test.local')}"})
    r = it.get("/stations")
    assert r.status_code == 403 and "turned off for IT" in r.json()["detail"]
    assert it.get("/vehicles/passes").status_code == 403
    assert admin.get("/stations").status_code != 403
    assert it.get("/auth/me").json()["hiddenPages"] == ["stations", "plates"]
    assert admin.get("/auth/me").json()["hiddenPages"] == []


def test_ask_switched_off_answers_unavailable_with_the_reason(app, dev):
    from fixture_store import MockStore

    _apply(dev, features=[{"id": "ask", "mode": "off"}])
    store = MockStore()
    store.developer = app.state.developer
    answer = store.ask("how many people are here", "tester")
    assert answer.outcome.value == "unavailable"
    assert "switched off" in str(answer.note.model_dump())


def test_alerts_switched_off_are_not_queued(tmp_path):
    from vg.alerts.service import AlertService

    class Cfg:
        queue_size = 4
        timeout_seconds = 1

    service = AlertService(Cfg(), store=None)
    service.switched_off = lambda: True
    class Event:
        event_key = "weapon:1"

    service.enqueue(Event())
    assert service._queue.empty()
    service.switched_off = lambda: False
    service.enqueue(Event())
    assert not service._queue.empty()
