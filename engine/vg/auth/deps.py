"""Who is asking, and are they allowed. Deny by default.

The rule P2 sets: **every endpoint except `/healthz` returns 401 to an
unauthenticated caller.** Not "every endpoint we remembered to decorate" —
that is the same rule stated as a hope, and the one endpoint somebody forgets
is the one that leaks. So the check runs in middleware, over everything, and
the allowlist of public paths is short enough to read in one glance.

**Two ways to present a token, for one unavoidable reason.**

    Authorization: Bearer <token>    every normal API call
    vg_session cookie                the MJPEG camera streams

A camera stream is consumed by `<img src="/cameras/x/stream">`. A browser
cannot attach an Authorization header to an image tag, so a header-only design
would leave every live view either broken or public. The cookie is
HttpOnly + SameSite=Strict so page scripts cannot read it and another site
cannot ride it.

**Roles are checked on the server, always.** The console used to keep the role
in `localStorage`, where the user could edit it. Whatever the front end thinks
it is has no bearing on what the engine allows.
"""

from __future__ import annotations

import logging
import re
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from vg.auth.store import User

log = logging.getLogger(__name__)

#: The name of the session cookie. HttpOnly, so JavaScript cannot read it.
COOKIE_NAME = "vg_session"

#: Paths reachable without signing in. Deliberately tiny.
#:
#: `/healthz` is the liveness probe: a load balancer cannot authenticate, and
#: it must be able to tell a running engine from a dead one. It returns
#: nothing about the site.
#:
#: `/auth/login` is how a token is obtained, so requiring one is circular.
#: So are `/auth/forgot` and `/auth/reset`, for somebody who cannot sign in.
#:
#: There is no open sign-up any more (spec 038): an account is made by a manager
#: through `POST /users`, which is admin-only by path.
PUBLIC_PATHS: frozenset[str] = frozenset({
    "/healthz",
    "/auth/login",
    # Opening this site from the website (spec 033): a signed ticket in the
    # body is the only credential. It never takes a password, and the dev
    # sign-in does not apply to it.
    "/auth/website",
    # Google / GitHub (spec 047): starts a trip to the website. Signs nobody in.
    "/auth/website/start",
    # First-start setup (spec 038): whether the box still needs its first
    # administrator, and making that one account. The second refuses (409)
    # the moment any account exists, and never works through the relay.
    "/setup",
    "/setup/first-admin",
    # Forgot password (spec 043): asking for a code, and using it. Neither
    # signs anybody in. Both are counted and answered the same whether or not
    # the account exists; the code, not a session, is the credential.
    "/auth/forgot",
    "/auth/reset",
    "/auth/reset/check",
})

#: Prefixes that are public. Kept separate from exact paths so a new route
#: cannot become public by accident through a loose prefix match.
PUBLIC_PREFIXES: tuple[str, ...] = ()


def is_public(path: str) -> bool:
    """Is this path reachable without a session?

    Exact match first. A trailing slash is normalised because FastAPI will
    happily route `/healthz/` to the same endpoint, and a check that misses
    that is a check with a hole in it.
    """
    normalised = path.rstrip("/") or "/"
    if normalised in PUBLIC_PATHS or path in PUBLIC_PATHS:
        return True
    return any(normalised.startswith(prefix) for prefix in PUBLIC_PREFIXES)


#: Path prefixes where **every** method is administrator-only.
#:
#: Enrolment writes a face into the gallery, which is the act that decides who
#: the system is able to name. Sources decide what it watches at all. The
#: constitution names both as admin-only, and neither is an IT-support task.
#:
#: Spec 022 (P14-FR-110) moved the register, the groups and the directory up
#: here: who came, and who is enrolled, is personal data, and an IT account
#: keeps the system running without needing to read it.
ADMIN_PREFIXES: tuple[str, ...] = (
    "/enrolment",
    "/sources",
    "/users",
    "/attendance",
    "/groups",
    "/people",
    # Settings > Parents: parents' names, children and phone numbers, so the
    # reads are a Manager's too (the rest of /settings is readable by both).
    "/settings/parents",
    # The pickup log's CSV carries children's and adults' names for a whole
    # day: a Manager's export (spec 038 slice 3). Reading the log itself, and
    # the teacher's check, stay open to both roles.
    "/pickups/export",
    # The incidents CSV (spec 038 slice 4): a Manager's export. Reading the
    # list and acknowledging stay open to both roles.
    "/incidents/export",
    # Insights and the daily and weekly reports (slice 5): a Manager's, every
    # method. The reports carry children's and staff names.
    "/insights",
    "/reports",
    # Track a person answers with names, and v2 no longer offers it in the
    # navigation. Left open, an IT account could read names here.
    "/track",
    "/tracking",
    # The site link (spec 020) is how an app is paired with this site. Not a
    # secret - without an account it opens only the sign-in page - but handing
    # it out is an administrator's decision.
    "/remote",
    # A Teacher (role "it") sees Home, Rooms, Danger areas, Pickup and
    # Cameras. System health, the audit log, alert-delivery settings and the
    # two office tools below are a manager's (spec 038). `/system/capabilities`
    # and `/settings/school` stay open: every page needs them to say what is
    # running and what the nursery is called.
    "/system/health",
    "/audit",
    "/settings/alerts",
    "/path",
    "/count",
)

