"""The directory's endpoints (contracts/directory-api.md, report.md, ticket.md).

Permissions are decided by PATH, in `gate()`, and nowhere else. There is no
per-endpoint decorator: the endpoint somebody forgets to decorate is the one
that leaks.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from vgdir import passwords
from vgdir.mail import Mailer
from vgdir.store import (Account, BadLogin, Conflict, DirectoryError, Locked, NotFound, Store,
                         load_or_create_ticket_key, public_hex)
from vgdir.watch import Watcher, site_state

COOKIE = "vgd_session"
TICKET_S = 60
MAX_REPORT_BYTES = 16 * 1024

#: Reachable with no session. `/report` has its own check (the site's bearer secret).
PUBLIC_PATHS = frozenset({"/healthz", "/auth/login", "/auth/first", "/report"})
#: Owner only, by prefix. Everything else that is not public needs any signed-in account.
OWNER_PREFIXES = ("/boxes", "/accounts", "/access")

#: The report's whole key set. A test compares this with what the engine sends.
REPORT_KEYS = frozenset({"v", "site_name", "serial", "version", "licence", "cameras", "relay"})
LICENCE_KEYS = frozenset({"plan", "state", "valid_until"})
CAMERA_KEYS = frozenset({"configured", "down", "reason"})
RELAY_KEYS = frozenset({"url", "fingerprint"})


def instant(t: float | None) -> dict | None:
    """The engine's `Instant` on the wire: `{utc, tzOffsetMinutes}`. The directory is UTC."""
    if t is None:
        return None
    when = datetime.fromtimestamp(t, timezone.utc)
    return {"utc": when.isoformat().replace("+00:00", "Z"), "tzOffsetMinutes": 0}


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _bad(reason: str) -> HTTPException:
    return HTTPException(400, reason)


def check_report(body: object) -> dict:
    """Exactly the whitelisted keys with plausible values, or `HTTPException(400, why)`."""
    if not isinstance(body, dict):
        raise _bad("The report must be a JSON object.")
    extra = set(body) - REPORT_KEYS
    missing = REPORT_KEYS - set(body)
    if extra:
        raise _bad(f"The report has keys that are not allowed: {', '.join(sorted(extra))}.")
    if missing:
        raise _bad(f"The report is missing keys: {', '.join(sorted(missing))}.")
    if body["v"] != 1 or isinstance(body["v"], bool):
        raise _bad("Unknown report version.")
    for key in ("site_name", "serial", "version"):
        if body[key] is not None and not isinstance(body[key], str):
            raise _bad(f"'{key}' must be text.")
        if isinstance(body[key], str) and len(body[key]) > 200:
            raise _bad(f"'{key}' is too long.")

    lic = body["licence"]
    if lic is not None:
        if not isinstance(lic, dict) or set(lic) != LICENCE_KEYS:
            raise _bad("'licence' must have exactly plan, state and valid_until.")
        # null = the box could not read its licence; shown as Unknown, never as Free.
        if lic["plan"] is not None and not isinstance(lic["plan"], str):
            raise _bad("'licence.plan' must be text or null.")
        if lic["state"] is not None and not isinstance(lic["state"], str):
            raise _bad("'licence.state' must be text or null.")
        if lic["valid_until"] is not None:
            try:
                date.fromisoformat(str(lic["valid_until"]))
            except ValueError:
                raise _bad("'licence.valid_until' must be a date (YYYY-MM-DD).") from None

    cams = body["cameras"]
    if cams is not None:
        if not isinstance(cams, dict) or set(cams) != CAMERA_KEYS:
            raise _bad("'cameras' must have exactly configured, down and reason.")
        for k in ("configured", "down"):
            v = cams[k]
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
                raise _bad(f"'cameras.{k}' must be a whole number or null.")
        if cams["configured"] is None:
            raise _bad("'cameras.configured' must be a whole number.")
        if cams["reason"] is not None and not isinstance(cams["reason"], str):
            raise _bad("'cameras.reason' must be text or null.")
        if cams["down"] is None and not cams["reason"]:
            raise _bad("'cameras.down' is null, so 'cameras.reason' must say why.")

    relay = body["relay"]
    if relay is not None:
        if not isinstance(relay, dict) or set(relay) != RELAY_KEYS:
            raise _bad("'relay' must be null or have exactly url and fingerprint.")
        if not all(isinstance(relay[k], str) and relay[k] for k in RELAY_KEYS):
            raise _bad("'relay.url' and 'relay.fingerprint' must be text.")
    return body


