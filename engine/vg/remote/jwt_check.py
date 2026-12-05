"""Check a Supabase access token, offline (spec 035, contracts/supabase.md).

Supabase signs the access token with ES256 (ECDSA, P-256, SHA-256). The box
holds the public keys (a JWKS, cached by `supabase_link.JwksStore`) and checks
the signature itself, with `cryptography` only and no network.

`verify` proves the token is genuine and fresh and says whose it is;
`authorise` decides whether it opens THIS site. Two steps, so a test can say
which one refused.

Unlike a spec 033 ticket (60 seconds, usable once), this token lives one hour
and may be shown again in that hour: there is no replay list. A stolen token
works for the rest of its hour and only for its own site (a super token, the
owner's, for any site).

Every way a token can be wrong gives the person the same words (they can do
nothing different about "expired" or "bad signature"); the reason a developer
needs is in `Refused.args[0]`, which the caller writes to the audit log.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable
from dataclasses import dataclass

from vg.remote.ticket import EXPIRED

#: An access token lives 1 hour; the box accepts at most this far ahead (1 h
#: 5 min), so a wrong clock cannot make one last for days.
MAX_AHEAD_S = 3900
MAX_TOKEN_CHARS = 8192

NOT_ASSIGNED = "This account is not assigned to this site."
AUDIENCE = "authenticated"
ROLES = ("admin", "it")


class Refused(ValueError):
    """A token the box must not accept. `args[0]` is the plain reason for the
    audit log; `words` is what the person sees."""

    def __init__(self, reason: str, words: str = EXPIRED) -> None:
        super().__init__(reason)
        self.words = words


@dataclass(frozen=True)
class Claims:
    email: str
    name: str
    site: str | None
    role: str | None
    is_super: bool
    expires: float
    subject: str


def _b64(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise Refused("the token is damaged") from None


def public_key_from_jwk(jwk: dict):
    """An EC P-256 public key from one JWKS entry, or `ValueError`."""
    from cryptography.hazmat.primitives.asymmetric import ec

    if not isinstance(jwk, dict) or jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("not an EC P-256 key")
    if jwk.get("alg") not in (None, "ES256"):
        raise ValueError("not an ES256 key")
    try:
        x = int.from_bytes(_b64(jwk["x"]), "big")
        y = int.from_bytes(_b64(jwk["y"]), "big")
        return ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()
    except (KeyError, TypeError, Refused) as exc:
        raise ValueError("the key is damaged") from exc


def verify(token: str, *, url: str, keys: Callable[[str], object | None],
           now: float) -> Claims:
    """Return the token's claims, or raise `Refused`.

    `keys(kid)` returns the public key for that key id or None. `url` is the
    project address; the issuer must be exactly `<url>/auth/v1`.
    """
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    if not isinstance(token, str) or token.count(".") != 2 or len(token) > MAX_TOKEN_CHARS:
        raise Refused("the token is not in the right shape")
    head_b64, body_b64, sig_b64 = token.split(".")
    try:
        header = json.loads(_b64(head_b64))
    except ValueError:
        raise Refused("the token is damaged") from None
    if not isinstance(header, dict) or header.get("alg") != "ES256":
        raise Refused("the token is not signed with ES256")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise Refused("the token names no signing key")
    key = keys(kid)
    if key is None:
        raise Refused("the token's signing key is not known")
    signature = _b64(sig_b64)
    if len(signature) != 64:                     # JOSE: r || s, 32 bytes each
        raise Refused("the token's signature is the wrong size")
    der = encode_dss_signature(int.from_bytes(signature[:32], "big"),
                               int.from_bytes(signature[32:], "big"))
    try:
        key.verify(der, f"{head_b64}.{body_b64}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        raise Refused("the token was not signed by this project") from None

    try:
        data = json.loads(_b64(body_b64))
    except ValueError:
        raise Refused("the token is damaged") from None
    if not isinstance(data, dict):
        raise Refused("the token is damaged")
    if data.get("iss") != f"{url.rstrip('/')}/auth/v1":
        raise Refused("the token is from another project")
    aud = data.get("aud")
    if not (aud == AUDIENCE or (isinstance(aud, list) and AUDIENCE in aud)):
        raise Refused("the token is not for signed-in people")
    exp = data.get("exp")
    if not isinstance(exp, (int, float)) or isinstance(exp, bool):
        raise Refused("the token has no expiry")
    if exp <= now:
        raise Refused("the token has expired")
    if exp > now + MAX_AHEAD_S:
        raise Refused("the token claims to last longer than 1 hour")
    nbf = data.get("nbf")
    if nbf is not None and (not isinstance(nbf, (int, float)) or isinstance(nbf, bool)
                            or nbf > now):
        raise Refused("the token is not valid yet")

    email = data.get("email")
    if not (isinstance(email, str) and 0 < len(email) <= 320):
        raise Refused("the token carries no email")
    subject = data.get("sub")
    meta = data.get("user_metadata")
    # email sign-up sets "name"; Google sets name / full_name; GitHub may leave name empty and
    # set user_name. The first non-empty one wins, else the part of the email before the @.
    meta = meta if isinstance(meta, dict) else {}
    name = next((v for v in (meta.get(k) for k in ("name", "full_name", "user_name"))
                 if isinstance(v, str) and v.strip()), None) or email.split("@")[0]
    app = data.get("app_metadata")
    app = app if isinstance(app, dict) else {}
    site, role = app.get("vg_site"), app.get("vg_role")
    return Claims(
        email=email.strip(), name=name.strip()[:120],
        site=site if isinstance(site, str) and site else None,
        role=role if role in ROLES else None,
        is_super=app.get("vg_super") is True,           # only a real `true`
        expires=float(exp),
        subject=subject if isinstance(subject, str) else "")


def authorise(claims: Claims, site: str) -> str:
    """The role this token may have on `site`, or `Refused` with the plain words.

    The role is read from the signed claims only. A super token is the
    owner's: admin on any site.
    """
    if claims.is_super:
        return "admin"
    if claims.site != site or claims.role is None:
        raise Refused("the account is not assigned to this site", NOT_ASSIGNED)
    return claims.role
