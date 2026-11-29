"""Password hashing: argon2id, copied from engine/vg/auth/passwords.py.

A plaintext password exists only as an argument here. An unknown account is
verified against a dummy hash so "no such account" and "wrong password" take
the same time.
"""

from __future__ import annotations

import logging

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

log = logging.getLogger(__name__)

_hasher = PasswordHasher()
DUMMY_HASH = _hasher.hash("vgdir-no-such-user-constant-time-padding")
MIN_LENGTH = 12


class WeakPassword(ValueError):
    """Rejected before hashing. The message is safe to show a person."""


def hash_password(password: str) -> str:
    if password is None or len(password) < MIN_LENGTH:
        raise WeakPassword(f"Password must be at least {MIN_LENGTH} characters.")
    return _hasher.hash(password)


def verify_password(stored_hash: str | None, password: str) -> bool:
    candidate = stored_hash or DUMMY_HASH
    try:
        _hasher.verify(candidate, password or "")
    except VerifyMismatchError:
        return False
    except InvalidHashError:
        log.error("stored password hash is not a valid argon2 hash; login refused")
        return False
    except Exception:
        log.exception("password verification failed")
        return False
    return stored_hash is not None
