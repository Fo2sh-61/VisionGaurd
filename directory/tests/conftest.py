"""Shared fixtures. A throwaway SQLite in a tempdir, a fake clock, a recording mailer.

The store is closed before the tempdir is removed, or Windows fails the teardown.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vgdir.app import create_app  # noqa: E402

PASSWORD = "correct horse battery"


class FakeClock:
    def __init__(self, t: float = 1_800_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class RecordingMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))

    def to(self, subject_part: str) -> list[str]:
        return [t for t, s, _ in self.sent if subject_part in s]


def sample_report(**over) -> dict:
    body = {
        "v": 1, "site_name": "Gate house", "serial": "VG-AAAA-BBBB", "version": "0.1.0+a0e4526",
        "licence": {"plan": "pro", "state": "active", "valid_until": "2027-06-30"},
        "cameras": {"configured": 12, "down": 1, "reason": None},
        "relay": {"url": "https://name.shares.zrok.io", "fingerprint": "ab12cd34"},
    }
    body.update(over)
    return body


def decode_code(code: str) -> dict:
    assert code.startswith("vgl1.")
    text = code[5:]
    return json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))


class World:
    def __init__(self, tmp: str) -> None:
        self.clock = FakeClock()
        self.mail = RecordingMailer()
        self.app = create_app(os.path.join(tmp, "dir.sqlite"), clock=self.clock, mailer=self.mail,
                              public_url="https://dir.example.org", insecure_cookies=True)
        self.d = self.app.state.directory
        self.store = self.d.store

    def client(self) -> TestClient:
        return TestClient(self.app)

    def make_account(self, email: str, kind: str = "customer", name: str | None = None):
        acc = self.store.create_account("test", email, name or email.split("@")[0], kind)
        token, _ = self.store.issue_invite("test", acc.id)
        self.store.redeem_invite(token, PASSWORD)
        return acc

    def signed_in(self, email: str) -> TestClient:
        c = self.client()
        r = c.post("/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return c

    def make_site(self, name: str = "Gate house", customer: str = "Compound A"):
        return self.store.create_site("test", name, customer)  # (id, secret)

    def report(self, secret: str, body: dict | None = None):
        return self.client().post("/report", json=body or sample_report(),
                                  headers={"Authorization": f"Bearer {secret}"})


@pytest.fixture
def world():
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        try:
            yield w
        finally:
            w.store.close()
