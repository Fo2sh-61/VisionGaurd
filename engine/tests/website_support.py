"""Shared pieces for the website-link tests (spec 033). Not a test file."""

from __future__ import annotations

import base64
import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SECRET = "sekret-value-do-not-leak-0123456789"
PASSWORD = "a-long-enough-test-password"


def keypair() -> tuple[Ed25519PrivateKey, str]:
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return private, public


def make_code(key_hex: str, url: str = "http://127.0.0.1:9", site: str = "s1",
              secret: str = SECRET, **changes) -> str:
    body = {"v": 1, "url": url, "site": site, "secret": secret, "key": key_hex}
    body.update(changes)
    raw = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    return "vgl1." + raw


@dataclass
class Sent:
    """What a fake sender saw, and what it answers next."""

    calls: list = field(default_factory=list)
    answers: list = field(default_factory=lambda: [204])

    def __call__(self, url: str, secret: str, body: dict) -> int:
        self.calls.append((url, secret, body))
        answer = self.answers[0] if len(self.answers) == 1 else self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


class FakeDirectory:
    """A directory on 127.0.0.1 in a thread: records every request it gets."""

    def __init__(self, status: int = 204, location: str | None = None) -> None:
        self.requests: list[tuple[str, dict, bytes]] = []
        self.status = status
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):                                    # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.requests.append((self.path, dict(self.headers), body))
                self.send_response(outer.status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def open_box(tmp_path, users, sender=None):
    """A live-store app with a real settings database and the website link
    wired to `sender`. Returns a namespace; call `close_box` in teardown."""
    from types import SimpleNamespace

    from vg import config as vgconfig
    from vg.api import app as app_module
    from vg.api.live import LiveStore
    from vg.ingest.registry import CameraRegistry
    from vg.remote import report
    from vg.settings_store import SiteSettingsStore

    settings = SiteSettingsStore(tmp_path / "site.db")
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]), users=users,
                      site_settings=settings)
    app_module.set_store(store)
    app = app_module.create_app()
    app.state.users = users
    sent = sender if sender is not None else Sent()
    app.state.website = report.WebsiteLink(
        settings, lambda: report.build_report(store, None), 60.0, sent)
    return SimpleNamespace(app=app, store=store, settings=settings, sent=sent,
                           website=app.state.website)


def close_box(box) -> None:
    from vg.api import app as app_module
    from fixture_store import MockStore

    box.website.stop()
    app_module.set_store(MockStore())
    box.settings.close_db()
