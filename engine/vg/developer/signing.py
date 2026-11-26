"""Signed developer commands (spec 032, research R2).

Every `/developer/*` command after `whoami` carries

    Authorization: Bearer vgd_<base64url(body || signature)>

where `body` is 61 bytes:

    version (1) · box serial (4) · Unix time in seconds (8) · nonce (16) ·
    SHA-256 of  METHOD ␠ path?query ␠ hex(SHA-256(request body))  (32)

and `signature` is Ed25519 (64 bytes) over `body`, made with the developer key
file on the owner's PC (`~/.visionguard/developer_signing_key.pem`). The box
holds only the public half (`DEV_PUBLIC_KEY_HEX`), so it can check a command
but never make one.

**Why each field.** The serial stops a command made for one box working on
another. The time (±`SKEW_SECONDS` of the box's clock) and the nonce (refused
the second time, `store.use_nonce`) stop a captured command being sent again.
The content hash stops its method, path or body being swapped. The token rides
in `Authorization` because that is one of the three headers the relay passes
through (`remote/gateway.py::PASSED_IN`).

This key pair is not the licence's: a licence key cannot sign a command, and
this key cannot make a licence. Update packages are signed with the same
developer key (`sign_bytes`/`verify_bytes`).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import struct
from dataclasses import dataclass

from vg.licence.keys import public_key_from_hex, serial_bytes, serial_text

#: The public half of the developer signing key, as 64 hex characters. Made
#: once on the owner's PC with `make_developer_key.py new-signing-key`. Empty
#: means this build refuses every developer command, and `whoami` says so.
DEV_PUBLIC_KEY_HEX = "7f0be86d4603eef8f10a62078637e3f296af6c292d07398f134f2b8d9c8623ce"

PREFIX = "vgd_"
VERSION = 1
SKEW_SECONDS = 300
NONCE_BYTES = 16
_BODY = struct.Struct(">B4sQ16s32s")
_SIG = 64


@dataclass(frozen=True)
class Checked:
    """A command that passed every check but the nonce, which the store owns."""

    nonce: str      # hex
    sent_at: int    # Unix seconds, by the PC's clock


class Refused(ValueError):
    """A command the box must not run. The message is one plain line."""


def content_hash(method: str, path: str, body: bytes) -> bytes:
    """What the signature binds to. `path` includes the query string."""
    line = f"{method.upper()} {path} {hashlib.sha256(body or b'').hexdigest()}"
    return hashlib.sha256(line.encode("utf-8")).digest()


def built_in_public_key():
    """The developer public key this build checks against, or None."""
    return public_key_from_hex(DEV_PUBLIC_KEY_HEX) if DEV_PUBLIC_KEY_HEX else None


def sign_command(private_key, serial: str, method: str, path: str, body: bytes,
                 now: float, nonce: bytes | None = None) -> str:
    """PC side. `private_key` is an `Ed25519PrivateKey`. Returns the bearer value."""
    nonce = nonce if nonce is not None else os.urandom(NONCE_BYTES)
    if len(nonce) != NONCE_BYTES:
        raise ValueError("a nonce is 16 bytes")
    packed = _BODY.pack(VERSION, serial_bytes(serial), int(now), nonce,
                        content_hash(method, path, body))
    raw = packed + private_key.sign(packed)
    return PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def check_command(token: str, serial: str | None, method: str, path: str, body: bytes,
                  now: float, public_key) -> Checked:
    """Box side. Raises `Refused` with a plain reason; never runs anything."""
    if public_key is None:
        raise Refused("this engine has no developer key built in, so it refuses every command")
    if serial is None:
        raise Refused("this box cannot read its own serial, so it refuses every command")
    if not token or not token.startswith(PREFIX):
        raise Refused("this is not a signed developer command")
    text = token[len(PREFIX):]
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise Refused("the command's signature is damaged") from None
    if len(raw) != _BODY.size + _SIG:
        raise Refused("the command's signature is the wrong length")
    packed, signature = raw[:_BODY.size], raw[_BODY.size:]
    from cryptography.exceptions import InvalidSignature

    try:
        public_key.verify(signature, packed)
    except InvalidSignature:
        raise Refused("the command was not signed by the developer key") from None
    version, box, sent_at, nonce, digest = _BODY.unpack(packed)
    if version != VERSION:
        raise Refused("the command was signed by a newer kind of console")
    if box != serial_bytes(serial):
        raise Refused(f"the command was made for box {serial_text(box)}; this box is {serial}")
    if abs(now - sent_at) > SKEW_SECONDS:
        raise Refused(f"the command is {_age(now - sent_at)}: the PC's clock and this box's "
                      f"clock differ by more than {SKEW_SECONDS // 60} minutes")
    if digest != content_hash(method, path, body):
        raise Refused("the command was changed after it was signed")
    return Checked(nonce=nonce.hex(), sent_at=sent_at)


def _age(seconds: float) -> str:
    minutes = round(abs(seconds) / 60)
    return f"{minutes} minutes old" if seconds >= 0 else f"{minutes} minutes in the future"


# ------------------------------------------------------- update packages (US6)

def sign_bytes(private_key, data: bytes) -> bytes:
    return private_key.sign(data)


def verify_bytes(public_key, data: bytes, signature: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature

    if public_key is None:
        return False
    try:
        public_key.verify(signature, data)
        return True
    except InvalidSignature:
        return False
