"""Make VisionGuard licence keys. Owner only, on the owner's own PC.

    python engine/tools/make_licence_key.py new-signing-key
    python engine/tools/make_licence_key.py make --serial VG-3F7A-91C2 --kind pro --until 2027-12-31
    python engine/tools/make_licence_key.py make --serial VG-3F7A-91C2 --kind renew --until 2028-12-31

**The signing key is the licence.** Whoever holds it can make Pro keys for any
box. It is written once, outside this repository (default
``~/.visionguard/licence-signing.key``), and never copied onto a box — a box
only needs the public half, which ``new-signing-key`` prints for
``engine/vg/licence/keys.py``. Back the file up somewhere safe: if it is lost,
no new keys can be made for boxes already sold until every box is updated with
a new public key.

A key works on one box only: ``--serial`` is what that box shows on its licence
(``GET /licence`` → ``serial``). ``pro`` makes a box Pro until ``--until``;
``renew`` moves the end date of a box that already has Pro.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = ENGINE_DIR.parent
sys.path.insert(0, str(ENGINE_DIR))

DEFAULT_KEY = Path.home() / ".visionguard" / "licence-signing.key"


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(REPO_DIR.resolve())
        return True
    except ValueError:
        return False


def new_signing_key(out: Path) -> int:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if _inside_repo(out):
        print(f"Refusing: {out} is inside the repository. The signing key must never be committed.")
        return 2
    if out.exists():
        print(f"Refusing: {out} already exists. Replacing it would orphan every key made with it.")
        return 2
    import os

    private = Ed25519PrivateKey.generate()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Readable by the owner only (0600 on Linux; Windows keeps the profile's
    # own permissions). Created with that mode, never widened afterwards.
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    print(f"Signing key written to {out}. Back it up; never put it on a box or in git.")
    print("Put this line in engine/vg/licence/keys.py:")
    print(f'PUBLIC_KEY_HEX = "{public}"')
    return 0


def make(serial: str, kind: str, until: date, key_file: Path) -> int:
    from cryptography.hazmat.primitives import serialization

    from vg.licence import keys as K

    if not key_file.exists():
        print(f"No signing key at {key_file}. Run new-signing-key first, or pass --key-file.")
        return 2
    private = serialization.load_pem_private_key(key_file.read_bytes(), password=None)
    key = K.Key(kind, serial.strip().upper(), until)
    text = K.sign(key, private)
    built_in = K.built_in_public_key()
    if built_in is None:
        print("Warning: this checkout has no public key in keys.py, so no box can check this key yet.")
    else:
        K.read(text, built_in)  # raises if the signing key does not match this build
    print(f"{kind} key for {key.serial}, good until {until.isoformat()}:")
    print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("new-signing-key", help="make the signing key, once")
    gen.add_argument("--out", type=Path, default=DEFAULT_KEY)
    mk = sub.add_parser("make", help="make a key for one box")
    mk.add_argument("--serial", required=True, help="the box's serial, e.g. VG-3F7A-91C2")
    mk.add_argument("--kind", choices=("pro", "renew"), required=True)
    mk.add_argument("--until", type=date.fromisoformat, required=True, help="last day, YYYY-MM-DD")
    mk.add_argument("--key-file", type=Path, default=DEFAULT_KEY)
    args = parser.parse_args(argv)
    if args.command == "new-signing-key":
        return new_signing_key(args.out)
    try:
        return make(args.serial, args.kind, args.until, args.key_file)
    except ValueError as exc:
        print(f"Refused: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
