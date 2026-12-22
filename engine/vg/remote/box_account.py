"""A website account used at the box itself (spec 049): its password, and a new one.

An account made on vision-guard.org has its password there and nowhere else. So the
box asks: "is this the password" through the Edge Function `box-mail` (which holds
the right to ask, and counts the tries), and "is this the emailed code" and "this is
the new password" straight from the accounts service, where the code itself is the proof.

Nothing here is logged or kept on disk. Between "the code is right" and "here is the
new password" the proof is held in memory for ten minutes at most.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import threading
import time
import urllib.error
import urllib.request

from vg.auth.passwords import WeakPassword
from vg.auth.store import email_key
from vg.remote import box_mail
from vg.remote.report import Link, _NoRedirect

TIMEOUT_S = 12.0
HOLD_S = 600.0
#: More people than this resetting at once on one box is not people.
MAX_HELD = 50
#: Wrong codes for one email in ten minutes, from any device.
MAX_WRONG = 5
#: A call that broke half way is no answer either (HTTPException is not an OSError).
NO_ANSWER = (OSError, ValueError, http.client.HTTPException)


class Unreachable(Exception):
    """The website did not answer, or not with an answer we can use."""


class TooMany(Exception):
    """The website says to wait."""


def _accounts(link: Link, method: str, path: str, body: dict,
              token: str | None = None) -> tuple[int, dict]:
    """One call to the accounts service. An HTTP error is an answer; no answer raises OSError."""
    headers = {"apikey": link.key, "Content-Type": "application/json",
               "User-Agent": "VisionGuard box account"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(link.url + "/auth/v1" + path, method=method,
                                     data=json.dumps(body).encode("utf-8"), headers=headers)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_S) as answer:
            status, raw = answer.status, answer.read(32768)
    except urllib.error.HTTPError as exc:
        with exc:
            status, raw = exc.code, exc.read(4096)
    try:
        found = json.loads(raw or b"{}")
    except ValueError:
        found = {}
    return status, found if isinstance(found, dict) else {}


def _proof(link: Link, email: str, code: str) -> bytes:
    return hashlib.sha256("\n".join((link.url, email.strip().lower(), code)).encode()).digest()


class BoxAccounts:
    def __init__(self, call=_accounts, function=box_mail._call, clock=time.monotonic) -> None:
        self._call, self._function, self._clock = call, function, clock
        self._lock = threading.Lock()
        self._wrong: dict[str, list[float]] = {}            # email -> when
        self._held: dict[bytes, tuple[str, float]] = {}     # proof -> access token, until

    def sign_in(self, link: Link, email: str, password: str) -> str | None:
        """An access token when this is the account's password, else None."""
        if len(email) > 254 or len(password.encode("utf-8", "replace")) > 512:
            return None                 # longer than any account has: wrong, not "no answer"
        try:
            status, found = self._function(
                link, {"site": link.site, "secret": link.secret, "kind": "signin",
                       "to": email.strip(), "password": password}, TIMEOUT_S)
        except NO_ANSWER as exc:
            raise Unreachable(type(exc).__name__) from None
        if status == 429:
            raise TooMany
        if status != 200:
            raise Unreachable(f"answered {status}")
        token = found.get("token")
        return token if isinstance(token, str) and token else None

    def check(self, link: Link, email: str, code: str) -> bool:
        """Is this the emailed code? The website spends it here, so the proof is held."""
        return self._token(link, email, code) is not None

    def set_password(self, link: Link, email: str, code: str, password: str, before) -> bool:
        """The new password. False when the code is not right. `before` is the audit entry."""
        token = self._token(link, email, code)
        if token is None:
            return False
        before()
        status, found = self._ask(link, "PUT", "/user", {"password": password}, token)
        # "The same password as before" leaves the account with the password they typed.
        if status != 200 and found.get("error_code") != "same_password":
            if status in (401, 403):
                self._forget(link, email, code)
                return False
            if status == 422:           # too common, or too long for the website
                raise WeakPassword("That password cannot be used. Choose a different one.")
            raise Unreachable(f"answered {status}")
        self._forget(link, email, code)
        try:        # signed out everywhere, as a reset on the box does
            self._ask(link, "POST", "/logout?scope=global", {}, token)
        except (Unreachable, TooMany):
            pass
        return True

    def _token(self, link: Link, email: str, code: str) -> str | None:
        proof = _proof(link, email, code)
        with self._lock:
            now = self._clock()
            self._held = {k: v for k, v in self._held.items() if v[1] > now}
            for known, (token, _) in self._held.items():
                if hmac.compare_digest(known, proof):
                    return token
            if len(self._held) >= MAX_HELD:
                raise TooMany
        if not (code.isascii() and code.isdigit() and 6 <= len(code) <= 10):
            return None
        # Counted before it is asked, so many devices at once cannot pass the limit.
        key = email_key(email)
        with self._lock:
            self._wrong = {k: kept for k, v in self._wrong.items()
                           if (kept := [t for t in v if t > now - HOLD_S])}
            tries = self._wrong.setdefault(key, [])
            if len(tries) >= MAX_WRONG:
                raise TooMany
            tries.append(now)
        status, found = self._ask(link, "POST", "/verify",
                                  {"type": "recovery", "email": email.strip(), "token": code})
        if status >= 500:
            raise Unreachable(f"answered {status}")
        token = found.get("access_token")
        if status != 200 or not isinstance(token, str) or not token:
            return None
        with self._lock:
            self._wrong.pop(key, None)
            self._held[proof] = (token, self._clock() + HOLD_S)
        return token

    def _forget(self, link: Link, email: str, code: str) -> None:
        with self._lock:
            self._held.pop(_proof(link, email, code), None)

    def _ask(self, link: Link, method: str, path: str, body: dict,
             token: str | None = None) -> tuple[int, dict]:
        try:
            status, found = self._call(link, method, path, body, token)
        except NO_ANSWER as exc:
            raise Unreachable(type(exc).__name__) from None
        if status == 429:
            raise TooMany
        return status, found
