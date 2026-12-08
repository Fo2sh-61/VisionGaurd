"""Spec 037: the trial's thread - sweeps, alert frames, quota and outages.

Fake Gemini, fake clock, throwaway SQLite. No network.
"""

import json
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from vg.cloud import guard as G
from vg.cloud import outbox as O
from vg.cloud import uploader as U
from vg.cloud.describe import Describer
from vg.config import CloudConfig, CloudLimit
from vg.events.cloud_notes import CloudNoteStore

CAIRO = ZoneInfo("Africa/Cairo")
MAIN, SECOND, OVER = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-26b-it"
# 8 Dec 2026, 09:00 Cairo (winter, UTC+2) = 07:00 UTC = 23:00 Pacific on the 7th.
NINE_CAIRO = datetime(2026, 12, 8, 7, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


class FakeGemini:
    """Answers every sweep tile and every alert; `fail` makes it raise."""

    def __init__(self):
        self.calls = []
        self.fail = None
        self.interactions = self

    def __call__(self, api_key):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        if self.fail is not None:
            raise self.fail
        if kw["response_format"]["schema"].get("required") == ["rooms"]:
            body = {"rooms": [{"tile": n, "text": "Children playing on mats."}
                              for n in range(1, 10)]}
        else:
            body = {"text": "An adult crosses the corridor."}
        return SimpleNamespace(output_text=json.dumps(body),
                               usage=SimpleNamespace(total_tokens=600))


class Rig:
    def __init__(self, tmp_path, cameras=9, limits=None, overflow="", reserve=1,
                 enabled=True, offline=(), at=NINE_CAIRO, second=""):
        self.clock = Clock(at)
        limits = {MAIN: CloudLimit(100, None)} if limits is None else limits
        self.config = CloudConfig(enabled=enabled, second_model=second,
                                  overflow_model=overflow, limits=limits,
                                  alert_reserve=reserve)
        db = tmp_path / "vg.db"
        self.guard = G.QuotaGuard.from_config(self.config, db, self.clock)
        self.outbox = O.Outbox(db)
        self.notes = CloudNoteStore(db)
        self.gemini = FakeGemini()
        self.describer = Describer(MAIN, "not-a-key", client_factory=self.gemini)
        self.cams = [(f"cam-{i:02d}", f"Room {i}") for i in range(cameras)]
        self.offline = set(offline)
        self.trial = U.CloudTrial(self.config, CAIRO, self.guard, self.outbox, self.notes,
                                  self.describer, lambda: self.cams, self.tray, self.clock)

    def tray(self, camera_id):
        if camera_id in self.offline:
            return None
        return self.clock.at - timedelta(seconds=20), np.zeros((72, 128, 3), np.uint8)

    def advance(self, minutes):
        self.clock.at += timedelta(minutes=minutes)

    def all_notes(self):
        return [n for c, _ in self.cams for n in self.notes.latest(c, 100)]

    def close(self):
        self.guard.close_db()
        self.outbox.close_db()
        self.notes.close_db()


@pytest.fixture
def rig(tmp_path):
    made = []

    def build(**kw):
        r = Rig(tmp_path, **kw)
        made.append(r)
        return r

    yield build
    for r in made:
        r.close()


def test_off_sends_nothing(rig):
    r = rig(enabled=False)
    status = r.trial.tick()
    assert status.state == U.OFF
    assert r.gemini.calls == [] and r.outbox.count() == 0
    assert r.trial.alert("a", "cam-00", [b"x"], r.clock.at) is False


def test_without_real_limits_waits_and_sends_nothing(rig):
    r = rig(limits={})
    status = r.trial.tick()
    assert status.state == U.WAITING
    assert "limits" in status.reason
    assert r.gemini.calls == [] and r.outbox.count() == 0


def test_without_a_key_waits_and_says_so(rig):
    r = rig()
    r.trial.describer = None
    status = r.trial.tick()
    assert status.state == U.WAITING and "GEMINI_API_KEY" in status.reason
    assert r.outbox.count() == 0


def test_thirty_cameras_four_calls_one_note_each_offline_not_described(rig):
    r = rig(cameras=30, offline=("cam-29",))
    status = r.trial.tick()
    assert status.state == U.ON
    assert len(r.gemini.calls) == 4
    notes = r.all_notes()
    assert len(notes) == 30
    offline = r.notes.latest("cam-29")[0]
    assert offline.text is None and offline.reason == "camera_offline"
    assert all(n.text == "Children playing on mats." for n in notes if n.camera_id != "cam-29")
    assert {n.source for n in notes} == {"sweep"} and {n.model for n in notes} == {MAIN}
    assert r.outbox.count() == 0
    assert r.guard.used(MAIN) == 4


def test_stale_frame_is_an_offline_tile(rig):
    r = rig(cameras=1)
    r.trial._tray = lambda c: (r.clock.at - timedelta(minutes=5), np.zeros((9, 9, 3), np.uint8))
    r.trial.tick()
    assert r.notes.latest("cam-00")[0].reason == "camera_offline"


def test_one_sweep_per_interval(rig):
    r = rig()
    r.trial.tick()
    r.advance(5)
    r.trial.tick()
    assert len(r.gemini.calls) == 1
    r.advance(5)
    r.trial.tick()
    assert len(r.gemini.calls) == 2


def test_nothing_outside_nursery_hours(rig):
    r = rig(at=datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc))      # 20:00 Cairo
    status = r.trial.tick()
    assert status.state == U.ON and "Outside nursery hours" in status.reason
    assert r.gemini.calls == [] and r.outbox.count() == 0
    assert r.trial.alert("a", "cam-00", [b"x"], r.clock.at) is False
    assert r.outbox.count() == 0


