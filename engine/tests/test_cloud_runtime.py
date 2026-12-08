"""Spec 037 phase 2: the trial is the developer's alone.

Switched on and given its limits through the signed `/developer/cloud`
command, applied at once, and never shown on the site's own System Health.
"""

from __future__ import annotations

from datetime import time
from types import SimpleNamespace

import pytest

from vg import config as vgconfig
from vg.api.app import create_app
from vg.cloud import runtime as R
from vg.cloud import uploader as U
from vg.config import CloudConfig, CloudLimit

MAIN = "gemini-3.5-flash-lite"
LIMITS = {MAIN: {"per_day": 500, "per_minute": 15, "tokens_per_minute": 250000}}


class Bus:
    """Enough of a FrameBus for a tray that is never started."""


def registry(*ids):
    workers = {i: SimpleNamespace(config=SimpleNamespace(id=i, name=f"Name {i}", enabled=True))
               for i in ids}
    return SimpleNamespace(workers=workers, bus=Bus(),
                           configs=lambda: [w.config for w in workers.values()])


@pytest.fixture
def make(tmp_path):
    made = []

    def build(reg=None, describer=lambda cloud: object()):
        rt = R.CloudRuntime(tmp_path / "vg.db", Bus(), reg or registry("cam-rtsp-1"),
                            "Africa/Cairo", names=lambda: [],
                            describer_factory=describer, start_threads=False)
        made.append(rt)
        return rt

    yield build
    for rt in made:
        rt.stop()


def on(**kw):
    return CloudConfig.parse({"enabled": True, "limits": LIMITS, **kw}, "cloud")


def test_off_builds_nothing(make):
    rt = make()
    rt.apply(CloudConfig())
    assert rt.trial is None and rt.status().state == U.OFF


def test_on_builds_a_trial_and_off_stops_it(make):
    rt = make()
    rt.apply(on(cameras=["cam-rtsp-1"]))
    assert rt.trial is not None
    assert rt.trial._cameras() == [("cam-rtsp-1", "Name cam-rtsp-1")]
    assert rt.status().state == U.ON
    rt.apply(CloudConfig())
    assert rt.trial is None and rt.status().state == U.OFF


def test_only_the_trial_cameras(make):
    rt = make(registry("a", "b", "c"))
    rt.apply(on(cameras=["b"]))
    assert [c for c, _ in rt.trial._cameras()] == ["b"]
    rt.apply(on())
    assert [c for c, _ in rt.trial._cameras()] == ["a", "b", "c"]


def test_no_key_says_so(make):
    rt = make(describer=lambda cloud: None)
    rt.apply(on())
    status = rt.status()
    assert status.state == U.WAITING and "GEMINI_API_KEY" in status.reason


def test_default_describer_reads_the_key(monkeypatch, tmp_path):
    rt = R.CloudRuntime(tmp_path / "vg.db", Bus(), registry(), "Africa/Cairo")
    monkeypatch.delenv(R.KEY_ENV, raising=False)
    assert rt._default_describer(on()) is None
    monkeypatch.setenv(R.KEY_ENV, "not-a-real-key")
    assert rt._default_describer(on()).model == MAIN


def test_a_failed_start_is_said(make):
    def broken(cloud):
        raise RuntimeError("no SDK")
    rt = make(describer=broken)
    rt.apply(on())
    assert rt.trial is None
    assert "failed to start" in rt.status().reason and "no SDK" in rt.problem


def test_saved_settings_lay_over_the_seed():
    seed = vgconfig.load().cloud
    got = R.effective(seed, {"enabled": True, "hours": {"from": "08:00", "to": "16:00"}})
    assert got.enabled and got.hours_from == time(8, 0)
    assert got.limits == seed.limits                 # not touched by the save
    assert R.effective(seed, {"limits": "nonsense"}) is seed
    assert R.effective(seed, None) is seed


def test_raw_round_trip():
    seed = CloudConfig(limits={MAIN: CloudLimit(500, 15, 250000)}, cameras=("a",))
    assert CloudConfig.parse(R.to_raw(seed), "cloud") == seed


def test_enrolled_names_read_from_the_person_table(tmp_path):
    from vg import db
    path = tmp_path / "vg.db"
    assert R.enrolled_names(path)() == []            # no table yet: nobody enrolled
    conn = db.connect(path)
    conn.execute("CREATE TABLE person (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
    conn.execute("INSERT INTO person VALUES ('p1', 'Sara Ali')")
    conn.commit()
    conn.close()
    assert R.enrolled_names(path)() == ["Sara Ali"]


# -- the site never sees it -----------------------------------------------------

def test_not_on_the_sites_system_health(bare_live_store, make):
    rt = make()
    rt.apply(on())
    bare_live_store.cloud_trial = rt
    assert "cloud" not in {s.key for s in bare_live_store.health().pipeline}


# -- the developer command --------------------------------------------------------

@pytest.fixture
def app(user_store, make):
    app = create_app()
    app.state.users = user_store
    app.state.registry = registry("cam-rtsp-1")
    app.state.cloud = make(app.state.registry)
    return app


def test_developer_reads_the_trial(app, dev_client):
    r = dev_client(app).get("/developer/cloud")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"]["state"] == "off"
    assert body["cameras"] == [{"id": "cam-rtsp-1", "name": "Name cam-rtsp-1", "enabled": True}]
    assert isinstance(body["keySet"], bool) and body["notes"] == []


def test_developer_switches_it_on_logged_first(app, dev_client):
    client = dev_client(app)
    r = client.post("/developer/cloud", json={"enabled": True, "cameras": ["cam-rtsp-1"],
                                              "limits": LIMITS})
    assert r.status_code == 200, r.text
    assert r.json()["status"]["state"] == "on"
    assert r.json()["settings"]["cameras"] == ["cam-rtsp-1"]
    assert app.state.cloud.trial is not None
    entry = app.state.developer.recent(1)[0]
    assert entry["action"] == "cloud" and entry["outcome"] == "saved and applied"
    assert app.state.developer.get("cloud")["enabled"] is True
    # And off again.
    r = client.post("/developer/cloud", json={"enabled": False})
    assert r.json()["status"]["state"] == "off" and app.state.cloud.trial is None


@pytest.mark.parametrize("body", [
    {"enabled": "yes"},
    {"cameras": ["no-such-camera"]},
    {"limits": {MAIN: {"per_minute": 15}}},
])
def test_developer_bad_settings_change_nothing(app, dev_client, body):
    r = dev_client(app).post("/developer/cloud", json=body)
    assert r.status_code == 422
    assert app.state.developer.get("cloud") is None and app.state.cloud.trial is None


def test_a_site_admin_cannot_reach_it(app, authed):
    client = authed(app, role="admin")
    assert client.get("/developer/cloud").status_code in (401, 403)
    assert client.post("/developer/cloud", json={"enabled": True}).status_code in (401, 403)
