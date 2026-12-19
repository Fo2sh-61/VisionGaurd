"""The owner's sessions, which leave no row on the site (spec 035, P35-FR-008).

The owner's account opens every site and "the site shows no record of this".
A normal session is a row in `session` pointing at a row in `app_user`, and
that row would show on the Users page. So the owner's session is neither: it
lives in memory here, for at most an hour (the token's own life), and the
account behind it is built per request, like `dev_signin`'s - no `app_user`
row, nothing for the Users list to show, nothing written to disk.

What it does NOT hide: things the owner does while signed in (changing a
setting, dismissing an alert) are audited like anybody's, under the name
"VisionGuard". Only the visit itself - the sign-in - is unrecorded. A restart
of the engine ends these sessions; the owner opens the site again.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256

from vg.auth.store import User

NAME = "VisionGuard"
#: A token is good for an hour, so this never holds more than a few at once;
#: the cap only stops a runaway caller from filling memory.
MAX_SESSIONS = 64


@dataclass(frozen=True)
class HiddenUser(User):
    """The owner's account on a site. A type of its own, so nothing compares ids."""

    @property
    def initials(self) -> str:
        return "VG"


def owner() -> HiddenUser:
    return HiddenUser(id="visionguard-owner", email="owner@visionguard.invalid",
                      name=NAME, role="admin")


class HiddenSessions:
    """In-memory sessions with the same two calls `UserStore` gives a session."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._live: dict[str, tuple[HiddenUser, float]] = {}   # token hash -> (user, expiry)

    def start_session(self, user: HiddenUser, lifetime_s: float = 3600.0,
                      user_agent: str | None = None):
        """A token (returned once) and when it ends - the shape `UserStore` uses."""
        token = secrets.token_urlsafe(32)
        expires = self._clock() + lifetime_s
        with self._lock:
            self._forget_ended()
            while len(self._live) >= MAX_SESSIONS:
                self._live.pop(next(iter(self._live)))         # the oldest
            self._live[sha256(token.encode()).hexdigest()] = (user, expires)
        return token, datetime.fromtimestamp(expires, tz=timezone.utc)

    def user_for_token(self, token: str | None) -> HiddenUser | None:
        if not token:
            return None
        with self._lock:
            found = self._live.get(sha256(token.encode()).hexdigest())
            if found is None:
                return None
            if found[1] <= self._clock():
                self._live.pop(sha256(token.encode()).hexdigest(), None)
                return None
            return found[0]

    def end_session(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._live.pop(sha256(token.encode()).hexdigest(), None)

    def count(self) -> int:
        with self._lock:
            self._forget_ended()
            return len(self._live)

    def _forget_ended(self) -> None:
        now = self._clock()
        self._live = {h: v for h, v in self._live.items() if v[1] > now}
