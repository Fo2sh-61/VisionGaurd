"""The daily and weekly report notice (spec 038 slice 5, task S5-T005).

An alert kind `report`: "the report for <date> is ready", with a link and
nothing else - no number, no name, no picture. It fires when the one shared
gate `events.report_ready` turns true (the report endpoint's `final` is the
same call), stays open until midnight site time, goes once, and a notice the
engine missed is a logged skip, never a message into the next day. Off by
default: nothing goes out until a Manager ticks email or push.
"""

from __future__ import annotations

import dataclasses
import inspect
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from vg import config as vgconfig
from vg.alerts import catalogue, events, providers
from vg.alerts.service import AlertService
from vg.alerts.store import DEFAULT_RULES, AlertStore
from vg.clock import FixedClock
from vg.config import AlertsConfig

CAIRO = FixedClock(offset_minutes=180)
HOURS = vgconfig.load().hours               # Saturday to Thursday
SAT, SUN, WED, THU, FRI = 5, 6, 9, 10, 11   # December 2026, weekday: 5 Dec is a Saturday
NAMES = ["Layla Hassan", "Omar Saleh", "Dina Fahmy", "Mona Teacher"]


def local(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc) - timedelta(minutes=180)


class Clockwork:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now


class Courier:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def send(self, message, destination):
        self.sent.append((destination, message.body))
        return providers.SendResult.accepted(f"id{len(self.sent)}")


@pytest.fixture
def alerts(tmp_path):
    store = AlertStore(tmp_path / "alerts.db")
    store.update_rule("report", email=True)
    store.add_recipient("email", "head@school.example", "Head")
    yield store
    store.close_db()


def had_history(store):
    """One earlier row, so the store reads as a box that has run before."""
    store.add_rows("camera:cam1:down:x", "camera",
                   [dict(outcome="skipped", channel="email", reason="no_recipients")],
                   at=local(1, 9))


def sender(alerts, clock, *, times=("16:30", "08:00"), hours=HOURS):
    courier = Courier()
    service = AlertService(AlertsConfig(), alerts, None, CAIRO,
                           hours=lambda: hours,
                           senders=lambda channel: courier, now=clock)
    service.bind(report_times=lambda: times() if callable(times) else times)
    service.start(run_thread=False)
    return service, courier


def drain(service, passes=6):
    for _ in range(passes):
        service.step()


def rows(alerts, key):
    return [r for r in alerts.recent(100) if r.event_key == key]


class TestTheKind:
    def test_report_is_a_kind_with_no_facts(self):
        assert "report" in events.KINDS
        for event in (events.daily_report_ready("2026-12-09", local(WED, 16, 30)),
                      events.weekly_report_ready("2026-12-05", local(SAT + 7, 8))):
            assert dict(event.facts) == {} and event.groups is None
            assert event.camera_id is None

    def test_event_keys_and_templates(self):
        daily = events.daily_report_ready("2026-12-09", local(WED, 17))
        weekly = events.weekly_report_ready("2026-12-05", local(12, 8))
        assert (daily.event_key, daily.template) == ("report:daily:2026-12-09", "report.daily")
        assert (weekly.event_key, weekly.template) == ("report:weekly:2026-12-05", "report.weekly")

    def test_a_fact_cannot_be_smuggled_in(self):
        with pytest.raises(ValueError, match="not allowed"):
            events.AlertEvent(kind="report", template="report.daily", event_key="k",
                              at=local(WED, 17), facts={"child": "Layla Hassan"})

    def test_the_default_rule_is_off_and_in_app_is_not_offered(self):
        assert [r for r in DEFAULT_RULES if r[0] == "report"] == [
            ("report", None, 0, 0, None, None, None)]

    def test_an_existing_database_gets_the_rule(self, tmp_path):
        path = tmp_path / "old.db"
        AlertStore(path).close_db()
        conn = sqlite3.connect(path)
        conn.execute("DELETE FROM alert_rule WHERE kind = 'report'")
        conn.commit()
        conn.close()
        reopened = AlertStore(path)
        try:
            rule = reopened.rules()["report"]
            assert rule.in_app is None and rule.email is False and rule.push is False
        finally:
            reopened.close_db()


