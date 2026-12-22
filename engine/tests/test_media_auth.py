"""Every picture, stream and clip needs a session (spec 020 P10-FR-119, T026).

`test_authorisation.py` walks the fixed GET paths. Every media route takes a
parameter (a camera, a clip id), so it was skipped there. This walks those too,
from the site network and through the relay, because remote access makes "only
people on the LAN can reach it" no longer true of any route.

It should pass on the day it was written; it guards the future. A new media
route is found by its shape, so it is checked the day it is added.
"""

from __future__ import annotations

import os
import re
import time

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from vg import config as vgconfig
from vg.api import app as app_module
from vg.api.app import create_app
from fixture_store import MockStore
from vg.auth import deps as auth_deps
from vg.remote import channel as ch
from vg.remote import gateway

LAN = ("192.168.1.20", 50000)
MEDIA = re.compile(r"/(snapshot|stream|clip|crop)$|/chunks/")
ORIGIN = "https://apps.example"


@pytest.fixture
def app(user_store):
    app_module.set_store(MockStore())
    application = create_app()
    application.state.users = user_store
    return application


class Relay:
    """Sealed GETs through the relay listener, as the apps send them."""

    def __init__(self, app, tmp_path) -> None:
        self.site = ch.SiteKey.load_or_create(tmp_path / "site_key.pem")
        config = vgconfig.RemoteConfig(enabled=True, app_origin=ORIGIN)
        self.client = TestClient(gateway.create_app(
            app, ch.Channel(self.site), config, lambda n: None))
        self.key = ec.generate_private_key(ec.SECP256R1())

    def get(self, path: str, headers: dict | None = None) -> int:
        head = {"t": int(time.time() * 1000), "m": "GET", "p": path, "h": headers or {}}
        sealed = ch.seal_request(self.key, self.site.public_point, head, b"", os.urandom(12))
        r = self.client.post("/call", content=sealed)
        assert r.status_code == 200, r.text
        answer, _ = ch.open_response(self.key, self.site.public_point, r.content)
        return answer["s"]


def get_routes(app):
    out = []
    for route in app.routes:
        methods = getattr(route, "methods", set()) or set()
        if "GET" in methods:
            out.append(route.path)
    return sorted(set(out))


def filled(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.fixture(params=["lan", "relay"])
def anon(request, app, tmp_path):
    """A caller with no session: `.get(path) -> status`, from either side.

    Through the relay, `/call` does not carry a live stream at all (it has its
    own sealed `/stream` route): that 404 is a refusal too, never a picture.
    """
    if request.param == "lan":
        client = TestClient(app, client=LAN)
        return lambda path: client.get(path).status_code
    relay = Relay(app, tmp_path)

    def get(path: str) -> int:
        status = relay.get(path)
        return 401 if status == 404 and path.endswith("/stream") else status
    return get


def test_the_media_routes_are_found():
    """Guard the guard: an empty list must not read as success."""
    media = [p for p in get_routes(create_app()) if MEDIA.search(p)]
    assert {"/cameras/{camera_id}/snapshot", "/cameras/{camera_id}/stream",
            "/weapons/{detection_id}/clip",
            "/breaches/{breach_id}/clip", "/path/legs/{job_id}/chunks/{index}",
            "/vehicles/passes/{pass_id}/snapshot",
            "/vehicles/cameras/{camera_id}/crop"} <= set(media), media


def test_every_media_route_refuses_a_caller_with_no_session(app, anon):
    answered = [f"{p} -> {code}" for p in get_routes(app) if MEDIA.search(p)
                if (code := anon(filled(p))) != 401]
    assert not answered, answered


def test_every_route_with_a_parameter_refuses_one_too(app, anon):
    """Wider than media: nothing parameterised answers a stranger."""
    answered = [f"{p} -> {code}" for p in get_routes(app) if "{" in p
                if (code := anon(filled(p))) != 401]
    assert not answered, answered


def test_the_tiles_route_refuses_a_caller_with_no_session(app, anon):
    assert anon("/cameras/tiles?ids=cam-1") == 401


def test_a_media_request_with_a_session_cookie_gets_past_the_door(app, sign_in):
    token = sign_in(app, "it")
    app.state.registry = None           # what the lifespan sets with no cameras
    client = TestClient(app, client=LAN, cookies={auth_deps.COOKIE_NAME: token})
    # No camera capture in a test app: 404 from the handler, not 401 at the door.
    assert client.get("/cameras/cam-1/snapshot").status_code == 404


def test_the_public_paths_are_exactly_these_seven():
    # /auth/website (spec 033) takes only a ticket signed by the website, never a password.
    # /setup and /setup/first-admin (spec 038 empty start): the second refuses
    # once any account exists and never works through the relay.
    # /auth/forgot and /auth/reset (spec 043): a code by email is the credential.
    assert auth_deps.PUBLIC_PATHS == frozenset({
        "/healthz", "/auth/login", "/auth/website", "/auth/website/start", "/setup", "/setup/first-admin",
        "/auth/forgot", "/auth/reset", "/auth/reset/check"})
    assert auth_deps.PUBLIC_PREFIXES == ()
