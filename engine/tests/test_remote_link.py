"""GET /remote/link - the site link that pairs an app (spec 020, P10-FR-135)."""

from __future__ import annotations

import dataclasses

import pytest

from vg import config as vgconfig
from vg.api.app import create_app
from vg.remote import channel as ch
from vg.remote import gateway


@pytest.fixture
def app():
    return create_app()


def _with_remote(app, **remote):
    app.state.config = dataclasses.replace(
        vgconfig.load(), remote=vgconfig.RemoteConfig(**remote))


def test_only_an_administrator_may_read_it(app, authed):
    _with_remote(app)
    assert authed(app, role="it").get("/remote/link").status_code == 403
    assert authed(app, role="admin").get("/remote/link").status_code == 200


def test_switched_off_says_so(app, authed):
    _with_remote(app, enabled=False)
    body = authed(app).get("/remote/link").json()
    assert body["configured"] is False and "remote.enabled" in body["reason"]
    assert body["phone"] is None and body["fingerprint"] is None


def test_no_relay_address_says_so(app, authed):
    _with_remote(app, enabled=True)
    body = authed(app).get("/remote/link").json()
    assert body["configured"] is False and "remote.public_url" in body["reason"]


def test_no_key_yet_says_so_and_makes_none(app, authed, tmp_path, monkeypatch):
    key = tmp_path / "site_key.pem"
    monkeypatch.setattr(gateway, "SITE_KEY_PATH", key)
    _with_remote(app, enabled=True, public_url="https://site.shares.zrok.io")
    body = authed(app).get("/remote/link").json()
    assert body["configured"] is False and "not started" in body["reason"]
    assert not key.exists()


def test_the_links_carry_the_relay_and_the_fingerprint(app, authed, tmp_path, monkeypatch):
    key = tmp_path / "site_key.pem"
    fp = ch.SiteKey.load_or_create(key).fingerprint
    monkeypatch.setattr(gateway, "SITE_KEY_PATH", key)
    _with_remote(app, enabled=True, public_url="https://site.shares.zrok.io",
                 app_origin="https://vision-guard.org")
    body = authed(app).get("/remote/link").json()
    assert body["configured"] is True and body["fingerprint"] == fp
    site = "https%3A%2F%2Fsite.shares.zrok.io"
    assert body["phone"] == f"https://vision-guard.org/app/#site={site}&fp={fp}"
    assert body["console"] == f"https://vision-guard.org/console/#site={site}&fp={fp}"
