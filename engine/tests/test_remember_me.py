"""The "Remember me" tick at sign-in.

Ticked, the session lasts REMEMBER_HOURS (7 days); not ticked, or sent by an
older client that does not know the field, it lasts SESSION_HOURS (12 hours),
as before. The cookie lives exactly as long as the session.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

from vg import config as vgconfig  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from fixture_store import MockStore  # noqa: E402
from vg.auth.store import REMEMBER_HOURS, SESSION_HOURS  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402

PASSWORD = "a-long-enough-test-password"


@pytest.fixture
def client(user_store):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]), users=user_store)
    app_module.set_store(store)
    application = app_module.create_app()
    application.state.users = user_store
    user_store.create_user(email="guard@x.com", name="Guard", role="it", password=PASSWORD)
    yield TestClient(application)
    app_module.set_store(MockStore())


def _hours_left(response) -> float:
    expires = datetime.fromisoformat(response.json()["expiresAt"]["utc"])
    return (expires - datetime.now(timezone.utc)) / timedelta(hours=1)


def _cookie_hours(response) -> float:
    header = response.headers["set-cookie"]
    max_age = int(header.split("Max-Age=")[1].split(";")[0])
    return max_age / 3600


def test_remember_me_lasts_seven_days(client):
    r = client.post("/auth/login", json={"email": "guard@x.com", "password": PASSWORD,
                                         "remember": True})
    assert r.status_code == 200
    assert REMEMBER_HOURS == 7 * 24
    assert REMEMBER_HOURS - 0.1 < _hours_left(r) <= REMEMBER_HOURS
    assert REMEMBER_HOURS - 0.1 < _cookie_hours(r) <= REMEMBER_HOURS
    # and the long session really works
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"})
    assert me.status_code == 200


@pytest.mark.parametrize("body", [{"remember": False}, {}])
def test_without_it_twelve_hours_as_before(client, body):
    r = client.post("/auth/login", json={"email": "guard@x.com", "password": PASSWORD, **body})
    assert r.status_code == 200
    assert SESSION_HOURS - 0.1 < _hours_left(r) <= SESSION_HOURS
    assert SESSION_HOURS - 0.1 < _cookie_hours(r) <= SESSION_HOURS


def test_session_past_its_end_is_refused(user_store):
    user = user_store.create_user(email="a@x.com", name="A", role="it", password=PASSWORD)
    token, _ = user_store.start_session(user, lifetime_s=-1)
    assert user_store.user_for_token(token) is None