def test_quota_pauses_sweeps_until_ten_cairo(rig):
    r = rig(limits={MAIN: CloudLimit(100, None)}, reserve=10)
    for _ in range(89):                                 # used earlier today
        r.guard.record(MAIN)
    r.trial.tick()
    assert len(r.gemini.calls) == 1                     # 90 = 100 minus the alert reserve
    r.advance(10)
    status = r.trial.tick()
    assert len(r.gemini.calls) == 1
    assert status.state == U.PAUSED
    assert status.used_today == 90 and status.limit_today == 100
    assert status.resets_at.astimezone(CAIRO).strftime("%H:%M") == "10:00"
    # The reserve is still there for an alert.
    assert r.trial.alert("a1", "cam-00", [b"\xff\xd8x"], r.clock.at)
    r.trial.tick()
    assert len(r.gemini.calls) == 2 and r.notes.for_alert("a1")
    # 10:00 Cairo: the provider's day turns over and sweeps come back.
    r.clock.at = datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc)
    assert r.trial.tick().state == U.ON
    assert len(r.gemini.calls) == 3


def test_overflow_counts_in_the_plan(rig):
    r = rig(cameras=30, limits={MAIN: CloudLimit(20, None), OVER: CloudLimit(500, None)},
            overflow=OVER, reserve=5)
    status = r.trial.status()
    assert status.every_min == 10 and not status.reduced


def test_overflow_takes_sweeps_never_alerts(rig):
    r = rig(limits={MAIN: CloudLimit(2, None), OVER: CloudLimit(1000, None)},
            overflow=OVER, reserve=1)
    r.trial.tick()                                      # main: 1 of 2, reserve 1
    r.advance(10)
    r.trial.tick()                                      # main full for sweeps -> overflow
    assert [c["model"] for c in r.gemini.calls] == [MAIN, OVER]
    assert OVER in r.trial.status().reason
    assert r.notes.latest("cam-00")[0].model == OVER
    # An alert uses the reserve on the main model.
    assert r.trial.alert("a1", "cam-00", [b"\xff\xd8x"], r.clock.at)
    r.trial.tick()
    assert r.gemini.calls[-1]["model"] == MAIN
    # Main fully used: the next alert waits, it never goes to the overflow model.
    assert r.trial.alert("a2", "cam-00", [b"\xff\xd8y"], r.clock.at)
    r.trial.tick()
    assert all(c["model"] == MAIN for c in r.gemini.calls
               if c["response_format"]["schema"].get("required") == ["text"])
    assert r.outbox.count(O.ALERT_FRAMES) == 1
    assert r.trial.status().waiting_alerts == 1


def test_alert_returns_at_once_and_is_described(rig):
    r = rig(cameras=1)
    frames = [np.zeros((720, 1280, 3), np.uint8)] * 4
    assert r.trial.alert("alert-7", "cam-00", frames, r.clock.at) is True
    item = r.outbox.oldest()
    assert item.kind == O.ALERT_FRAMES and len(item.blobs) == 3       # at most 3
    assert r.gemini.calls == []                                        # not sent inline
    r.trial.tick()
    note = r.notes.for_alert("alert-7")[0]
    assert note.source == "alert" and note.text == "An adult crosses the corridor."
    assert note.camera_id == "cam-00" and note.model == MAIN


def test_alert_never_raises(rig):
    r = rig()
    r.trial.outbox = None                                 # anything broken inside
    assert r.trial.alert("a", "cam-00", [b"x"], r.clock.at) is False


