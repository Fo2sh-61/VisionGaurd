"""Check a ticket from the website directory (spec 033, contracts/ticket.md).

The directory signs "this email may open this site for 60 seconds"; the box
checks that signature itself with the public key from its link code, offline.
The ticket is `base64url(payload) . base64url(signature)`, the payload JSON
`{id, email, site, exp}`, the signature Ed25519 over the payload bytes - the
same primitive as `vg/developer/signing.py`, a different format.

Every way a ticket can be wrong gives the same words to the person (they can
do nothing different about "expired" or "other site"); the reason a developer
needs is in the box's audit entry, which the caller writes.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable

from vg.licence.keys import public_key_from_hex

#: A ticket lives 60 seconds; the box accepts at most this far ahead, so a
#: wrong clock cannot make one last for days.
MAX_AHEAD_S = 90

NO_ACCOUNT = "This site has no account for your email. Ask its administrator to add you."
DISABLED = "Your account on this site is switched off."
EXPIRED = "That link has expired. Open the site again from the website."
NOT_LINKED = "This site is not linked to the website."
LOCKED = "This account is locked for now. Try again in a few minutes."


class Refused(ValueError):
    """A ticket the box must not accept. `args[0]` is the plain reason for the
    audit log; the person always sees `EXPIRED`."""


def _b64(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise Refused("the ticket is damaged") from None


def make(private_key, email: str, site: str, exp: float, ticket_id: str) -> str:
    """The directory's side, for tests and for the directory's own copy."""
    payload = json.dumps({"id": ticket_id, "email": email, "site": site, "exp": exp},
                         separators=(",", ":")).encode("utf-8")
    sign = private_key.sign(payload)
    enc = lambda b: base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")  # noqa: E731
    return f"{enc(payload)}.{enc(sign)}"


def check(token: str, *, site: str, key_hex: str, now: float,
          claim: Callable[[str], bool]) -> str:
    """Return the email the ticket is for, or raise `Refused`.

    `claim(id)` returns False when that id was already used in the last
    120 seconds. It is called last, so a ticket that fails any other check does
    not use up an id.
    """
    from cryptography.exceptions import InvalidSignature

    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        raise Refused("the ticket is not in the right shape")
    payload_b64, signature_b64 = token.split(".")
    payload, signature = _b64(payload_b64), _b64(signature_b64)
    try:
        public_key_from_hex(key_hex).verify(signature, payload)
    except (InvalidSignature, ValueError):
        raise Refused("the ticket was not signed by this site's directory") from None
    try:
        data = json.loads(payload)
    except ValueError:
        raise Refused("the ticket is damaged") from None
    if not isinstance(data, dict):
        raise Refused("the ticket is damaged")
    ticket_id, email, for_site, exp = (data.get(k) for k in ("id", "email", "site", "exp"))
    if not (isinstance(ticket_id, str) and 0 < len(ticket_id) <= 64
            and isinstance(email, str) and 0 < len(email) <= 320
            and isinstance(for_site, str)
            and isinstance(exp, (int, float)) and not isinstance(exp, bool)):
        raise Refused("the ticket is damaged")
    if for_site != site:
        raise Refused("the ticket is for another site")
    if exp <= now:
        raise Refused("the ticket has expired")
    if exp > now + MAX_AHEAD_S:
        raise Refused("the ticket claims to last longer than 90 seconds")
    if not claim(ticket_id):
        raise Refused("the ticket was already used")
    return email
