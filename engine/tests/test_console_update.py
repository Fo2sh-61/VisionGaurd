"""The box updates its own console from the website (7 Dec 2026).

Signed by the developer key, every file checked, swapped in whole; anything
wrong leaves the running console exactly as it was.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

from vg.developer import console_update as cu  # noqa: E402

BASE = "https://example.test/box/"


@pytest.fixture
def key():
    return Ed25519PrivateKey.generate()


def _write(folder: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)


def _site(tmp_path: Path, key, files: dict[str, bytes], sha: str = "abc1234"):
    """A published console: the fetch function and the list of URLs it served."""
    pub = tmp_path / "published"
    _write(pub, files)
    raw, sig = cu.build_manifest(pub, sha, "2026-12-07T00:00:00+00:00", key)
    served = {BASE + "manifest.json": raw, BASE + "manifest.sig": sig}
    served.update({BASE + name: data for name, data in files.items()})
    asked: list[str] = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        if url not in served:
            raise OSError(f"404 {url}")
        return served[url]

    return fetch, served, asked


def _running(tmp_path: Path, files: dict[str, bytes]) -> Path:
    folder = tmp_path / "web" / "dist"
    _write(folder, files)
    return folder


def _read(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


NEW = {"index.html": b"<html>new</html>", "assets/index-NEW.js": b"new()", "intro/vg-intro.mp3": b"ding"}
OLD = {"index.html": b"<html>old</html>", "assets/index-OLD.js": b"old()", "intro/vg-intro.mp3": b"ding"}


def test_new_version_is_put_in_place_whole(tmp_path, key):
    fetch, _, asked = _site(tmp_path, key, NEW)
    folder = _running(tmp_path, OLD)
    assert cu.update_once(folder, BASE, key.public_key(), fetch) == "abc1234"
    on_disk = _read(folder)
    assert on_disk.pop(cu.MARKER).strip() == b"abc1234"
    assert on_disk == NEW  # the old script is gone, nothing half-copied
    # the unchanged sound was copied from the running console, not downloaded
    assert BASE + "intro/vg-intro.mp3" not in asked
    assert not folder.with_name("dist.new").exists() and not folder.with_name("dist.old").exists()


def test_same_version_changes_nothing(tmp_path, key):
    fetch, _, asked = _site(tmp_path, key, NEW)
    folder = _running(tmp_path, OLD)
    cu.update_once(folder, BASE, key.public_key(), fetch)
    asked.clear()
    assert cu.update_once(folder, BASE, key.public_key(), fetch) is None
    assert asked == [BASE + "manifest.json", BASE + "manifest.sig"]


def test_wrong_signature_leaves_the_console_alone(tmp_path, key):
    fetch, _, _ = _site(tmp_path, Ed25519PrivateKey.generate(), NEW)
    folder = _running(tmp_path, OLD)
    with pytest.raises(cu.BadUpdate, match="not signed"):
        cu.update_once(folder, BASE, key.public_key(), fetch)
    assert _read(folder) == OLD


def test_a_changed_file_is_refused_and_nothing_moves(tmp_path, key):
    fetch, served, _ = _site(tmp_path, key, NEW)
    served[BASE + "assets/index-NEW.js"] = b"tampered()"
    folder = _running(tmp_path, OLD)
    with pytest.raises(cu.BadUpdate, match="does not match"):
        cu.update_once(folder, BASE, key.public_key(), fetch)
    assert _read(folder) == OLD
    assert not folder.with_name("dist.new").exists()


def test_a_path_outside_the_folder_is_refused(tmp_path, key):
    fetch, served, _ = _site(tmp_path, key, NEW)
    raw = served[BASE + "manifest.json"].replace(b'"assets/index-NEW.js"', b'"../evil.js"')
    served[BASE + "manifest.json"] = raw
    served[BASE + "manifest.sig"] = key.sign(raw).hex().encode()
    folder = _running(tmp_path, OLD)
    with pytest.raises(cu.BadUpdate, match="outside"):
        cu.update_once(folder, BASE, key.public_key(), fetch)
    assert _read(folder) == OLD


def test_offline_is_reported_not_raised(tmp_path, key):
    def offline(url: str) -> bytes:
        raise OSError("network unreachable")

    folder = _running(tmp_path, OLD)
    updater = cu.ConsoleUpdater(folder, BASE, key.public_key(), offline)
    updater.check()
    status = updater.status()
    assert status["on"] is True and status["checked"]
    assert "network unreachable" in status["error"]
    assert _read(folder) == OLD


def test_the_updater_reports_what_it_installed(tmp_path, key):
    fetch, _, _ = _site(tmp_path, key, NEW)
    folder = _running(tmp_path, OLD)
    updater = cu.ConsoleUpdater(folder, BASE, key.public_key(), fetch)
    updater.check()
    status = updater.status()
    assert status["installed"] == "abc1234" and status["updated"] and status["error"] is None
