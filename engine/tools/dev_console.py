"""The developer console. Owner's PC only; never installed on a box (spec 032).

    python engine/tools/dev_console.py            # http://127.0.0.1:8765
    .\\launch-dev-console.ps1                      # the same, and opens the page

Serves the console page (built into ``web/dist-dev`` by
``npm run build:dev-console``) and a small local API, ``/local/*``:

* the box list, kept in ``~/.visionguard/boxes.json``;
* ``/local/boxes/<id>/developer/<path>``, which signs the call with the
  developer key file and carries it to that box, straight or through the
  relay (``vg/developer/client.py``).

**Only this PC can use it.** It listens on 127.0.0.1 and nothing else. A web
page from anywhere else cannot drive it either: every ``/local/*`` call must
carry the ``X-VG-Console`` header (a browser will not send a custom header to
another origin without a preflight this server never grants) and a ``Host``
of 127.0.0.1 or localhost (so a DNS-rebinding page is refused).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = ENGINE_DIR.parent
sys.path.insert(0, str(ENGINE_DIR))

from starlette.applications import Starlette  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response  # noqa: E402
from starlette.routing import Route  # noqa: E402

from vg.developer import accounts as A  # noqa: E402
from vg.developer import client as C  # noqa: E402

DIST = REPO_DIR / "web" / "dist-dev"
PORT = 8765
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


def _plain(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def _box_json(box: C.Box) -> dict:
    return {"id": box.id, "name": box.name, "serial": box.serial, "local": box.local,
            "relay": box.relay, "addedAt": box.added_at}


def create_app(boxes: C.Boxes | None = None, reach: C.Reach | None = None,
               dist: Path = DIST, key_file: Path = C.KEY_FILE,
               accounts: A.Accounts | None = None) -> Starlette:
    boxes = boxes or C.Boxes()
    state = {"reach": reach, "down_since": None}
    shared = accounts or A.Accounts()

    def get_reach() -> C.Reach:
        if state["reach"] is None:
            state["reach"] = C.Reach(C.load_developer_key(key_file), C.load_app_key())
        return state["reach"]

    def guard(request: Request) -> Response | None:
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in ALLOWED_HOSTS:
            return _plain(403, "This console only answers on this PC (127.0.0.1).")
        if request.headers.get("x-vg-console") != "1":
            return _plain(403, "Only the developer console page may call this.")
        return None

    async def key(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        private = await run_in_threadpool(C.load_developer_key, key_file)
        public = None
        if private is not None:
            from cryptography.hazmat.primitives import serialization

            public = private.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        from vg.developer import signing

        return JSONResponse({"present": private is not None, "path": str(key_file),
                             "publicHex": public,
                             "matchesThisCheckout": public == signing.DEV_PUBLIC_KEY_HEX})

    async def list_boxes(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        return JSONResponse([_box_json(b) for b in await run_in_threadpool(boxes.all)])

    async def add_box(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        body = await request.json()
        try:
            box = await run_in_threadpool(boxes.add, str(body.get("name") or ""),
                                          body.get("local"), body.get("relay"), get_reach())
        except (ValueError, C.NotThisBox) as exc:
            return _plain(400, str(exc))
        except C.Unreachable as exc:
            return _plain(400, f"Nothing answered as a VisionGuard box: {exc}")
        return JSONResponse(_box_json(box), status_code=201)

    async def one_box(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        box_id = request.path_params["box_id"]
        if request.method == "DELETE":
            await run_in_threadpool(boxes.remove, box_id)
            return Response(status_code=204)
        body = await request.json()
        try:
            box = await run_in_threadpool(lambda: boxes.update(
                box_id, get_reach(), name=body.get("name"), local=body.get("local"),
                relay=body.get("relay")))
        except KeyError:
            return _plain(404, "That box is not in the list.")
        except C.NotThisBox as exc:
            return _plain(409, str(exc))
        except (ValueError, C.Unreachable) as exc:
            return _plain(400, str(exc))
        return JSONResponse(_box_json(box))

    async def forward(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        box = await run_in_threadpool(boxes.get, request.path_params["box_id"])
        if box is None:
            return _plain(404, "That box is not in the list.")
        path = "/developer/" + request.path_params["rest"]
        if request.url.query:
            path += "?" + request.url.query
        body = await request.body()
        try:
            answer = await run_in_threadpool(get_reach().call, box, request.method, path, body,
                                             request.headers.get("content-type"))
        except C.NotThisBox as exc:
            return _plain(409, str(exc))
        except C.Unreachable as exc:
            return _plain(502, f"Cannot reach {box.name}: {exc}")
        return Response(answer.body, status_code=answer.status, media_type=answer.content_type,
                        headers={"x-vg-via": answer.via, "cache-control": "no-store"})

    # ---- the shared accounts (spec 035): the secret key never leaves A.Accounts

    def _health(work) -> dict:
        """Run a read; a problem is the payload (state + sentence), never a 5xx."""
        from datetime import datetime, timezone

        try:
            payload = {"state": "ok", "message": None, "since": None, **work()}
            state["down_since"] = None
            return payload
        except A.AccountsError as exc:
            if exc.kind == "unreachable" and state["down_since"] is None:
                state["down_since"] = datetime.now(timezone.utc).isoformat()
            if exc.kind != "unreachable":
                state["down_since"] = None
            since = state["down_since"] if exc.kind == "unreachable" else None
            return {"state": exc.kind, "message": str(exc), "since": since}

    async def list_accounts(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        return JSONResponse(await run_in_threadpool(
            _health, lambda: {"accounts": shared.list_accounts(), "sites": shared.list_sites()}))

    async def list_sites(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        return JSONResponse(await run_in_threadpool(_health, lambda: {"sites": shared.list_sites()}))

    def _change(work) -> Response:
        try:
            # no-store: some answers carry a new password, shown once
            return JSONResponse(work() or {"ok": True}, headers={"cache-control": "no-store"})
        except A.AccountsError as exc:
            return _plain(exc.status, str(exc))

    async def account_change(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        try:
            body = await request.json()
        except ValueError:
            return _plain(400, "The request was not JSON.")
        if not isinstance(body, dict):
            return _plain(400, "The request was not JSON.")
        user = str(body.get("user_id") or "")
        action = request.path_params["action"]
        if action == "assign":
            work = lambda: shared.assign(user, str(body.get("site_id") or ""), str(body.get("role") or ""))  # noqa: E731
        elif action == "unassign":
            work = lambda: shared.unassign(user)  # noqa: E731
        elif action == "alert":
            work = lambda: shared.alert(user, str(body.get("site_id") or ""), body.get("on") is True)  # noqa: E731
        elif action == "end-developer":  # taken away here, never given: there is one developer
            work = lambda: shared.set_super(user, False)  # noqa: E731
        elif action == "add":
            work = lambda: shared.add(*(str(body.get(k) or "") for k in ("name", "email", "password", "site_id", "role")))  # noqa: E731
        elif action == "new-password":
            work = lambda: shared.new_password(user, str(body.get("password") or ""))  # noqa: E731
        elif action == "delete":
            work = lambda: shared.delete(user)  # noqa: E731
        else:
            return _plain(404, "There is no such change.")
        return await run_in_threadpool(_change, work)

    async def create_site(request: Request) -> Response:
        if (refused := guard(request)) is not None:
            return refused
        try:
            body = await request.json()
        except ValueError:
            return _plain(400, "The request was not JSON.")
        if not isinstance(body, dict):
            return _plain(400, "The request was not JSON.")
        answer = await run_in_threadpool(
            _change, lambda: shared.create_site(str(body.get("id") or ""), str(body.get("name") or "")))
        if answer.status_code == 200:
            answer.status_code = 201
            answer.headers["cache-control"] = "no-store"
        return answer

    async def page(request: Request) -> Response:
        index = dist / "dev-console.html"
        if not index.exists():
            return PlainTextResponse(
                "The console page is not built yet. Run: cd web; npm run build:dev-console",
                status_code=503)
        # Never yesterday's page: it names the hashed assets.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    async def asset(request: Request) -> Response:
        root = (dist / "assets").resolve()
        found = (root / request.path_params["name"]).resolve()
        if root not in found.parents or not found.is_file():
            return PlainTextResponse("Not found", status_code=404)
        return FileResponse(found)

    methods = ["GET", "POST", "PUT", "PATCH", "DELETE"]
    return Starlette(routes=[
        Route("/", page),
        Route("/assets/{name:path}", asset),
        Route("/local/key", key),
        Route("/local/accounts", list_accounts, methods=["GET"]),
        Route("/local/accounts/{action}", account_change, methods=["POST"]),
        Route("/local/sites", list_sites, methods=["GET"]),
        Route("/local/sites", create_site, methods=["POST"]),
        Route("/local/boxes", list_boxes, methods=["GET"]),
        Route("/local/boxes", add_box, methods=["POST"]),
        Route("/local/boxes/{box_id}", one_box, methods=["PATCH", "DELETE"]),
        Route("/local/boxes/{box_id}/developer/{rest:path}", forward, methods=methods),
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    import uvicorn

    print(f"VisionGuard developer console: http://127.0.0.1:{args.port}/  (this PC only)")
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