class TestTheMessage:
    def build(self, event, language="en", url="https://vg.example/"):
        return catalogue.build(event, language, clock=CAIRO, console_url=url,
                               send_draft_arabic=True)

    def test_daily_says_the_date_and_links_to_the_reader(self):
        body = self.build(events.daily_report_ready("2026-12-09", local(WED, 17))).body
        assert "The daily report for 2026-12-09 is ready." in body
        assert body.endswith("https://vg.example/report/daily?date=2026-12-09")

    def test_weekly_names_the_week_start_not_the_day_it_went_out(self):
        body = self.build(events.weekly_report_ready("2026-12-05", local(12, 8, 1))).body
        assert "starting 2026-12-05" in body and "2026-12-12" not in body
        assert body.endswith("/report/weekly?from=2026-12-05")

    def test_a_notice_after_midnight_still_names_the_report_day(self):
        body = self.build(events.daily_report_ready("2026-12-09", local(10, 0, 5))).body
        assert "2026-12-09" in body and "2026-12-10" not in body

    @pytest.mark.parametrize("template,key", [
        ("daily", "2026-12-09"), ("weekly", "2026-12-05")])
    def test_arabic_and_the_push_carry_no_name_and_no_number(self, template, key):
        make = events.daily_report_ready if template == "daily" else events.weekly_report_ready
        event = make(key, local(WED, 17))
        texts = []
        for language in ("en", "ar"):
            texts.append(self.build(event, language).body)
            push = catalogue.build_push(event, language, clock=CAIRO, send_draft_arabic=True)
            texts += [push.subject, push.body]
            assert push.path == "/insights"
        assert key in texts[0]
        for text in texts:
            for name in NAMES:
                assert name not in text
        # Nothing numeric but the date and the time of the push.
        arabic = self.build(event, "ar").body
        assert key in arabic and "%" not in arabic

    def test_without_a_console_address_there_is_no_link(self):
        body = self.build(events.daily_report_ready("2026-12-09", local(WED, 17)), url="").body
        assert "http" not in body

    def test_every_report_template_has_a_push_title_in_both_languages(self):
        for template in ("report.daily", "report.weekly"):
            assert set(catalogue.PUSH_TITLES[template]) == {"en", "ar"}
            assert set(catalogue.TEMPLATES[template]) == {"en", "ar"}


class TestTheGate:
    def test_before_the_time_nothing(self, alerts):
        service, courier = sender(alerts, Clockwork(local(WED, 16, 29)))
        drain(service)
        assert alerts.recent(10) == [] and courier.sent == []

    def test_at_the_time_one_daily_notice_goes_once(self, alerts):
        clock = Clockwork(local(WED, 16, 30))
        service, courier = sender(alerts, clock)
        drain(service)
        clock.now = local(WED, 16, 45)
        drain(service)
        assert [r.outcome for r in rows(alerts, "report:daily:2026-12-09")] == ["sent"]
        assert len(courier.sent) == 1
        assert "daily report for 2026-12-09" in courier.sent[0][1]

    def test_late_but_before_midnight_still_goes(self, alerts):
        clock = Clockwork(local(WED, 16, 30))
        service, courier = sender(alerts, clock)
        clock.now = local(WED, 23, 50)
        drain(service)
        assert len(courier.sent) == 1

    def test_a_restart_sends_nothing_again(self, alerts):
        clock = Clockwork(local(WED, 17))
        drain(sender(alerts, clock)[0])
        clock.now = local(WED, 18)
        again, courier = sender(alerts, clock)
        drain(again)
        assert courier.sent == [] and len(rows(alerts, "report:daily:2026-12-09")) == 1

    def test_a_rest_day_sends_nothing(self, alerts):
        service, courier = sender(alerts, Clockwork(local(FRI, 17)))
        drain(service)
        assert alerts.recent(10) == [] and courier.sent == []

    def test_a_missed_day_is_a_logged_skip_not_a_late_message(self, alerts):
        had_history(alerts)
        clock = Clockwork(local(WED, 20))
        service, courier = sender(alerts, clock)          # the engine was down at 16:30
        clock.now = local(THU, 0, 5)                      # midnight passed with nothing sent
        drain(service)
        assert courier.sent == []
        assert [(r.outcome, r.reason) for r in rows(alerts, "report:daily:2026-12-09")] == [
            ("skipped", "reportMissed")]

    def test_a_box_that_never_ran_before_logs_no_missed_report(self, alerts):
        service, courier = sender(alerts, Clockwork(local(WED, 20)))
        drain(service)
        assert not rows(alerts, "report:daily:2026-12-08")

    def test_a_sender_that_ran_through_the_time_says_nothing_afterwards(self, tmp_path):
        store = AlertStore(tmp_path / "quiet.db")        # nothing switched on
        try:
            had_history(store)
            clock = Clockwork(local(WED, 10))
            service, courier = sender(store, clock)
            clock.now = local(WED, 17)
            drain(service)
            clock.now = local(THU, 0, 5)
            drain(service)
            assert [r for r in store.recent(10) if r.kind == "report"] == [] and courier.sent == []
        finally:
            store.close_db()

    def test_off_by_default_logs_nothing_to_send(self, tmp_path):
        store = AlertStore(tmp_path / "fresh.db")
        try:
            assert store.rules()["report"].email is False
            service, courier = sender(store, Clockwork(local(WED, 17)))
            drain(service)
            assert courier.sent == []
        finally:
            store.close_db()

    def test_a_save_in_settings_moves_the_time_at_the_next_tick(self, alerts):
        times = ["17:00", "08:00"]
        clock = Clockwork(local(WED, 16, 45))
        service, courier = sender(alerts, clock, times=lambda: tuple(times))
        drain(service)
        assert courier.sent == []
        times[0] = "16:30"
        drain(service)
        assert len(courier.sent) == 1

    def test_no_recipient_is_a_logged_skip_with_its_reason(self, tmp_path):
        store = AlertStore(tmp_path / "norecip.db")
        store.update_rule("report", email=True)
        try:
            service, courier = sender(store, Clockwork(local(WED, 17)))
            drain(service)
            got = rows(store, "report:daily:2026-12-09")
            assert got and all(r.outcome == "skipped" for r in got)
        finally:
            store.close_db()


