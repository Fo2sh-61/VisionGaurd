"""POST /stream - one sealed live view (spec 020; contracts/relay.md).

The relay listener wraps whatever the engine streams. A small stand-in engine
streams forever, so every ending here is the listener's own decision.
"""

from __future__ import annotations

import asyncio
import json
import os
import time

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

from vg import config as vgconfig
from vg.api.remote import StreamSlots
from vg.remote import channel as ch
from vg.remote import gateway
from vg.remote.budget import TrafficBudget

PART = b"--vgframe\r\nContent-Type: image/jpeg\r\nContent-Length: 4\r\n\r\nJPEG\r\n"


async def me(request: Request):
    if request.headers.get("authorization") != "Bearer good":
        return JSONResponse({"detail": "Sign in to use this."}, status_code=401)
    return JSONResponse({"id": "u1", "role": "admin"})


async def camera_stream(request: Request):
    async def parts():
        while True:
            yield PART
            await asyncio.sleep(0.02)
    return StreamingResponse(parts(), media_type="multipart/x-mixed-replace; boundary=vgframe")


ENGINE = Starlette(routes=[Route("/auth/me", me),
                           Route("/cameras/{camera_id}/stream", camera_stream)])


@pytest.fixture
def site(tmp_path):
    return ch.SiteKey.load_or_create(tmp_path / "site_key.pem")


def listener(site, tmp_path, *, seconds=0.3, views=2, budget_bytes=10**9, slots=None):
    budget = TrafficBudget(tmp_path / "traffic.json", budget_bytes)
    remote = vgconfig.RemoteConfig(enabled=True, live_view_seconds=seconds, live_views=views)
    app = gateway.create_app(ENGINE, ch.Channel(site), remote, budget.add, budget,
                             slots or StreamSlots())
    return TestClient(app), budget


def watch(client, site, path="/cameras/c1/stream", token="good", method="GET"):
    key = ec.generate_private_key(ec.SECP256R1())
    head = {"t": int(time.time() * 1000), "m": method, "p": path,
            "h": {"authorization": f"Bearer {token}"}}
    r = client.post("/stream", content=ch.seal_request(
        key, site.public_point, head, b"", os.urandom(12)))
    if r.status_code != 200:
        return r.status_code, []
    return 200, ch.open_chunks(key, site.public_point, r.content)


def ending(frames):
    kind, payload = frames[-1]
    assert kind == ch.KIND_END
    return json.loads(payload)


def test_a_live_view_comes_sealed_and_pauses_on_its_own(site, tmp_path):
    client, budget = listener(site, tmp_path, seconds=0.3)
    status, frames = watch(client, site)
    assert status == 200
    kinds = [k for k, _ in frames]
    assert kinds[0] == ch.KIND_HEAD and json.loads(frames[0][1])["s"] == 200
    assert ch.KIND_DATA in kinds and b"JPEG" in b"".join(p for k, p in frames if k == ch.KIND_DATA)
    assert ending(frames) == {"end": "paused", "until": None}
    assert budget.today() > 0                  # every sealed byte counted


def test_no_session_no_picture(site, tmp_path):
    client, _ = listener(site, tmp_path)
    status, frames = watch(client, site, token="bad")
    assert json.loads(frames[0][1])["s"] == 401
    assert ch.KIND_DATA not in [k for k, _ in frames]
    assert ending(frames)["end"] == "closed"


def test_over_budget_is_refused_with_the_reset_time(site, tmp_path):
    client, budget = listener(site, tmp_path, budget_bytes=10)
    budget.add(50)
    _, frames = watch(client, site)
    end = ending(frames)
    assert len(frames) == 1 and end["end"] == "budget"
    assert end["until"]["utc"].endswith("Z") and "tzOffsetMinutes" in end["until"]


def test_a_third_live_view_is_refused(site, tmp_path):
    slots = StreamSlots()
    slots.open("u1", 2)
    slots.open("u1", 2)
    client, _ = listener(site, tmp_path, slots=slots)
    _, frames = watch(client, site)
    assert ending(frames) == {"end": "slots", "until": None}


def test_a_finished_view_frees_its_place(site, tmp_path):
    slots = StreamSlots()
    client, _ = listener(site, tmp_path, seconds=0.2, views=1, slots=slots)
    assert ending(watch(client, site)[1])["end"] == "paused"
    assert ending(watch(client, site)[1])["end"] == "paused"   # not "slots"
    assert slots.count("u1") == 0


@pytest.mark.parametrize("path, method", [("/auth/me", "GET"), ("/cameras/c1/stream", "POST")])
def test_only_a_live_view_is_streamed(site, tmp_path, path, method):
    client, _ = listener(site, tmp_path)
    assert watch(client, site, path=path, method=method)[0] == 400


# --- the engine's own stream, as a relay viewer gets it --------------------------

class _Frame:
    def __init__(self, sequence):
        self.sequence = sequence


class _Source:
    def __init__(self):
        self.sequence = 0

    def watched(self):
        import contextlib
        return contextlib.nullcontext()

    def wait_for_frame(self, last, timeout):
        time.sleep(0.005)              # a camera far faster than live_fps
        self.sequence += 1
        return _Frame(self.sequence)


class _Worker:
    status = "ok"

    def __init__(self):
        self.source = _Source()
        self.widths: list[int] = []

    def encode_jpeg(self, frame, quality, max_width):
        self.widths.append(max_width)
        return b"JPEG"

    def snapshot_jpeg(self, quality=None, max_width=None):
        return b"JPEG"


def test_a_relay_viewer_gets_a_smaller_slower_picture(site, tmp_path, user_store, sign_in):
    """P10-FR-114: live_width wide, at most live_fps a second, frames skipped not queued."""
    from types import SimpleNamespace

    from vg.api.app import create_app

    api = create_app()
    api.state.users = user_store
    worker = _Worker()
    api.state.registry = SimpleNamespace(worker=lambda cid: worker if cid == "c1" else None)
    api.state.config = SimpleNamespace(remote=vgconfig.RemoteConfig(
        enabled=True, live_width=720, live_fps=10, live_view_seconds=0.5))
    token = sign_in(api, "admin")
    remote = vgconfig.RemoteConfig(enabled=True, live_view_seconds=0.5)
    client = TestClient(gateway.create_app(api, ch.Channel(site), remote,
                                           slots=StreamSlots()))
    _, frames = watch(client, site, token=token)
    pictures = [p for k, p in frames if k == ch.KIND_DATA]
    assert ending(frames)["end"] == "paused"
    assert worker.widths and set(worker.widths) == {720}
    # 0.5 s at 10 a second is about 5 pictures; the camera offered ~100.
    assert 2 <= len(pictures) <= 8, len(pictures)
