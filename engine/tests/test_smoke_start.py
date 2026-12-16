"""The engine must start, and must refuse to start quietly.

This is the CI gate described in `docs/PLAN.md` as P0-10's "strict-mode smoke
start". It exists because of one incident, and every test here is a piece of
that incident:

A name was used but never bound inside `_start_recognition`. The broad
`except Exception` that surrounds every subsystem start caught the NameError,
logged it, and returned a reason. The engine came up looking completely
healthy. `LiveStore` then fell through to `MockStore` for everything face
recognition owns, and the console served invented attendance for days. Nobody
noticed, because a fixture register looks exactly like a real one.

Three separate things had to hold for that to be caught, so there is a test
for each:

  1. The process actually starts and answers. If an import at module scope is
     broken, nothing below matters.
  2. `VG_STRICT=1` turns a degrade into a refusal, so CI and the deployment
     machine die loudly instead of serving fixtures.
  3. Every degrade path consults that guard. A single `except Exception` that
     forgot to call `_reraise_if_strict` re-opens the hole, and it would look
     completely normal in review.

The boot tests run on a throwaway empty box (`VG_CONFIG` = a yaml with no
cameras, `VG_DATA_DIR` = a temporary folder): no device is opened and nothing on
this machine's real data is touched. They run identically on a laptop with the
webcam in use and on a CI box with neither camera nor GPU or model weights.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg.api import app as app_module  # noqa: E402
from vg.api.app import create_app  # noqa: E402


APP_SOURCE = Path(app_module.__file__)


@pytest.fixture
def empty_box(tmp_path, monkeypatch):
    """A box with nothing connected: an empty yaml and an empty data folder."""
    yaml_path = tmp_path / "engine.yaml"
    yaml_path.write_text("cameras: []\n", encoding="utf-8")
    monkeypatch.setenv("VG_CONFIG", str(yaml_path))
    monkeypatch.setenv("VG_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VG_STRICT", raising=False)
    return tmp_path


# ---------------------------------------------------------------------------
# 1. it starts and answers
# ---------------------------------------------------------------------------

class TestSmokeStart:
    """The lifespan completes and the API responds.

    A unit test can pass on a module that cannot be started — it imports one
    symbol and never runs the wiring. These go through the real lifespan, which
    is the part that broke.
    """

    def test_the_app_starts_and_healthz_answers(self, empty_box):
        """Startup, a request, shutdown. The whole cycle, not a route call.

        `with TestClient(...)` is what makes this a smoke start rather than a
        route test: entering runs the lifespan startup, leaving runs shutdown.
        Constructing the client without `with` skips both, which is why the
        other API tests could never have caught a startup failure.
        """
        with TestClient(create_app()) as client:
            response = client.get("/healthz")

        assert response.status_code == 200
        assert response.json()["ok"] is True

    def test_system_health_is_reachable_on_a_bare_engine(self, empty_box, authed):
        """Health must answer when everything it describes is broken.

        Constitution rule 7: degradation is payload, never a 5xx. System Health
        is the page an operator opens to find out what is wrong, so it cannot
        be the page that fails because something is wrong.

        It is behind sign-in (P2) - it describes the site's subsystems, which
        is not something to hand an anonymous caller - so this signs in first.
        The 401 case is test_authorisation.py's job; what is checked here is
        that a broken engine answers rather than erroring.
        """
        app = create_app()
        with TestClient(app):          # runs the lifespan
            client = authed(app)       # a real session against the started app
            response = client.get("/system/health")

        assert response.status_code == 200

    def test_a_missing_face_model_does_not_stop_an_empty_box(self, empty_box, monkeypatch):
        """No weights on this machine: the box still starts and says so."""
        from vg.infer import faces

        def no_weights(*a, **k):
            raise FileNotFoundError("face model weights not found")

        monkeypatch.setattr(faces, "FacePipeline", no_weights)
        with TestClient(create_app()) as client:
            assert client.get("/healthz").status_code == 200

    def test_a_missing_face_model_stops_a_strict_box(self, empty_box, monkeypatch):
        """...unless VG_STRICT is set: then the start is refused, loudly."""
        from vg.infer import faces

        def no_weights(*a, **k):
            raise FileNotFoundError("face model weights not found")

        monkeypatch.setattr(faces, "FacePipeline", no_weights)
        monkeypatch.setenv("VG_STRICT", "1")
        with pytest.raises(RuntimeError, match="VG_STRICT"):
            with TestClient(create_app()):
                pass

    def test_shutdown_releases_the_streams(self, empty_box):
        """Leaving the lifespan must set the flag open MJPEG streams watch.

        Without it uvicorn waits for a response that never completes by design,
        and the engine cannot be stopped while a camera view is open.
        """
        app_module.SHUTTING_DOWN.clear()
        with TestClient(create_app()):
            assert not app_module.SHUTTING_DOWN.is_set()
        assert app_module.SHUTTING_DOWN.is_set()

        # Leave it as found; other suites build clients too.
        app_module.SHUTTING_DOWN.clear()


# ---------------------------------------------------------------------------
# 2. strict mode refuses instead of degrading
# ---------------------------------------------------------------------------

class TestStrictGuard:
    def test_strict_turns_a_degrade_into_a_refusal(self, monkeypatch):
        monkeypatch.setenv("VG_STRICT", "1")

        with pytest.raises(RuntimeError) as caught:
            app_module._reraise_if_strict(
                NameError("name 'gallery' is not defined"), "face recognition"
            )

        message = str(caught.value)
        # The operator needs both halves: which subsystem, and why.
        assert "face recognition" in message
        assert "NameError" in message
        assert "gallery" in message

    def test_the_original_error_is_kept_as_the_cause(self, monkeypatch):
        """`raise ... from exc`, so the traceback still shows the real bug.

        Losing the cause would leave a RuntimeError naming the subsystem and
        nothing pointing at the line that actually failed.
        """
        monkeypatch.setenv("VG_STRICT", "1")
        original = NameError("name 'gallery' is not defined")

        with pytest.raises(RuntimeError) as caught:
            app_module._reraise_if_strict(original, "face recognition")

        assert caught.value.__cause__ is original

    def test_without_strict_it_returns_quietly(self, monkeypatch):
        """The default stays degrade-and-report.

        A missing model file on site must not take the whole console down with
        it — the cameras still work and Health still explains the gap.
        """
        monkeypatch.delenv("VG_STRICT", raising=False)

        assert app_module._reraise_if_strict(RuntimeError("no weights"), "x") is None

    @pytest.mark.parametrize("value", ["0", "", "true", "yes", "TRUE"])
    def test_only_exactly_1_enables_strict(self, monkeypatch, value):
        """Fail open, not closed, on a typo.

        A deployment that meant to set strict and mistyped it gets the normal
        degrade-and-report engine, which is the safe half of the mistake.
        """
        monkeypatch.setenv("VG_STRICT", value)

        assert app_module._reraise_if_strict(RuntimeError("no weights"), "x") is None


# ---------------------------------------------------------------------------
# 3. no degrade path can skip the guard
# ---------------------------------------------------------------------------

def _start_functions() -> list[ast.FunctionDef]:
    tree = ast.parse(APP_SOURCE.read_text(encoding="utf-8"))
    return [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("_start_")
    ]


def _calls_strict_guard(handler: ast.ExceptHandler) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_reraise_if_strict"
        for node in ast.walk(handler)
    )


class TestEveryDegradePathIsGuarded:
    """Read `app.py` and prove the invariant, rather than trusting review.

    This is a source check on purpose. The failure it guards is an *absent*
    line, and there is no runtime state that reveals a missing call — the
    subsystem simply degrades, exactly as a correctly-guarded one does when
    strict is off. Only the source says which.
    """

    def test_there_are_start_functions_to_check(self):
        """Guard the guard: a rename must not silently empty this suite."""
        names = [fn.name for fn in _start_functions()]

        assert len(names) >= 5, f"expected the subsystem starters, found {names}"

    @pytest.mark.parametrize("fn", _start_functions(), ids=lambda fn: fn.name)
    def test_the_top_level_handler_consults_the_strict_guard(self, fn):
        """Each starter's outer `except Exception` must call the guard.

        Only the outermost try is checked. `_start_counts` has a nested one
        inside its sampling thread that deliberately swallows and logs — losing
        one history row must not kill the thread — and that is not a startup
        path.
        """
        outer = [node for node in fn.body if isinstance(node, ast.Try)]
        assert outer, f"{fn.name} has no top-level try; it cannot degrade safely"

        handlers = [h for try_ in outer for h in try_.handlers]
        unguarded = [
            f"{fn.name}:{h.lineno}" for h in handlers if not _calls_strict_guard(h)
        ]

        assert not unguarded, (
            f"these degrade paths swallow an error without consulting "
            f"VG_STRICT: {unguarded}. A code bug here would look like a "
            f"healthy engine serving fixtures."
        )
