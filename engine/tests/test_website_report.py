"""The status report to the website (spec 033, contracts/report.md)."""

from __future__ import annotations

import dataclasses
import json
import threading
import time
import urllib.error
from datetime import date
from types import SimpleNamespace

import pytest

from vg import config as vgconfig
from fixture_store import MockStore
from vg.developer import ops
from vg.licence import Snapshot
from vg.remote import channel as ch
from vg.remote import gateway
from vg.remote import report
from website_support import SECRET, FakeDirectory, Sent, make_code

CFG = vgconfig.load()
LINK = report.Link("http://127.0.0.1:9", "s1", SECRET, "ab" * 32)
TODAY = date(2026, 11, 29)


def worker(status: str):
    return SimpleNamespace(status=status)


def store_with(workers: dict | None, snap=None, name="Gate house"):
    registry = None if workers is None else SimpleNamespace(workers=workers, disabled={"off": 1})
    return SimpleNamespace(registry=registry, _site_name=lambda: name, _licence_now=lambda: snap)


PRO = Snapshot("pro", "active", "VG-0000-0001", date(2027, 6, 30), None, None, None, TODAY)
FREE = Snapshot("free", None, "VG-0000-0001", None, None, None, None, TODAY)


@pytest.fixture(autouse=True)
def a_commit(monkeypatch):
    monkeypatch.setattr(ops, "installed_commit", lambda root=None: "a0e4526cafe")


class TestTheBody:
    def test_the_key_set_is_exactly_the_whitelist(self):
        body = report.build_report(store_with({"a": worker("ok")}, PRO), CFG)
        assert tuple(body) == report.REPORT_KEYS
        assert tuple(body["licence"]) == report.LICENCE_KEYS
        assert tuple(body["cameras"]) == report.CAMERA_KEYS

    def test_the_relay_block_has_exactly_its_two_keys(self, tmp_path, monkeypatch):
        site = ch.SiteKey.load_or_create(tmp_path / "site.pem")
        monkeypatch.setattr(gateway, "SITE_KEY_PATH", tmp_path / "site.pem")
        cfg = dataclasses.replace(CFG, remote=dataclasses.replace(
            CFG.remote, enabled=True, public_url="https://name.shares.zrok.io"))
        body = report.build_report(store_with({}, PRO), cfg)
        assert tuple(body["relay"]) == report.RELAY_KEYS
        assert body["relay"] == {"url": "https://name.shares.zrok.io",
                                 "fingerprint": site.fingerprint}

    def test_relay_is_null_when_off_or_never_started(self, tmp_path, monkeypatch):
        assert report.build_report(store_with({}, PRO), CFG)["relay"] is None
        monkeypatch.setattr(gateway, "SITE_KEY_PATH", tmp_path / "missing.pem")
        cfg = dataclasses.replace(CFG, remote=dataclasses.replace(
            CFG.remote, enabled=True, public_url="https://name.shares.zrok.io"))
        assert report.build_report(store_with({}, PRO), cfg)["relay"] is None

    def test_values_come_from_the_store_and_licence(self):
        body = report.build_report(store_with({"a": worker("ok")}, PRO), CFG)
        assert body["v"] == 1 and body["site_name"] == "Gate house"
        assert body["serial"] == "VG-0000-0001"
        assert body["version"] == "0.1.0+a0e4526"
        assert body["licence"] == {"plan": "pro", "state": "active", "valid_until": "2027-06-30"}

    def test_free_sends_no_state_and_no_date(self):
        body = report.build_report(store_with({}, FREE), CFG)
        assert body["licence"] == {"plan": "free", "state": None, "valid_until": None}

    def test_an_unknown_plan_is_null_not_free(self):
        body = report.build_report(store_with({}, None), CFG)
        assert body["licence"] == {"plan": None, "state": None, "valid_until": None}

    def test_the_body_is_json_and_carries_no_camera_names_or_addresses(self):
        text = json.dumps(report.build_report(store_with({"gate": worker("ok")}, PRO), CFG))
        assert "gate" not in text and "rtsp" not in text


