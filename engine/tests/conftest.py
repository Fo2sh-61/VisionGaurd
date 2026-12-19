"""Test setup: import path, and keeping hardware tests opt-in."""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ENGINE_DIR = Path(__file__).resolve().parents[1]
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

# The shipped engine.yaml is an empty box (no cameras, no areas). Tests that
# need a site read this copy: its cameras, zones, areas and stations are TEST
# DATA and live under tests/, nowhere else. Set before any `vg` import, so
# module-level paths see it too.
os.environ["VG_CONFIG"] = str(ENGINE_DIR / "tests" / "data" / "engine.test.yaml")

# Nothing a test starts may write into this PC's own `engine/data`: the
# database, clips, logs, developer files and the remote key all go to one
# throwaway folder, removed when the run ends. A test that wants its own folder
# still passes one explicitly.
# Nor may the suite build TensorRT engines on a machine that has them: faces
# stay on the processor unless a test of the card asks for it (spec 040).
os.environ.setdefault("VG_FACE_DEVICE", "cpu")

_DATA = tempfile.mkdtemp(prefix="vg-test-data-")
os.environ["VG_DATA_DIR"] = _DATA
atexit.register(shutil.rmtree, _DATA, ignore_errors=True)


@pytest.fixture(autouse=True)
def _no_real_ask_model(monkeypatch):
    """No test may start Ask's local model.

    engine.yaml says `ask.provider: local`, so anything that reads System
    Health, builds the live app or asks a question without its own parser
    would otherwise start llama.cpp with a 2.5 GB model on the graphics card —
    and the suite would race the GPU with whatever else runs there. Each test
    sees a model that is not running, with a reason, which is the honest
    state. Tests of the server process itself build `LocalModel` directly.
    """
    from vg.ask import local

    def not_started(local_cfg):
        model = local.LocalModel(None, Path(local_cfg.weights), local_cfg.device)
        model.state = "failed"
        model.reason = "the Ask model is not started in tests"
        return model

    monkeypatch.setattr(local, "model_for", not_started)


def pytest_addoption(parser):
    parser.addoption(
        "--camera",
        action="store_true",
        default=False,
        help="run tests that need a real camera attached",
    )


def pytest_collection_modifyitems(config, items):
    """Skip `@pytest.mark.camera` tests unless they are asked for.

    They need hardware that may not be present, they are slow, and they fail
    confusingly when something else already holds the device — a running engine
    grabbing webcam:0 makes them look like a code regression when they are not.

        python -m pytest --camera        run them
        python -m pytest -m camera       run only them
    """
    if config.getoption("--camera") or "camera" in (config.getoption("-m") or ""):
        return

    skip = pytest.mark.skip(reason="needs a camera; run with --camera")
    for item in items:
        if "camera" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def bare_live_store():
    """A `LiveStore` with cameras configured and every subsystem absent.

    This is the state that used to make pages lie: real enough to be serving
    an operator, with nothing behind the features they are looking at. A
    freshly installed engine, or a running one after a model failed to load.
    """
    from vg.api.live import LiveStore
    from vg import config as vgconfig
    from vg.ingest.registry import CameraRegistry

    cfg = vgconfig.load()
    # No workers started, so nothing is online and nothing has a frame.
    registry = CameraRegistry([])
    return LiveStore(config=cfg, registry=registry)


@pytest.fixture
def live_ish_store():
    """A `LiveStore` with its cameras actually configured.

    Enough for the capability list to report something as live, so the
    "a live capability offers no excuse" rule has something to check.
    """
    from vg.api.live import LiveStore
    from vg import config as vgconfig
    from vg.ingest.registry import CameraRegistry

    cfg = vgconfig.load()
    registry = CameraRegistry(cfg.cameras)
    return LiveStore(config=cfg, registry=registry)