def test_outage_keeps_alerts_in_order_drops_stale_sweeps(rig):
    r = rig(cameras=1)
    r.gemini.fail = ConnectionError("connection refused")
    down_at = r.clock.at
    r.trial.alert("a1", "cam-00", [b"\xff\xd81"], r.clock.at)
    status = r.trial.tick()
    assert status.state == U.UNREACHABLE and status.since == down_at
    r.advance(5)
    r.trial.alert("a2", "cam-00", [b"\xff\xd82"], r.clock.at)
    for _ in range(6):                                    # an hour down
        r.advance(10)
        r.trial.tick()
    assert r.trial.status().since == down_at
    assert r.outbox.count(O.ALERT_FRAMES) == 2
    assert r.outbox.count(O.SWEEP) <= 1                   # only the latest sweep is kept
    assert r.guard.used(MAIN) == 0                        # never reached: never counted
    # Back online.
    r.gemini.fail = None
    r.gemini.calls.clear()
    status = r.trial.tick()
    assert status.state == U.ON
    alert_calls = [c for c in r.gemini.calls
                   if c["response_format"]["schema"].get("required") == ["text"]]
    assert len(alert_calls) == 2
    assert [n.alert_id for n in r.notes.latest("cam-00", 50) if n.source == "alert"] == \
        ["a2", "a1"]                                      # newest first: a1 went first
    assert r.outbox.count() == 0


def test_provider_says_quota_used_before_our_count(rig):
    r = rig(limits={MAIN: CloudLimit(100, None)})
    r.gemini.fail = RuntimeError("429 RESOURCE_EXHAUSTED")
    status = r.trial.tick()
    assert status.state == U.PAUSED
    assert r.guard.used(MAIN) == 100
    assert r.outbox.count(O.SWEEP) == 1                    # kept until it goes stale


def test_refused_is_a_note_with_a_reason_not_a_retry(rig):
    r = rig(cameras=2)
    r.gemini.fail = RuntimeError("403 permission denied")
    r.trial.tick()
    assert [n.reason for n in r.all_notes()] == ["refused", "refused"]
    assert r.outbox.count() == 0


def test_unknown_error_given_up_after_three_tries(rig):
    r = rig(cameras=1)
    r.trial.alert("a", "cam-00", [b"x"], r.clock.at)
    r.gemini.fail = ValueError("odd")
    for _ in range(3):
        r.trial.tick()
    assert r.notes.for_alert("a")[0].reason == "failed"
    assert r.outbox.count(O.ALERT_FRAMES) == 0


def test_a_broken_tick_is_a_problem_not_a_crash(rig):
    r = rig()

    def broken(_):
        raise RuntimeError("tray")
    r.trial._tray = broken
    status = r.trial.tick()
    assert r.trial.problem and "RuntimeError" in r.trial.problem
    assert status.state == U.ON


def test_small_real_limit_reduces_the_sweep_plan(rig):
    r = rig(cameras=30, limits={MAIN: CloudLimit(20, None)}, reserve=0)
    status = r.trial.status()
    assert status.reduced and status.every_min == 180


def test_limits_that_fit_no_sweep_wait(rig):
    r = rig(cameras=30, limits={MAIN: CloudLimit(4, None)}, reserve=1)
    status = r.trial.tick()
    assert status.state == U.WAITING and r.gemini.calls == []


def test_thread_starts_and_stops(rig):
    r = rig()
    r.trial._tick_s = 0.01
    r.trial.start()
    r.trial.stop()


def test_hours_follow_the_config(rig):
    r = rig()
    r.trial.config = replace(r.config, hours_from=time(10, 0))
    assert not r.trial.in_hours(NINE_CAIRO)


def test_second_pool_takes_sweeps_and_alerts_gemma_only_sweeps(rig):
    # The real limits (research.md, 8 Dec 2026), with the main pool used up.
    r = rig(limits={MAIN: CloudLimit(500, 15, 250_000), SECOND: CloudLimit(500, 15, 250_000),
                    OVER: CloudLimit(14_400, 30, 16_000)},
            second=SECOND, overflow=OVER, reserve=40)
    for _ in range(500):
        r.guard.record(MAIN)
    r.trial.tick()
    assert r.gemini.calls[-1]["model"] == SECOND
    assert r.trial.alert("a1", "cam-00", [b"\xff\xd8x"], r.clock.at)
    r.trial.tick()
    assert r.gemini.calls[-1]["model"] == SECOND
    assert r.notes.for_alert("a1")[0].model == SECOND
    # Second pool down to its alert reserve: sweeps go to Gemma, alerts never do.
    while r.guard.used(SECOND) < 460:
        r.guard.record(SECOND)
    r.advance(10)
    r.trial.tick()
    assert r.gemini.calls[-1]["model"] == OVER
    for _ in range(40):
        r.guard.record(SECOND)
    assert r.trial.alert("a2", "cam-00", [b"\xff\xd8y"], r.clock.at)
    r.trial.tick()
    assert r.outbox.count(O.ALERT_FRAMES) == 1             # waits for 10:00 Cairo
    assert all(c["model"] != OVER for c in r.gemini.calls
               if c["response_format"]["schema"].get("required") == ["text"])


def test_real_limits_fit_thirty_cameras_every_ten_minutes(rig):
    r = rig(cameras=30, limits={MAIN: CloudLimit(500, 15, 250_000)}, reserve=40)
    status = r.trial.status()
    assert status.every_min == 10 and not status.reduced
