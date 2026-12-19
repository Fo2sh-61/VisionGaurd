"""My account: password, notifications, sessions (spec 038, Account page).

Everything under `/account` is about the signed-in person and nobody else, and
a Teacher (role `it`) uses all of it: none of it is an admin path. No route
takes a user id, so the isolation tests check that one person's call never
reaches another person's rows.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from vg import config as vgconfig
from vg.alerts import events
from vg.alerts import push as push_mod
from vg.alerts.service import AlertService
from vg.alerts.store import AlertStore
from vg.auth import deps as auth_deps
from vg.auth import hidden as hidden_sessions
from vg.auth.store import device_label
from vg.clock import clock_for
from vg.config import AlertsConfig

LAN = ("192.168.1.20", 50000)
PASSWORD = "a-long-enough-test-password"
NEW_PASSWORD = "another-long-enough-password"
NOW = datetime(2026, 10, 20, 11, 5, tzinfo=timezone.utc)
CAIRO = clock_for("Africa/Cairo")
FCM = "https://fcm.googleapis.com/fcm/send/abc123"
FCM2 = "https://fcm.googleapis.com/fcm/send/def456"
KEYS = {"p256dh": "BOr" + "x" * 84, "auth": "a" * 22}
CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"


@pytest.fixture
def alerts(tmp_path):
    store = AlertStore(tmp_path / "alerts.db")
    yield store
    store.close_db()


@pytest.fixture
def live(tmp_path, user_store, alerts):
    from fixture_store import MockStore
    from vg.api import app as app_module
    from vg.api.live import LiveStore
    from vg.ingest.registry import CameraRegistry

    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]),
                      users=user_store, alerts_store=alerts)
    app_module.set_store(store)
    yield store
    app_module.set_store(MockStore())


@pytest.fixture
def app(live):
    from vg.api.app import create_app
    return create_app()


def person(app, user_store, email, role="it", user_agent=None):
    user = user_store.create_user(email=email, name=email.split("@")[0],
                                  role=role, password=PASSWORD)
    token, _ = user_store.start_session(user, user_agent=user_agent)
    app.state.users = user_store
    return TestClient(app, client=LAN, headers={"Authorization": f"Bearer {token}"}), user, token


def other_session(user_store, user, user_agent=None):
    token, _ = user_store.start_session(user, user_agent=user_agent)
    return token


def actions(live):
    return [e.action for e in live.audit(50)]


# --- My notifications -----------------------------------------------------------------

class TestNotifications:
    def test_a_teacher_lists_hers_and_never_the_managers(self, app, user_store, alerts):
        teacher, _, _ = person(app, user_store, "sara@x.com", "it")
        manager, _, _ = person(app, user_store, "dina@x.com", "admin")
        alerts.update_rule("roomAlone", push=True)
        mine = {i["kind"]: i for i in teacher.get("/account/notifications").json()["items"]}
        assert set(mine) == {"roomAlone", "roomUnconfirmed", "intrusion",
                             "pickupNotAllowed", "pickupNotSure"}
        assert mine["roomAlone"] == {"kind": "roomAlone", "allowed": True, "muted": False}
        assert mine["intrusion"]["allowed"] is False      # the manager has it off for phones
        kinds = [i["kind"] for i in manager.get("/account/notifications").json()["items"]]
        assert kinds == ["roomAlone", "roomUnconfirmed", "intrusion",
                         "pickupNotAllowed", "pickupNotSure", "station", "camera"]

    def test_a_fresh_store_shows_the_same_phone_state_in_settings_and_account(
            self, app, user_store, alerts):
        teacher, _, _ = person(app, user_store, "sara@x.com")
        mine = {i["kind"]: i["allowed"]
                for i in teacher.get("/account/notifications").json()["items"]}
        rules = alerts.rules()
        assert mine and all(allowed == rules[kind].push for kind, allowed in mine.items())
        assert not any(mine.values())                    # off in both, nothing sent

    def test_writing_either_phone_switch_writes_both(self, alerts):
        alerts.update_rule("roomAlone", in_app=False)
        rule = alerts.rules()["roomAlone"]
        assert (rule.in_app, rule.push) == (False, False)
        alerts.update_rule("roomAlone", push=True)
        rule = alerts.rules()["roomAlone"]
        assert (rule.in_app, rule.push) == (True, True)
        alerts.update_rule("report", push=True)           # the report has no in-app switch
        assert alerts.rules()["report"].push is True and alerts.rules()["report"].in_app is None

    def test_a_teacher_mutes_and_unmutes_and_it_is_audited_first(self, app, user_store, alerts, live):
        teacher, user, _ = person(app, user_store, "sara@x.com")
        alerts.update_rule("roomAlone", push=True)
        answer = teacher.put("/account/notifications/roomAlone", json={"muted": True})
        assert answer.status_code == 200 and answer.json()["muted"] is True
        assert alerts.muted_kinds(user.id) == {"roomAlone"}
        [entry] = [e for e in live.audit(50) if e.action == "account.notification"]
        assert entry.actor == user.name and entry.subject == "roomAlone"
        got = teacher.get("/account/notifications").json()["items"][0]
        assert got["muted"] is True
        assert teacher.put("/account/notifications/roomAlone",
                           json={"muted": False}).json()["muted"] is False
        assert alerts.muted_kinds(user.id) == set()

    def test_what_the_manager_turned_off_cannot_be_turned_on(self, app, user_store, alerts, live):
        teacher, user, _ = person(app, user_store, "sara@x.com")
        assert alerts.rules()["intrusion"].push is False
        refused = teacher.put("/account/notifications/intrusion", json={"muted": False})
        assert refused.status_code == 409 and "manager" in refused.json()["detail"]
        assert alerts.muted_kinds(user.id) == set()
        assert "account.notification" not in actions(live)

    def test_a_teacher_has_no_camera_alert(self, app, user_store, alerts):
        teacher, _, _ = person(app, user_store, "sara@x.com")
        alerts.update_rule("camera", push=True)
        assert teacher.put("/account/notifications/camera",
                           json={"muted": True}).status_code == 404
        assert teacher.put("/account/notifications/nonsense",
                           json={"muted": True}).status_code == 404

    def test_one_person_never_changes_anothers(self, app, user_store, alerts):
        ali, ali_user, _ = person(app, user_store, "ali@x.com")
        sara, sara_user, _ = person(app, user_store, "sara@x.com")
        alerts.update_rule("roomAlone", push=True)
        ali.put("/account/notifications/roomAlone", json={"muted": True})
        assert alerts.muted_kinds(ali_user.id) == {"roomAlone"}
        assert alerts.muted_kinds(sara_user.id) == set()
        mine = sara.get("/account/notifications").json()["items"][0]
        assert mine["kind"] == "roomAlone" and mine["muted"] is False
        # No route takes a person: a body that names one is refused outright.
        assert sara.put("/account/notifications/roomAlone",
                        json={"muted": True, "userId": ali_user.id}).status_code == 422

    def test_signed_out_is_401(self, app, user_store):
        app.state.users = user_store
        assert TestClient(app, client=LAN).get("/account/notifications").status_code == 401

    def test_the_account_paths_are_not_admin_paths(self):
        for method, path in (("GET", "/account/notifications"),
                             ("PUT", "/account/notifications/roomAlone"),
                             ("POST", "/account/password"),
                             ("GET", "/account/sessions"),
                             ("DELETE", "/account/sessions/abc"),
                             ("POST", "/account/sessions/end-others")):
            assert auth_deps.requires_admin(method, path) is False, path


class TestMuteReachesThePhones:
    def _phones(self, alerts):
        out = []
        for user, endpoint in (("u1", FCM), ("u2", FCM2)):
            _, recipient = alerts.register_push_device(
                user_id=user, user_name=user, label="Pixel", endpoint=endpoint,
                p256dh=KEYS["p256dh"], auth=KEYS["auth"])
            alerts.update_recipient(recipient.id, enabled=True)
            out.append(recipient)
        return out

    def test_a_muted_person_is_skipped_and_the_other_still_gets_it(self, alerts, monkeypatch):
        public, private = push_mod.make_vapid_keys()
        monkeypatch.setenv("VG_VAPID_PUBLIC_KEY", public)
        monkeypatch.setenv("VG_VAPID_PRIVATE_KEY", private)
        monkeypatch.setenv("VG_VAPID_SUBJECT", "mailto:vg.factory@example.com")
        alerts.update_rule("intrusion", push=True)
        muted_phone, other_phone = self._phones(alerts)
        alerts.set_muted("u1", "intrusion", True)
        sent = []

        class Answer:
            status_code = 201
            headers = {"Location": "https://fcm.googleapis.com/msg/42"}

        def webpush(**kwargs):
            sent.append(kwargs["subscription_info"]["endpoint"])
            return Answer()

        service = AlertService(
            AlertsConfig(), alerts, None, CAIRO, now=lambda: NOW,
            senders=lambda channel: push_mod.PushSender(
                store=alerts, allowed_hosts=vgconfig.PushConfig().allowed_hosts,
                user_active=lambda user_id: True, timeout=10, webpush=webpush)
            if channel == "push" else None)
        service.enqueue(events.intrusion_opened("s1", "cam-a", NOW))
        service.step()
        assert sent == [FCM2]
        rows = {(r.recipient_id, r.outcome, r.reason) for r in alerts.recent(10)}
        assert (muted_phone.id, "skipped", "recipient_muted") in rows
        assert (other_phone.id, "sent", None) in rows

    def test_muting_one_kind_leaves_the_others(self, alerts):
        alerts.update_rule("weapon", push=True)
        muted_phone, _ = self._phones(alerts)
        alerts.set_muted("u1", "intrusion", True)
        assert alerts.muted_recipients("weapon") == set()
        assert alerts.muted_recipients("intrusion") == {muted_phone.id}


# --- Change password -------------------------------------------------------------------

class TestPassword:
    def test_it_changes_keeps_this_session_and_ends_the_others(self, app, user_store, live):
        teacher, user, token = person(app, user_store, "sara@x.com")
        elsewhere = other_session(user_store, user)
        answer = teacher.post("/account/password",
                              json={"current": PASSWORD, "new": NEW_PASSWORD})
        assert answer.status_code == 200 and answer.json()["passwordChangedAt"]["utc"]
        assert user_store.user_for_token(token) is not None
        assert user_store.user_for_token(elsewhere) is None
        assert user_store.authenticate("sara@x.com", PASSWORD) is None
        assert user_store.authenticate("sara@x.com", NEW_PASSWORD) is not None
        [entry] = [e for e in live.audit(50) if e.action == "account.password"]
        assert entry.actor == user.name
        me = teacher.get("/auth/me").json()
        assert me["passwordChangedAt"]["utc"] == answer.json()["passwordChangedAt"]["utc"]

    def test_never_changed_says_so(self, app, user_store):
        teacher, _, _ = person(app, user_store, "sara@x.com")
        assert teacher.get("/auth/me").json()["passwordChangedAt"] is None

    def test_a_wrong_current_password_is_400_and_changes_nothing(self, app, user_store, live):
        teacher, user, token = person(app, user_store, "sara@x.com")
        elsewhere = other_session(user_store, user)
        answer = teacher.post("/account/password",
                              json={"current": "not-the-password-at-all", "new": NEW_PASSWORD})
        assert answer.status_code == 400 and "current password" in answer.json()["detail"]
        assert user_store.authenticate("sara@x.com", PASSWORD) is not None
        assert user_store.user_for_token(elsewhere) is not None
        assert "account.password" not in actions(live)
        assert "account.password.refused" in actions(live)

    def test_a_short_new_password_is_422(self, app, user_store):
        teacher, _, _ = person(app, user_store, "sara@x.com")
        answer = teacher.post("/account/password", json={"current": PASSWORD, "new": "short"})
        assert answer.status_code == 422 and "12" in answer.json()["detail"]
        assert user_store.authenticate("sara@x.com", PASSWORD) is not None

    def test_one_person_cannot_change_anothers(self, app, user_store):
        ali, _, _ = person(app, user_store, "ali@x.com")
        sara, sara_user, _ = person(app, user_store, "sara@x.com")
        ali.post("/account/password", json={"current": PASSWORD, "new": NEW_PASSWORD})
        assert user_store.authenticate("sara@x.com", PASSWORD) is not None
        assert user_store.authenticate("ali@x.com", NEW_PASSWORD) is not None
        assert ali.post("/account/password", json={
            "current": PASSWORD, "new": NEW_PASSWORD,
            "userId": sara_user.id}).status_code == 422

    def test_the_owners_rowless_session_has_no_password_here(self, app, user_store):
        app.state.users = user_store
        app.state.hidden_sessions = hidden_sessions.HiddenSessions()
        token, _ = app.state.hidden_sessions.start_session(hidden_sessions.owner())
        client = TestClient(app, client=LAN, headers={"Authorization": f"Bearer {token}"})
        assert client.post("/account/password", json={
            "current": PASSWORD, "new": NEW_PASSWORD}).status_code == 409
        assert client.get("/account/sessions").json() == {"items": []}
        assert client.get("/auth/me").status_code == 200


# --- Devices and sessions ---------------------------------------------------------------

class TestSessions:
    def test_the_list_is_mine_and_marks_this_one(self, app, user_store):
        teacher, user, token = person(app, user_store, "sara@x.com", user_agent=CHROME_WIN)
        other_session(user_store, user, "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Safari/604.1")
        stranger = user_store.create_user(email="ali@x.com", name="ali", role="it",
                                          password=PASSWORD)
        other_session(user_store, stranger)
        items = teacher.get("/account/sessions").json()["items"]
        assert sorted(i["label"] for i in items) == ["Chrome on Windows", "Safari on iPhone"]
        assert [i["current"] for i in items].count(True) == 1
        assert next(i for i in items if i["current"])["label"] == "Chrome on Windows"
        assert all(i["createdAt"]["utc"] and i["lastSeenAt"]["utc"] for i in items)
        assert all(len(i["id"]) == 16 and token not in i["id"] for i in items)

    def test_sign_in_records_the_device(self, app, user_store):
        user_store.create_user(email="sara@x.com", name="sara", role="it", password=PASSWORD)
        app.state.users = user_store
        client = TestClient(app, client=LAN)
        token = client.post("/auth/login", json={"email": "sara@x.com", "password": PASSWORD},
                            headers={"User-Agent": CHROME_WIN}).json()["token"]
        [row] = TestClient(app, client=LAN, headers={"Authorization": f"Bearer {token}"}) \
            .get("/account/sessions").json()["items"]
        assert row["label"] == "Chrome on Windows" and row["current"] is True

    def test_signing_out_one_other_session(self, app, user_store, live):
        teacher, user, token = person(app, user_store, "sara@x.com")
        elsewhere = other_session(user_store, user)
        theirs = next(i for i in teacher.get("/account/sessions").json()["items"]
                      if not i["current"])
        assert teacher.delete(f"/account/sessions/{theirs['id']}").status_code == 204
        assert user_store.user_for_token(elsewhere) is None
        assert user_store.user_for_token(token) is not None
        assert "account.session.end" in actions(live)

    def test_this_session_is_signed_out_with_logout_not_here(self, app, user_store):
        teacher, _, token = person(app, user_store, "sara@x.com")
        mine = teacher.get("/account/sessions").json()["items"][0]
        assert teacher.delete(f"/account/sessions/{mine['id']}").status_code == 404
        assert user_store.user_for_token(token) is not None

    def test_nobody_ends_a_session_that_is_not_theirs(self, app, user_store):
        ali, _, _ = person(app, user_store, "ali@x.com")
        sara, sara_user, _ = person(app, user_store, "sara@x.com")
        sara_other = other_session(user_store, sara_user)
        saras = next(i for i in user_store.sessions_of(sara_user.id, None)
                     if i["id"] and user_store.user_for_token(sara_other))
        assert ali.delete(f"/account/sessions/{saras['id']}").status_code == 404
        assert user_store.user_for_token(sara_other) is not None
        assert ali.delete("/account/sessions/nonsense").status_code == 404

    def test_end_all_the_others(self, app, user_store, live):
        teacher, user, token = person(app, user_store, "sara@x.com")
        a, b = other_session(user_store, user), other_session(user_store, user)
        stranger = user_store.create_user(email="ali@x.com", name="ali", role="it",
                                          password=PASSWORD)
        theirs = other_session(user_store, stranger)
        answer = teacher.post("/account/sessions/end-others")
        assert answer.status_code == 200 and answer.json() == {"ended": 2}
        assert user_store.user_for_token(a) is None and user_store.user_for_token(b) is None
        assert user_store.user_for_token(token) is not None
        assert user_store.user_for_token(theirs) is not None
        assert "account.sessions.end_others" in actions(live)

    def test_last_seen_is_written_at_most_once_a_minute(self, app, user_store, tmp_path):
        teacher, user, token = person(app, user_store, "sara@x.com")
        db = sqlite3.connect(tmp_path / "auth.db")

        def last_seen():
            return db.execute("SELECT last_seen FROM session").fetchone()[0]

        old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        db.execute("UPDATE session SET last_seen = ?", (old,))
        db.commit()
        assert teacher.get("/account/sessions").status_code == 200
        fresh = last_seen()
        assert fresh > old
        assert teacher.get("/account/sessions").status_code == 200
        assert last_seen() == fresh
        db.close()

    def test_an_older_database_gains_the_columns_and_its_sessions_get_ids(self, tmp_path):
        from vg.auth.store import UserStore
        path = tmp_path / "old.db"
        raw = sqlite3.connect(path)
        raw.executescript("""
            CREATE TABLE app_user (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
              name TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL,
              created_at TEXT NOT NULL, last_login_at TEXT, disabled INTEGER NOT NULL DEFAULT 0,
              language TEXT NOT NULL DEFAULT 'en');
            CREATE TABLE session (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL,
              created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
            INSERT INTO session VALUES ('h1', 'u1', '2026-01-01T00:00:00+00:00', '2999-01-01T00:00:00+00:00');
        """)
        raw.commit()
        raw.close()
        store = UserStore(path)
        try:
            [row] = store.sessions_of("u1", None)
            assert row["id"] and row["label"] == "Unknown device" and row["last_seen"] is None
        finally:
            store.close()


@pytest.mark.parametrize("agent, label", [
    (CHROME_WIN, "Chrome on Windows"),
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/120 Mobile Safari/537.36", "Chrome on Android"),
    ("Mozilla/5.0 (Windows NT 10.0) Gecko/20100101 Firefox/121.0", "Firefox on Windows"),
    ("Mozilla/5.0 (Windows NT 10.0) Chrome/120 Safari/537 Edg/120", "Edge on Windows"),
    ("", "Unknown device"),
    (None, "Unknown device"),
])
def test_device_labels(agent, label):
    assert device_label(agent) == label
