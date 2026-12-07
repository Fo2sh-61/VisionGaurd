"""Signed update packages (spec 032, P32-FR-030…032; research R8).

A package is one zip made on the owner's PC by
`make_developer_key.py package-update <sha>`:

    manifest.json   {"kind": "visionguard-update", "v": 1, "sha", "line",
                     "made", "requirements": <sha256 of engine/requirements.txt>,
                     "files": {"<path>": "<sha256>", ...}}
    manifest.sig    Ed25519 signature over manifest.json's exact bytes, made
                    with the developer key file
    files/<path>    every file of that commit, plus the built web/dist

The box checks the signature, then every file against the manifest, then
that the Python packages did not change, and only then stages the files for
`tools/vg-helper.sh install`. Anything wrong is refused before the running
version is touched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

from vg import config as vgconfig
from vg.developer import signing

KIND = "visionguard-update"


class BadUpdate(ValueError):
    """A plain reason the package is refused."""


def requirements_hash(root: Path | None = None) -> str | None:
    path = (root or vgconfig.REPO_DIR) / "engine" / "requirements.txt"
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def build(files: dict[str, bytes], sha: str, line: str, made: str, private_key) -> bytes:
    """Owner's PC: the package bytes for these files (path -> content)."""
    import io

    manifest = {
        "kind": KIND, "v": 1, "sha": sha, "line": line, "made": made,
        "requirements": hashlib.sha256(files.get("engine/requirements.txt", b"")).hexdigest()
        if "engine/requirements.txt" in files else None,
        "files": {path: hashlib.sha256(data).hexdigest() for path, data in sorted(files.items())},
    }
    raw = json.dumps(manifest, indent=1, sort_keys=True).encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", raw)
        zf.writestr("manifest.sig", signing.sign_bytes(private_key, raw).hex())
        for path, data in sorted(files.items()):
            zf.writestr(f"files/{path}", data)
    return out.getvalue()


def check_and_stage(package: Path, staging: Path, public_key=None,
                    installed_requirements: str | None = None) -> dict[str, Any]:
    """Check a package; on success unpack its files into `staging/files` and
    return the manifest. Raises `BadUpdate`; nothing is staged then."""
    public_key = public_key if public_key is not None else signing.built_in_public_key()
    try:
        zf = zipfile.ZipFile(package)
    except zipfile.BadZipFile:
        raise BadUpdate("that file is not a VisionGuard update (not a zip)") from None
    with zf:
        try:
            raw = zf.read("manifest.json")
            signature = bytes.fromhex(zf.read("manifest.sig").decode("ascii").strip())
        except (KeyError, ValueError):
            raise BadUpdate("that file is not a VisionGuard update (no signed manifest)") from None
        if not signing.verify_bytes(public_key, raw, signature):
            raise BadUpdate("it was not signed by the developer key, or it was changed")
        manifest = json.loads(raw)
        if manifest.get("kind") != KIND or manifest.get("v") != 1:
            raise BadUpdate("it is a kind of package this box does not know")
        listed: dict[str, str] = manifest.get("files") or {}
        present = {n[len("files/"):] for n in zf.namelist() if n.startswith("files/") and not n.endswith("/")}
        if present != set(listed):
            raise BadUpdate("its files do not match its manifest")
        for name in listed:
            if name.startswith(("/", "\\")) or ".." in Path(name).parts:
                raise BadUpdate(f"it holds a file outside the install folder: {name}")
        installed_requirements = (installed_requirements if installed_requirements is not None
                                  else requirements_hash())
        if manifest.get("requirements") and installed_requirements and \
                manifest["requirements"] != installed_requirements:
            raise BadUpdate("it needs different Python packages than this box has; "
                            "install it over SSH")
        if staging.exists():
            shutil.rmtree(staging)
        target = staging / "files"
        for name, digest in listed.items():
            data = zf.read(f"files/{name}")
            if hashlib.sha256(data).hexdigest() != digest:
                shutil.rmtree(staging, ignore_errors=True)
                raise BadUpdate(f"{name} was changed after the package was signed")
            out = target / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
    return manifest


def version(root: Path | None = None) -> dict[str, Any]:
    from vg.developer import console_update, machine, ops

    root = root or vgconfig.REPO_DIR
    installed = root / "INSTALLED_COMMIT"
    line_file = root / "INSTALLED_LINE"
    previous = root.parent / "visionguard-releases" / "previous" / "INSTALLED_COMMIT"
    when = None
    try:
        from datetime import datetime, timezone

        when = datetime.fromtimestamp(installed.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    except OSError:
        pass
    versions = machine.versions()
    system = ", ".join(x for x in (versions.get("l4t"), f"TensorRT {versions['tensorrt']}"
                                   if versions.get("tensorrt") else None,
                                   f"Python {versions['python']}") if x)
    ability = ops.can_run()
    return {
        "installed": {"sha": ops.installed_commit(root), "date": when,
                      "line": line_file.read_text(encoding="utf-8").strip() if line_file.is_file() else None},
        "previous": {"sha": previous.read_text(encoding="utf-8").strip()} if previous.is_file() else None,
        "system": system or versions.get("platform"),
        "lastAction": ops.last_result(),
        "canInstall": {"ok": ability.ok, "reason": ability.reason},
        # The console's own self-update from the website (console_update.py).
        "console": console_update.current.status() if console_update.current is not None
        else {"on": False},
    }
