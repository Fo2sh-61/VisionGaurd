"""Settings › General and Alerts (23 Nov 2026 design): the rows that now save.

Time zone, how long event clips are kept, quiet hours for alert emails, and
the repeat window. Each one is real: it is checked, saved, reported back, and
changes what the engine does - a time zone moves every site clock at once, a
quiet hour holds an email until morning, a repeat inside the window is logged
as skipped rather than sent.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg import config as vgconfig  # noqa: E402
from vg import settings_store as site_store  # noqa: E402
from vg.alerts import events, providers  # noqa: E402
from vg.alerts.service import AlertService  # noqa: E402
from vg.alerts.store import AlertStore  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api import schemas as S  # noqa: E402
from vg.api.app import create_app  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from vg.clock import FixedClock, SiteClock  # noqa: E402
from vg.config import AlertsConfig  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402
from vg.settings_store import Delivery, SiteSettingsStore  # noqa: E402

#: 09:30 UTC is 12:30 in Cairo summer time (the test clock is a fixed +3h).
NOW = datetime(2026, 10, 6, 9, 30, tzinfo=timezone.utc)
CAIRO_SUMMER = FixedClock(offset_minutes=180)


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


# ---------------------------------------------------------------------------
# what may be saved
# ---------------------------------------------------------------------------

class TestChecks:
    @pytest.mark.parametrize("update", [
        {"timezone": "Mars/Olympus"},
        {"clip_retention_days": 3},
        {"repeat_minutes": 7},
        {"quiet_from": "late"},
        {"quiet_on": True, "quiet_from": "22:00", "quiet_to": "22:00"},
    ])
    def test_a_value_settings_does_not_offer_is_refused(self, live_site, site, update):
        with pytest.raises(ValueError):
            live_site.save_site_settings("a", S.SiteSettingsUpdate(**update))
        assert site.get_all() == {}

    def test_every_new_key_round_trips(self, live_site):
        live_site.save_site_settings("a", S.SiteSettingsUpdate(
            timezone="Asia/Riyadh", clip_retention_days=90, quiet_on=True,
            quiet_from="21:30", quiet_to="06:15", repeat_minutes=30))
        profile = live_site.school_profile()
        assert profile.timezone == "Asia/Riyadh"
        assert profile.clip_retention_days == 90
        assert (profile.quiet_on, profile.quiet_from, profile.quiet_to) == (True, "21:30", "06:15")
        assert profile.repeat_minutes == 30
        assert "Asia/Riyadh" in profile.timezone_choices
        assert profile.repeat_choices == [5, 15, 30, 60]

    def test_nothing_saved_reads_the_defaults(self, live_site):
        profile = live_site.school_profile()
        assert profile.timezone == live_site.config.timezone
        assert profile.clip_retention_days == live_site.config.storage.clip_retention_days
        assert profile.quiet_on is False
        assert profile.repeat_minutes == 15

    def test_the_disk_is_a_reading_or_absent_never_zero(self, live_site):
        profile = live_site.school_profile()
        if profile.disk_total_bytes is not None:
            assert profile.disk_total_bytes > 0
            assert 0 <= (profile.disk_used_bytes or 0) <= profile.disk_total_bytes


# ---------------------------------------------------------------------------
# a save takes effect at once
# ---------------------------------------------------------------------------

class TestTakesEffect:
    def test_a_saved_time_zone_moves_every_site_clock(self, live_site):
        other = SiteClock(live_site.config.timezone)
        live_site.save_site_settings("a", S.SiteSettingsUpdate(timezone="Europe/London"))
        assert live_site.clock.name == "Europe/London"
        assert other.name == "Europe/London"
        assert live_site.config.timezone == "Europe/London"
        assert live_site.site().timezone == "Europe/London"

    def test_a_saved_clip_retention_reaches_the_sweeps(self, live_site):
        live_site.save_site_settings("a", S.SiteSettingsUpdate(clip_retention_days=7))
        assert site_store.clip_days(30) == 7
        assert live_site.site().clip_retention_days == 7

    def test_saved_values_hold_after_a_restart(self, tmp_path, monkeypatch):
        db = tmp_path / "v.db"
        store = SiteSettingsStore(db)
        store.save({"timezone": "Asia/Dubai", "clip_retention_days": "60"}, "a")
        store.close_db()
        cfg = vgconfig.load()
        monkeypatch.setattr(app_module, "_database", lambda _cfg: db)
        try:
            again = app_module._with_saved_settings(cfg)
            assert again.timezone == "Asia/Dubai"
            assert again.storage.clip_retention_days == 60
            assert site_store.clip_days(30) == 60
        finally:
            site_store.set_clip_days(None)

    def test_unreadable_rows_leave_engine_yaml_in_force(self, monkeypatch, tmp_path):
        cfg = vgconfig.load()
        monkeypatch.setattr(app_module, "_database", lambda _cfg: tmp_path / "no" / "x.db")
        assert app_module._with_saved_settings(cfg) is cfg


class TestEndpoint:
    def test_admin_saves_the_time_zone_over_http(self, live_site, authed):
        client = authed(create_app(), "admin")
        res = client.patch("/settings/site", json={"timezone": "Asia/Kuwait",
                                                   "repeatMinutes": 60})
        assert res.status_code == 200, res.text
        assert res.json()["timezone"] == "Asia/Kuwait"
        assert res.json()["repeatMinutes"] == 60

    def test_a_bad_time_zone_is_a_422_with_a_reason(self, live_site, authed):
        client = authed(create_app(), "admin")
        res = client.patch("/settings/site", json={"timezone": "Nowhere/Here"})
        assert res.status_code == 422

    def test_an_it_account_cannot_save(self, live_site, authed):
        client = authed(create_app(), "it")
        res = client.patch("/settings/site", json={"quietOn": True})
        assert res.status_code == 403


# ---------------------------------------------------------------------------
# quiet hours, as wall-clock arithmetic
# ---------------------------------------------------------------------------

class TestQuietHours:
    def local(self, hhmm: str) -> datetime:
        h, m = map(int, hhmm.split(":"))
        return datetime(2026, 10, 6, h, m)

    @pytest.mark.parametrize("hhmm, quiet", [
        ("21:59", False), ("22:00", True), ("23:30", True), ("02:00", True),
        ("05:59", True), ("06:00", False), ("12:00", False)])
    def test_across_midnight(self, hhmm, quiet):
        pacing = Delivery(quiet_on=True, quiet_from="22:00", quiet_to="06:00")
        assert pacing.quiet_at(self.local(hhmm)) is quiet

    def test_within_one_day(self):
        pacing = Delivery(quiet_on=True, quiet_from="13:00", quiet_to="15:00")
        assert pacing.quiet_at(self.local("14:00"))
        assert not pacing.quiet_at(self.local("15:00"))

    def test_off_is_never_quiet(self):
        assert not Delivery(quiet_on=False).quiet_at(self.local("23:00"))

    def test_the_end_is_the_next_one(self):
        pacing = Delivery(quiet_on=True, quiet_from="22:00", quiet_to="06:00")
        assert pacing.quiet_ends(self.local("23:00")) == datetime(2026, 10, 7, 6, 0)
        assert pacing.quiet_ends(self.local("02:00")) == datetime(2026, 10, 6, 6, 0)


# ---------------------------------------------------------------------------
# the sender, paced
# ---------------------------------------------------------------------------

class Clockwork:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)


class FakeSender:
    def __init__(self):
        self.sent = []

    def send(self, message, destination):
        self.sent.append((destination, message))
        return providers.SendResult.accepted(f"SM{len(self.sent)}")


@pytest.fixture
def alert_db(tmp_path):
    store = AlertStore(tmp_path / "alerts.db")
    for kind in ("camera", "intrusion", "vehicles"):
        store.update_rule(kind, email=True)
    store.add_recipient("email", "a@site.example", "A")
    yield store
    store.close_db()


def paced(store, pacing: Delivery, clock: Clockwork):
    sender = FakeSender()
    service = AlertService(AlertsConfig(), store, None, CAIRO_SUMMER,
                           senders=lambda ch: sender if ch == "email" else None,
                           now=clock)
    service.bind(delivery=lambda: pacing)
    return service, sender


class TestRepeatWindow:
    def test_the_same_camera_alert_inside_the_window_is_skipped(self, alert_db):
        clock = Clockwork(NOW)
        service, sender = paced(alert_db, Delivery(repeat_minutes=15), clock)
        service.enqueue(events.camera_down("cam-a", NOW))
        service.step()
        clock.advance(minutes=5)
        service.enqueue(events.camera_down("cam-a", clock.now))
        service.step()
        assert len(sender.sent) == 1
        reasons = sorted((r.outcome, r.reason) for r in alert_db.recent(10))
        assert ("skipped", "repeat") in reasons

    def test_after_the_window_it_is_sent_again(self, alert_db):
        clock = Clockwork(NOW)
        service, sender = paced(alert_db, Delivery(repeat_minutes=15), clock)
        service.enqueue(events.camera_down("cam-a", NOW))
        service.step()
        clock.advance(minutes=16)
        service.enqueue(events.camera_down("cam-a", clock.now))
        service.step()
        assert len(sender.sent) == 2

    def test_another_camera_is_not_the_same_alert(self, alert_db):
        clock = Clockwork(NOW)
        service, sender = paced(alert_db, Delivery(repeat_minutes=15), clock)
        service.enqueue(events.camera_down("cam-a", NOW))
        service.enqueue(events.camera_down("cam-b", NOW))
        service.step()
        service.step()
        assert len(sender.sent) == 2

    def test_a_restricted_zone_is_never_cut(self, alert_db):
        clock = Clockwork(NOW)
        service, sender = paced(alert_db, Delivery(repeat_minutes=60), clock)
        service.enqueue(events.intrusion_opened("z1", "cam-a", NOW))
        service.step()
        clock.advance(minutes=1)
        service.enqueue(events.intrusion_opened("z2", "cam-a", clock.now))
        service.step()
        assert len(sender.sent) == 2

    def test_without_pacing_bound_nothing_changes(self, alert_db):
        sender = FakeSender()
        service = AlertService(AlertsConfig(), alert_db, None, CAIRO_SUMMER,
                               senders=lambda ch: sender, now=Clockwork(NOW))
        service.enqueue(events.camera_down("cam-a", NOW))
        service.enqueue(events.camera_down("cam-a", NOW + timedelta(minutes=1)))
        service.step()
        service.step()
        assert len(sender.sent) == 2


class TestQuietDelivery:
    # 19:30 UTC is 22:30 in Cairo summer time: inside 22:00-06:00.
    NIGHT = datetime(2026, 10, 6, 19, 30, tzinfo=timezone.utc)

    def test_a_camera_email_waits_until_the_quiet_hours_end(self, alert_db):
        clock = Clockwork(self.NIGHT)
        pacing = Delivery(quiet_on=True, quiet_from="22:00", quiet_to="06:00")
        service, sender = paced(alert_db, pacing, clock)
        service.enqueue(events.camera_down("cam-a", self.NIGHT))
        service.step()
        assert sender.sent == []
        (row,) = alert_db.recent(5)
        assert row.outcome == "queued"
        clock.now = datetime(2026, 10, 7, 2, 59, tzinfo=timezone.utc)   # 05:59 local
        service.step()
        assert sender.sent == []
        clock.now = datetime(2026, 10, 7, 3, 0, tzinfo=timezone.utc)    # 06:00 local
        service.step()
        assert len(sender.sent) == 1

    def test_a_restricted_zone_still_goes_out_at_night(self, alert_db):
        clock = Clockwork(self.NIGHT)
        pacing = Delivery(quiet_on=True, quiet_from="22:00", quiet_to="06:00")
        service, sender = paced(alert_db, pacing, clock)
        service.enqueue(events.intrusion_opened("z1", "cam-a", self.NIGHT))
        service.step()
        assert len(sender.sent) == 1

    def test_a_blacklisted_car_still_goes_out_at_night(self, alert_db):
        clock = Clockwork(self.NIGHT)
        pacing = Delivery(quiet_on=True, quiet_from="22:00", quiet_to="06:00")
        service, sender = paced(alert_db, pacing, clock)
        service.enqueue(events.gate_alert("p1", "cam-g", self.NIGHT, "ABC 123", 1,
                                          "blacklist", 0.9, False))
        service.step()
        assert len(sender.sent) == 1
