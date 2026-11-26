"""Site setup and Data & accounts (spec 032, P32-FR-050…061)."""

from __future__ import annotations

import os

import pytest

from vg.api.app import create_app
from vg.developer import data


# ----------------------------------------------------------------- the .env

def test_set_env_keeps_every_other_byte_and_the_line_endings(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    original = (b"# cameras\r\nVG_RTSP_1=rtsp://x\r\n# GMAIL_USER\r\n"
                b"VG_VAPID_PUBLIC=abc\r\n")
    env.write_bytes(original)
    monkeypatch.delenv("GMAIL_USER", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    data.set_env({"GMAIL_USER": "alerts@example.com",
                  "GMAIL_APP_PASSWORD": "abcdabcdabcdabcd"}, env)
    after = env.read_bytes()
    assert after == (b"# cameras\r\nVG_RTSP_1=rtsp://x\r\nGMAIL_USER=alerts@example.com\r\n"
                     b"VG_VAPID_PUBLIC=abc\r\nGMAIL_APP_PASSWORD=abcdabcdabcdabcd\r\n")
    assert os.environ["GMAIL_USER"] == "alerts@example.com"
    assert data.email_sender() == {"address": "alerts@example.com", "set": True}


@pytest.mark.parametrize("address,password,ok", [
    ("alerts@example.com", "abcd efgh ijkl mnop", True),
    ("not-an-address", None, False),
    ("alerts@example.com", "short", False),
    ("alerts@example.com", "abcd1234abcd1234", False),
])
def test_gmail_checks(address, password, ok):
    assert (data.check_gmail(address, password) is None) is ok


# --------------------------------------------------------------- site setup

class _Site:
    def __init__(self):
        from vg.api import schemas as S

        self.profile = S.SchoolProfile(name="IBCC", hours_from="08:00", hours_to="16:00",
                                       term_from="", term_to="", late_cutoff="08:15",
                                       timezone="Africa/Cairo", working_days=[0, 1, 2],
                                       timezone_choices=["Africa/Cairo", "UTC"])
        self.saved = []

    def school_profile(self):
        return self.profile

    def save_site_settings(self, actor, body):
        if body.hours_from and body.hours_from > (body.hours_to or "99"):
            raise ValueError("the day ends before it starts")
        self.saved.append((actor, body.name, body.timezone))
        self.profile = self.profile.model_copy(update={
            k: v for k, v in body.model_dump(exclude_none=True).items()})
        return self.profile


@pytest.fixture
def app(user_store, monkeypatch, tmp_path):
    from vg.api import app as app_module

    monkeypatch.setattr(app_module, "_store", _Site())
    monkeypatch.setattr(data, "ENV_FILE", tmp_path / ".env")
    app = create_app()          # reads this PC's real engine/.env into os.environ
    app.state.users = user_store
    # After create_app, never before: the real Gmail sender must never be used
    # by a test (one test email reached the real inbox before this was moved).
    for key in ("GMAIL_USER", "GMAIL_APP_PASSWORD"):
        monkeypatch.setenv(key, "")
    from vg.alerts import providers

    def no_mail(self, message, destination):
        raise AssertionError("a test tried to send a real email")
    monkeypatch.setattr(providers.GmailSender, "send", no_mail)
    return app


def test_site_view_never_returns_the_password(app, dev_client):
    client = dev_client(app)
    r = client.post("/developer/site", json={
        "name": "IBCC", "timezone": "Africa/Cairo", "hoursFrom": "07:30", "hoursTo": "15:00",
        "language": "ar", "emailAddress": "alerts@example.com",
        "emailPassword": "abcd efgh ijkl mnop"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["hoursFrom"] == "07:30" and body["language"] == "ar"
    assert body["email"] == {"address": "alerts@example.com", "set": True}
    assert "abcd" not in r.text and "abcd" not in client.get("/developer/site").text
    entry = app.state.developer.recent(1)[0]
    assert entry["action"] == "site.save" and "abcd" not in (entry["detail"] or "")


def test_a_site_save_the_site_refuses_is_a_422_and_logged(app, dev_client):
    r = dev_client(app).post("/developer/site", json={
        "name": "IBCC", "timezone": "Africa/Cairo", "hoursFrom": "17:00", "hoursTo": "08:00",
        "language": "en"})
    assert r.status_code == 422 and "ends before" in r.json()["detail"]
    assert app.state.developer.recent(1)[0]["outcome"].startswith("refused")


def test_test_email_without_a_sender_says_so(app, dev_client):
    body = dev_client(app).post("/developer/site/test-email").json()
    assert body["sent"] is False and body["reason"].startswith("Not set")


# ----------------------------------------------------------- data & accounts

def test_a_one_time_password_signs_in_and_ends_old_sessions(user_store):
    user = user_store.create_user("x@test.local", "X", "it", "a-long-enough-password")
    old, _ = user_store.start_session(user)
    password = user_store.set_one_time_password(user.id)
    assert len(password) == 14 and user_store.user_for_token(old) is None
    assert user_store.authenticate("x@test.local", password) is not None
    assert user_store.authenticate("x@test.local", "a-long-enough-password") is None


def _engine_dir(tmp_path):
    import sqlite3

    engine = tmp_path / "engine"
    (engine / "data" / "remote").mkdir(parents=True)
    (engine / "data" / "remote" / "site_key.pem").write_text("KEY")
    (engine / ".env").write_text("GMAIL_USER=a@b.c\n")
    (engine / "engine.yaml").write_text("remote:\n  enabled: true\n")
    db = engine / "data" / "visionguard.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE person (id TEXT, name TEXT);"
        "INSERT INTO person VALUES ('p1', 'Ali');"
        "CREATE TABLE sighting (id INTEGER, photo TEXT);"
        "CREATE TABLE zone_scene (id INTEGER, clip TEXT);"
        "CREATE TABLE weapon_scene (id INTEGER, clip TEXT);")
    clips = engine / "data" / "clips"
    clips.mkdir()
    for name in ("zone1.mp4", "weapon1.mp4", "shared.mp4"):
        (clips / name).write_bytes(b"x")
    conn.executemany("INSERT INTO sighting VALUES (?, ?)", [(1, None), (2, None)])
    conn.executemany("INSERT INTO zone_scene VALUES (?, ?)",
                     [(1, "clips/zone1.mp4"), (2, "clips/shared.mp4")])
    conn.executemany("INSERT INTO weapon_scene VALUES (?, ?)",
                     [(1, "clips/weapon1.mp4"), (2, "clips/shared.mp4")])
    conn.commit()
    conn.close()
    return engine, db


def test_a_backup_restores_only_on_its_own_box(tmp_path):
    engine, db = _engine_dir(tmp_path)
    made = data.make_backup("VG-0000-0001", "ae6913b", engine, db)
    zipped = tmp_path / "backup.zip"
    zipped.write_bytes(made)
    names = data.stage_backup(zipped, "VG-0000-0001", tmp_path / "staging")
    assert set(names) == {"data/visionguard.db", "data/remote/site_key.pem", ".env", "engine.yaml"}
    assert (tmp_path / "staging" / "data" / "remote" / "site_key.pem").read_text() == "KEY"
    with pytest.raises(data.BadBackup, match="made on box VG-0000-0001"):
        data.stage_backup(zipped, "VG-0000-0002", tmp_path / "staging2")
    (tmp_path / "junk.zip").write_bytes(b"not a zip")
    with pytest.raises(data.BadBackup, match="not a VisionGuard backup"):
        data.stage_backup(tmp_path / "junk.zip", "VG-0000-0001", tmp_path / "staging3")


def test_clearing_test_data_never_touches_weapon_alerts(tmp_path):
    import sqlite3

    engine, db = _engine_dir(tmp_path)
    removed = data.clear_test_data(db, engine / "data")
    assert removed["sighting"] == 2 and removed["zone_scene"] == 2
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT count(*) FROM weapon_scene").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM person").fetchone()[0] == 1
    conn.close()
    clips = engine / "data" / "clips"
    assert not (clips / "zone1.mp4").exists()
    assert (clips / "weapon1.mp4").exists() and (clips / "shared.mp4").exists()


def test_clear_needs_the_word(app, dev_client):
    r = dev_client(app).post("/developer/clear", json={"confirm": "clear"})
    assert r.status_code == 422 and "CLEAR" in r.json()["detail"]


def test_new_accounts_start_in_the_default_language(user_store):
    user_store.default_language = lambda: "ar"
    user = user_store.create_user("x@test.local", "X", "it", "a-long-enough-password")
    assert user.language == "ar"
    assert user_store.user_for_token(user_store.start_session(user)[0]).language == "ar"
