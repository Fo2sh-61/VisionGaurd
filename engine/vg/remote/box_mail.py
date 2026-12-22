"""Password emails through the website's sender (spec 046), so no box needs setting up.

The Supabase function `box-mail` holds the one Gmail account. This box shows its
site name and secret and says which fixed email to send; the words are written
there, never here. Outbound only, and nothing here raises: an answer is a reason.
"""

from __future__ import annotations

import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.request

from vg.remote.report import Link, _NoRedirect

log = logging.getLogger(__name__)

PATH = "/functions/v1/box-mail"
READY_TIMEOUT_S = 4.0
SEND_TIMEOUT_S = 30.0
#: How long "it can send" is believed, and "it cannot".
READY_FOR_S, NOT_READY_FOR_S = 600.0, 60.0


def _call(link: Link, body: dict | None, timeout: float) -> tuple[int, dict]:
    request = urllib.request.Request(
        link.url + PATH, method="GET" if body is None else "POST",
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"apikey": link.key, "Content-Type": "application/json",
                 "User-Agent": "VisionGuard box mail"})
    # No redirects: one would carry the secret to another address.
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as answer:
            found = json.loads(answer.read(16384) or b"{}")
            return answer.status, found if isinstance(found, dict) else {}
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, {}


class BoxMail:
    def __init__(self, call=_call, clock=time.monotonic) -> None:
        self._call, self._clock = call, clock
        self._lock = threading.Lock()
        self._seen: tuple[str, bool, float] | None = None      # address, ready, until

    def ready(self, link: Link | None) -> bool:
        """Can the website send for this box right now? Remembered for a while."""
        if link is None or link.kind != "vgs1":
            return False
        with self._lock:
            now = self._clock()
            if self._seen and self._seen[0] == link.url and now < self._seen[2]:
                return self._seen[1]
            try:
                status, found = self._call(link, None, READY_TIMEOUT_S)
                ready = status == 200 and found.get("ready") is True
            except (OSError, ValueError, http.client.HTTPException) as exc:
                log.warning("the website's email sender did not answer (%s)", type(exc).__name__)
                ready = False
            self._seen = (link.url, ready, self._clock() + (READY_FOR_S if ready else NOT_READY_FOR_S))
            return ready

    def send(self, link: Link, to: str, language: str, code: str | None) -> tuple[str | None, bool]:
        """The box's own reset code. With no code the website makes one for its own account
        with this email (spec 049). Why it was not sent, or None; and whether the
        website has such an account."""
        body = {"site": link.site, "secret": link.secret, "to": to, "language": language,
                "kind": "code" if code else "account"}
        if code:
            body["code"] = code
        try:
            status, found = self._call(link, body, SEND_TIMEOUT_S)
        except (OSError, ValueError, http.client.HTTPException) as exc:
            return f"unreachable {type(exc).__name__}", True
        if status != 200:
            return f"website_refused {status}", True
        return None, found.get("sent") is not False
