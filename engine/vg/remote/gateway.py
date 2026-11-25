"""The relay listener (spec 020; contracts/relay.md).

zrok forwards the site's public address to this small app, served on
127.0.0.1 only, beside the real API. It answers three things and nothing
else - **so nothing of the engine is reachable through the relay unsealed**:

* `GET /hello` - the site's public key and fingerprint. Public by design.
* `POST /call` - one sealed request. It is opened, handed to the real API
  in-process as an ordinary request marked `vg_remote`, and the answer goes
  back sealed. Every endpoint, sign-in and permission rule therefore works
  through the relay unchanged.
* `POST /stream` - one sealed live view (spec 020 US3; refused until then).

**Why in-process, and why the mark is safe.** The inner request is built
here, not parsed from the wire: its `scope["state"]["vg_remote"]` is set by
this module and by nothing else, so a caller cannot claim to be on the site
network (P10-FR-113). Only three request headers are passed on, so a sealed
request cannot smuggle a forwarded-for or a cookie either.

Every refusal is the same bare 400. Telling an impostor why helps the
impostor; the reason goes to the log.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Callable
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp

from vg import config as vgconfig
from vg.remote import channel as ch

log = logging.getLogger(__name__)

#: The only request headers a sealed call may carry into the engine.
PASSED_IN = ("authorization", "content-type", "accept-language")
#: The only answer headers that go back. Everything else is the engine's
#: business, and the relay should learn as little as it can.
PASSED_OUT = ("content-type", "x-frame-stale", "content-disposition", "retry-after")
#: Never answered by /call: these do not end, so they belong to /stream.
STREAM_PATH = re.compile(r"^/cameras/[^/]+/stream$")
#: The relay forwards a request body at most this big.
MAX_ENVELOPE = 8 * 1024 * 1024

SITE_KEY_PATH = vgconfig.ENGINE_DIR / "data" / "remote" / "site_key.pem"


def _refused(reason: str) -> Response:
    log.info("relay: refused a call (%s)", reason)
    return PlainTextResponse("", status_code=400)


def app_id(app_point: bytes) -> str:
    """A short name for one app start's key: what "this caller" means here.

    Through the relay there is no device address - every call arrives from
    the listener. The app's key is the nearest thing: one per app start. A
    determined attacker can make new ones, as one can change addresses; what
    matters is that one caller's failures never lock out everyone else.
    """
    return hashlib.sha256(app_point).hexdigest()[:16]


async def dispatch(target: ASGIApp, method: str, path: str,
                   headers: dict[str, str], body: bytes,
                   caller: str = "") -> tuple[int, dict[str, str], bytes]:
    """Run one inner request against the engine, marked remote, and collect it."""
    path_only, _, query = path.partition("?")
    if not path_only.startswith("/"):
        return 404, {"content-type": "application/json"}, b'{"detail":"Not Found"}'
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path_only,
        "raw_path": path_only.encode("utf-8"),
        "query_string": query.encode("utf-8"),
        "root_path": "",
        "headers": [(k.encode("latin-1"), v.encode("latin-1"))
                    for k, v in headers.items() if k in PASSED_IN],
        "client": ("relay", 0),
        "server": ("127.0.0.1", 0),
        # The mark. Set here and nowhere else (module docstring).
        "state": {"vg_remote": True, "vg_caller": caller},
    }
    sent = False

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    status = 500
    out_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def send(message: dict[str, Any]) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
            for k, v in message.get("headers", []):
                name = k.decode("latin-1").lower()
                if name in PASSED_OUT:
                    out_headers[name] = v.decode("latin-1")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await target(scope, receive, send)
    return status, out_headers, b"".join(chunks)


def create_app(target: ASGIApp, channel: ch.Channel, remote: vgconfig.RemoteConfig,
               on_sent: Callable[[int], None] | None = None) -> Starlette:
    """The listener for one site key, forwarding into `target` (the API)."""

    def count(data: bytes) -> bytes:
        if on_sent is not None:
            on_sent(len(data))
        return data

    async def hello(request: Request) -> Response:
        return JSONResponse(channel.key.hello())

    async def call(request: Request) -> Response:
        envelope = await request.body()
        if len(envelope) > MAX_ENVELOPE:
            return _refused("too big")
        try:
            opened = channel.open_request(envelope)
        except ch.Refused as exc:
            return _refused(str(exc))
        method, path = opened.head.get("m"), opened.head.get("p")
        raw_headers = opened.head.get("h") or {}
        if not isinstance(method, str) or not isinstance(path, str) \
                or not isinstance(raw_headers, dict):
            return _refused("malformed head")
        headers = {str(k).lower(): str(v) for k, v in raw_headers.items()}
        if STREAM_PATH.match(path.partition("?")[0]):
            status, out, body = 404, {"content-type": "application/json"}, \
                b'{"detail":"A live view is a stream: use /stream."}'
        else:
            status, out, body = await dispatch(target, method, path, headers, opened.body,
                                               caller=app_id(opened.app_point))
        sealed = channel.seal_response(opened, {"s": status, "h": out}, body)
        return Response(count(sealed), media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store"})

    async def stream(request: Request) -> Response:
        # Live views through the relay arrive with spec 020 US3 (T032).
        return _refused("live view through the relay is not built yet")

    return Starlette(
        routes=[
            Route("/hello", hello, methods=["GET"]),
            Route("/call", call, methods=["POST"]),
            Route("/stream", stream, methods=["POST"]),
        ],
        middleware=[Middleware(
            CORSMiddleware,
            allow_origins=[remote.app_origin],
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["content-type", "skip_zrok_interstitial"],
            allow_credentials=False,
            max_age=600,
        )],
    )


def build(remote: vgconfig.RemoteConfig, target: ASGIApp | None = None,
          key_path=None, on_sent: Callable[[int], None] | None = None) -> Starlette:
    """The listener as `serve.py` runs it: the real API, the site's own key.

    `SITE_KEY_PATH` is read when called, not when this module loads, so the
    listener and `/remote/link` always name the same key file.
    """
    if target is None:
        from vg.api.app import app as target  # the same object the API server runs
    key = ch.SiteKey.load_or_create(key_path or SITE_KEY_PATH)
    log.info("relay listener: site key %s", key.fingerprint)
    return create_app(target, ch.Channel(key), remote, on_sent)