class TestCamerasDown:
    def test_counts_switched_on_cameras_not_delivering(self):
        workers = {"a": worker("ok"), "b": worker("down"), "c": worker("auth")}
        body = report.build_report(store_with(workers, PRO), CFG)
        # the one switched-off camera in `disabled` is in neither number
        assert body["cameras"] == {"configured": 3, "down": 2, "reason": None}

    def test_none_down_is_zero_when_it_is_known(self):
        body = report.build_report(store_with({"a": worker("ok")}, PRO), CFG)
        assert body["cameras"] == {"configured": 1, "down": 0, "reason": None}

    def test_no_camera_system_is_null_with_a_reason_never_zero(self):
        body = report.build_report(store_with(None, PRO), CFG)
        assert body["cameras"]["down"] is None
        assert body["cameras"]["reason"] and "not running" in body["cameras"]["reason"]

    def test_the_mock_store_is_unknown_too(self):
        body = report.build_report(MockStore(), CFG)
        assert body["cameras"]["down"] is None and body["cameras"]["reason"]
        assert body["licence"]["plan"] is None


class TestTheLinkCode:
    def test_a_good_code_reads_back(self):
        link = report.parse_code(make_code("cd" * 32, url="https://dir.example.org/"))
        assert (link.url, link.site, link.secret, link.key) == (
            "https://dir.example.org", "s1", SECRET, "cd" * 32)

    def test_the_secret_never_shows_in_repr_or_str(self):
        link = report.parse_code(make_code("cd" * 32))
        assert SECRET not in repr(link) and SECRET not in str(link)

    @pytest.mark.parametrize("code", [
        "", "nonsense", "vgl2.abcd", "vgl1.", "vgl1.!!!", "vgl1." + "A" * 5000,
    ])
    def test_things_that_are_not_codes(self, code):
        with pytest.raises(report.BadCode, match="not a link code"):
            report.parse_code(code)

    @pytest.mark.parametrize("changes", [
        {"v": 2}, {"url": "http://dir.example.org"}, {"url": "ftp://x"}, {"url": ""},
        {"url": "https://u:p@dir.example.org"}, {"url": "https://dir.example.org/?a=1"},
        {"site": ""}, {"site": 5}, {"secret": ""}, {"key": "zz" * 32}, {"key": "ab" * 31},
    ])
    def test_a_damaged_or_unsafe_field_is_refused(self, changes):
        with pytest.raises(report.BadCode):
            report.parse_code(make_code("ab" * 32, **changes))

    def test_missing_key_is_refused(self):
        import base64
        raw = base64.urlsafe_b64encode(json.dumps(
            {"v": 1, "url": "https://x.org", "site": "s", "secret": "z"}).encode()).decode()
        with pytest.raises(report.BadCode):
            report.parse_code("vgl1." + raw)


class TestTheConfig:
    def test_default_is_a_minute(self):
        assert vgconfig.WebsiteConfig().report_every_s == 60.0
        assert CFG.website.report_every_s == 60.0

    @pytest.mark.parametrize("value", [1, 60, 3600, 0.5 + 0.5])
    def test_in_range(self, value):
        assert vgconfig.WebsiteConfig.parse({"report_every_s": value}, "website")

    @pytest.mark.parametrize("value", [0, -5, 3601, 0.5, "soon", None])
    def test_out_of_range_is_refused_naming_the_key(self, value):
        with pytest.raises(vgconfig.ConfigError, match="website"):
            vgconfig.WebsiteConfig.parse({"report_every_s": value}, "website")

    def test_unknown_keys_are_refused(self):
        with pytest.raises(vgconfig.ConfigError, match="unknown"):
            vgconfig.WebsiteConfig.parse({"url": "x"}, "website")