#: Prefixes where reading is fine but changing anything is administrator-only.
#: An operator may look at the cameras and the zones; rearranging them is a
#: configuration change.
#:
#: `/people` used to be here (reads open, writes admin). Spec 022 reversed
#: that: the directory is now admin-only for every method, so it moved to
#: ADMIN_PREFIXES. Removing somebody still takes an administrator, as before.
ADMIN_WRITE_PREFIXES: tuple[str, ...] = (
    "/cameras",
    # Renaming or deleting a saved recording (8 Dec 2026). Watching is open.
    "/recordings",
    "/zones",
    # Drawing, editing and removing a work station is a setup change like a
    # zone. Reading is open; acknowledging an absence is the one narrow write
    # below, in OPERATOR_WRITE_PATTERNS.
    "/stations",
    # Rooms (spec 038): drawing, pausing and measuring a room is setup. The
    # teacher's own number is the one narrow write, in OPERATOR_WRITE_PATTERNS.
    "/rooms",
    # Pickup (spec 038 slice 3): reading is open to both roles; the one
    # narrow write a Teacher makes is the check, in OPERATOR_WRITE_PATTERNS.
    "/pickups",
    # Incidents (slice 4): reading is open to both roles (a Teacher sees today
    # only, decided in the handler). The note is a Manager's by this prefix;
    # the acknowledgement is the one narrow write a Teacher makes, below.
    "/incidents",
    # A guard has to read the vehicle register to do their job — that is the
    # whole point of the gate log. A guard must not be able to un-blacklist a
    # car. One line decides both.
    "/vehicles",
    # Reading the school profile and the alert settings is anybody's job - a
    # guard should be able to see who is told about a knife, and the delivery
    # log. Changing who is told, or sending a test to somebody's phone, is an
    # administrator's (spec 013, P9-FR-032). Acknowledging a Home item lives
    # under /attention, which no prefix here touches.
    "/settings",
    # The box's plan (spec 028). Everybody may read it — IT is told what is
    # paused and why — but only an administrator pastes a key.
    "/licence",
)

#: Narrower than `ADMIN_WRITE_PREFIXES`, and checked first.
#:
#: **The only writes on this system a guard may make.** Everything under
#: `/vehicles` is administrator-only to write, which is right for the register
#: — a guard must not be able to un-blacklist a car. But clearing an alert is
#: not changing the register: it is the person on duty saying "I have dealt
#: with this", which is the entire purpose of an alert that waits for a human.
#: Requiring an administrator would mean alerts pile up all shift at a gate
#: staffed by guards, and an alert nobody can clear stops being read.
#:
#: The dismissal is audited and names the account, so "a guard did this" is
#: recoverable. What a guard still cannot do is act on the alert: registering
#: a car or renewing a permit are register writes and stay admin-only.
#:
#: Keep this list tiny, and never widen a prefix here to cover a sibling.
OPERATOR_WRITE_PREFIXES: tuple[str, ...] = (
    "/vehicles/alerts",
)

