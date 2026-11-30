"""The status report to the website, once a minute (spec 033, contracts/report.md).

A box that has been given a link code sends the directory a small, fixed set of
facts - never a picture, a name, a plate or a camera address. The keys are
listed here once (`REPORT_KEYS` and friends) and a test compares the body to
them exactly, so a field cannot be added by accident.

Three things live here:

* `build_report` - the body, read from the running store. Anything it cannot
  know is `None` with a reason, never `0` or a guess (AGENTS rules 4 and 5).
* `Reporter` - a daemon thread that posts the body and keeps a small state
  (`not_set`, `connected`, `cannot_reach`, `rejected`) for System Health. It
  needs no relay, no feature and no licence (rule 9), never raises, and never
  holds shutdown up: every call has a 10 second timeout on a daemon thread.
* `WebsiteLink` - the saved link code and the Reporter together, so the
  endpoints, the engine start and the sign-in ticket check share one object.

"Cameras down" means: of the cameras that are **switched on**, how many are not
delivering a picture right now (`CameraWorker.status != "ok"`, which already
counts a stream silent for ten seconds). A camera an operator switched off is
off on purpose, so it is in neither number - the same rule System Health uses
("off is not down"). When there is no camera subsystem to ask, `down` is `None`
and `reason` says why.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

log = logging.getLogger(__name__)

#: What the report may carry. Exactly these; a test compares them.
REPORT_KEYS = ("v", "site_name", "serial", "version", "licence", "cameras", "relay")
LICENCE_KEYS = ("plan", "state", "valid_until")
CAMERA_KEYS = ("configured", "down", "reason")
RELAY_KEYS = ("url", "fingerprint")

CODE_PREFIX = "vgl1."
SETTING_KEY = "website_link"
TIMEOUT_S = 10.0
#: After the directory says the link code is wrong, try this seldom: the owner
#: has to make a new code, and a minute-by-minute retry would only be noise.
REJECTED_EVERY_S = 900.0

NOT_SET, CONNECTED, CANNOT_REACH, REJECTED = "not_set", "connected", "cannot_reach", "rejected"


# ---------------------------------------------------------------------------
# the link code
# ---------------------------------------------------------------------------

class BadCode(ValueError):
    """A link code that is not one. The message is one plain sentence."""


@dataclass(frozen=True)
class Link:
    url: str            # the directory, no trailing slash
    site: str           # this box's site id at the directory
    secret: str         # sent as the bearer on each report; never shown, never logged
    key: str            # vgl1: the directory's ticket public key, 64 hex characters;
                        # vgs1: the project's publishable key (spec 035), sent as `apikey`
    kind: str = "vgl1"  # which code this came from: "vgl1" or "vgs1"

    def __repr__(self) -> str:                      # a stray log line never carries the secret
        return f"Link(url={self.url!r}, site={self.site!r})"

    def to_json(self) -> str:
        return json.dumps({"url": self.url, "site": self.site,
                           "secret": self.secret, "key": self.key, "kind": self.kind})


def _local(host: str) -> bool:
    return host in ("localhost", "127.0.0.1", "::1")


def parse_code(code: str) -> Link:
    """`vgl1.` or `vgs1.` + base64url(JSON). Raises `BadCode` for anything else."""
    text = (code or "").strip()
    if text.startswith("vgs1."):
        from vg.remote import supabase_link          # imports this module: not at the top
        return supabase_link.parse_code(text)
    if not text.startswith(CODE_PREFIX) or len(text) > 4096:
        raise BadCode("That is not a link code")
    body = text[len(CODE_PREFIX):]
    try:
        raw = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (binascii.Error, ValueError):
        raise BadCode("That is not a link code") from None
    if not isinstance(raw, dict) or raw.get("v") != 1:
        raise BadCode("That is not a link code")
    url, site, secret, key = (raw.get(k) for k in ("url", "site", "secret", "key"))
    if not all(isinstance(x, str) and x for x in (url, site, secret, key)):
        raise BadCode("That is not a link code")
    if len(site) > 64 or len(secret) > 256:
        raise BadCode("That is not a link code")
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    secure = parts.scheme == "https" or (parts.scheme == "http" and _local(host))
    if (not secure or not host or parts.query or parts.fragment
            or parts.username or parts.password):
        raise BadCode("That is not a link code")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", key):
        raise BadCode("That is not a link code")
    return Link(url=url.rstrip("/"), site=site, secret=secret, key=key.lower())


# ---------------------------------------------------------------------------
# the body
# ---------------------------------------------------------------------------

def _version() -> str:
    from vg import __version__
    from vg.developer import ops

    try:
        sha = ops.installed_commit()
    except Exception:  # noqa: BLE001 - a missing file is "no commit", not a failure
        sha = None
    return f"{__version__}+{sha[:7]}" if sha else __version__


def _snapshot(store):
    read = getattr(store, "_licence_now", None)
    if not callable(read):
        return None
    try:
        return read()
    except Exception:  # noqa: BLE001
        log.exception("report: the licence could not be read")
        return None


def _licence(snap) -> dict:
    if snap is None:
        # No licence service on this engine: the plan is not known, so it is
        # not "free" either (rule 4).
        return {"plan": None, "state": None, "valid_until": None}
    return {"plan": snap.plan, "state": snap.state,
            "valid_until": snap.valid_until.isoformat() if snap.valid_until else None}


def _cameras(store, config) -> dict:
    registry = getattr(store, "registry", None)
    if registry is None:
        known = [c for c in (config.cameras if config is not None else ()) if c.enabled]
        return {"configured": len(known) if config is not None else None, "down": None,
                "reason": "The camera system is not running."}
    workers = list(registry.workers.values())
    return {"configured": len(workers),
            "down": sum(1 for w in workers if w.status != "ok"),
            "reason": None}


def _relay(config) -> dict | None:
    if config is None or not config.remote.enabled or not config.remote.public_url:
        return None
    from vg.remote import channel, gateway

    try:
        if not gateway.SITE_KEY_PATH.exists():
            return None
        fingerprint = channel.SiteKey.load_or_create(gateway.SITE_KEY_PATH).fingerprint
    except (OSError, ValueError):
        return None
    return {"url": config.remote.public_url, "fingerprint": fingerprint}


def build_report(store, config) -> dict:
    """The body of one report. `store` is the mounted store, `config` the engine's."""
    name = getattr(store, "_site_name", None)
    site_name = name() if callable(name) else (config.site_name if config is not None else "")
    snap = _snapshot(store)
    return {
        "v": 1,
        "site_name": site_name or "",
        "serial": getattr(snap, "serial", None),
        "version": _version(),
        "licence": _licence(snap),
        "cameras": _cameras(store, config),
        "relay": _relay(config),
    }