class TestTheReporterState:
    def reporter(self, sender, clock=None):
        return report.Reporter(LINK, lambda: {"v": 1}, 60.0, sender, clock or (lambda: 1000.0))

    def test_accepted_is_connected_and_remembers_when(self):
        r = self.reporter(Sent())
        state = r.report_once()
        assert state.state == "connected" and state.reason is None
        assert state.last_ok_at is not None and state.directory == LINK.url

    def test_before_the_first_answer_it_does_not_claim_to_be_connected(self):
        assert self.reporter(Sent()).state().state == "cannot_reach"

    @pytest.mark.parametrize("answer, state, words", [
        (401, "rejected", "no longer accepts"),
        (400, "cannot_reach", "did not accept"),
        (503, "cannot_reach", "503"),
        (urllib.error.URLError("refused"), "cannot_reach", "refused"),
        (TimeoutError("timed out"), "cannot_reach", "timed out"),
        (ValueError("boom"), "cannot_reach", "ValueError"),
    ])
    def test_every_failure_is_a_state_with_its_reason(self, answer, state, words):
        result = self.reporter(Sent(answers=[answer])).report_once()
        assert result.state == state and words in result.reason

    def test_a_report_that_cannot_be_built_is_a_state_too(self):
        def broken():
            raise RuntimeError("x")
        r = report.Reporter(LINK, broken, 60.0, Sent())
        assert r.report_once().state == "cannot_reach"

    def test_since_is_when_this_state_began_and_last_ok_survives_a_failure(self):
        now = [1000.0]
        sent = Sent(answers=[204, 503, 503])
        r = self.reporter(sent, clock=lambda: now[0])
        r.report_once()
        ok_at = r.state().last_ok_at
        now[0] += 60
        r.report_once()
        first_fail = r.state().since
        now[0] += 60
        r.report_once()
        assert r.state().since == first_fail
        assert r.state().last_ok_at == ok_at and first_fail > ok_at


class TestAgainstARealServer:
    @pytest.fixture
    def directory(self):
        server = FakeDirectory()
        yield server
        server.close()

    def test_sends_the_bearer_secret_and_exactly_the_body(self, directory):
        link = report.Link(directory.url, "s1", SECRET, "ab" * 32)
        body = report.build_report(store_with({"a": worker("ok")}, PRO), CFG)
        state = report.Reporter(link, lambda: body, 60.0).report_once()
        assert state.state == "connected"
        path, headers, raw = directory.requests[0]
        assert path == "/report"
        assert headers["Authorization"] == f"Bearer {SECRET}"
        assert headers["Content-Type"] == "application/json"
        assert json.loads(raw) == body and tuple(json.loads(raw)) == report.REPORT_KEYS

    def test_a_401_is_rejected_and_the_thread_backs_off(self, directory, monkeypatch):
        directory.status = 401
        monkeypatch.setattr(report, "REJECTED_EVERY_S", 0.4)
        link = report.Link(directory.url, "s1", SECRET, "ab" * 32)
        r = report.Reporter(link, lambda: {"v": 1}, 0.02)
        r.start()
        time.sleep(0.35)
        r.stop()
        assert r.state().state == "rejected"
        assert 1 <= len(directory.requests) <= 2        # not ~17 at the normal pace

    def test_a_normal_pace_keeps_reporting(self, directory):
        link = report.Link(directory.url, "s1", SECRET, "ab" * 32)
        r = report.Reporter(link, lambda: {"v": 1}, 0.02)
        r.start()
        time.sleep(0.3)
        r.stop()
        assert len(directory.requests) >= 3

    def test_a_closed_server_is_cannot_reach_and_the_thread_survives(self):
        server = FakeDirectory()
        url = server.url
        server.close()
        r = report.Reporter(report.Link(url, "s1", SECRET, "ab" * 32), lambda: {"v": 1}, 0.02)
        r.start()
        time.sleep(0.2)
        assert r.state().state == "cannot_reach"
        assert r._thread.is_alive()
        r.stop()

    def test_a_refusing_server_5xx_is_cannot_reach(self, directory):
        directory.status = 500
        link = report.Link(directory.url, "s1", SECRET, "ab" * 32)
        state = report.Reporter(link, lambda: {"v": 1}, 60.0).report_once()
        assert state.state == "cannot_reach" and "500" in state.reason

    def test_a_redirect_is_not_followed_so_the_secret_goes_nowhere_else(self):
        elsewhere = FakeDirectory()
        mover = FakeDirectory(status=302, location=elsewhere.url + "/report")
        try:
            link = report.Link(mover.url, "s1", SECRET, "ab" * 32)
            state = report.Reporter(link, lambda: {"v": 1}, 60.0).report_once()
            assert state.state == "cannot_reach" and "302" in state.reason
            assert elsewhere.requests == []
        finally:
            mover.close()
            elsewhere.close()

    def test_the_thread_is_a_daemon_and_never_blocks_the_process(self, directory):
        link = report.Link(directory.url, "s1", SECRET, "ab" * 32)
        r = report.Reporter(link, lambda: {"v": 1}, 60.0)
        r.start()
        assert r._thread.daemon
        r.stop()
        assert not any(t.name == "website-report" and not t.daemon for t in threading.enumerate())
