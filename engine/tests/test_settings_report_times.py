"""Settings: when the daily and weekly reports are final (spec 038 slice 5)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg import config as vgconfig  # noqa: E402
from vg import settings_store as site_store  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api import schemas as S  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from vg.clock import SiteClock  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402
from vg.settings_store import SiteSettingsStore  # noqa: E402


@pytest.fixture
def site(tmp_path):
    store = SiteSettingsStore(tmp_path / "site.db")
    yield store
    store.close_db()


@pytest.fixture
def live_site(user_store, site):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]),
                      users=user_store, site_settings=site)
    app_module.set_store(store)
    yield store
    site_store.set_clip_days(None)
    SiteClock.retarget_all(store.config.timezone)


def test_nothing_saved_reads_the_defaults(live_site):
    profile = live_site.school_profile()
    assert (profile.daily_report_time, profile.weekly_report_time) == ("16:30", "08:00")
    assert live_site.report_times() == ("16:30", "08:00")


def test_both_times_round_trip_and_reach_the_sender(live_site):
    profile = live_site.save_site_settings("a", S.SiteSettingsUpdate(
        daily_report_time="17:15", weekly_report_time="9:00"))
    assert (profile.daily_report_time, profile.weekly_report_time) == ("17:15", "09:00")
    assert live_site.report_times() == ("17:15", "09:00")


@pytest.mark.parametrize("update", [
    {"daily_report_time": "late"}, {"weekly_report_time": "25:00"},
    {"daily_report_time": ""}])
def test_a_bad_time_is_refused_and_nothing_is_written(live_site, site, update):
    with pytest.raises(ValueError):
        live_site.save_site_settings("a", S.SiteSettingsUpdate(**update))
    assert site.get_all() == {}


def test_the_audit_entry_comes_before_the_write(live_site, site):
    order: list[str] = []
    real_log, real_save = live_site._log, site.save
    live_site._log = lambda *a, **k: (order.append("log"), real_log(*a, **k))[1]
    site.save = lambda *a, **k: (order.append("save"), real_save(*a, **k))[1]
    live_site.save_site_settings("a", S.SiteSettingsUpdate(daily_report_time="17:00"))
    assert order == ["log", "save"]


def test_a_garbled_saved_row_falls_back_not_raises():
    assert site_store.report_times({"daily_report_time": "??", "weekly_report_time": ""}) == (
        "16:30", "08:00")


def test_the_keys_are_saveable():
    assert {"daily_report_time", "weekly_report_time"} <= set(site_store.KEYS)
