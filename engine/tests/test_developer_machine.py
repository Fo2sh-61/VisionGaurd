"""The Machine section (spec 032, P32-FR-020…023) and file parts (R7)."""

from __future__ import annotations

import hashlib
import io
import sys
import zipfile

import pytest

from vg.api.app import create_app
from vg.developer import machine, ops
from vg.developer.parts import PART_BYTES, PartError, Parts


@pytest.fixture
def app(user_store):
    app = create_app()
    app.state.users = user_store
    return app


# ------------------------------------------------------------------ readings

def test_every_tile_is_a_reading_or_a_reason():
    for name, tile in machine.tiles().items():
        assert (tile["value"] is None) == (tile["reason"] is not None), name
        if tile["value"] is not None:
            assert tile["value"] >= 0, name


def test_an_unreadable_temperature_says_why_never_zero(monkeypatch, tmp_path):
    monkeypatch.setattr(machine, "Path", lambda p: tmp_path / "nothing-here")
    tile = machine.temperature()
    assert tile["value"] is None and "temperature" in tile["reason"]


def test_the_memory_breakdown_adds_up():
    b = machine.breakdown()
    if b["reason"] is None:
        assert b["ask"] >= 0 and b["engine"] > 0
        assert abs(b["ask"] + b["engine"] + b["system"] + b["free"] - b["total"]) < 1.0


def test_the_log_tail_and_errors_only(tmp_path, monkeypatch):
    log = tmp_path / "engine.log"
    log.write_text("\n".join(f"12:00:{i:02d} line {i}" for i in range(50))
                   + "\n12:01:00 tracking failed to start\n", encoding="utf-8")
    monkeypatch.setenv("VG_LOG_FILE", str(log))
    assert machine.log_tail(5)["lines"][-1].endswith("tracking failed to start")
    errors = machine.log_tail(50, errors_only=True)
    assert errors["lines"] == ["12:01:00 tracking failed to start"]


def test_no_log_file_is_a_plain_reason(monkeypatch):
    monkeypatch.setattr(machine, "LOG_CANDIDATES", (lambda: None,))
    answer = machine.log_tail(10)
    assert answer["lines"] == [] and "No engine log" in answer["reason"]


# -------------------------------------------------------------------- bundle

def test_the_bundle_holds_no_secrets(tmp_path, monkeypatch):
    log = tmp_path / "engine.log"
    log.write_text("opening rtsp://admin:hunter2@10.0.0.5/stream\npassword: hunter2\n",
                   encoding="utf-8")
    monkeypatch.setenv("VG_LOG_FILE", str(log))
    data = machine.support_bundle({"ok": True}, {"plan": {"plan": "pro"}})
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = set(zf.namelist())
        everything = b"".join(zf.read(n) for n in names)
    assert {"engine.log", "versions.json", "readings.json", "README.txt"} <= names
    assert not any(n.endswith((".env", ".db", ".jpg", ".png", ".pem")) for n in names)
    assert b"hunter2" not in everything
    assert b"GMAIL_APP_PASSWORD=" not in everything      # an .env line, never copied


def test_redact_hides_credentials_and_secret_values():
    text = "source: rtsp://user:pa55@cam/1\napi_key: abc\nname: Main gate\n"
    out = machine.redact(text)
    assert "pa55" not in out and "abc" not in out and "Main gate" in out


# --------------------------------------------------------------------- parts

