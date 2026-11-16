"""Licence keys: what a key says, how it is written, how a box checks it.

A key says three things — which box (its short serial), what kind (``pro`` or
``renew``) and the last day it is good for — and carries VisionGuard's Ed25519
signature over exactly those bytes. The box holds only the public half
(:data:`PUBLIC_KEY_HEX`), so it can check a key but never make one; the private
half lives on the owner's PC (``engine/tools/make_licence_key.py``) and never
in this repository.

**Why long.** The design showed a 16-character code. A code that short can only
be checked with a secret stored on the box, and the engine ships as readable
Python, so anyone could copy the secret and print Pro codes. The owner chose a
longer key that is pasted, not typed (16 Nov 2026, spec 028).

Layout, 72 bytes: version (1) · kind (1) · serial (4) · last day as days since
1 Jan 2020 (2) · signature (64). Written as ``VGK1-`` and base32 in groups of
four — about 120 characters. Reading forgives case, spaces, dashes, line
breaks, and the look-alikes 0/1/8 for O/I/B, because keys travel by email and
WhatsApp.
"""

from __future__ import annotations

import base64
import binascii
import re
import struct
from dataclasses import dataclass
from datetime import date, timedelta

#: The public half of VisionGuard's licence signing key, as 64 hex characters.
#: Made once with ``make_licence_key.py new-signing-key``. Empty means this build
#: cannot accept any key, and the licence says so.
PUBLIC_KEY_HEX = "0d6ee9fd98d4f1780c9e8828f1c161f4ba5369e1ff860fe24dd421a96895c20a"

PREFIX = "VGK1"
VERSION = 1
KINDS = {"pro": 1, "renew": 2}
_KIND_NAMES = {v: k for k, v in KINDS.items()}
EPOCH = date(2020, 1, 1)
_BODY = struct.Struct(">BB4sH")
_SIG = 64
_SERIAL = re.compile(r"^(?:VG)?([0-9A-F]{8})$")


class KeyDamaged(ValueError):
    """Not a VisionGuard key, or changed since it was signed."""


@dataclass(frozen=True)
class Key:
    kind: str       # "pro" | "renew"
    serial: str     # "VG-XXXX-XXXX"
    until: date     # the last day it is good for


def serial_bytes(serial: str) -> bytes:
    """``VG-3F7A-91C2`` (any case, dashes optional) → its 4 bytes."""
    flat = re.sub(r"[\s-]", "", serial or "").upper()
    match = _SERIAL.match(flat)
    if not match:
        raise ValueError(f"not a box serial: {serial!r} (expected VG-XXXX-XXXX)")
    return bytes.fromhex(match.group(1))


def serial_text(raw: bytes) -> str:
    hexed = raw.hex().upper()
    return f"VG-{hexed[:4]}-{hexed[4:]}"


def pack(key: Key) -> bytes:
    """The signed bytes. Refuses anything the box would not read back."""
    if key.kind not in KINDS:
        raise ValueError(f"unknown key kind {key.kind!r}")
    days = (key.until - EPOCH).days
    if not 0 <= days <= 0xFFFF:
        raise ValueError(f"last day {key.until} is out of range")
    return _BODY.pack(VERSION, KINDS[key.kind], serial_bytes(key.serial), days)


def write(body: bytes, signature: bytes) -> str:
    text = base64.b32encode(body + signature).decode("ascii").rstrip("=")
    groups = [text[i:i + 4] for i in range(0, len(text), 4)]
    return "-".join([PREFIX, *groups])


def sign(key: Key, private_key) -> str:
    """Owner tool only. ``private_key`` is an ``Ed25519PrivateKey``."""
    body = pack(key)
    return write(body, private_key.sign(body))


def public_key_from_hex(hexed: str):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(hexed))


def normalise(text: str) -> str:
    """What the box reads: no spaces, dashes or case, look-alikes fixed."""
    flat = re.sub(r"[\s\-_.]", "", text or "").upper()
    if not flat.startswith(PREFIX):
        raise KeyDamaged("it does not start with VGK1")
    rest = flat[len(PREFIX):].translate(str.maketrans("018", "OIB"))
    return PREFIX + rest


def read(text: str, public_key) -> Key:
    """Check a pasted key and say what it carries. Raises :class:`KeyDamaged`."""
    flat = normalise(text)
    body32 = flat[len(PREFIX):]
    try:
        raw = base64.b32decode(body32 + "=" * (-len(body32) % 8))
    except (binascii.Error, ValueError) as exc:
        raise KeyDamaged("it has characters a key never has") from exc
    if len(raw) != _BODY.size + _SIG:
        raise KeyDamaged("it is the wrong length — part of it may be missing")
    # The last character carries four spare bits; a key with them changed is
    # still a changed key, so only the exact encoding is accepted.
    if base64.b32encode(raw).decode("ascii").rstrip("=") != body32:
        raise KeyDamaged("it was changed after it was made")
    body, signature = raw[:_BODY.size], raw[_BODY.size:]
    if public_key is None:
        raise KeyDamaged("this engine has no licence public key built in")
    from cryptography.exceptions import InvalidSignature

    try:
        public_key.verify(signature, body)
    except InvalidSignature as exc:
        raise KeyDamaged("it was not signed by VisionGuard, or was changed") from exc
    version, kind, serial, days = _BODY.unpack(body)
    if version != VERSION or kind not in _KIND_NAMES:
        raise KeyDamaged("it is a kind of key this engine does not know")
    return Key(_KIND_NAMES[kind], serial_text(serial), EPOCH + timedelta(days=days))


def built_in_public_key():
    """The public key this build checks against, or None when there is none."""
    return public_key_from_hex(PUBLIC_KEY_HEX) if PUBLIC_KEY_HEX else None
