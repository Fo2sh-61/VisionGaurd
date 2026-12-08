"""Spec 037: config, the developer's health stage, and the frame tray.

The stage must say the trial's state in plain words (P37-FR-013) and never
turn a broken trial into a 5xx (rule 7).
"""

import time as _time
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone

import numpy as np
import pytest

from vg import config as vgconfig
from vg.api import schemas as S
from vg.cloud import uploader as U
from vg.config import CloudConfig, CloudLimit, ConfigError

UTC = timezone.utc


# -- config --------------------------------------------------------------------

def test_off_by_default_with_nursery_hours():
    c = CloudConfig.parse(None, "cloud")
    assert c.enabled is False
    assert (c.hours_from, c.hours_to) == (time(7, 0), time(19, 0))
    assert c.sweep_every_min == 10
    assert c.limits == {}                       # the code invents no limits: gate G1
    assert vgconfig.load().cloud.enabled is False


def test_engine_yaml_holds_the_real_limits_read_on_8_dec():
    c = vgconfig.load().cloud
    assert c.limits[c.model] == CloudLimit(500, 15, 250_000)
    assert c.limits[c.second_model] == CloudLimit(500, 15, 250_000)
    assert c.limits[c.overflow_model] == CloudLimit(14_400, 30, 16_000)


def test_parse_full():
    c = CloudConfig.parse({
        "enabled": True, "hours": {"from": "06:30", "to": "18:00"}, "sweep_every_min": 15,
        "model": "m", "second_model": "s", "overflow_model": "o", "alert_reserve": 5,
        "cameras": ["a"],
        "limits": {"m": {"per_day": 500, "per_minute": 15, "tokens_per_minute": 250000},
                   "o": {"per_day": 100}},
    }, "cloud")
    assert c.enabled and c.hours_from == time(6, 30) and c.sweep_every_min == 15
    assert c.limits == {"m": CloudLimit(500, 15, 250000), "o": CloudLimit(100, None)}
    assert c.second_model == "s"
    assert c.cameras == ("a",)


@pytest.mark.parametrize("raw", [
    {"blur": True},
    {"enabled": "yes"},
    {"hours": {"from": "19:00", "to": "07:00"}},
    {"model": "m", "overflow_model": "m"},
    {"model": "m", "second_model": "s", "overflow_model": "s"},
    {"model": "m", "second_model": "s", "limits": {"s": {"per_day": 5}}, "alert_reserve": 5},
    {"limits": {"m": {"per_day": 5, "tokens_per_minute": 0}}},
    {"limits": {"m": {"per_minute": 15}}},
    {"limits": {"m": {"per_day": 0}}},
    {"model": "m", "limits": {"m": {"per_day": 10}}, "alert_reserve": 10},
    {"alert_reserve": -1},
    {"cameras": "cam-1"},
])
def test_parse_refuses(raw):
    with pytest.raises(ConfigError):
        CloudConfig.parse(raw, "cloud")


def test_unknown_trial_camera_refused(tmp_path):
    import yaml
    raw = yaml.safe_load((vgconfig.ENGINE_DIR / "engine.yaml").read_text(encoding="utf-8"))
    raw["cloud"] = {"cameras": ["no-such-camera"]}
    path = tmp_path / "engine.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ConfigError, match="no-such-camera"):
        vgconfig.load(path)


# -- the health stage ----------------------------------------------------------

class FakeTrial:
    def __init__(self, status, problem=None):
        self._status = status
        self.problem = problem

    def status(self):
        if isinstance(self._status, Exception):
            raise self._status
        return self._status


def cloud_stage(store):
    # The developer console's view; the site's System Health does not carry it
    # (test_cloud_runtime.py::test_not_on_the_sites_system_health).
    return store._cloud_stage()


def test_off_is_healthy_and_says_so(bare_live_store):
    stage = cloud_stage(bare_live_store)
    assert stage.healthy and stage.detail == "Switched off."
    assert stage.cloud.state == "off"


def test_switched_on_but_not_running_says_so(bare_live_store):
    store = bare_live_store
    store.config = replace(store.config, cloud=replace(store.config.cloud, enabled=True))
    stage = cloud_stage(store)
    assert not stage.healthy and "not running" in stage.detail