#: Same idea as `OPERATOR_WRITE_PREFIXES`, for a path with an id in the middle.
#: Starting and stopping a recording is something the person on duty does; it
#: is audited under their account name. POST and DELETE only, and anchored, so `/cameras/x/recording/y`
#: or `/cameras/x` (a setup change) never matches (spec 022, P14-FR-110).
OPERATOR_WRITE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/cameras/[^/]+/recording(/pause|/resume)?/?$"),
    # "This car has gone": the person on duty saying what they can see, not a
    # change to the register. POST only, anchored (spec 024).
    re.compile(r"^/vehicles/visits/[^/]+/gone/?$"),
    # "I have seen this empty-station alert." Anchored, so `/stations/x` (a
    # setup change) and `/stations/x/acknowledge/extra` never match (spec 025).
    re.compile(r"^/stations/[^/]+/acknowledge/?$"),
    # "There are 9 children in here": the teacher's own count, a number and
    # who typed it. Anchored, so `/rooms/x` and `/rooms/x/count/y` never match.
    re.compile(r"^/rooms/[^/]+/count/?$"),
    # "I looked, and I checked this pickup": a teacher's own check of a row
    # that was not sure or not authorised. POST only, anchored, so
    # `/pickups/x` and `/pickups/x/check/extra` never match (spec 038).
    re.compile(r"^/pickups/[^/]+/check/?$"),
    # "I have seen this incident." The id holds colons and digits, never a
    # slash. POST only, anchored, so `/incidents/x/note` never matches.
    re.compile(r"^/incidents/[^/]+/ack/?$"),
)

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def requires_admin(method: str, path: str) -> bool:
    """Does this request need an administrator?

    Decided from the path, in one place, rather than from a decorator on each
    endpoint. A decorator is the same rule written as a hope: the endpoint
    somebody forgets is the one that lets an IT account enrol a face, and
    nothing about the code would look wrong.

    The cost is that a new endpoint under one of these prefixes is admin-only
    by default. That is the right way round: a new enrolment endpoint being
    accidentally locked is a bug report, and a new one being accidentally open
    is an incident.
    """
    normalised = path.rstrip("/") or "/"
    if any(normalised == p or normalised.startswith(p + "/")
           for p in ADMIN_PREFIXES):
        return True
    if method.upper() in SAFE_METHODS:
        return False
    # Checked BEFORE the admin-write rule, so the narrower prefix wins. The
    # order is the whole mechanism: `/vehicles/alerts/...` also matches
    # `/vehicles`, and testing the broader rule first would make this
    # unreachable while still looking correct.
    if any(normalised == p or normalised.startswith(p + "/")
           for p in OPERATOR_WRITE_PREFIXES):
        return False
    if method.upper() in ("POST", "DELETE") and any(
            pattern.match(normalised) for pattern in OPERATOR_WRITE_PATTERNS):
        return False
    return any(normalised == p or normalised.startswith(p + "/")
               for p in ADMIN_WRITE_PREFIXES)


#: Developer commands (spec 032). Not a user's path at all: the developer
#: console on the owner's PC signs each command (`vg/developer/signing.py`),
#: and the middleware checks that signature here instead of a session. A user
#: token never opens one; a developer signature never opens anything else.
DEVELOPER_PREFIX = "/developer"

#: The one developer path that needs no signature: it answers only the box's
#: serial and clock, which the console needs before it can sign anything.
DEVELOPER_OPEN: frozenset[str] = frozenset({"/developer/whoami"})


def is_developer_path(path: str) -> bool:
    normalised = path.rstrip("/") or "/"
    return normalised == DEVELOPER_PREFIX or normalised.startswith(DEVELOPER_PREFIX + "/")


def developer_token_from(request: Request) -> str | None:
    """The signed command, from `Authorization` only: the one header that
    crosses the relay. Never from a cookie."""
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        if token.startswith("vgd_"):
            return token
    return None


def token_from(request: Request) -> str | None:
    """The bearer token, from the header or the stream cookie."""
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        if token.startswith("vgd_"):
            return None             # a developer command is never a user session
        if token:
            return token
    return request.cookies.get(COOKIE_NAME)


def user_from(request: Request) -> User | None:
    """Resolve the caller, or None. Never raises."""
    # The owner's in-memory sessions (spec 035): no row anywhere, see auth/hidden.py.
    hidden = getattr(request.app.state, "hidden_sessions", None)
    if hidden is not None:
        found = hidden.user_for_token(token_from(request))
        if found is not None:
            return found
    store = getattr(request.app.state, "users", None)
    if store is None:
        return None
    try:
        return store.user_for_token(token_from(request))
    except Exception:
        # A broken session table must not turn every request into a 500. It
        # turns them into 401s, which is the safe direction to fail.
        log.exception("session lookup failed")
        return None


# ---------------------------------------------------------------------------
# dependencies
# ---------------------------------------------------------------------------

def current_user(request: Request) -> User:
    """The signed-in user, or 401.

    Reads what the middleware already resolved rather than looking the token
    up a second time — one database read per request, not two.
    """
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to use this.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    """Admin only.

    Enrolment and camera changes live behind this. Enrolment writes a face
    into the gallery, which is the act that decides who the system can name;
    camera changes decide what it watches at all. Neither is an IT-support
    task, and the constitution names both as admin-only.

    403, not 404: the caller is authenticated, so hiding the endpoint's
    existence buys nothing and an honest refusal is easier to support.
    """
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This needs an administrator account.",
        )
    return user


CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
