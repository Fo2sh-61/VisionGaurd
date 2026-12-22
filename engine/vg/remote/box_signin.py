"""Google / GitHub from the box's own sign-in page (spec 047).

Those companies only send people back to vision-guard.org, never to a box, so
the page goes there and is sent back here with the website's access token,
which `/auth/website` checks as it always has. Before leaving, the box itself
tells the website which address is really its own (`signin_open`, with its
secret). An address it does not recognise as its own is refused: otherwise a
request with a made-up address would have somebody's sign-in sent elsewhere.

Outbound only, and nothing here raises: an answer is a reason or None.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable
from urllib.parse import urlsplit

from vg.remote.report import Link, _NoRedirect

log = logging.getLogger(__name__)

PATH = "/rest/v1/rpc/signin_open"
TIMEOUT_S = 8.0
#: Starts allowed in a minute: by one device, and over everybody. Each is one
#: call to the website, and one device must not use up everybody's.
PER_DEVICE, PER_MINUTE = 6, 30
#: Where a box can live: a home network, or a name on it. The database holds the
#: same list (005_box_signin.sql), and so does the website's page (box.js).
_NEAR = re.compile(
    r"localhost|[a-z0-9_-]*[a-z_][a-z0-9_-]*(\.local)?|(127|10)(\.\d{1,3}){3}"
    r"|192\.168(\.\d{1,3}){2}|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2}"
    r"|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d{1,3}){2}", re.ASCII)


def own_names() -> set[str]:
    """Every name and address this machine really has. Never raises."""
    names = {"localhost", "127.0.0.1"}
    try:
        host = socket.gethostname().lower()
        names |= {host, f"{host}.local"}
    except OSError:
        pass
    try:
        import psutil
        for addresses in psutil.net_if_addrs().values():
            for one in addresses:
                try:
                    names.add(str(ipaddress.ip_address(one.address.split("%")[0])))
                except ValueError:
                    pass                                    # a hardware address
    except Exception:  # noqa: BLE001 - then only the names above are known
        log.warning("this box's own addresses could not be read")
    names.discard("")
    return names


def is_own(back: str, app_origin: str, names: set[str]) -> bool:
    """Is `back` this box's own page, or the website's console reached through it?"""
    if len(back) > 200 or not re.fullmatch(r"https?://[a-z0-9._-]+(:[0-9]{1,5})?/[A-Za-z0-9/_.-]*", back):
        return False
    parts = urlsplit(back)
    if f"{parts.scheme}://{parts.netloc}" == app_origin:
        return parts.path in ("/console/", "/app/")
    host = parts.hostname or ""
    return host in names and _NEAR.fullmatch(host) is not None


def _call(link: Link, id_: str, back: str) -> int:
    request = urllib.request.Request(
        link.url + PATH, method="POST",
        data=json.dumps({"p_site": link.site, "p_secret": link.secret,
                         "p_id": id_, "p_back": back}).encode("utf-8"),
        headers={"apikey": link.key, "Content-Type": "application/json",
                 "User-Agent": "VisionGuard box sign-in"})
    # No redirects: one would carry the secret to another address.
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_S) as answer:
            answer.read(256)
            return answer.status
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code


class BoxSignin:
    def __init__(self, call: Callable[[Link, str, str], int] = _call,
                 names: Callable[[], set[str]] = own_names,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._call, self._names, self._clock = call, names, clock
        self._lock = threading.Lock()
        self._started: deque[tuple[float, str]] = deque()

    def works_at(self, host: str, app_origin: str) -> bool:
        """Is a page opened at this `Host` one people can be sent back to?"""
        return is_own(f"http://{host.lower()}/", app_origin, self._names())

    def start(self, link: Link | None, id_: str, back: str, app_origin: str,
              device: str = "") -> str | None:
        """None when the page may leave for the website, else why not:
        `not_linked`, `address`, `too_many`, `offline` or `refused`."""
        if link is None or link.kind != "vgs1":
            return "not_linked"
        if not is_own(back, app_origin, self._names()):
            return "address"
        with self._lock:
            now = self._clock()
            while self._started and self._started[0][0] <= now - 60:
                self._started.popleft()
            if (len(self._started) >= PER_MINUTE
                    or sum(who == device for _, who in self._started) >= PER_DEVICE):
                return "too_many"
            self._started.append((now, device))
        try:
            status = self._call(link, id_, back)
        except (OSError, ValueError) as exc:
            log.warning("the website did not answer a sign-in start (%s)", type(exc).__name__)
            return "offline"
        if status == 200:
            return None
        log.warning("the website refused a sign-in start (%s)", status)
        return "too_many" if status == 429 else "refused"
