"""Is the site reachable through the relay? (spec 020, P10-FR-122)

Once a minute, at most, the engine asks its own public address for `/hello`
- through zrok, exactly as a phone would - and checks that the fingerprint
that answers is this site's. That proves the whole path: the relay client is
running, zrok is up, and the listener behind it is ours.

The check runs on a background thread and System Health only reads its last
result, so the page never waits on the internet. It never raises: a broken
relay is a state the page shows, with its reason (AGENTS rules 7 and 8).
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

CHECK_EVERY_S = 60.0
TIMEOUT_S = 5.0


@dataclass(frozen=True)
class RelayState:
    state: str                         # not_set_up | connected | not_connected
    reason: str | None
    checked_at: datetime | None


def fetch_hello(url: str) -> dict:
    """GET <public>/hello the way the apps do (they skip zrok's warning page)."""
    request = urllib.request.Request(url, headers={
        "skip_zrok_interstitial": "1", "User-Agent": "VisionGuard relay check"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
        return json.loads(answer.read())


class RelayProbe:
    def __init__(self, fetch: Callable[[str], dict] = fetch_hello,
                 clock: Callable[[], float] = time.time,
                 background: bool = True) -> None:
        self._fetch = fetch
        self._clock = clock
        self._background = background
        self._lock = threading.Lock()
        self._last: RelayState | None = None
        self._last_at = 0.0
        self._running = False

    def status(self, enabled: bool, public_url: str,
               fingerprint: Callable[[], str | None]) -> RelayState:
        if not enabled:
            return RelayState("not_set_up", "Remote access is switched off.", None)
        if not public_url:
            return RelayState("not_set_up", "No relay address yet.", None)
        with self._lock:
            stale = self._clock() - self._last_at >= CHECK_EVERY_S
            start = stale and not self._running
            if start:
                self._running = True
            last = self._last
        if start:
            if self._background:
                threading.Thread(target=self._check, args=(public_url, fingerprint),
                                 name="relay-probe", daemon=True).start()
            else:
                self._check(public_url, fingerprint)
                with self._lock:
                    last = self._last
        if last is None:
            return RelayState("not_connected", "Not checked yet - checking now.", None)
        return last

    def _check(self, public_url: str, fingerprint: Callable[[], str | None]) -> None:
        now = datetime.fromtimestamp(self._clock(), tz=timezone.utc)
        try:
            ours = fingerprint()
            if ours is None:
                result = RelayState("not_connected",
                                    "The relay listener has not started yet.", now)
            else:
                answer = self._fetch(public_url + "/hello")
                if not isinstance(answer, dict) or answer.get("fp") != ours:
                    result = RelayState(
                        "not_connected",
                        "Something else answers at the relay address - not this site.", now)
                else:
                    result = RelayState("connected", None, now)
        except urllib.error.HTTPError as exc:
            result = RelayState("not_connected",
                                f"The relay answered {exc.code}.", now)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", None) or type(exc).__name__
            result = RelayState("not_connected", f"The relay cannot be reached ({reason}).", now)
        except Exception as exc:  # never let a health check fail the page
            result = RelayState("not_connected", f"The check failed ({type(exc).__name__}).", now)
        with self._lock:
            self._last, self._last_at, self._running = result, self._clock(), False
