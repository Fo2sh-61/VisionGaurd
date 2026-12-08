"""The developer key file. Owner only, on the owner's own PC (spec 032).

    python engine/tools/make_developer_key.py new-signing-key
    python engine/tools/make_developer_key.py show

**The key file is the developer console's authority over every box.** The
console (`dev_console.py`) signs each command with it, and a box obeys only
commands it signed. It is written once, outside this repository (default
``~/.visionguard/developer_signing_key.pem``), and never copied onto a box: a
box needs only the public half, which ``new-signing-key`` prints for
``engine/vg/developer/signing.py``. Back the file up: losing it means every
box needs an update with a new public half before the console can reach it.

This is not the licence signing key, and must never be the same file.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = ENGINE_DIR.parent
sys.path.insert(0, str(ENGINE_DIR))

DEFAULT_KEY = Path.home() / ".visionguard" / "developer_signing_key.pem"


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(REPO_DIR.resolve())
        return True
    except ValueError:
        return False


def public_hex(private) -> str:
    from cryptography.hazmat.primitives import serialization

    return private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def load(path: Path = DEFAULT_KEY):
    """The developer private key, or None when the file is missing."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if not path.exists():
        return None
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"{path} is not an Ed25519 key")
    return key


def new_signing_key(out: Path) -> int:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if _inside_repo(out):
        print(f"Refusing: {out} is inside the repository. The key file must never be committed.")
        return 2
    if out.exists():
        print(f"Refusing: {out} already exists. Replacing it would lock the console out of every box.")
        return 2
    private = Ed25519PrivateKey.generate()
    out.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
    print(f"Developer key written to {out}. Back it up; never put it on a box or in git.")
    print("Put this line in engine/vg/developer/signing.py:")
    print(f'DEV_PUBLIC_KEY_HEX = "{public_hex(private)}"')
    return 0


def show(path: Path) -> int:
    private = load(path)
    if private is None:
        print(f"No developer key at {path}. Run new-signing-key first.")
        return 2
    from vg.developer import signing

    mine = public_hex(private)
    print(f"Key file: {path}")
    print(f"Public half: {mine}")
    print("This checkout " + ("matches it." if signing.DEV_PUBLIC_KEY_HEX == mine
                              else "does NOT match it: boxes built from here refuse this PC."))
    return 0


#: Never in a package: folders a box keeps for itself (the helper leaves them
#: alone anyway) and folders a box never runs.
SKIP_PREFIXES = ("engine/data/", "website/", "design/", "models/", "runtime/")


def _git(*args: str, cwd: Path = REPO_DIR) -> bytes:
    import subprocess

    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True).stdout


def _files_at(sha: str) -> dict[str, bytes]:
    import io
    import tarfile

    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(_git("archive", "--format=tar", sha))) as tar:
        for member in tar.getmembers():
            if member.isfile() and not member.name.startswith(SKIP_PREFIXES):
                files[member.name] = tar.extractfile(member).read()
    return files


def _build_dist(sha: str) -> dict[str, bytes]:
    """Build web/dist for exactly `sha`, in a throwaway worktree that borrows
    this checkout's node_modules through a junction (removed afterwards)."""
    import shutil
    import subprocess
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="vg-package-"))
    tree = tmp / "tree"
    _git("worktree", "add", "--detach", str(tree), sha)
    link = tree / "web" / "node_modules"
    try:
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(REPO_DIR / "web" / "node_modules"), str(link))
        else:
            os.symlink(REPO_DIR / "web" / "node_modules", link, target_is_directory=True)
        npm = "npm.cmd" if sys.platform == "win32" else "npm"
        subprocess.run([npm, "run", "build"], cwd=tree / "web", check=True)
        dist = tree / "web" / "dist"
        return {f"web/dist/{p.relative_to(dist).as_posix()}": p.read_bytes()
                for p in dist.rglob("*") if p.is_file()}
    finally:
        if link.exists() or os.path.islink(link):
            os.rmdir(link) if sys.platform == "win32" else os.unlink(link)
        _git("worktree", "remove", "--force", str(tree))
        shutil.rmtree(tmp, ignore_errors=True)


