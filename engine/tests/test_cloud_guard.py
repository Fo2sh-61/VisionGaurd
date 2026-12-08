"""Spec 037: the quota guard counts per model on the Pacific day."""

from datetime import datetime, timedelta, timezone

import pytest

from vg.cloud import guard as G

UTC = timezone.utc
MAIN, OVER = "gemini-3.5-flash-lite", "gemma-4-26b-it"


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


@pytest.fixture
def make(tmp_path):
    made = []

    def build(limits=None, reserve=1, clock=None, database=tmp_path / "vg.db"):
        g = G.QuotaGuard(database, limits if limits is not None else
                         {MAIN: G.Limit(5, None), OVER: G.Limit(3, None)},
                         MAIN, reserve, clock or Clock(datetime(2026, 12, 8, 9, tzinfo=UTC)))
        made.append(g)
        return g

    yield build
    for g in made:
        g.close_db()


def test_resets_at_midnight_pacific_which_is_ten_in_cairo_in_winter():
    # 8 Dec 2026, 07:00 UTC = 09:00 Cairo = 23:00 Pacific on the 7th.
    now = datetime(2026, 12, 8, 7, 0, tzinfo=UTC)
    assert G.pacific_day(now) == "2026-12-07"
    reset = G.resets_at(now)
    assert reset == datetime(2026, 12, 8, 8, 0, tzinfo=UTC)          # 00:00 PST
    from zoneinfo import ZoneInfo
    assert reset.astimezone(ZoneInfo("Africa/Cairo")).strftime("%H:%M") == "10:00"
    # One minute after the reset it is the next Pacific day.
    assert G.pacific_day(reset + timedelta(minutes=1)) == "2026-12-08"


def test_no_limits_means_no_sweep_and_no_alert(make):
    g = make(limits={})
    assert not g.configured
    assert g.allow(MAIN, G.SWEEP) == G.Decision(False, G.NO_LIMITS)
    assert g.allow(MAIN, G.ALERT) == G.Decision(False, G.NO_LIMITS)


def test_a_zero_limit_is_not_a_limit(make):
    g = make(limits={MAIN: G.Limit(0)})
    assert not g.configured


def test_sweeps_stop_at_limit_minus_reserve_alerts_use_the_reserve(make):
    g = make()                                    # 5 a day, reserve 1
    for _ in range(4):
        assert g.allow(MAIN, G.SWEEP).ok
        g.record(MAIN)
    assert g.allow(MAIN, G.SWEEP) == G.Decision(False, G.QUOTA)
    assert g.allow(MAIN, G.ALERT).ok
    g.record(MAIN)
    assert g.allow(MAIN, G.ALERT) == G.Decision(False, G.QUOTA)


def test_overflow_model_is_for_sweeps_only(make):
    g = make()
    assert g.allow(OVER, G.SWEEP).ok
    assert not g.allow(OVER, G.ALERT).ok


def test_count_survives_a_restart(tmp_path, make):
    g = make()
    g.record(MAIN, tokens=900)
    g.record(MAIN)
    g.close_db()
    again = make()
    assert again.used(MAIN) == 2
    assert again.used(OVER) == 0


def test_count_starts_again_on_the_next_pacific_day(make):
    clock = Clock(datetime(2026, 12, 8, 7, 59, tzinfo=UTC))
    g = make(clock=clock)
    for _ in range(4):
        g.record(MAIN)
    assert not g.allow(MAIN, G.SWEEP).ok
    clock.at = datetime(2026, 12, 8, 8, 0, tzinfo=UTC)            # 10:00 Cairo
    assert g.used(MAIN) == 0
    assert g.allow(MAIN, G.SWEEP).ok


def test_per_minute_window(make):
    clock = Clock(datetime(2026, 12, 8, 9, tzinfo=UTC))
    g = make(limits={MAIN: G.Limit(100, 2)}, clock=clock)
    g.record(MAIN)
    g.record(MAIN)
    assert g.allow(MAIN, G.SWEEP) == G.Decision(False, G.PER_MINUTE)
    clock.at += timedelta(seconds=61)
    assert g.allow(MAIN, G.SWEEP).ok


def test_exhaust_takes_the_providers_word(make):
    g = make()
    g.record(MAIN)
    g.exhaust(MAIN)
    assert g.used(MAIN) == 5
    assert not g.allow(MAIN, G.ALERT).ok


def test_memory_guard_without_database(make):
    g = make(database=None)
    assert not g.persistent
    g.record(MAIN)
    assert g.used(MAIN) == 1


def test_plan_fits_thirty_cameras_in_the_owners_numbers():
    # 30 cameras = 4 mosaics, 12 h, every 10 min = 288 a day; 500 minus 40 reserve.
    plan = G.plan_sweeps(4, 12 * 60, 10, 460)
    assert plan.every_min == 10 and not plan.reduced and plan.per_day == 288


def test_plan_is_reduced_when_the_real_limit_is_small():
    # Our project once got 20 a day: 4 mosaics a sweep, 10% kept for retries.
    plan = G.plan_sweeps(4, 12 * 60, 10, 20)
    assert plan.reduced
    assert plan.every_min == 180                   # 4 sweeps a day
    assert plan.per_day <= 18


def test_plan_none_when_not_one_sweep_fits():
    assert G.plan_sweeps(4, 720, 10, 3) is None


def test_second_pool_may_describe_alerts_and_keeps_a_reserve(make):
    g = G.QuotaGuard(None, {MAIN: G.Limit(5), "second": G.Limit(5), OVER: G.Limit(5)},
                     MAIN, 1, alert_models=("second",))
    try:
        assert g.allow("second", G.ALERT).ok
        assert not g.allow(OVER, G.ALERT).ok
        for _ in range(4):
            g.record("second")
        assert g.allow("second", G.SWEEP).reason == G.QUOTA
        assert g.allow("second", G.ALERT).ok
        assert g.sweep_allowance("second") == 4 and g.sweep_allowance(OVER) == 5
    finally:
        g.close_db()


def test_tokens_per_minute(make):
    clock = Clock(datetime(2026, 12, 8, 9, tzinfo=UTC))
    g = make(limits={OVER: G.Limit(14_400, 30, 16_000), MAIN: G.Limit(500)}, clock=clock)
    g.record(OVER, tokens=9_000)
    assert g.allow(OVER, G.SWEEP).ok
    g.record(OVER, tokens=7_000)
    assert g.allow(OVER, G.SWEEP) == G.Decision(False, G.PER_MINUTE)
    clock.at += timedelta(seconds=60)
    assert g.allow(OVER, G.SWEEP).ok


def test_from_config_takes_the_config_values():
    from vg.config import CloudConfig, CloudLimit
    cfg = CloudConfig(limits={"gemini-3.5-flash-lite": CloudLimit(500, 15, 250_000)},
                      alert_reserve=40)
    g = G.QuotaGuard.from_config(cfg, None)
    assert g.alert_models == ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
    assert g.sweep_allowance() == 460
    assert not G.QuotaGuard.from_config(CloudConfig(), None).configured
