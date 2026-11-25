"""The sealed channel between the site computer and the apps (spec 020).

The relay (zrok.io) ends its own HTTPS, so it could read anything we send in
the clear. Everything that crosses it is therefore sealed here, between the
engine and the app, with published methods only (research.md R9.2):

* The site holds one long-lived **P-256** key pair. Its **fingerprint**
  travels in the site link an administrator shares, so an app can tell the
  real site from an impostor answering at the relay address.
* Each app start makes a fresh P-256 key pair. **ECDH** with the site key,
  then **HKDF-SHA256**, gives two **AES-256-GCM** keys, one per direction.
* A request is one sealed envelope; so is its answer. A live view is a stream
  of sealed chunks. A timestamp and a remembered-nonce window refuse a
  message recorded and sent again.

Nothing here knows about HTTP routes. `gateway.py` decides what an opened
request may do; this module only proves who sealed it and what it says.

Wire format: contracts/relay.md. A shared test vector
(`engine/tests/data/relay_vector.json`) pins it, and the apps' `relay.ts` is
checked against the same file.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = 1
INFO = b"vg-relay-1"
NONCE_BYTES = 12
POINT_BYTES = 65            # an uncompressed P-256 point
#: A request whose timestamp is further than this from the site clock is
#: refused, however well sealed: it was recorded earlier.
SKEW_SECONDS = 60.0
#: Nonces seen within this window are refused a second time. Longer than the
#: skew, so a replay inside the skew is always caught.
NONCE_MEMORY_SECONDS = 120.0
#: Derived keys kept per app key, so ECDH is not repeated on every call.
KEY_CACHE = 256

# Associated data: which way the message goes, so a sealed answer can never
# be fed back as a request, nor a stream chunk as an answer.
AAD_REQUEST = b"\x01"
AAD_RESPONSE = b"\x02"
AAD_STREAM = b"\x03"

KIND_HEAD = 1
KIND_DATA = 2
KIND_END = 3


class Refused(ValueError):
    """An envelope that cannot be opened, or must not be.

    The reason is for the log only. The relay listener answers every refusal
    with the same bare 400: telling an impostor *why* helps the impostor.
    """


# --------------------------------------------------------------------- keys

def fingerprint(spki_der: bytes) -> str:
    """The site key's short name: 20 bytes of SHA-256, base32, lower case."""
    digest = hashlib.sha256(spki_der).digest()[:20]
    return base64.b32encode(digest).decode("ascii").lower().rstrip("=")


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def point(public_key: ec.EllipticCurvePublicKey) -> bytes:
    return public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


@dataclass(frozen=True)
class SiteKey:
    private_key: ec.EllipticCurvePrivateKey

    @property
    def public_point(self) -> bytes:
        return point(self.private_key.public_key())

    @property
    def spki(self) -> bytes:
        return self.private_key.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo)

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.spki)

    def hello(self) -> dict[str, Any]:
        """What `/hello` answers. Public by design: it names the key, nothing more."""
        return {"v": VERSION, "key": _b64url(self.spki), "fp": self.fingerprint}

    @classmethod
    def load_or_create(cls, path: Path) -> "SiteKey":
        """The site's key, made once and kept.

        Replacing it changes the fingerprint, and every app has to be paired
        again with the new link - so it is only ever created when missing.
        """
        if path.exists():
            key = serialization.load_pem_private_key(path.read_bytes(), password=None)
            if not isinstance(key, ec.EllipticCurvePrivateKey) or \
                    not isinstance(key.curve, ec.SECP256R1):
                raise ValueError(f"{path} is not a P-256 site key")
            return cls(key)
        key = ec.generate_private_key(ec.SECP256R1())
        path.parent.mkdir(parents=True, exist_ok=True)
        pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption())
        # Written to a temporary name and moved, so a crash never leaves half
        # a key that the next start would refuse to read.
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(pem)
        os.replace(tmp, path)
        return cls(key)


def derive(own_private: ec.EllipticCurvePrivateKey, peer_point: bytes,
           app_point: bytes, site_point: bytes) -> tuple[bytes, bytes]:
    """The two direction keys: (app to site, site to app)."""
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), peer_point)
    shared = own_private.exchange(ec.ECDH(), peer)
    okm = HKDF(
        algorithm=hashes.SHA256(), length=64,
        salt=hashlib.sha256(app_point + site_point).digest(), info=INFO,
    ).derive(shared)
    return okm[:32], okm[32:]


# ---------------------------------------------------------------- envelopes

def _split(plaintext: bytes) -> tuple[dict[str, Any], bytes]:
    line, sep, body = plaintext.partition(b"\n")
    if not sep:
        raise Refused("no head line")
    try:
        head = json.loads(line)
    except ValueError:
        raise Refused("head is not JSON") from None
    if not isinstance(head, dict):
        raise Refused("head is not an object")
    return head, body


def _join(head: dict[str, Any], body: bytes) -> bytes:
    return json.dumps(head, separators=(",", ":")).encode("utf-8") + b"\n" + body