def package_update(sha: str, line: str | None, dist: Path | None, out_dir: Path,
                   key_file: Path) -> int:
    from datetime import datetime, timezone

    from vg.developer import update

    private = load(key_file)
    if private is None:
        print(f"No developer key at {key_file}. Run new-signing-key first.")
        return 2
    full = _git("rev-parse", "--verify", f"{sha}^{{commit}}").decode().strip()
    files = _files_at(full)
    if dist is not None:
        files.update({f"web/dist/{p.relative_to(dist).as_posix()}": p.read_bytes()
                      for p in dist.rglob("*") if p.is_file()})
    else:
        print(f"Building web/dist for {full[:7]} (a minute or two)...")
        files.update(_build_dist(full))
    files["INSTALLED_COMMIT"] = (full[:7] + "\n").encode()
    data = update.build(files, full[:7], line or "", datetime.now(timezone.utc).isoformat(
        timespec="seconds"), private)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"visionguard-update-{full[:7]}.zip"
    out.write_bytes(data)
    print(f"Update package for {full[:7]}: {out} ({len(data) // 1024} KB, {len(files)} files).")
    print("Install it from the developer console: Version > Choose update file.")
    return 0


def sign_console(dist: Path, sha: str, key_file: Path) -> int:
    """Sign a built box console in place: writes manifest.json + manifest.sig
    into `dist`, which is then published at www.vision-guard.org/box/."""
    from datetime import datetime, timezone

    from vg.developer import console_update

    private = load(key_file)
    if private is None:
        print(f"No developer key at {key_file}. Run new-signing-key first.")
        return 2
    if not (dist / "index.html").is_file():
        print(f"{dist} is not a built console (no index.html).")
        return 2
    raw, sig = console_update.build_manifest(
        dist, sha, datetime.now(timezone.utc).isoformat(timespec="seconds"), private)
    (dist / "manifest.json").write_bytes(raw)
    (dist / "manifest.sig").write_bytes(sig)
    print(f"Signed the console {sha} in {dist} ({len(json.loads(raw)['files'])} files).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("new-signing-key", help="make the developer key file, once")
    gen.add_argument("--out", type=Path, default=DEFAULT_KEY)
    sh = sub.add_parser("show", help="print the public half and check this checkout")
    sh.add_argument("--key-file", type=Path, default=DEFAULT_KEY)
    pk = sub.add_parser("package-update", help="make a signed update package from a commit")
    pk.add_argument("sha", help="the commit to package, e.g. HEAD or ae6913b")
    pk.add_argument("--line", help="the branch name to show on the box")
    pk.add_argument("--dist", type=Path, help="an already built web/dist for that commit "
                                             "(default: build it in a temporary worktree)")
    pk.add_argument("--out", type=Path, default=Path.home() / "Downloads")
    pk.add_argument("--key-file", type=Path, default=DEFAULT_KEY)
    sc = sub.add_parser("sign-console", help="sign a built box console for www.vision-guard.org/box/")
    sc.add_argument("dist", type=Path, help="the console built with base / (web/dist)")
    sc.add_argument("sha", help="the commit it was built from")
    sc.add_argument("--key-file", type=Path, default=DEFAULT_KEY)
    args = parser.parse_args(argv)
    if args.command == "new-signing-key":
        return new_signing_key(args.out)
    if args.command == "sign-console":
        return sign_console(args.dist, args.sha, args.key_file)
    if args.command == "package-update":
        line = args.line
        if line is None:
            try:
                line = _git("rev-parse", "--abbrev-ref", "HEAD").decode().strip()
            except Exception:
                line = ""
        return package_update(args.sha, line, args.dist, args.out, args.key_file)
    return show(args.key_file)


if __name__ == "__main__":
    raise SystemExit(main())
