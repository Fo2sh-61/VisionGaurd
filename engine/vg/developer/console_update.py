"""The box keeps its own console up to date (owner, 7 Dec 2026: "updates go
to all VGs, that including boxes").

Every publish of the website also puts the box's build of the console at
`https://www.vision-guard.org/box/`, with

    manifest.json   {"kind": "visionguard-console", "v": 1, "sha", "made",
                     "files": {"<path>": "<sha256>", ...}}
    manifest.sig    hex Ed25519 signature over manifest.json's exact bytes,
                    made with the developer key (the same key as spec 032's
                    update packages)

A box that serves its console (`VG_CONSOLE_DIR` set) looks there every ten
minutes. A new version is checked before anything is touched: the signature
against the key built into this engine, every path inside the folder, every
file against its hash. Only then is the new folder put in place, in one
rename, so a page is always served from a whole version, never half of one.
Files that did not change are copied from the running console, not
downloaded again.

Only the console - files the website already serves to anyone. Engine code
is never published on the website (its repository is public); engine updates
stay with the developer console's signed packages. Nothing restarts: the
engine reads the console's files from disk on every request.

`VG_CONSOLE_UPDATES=0` turns it off; `VG_CONSOLE_UPDATE_URL` points it
elsewhere. What happened last is in `status()`, shown on the developer
console's Version page (constitution: a subsystem that fails says so).
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from vg.developer import signing

log = logging.getLogger(__name__)

KIND = "visionguard-console"
DEFAULT_URL = "https://www.vision-guard.org/box/"
MARKER = "console-version.txt"  # inside the console folder: the version it holds
CHECK_EVERY_S = 10 * 60
FIRST_AFTER_S = 60
MAX_FILE_BYTES = 30 * 1024 * 1024

Fetch = Callable[[str], bytes]


class BadUpdate(ValueError):
    """A plain reason the new console was not put in place."""


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache",
                                                   "User-Agent": "VisionGuard-box"})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed https URL
        data = response.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise BadUpdate(f"{url} is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    return data


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_manifest(dist: Path, sha: str, made: str, private_key) -> tuple[bytes, bytes]:
    """Owner's PC: (manifest.json bytes, manifest.sig bytes) for a built console."""
    files = {p.relative_to(dist).as_posix(): _sha(p.read_bytes())
             for p in sorted(dist.rglob("*")) if p.is_file()
             and p.name not in ("manifest.json", "manifest.sig", MARKER)}
    raw = json.dumps({"kind": KIND, "v": 1, "sha": sha, "made": made, "files": files},
                     indent=1, sort_keys=True).encode("utf-8")
    return raw, signing.sign_bytes(private_key, raw).hex().encode("ascii")


def installed_version(folder: Path) -> str | None:
    try:
        return (folder / MARKER).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def update_once(folder: Path, base_url: str, public_key=None, fetch: Fetch = _fetch) -> str | None:
    """One look. Returns the new version's sha when one was put in place,
    None when the console was already current. Raises `BadUpdate`; the
    running console is untouched then."""
    public_key = public_key if public_key is not None else signing.built_in_public_key()
    if public_key is None:
        raise BadUpdate("this engine has no developer key built in")
    base = base_url if base_url.endswith("/") else base_url + "/"
    raw = fetch(base + "manifest.json")
    try:
        signature = bytes.fromhex(fetch(base + "manifest.sig").decode("ascii").strip())
    except ValueError:
        raise BadUpdate("the website's console has no readable signature") from None
    if not signing.verify_bytes(public_key, raw, signature):
        raise BadUpdate("the website's console was not signed by the developer key")
    manifest = json.loads(raw)
    if manifest.get("kind") != KIND or manifest.get("v") != 1:
        raise BadUpdate("the website offers a kind of console this box does not know")
    sha = str(manifest.get("sha") or "")
    files: dict[str, str] = manifest.get("files") or {}
    if not sha or "index.html" not in files:
        raise BadUpdate("the website's console manifest is incomplete")
    for name in files:
        if name.startswith(("/", "\\")) or ".." in Path(name).parts or ":" in name:
            raise BadUpdate(f"it names a file outside the console folder: {name}")
    if installed_version(folder) == sha:
        return None

    fresh = folder.with_name(folder.name + ".new")
    old = folder.with_name(folder.name + ".old")
    shutil.rmtree(fresh, ignore_errors=True)
    try:
        for name, digest in files.items():
            local = folder / name
            data = None
            if local.is_file():
                current = local.read_bytes()
                if _sha(current) == digest:
                    data = current
            if data is None:
                data = fetch(base + name)
                if _sha(data) != digest:
                    raise BadUpdate(f"{name} does not match the signed manifest")
            out = fresh / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
        (fresh / MARKER).write_text(sha + "\n", encoding="utf-8")
    except BaseException:
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    # The swap: two renames, the gap between them a few microseconds.
    shutil.rmtree(old, ignore_errors=True)
    if folder.exists():
        folder.rename(old)
    fresh.rename(folder)
    shutil.rmtree(old, ignore_errors=True)
    return sha


class ConsoleUpdater:
    """The background look, every CHECK_EVERY_S, for the box's console."""

    def __init__(self, folder: Path, base_url: str = DEFAULT_URL, public_key=None,
                 fetch: Fetch = _fetch):
        self.folder = folder
        self.base_url = base_url
        self._public_key = public_key
        self._fetch = fetch
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {"installed": installed_version(folder), "checked": None,
                                       "updated": None, "error": None}

    def check(self) -> None:
        when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        try:
            sha = update_once(self.folder, self.base_url, self._public_key, self._fetch)
            error = None
        except BadUpdate as exc:
            sha, error = None, f"Not updated: {exc}."
        except Exception as exc:  # offline, website down, disk full
            sha, error = None, f"Could not check for a new console: {exc}"
        with self._lock:
            self._state["checked"] = when
            self._state["error"] = error
            if sha:
                self._state["installed"] = sha
                self._state["updated"] = when
        if sha:
            log.info("console updated itself to %s", sha)
        elif error:
            log.warning("console update: %s", error)

    def start(self) -> None:
        def loop() -> None:
            if self._stop.wait(FIRST_AFTER_S):
                return
            while True:
                self.check()
                if self._stop.wait(CHECK_EVERY_S):
                    return

        self._thread = threading.Thread(target=loop, name="console-update", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {"on": True, "from": self.base_url, **self._state}


#: The running box's updater, for the Version page; None when off.
current: ConsoleUpdater | None = None