def test_a_download_comes_back_whole_in_parts(tmp_path):
    parts = Parts(tmp_path)
    data = bytes(range(256)) * ((PART_BYTES * 2 + 1000) // 256)
    offered = parts.offer(data, "bundle", "b.zip")
    assert offered["parts"] == 3
    joined = b"".join(parts.part(offered["fileId"], n) for n in range(offered["parts"]))
    assert hashlib.sha256(joined).hexdigest() == offered["sha256"]
    with pytest.raises(PartError):
        parts.part(offered["fileId"], 3)


def test_an_upload_is_checked_part_by_part_and_whole(tmp_path):
    parts = Parts(tmp_path)
    data = b"x" * (PART_BYTES + 10)
    up = parts.begin("update", len(data), hashlib.sha256(data).hexdigest(), "u.vgu")
    with pytest.raises(PartError, match="should be"):
        parts.put(up["uploadId"], 1, b"short")
    parts.put(up["uploadId"], 0, data[:PART_BYTES])
    with pytest.raises(PartError, match="missing"):
        parts.finish(up["uploadId"])
    parts.put(up["uploadId"], 1, b"y" * 10)          # right length, wrong bytes
    with pytest.raises(PartError, match="changed"):
        parts.finish(up["uploadId"])
    parts.put(up["uploadId"], 1, data[PART_BYTES:])
    assert parts.finish(up["uploadId"])["size"] == len(data)
    assert parts.path_of(up["uploadId"], "update").read_bytes() == data
    with pytest.raises(PartError, match="not a backup"):
        parts.path_of(up["uploadId"], "backup")


def test_odd_ids_never_reach_the_disk(tmp_path):
    with pytest.raises(PartError):
        Parts(tmp_path).info("../../engine.yaml")


def test_old_files_are_swept(tmp_path):
    parts = Parts(tmp_path)
    offered = parts.offer(b"abc", "bundle", "b.zip")
    parts.sweep(now=10 ** 12)
    with pytest.raises(PartError):
        parts.info(offered["fileId"])


# ----------------------------------------------------------- the API, signed

def test_machine_answers_readings_and_says_if_restart_is_possible(app, dev_client):
    body = dev_client(app).get("/developer/machine").json()
    assert set(body["tiles"]) == {"memory", "gpu", "temperature", "disk", "uptime"}
    if not sys.platform.startswith("linux"):
        assert body["canRestart"]["ok"] is False
        assert body["canRestart"]["reason"].startswith("Not on this machine")


def test_a_bundle_is_logged_first_and_downloads_in_parts(app, dev_client, tmp_path):
    client = dev_client(app)
    app.state.developer_parts = Parts(tmp_path / "parts")
    offered = client.post("/developer/bundle").json()
    assert offered["kind"] == "bundle" and offered["size"] > 0
    data = b"".join(client.get(f"/developer/files/{offered['fileId']}/parts/{n}").content
                    for n in range(offered["parts"]))
    assert hashlib.sha256(data).hexdigest() == offered["sha256"]
    entry = app.state.developer.recent(5)[0]
    assert entry["action"] == "bundle" and entry["outcome"].startswith("done")


def test_restart_where_it_cannot_run_is_a_409_with_the_reason(app, dev_client, monkeypatch):
    monkeypatch.setattr(ops, "can_run", lambda now=None: ops.Ability(False, "Not on this machine: test"))
    r = dev_client(app).post("/developer/restart", json={"target": "engine"})
    assert r.status_code == 409 and "Not on this machine" in r.json()["detail"]


def test_restart_starts_the_helper_after_logging(app, dev_client, monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(ops, "can_run", lambda now=None: ops.Ability(True, None))
    monkeypatch.setattr(ops, "DATA", tmp_path)
    monkeypatch.setattr(ops, "RESULT", tmp_path / "helper-result.json")
    monkeypatch.setattr(ops, "start_helper", lambda action, *a: started.append(
        (action, app.state.developer.recent(1)[0]["action"])) or "unit")
    r = dev_client(app).post("/developer/restart", json={"target": "box"})
    assert r.status_code == 202 and "reboot" in r.json()["message"].lower()
    assert started == [("reboot", "reboot")]       # the log row existed first


def test_the_helper_command_runs_outside_the_engine(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(ops, "can_run", lambda now=None: ops.Ability(True, None))
    monkeypatch.setattr(ops, "DATA", tmp_path)
    monkeypatch.setattr(ops, "RESULT", tmp_path / "helper-result.json")
    ops.start_helper("restart", runner=lambda cmd, **kw: calls.append((cmd, kw)))
    cmd, kw = calls[0]
    assert cmd[:3] == ["sudo", "-n", "systemd-run"] and "--collect" in cmd
    assert cmd[-1] == "restart" and kw["start_new_session"] is True
    assert ops.last_result()["outcome"] == "running"
