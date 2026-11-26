"""Signed update packages and the Version commands (spec 032, P32-FR-030…032)."""

from __future__ import annotations

import hashlib
import io
import zipfile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vg.api.app import create_app
from vg.developer import ops, update

FILES = {"engine/requirements.txt": b"fastapi\n", "engine/vg/x.py": b"print(1)\n",
         "web/dist/index.html": b"<html></html>"}


@pytest.fixture
def key():
    return Ed25519PrivateKey.generate()


def _package(key, files=None, tmp_path=None):
    data = update.build(files or FILES, "abc1234", "console-v2-jetson", "2026-11-26T00:00:00Z", key)
    path = tmp_path / "u.zip"
    path.write_bytes(data)
    return path


def test_a_signed_package_is_staged_whole(key, tmp_path):
    path = _package(key, tmp_path=tmp_path)
    manifest = update.check_and_stage(path, tmp_path / "staging", key.public_key(),
                                      hashlib.sha256(b"fastapi\n").hexdigest())
    assert manifest["sha"] == "abc1234"
    assert (tmp_path / "staging" / "files" / "engine" / "vg" / "x.py").read_bytes() == b"print(1)\n"


def test_signed_by_another_key_is_refused(key, tmp_path):
    path = _package(Ed25519PrivateKey.generate(), tmp_path=tmp_path)
    with pytest.raises(update.BadUpdate, match="not signed by the developer key"):
        update.check_and_stage(path, tmp_path / "s", key.public_key(), None)
    assert not (tmp_path / "s").exists()


def test_one_changed_byte_is_refused(key, tmp_path):
    path = _package(key, tmp_path=tmp_path)
    src = zipfile.ZipFile(path)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == "files/engine/vg/x.py":
                data = b"print(2)\n"
            dst.writestr(item, data)
    src.close()
    path.write_bytes(out.getvalue())
    with pytest.raises(update.BadUpdate, match="changed after the package was signed"):
        update.check_and_stage(path, tmp_path / "s", key.public_key(),
                               hashlib.sha256(b"fastapi\n").hexdigest())


def test_new_python_packages_are_refused(key, tmp_path):
    path = _package(key, tmp_path=tmp_path)
    with pytest.raises(update.BadUpdate, match="different Python packages"):
        update.check_and_stage(path, tmp_path / "s", key.public_key(), "something-else")


def test_a_path_outside_the_install_is_refused(key, tmp_path):
    path = _package(key, {"../evil.sh": b"x"}, tmp_path)
    with pytest.raises(update.BadUpdate, match="outside the install folder"):
        update.check_and_stage(path, tmp_path / "s", key.public_key(), None)


def test_not_a_package_is_refused(key, tmp_path):
    (tmp_path / "x.zip").write_bytes(b"hello")
    with pytest.raises(update.BadUpdate, match="not a VisionGuard update"):
        update.check_and_stage(tmp_path / "x.zip", tmp_path / "s", key.public_key(), None)


@pytest.fixture
def app(user_store):
    app = create_app()
    app.state.users = user_store
    return app


def test_install_hands_the_staged_files_to_the_helper(app, dev_client, monkeypatch, tmp_path):
    from vg.developer import signing
    from vg.developer.parts import Parts

    client = dev_client(app)
    app.state.developer_parts = Parts(tmp_path / "parts")
    monkeypatch.setattr(ops, "can_run", lambda now=None: ops.Ability(True, None))
    monkeypatch.setattr(ops, "DATA", tmp_path / "dev")
    monkeypatch.setattr(update, "requirements_hash", lambda root=None: None)
    started = []
    monkeypatch.setattr(ops, "start_helper", lambda *args: started.append(args) or "unit")
    data = update.build(FILES, "abc1234", "line", "now", client.key)
    up = client.post("/developer/uploads", json={"kind": "update", "size": len(data),
                                                  "sha256": hashlib.sha256(data).hexdigest()}).json()
    assert client.put(f"/developer/uploads/{up['uploadId']}/parts/0", content=data,
                      headers={"content-type": "application/octet-stream"}).status_code == 204
    assert client.post(f"/developer/uploads/{up['uploadId']}/finish").status_code == 200
    r = client.post("/developer/update", json={"uploadId": up["uploadId"]})
    assert r.status_code == 202, r.text
    action, staged, sha, line = started[0]
    assert action == "install" and sha == "abc1234" and staged.endswith("files")
    assert signing.DEV_PUBLIC_KEY_HEX  # the box checked with the (test) developer key


def test_an_unsigned_upload_never_reaches_the_helper(app, dev_client, monkeypatch, tmp_path):
    from vg.developer.parts import Parts

    client = dev_client(app)
    app.state.developer_parts = Parts(tmp_path / "parts")
    monkeypatch.setattr(ops, "can_run", lambda now=None: ops.Ability(True, None))
    monkeypatch.setattr(ops, "DATA", tmp_path / "dev")
    started = []
    monkeypatch.setattr(ops, "start_helper", lambda *args: started.append(args))
    data = update.build(FILES, "abc1234", "line", "now", Ed25519PrivateKey.generate())
    up = client.post("/developer/uploads", json={"kind": "update", "size": len(data),
                                                  "sha256": hashlib.sha256(data).hexdigest()}).json()
    client.put(f"/developer/uploads/{up['uploadId']}/parts/0", content=data)
    client.post(f"/developer/uploads/{up['uploadId']}/finish")
    r = client.post("/developer/update", json={"uploadId": up["uploadId"]})
    assert r.status_code == 400 and "not signed" in r.json()["detail"]
    assert started == []
    assert app.state.developer.recent(1)[0]["action"] == "update.refused"


def test_version_says_what_is_installed(tmp_path, monkeypatch):
    (tmp_path / "INSTALLED_COMMIT").write_text("ae6913b\n")
    (tmp_path / "INSTALLED_LINE").write_text("console-v2-jetson\n")
    view = update.version(tmp_path)
    assert view["installed"]["sha"] == "ae6913b" and view["installed"]["line"] == "console-v2-jetson"
    assert view["previous"] is None
