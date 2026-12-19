"""The PC side of developer access (spec 032, research R3a). Never on a box.

`Boxes` is the owner's list of boxes, kept in `~/.visionguard/boxes.json`.
`Reach` carries one command to one box and back:

* **signed** every time with the developer key file
  (`~/.visionguard/developer_signing_key.pem`, `signing.sign_command`), so
  nothing is ever typed or pasted;
* **straight to the box** when a local address is saved and answers within
  `LOCAL_PROBE_SECONDS`;
* otherwise **through the relay**, sealed exactly as the phone app seals its
  calls (`remote/channel.py::seal_request`), under the console's own relay
  identity (`~/.visionguard/dev_app_key.pem`, made on first use). The site
  key's fingerprint, read when the box was added, must still match, or the
  call is refused: that address now answers as a different site.

The HTTP layer is one function (`Transport`), so tests can route the calls
into in-process apps instead of the network.
"""

from __future__ import annotations

import base64
import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from vg.developer import signing

HOME = Path.home() / ".visionguard"
BOXES_FILE = HOME / "boxes.json"
KEY_FILE = HOME / "developer_signing_key.pem"
APP_KEY_FILE = HOME / "dev_app_key.pem"

LOCAL_PROBE_SECONDS = 2.0
CALL_SECONDS = 120.0

#: (method, url, headers, body, timeout) -> (status, headers, body). Raises
#: `OSError` (or `urllib.error.URLError`) when nothing answers.
Transport = Callable[[str, str, dict[str, str], bytes, float],
                     tuple[int, dict[str, str], bytes]]


class Unreachable(RuntimeError):
    """The box did not answer by any saved address. The message says why."""


class NotThisBox(RuntimeError):
    """An address answered, but as a different box or a different site."""


@dataclass
class Box:
    id: str
    name: str
    serial: str
    local: str | None
    relay: str | None
    fingerprint: str | None
    added_at: str


#: Cloudflare (the relay since 6 Dec 2026) answers 403 to Python's own
#: "Python-urllib/3.x" name before the box ever sees the request.
USER_AGENT = "VisionGuard developer app"


def urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes,
                     timeout: float) -> tuple[int, dict[str, str], bytes]:
    headers = {"User-Agent": USER_AGENT, **headers}
    request = urllib.request.Request(url, data=body if body or method not in ("GET", "HEAD")
                                     else None, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.status, {k.lower(): v for k, v in answer.headers.items()}, answer.read()
    except urllib.error.HTTPError as error:       # an answer, just not a 2xx
        return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read()


def _clean(address: str | None) -> str | None:
    address = (address or "").strip().rstrip("/")
    if not address:
        return None
    if not address.startswith(("http://", "https://")):
        address = "http://" + address
    return address


# ------------------------------------------------------------------- the list

class Boxes:
    """The owner's boxes. One JSON file; written whole, through a temporary file."""

    def __init__(self, path: Path = BOXES_FILE) -> None:
        self.path = path
        self._lock = threading.Lock()

    def all(self) -> list[Box]:
        with self._lock:
            return self._read()

    def get(self, box_id: str) -> Box | None:
        return next((b for b in self.all() if b.id == box_id), None)

    def _read(self) -> list[Box]:
        if not self.path.exists():
            return []
        raw = json.loads(self.path.read_text(encoding="utf-8") or "[]")
        return [Box(**item) for item in raw]

    def _write(self, boxes: list[Box]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(b) for b in boxes], indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, name: str, local: str | None, relay: str | None, reach: "Reach") -> Box:
        local, relay = _clean(local), _clean(relay)
        if not local and not relay:
            raise ValueError("give the box a local address, a relay address, or both")
        serial, fingerprint = reach.identify(local, relay)
        box = Box(id=uuid.uuid4().hex[:12], name=name.strip() or serial, serial=serial,
                  local=local, relay=relay, fingerprint=fingerprint,
                  added_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        with self._lock:
            boxes = self._read()
            if any(b.serial == serial for b in boxes):
                raise ValueError(f"box {serial} is already in the list")
            boxes.append(box)
            self._write(boxes)
        return box

    def update(self, box_id: str, reach: "Reach", name: str | None = None,
               local: str | None = None, relay: str | None = None) -> Box:
        with self._lock:
            boxes = self._read()
            box = next((b for b in boxes if b.id == box_id), None)
            if box is None:
                raise KeyError(box_id)
            new_local = _clean(local) if local is not None else box.local
            new_relay = _clean(relay) if relay is not None else box.relay
            if (new_local, new_relay) != (box.local, box.relay):
                serial, fingerprint = reach.identify(new_local, new_relay)
                if serial != box.serial:
                    raise NotThisBox(f"that address answers as box {serial}, not {box.serial}")
                box.fingerprint = fingerprint or box.fingerprint
            box.local, box.relay = new_local, new_relay
            if name is not None and name.strip():
                box.name = name.strip()
            self._write(boxes)
            return box

    def remove(self, box_id: str) -> None:
        with self._lock:
            self._write([b for b in self._read() if b.id != box_id])


# ------------------------------------------------------------------- reaching

def load_app_key(path: Path = APP_KEY_FILE):
    """The console's relay identity (P-256), made once and kept."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    if path.exists():
        return serialization.load_pem_private_key(path.read_bytes(), password=None)
    key = ec.generate_private_key(ec.SECP256R1())
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(key.private_bytes(serialization.Encoding.PEM,
                                       serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    return key


def load_developer_key(path: Path = KEY_FILE):
    """The developer key file, or None when it is missing."""
    from cryptography.hazmat.primitives import serialization

    if not path.exists():
        return None
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


@dataclass(frozen=True)
class Answer:
    status: int
    content_type: str
    body: bytes
    via: str        # "local" | "relay"


class Reach:
    def __init__(self, developer_key, app_key, transport: Transport = urllib_transport,
                 clock: Callable[[], float] = time.time) -> None:
        self.developer_key = developer_key
        self.app_key = app_key
        self.transport = transport
        self.clock = clock
        self._sites: dict[str, tuple[bytes, str]] = {}   # relay url -> (site point, fp)

    # -- one address -------------------------------------------------------

    def _local(self, base: str, method: str, path: str, headers: dict[str, str],
               body: bytes, timeout: float) -> tuple[int, dict[str, str], bytes]:
        return self.transport(method, base + path, headers, body, timeout)

    def _site(self, relay: str) -> tuple[bytes, str]:
        found = self._sites.get(relay)
        if found is not None:
            return found
        from cryptography.hazmat.primitives import serialization

        from vg.remote import channel as ch

        status, _h, raw = self.transport("GET", relay + "/hello",
                                         {"skip_zrok_interstitial": "1"}, b"", 15.0)
        if status != 200:
            raise OSError(f"the relay address answered {status}")
        hello = json.loads(raw)
        spki = base64.urlsafe_b64decode(hello["key"] + "=" * (-len(hello["key"]) % 4))
        public = serialization.load_der_public_key(spki)
        site = (ch.point(public), ch.fingerprint(spki))
        self._sites[relay] = site
        return site

    def _relay(self, relay: str, fingerprint: str | None, method: str, path: str,
               headers: dict[str, str], body: bytes,
               timeout: float) -> tuple[int, dict[str, str], bytes]:
        from vg.remote import channel as ch

        site_point, fp = self._site(relay)
        if fingerprint is not None and fp != fingerprint:
            self._sites.pop(relay, None)
            raise NotThisBox("the relay address now answers as a different site")
        head = {"t": int(self.clock() * 1000), "m": method, "p": path,
                "h": {k.lower(): v for k, v in headers.items()}}
        sealed = ch.seal_request(self.app_key, site_point, head, body, os.urandom(ch.NONCE_BYTES))
        status, _h, raw = self.transport(
            "POST", relay + "/call",
            {"skip_zrok_interstitial": "1", "content-type": "application/octet-stream"},
            sealed, timeout)
        if status != 200:
            raise OSError(f"the relay refused the call ({status})")
        answer, inner = ch.open_response(self.app_key, site_point, raw)
        return int(answer["s"]), {k.lower(): v for k, v in (answer.get("h") or {}).items()}, inner

    # -- the box -------------------------------------------------------------

    def identify(self, local: str | None, relay: str | None) -> tuple[str, str | None]:
        """Serial (and site fingerprint, through the relay) of whatever answers."""
        reasons = []
        fingerprint = None
        if relay:
            try:
                _point, fingerprint = self._site(relay)
            except (OSError, ValueError, KeyError) as exc:
                reasons.append(f"relay: {exc}")
        for via, base in (("local", local), ("relay", relay)):
            if not base:
                continue
            try:
                if via == "local":
                    status, _h, raw = self._local(base, "GET", "/developer/whoami", {}, b"",
                                                  LOCAL_PROBE_SECONDS)
                else:
                    status, _h, raw = self._relay(base, fingerprint, "GET",
                                                  "/developer/whoami", {}, b"", 30.0)
            except (OSError, ValueError, KeyError) as exc:
                reasons.append(f"{via}: {exc}")
                continue
            if status != 200:
                reasons.append(f"{via}: it answered {status}; is it a VisionGuard box "
                               "with developer access?")
                continue
            who = json.loads(raw)
            if not who.get("serial"):
                raise NotThisBox("the box answered but cannot read its own serial: "
                                 f"{who.get('serialProblem') or 'no reason given'}")
            return str(who["serial"]), fingerprint
        raise Unreachable("; ".join(reasons) or "no address to try")

    def call(self, box: Box, method: str, path: str, body: bytes = b"",
             content_type: str | None = None) -> Answer:
        """One signed command. Local first, then the relay."""
        if self.developer_key is None:
            raise Unreachable(f"there is no developer key file at {KEY_FILE}")
        reasons = []
        for via, base in (("local", box.local), ("relay", box.relay)):
            if not base:
                continue
            token = signing.sign_command(self.developer_key, box.serial, method, path, body,
                                         self.clock())
            headers = {"authorization": f"Bearer {token}"}
            if content_type:
                headers["content-type"] = content_type
            try:
                if via == "local":
                    # A short first try: on another network the address never
                    # answers, and the relay should not wait behind it.
                    status, out, raw = self._local(base, "GET", "/developer/whoami", {}, b"",
                                                   LOCAL_PROBE_SECONDS)
                    if status != 200:
                        raise OSError(f"it answered {status}")
                    status, out, raw = self._local(base, method, path, headers, body,
                                                   CALL_SECONDS)
                else:
                    status, out, raw = self._relay(base, box.fingerprint, method, path,
                                                   headers, body, CALL_SECONDS)
            except NotThisBox:
                raise
            except (OSError, ValueError, KeyError) as exc:
                reasons.append(f"{via}: {exc}")
                continue
            return Answer(status, out.get("content-type", "application/octet-stream"), raw, via)
        raise Unreachable("; ".join(reasons) or "the box has no address saved")
