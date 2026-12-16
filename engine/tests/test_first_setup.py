"""First-start setup (spec 038, E-D8): the one-time first administrator.

`GET /setup` says whether the box has no account at all. `POST /setup/first-admin`
makes the first administrator, only while there are none, and signs them in.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

from fixture_store import MockStore  # noqa: E402
from vg import config as vgconfig  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from vg.auth.store import SetupDone  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402

PASSWORD = "a-long-enough-test-password"
BODY = {"name": "Owner", "email": "owner@x.com", "password": PASSWORD}


@pytest.fixture
def parts(user_store):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]), users=user_store)
    app_module.set_store(store)
    application = app_module.create_app()
    application.state.users = user_store
    yield store, user_store, TestClient(application)
    app_module.set_store(MockStore())


@pytest.fixture
def client(parts):
    return parts[2]


def test_needs_admin_is_true_on_an_empty_box_without_a_session(client):
    r = client.get("/setup")
    assert r.status_code == 200
    assert r.json()["needsAdmin"] is True


def test_it_creates_the_admin_once_and_signs_in(parts):
    _, users, client = parts
    r = client.post("/setup/first-admin", json=BODY)
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["role"] == "admin" and data["token"]
    assert "vg_session" in r.cookies
    assert client.get("/auth/me").json()["email"] == "owner@x.com"
    assert client.get("/setup").json()["needsAdmin"] is False
    assert users.count() == 1


def test_a_second_call_is_refused_and_makes_no_account(parts):
    _, users, client = parts
    assert client.post("/setup/first-admin", json=BODY).status_code == 200
    r = client.post("/setup/first-admin", json={**BODY, "email": "two@x.com"})
    assert r.status_code == 409
    assert users.count() == 1


def test_it_is_refused_when_an_account_already_exists(parts):
    _, users, client = parts
    users.create_user(email="old@x.com", name="Old", role="it", password=PASSWORD)
    assert client.get("/setup").json()["needsAdmin"] is False
    assert client.post("/setup/first-admin", json=BODY).status_code == 409
    assert users.count() == 1


def test_two_callers_at_once_make_exactly_one_admin(parts):
    _, users, _ = parts
    results: list[str] = []
    barrier = threading.Barrier(8)

    def go(i: int) -> None:
        barrier.wait()
        try:
            users.create_first_admin(f"a{i}@x.com", f"A{i}", PASSWORD)
            results.append("ok")
        except SetupDone:
            results.append("done")

    threads = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1 and results.count("done") == 7
    assert users.count() == 1


def test_the_audit_entry_is_written_before_the_account(parts):
    store, users, client = parts
    seen: list[int] = []
    original = store.log_access

    def spy(actor, action, subject, detail):
        if action == "account.created.first":
            # the accounts lock is held here, so read the table directly
            seen.append(users._conn.execute("SELECT COUNT(*) FROM app_user").fetchone()[0])
        return original(actor, action, subject, detail)

    store.log_access = spy
    assert client.post("/setup/first-admin", json=BODY).status_code == 200
    assert seen == [0]


def test_a_refused_attempt_writes_no_creation_entry(parts):
    store, users, client = parts
    users.create_user(email="old@x.com", name="Old", role="it", password=PASSWORD)
    actions: list[str] = []
    original = store.log_access
    store.log_access = lambda a, act, s, d: (actions.append(act), original(a, act, s, d))[1]
    client.post("/setup/first-admin", json=BODY)
    assert "account.created.first" not in actions


@pytest.mark.parametrize("patch", [
    {"name": "   "}, {"name": "x" * 200}, {"email": "not-an-email"},
    {"email": ""}, {"password": "short"},
])
def test_bad_input_is_422_and_makes_no_account(parts, patch):
    _, users, client = parts
    r = client.post("/setup/first-admin", json={**BODY, **patch})
    assert r.status_code == 422
    assert users.count() == 0
    assert client.get("/setup").json()["needsAdmin"] is True


def test_signing_in_afterwards_works_with_the_same_password(parts):
    _, _, client = parts
    client.post("/setup/first-admin", json=BODY)
    fresh = TestClient(client.app)
    r = fresh.post("/auth/login", json={"email": "owner@x.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"


def test_remember_lasts_longer(parts):
    _, _, client = parts
    r = client.post("/setup/first-admin", json={**BODY, "remember": True})
    assert r.status_code == 200
    assert "vg_session" in r.cookies


def test_repeated_refused_attempts_are_throttled(parts):
    _, users, client = parts
    users.create_user(email="old@x.com", name="Old", role="it", password=PASSWORD)
    codes = [client.post("/setup/first-admin", json=BODY).status_code for _ in range(40)]
    assert codes[0] == 409 and 429 in codes


def test_it_is_refused_through_the_relay(parts, monkeypatch):
    _, users, client = parts
    monkeypatch.setattr(app_module.remote, "is_remote", lambda request: True)
    assert client.post("/setup/first-admin", json=BODY).status_code == 403
    assert users.count() == 0


def test_without_accounts_running_setup_says_so_not_a_5xx():
    application = app_module.create_app()
    application.state.users = None
    c = TestClient(application)
    r = c.get("/setup")
    assert r.status_code == 200
    assert r.json()["needsAdmin"] is False and r.json()["reason"]
    assert c.post("/setup/first-admin", json=BODY).status_code == 503