@dataclass(frozen=True)
class Opened:
    """A request that was sealed by the app holding `app_point`."""
    app_point: bytes
    head: dict[str, Any]
    body: bytes
    k_down: bytes


class Channel:
    """Opens requests and seals answers for one site key."""

    def __init__(self, key: SiteKey, clock: Callable[[], float] = time.time,
                 random: Callable[[int], bytes] = os.urandom) -> None:
        self.key = key
        self._clock = clock
        self._random = random
        self._lock = threading.Lock()
        self._keys: OrderedDict[bytes, tuple[bytes, bytes]] = OrderedDict()
        self._seen: dict[tuple[bytes, bytes], float] = {}

    def _keys_for(self, app_point: bytes) -> tuple[bytes, bytes]:
        with self._lock:
            found = self._keys.get(app_point)
            if found is not None:
                self._keys.move_to_end(app_point)
                return found
        try:
            keys = derive(self.key.private_key, app_point, app_point, self.key.public_point)
        except ValueError:
            raise Refused("not a P-256 point") from None
        with self._lock:
            self._keys[app_point] = keys
            while len(self._keys) > KEY_CACHE:
                self._keys.popitem(last=False)
        return keys

    def _remember(self, app_point: bytes, nonce: bytes, now: float) -> None:
        with self._lock:
            for seen, at in list(self._seen.items()):
                if now - at > NONCE_MEMORY_SECONDS:
                    del self._seen[seen]
            if (app_point, nonce) in self._seen:
                raise Refused("replayed nonce")
            self._seen[(app_point, nonce)] = now

    def open_request(self, envelope: bytes) -> Opened:
        header = 1 + POINT_BYTES + NONCE_BYTES
        if len(envelope) < header + 16 or envelope[0] != VERSION:
            raise Refused("not a version-1 envelope")
        app_point = envelope[1:1 + POINT_BYTES]
        nonce = envelope[1 + POINT_BYTES:header]
        k_up, k_down = self._keys_for(app_point)
        try:
            plaintext = AESGCM(k_up).decrypt(
                nonce, envelope[header:], AAD_REQUEST + app_point)
        except Exception:  # InvalidTag: wrong key, or one bit changed
            raise Refused("does not open") from None
        head, body = _split(plaintext)
        now = self._clock()
        sent = head.get("t")
        if not isinstance(sent, (int, float)) or abs(now - sent / 1000.0) > SKEW_SECONDS:
            raise Refused("timestamp outside the window")
        self._remember(app_point, nonce, now)
        return Opened(app_point=app_point, head=head, body=body, k_down=k_down)

    def seal_response(self, opened: Opened, head: dict[str, Any], body: bytes) -> bytes:
        nonce = self._random(NONCE_BYTES)
        return nonce + AESGCM(opened.k_down).encrypt(
            nonce, _join(head, body), AAD_RESPONSE + opened.app_point)

    def seal_chunk(self, opened: Opened, kind: int, payload: bytes) -> bytes:
        """One stream frame: length, nonce, sealed (kind + payload)."""
        nonce = self._random(NONCE_BYTES)
        sealed = nonce + AESGCM(opened.k_down).encrypt(
            nonce, bytes([kind]) + payload, AAD_STREAM + opened.app_point)
        return struct.pack(">I", len(sealed)) + sealed


# ------------------------------------------------------------- the app side
#
# What `relay.ts` does, in Python: for the tests and the shared test vector,
# so both sides are proven against the same bytes. Not used by the engine.

def seal_request(app_private: ec.EllipticCurvePrivateKey, site_point: bytes,
                 head: dict[str, Any], body: bytes, nonce: bytes) -> bytes:
    app_point = point(app_private.public_key())
    k_up, _ = derive(app_private, site_point, app_point, site_point)
    return (bytes([VERSION]) + app_point + nonce
            + AESGCM(k_up).encrypt(nonce, _join(head, body), AAD_REQUEST + app_point))


def open_response(app_private: ec.EllipticCurvePrivateKey, site_point: bytes,
                  sealed: bytes) -> tuple[dict[str, Any], bytes]:
    app_point = point(app_private.public_key())
    _, k_down = derive(app_private, site_point, app_point, site_point)
    plaintext = AESGCM(k_down).decrypt(
        sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], AAD_RESPONSE + app_point)
    return _split(plaintext)


def open_chunks(app_private: ec.EllipticCurvePrivateKey, site_point: bytes,
                data: bytes) -> list[tuple[int, bytes]]:
    app_point = point(app_private.public_key())
    _, k_down = derive(app_private, site_point, app_point, site_point)
    out = []
    while data:
        (length,) = struct.unpack(">I", data[:4])
        sealed, data = data[4:4 + length], data[4 + length:]
        plain = AESGCM(k_down).decrypt(
            sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], AAD_STREAM + app_point)
        out.append((plain[0], plain[1:]))
    return out