# ---------------------------------------------------------------------------
# authentication, for tests that need to get past the front door
#
# Every endpoint except /healthz and /auth/login now refuses an unauthenticated
# caller (P2). That is the product working, but it means an API test has to
# sign in like anything else. These fixtures make that one line.
#
# Tests that check the refusal itself deliberately do NOT use them - see
# test_authorisation.py, which uses a bare client on purpose.
# ---------------------------------------------------------------------------

@pytest.fixture
def user_store(tmp_path):
    """A real UserStore on a throwaway database."""
    from vg.auth.store import UserStore

    store = UserStore(tmp_path / "auth.db")
    yield store
    store.close()


@pytest.fixture
def sign_in(user_store):
    """Give an app a working session, and hand back the bearer token.

    Attaches the store to `app.state.users` the way the lifespan would, so a
    TestClient built without `with` still has authentication available.
    """
    def _sign_in(app, role: str = "admin", email: str | None = None) -> str:
        email = email or f"{role}@test.local"
        user = user_store.create_user(
            email=email, name=f"Test {role.title()}", role=role,
            password="a-long-enough-test-password",
        )
        token, _expires = user_store.start_session(user)
        app.state.users = user_store
        return token
    return _sign_in


@pytest.fixture
def dev_client(tmp_path, monkeypatch):
    """`dev_client(app)` -> a TestClient whose every request is a signed
    developer command (spec 032) for the test box `VG-0000-0001`.

    A throwaway developer key stands in for the real one, a real
    `DeveloperStore` on a temporary file is attached as the lifespan would,
    and a stub licence names the box serial. The store is closed before the
    temporary folder goes, or Windows fails the teardown.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fastapi.testclient import TestClient

    from vg.developer import signing
    from vg.developer.store import DeveloperStore

    private = Ed25519PrivateKey.generate()
    monkeypatch.setattr(signing, "DEV_PUBLIC_KEY_HEX", private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex())
    stores: list[DeveloperStore] = []

    class _Licence:
        serial = "VG-0000-0001"
        serial_problem = None

    class _Signed(TestClient):
        key = private

        def request(self, method, url, unsigned=False, **kwargs):
            import time
            from urllib.parse import urlsplit

            headers = dict(kwargs.pop("headers", None) or {})
            body = kwargs.get("content") or b""
            if kwargs.get("json") is not None:
                import json as _json

                body = _json.dumps(kwargs.pop("json")).encode()
                kwargs["content"] = body
                headers["content-type"] = "application/json"
            if isinstance(body, str):
                body = body.encode()
            parts = urlsplit(str(url))
            path = parts.path + (f"?{parts.query}" if parts.query else "")
            if not unsigned and path.startswith("/developer"):
                token = signing.sign_command(private, _Licence.serial, method, path, body,
                                             time.time())
                headers["Authorization"] = f"Bearer {token}"
            return super().request(method, url, headers=headers, **kwargs)

        def get(self, url, unsigned=False, **kwargs):
            return self.request("GET", url, unsigned=unsigned, **kwargs)

        def post(self, url, unsigned=False, **kwargs):
            return self.request("POST", url, unsigned=unsigned, **kwargs)

        def put(self, url, unsigned=False, **kwargs):
            return self.request("PUT", url, unsigned=unsigned, **kwargs)

        def delete(self, url, unsigned=False, **kwargs):
            return self.request("DELETE", url, unsigned=unsigned, **kwargs)

    def _client(app):
        store = DeveloperStore(tmp_path / "developer.db")
        stores.append(store)
        app.state.developer = store
        app.state.developer_error = None
        if getattr(app.state, "licence", None) is None:
            app.state.licence = _Licence()
        return _Signed(app)

    yield _client
    for store in stores:
        store.close_db()


@pytest.fixture
def authed(sign_in):
    """`client(app)` -> a TestClient already carrying an admin session."""
    from fastapi.testclient import TestClient

    def _client(app, role: str = "admin"):
        token = sign_in(app, role)
        return TestClient(app, headers={"Authorization": f"Bearer {token}"})
    return _client
