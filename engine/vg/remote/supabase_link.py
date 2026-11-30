"""The Supabase side of the website link (spec 035, contracts/supabase.md).

Three small things, all outbound-only and none of them allowed to hold up or
break the box (AGENTS rules 7 and 9):

* `parse_code` - the `vgs1.` link code. Same shape as spec 033's `vgl1.`, but
  `key` is the project's *publishable* key (a plain string, sent in the
  `apikey` header only; it is not a JWT and never goes in `Authorization`).
* `JwksStore` - Supabase's public signing keys, kept in the settings store so
  token checks work with no internet. Refreshed in a background thread at
  start and once a day, and once (at most every `MIN_GAP_S`) when a token
  names a key id nobody knows - a rotation. A refresh never raises and a
  request never waits for one longer than `WAIT_S`.
* `post_report` - the status report as a Supabase function call.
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

from vg.remote import jwt_check
from vg.remote.report import BadCode, Link, _local, _NoRedirect

log = logging.getLogger(__name__)

CODE_PREFIX = "vgs1."
KIND = "vgs1"
JWKS_SETTING = "supabase_jwks"
JWKS_PATH = "/auth/v1/.well-known/jwks.json"
TIMEOUT_S = 10.0
#: The longest a sign-in waits for a key refresh.
WAIT_S = 5.0
REFRESH_EVERY_S = 86400.0
#: An unknown key id may trigger a refresh at most this often, so a stream of
#: made-up tokens cannot turn the box into a request cannon.
MIN_GAP_S = 30.0
MAX_REPLY = 65536


# ---------------------------------------------------------------------------
# the link code
# ---------------------------------------------------------------------------

def parse_code(code: str) -> Link:
    """`vgs1.` + base64url(JSON). Raises `BadCode` for anything else."""
    text = (code or "").strip()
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
    if len(site) > 64 or len(secret) > 256 or len(key) > 256:
        raise BadCode("That is not a link code")
    # The key goes into a header: plain visible characters only.
    if not re.fullmatch(r"[A-Za-z0-9_\-.]+", key):
        raise BadCode("That is not a link code")
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    secure = parts.scheme == "https" or (parts.scheme == "http" and _local(host))
    if (not secure or not host or parts.query or parts.fragment
            or parts.username or parts.password or parts.path not in ("", "/")):
        raise BadCode("That is not a link code")
    return Link(url=url.rstrip("/"), site=site, secret=secret, key=key, kind=KIND)


# ---------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------

def post_report(link: Link, body: dict, timeout: float = TIMEOUT_S) -> tuple[int, str | None]:
    """Call the `report` function. Returns `(status, message)`.

    `message` is the plain sentence Supabase gave for a refusal (a 4xx with a
    JSON `message`), else None. Network failures raise `URLError`/`OSError`.
    Redirects are not followed: one would carry the secret to another address.
    """
    request = urllib.request.Request(
        link.url + "/rest/v1/rpc/report",
        data=json.dumps({"p_site": link.site, "p_secret": link.secret,
                         "p_body": body}).encode("utf-8"),
        method="POST",
        headers={"apikey": link.key, "Content-Type": "application/json",
                 "User-Agent": "VisionGuard box report"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as answer:
            answer.read(1024)
            return answer.status, None
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read(4096)
        except OSError:
            raw = b""
        exc.close()
        return exc.code, _message(raw)


def _message(raw: bytes) -> str | None:
    try:
        found = json.loads(raw).get("message")
    except (ValueError, AttributeError):
        return None
    if isinstance(found, str) and found.strip():
        return " ".join(found.split())[:200]
    return None


# ---------------------------------------------------------------------------
# the public signing keys
# ---------------------------------------------------------------------------

def fetch_jwks(url: str, key: str, timeout: float = WAIT_S) -> dict:
    """GET the JWKS. Raises on any failure; the caller turns that into a state."""
    request = urllib.request.Request(
        url + JWKS_PATH, headers={"apikey": key, "Accept": "application/json",
                                  "User-Agent": "VisionGuard box keys"})
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(request, timeout=timeout) as answer:
        data = json.loads(answer.read(MAX_REPLY))
    if not isinstance(data, dict) or not isinstance(data.get("keys"), list):
        raise ValueError("the key list is not a JWKS")
    return data


class JwksStore:
    """The project's public signing keys, by key id, kept across restarts."""

    def __init__(self, link: Link, settings, *,
                 fetch: Callable[[str, str], dict] = fetch_jwks,
                 clock: Callable[[], float] = time.time,
                 every_s: float = REFRESH_EVERY_S, min_gap_s: float = MIN_GAP_S) -> None:
        self._url, self._apikey = link.url, link.key
        self._settings = settings
        self._fetch = fetch
        self._clock = clock
        self._every = every_s
        self._gap = min_gap_s
        self._lock = threading.Lock()          # the key table
        self._busy = threading.Lock()          # one refresh at a time
        self._keys: dict[str, object] = {}
        self._last_attempt: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        #: Why the last refresh failed, or None. For System Health, never logged with a key.
        self.problem: str | None = None
        self._load()

    # -- cache -------------------------------------------------------------

    def _load(self) -> None:
        if self._settings is None:
            return
        try:
            saved = self._settings.get_private(JWKS_SETTING)
            if saved:
                raw = json.loads(saved)
                if raw.get("url") == self._url:        # another project's keys are not ours
                    self._keys = self._parse(raw.get("keys"))
        except Exception:  # noqa: BLE001 - an unreadable cache is an empty cache
            log.warning("the saved signing keys could not be read")
            self._keys = {}

    @staticmethod
    def _parse(entries) -> dict[str, object]:
        found: dict[str, object] = {}
        for jwk in entries if isinstance(entries, list) else ():
            try:
                kid = jwk["kid"]
                if isinstance(kid, str) and kid:
                    found[kid] = jwt_check.public_key_from_jwk(jwk)
            except (KeyError, TypeError, ValueError):
                continue                               # one bad key does not lose the rest
        return found

    def kids(self) -> list[str]:
        with self._lock:
            return sorted(self._keys)

    # -- lookup ------------------------------------------------------------

    def key_for(self, kid: str):
        """The public key for `kid`. An unknown id refreshes once (bounded)."""
        with self._lock:
            found = self._keys.get(kid)
        if found is not None:
            return found
        now = self._clock()
        if self._last_attempt is None or now - self._last_attempt >= self._gap:
            self.refresh_waiting()
            with self._lock:
                return self._keys.get(kid)
        return None

    # -- refresh -----------------------------------------------------------

    def refresh(self) -> bool:
        """Fetch and keep the keys. Never raises. True when new keys were stored."""
        if not self._busy.acquire(blocking=False):
            return False                               # another refresh is under way
        try:
            self._last_attempt = self._clock()
            try:
                data = self._fetch(self._url, self._apikey)
                keys = self._parse(data.get("keys"))
                if not keys:
                    raise ValueError("the key list holds no usable key")
            except Exception as exc:  # noqa: BLE001 - say it, keep the old keys
                self.problem = f"The signing keys could not be fetched ({_why(exc)})."
                log.warning("signing keys refresh failed: %s", type(exc).__name__)
                return False
            with self._lock:
                self._keys = keys
            self.problem = None
            if self._settings is not None:
                try:
                    self._settings.put_private(JWKS_SETTING, json.dumps(
                        {"url": self._url, "keys": data["keys"]}))
                except Exception:  # noqa: BLE001 - the memory copy still works
                    log.warning("the signing keys could not be saved")
            return True
        finally:
            self._busy.release()

    def refresh_waiting(self, wait: float = WAIT_S) -> None:
        """Refresh on a helper thread and wait at most `wait` seconds for it."""
        worker = threading.Thread(target=self.refresh, name="jwks-refresh", daemon=True)
        worker.start()
        worker.join(wait)

    # -- the thread --------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="jwks-keeper", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        wait = 0.0
        while not self._stop.wait(wait):
            self.refresh()
            wait = self._every


def _why(exc: BaseException) -> str:
    reason = getattr(exc, "reason", None) or exc
    return (str(reason).strip() or type(reason).__name__)[:120]


__all__ = ["CODE_PREFIX", "KIND", "JWKS_SETTING", "JwksStore",
           "parse_code", "post_report", "fetch_jwks"]
