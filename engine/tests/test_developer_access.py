"""Developer commands on the box (spec 032; P32-FR-004, -006, -007, -070).

The app is a real `create_app()` (no lifespan); `dev_client` signs every
`/developer/*` request with a throwaway developer key.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from vg.api import developer as developer_api
from vg.api.app import create_app
from vg.auth import deps
from vg.developer import signing


@pytest.fixture
def app(user_store):
    app = create_app()
    app.state.users = user_store
    return app


def test_whoami_needs_no_signature_and_names_the_box(app, dev_client):
    client = dev_client(app)
    r = client.get("/developer/whoami", unsigned=True)
    assert r.status_code == 200
    body = r.json()
    assert body["serial"] == "VG-0000-0001"
    assert body["developerKey"] is True and body["developerProblem"] is None
    assert "utc" in body["boxTime"]


def test_a_signed_command_runs_and_an_unsigned_one_is_refused(app, dev_client):
    client = dev_client(app)
    assert client.get("/developer/log").status_code == 200
    r = client.get("/developer/log", unsigned=True)
    assert r.status_code == 401
    assert "not a signed developer command" in r.json()["detail"]


def test_a_replayed_command_is_refused(app, dev_client):
    client = dev_client(app)
    token = signing.sign_command(client.key, "VG-0000-0001", "GET", "/developer/roles", b"",
                                 time.time())
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/developer/roles", headers=headers, unsigned=True).status_code == 200
    r = client.get("/developer/roles", headers=headers, unsigned=True)
    assert r.status_code == 401 and "already used" in r.json()["detail"]


def test_a_command_signed_for_one_body_cannot_carry_another(app, dev_client):
    client = dev_client(app)
    token = signing.sign_command(client.key, "VG-0000-0001", "POST", "/developer/roles",
                                 b'{"a":1}', time.time())
    r = client.post("/developer/roles", content=b'{"a":2}', unsigned=True,
                    headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401 and "changed after it was signed" in r.json()["detail"]


def test_a_user_session_never_opens_a_developer_command(app, dev_client, sign_in):
    dev_client(app)
    token = sign_in(app, "admin")
    r = TestClient(app).get("/developer/log", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_a_developer_signature_never_opens_a_site_path(app, dev_client):
    client = dev_client(app)
    token = signing.sign_command(client.key, "VG-0000-0001", "GET", "/users", b"",
                                 time.time())
    r = TestClient(app).get("/users", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_the_dev_sign_in_never_reaches_developer_commands(app, dev_client, monkeypatch):
    from vg.auth import dev_signin

    dev_client(app)
    monkeypatch.setattr(dev_signin, "user_for", lambda request: object())
    assert TestClient(app).get("/developer/log").status_code == 401


def test_every_refusal_is_logged_before_the_answer(app, dev_client):
    client = dev_client(app)
    client.get("/developer/log", unsigned=True)
    rows = app.state.developer.recent(5)
    assert rows[0]["action"] == "refused"
    assert "GET /developer/log" in rows[0]["detail"]
    assert rows[0]["via"].startswith("local ")


def test_no_store_is_a_plain_503_with_the_reason(app, dev_client):
    client = dev_client(app)
    app.state.developer = None
    app.state.developer_error = "its tables could not be opened (disk full)"
    r = client.get("/developer/log")
    assert r.status_code == 503 and "disk full" in r.json()["detail"]


def test_the_role_table_matches_what_the_server_enforces(app, dev_client):
    rows = dev_client(app).get("/developer/roles").json()
    assert len(rows) == 15 and all(r["developer"] for r in rows)
    for label, admin, it, sample in developer_api.ROLES:
        if sample is None:
            assert not admin and not it, label
            continue
        method, path = sample
        assert admin, label
        assert deps.requires_admin(method, path) is (not it), label


def test_the_site_console_code_never_reaches_the_developer_console():
    """P32-FR-001: the console lives only in its own build (web/dist-dev).
    Nothing the site console or the phone app builds may import it."""
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    offenders = []
    for root in (repo / "web" / "src", repo / "mobile" / "src"):
        if not root.exists():
            continue
        for file in root.rglob("*.ts*"):
            if "devconsole" in file.parts:
                continue
            text = file.read_text(encoding="utf-8", errors="ignore")
            if "devconsole" in text or "/local/boxes" in text:
                offenders.append(str(file.relative_to(repo)))
    assert offenders == []
    assert "dist-dev" in (repo / "web" / ".gitignore").read_text(encoding="utf-8")


def test_the_site_never_sees_developer_access(app, dev_client, sign_in):
    dev_client(app).get("/developer/log", unsigned=True)     # a refusal, logged
    for role in ("admin", "it"):
        headers = {"Authorization": f"Bearer {sign_in(app, role, f'{role}2@test.local')}"}
        client = TestClient(app, headers=headers)
        for path in ("/auth/me", "/audit"):
            r = client.get(path)
            if r.status_code == 200:
                assert "developer" not in r.text.lower(), (role, path)