def test_paused_says_back_at_ten_cairo(bare_live_store):
    store = bare_live_store
    resets = datetime(2026, 12, 8, 8, 0, tzinfo=UTC)          # 00:00 Pacific
    store.cloud_trial = FakeTrial(U.CloudStatus(
        U.PAUSED, "Cloud description paused: free quota used.", resets_at=resets,
        used_today=460, limit_today=500, every_min=10))
    stage = cloud_stage(store)
    assert not stage.healthy
    expected = store.clock.local(resets).strftime("%H:%M")
    assert f"Back at {expected}" in stage.detail
    assert "Edge alerts are not affected" in stage.detail
    wire = stage.model_dump(by_alias=True)["cloud"]
    assert wire["state"] == "paused_quota"
    assert wire["usedToday"] == 460 and wire["limitToday"] == 500
    assert wire["resetsAt"]["utc"] == resets


def test_unreachable_says_since(bare_live_store):
    store = bare_live_store
    since = datetime(2026, 12, 8, 7, 5, tzinfo=UTC)
    store.cloud_trial = FakeTrial(U.CloudStatus(U.UNREACHABLE, "x", since=since))
    stage = cloud_stage(store)
    assert not stage.healthy
    assert f"since {store.clock.local(since).strftime('%H:%M')}" in stage.detail
    assert stage.cloud.since.utc == since


def test_waiting_for_limits_is_unhealthy(bare_live_store):
    store = bare_live_store
    store.cloud_trial = FakeTrial(U.CloudStatus(U.WAITING, "Waiting for the real free limits."))
    stage = cloud_stage(store)
    assert not stage.healthy and stage.cloud.state == "waiting_for_limits"


def test_on_shows_use_and_plan(bare_live_store):
    store = bare_live_store
    store.cloud_trial = FakeTrial(U.CloudStatus(
        U.ON, "Describing.", used_today=12, limit_today=20, every_min=180, reduced=True))
    stage = cloud_stage(store)
    assert stage.healthy
    assert "12 of 20 used today" in stage.detail and "reduced" in stage.detail


def test_a_broken_trial_is_a_stage_not_a_500(bare_live_store):
    store = bare_live_store
    store.cloud_trial = FakeTrial(RuntimeError("boom"))
    stage = cloud_stage(store)
    assert not stage.healthy and "RuntimeError" in stage.detail


def test_a_tick_problem_shows(bare_live_store):
    store = bare_live_store
    store.cloud_trial = FakeTrial(U.CloudStatus(U.ON, "Describing."),
                                  problem="The cloud trial hit an error (OSError).")
    stage = cloud_stage(store)
    assert not stage.healthy and "OSError" in stage.detail


def test_states_match_the_wire():
    wire = S.CloudStatus.model_fields["state"].annotation
    assert set(wire.__args__) == set(U.STATES)


# -- the frame tray ------------------------------------------------------------

def test_tray_keeps_the_latest_frame_per_camera():
    from vg.features.cloud_describe import CloudFrameTray
    from vg.ingest.framebus import FrameBus
    from vg.ingest.source import Frame

    bus = FrameBus()
    tray = CloudFrameTray(bus, ["cam-1"], rate_hz=100.0)
    tray.start()
    try:
        at = datetime(2026, 12, 8, 7, 0, tzinfo=UTC)
        image = np.full((4, 4, 3), 7, np.uint8)
        deadline = _time.monotonic() + 5
        while tray.latest("cam-1") is None and _time.monotonic() < deadline:
            bus.publish(Frame("cam-1", image, at, 1))
            _time.sleep(0.02)
        got = tray.latest("cam-1")
        assert got is not None and got[0] == at
        image[:] = 0                                 # the tray holds its own copy
        assert got[1].max() == 7
        assert tray.latest("cam-2") is None
    finally:
        tray.stop()


def test_tray_is_not_a_known_camera_feature():
    # The trial is configured under `cloud:`, not as a camera feature, so no
    # other feature can come to depend on it (rule 9).
    assert "cloud_describe" not in vgconfig.FEATURES
    assert timedelta(minutes=10).total_seconds() > U.FRESH_S
