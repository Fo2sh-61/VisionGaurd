"""GET /cameras/tiles - many tiles in one call (spec 020, contracts/tiles.md)."""

from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from vg import config as vgconfig
from vg.api import app as app_module
from vg.api import remote as remote_mod
from vg.api import schemas as S
from vg.api.app import create_app
from vg.remote import channel as ch
from vg.remote import gateway


class FakeSource:
    def __init__(self):
        self.noted: list[float] = []

    def note_tile(self, fps):
        self.noted.append(fps)


class FakeWorker:
    def __init__(self, jpeg: bytes | None, status: str = "ok"):
        self.jpeg, self.status, self.source = jpeg, status, FakeSource()
        self.widths: list[int | None] = []

    def snapshot_jpeg(self, quality=None, max_width=None):
        self.widths.append(max_width)
        return self.jpeg


class FakeRegistry:
    def __init__(self, workers):
        self._workers = workers

    def worker(self, camera_id):
        return self._workers.get(camera_id)


class FakeStore:
    """Only what the detections route reads."""

    def camera_detections(self, camera_id, feature=None, colour=None, boost=True):
        return S.CameraDetections(
            camera_id=camera_id, people_count=2,
            boxes=[S.Box(x=0.1, y=0.2, w=0.3, h=0.4, label="Mona", kind="person")])


@pytest.fixture
def app(user_store):
    application = create_app()
    application.state.users = user_store
    application.state.registry = FakeRegistry({
        "cam-a": FakeWorker(b"\xff\xd8AAAA\xff\xd9"),
        "cam-b": FakeWorker(None),
        "cam-c": FakeWorker(b"\xff\xd8CC\xff\xd9", status="down"),
    })
    application.dependency_overrides[app_module.get_store] = FakeStore
    return application


def parse(body: bytes) -> tuple[list[dict], list[bytes]]:
    line, _, rest = body.partition(b"\n")
    head = json.loads(line)["cameras"]
    pictures, at = [], 0
    for entry in head:
        pictures.append(rest[at:at + entry["bytes"]])
        at += entry["bytes"]
    assert at == len(rest)
    return head, pictures


def test_pictures_and_overlays_in_order(app, authed):
    r = authed(app).get("/cameras/tiles", params={"ids": "cam-a,cam-b,cam-c", "fps": 2})
    assert r.status_code == 200 and r.headers["content-type"] == "application/x-vg-tiles"
    head, pictures = parse(r.content)
    assert [e["id"] for e in head] == ["cam-a", "cam-b", "cam-c"]
    assert pictures[0] == b"\xff\xd8AAAA\xff\xd9" and head[0]["stale"] is False
    assert head[0]["people"] == 2 and head[0]["boxes"][0]["x"] == 0.1
    # A camera with no picture is listed with the reason, never left out.
    assert head[1] == {"id": "cam-b", "bytes": 0, "error": "no frames yet"}
    # A dropped stream: the last real picture, marked stale.
    assert head[2]["stale"] is True
    assert app.state.registry.worker("cam-a").source.noted == [2]


def test_an_unknown_camera_is_named_not_dropped(app, authed):
    head, _ = parse(authed(app).get("/cameras/tiles", params={"ids": "cam-zz"}).content)
    assert head == [{"id": "cam-zz", "bytes": 0, "error": "no such camera"}]


@pytest.mark.parametrize("ids", ["", ",", ",".join(f"c{i}" for i in range(25)), "cam-a,cam-a"])
def test_a_bad_list_is_a_422(app, authed, ids):
    assert authed(app).get("/cameras/tiles", params={"ids": ids}).status_code == 422


def test_face_overlays_are_for_administrators_only(app, authed):
    """Rule 1: an IT account gets the pictures but never the names."""
    head, _ = parse(authed(app, role="it").get(
        "/cameras/tiles", params={"ids": "cam-a"}).content)
    assert head[0]["boxes"] == [] and head[0]["bytes"] > 0


def test_a_feature_overlay_is_the_pages_own(app, authed):
    head, _ = parse(authed(app, role="it").get(
        "/cameras/tiles", params={"ids": "cam-a", "feature": "counting"}).content)
    assert head[0]["boxes"]


def test_no_session_no_tiles(app):
    assert TestClient(app).get("/cameras/tiles", params={"ids": "cam-a"}).status_code == 401


# --- through the relay --------------------------------------------------------------

@pytest.fixture
def through_relay(app, tmp_path, sign_in):
    site = ch.SiteKey.load_or_create(tmp_path / "site_key.pem")
    app.state.config = SimpleNamespace(
        remote=vgconfig.RemoteConfig(enabled=True, tile_width=200, tile_interval_s=0.3))
    client = TestClient(gateway.create_app(app, ch.Channel(site),
                                           vgconfig.RemoteConfig(enabled=True)))
    token = sign_in(app, "admin")
    key = ec.generate_private_key(ec.SECP256R1())

    def get(path: str):
        head = {"t": int(time.time() * 1000), "m": "GET", "p": path,
                "h": {"authorization": f"Bearer {token}"}}
        r = client.post("/call", content=ch.seal_request(
            key, site.public_point, head, b"", os.urandom(12)))
        assert r.status_code == 200
        return ch.open_response(key, site.public_point, r.content)
    return get


def test_the_relay_caps_the_width(app, through_relay):
    head, body = through_relay("/cameras/tiles?ids=cam-a&width=1280")
    assert head["s"] == 200
    assert app.state.registry.worker("cam-a").widths[-1] <= 320  # rounded tile width of 200


def test_an_early_call_through_the_relay_waits_its_turn(app, through_relay, monkeypatch):
    waits: list[float] = []
    pacer = remote_mod.SnapshotPacer(sleep=waits.append)
    app.state.tile_pacer = pacer
    assert through_relay("/cameras/tiles?ids=cam-a")[0]["s"] == 200
    assert through_relay("/cameras/tiles?ids=cam-a")[0]["s"] == 200
    assert waits and 0 < waits[0] <= 0.3     # waited, never failed
