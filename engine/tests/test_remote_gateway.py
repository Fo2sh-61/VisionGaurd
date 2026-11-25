"""The relay listener (spec 020; contracts/relay.md).

The listener is built around a real `create_app()` (no lifespan), and calls
are sealed with a fresh app key against a throwaway site key, exactly as
`relay.ts` would seal them.
"""

from __future__ import annotations

import json
import logging
import os
import time

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Request
from fastapi.testclient import TestClient

from vg import config as vgconfig
from vg.api.app import create_app
from vg.remote import channel as ch
from vg.remote import gateway

ORIGIN = "https://apps.example"
REMOTE = vgconfig.RemoteConfig(enabled=True, app_origin=ORIGIN)


@pytest.fixture
def site(tmp_path):
    return ch.SiteKey.load_or_create(tmp_path / "site_key.pem")


@pytest.fixture
def api(user_store):
    app = create_app()
    app.state.users = user_store
    return app


@pytest.fixture
def relay(api, site):
    sent: list[int] = []
    client = TestClient(gateway.create_app(api, ch.Channel(site), REMOTE, sent.append))
    client.sent = sent
    return client


class App:
    """One app start: a fresh key pair, sealing as relay.ts does."""

    def __init__(self, site: ch.SiteKey) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.site = site

    def seal(self, method: str, path: str, headers: dict | None = None,
             body: bytes = b"") -> bytes:
        head = {"t": int(time.time() * 1000), "m": method, "p": path, "h": headers or {}}
        return ch.seal_request(self.key, self.site.public_point, head, body, os.urandom(12))

    def call(self, client: TestClient, method: str, path: str,
             headers: dict | None = None, body: bytes = b""):
        r = client.post("/call", content=self.seal(method, path, headers, body))
        assert r.status_code == 200, r.text
        head, inner = ch.open_response(self.key, self.site.public_point, r.content)
        return head, inner


def test_hello_names_the_key_and_nothing_else(relay, site):
    r = relay.get("/hello")
    assert r.status_code == 200
    assert r.json() == site.hello()
    assert set(r.json()) == {"v", "key", "fp"}


def test_a_sealed_call_reaches_the_engine_and_comes_back_sealed(relay, site, sign_in, api):
    app = App(site)
    head, body = app.call(relay, "GET", "/auth/me")
    assert head["s"] == 401                       # no session: the engine's own answer
    token = sign_in(api, "admin")
    head, body = app.call(relay, "GET", "/auth/me", {"authorization": f"Bearer {token}"})
    assert head["s"] == 200 and json.loads(body)["role"] == "admin"
    assert head["h"]["content-type"].startswith("application/json")


def test_the_relay_only_ever_carries_sealed_bytes(relay, site, sign_in, api):
    token = sign_in(api, "admin")
    app = App(site)
    r = relay.post("/call", content=app.seal("GET", "/auth/me",
                                             {"authorization": f"Bearer {token}"}))
    assert b"admin" not in r.content and token.encode() not in r.content
    assert relay.sent and relay.sent[-1] == len(r.content)


@pytest.mark.parametrize("path", ["/system/health", "/auth/login", "/docs", "/healthz"])
def test_nothing_of_the_engine_is_reachable_unsealed(relay, path):
    assert relay.get(path).status_code in (404, 405)
    assert relay.post(path, json={}).status_code in (404, 405)


def test_an_envelope_that_does_not_open_is_a_bare_400(relay, site):
    envelope = bytearray(App(site).seal("GET", "/auth/me"))
    envelope[-1] ^= 1
    r = relay.post("/call", content=bytes(envelope))
    assert r.status_code == 400 and r.content == b""


def test_a_replayed_call_is_refused(relay, site):
    envelope = App(site).seal("GET", "/auth/me")
    assert relay.post("/call", content=envelope).status_code == 200
    assert relay.post("/call", content=envelope).status_code == 400


def test_only_the_three_headers_are_passed_on(relay, site, sign_in, api):
    seen = {}

    @api.get("/_test_headers")
    async def _headers(request: Request):  # pragma: no cover - reached through the relay
        seen.update(request.headers)
        return {}

    token = sign_in(api, "admin")
    App(site).call(relay, "GET", "/_test_headers", {
        "authorization": f"Bearer {token}", "cookie": "vg_session=x",
        "x-forwarded-for": "192.168.1.5", "accept-language": "ar"})
    assert "cookie" not in seen and "x-forwarded-for" not in seen
    assert seen.get("accept-language") == "ar"


def test_the_inner_request_is_marked_remote(relay, site, sign_in, api):
    marks = []

    @api.get("/_test_mark")
    async def _mark(request: Request):  # pragma: no cover - reached through the relay
        marks.append(getattr(request.state, "vg_remote", False))
        return {}

    token = sign_in(api, "admin")
    App(site).call(relay, "GET", "/_test_mark", {"authorization": f"Bearer {token}"})
    TestClient(api, headers={"Authorization": f"Bearer {token}"}).get("/_test_mark")
    assert marks == [True, False]


def test_dev_sign_in_never_applies_through_the_relay(relay, site, api, monkeypatch):
    """The password-free developer sign-in must stay a LAN-only shortcut."""
    from vg.auth import dev_signin
    monkeypatch.setattr(api.state, "dev_signin", "admin", raising=False)
    monkeypatch.setattr(dev_signin, "user_for", lambda request: object())
    head, _ = App(site).call(relay, "GET", "/auth/me")
    assert head["s"] == 401


def test_a_live_view_is_not_answered_by_call(relay, site):
    head, body = App(site).call(relay, "GET", "/cameras/cam-1/stream")
    assert head["s"] == 404 and b"/stream" in body


def test_cors_answers_only_the_apps_origin(relay):
    ok = relay.options("/call", headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,skip_zrok_interstitial"})
    assert ok.headers.get("access-control-allow-origin") == ORIGIN
    other = relay.options("/call", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert other.headers.get("access-control-allow-origin") is None


def test_a_sign_in_through_the_relay_returns_the_token_only_sealed(relay, site, user_store, api, caplog):
    user_store.create_user(email="op@test.local", name="Op", role="it",
                           password="a-long-enough-test-password")
    app = App(site)
    body = json.dumps({"email": "op@test.local",
                       "password": "a-long-enough-test-password"}).encode()
    with caplog.at_level(logging.DEBUG):
        r = relay.post("/call", content=app.seal(
            "POST", "/auth/login", {"content-type": "application/json"}, body))
    head, inner = ch.open_response(app.key, site.public_point, r.content)
    token = json.loads(inner)["token"]
    assert head["s"] == 200 and token
    assert token.encode() not in r.content
    assert b"a-long-enough-test-password" not in r.content
    assert "a-long-enough-test-password" not in caplog.text and token not in caplog.text
