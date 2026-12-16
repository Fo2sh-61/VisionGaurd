"""The relay row on System Health (spec 020, P10-FR-122)."""

from __future__ import annotations

import dataclasses
import urllib.error

import pytest

from vg import config as vgconfig
from vg.api import app as app_module
from vg.api.app import create_app
from fixture_store import MockStore
from vg.remote import channel as ch
from vg.remote import gateway
from vg.remote.probe import CHECK_EVERY_S, RelayProbe

URL = "https://site.shares.zrok.io"


def probe(fetch, clock=None):
    return RelayProbe(fetch=fetch, clock=clock or (lambda: 1000.0), background=False)


class TestTheProbe:
    def test_off_and_unaddressed_say_not_set_up(self):
        p = probe(lambda url: {})
        assert p.status(False, URL, lambda: "fp").state == "not_set_up"
        assert p.status(True, "", lambda: "fp").state == "not_set_up"

    def test_our_own_fingerprint_answering_is_connected(self):
        asked = []
        state = probe(lambda url: asked.append(url) or {"fp": "ours"}).status(
            True, URL, lambda: "ours")
        assert state.state == "connected" and state.reason is None and state.checked_at
        assert asked == [URL + "/hello"]

    def test_someone_else_answering_is_not_connected_and_says_so(self):
        state = probe(lambda url: {"fp": "theirs"}).status(True, URL, lambda: "ours")
        assert state.state == "not_connected" and "not this site" in state.reason

    @pytest.mark.parametrize("error, words", [
        (urllib.error.URLError("timed out"), "cannot be reached"),
        (urllib.error.HTTPError(URL, 502, "Bad Gateway", {}, None), "502"),
        (ValueError("not json"), "check failed"),
    ])
    def test_a_failure_is_a_state_with_its_reason_never_an_exception(self, error, words):
        def fetch(url):
            raise error
        state = probe(fetch).status(True, URL, lambda: "ours")
        assert state.state == "not_connected" and words in state.reason

    def test_no_key_yet_means_the_listener_never_ran(self):
        state = probe(lambda url: {"fp": "x"}).status(True, URL, lambda: None)
        assert state.state == "not_connected" and "not started" in state.reason

    def test_checked_at_most_once_a_minute(self):
        now = [1000.0]
        calls = []
        p = probe(lambda url: calls.append(1) or {"fp": "ours"}, clock=lambda: now[0])
        p.status(True, URL, lambda: "ours")
        now[0] += CHECK_EVERY_S - 1
        p.status(True, URL, lambda: "ours")
        assert len(calls) == 1
        now[0] += 2
        p.status(True, URL, lambda: "ours")
        assert len(calls) == 2


class TestTheHealthRow:
    @pytest.fixture
    def app(self, tmp_path, monkeypatch):
        app_module.set_store(MockStore())
        application = create_app()
        monkeypatch.setattr(gateway, "SITE_KEY_PATH", tmp_path / "site_key.pem")
        monkeypatch.setattr(gateway, "TRAFFIC_PATH", tmp_path / "traffic.json")
        monkeypatch.setattr(gateway, "LIVE_BUDGET", None)
        return application

    def _remote(self, app, **remote):
        app.state.config = dataclasses.replace(
            vgconfig.load(), remote=vgconfig.RemoteConfig(**remote))

    def test_switched_off_is_not_set_up(self, app, authed):
        self._remote(app, enabled=False)
        row = authed(app).get("/system/health").json()["remote"]
        assert row["state"] == "not_set_up" and row["bytesToday"] == 0

    def test_connected_with_the_traffic_against_the_budget(self, app, authed, tmp_path):
        fp = ch.SiteKey.load_or_create(tmp_path / "site_key.pem").fingerprint
        self._remote(app, enabled=True, public_url=URL, daily_budget_mb=3500)
        app.state.relay_probe = probe(lambda url: {"fp": fp})
        from vg.remote.budget import TrafficBudget
        live = TrafficBudget(tmp_path / "traffic.json", 3_500_000_000)
        live.add(1_200_000)
        gateway.LIVE_BUDGET = live
        row = authed(app).get("/system/health").json()["remote"]
        assert row["state"] == "connected" and row["checkedAt"]["utc"]
        assert (row["bytesToday"], row["budgetBytes"]) == (1_200_000, 3_500_000_000)

    def test_a_broken_check_is_still_a_200(self, app, authed):
        self._remote(app, enabled=True, public_url=URL)

        class Broken:
            def status(self, *a):
                raise RuntimeError("boom")
        app.state.relay_probe = Broken()
        r = authed(app).get("/system/health")
        assert r.status_code == 200
        assert r.json()["remote"]["state"] == "not_connected"
