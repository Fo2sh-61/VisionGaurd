"""A box that starts with no camera must work for the first one added.

Owner intent (16 Dec 2026): VisionGuard ships empty, and the owner adds every
camera in the console. Three things used to hold only because engine.yaml
carried a camera at start:

  P1  the shared workers (person detector, recognition, patrol, tracking) were
      not built when no camera asked for them, so the first camera added got
      its picture and nothing else until the engine restarted;
  P2  the people directory (`LiveStore.gallery`) came from the recognition
      worker, so a person enrolled on an empty box never appeared;
  --  several product paths looked a camera up in engine.yaml only, so every
      console-added camera was "no camera" to Record, Track, sweeps and Ask.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vg.api import app as app_module  # noqa: E402
from vg.api.app import create_app  # noqa: E402


@pytest.fixture
def empty_box(tmp_path, monkeypatch):
    yaml_path = tmp_path / "engine.yaml"
    yaml_path.write_text(
        "cameras: []\ntracking:\n  patrol_hz: 0.5\n", encoding="utf-8")
    monkeypatch.setenv("VG_CONFIG", str(yaml_path))
    monkeypatch.setenv("VG_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VG_STRICT", raising=False)
    return tmp_path


@pytest.fixture
def stub_models(monkeypatch):
    """A person detector and a face pipeline that load no weights."""
    from vg.infer import faces, persons

    class StubPerson:
        device = "cpu"
        version = "stub"
        weights = Path("stub.pt")

        def __init__(self, **kw):
            pass

        def raw_boxes(self, image):
            return None

    class StubFaces:
        model_name = "stub-face"
        threshold = 0.5

        def __init__(self, *a, **k):
            pass

    monkeypatch.setattr(persons, "PersonDetector", StubPerson)
    monkeypatch.setattr(faces, "FacePipeline", StubFaces)


class TestTheSharedWorkersExistWithNoCamera:
    def test_every_shared_worker_is_built_on_an_empty_box(self, empty_box, stub_models):
        app = create_app()
        with TestClient(app):
            state = app.state
            assert state.people is not None
            assert getattr(state.people, "detector", None) is not None
            assert state.recogniser is not None
            assert state.patrol is not None
            assert state.tracking is not None
            assert state.zones is not None
            # all of them idle: nothing watches anything yet
            assert state.recogniser.cameras == []
            assert state.tracking.cameras == []

    def test_the_people_directory_is_the_enrolment_gallery(self, empty_box, stub_models):
        """P2: what enrolment writes is what the directory reads."""
        app = create_app()
        with TestClient(app):
            assert app.state.gallery is not None
            assert app.state.gallery is app.state.enrolment.gallery


class TestTheFirstCameraIsAnalysedWithoutARestart:
    def _add(self, client, **over):
        body = {"name": "Front door", "source": "rtsp://127.0.0.1:9/none",
                "area": "Front door", "features": ["attendance", "counting"],
                "faces": True}
        body.update(over)
        return client.post("/sources", json=body)

    def test_the_added_camera_reaches_the_workers_and_the_answer_says_so(
            self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            client = authed(app)
            response = self._add(client)
            assert response.status_code == 201, response.text
            body = response.json()
            cid = body["id"]

            assert cid in app.state.people.cameras
            assert cid in app.state.recogniser.cameras
            notes = {n["feature"]: n for n in body["featureNotes"]}
            assert notes["counting"]["running"] is True
            assert notes["attendance"]["running"] is True
            # and the same camera in the listing carries no notes
            listed = client.get("/sources").json()
            assert [s["featureNotes"] for s in listed] == [[]]

    def test_a_camera_given_track_is_handed_to_tracking(self, empty_box, stub_models):
        """Tracking is a Pro feature, so the licence is not asked here: the
        worker the add path would hand the camera to exists and takes it."""
        app = create_app()
        with TestClient(app):
            app.state.tracking.watch("cam-x")
            assert app.state.tracking.cameras == ["cam-x"]

    def test_a_camera_outside_the_identity_tier_reaches_patrol(
            self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            client = authed(app)
            response = self._add(client, features=["counting"], faces=False)
            cid = response.json()["id"]
            assert cid in app.state.patrol.cameras

    def test_a_feature_with_no_worker_is_reported_not_hidden(
            self, empty_box, monkeypatch, authed):
        """Person detection cannot start, so counting says so at the add."""
        from vg.infer import persons

        def no_weights(*a, **k):
            raise FileNotFoundError("person model weights not found")

        monkeypatch.setattr(persons, "PersonDetector", no_weights)
        app = create_app()
        with TestClient(app) as _:
            client = authed(app)
            assert app.state.people is None
            response = self._add(client, features=["counting"], faces=False)
            notes = {n["feature"]: n for n in response.json()["featureNotes"]}
            assert notes["counting"]["running"] is False
            assert notes["counting"]["reason"]


class TestTheRosterIsWhatProductPathsRead:
    """A console-added camera is a camera: engine.yaml holds none."""

    @pytest.fixture
    def client_and_store(self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            client = authed(app)
            response = client.post("/sources", json={
                "name": "Hall", "source": "rtsp://127.0.0.1:9/none",
                "area": "Hall", "features": ["counting"]})
            assert response.status_code == 201, response.text
            store = app_module._store
            yield client, store, response.json()["id"]

    def test_the_store_lists_it_as_a_known_camera(self, client_and_store):
        _client, store, cid = client_and_store
        assert store.config.cameras == ()
        assert store._roster_camera(cid) is not None
        assert [c.id for c in store._roster_cameras()] == [cid]

    def test_recording_does_not_say_there_is_no_camera(self, client_and_store):
        _client, store, cid = client_and_store
        result = store.start_recording(cid, "tester")
        # the camera sends no picture (nothing listens on that port), which is
        # a different and true answer from "there is no camera"
        assert "There is no camera" not in (result.reason or "")

    def test_the_place_lookup_finds_it(self, client_and_store):
        _client, store, cid = client_and_store
        assert [c.id for c in store._cameras_at("Hall")] == [cid]

    def test_a_sweep_accepts_it(self, client_and_store):
        _client, store, cid = client_and_store
        from vg.api import schemas as S

        req = S.SweepRequest.model_construct(camera_ids=[cid], areas=[])
        assert store._sweep_cameras(req) == [cid]

    def test_a_removed_yaml_camera_stays_removed(self, client_and_store):
        """The roster is not a way to bring a removed seed camera back."""
        import dataclasses

        from vg.config import CameraConfig

        _client, store, _cid = client_and_store
        seed = CameraConfig.parse(
            {"id": "seed", "name": "Seed", "source": "webcam:0"}, "seed")
        store.config = dataclasses.replace(store.config, cameras=(seed,))
        assert store._roster_camera("seed") is not None
        store.cameras.forget_configured("seed")
        assert store._roster_camera("seed") is None


class TestTheShippedFileIsEmpty:
    """`engine/engine.yaml` is what a new install starts from. The test suite
    reads `tests/data/engine.test.yaml` instead (conftest), so this reads the
    shipped file by its path."""

    def test_it_ships_no_site_data(self):
        from vg import config as vgconfig

        shipped = vgconfig.load(vgconfig.ENGINE_DIR / "engine.yaml")
        assert shipped.cameras == ()
        assert shipped.zones == ()
        assert shipped.areas == {}
        assert shipped.site_name == ""
        # no term that ended months ago, no invented dates
        assert shipped.hours.term_from == "" and shipped.hours.term_to == ""

    def test_it_names_no_test_camera_or_clip(self):
        text = (Path(app_module.__file__).resolve().parents[2] / "engine.yaml"
                ).read_text(encoding="utf-8")
        live_lines = [line for line in text.splitlines()
                      if line.strip() and not line.lstrip().startswith("#")]
        body = "\n".join(live_lines)
        for word in ("cam-laptop", "cam-clip", "cam-rtsp-1", "VG_RTSP_1",
                     "Laptop webcam", "Chemistry lab", "walk-through"):
            assert word not in body, word


class TestNothingIsInventedWhenAQueryLeavesThingsOut:
    """A fresh box has no groups, no areas and a date that is simply today."""

    def test_attendance_names_the_whole_site_and_today(self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            body = authed(app).get("/attendance").json()
            assert body["subject"] != "Grade 8"
            assert body["date"] == app_module._store.site_today()
            assert body["expected"] == 0

    def test_the_register_export_defaults_to_today(self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            response = authed(app).get("/attendance/export")
            assert response.status_code == 200
            assert "2026-07-29" not in response.text
            assert "2026-07-29" not in response.headers["content-disposition"]

    def test_count_names_no_invented_place(self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            body = authed(app).get("/count").json()
            assert "Cafeteria" not in str(body)


class TestAUsbCameraIsRecordedAsOne:
    def test_a_webcam_kind_is_accepted_and_shown_as_a_webcam(
            self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            client = authed(app)
            response = client.post("/sources", json={
                "name": "Desk", "source": "webcam:0", "kind": "Webcam",
                "area": "Desk", "features": ["counting"]})
            assert response.status_code == 201, response.text
            assert response.json()["type"] == "Webcam"
            assert client.get("/sources").json()[0]["type"] == "Webcam"


class TestTheRosterReachesWarmAndTrack:
    def _two_halls(self, client):
        ids = []
        for name in ("Hall A", "Hall B"):
            r = client.post("/sources", json={
                "name": name, "source": "rtsp://127.0.0.1:9/none",
                "area": "Hall", "features": ["counting"]})
            assert r.status_code == 201, r.text
            ids.append(r.json()["id"])
        return ids

    def test_warm_next_sees_a_console_added_neighbour(
            self, empty_box, stub_models, authed):
        app = create_app()
        with TestClient(app):
            client = authed(app)
            a, b = self._two_halls(client)
            store = app_module._store
            store.archive = object()
            assert store.warm_next([], 0, a, "tester") == b

    def test_a_leg_for_a_console_added_camera_is_not_no_camera(
            self, empty_box, stub_models, authed):
        from datetime import datetime, timedelta, timezone

        from vg.api import schemas as S
        from vg.api.store import SubsystemUnavailable

        app = create_app()
        with TestClient(app):
            client = authed(app)
            a, _b = self._two_halls(client)
            store = app_module._store

            class Runner:
                def submit(self, *args, **kwargs):
                    from vg.ingest.archive import ArchiveUnavailable
                    raise ArchiveUnavailable("no recorder in this test")

            store.archive = Runner()
            now = datetime.now(timezone.utc)
            req = S.LegRequest(camera_id=a, start=now - timedelta(seconds=30), end=now)
            with pytest.raises(SubsystemUnavailable):
                store.start_leg(req, "tester")


class TestAnInvalidConfigStopsTheServer:
    def test_serve_exits_2_says_why_and_never_starts_uvicorn(
            self, tmp_path, monkeypatch, capsys):
        import uvicorn

        from tools import serve

        bad = tmp_path / "engine.yaml"
        bad.write_text("cameras:\n  - {id: x, name: X, source: "", fps: -1}\n", encoding="utf-8")
        monkeypatch.setenv("VG_CONFIG", str(bad))
        monkeypatch.setenv("VG_DATA_DIR", str(tmp_path))
        called = []
        monkeypatch.setattr(uvicorn, "run", lambda *a, **k: called.append(1))
        assert serve.main([]) == 2
        assert "cannot start" in capsys.readouterr().err
        assert not called

    def test_a_file_that_is_not_yaml_is_the_same_plain_refusal(
            self, tmp_path, monkeypatch, capsys):
        import uvicorn

        from tools import serve

        bad = tmp_path / "engine.yaml"
        bad.write_text("cameras: [unclosed\n  - : :\n", encoding="utf-8")
        monkeypatch.setenv("VG_CONFIG", str(bad))
        monkeypatch.setenv("VG_DATA_DIR", str(tmp_path))
        called = []
        monkeypatch.setattr(uvicorn, "run", lambda *a, **k: called.append(1))
        assert serve.main([]) == 2
        err = capsys.readouterr().err
        assert "cannot start" in err and "not valid YAML" in err
        assert "Traceback" not in err
        assert not called


class TestTheAuditTrailSurvivesARestart:
    """The trail is in the database, not in the process: the first-admin entry
    and a later one are both still there after the engine starts again."""

    def _start(self, headers=None):
        app = create_app()
        return app, TestClient(app, headers=headers)

    def test_entries_are_there_after_a_restart_and_the_capability_is_live(
            self, empty_box, stub_models):
        app, client = self._start()
        with client:
            r = client.post("/setup/first-admin", json={
                "name": "Owner", "email": "owner@x.com",
                "password": "a-long-enough-test-password"})
            assert r.status_code == 200
            token = r.json()["token"]
            h = {"Authorization": f"Bearer {token}"}
            assert client.get("/audit", headers=h).status_code == 200
            caps = {c["key"]: c for c in client.get(
                "/system/capabilities", headers=h).json()}
            assert caps["audit"]["state"] == "live"

        app2, client2 = self._start()
        with client2:
            token2 = app2.state.users.start_session(
                app2.state.users.users()[0])[0]
            rows = client2.get(
                "/audit", headers={"Authorization": f"Bearer {token2}"}).json()
            actions = [e["action"] for e in rows]
            assert "account.created.first" in actions
            assert "signin" in actions
            # newest first, and the numbers keep climbing across the restart
            assert actions.index("signin") < actions.index("account.created.first")

    def test_a_dead_database_falls_back_to_memory_and_says_so(self, bare_live_store):
        class Broken:
            def append(self, *a, **k):
                raise OSError("disk gone")

            def latest(self, limit):
                raise OSError("disk gone")

        store = bare_live_store
        store.audit_store = Broken()
        entry = store._log("tester", "x.test", None, None)
        assert store.audit_store is None
        assert "disk gone" in store.audit_error
        assert [e.id for e in store.audit(10)] == [entry.id]
        caps = {c.key: c for c in store.capabilities()}
        assert caps["audit"].state.value == "unavailable"
        assert "disk gone" in caps["audit"].reason