class TestTheWeeklyNotice:
    def test_goes_on_the_first_working_day_after_the_week_at_its_time(self, alerts):
        # Saturday 12 Dec starts the next week; the week of 5 Dec is the one reported.
        clock = Clockwork(local(12, 7, 59))
        service, courier = sender(alerts, clock)
        drain(service)
        assert not rows(alerts, "report:weekly:2026-12-05")
        clock.now = local(12, 8, 0)
        drain(service)
        assert [r.outcome for r in rows(alerts, "report:weekly:2026-12-05")] == ["sent"]
        assert any("weekly report for the week starting 2026-12-05" in b
                   for _, b in courier.sent)

    def test_not_again_on_the_next_day(self, alerts):
        clock = Clockwork(local(12, 9))
        service, courier = sender(alerts, clock)
        drain(service)
        before = len(courier.sent)
        clock.now = local(13, 9)
        drain(service)
        assert not any("weekly" in b for _, b in courier.sent[before:])
        assert len(rows(alerts, "report:weekly:2026-12-05")) == 1

    def test_a_week_mid_week_sends_no_weekly(self, alerts):
        service, courier = sender(alerts, Clockwork(local(WED, 17)))
        drain(service)
        assert not any("weekly" in b for _, b in courier.sent)

    def test_a_missed_weekly_is_a_logged_skip(self, alerts):
        had_history(alerts)
        clock = Clockwork(local(12, 20))                 # engine up only after 08:00
        service, courier = sender(alerts, clock)
        clock.now = local(13, 0, 5)
        drain(service)
        assert [(r.outcome, r.reason) for r in rows(alerts, "report:weekly:2026-12-05")] == [
            ("skipped", "reportMissed")]
        assert not any("weekly" in b for _, b in courier.sent)

    def test_working_days_from_settings_decide_the_ready_day(self, alerts):
        sun_thu = dataclasses.replace(HOURS, working_days=frozenset({6, 0, 1, 2, 3}))
        # Week starts Sunday: the week of Sun 6 Dec is ready Sunday 13 Dec 08:00.
        clock = Clockwork(local(13, 8))
        service, courier = sender(alerts, clock, hours=sun_thu)
        drain(service)
        assert len(rows(alerts, "report:weekly:2026-12-06")) == 1


class TestOneGateForBoth:
    def test_the_sender_and_the_endpoint_both_call_report_ready(self):
        from vg.api import insights

        assert "events.report_ready(" in inspect.getsource(AlertService._tick_reports)
        assert "alert_events.report_ready(" in inspect.getsource(insights)

    def test_the_gate_values(self):
        work = frozenset({5, 6, 0, 1, 2, 3})
        wed = datetime(2026, 12, 9, 16, 30)
        assert events.report_ready("daily", wed.date(), wed, "16:30", "08:00", work)
        assert not events.report_ready("daily", wed.date(), wed - timedelta(minutes=1),
                                       "16:30", "08:00", work)
        assert events.report_ready("daily", wed.date() - timedelta(days=3), wed - timedelta(days=1),
                                   "16:30", "08:00", work)
        sat = datetime(2026, 12, 12, 8, 0)
        assert events.report_ready("weekly", datetime(2026, 12, 5).date(), sat,
                                   "16:30", "08:00", work)
        assert not events.report_ready("weekly", datetime(2026, 12, 5).date(),
                                       sat - timedelta(minutes=1), "16:30", "08:00", work)