class Login(BaseModel):
    email: str
    password: str


class First(BaseModel):
    token: str
    password: str


class NewBox(BaseModel):
    name: str
    customer: str = ""


class NewAccount(BaseModel):
    email: str
    name: str
    kind: str = "customer"


class AccessBody(BaseModel):
    account_id: int
    site_id: str
    alerts: bool = False


class Directory:
    """Everything the endpoints need, built once. Tests build one with a fake clock."""

    def __init__(self, store: Store, mailer: Mailer, clock, ticket_key, *,
                 public_url: str, app_origin: str, insecure_cookies: bool) -> None:
        self.store, self.mailer, self.clock = store, mailer, clock
        self.ticket_key = ticket_key
        self.public_url = public_url.rstrip("/")
        self.app_origin = app_origin.rstrip("/")
        self.insecure_cookies = insecure_cookies
        self.up_since = clock()
        self.watcher = Watcher(store, mailer, clock)


def create_app(db_path: str, *, clock=time.time, mailer: Mailer | None = None,
               public_url: str = "http://127.0.0.1:8080",
               app_origin: str = "https://www.vision-guard.org",
               insecure_cookies: bool = False, run_watcher: bool = False,
               static_dir: str | None = None) -> FastAPI:
    from vgdir.mail import LogMailer

    store = Store(db_path, clock)
    key = load_or_create_ticket_key(os.path.dirname(os.path.abspath(db_path)))
    d = Directory(store, mailer or LogMailer(), clock, key, public_url=public_url,
                  app_origin=app_origin, insecure_cookies=insecure_cookies)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        if run_watcher:
            d.watcher.start()
        try:
            yield
        finally:
            d.watcher.stop()
            store.close()

    app = FastAPI(title="VisionGuard directory", lifespan=lifespan)
    app.state.directory = d

    # -------------------------------------------------------------- the gate

    def gate(request: Request) -> None:
        path = request.url.path
        if path in PUBLIC_PATHS:
            return
        acc = store.session_account(request.cookies.get(COOKIE))
        if acc is None:
            raise HTTPException(401, "Sign in first.")
        for prefix in OWNER_PREFIXES:
            if (path == prefix or path.startswith(prefix + "/")) and not acc.is_owner:
                raise HTTPException(403, "Only the owner can do that.")
        request.state.account = acc

    gated = [Depends(gate)]

    def who(request: Request) -> Account:
        return request.state.account

    def set_cookie(response: Response, token: str) -> None:
        response.set_cookie(COOKIE, token, httponly=True, secure=not d.insecure_cookies,
                            samesite="lax", path="/")

    # ---------------------------------------------------------------- public

    @app.get("/healthz")
    def healthz() -> dict:
        return {"up_since": instant(d.up_since)}

    @app.post("/auth/login")
    def login(body: Login, response: Response) -> dict:
        try:
            acc = store.login(body.email, body.password)
        except Locked as exc:
            raise HTTPException(429, str(exc)) from None
        except BadLogin as exc:
            raise HTTPException(401, str(exc)) from None
        set_cookie(response, store.new_session(acc.id))
        return {"name": acc.name, "kind": acc.kind}

    @app.post("/auth/first")
    def first(body: First, response: Response) -> dict:
        try:
            acc = store.redeem_invite(body.token, body.password)
        except passwords.WeakPassword as exc:
            raise HTTPException(400, str(exc)) from None
        except BadLogin as exc:
            raise HTTPException(400, str(exc)) from None
        set_cookie(response, store.new_session(acc.id))
        return {"name": acc.name, "kind": acc.kind}

    @app.post("/report", status_code=204)
    async def report(request: Request) -> Response:
        header = request.headers.get("authorization", "")
        secret = header[7:].strip() if header.lower().startswith("bearer ") else ""
        site = store.site_by_secret(secret) if secret else None
        if site is None:
            raise HTTPException(401, "The link code is not valid.")
        raw = await request.body()
        if len(raw) > MAX_REPORT_BYTES:
            raise _bad("The report is too large.")
        try:
            body = json.loads(raw)
        except ValueError:
            raise _bad("The report is not valid JSON.") from None
        check_report(body)
        store.save_report(site["id"], body)
        d.watcher.report_received(site["id"])
        return Response(status_code=204)

    # ------------------------------------------------------------ signed in

    @app.post("/auth/logout", dependencies=gated)
    def logout(request: Request, response: Response) -> dict:
        store.end_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.get("/me", dependencies=gated)
    def me(acc: Account = Depends(who)) -> dict:
        return {"name": acc.name, "kind": acc.kind}

    def _can_open(state: str, body: dict | None) -> bool:
        return state == "online" and body is not None and body.get("relay") is not None

    @app.get("/sites", dependencies=gated)
    def sites(acc: Account = Depends(who)) -> list[dict]:
        now = clock()
        allowed = None if acc.is_owner else store.site_ids_for(acc.id)
        rows = []
        for s in store.list_sites():
            if allowed is not None and s["id"] not in allowed:
                continue
            st = site_state(store, s["id"], now)
            rep = store.get_report(s["id"])
            rows.append({"id": s["id"], "name": s["name"], "state": st.state,
                         "since": instant(st.since), "as_of": instant(st.as_of),
                         "can_open": _can_open(st.state, rep["body"] if rep else None)})
        return rows

    def site_link(relay: dict) -> str:
        return (f"{d.app_origin}/console/#site={quote(relay['url'], safe='')}"
                f"&fp={relay['fingerprint']}")

    @app.post("/sites/{site_id}/open", dependencies=gated)
    def open_site(site_id: str, acc: Account = Depends(who)) -> dict:
        site = store.get_site(site_id)
        # A site you have no access to answers exactly like one that does not exist.
        if site is None or not (acc.is_owner or store.has_access(acc.id, site_id)):
            raise HTTPException(404, "No such site.")
        now = clock()
        st = site_state(store, site_id, now)
        rep = store.get_report(site_id)
        body = rep["body"] if rep else None
        if st.state == "never":
            raise HTTPException(409, "This site has never reported, so it cannot be opened.")
        if st.state == "offline":
            raise HTTPException(409, "This site is offline, so it cannot be opened.")
        if body is None or body.get("relay") is None:
            raise HTTPException(409, "This site is not reachable from outside.")
        store.audit(acc.email, "ticket.issue", site_id, "")
        payload = json.dumps({"id": secrets.token_hex(16), "email": acc.email, "site": site_id,
                              "exp": int(now) + TICKET_S}, separators=(",", ":")).encode()
        ticket = f"{_b64(payload)}.{_b64(d.ticket_key.sign(payload))}"
        link = site_link(body["relay"])
        return {"ticket": ticket,
                "link": f"{d.app_origin}/console/#/open?link={quote(link, safe='')}&ticket={ticket}",
                "site_link": link}

    # ------------------------------------------------------------ owner only

    @app.get("/boxes", dependencies=gated)
    def boxes() -> list[dict]:
        now = clock()
        today = datetime.fromtimestamp(now, timezone.utc).date()
        rows = []
        for s in store.list_sites():
            st = site_state(store, s["id"], now)
            rep = store.get_report(s["id"])
            body = rep["body"] if rep else None
            lic = None
            if body and body.get("licence"):
                lic = dict(body["licence"])
                vu = lic.get("valid_until")
                lic["days_left"] = (date.fromisoformat(vu) - today).days if vu else None
            rows.append({"id": s["id"], "name": s["name"], "customer": s["customer"],
                         "state": st.state, "since": instant(st.since), "as_of": instant(st.as_of),
                         "version": body.get("version") if body else None,
                         "licence": lic,
                         "cameras": body.get("cameras") if body else None})
        return rows

    @app.post("/boxes", dependencies=gated)
    def create_box(body: NewBox, acc: Account = Depends(who)) -> dict:
        try:
            site_id, secret = store.create_site(acc.email, body.name, body.customer)
        except DirectoryError as exc:
            raise HTTPException(400, str(exc)) from None
        code = {"v": 1, "url": d.public_url, "site": site_id, "secret": secret,
                "key": public_hex(d.ticket_key)}
        return {"id": site_id, "name": body.name.strip(), "customer": body.customer.strip(),
                "link_code": "vgl1." + _b64(json.dumps(code, separators=(",", ":")).encode())}

    def first_link(token: str) -> str:
        return f"{d.public_url}/sign-in.html?first={token}"

    @app.get("/accounts", dependencies=gated)
    def list_accounts() -> list[dict]:
        access = store.access_rows()
        return [{"id": a.id, "email": a.email, "name": a.name, "kind": a.kind,
                 "disabled": a.disabled,
                 "sites": [{"site_id": r["site_id"], "alerts": bool(r["alerts"])}
                           for r in access if r["account_id"] == a.id]}
                for a in store.list_accounts()]

    @app.post("/accounts", dependencies=gated)
    def create_account(body: NewAccount, acc: Account = Depends(who)) -> dict:
        try:
            new = store.create_account(acc.email, body.email, body.name, body.kind)
            token, expires = store.issue_invite(acc.email, new.id)
        except Conflict as exc:
            raise HTTPException(409, str(exc)) from None
        except DirectoryError as exc:
            raise HTTPException(400, str(exc)) from None
        return {"id": new.id, "email": new.email, "name": new.name, "kind": new.kind,
                "first_sign_in_link": first_link(token), "expires_at": instant(expires)}

    @app.post("/accounts/{account_id}/invite", dependencies=gated)
    def reissue(account_id: int, acc: Account = Depends(who)) -> dict:
        try:
            token, expires = store.issue_invite(acc.email, account_id)
        except NotFound as exc:
            raise HTTPException(404, str(exc)) from None
        return {"first_sign_in_link": first_link(token), "expires_at": instant(expires)}

    @app.post("/access", dependencies=gated)
    def give_access(body: AccessBody, acc: Account = Depends(who)) -> dict:
        try:
            store.grant(acc.email, body.account_id, body.site_id, body.alerts)
        except NotFound as exc:
            raise HTTPException(404, str(exc)) from None
        return {"account_id": body.account_id, "site_id": body.site_id, "alerts": body.alerts}

    @app.delete("/access", dependencies=gated)
    async def remove_access(request: Request, acc: Account = Depends(who)) -> dict:
        try:
            raw = await request.json()
            account_id, site_id = int(raw["account_id"]), str(raw["site_id"])
        except (ValueError, KeyError, TypeError):
            raise _bad("Say which account and which site.") from None
        try:
            store.revoke(acc.email, account_id, site_id)
        except NotFound as exc:
            raise HTTPException(404, str(exc)) from None
        return {"ok": True}

    # ----------------------------------------------------- errors and pages

    @app.exception_handler(HTTPException)
    async def plain(_request: Request, exc: HTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    pages = static_dir or str(Path(__file__).resolve().parent.parent / "static")
    if os.path.isdir(pages):
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=pages, html=True), name="pages")
    return app