# ---------------------------------------------------------------------------
# the state System Health shows
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WebsiteState:
    state: str                              # not_set | connected | cannot_reach | rejected
    directory: str | None = None
    reason: str | None = None
    since: datetime | None = None           # when this state began, by the box's clock
    last_ok_at: datetime | None = None      # the last report the directory accepted


NOT_SET_STATE = WebsiteState(NOT_SET)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the secret to another address. Refuse it."""

    def redirect_request(self, *args, **kwargs):
        return None


def post(url: str, secret: str, body: dict, timeout: float = TIMEOUT_S) -> int:
    """POST the report. Returns the status; network failures raise `URLError`/`OSError`."""
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {secret}",
                 "Content-Type": "application/json",
                 "User-Agent": "VisionGuard box report"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as answer:
            answer.read(1024)
            return answer.status
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code


class Reporter:
    """Posts the report every `every_s` seconds on a daemon thread."""

    def __init__(self, link: Link, build: Callable[[], dict], every_s: float = 60.0,
                 sender: Callable[[str, str, dict], int] = post,
                 clock: Callable[[], float] = time.time,
                 supabase_sender: Callable[[Link, dict], tuple[int, str | None]] | None = None,
                 ) -> None:
        self._link = link
        self._supabase_send = supabase_sender
        self._build = build
        self._every = every_s
        self._send = sender
        self._clock = clock
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._state = WebsiteState(
            CANNOT_REACH, link.url, "The first report has not been sent yet.", self._now())

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self._clock(), tz=timezone.utc)

    # -- state -------------------------------------------------------------

    def state(self) -> WebsiteState:
        with self._lock:
            return self._state

    def _set(self, state: str, reason: str | None) -> None:
        with self._lock:
            old = self._state
            now = self._now()
            same = old.state == state
            self._state = WebsiteState(
                state, self._link.url, reason,
                old.since if same and old.since else now,
                now if state == CONNECTED else old.last_ok_at)

    # -- one report --------------------------------------------------------

    def report_once(self) -> WebsiteState:
        """Build, send, record. Never raises."""
        try:
            body = self._build()
        except Exception as exc:  # noqa: BLE001 - a broken report is a state
            log.warning("website report could not be built: %s", type(exc).__name__)
            self._set(CANNOT_REACH, f"The report could not be built ({type(exc).__name__}).")
            return self.state()
        try:
            message = None
            if self._link.kind == "vgs1":
                send = self._supabase_send
                if send is None:
                    from vg.remote import supabase_link
                    send = supabase_link.post_report
                status, message = send(self._link, body)
            else:
                status = self._send(self._link.url + "/report", self._link.secret, body)
        except urllib.error.URLError as exc:
            self._set(CANNOT_REACH, f"The website cannot be reached ({_why(exc)}).")
        except (TimeoutError, OSError) as exc:
            self._set(CANNOT_REACH, f"The website cannot be reached ({_why(exc)}).")
        except Exception as exc:  # noqa: BLE001
            self._set(CANNOT_REACH, f"The report failed ({type(exc).__name__}).")
        else:
            if 200 <= status < 300:
                self._set(CONNECTED, None)
            elif status in (401, 403) and self._link.kind == "vgs1":
                self._set(REJECTED, message or "The website no longer accepts this link code.")
            elif 400 <= status < 500 and message:
                # Supabase said why in a plain sentence (a wrong secret, a
                # field that should not be there): that sentence is the reason.
                self._set(CANNOT_REACH, message)
            elif status == 401:
                self._set(REJECTED, "The website no longer accepts this link code.")
            elif status == 400:
                self._set(CANNOT_REACH, "The website did not accept the report (400).")
            else:
                self._set(CANNOT_REACH, f"The website answered {status}.")
        return self.state()

    # -- the thread --------------------------------------------------------

    def start(self, delay: float = 0.0) -> None:
        """Begin the loop; the first report goes out after `delay` seconds."""
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(delay,),
                                        name="website-report", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()                     # a daemon: the process never waits for it

    def _run(self, wait: float) -> None:
        while not self._stop.wait(wait):
            result = self.report_once()
            wait = max(self._every, REJECTED_EVERY_S) if result.state == REJECTED else self._every


def _why(exc: BaseException) -> str:
    reason = getattr(exc, "reason", None) or exc
    text = str(reason).strip() or type(reason).__name__
    return text[:120]


# ---------------------------------------------------------------------------
# the saved link and its Reporter
# ---------------------------------------------------------------------------

class UsedTickets:
    """Ticket ids seen in the last `ttl` seconds: a ticket works once."""

    def __init__(self, ttl: float = 120.0, clock: Callable[[], float] = time.time) -> None:
        self._ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}

    def claim(self, ticket_id: str) -> bool:
        """True the first time, False if this id was used within the window."""
        now = self._clock()
        with self._lock:
            self._seen = {i: t for i, t in self._seen.items() if now - t < self._ttl}
            if ticket_id in self._seen:
                return False
            self._seen[ticket_id] = now
            return True


class WebsiteLink:
    """The box's one link to the website: saved code, Reporter, used tickets."""

    def __init__(self, settings, build: Callable[[], dict], every_s: float = 60.0,
                 sender: Callable[[str, str, dict], int] = post,
                 supabase_sender: Callable[[Link, dict], tuple[int, str | None]] | None = None,
                 jwks_fetch: Callable[[str, str], dict] | None = None) -> None:
        self._settings = settings           # a SiteSettingsStore, or None
        self._build = build
        self._every = every_s
        self._sender = sender
        self._supabase_sender = supabase_sender
        self._jwks_fetch = jwks_fetch
        self._lock = threading.Lock()
        self._link: Link | None = None
        self._reporter: Reporter | None = None
        #: Supabase's public signing keys, for a `vgs1.` link only (spec 035).
        self.jwks = None
        #: Set when a saved row exists but cannot be read: said, not hidden.
        self.problem: str | None = None
        self.used = UsedTickets()
        self._load()

    @property
    def available(self) -> bool:
        return self._settings is not None

    def _load(self) -> None:
        if self._settings is None:
            return
        try:
            saved = self._settings.get_private(SETTING_KEY)
            if saved:
                raw = json.loads(saved)
                self._link = Link(raw["url"], raw["site"], raw["secret"], raw["key"],
                                  raw.get("kind", "vgl1"))
                self.jwks = self._make_jwks(self._link)
        except Exception:  # noqa: BLE001 - an unreadable row is "not set", said by the row
            log.exception("the website link could not be read")
            self._link = None
            self.problem = "The saved link code cannot be read. Paste it again."


    def _make_jwks(self, link: Link):
        if link.kind != "vgs1":
            return None
        from vg.remote import supabase_link

        extra = {"fetch": self._jwks_fetch} if self._jwks_fetch is not None else {}
        return supabase_link.JwksStore(link, self._settings, **extra)

    def link(self) -> Link | None:
        with self._lock:
            return self._link

    def state(self) -> WebsiteState:
        with self._lock:
            reporter, link = self._reporter, self._link
        if link is None:
            if self.problem:
                return WebsiteState(CANNOT_REACH, None, self.problem, None)
            return NOT_SET_STATE
        if reporter is None:
            return WebsiteState(CANNOT_REACH, link.url, "Reporting has not started.", None)
        return reporter.state()

    def start(self) -> None:
        """Begin reporting if a link is saved. Safe to call twice."""
        with self._lock:
            if self._link is None or self._reporter is not None:
                return
            self._reporter = Reporter(self._link, self._build, self._every, self._sender,
                                      supabase_sender=self._supabase_sender)
            reporter, jwks = self._reporter, self.jwks
        reporter.start()
        if jwks is not None:
            jwks.start()

    def stop(self) -> None:
        with self._lock:
            reporter, self._reporter = self._reporter, None
            jwks = self.jwks
        if reporter is not None:
            reporter.stop()
        if jwks is not None:
            jwks.stop()

    def save(self, link: Link, before: Callable[[], None]) -> WebsiteState:
        """Keep a new link and report at once. `before` (the audit) runs first."""
        before()
        self.stop()
        self._settings.put_private(SETTING_KEY, link.to_json())
        self.problem = None
        with self._lock:
            self._link = link
            self.jwks = self._make_jwks(link)
            self._reporter = Reporter(link, self._build, self._every, self._sender,
                                      supabase_sender=self._supabase_sender)
            reporter, jwks = self._reporter, self.jwks
        if jwks is not None:
            jwks.start()                     # the keys, in the background: never holds the answer up
        reporter.report_once()               # the answer to the admin is the real one
        reporter.start(delay=self._every)
        return reporter.state()

    def forget(self, before: Callable[[], None]) -> WebsiteState:
        before()
        self.stop()
        self._settings.delete_private(SETTING_KEY)
        with self._lock:
            jwks, self.jwks = self.jwks, None
            self._link = None
        if jwks is not None:
            jwks.stop()
        try:
            self._settings.delete_private("supabase_jwks")
        except Exception:  # noqa: BLE001 - a stale key cache is harmless (it is per project address)
            pass
        return NOT_SET_STATE
