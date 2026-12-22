"""Forgot password on the box (spec 043; contract.md).

`POST /auth/forgot` emails a 6-digit code and `POST /auth/reset` trades it for a
new password. Mail goes through a fake SMTP (`providers._gmail_ssl`), so nothing
leaves this machine.
"""

from __future__ import annotations

import email as email_lib
import json
import logging
import os
import re
import smtplib
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

from fixture_store import MockStore  # noqa: E402
from vg import config as vgconfig  # noqa: E402
from vg.alerts import providers  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from vg.auth import deps as auth_deps  # noqa: E402
from vg.auth.passwords import WeakPassword  # noqa: E402
from vg.auth.store import RECOVERY_TRIES, UserStore  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402
from vg.remote import channel as ch  # noqa: E402
from vg.remote import gateway  # noqa: E402
from vg.settings_store import SiteSettingsStore  # noqa: E402

PASSWORD = "a-long-enough-test-password"
NEW = "a-brand-new-long-password"
SARA = "sara@x.com"
T0 = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
ORIGIN = "https://apps.example"
REMOTE = vgconfig.RemoteConfig(enabled=True, app_origin=ORIGIN)


class Mailbox:
    """What the fake SMTP was handed, and whether it should refuse."""

    def __init__(self) -> None:
        self.mails: list = []
        self.fail = False

    def code(self, index: int = -1) -> str:
        found = re.search(r"\b(\d{6})\b", self.body(index))
        assert found, self.body(index)
        return found.group(1)

    def body(self, index: int = -1) -> str:
        return self.mails[index].get_payload(decode=True).decode("utf-8")


@pytest.fixture
def mailbox(monkeypatch):
    box = Mailbox()

    class FakeSMTP:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def login(self, user, password):
            if box.fail:
                raise smtplib.SMTPAuthenticationError(535, b"wrong sender password")

        def send_message(self, mail):
            box.mails.append(email_lib.message_from_bytes(mail.as_bytes()))

    monkeypatch.setattr(providers, "_gmail_ssl", lambda host, port, timeout: FakeSMTP())
    monkeypatch.setenv("GMAIL_USER", "box@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdabcdabcdabcd")
    return box


@pytest.fixture
def live(user_store, tmp_path):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]), users=user_store)
    store.site_settings = SiteSettingsStore(tmp_path / "settings.db")
    app_module.set_store(store)
    yield store
    app_module.set_store(MockStore())
    store.site_settings and store.site_settings.close_db()


@pytest.fixture
def app(user_store, live):
    application = app_module.create_app()
    application.state.users = user_store
    return application


@pytest.fixture
def client(app):
    return TestClient(app, client=("192.168.1.20", 50000))


@pytest.fixture
def sara(user_store):
    return user_store.create_user(SARA, "Sara", "admin", PASSWORD)


def audit(live, action=None):
    return [e for e in live.audit(500) if action is None or e.action == action]


def ask(client, address=SARA):
    return client.post("/auth/forgot", json={"email": address})


def reset(client, code, password=NEW, address=SARA):
    return client.post("/auth/reset", json={"email": address, "code": code, "password": password})


def login(client, password, address=SARA):
    return client.post("/auth/login", json={"email": address, "password": password})


# --- asking -----------------------------------------------------------------

def test_asking_emails_a_code_and_says_the_same_always(client, sara, mailbox):
    r = ask(client)
    assert (r.status_code, r.json()) == (200, {"available": True, "expiresMinutes": 10,
                                               "resendSeconds": 60})
    [mail] = mailbox.mails
    assert mail["To"] == SARA and re.fullmatch(r"\d{6}", mailbox.code())
    assert mailbox.code() not in mail["Subject"]
    assert "10 minutes" in mailbox.body() and "ignore" in mailbox.body()


def test_an_unknown_email_is_told_so_and_gets_no_mail(client, sara, mailbox):
    # The owner's choice (spec 049): plain answers, and nobody waits for a code that never comes.
    answer = ask(client, "nobody@x.com")
    assert answer.status_code == 200
    assert answer.json() == {"available": False, "reason": "no_account"}
    assert mailbox.mails == []


def test_a_switched_off_account_is_told_so(client, sara, user_store, mailbox):
    user_store.set_disabled(sara.id, True)
    assert ask(client).json() == {"available": False, "reason": "switched_off"}
    assert mailbox.mails == []


def test_the_email_is_in_arabic_for_an_arabic_account(client, sara, user_store, mailbox):
    user_store.set_language(sara.id, "ar")
    ask(client)
    assert "رمز" in mailbox.body() and mailbox.code() in mailbox.body()


def test_a_typed_email_is_matched_like_sign_in_does(client, sara, mailbox):
    ask(client, "  Sara@X.com ")
    assert reset(client, mailbox.code()).status_code == 200


def test_no_sender_is_an_answer_given_before_the_email_is_read(client, sara, monkeypatch):
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    for typed in (SARA, "not an email", ""):
        r = ask(client, typed)
        assert (r.status_code, r.json()) == (200, {"available": False, "reason": "no_email"})


def test_a_bad_email_is_422(client, mailbox):
    for typed in ("", "no-at-sign", "a b@x.com", "a@b"):
        assert ask(client, typed).status_code == 422


def test_accounts_not_running_is_503(app, mailbox):
    app.state.users = None
    assert ask(TestClient(app)).status_code == 503
    assert reset(TestClient(app), "123456").status_code == 503


def test_settings_not_running_is_503_not_a_false_promise(client, live, sara, mailbox):
    live.site_settings.close_db()
    live.site_settings = None
    assert ask(client).status_code == 503
    assert mailbox.mails == []


# --- the limits -------------------------------------------------------------

def test_a_second_ask_within_a_minute_is_429(client, sara, mailbox):
    assert ask(client).status_code == 200
    assert ask(client).status_code == 429
    assert len(mailbox.mails) == 1


def test_the_limit_counts_for_an_email_with_no_account(client, mailbox):
    assert ask(client, "ghost@x.com").status_code == 200
    assert ask(client, "ghost@x.com").status_code == 429


def test_three_an_hour_and_one_a_minute(user_store):
    assert user_store.recovery_ask(SARA, T0)
    assert not user_store.recovery_ask(SARA, T0 + timedelta(seconds=59))
    assert user_store.recovery_ask(SARA, T0 + timedelta(seconds=61))
    assert user_store.recovery_ask(SARA, T0 + timedelta(minutes=5))
    assert not user_store.recovery_ask(SARA, T0 + timedelta(minutes=10))
    assert user_store.recovery_ask(SARA, T0 + timedelta(minutes=61, seconds=2))


def test_six_a_day(user_store):
    for hour in (0, 2, 4, 6, 8, 10):
        assert user_store.recovery_ask(SARA, T0 + timedelta(hours=hour))
    assert not user_store.recovery_ask(SARA, T0 + timedelta(hours=12))
    assert user_store.recovery_ask(SARA, T0 + timedelta(hours=24, minutes=1))


def test_one_device_cannot_ask_for_everybody(client, mailbox, user_store):
    for n in range(20):
        assert ask(client, f"typed{n}@x.com").status_code == 200
    assert ask(client, "one-more@x.com").status_code == 429
    assert "one-more@x.com" not in user_store.recovery_rows()


def test_a_database_from_before_this_feature_gains_the_table(user_store, sara):
    user_store._conn.execute("DROP TABLE recovery_code")
    user_store._conn.commit()
    user_store.close()
    again = UserStore(user_store.database)
    try:
        assert again.recovery_ask(SARA, T0)
        assert again.authenticate(SARA, PASSWORD) is not None
    finally:
        again.close()


def test_the_limits_survive_a_reopened_store(user_store):
    assert user_store.recovery_ask(SARA, T0)
    user_store.close()
    again = UserStore(user_store.database)
    try:
        assert not again.recovery_ask(SARA, T0 + timedelta(seconds=30))
    finally:
        again.close()


def test_rows_are_swept_so_typed_emails_do_not_pile_up(user_store):
    for n in range(5):
        user_store.recovery_ask(f"typed{n}@x.com", T0)
    assert len(user_store.recovery_rows()) == 5
    user_store.recovery_ask("later@x.com", T0 + timedelta(hours=25))
    assert user_store.recovery_rows() == ["later@x.com"]


def test_a_blocked_device_gets_429_on_both(client, app, sara, mailbox):
    for _ in range(20):
        assert reset(client, "000000").status_code == 400
    assert reset(client, "000000").status_code == 429
    assert ask(client).status_code == 429
    assert mailbox.mails == []


# --- the code ---------------------------------------------------------------

def test_the_right_code_changes_the_password_and_nothing_signs_in(client, sara, user_store,
                                                                  mailbox):
    token, _ = user_store.start_session(sara)
    user_store.record_failure(SARA, "x", attempts=1)             # locked
    ask(client)
    r = reset(client, mailbox.code())
    assert (r.status_code, r.json()) == (200, {"ok": True})
    assert "vg_session" not in r.cookies
    assert user_store.user_for_token(token) is None              # every session ended
    assert user_store.locked_until(SARA) is None                 # lock lifted
    assert login(client, PASSWORD).status_code == 401
    assert login(client, NEW).status_code == 200
    assert user_store.users()[0].email == SARA


def test_a_code_works_once(client, sara, mailbox):
    ask(client)
    code = mailbox.code()
    assert reset(client, code).status_code == 200
    assert reset(client, code, "yet-another-long-password").status_code == 400
    assert login(client, NEW).status_code == 200


def test_wrong_used_expired_and_unknown_are_one_400(client, sara, user_store, mailbox):
    ask(client)
    code = mailbox.code()
    wrong = "000000" if code != "000000" else "111111"
    answers = [reset(client, wrong), reset(client, code, address="nobody@x.com")]
    assert reset(client, code).status_code == 200
    answers.append(reset(client, code))                          # used
    user_store.recovery_set_code(SARA, "424242", datetime(2026, 1, 1, tzinfo=timezone.utc))  # long expired
    answers.append(reset(client, "424242"))
    assert {a.status_code for a in answers} == {400}
    assert len({a.text for a in answers}) == 1


def test_a_code_expires_after_ten_minutes(user_store, sara):
    user_store.recovery_ask(SARA, T0)
    user_store.recovery_set_code(SARA, "123456", T0)
    late = T0 + timedelta(minutes=10, seconds=1)
    assert user_store.reset_password(SARA, "123456", NEW, lambda _: True, now=late) is None
    assert user_store.reset_password(SARA, "123456", NEW, lambda _: True,
                                     now=T0 + timedelta(minutes=9)) is not None


def test_five_wrong_tries_kill_the_code_even_for_the_right_one(client, sara, mailbox):
    ask(client)
    code = mailbox.code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(RECOVERY_TRIES):
        assert reset(client, wrong).status_code == 400
    assert reset(client, code).status_code == 400
    assert login(client, NEW).status_code == 401


def test_four_wrong_tries_leave_the_right_one_working(client, sara, mailbox):
    ask(client)
    code = mailbox.code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(RECOVERY_TRIES - 1):
        reset(client, wrong)
    assert reset(client, code).status_code == 200


def test_a_new_code_replaces_the_old_one(user_store, sara):
    user_store.recovery_ask(SARA, T0)
    user_store.recovery_set_code(SARA, "111111", T0)
    user_store.recovery_set_code(SARA, "222222", T0)
    assert user_store.reset_password(SARA, "111111", NEW, lambda _: True, now=T0) is None
    assert user_store.reset_password(SARA, "222222", NEW, lambda _: True, now=T0) is not None


def test_a_new_code_gives_five_fresh_tries(user_store, sara):
    user_store.recovery_ask(SARA, T0)
    user_store.recovery_set_code(SARA, "111111", T0)
    for _ in range(RECOVERY_TRIES):
        user_store.reset_password(SARA, "000000", NEW, lambda _: True, now=T0)
    user_store.recovery_set_code(SARA, "222222", T0)
    assert user_store.reset_password(SARA, "222222", NEW, lambda _: True, now=T0) is not None


def test_only_the_hash_of_the_code_is_stored(client, sara, user_store, mailbox):
    ask(client)
    rows = user_store._conn.execute("SELECT * FROM recovery_code").fetchall()
    assert mailbox.code() not in " ".join(str(v) for r in rows for v in tuple(r))


def test_a_short_password_is_422_and_the_code_is_not_spent(client, sara, mailbox):
    ask(client)
    code = mailbox.code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(RECOVERY_TRIES + 3):
        assert reset(client, code, "short").status_code == 422
        assert reset(client, wrong, "short").status_code == 422
    assert reset(client, code).status_code == 200


def test_the_store_raises_the_weak_password_first(user_store, sara):
    with pytest.raises(WeakPassword):
        user_store.reset_password(SARA, "123456", "short", lambda _: True)


def test_two_at_once_cannot_both_use_one_code(user_store, sara):
    user_store.recovery_ask(SARA, T0)
    user_store.recovery_set_code(SARA, "123456", T0)
    wins, gate = [], threading.Barrier(6)

    def go(n):
        gate.wait()
        wins.append(user_store.reset_password(SARA, "123456", f"password-number-{n}-long",
                                              lambda _: True, now=T0))
    threads = [threading.Thread(target=go, args=(n,)) for n in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len([w for w in wins if w is not None]) == 1


def test_simultaneous_guesses_cannot_slip_past_five(user_store, sara):
    user_store.recovery_ask(SARA, T0)
    user_store.recovery_set_code(SARA, "123456", T0)
    gate = threading.Barrier(12)

    def go():
        gate.wait()
        user_store.reset_password(SARA, "000000", NEW, lambda _: True, now=T0)
    threads = [threading.Thread(target=go) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    tries = user_store._conn.execute("SELECT tries FROM recovery_code").fetchone()[0]
    assert tries == RECOVERY_TRIES


# --- website accounts -------------------------------------------------------

@pytest.fixture
def web(live, user_store):
    account = user_store.create_user("web@x.com", "Web", "admin", "random-never-used-secret-1")
    live.site_settings.put_private("website_accounts", json.dumps([account.id]))
    return account


def test_a_website_account_with_nobody_to_ask_is_an_honest_no(client, web, live, mailbox):
    # This box is not linked to the website: nothing can be sent, and it says so.
    assert ask(client, "web@x.com").json() == {"available": False, "reason": "not_sent"}
    assert mailbox.mails == []
    assert "website_not_linked" in audit(live, "password.forgot.failed")[0].detail


def test_a_website_account_has_no_code_to_use(client, web, user_store, mailbox):
    ask(client, "web@x.com")
    row = user_store._conn.execute(
        "SELECT code_hash FROM recovery_code WHERE email_key = 'web@x.com'").fetchone()
    assert row["code_hash"] is None
    assert reset(client, "123456", address="web@x.com").status_code == 400


def test_a_code_cannot_set_a_password_on_an_account_the_website_made_since(
        client, sara, live, user_store, mailbox):
    ask(client)
    live.site_settings.put_private("website_accounts", json.dumps([sara.id]))
    assert reset(client, mailbox.code()).status_code == 400
    assert login(client, PASSWORD).status_code == 200


def test_an_account_switched_off_since_is_refused(client, sara, user_store, mailbox):
    ask(client)
    user_store.set_disabled(sara.id, True)
    assert reset(client, mailbox.code()).status_code == 400


def test_an_unreadable_website_list_sends_no_code_and_resets_nothing(
        client, sara, live, user_store, mailbox, monkeypatch):
    ask(client)                                                   # a code exists

    def unreadable(key):
        raise OSError("unreadable")

    monkeypatch.setattr(live.site_settings, "get_private", unreadable)
    assert reset(client, mailbox.code()).status_code == 400
    user_store._conn.execute("DELETE FROM recovery_code")
    user_store._conn.commit()
    mailbox.mails.clear()
    assert ask(client, SARA).status_code == 200
    assert mailbox.mails == []
    assert audit(live, "password.forgot.failed")
    assert reset(client, "123456").status_code == 400


# --- the audit and the log --------------------------------------------------

def test_asking_a_refusal_and_a_change_are_audited_without_the_code(
        client, sara, live, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    ask(client)
    code = mailbox.code()
    wrong = "000000" if code != "000000" else "111111"
    reset(client, wrong)
    reset(client, code)
    for action in ("password.forgot", "password.reset.refused", "password.reset"):
        [entry] = audit(live, action)
        assert entry.subject == SARA
    everything = " ".join(f"{e.actor} {e.action} {e.subject} {e.detail}" for e in audit(live))
    assert code not in everything and wrong not in everything
    assert code not in caplog.text and code not in mailbox.mails[0]["Subject"]


def test_the_change_is_audited_before_it_is_made(client, sara, live, user_store, mailbox):
    ask(client)
    seen = []
    original = live.log_access

    def spy(actor, action, subject, detail):
        if action == "password.reset":
            seen.append(user_store._conn.execute(
                "SELECT password_changed_at FROM app_user").fetchone()[0])
        return original(actor, action, subject, detail)
    live.log_access = spy
    reset(client, mailbox.code())
    assert seen == [None]
    assert login(client, NEW).status_code == 200


def test_the_audit_entry_reaches_the_same_database_file(client, live, sara, user_store, mailbox):
    """On a real box the audit trail is another connection to this very file.

    Writing it while the accounts connection held the write lock waited five
    seconds, then lost the entry, and the password still changed.
    """
    from vg.audit_store import AuditStore

    live.audit_store = AuditStore(user_store.database)
    try:
        ask(client)
        started = time.monotonic()
        assert reset(client, mailbox.code()).status_code == 200
        assert time.monotonic() - started < 4
        assert "password.reset" in [r["action"] for r in live.audit_store.latest(50)]
    finally:
        live.audit_store.close_db()
        live.audit_store = None


def test_an_unreadable_website_list_is_never_written_back_as_empty(live, user_store, sara,
                                                                   monkeypatch):
    from types import SimpleNamespace

    live.site_settings.put_private("website_accounts", json.dumps([sara.id]))
    real = live.site_settings.get_private
    monkeypatch.setattr(live.site_settings, "get_private",
                        lambda key: (_ for _ in ()).throw(OSError("unreadable")))
    claims = SimpleNamespace(name="Omar", email="omar@x.com")
    with pytest.raises(app_module.website_jwt.Refused):
        app_module._website_account(user_store, live, claims, "admin", None, "here")
    assert json.loads(real("website_accounts")) == [sara.id]
    assert user_store.find_by_email("omar@x.com") is None


def test_a_failed_send_is_audited_logged_and_said(
        client, sara, live, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    mailbox.fail = True
    assert ask(client).json() == {"available": False, "reason": "not_sent"}
    [entry] = audit(live, "password.forgot.failed")
    assert "provider_refused" in entry.detail
    assert "reset email" in caplog.text
    assert mailbox.mails == []
    assert not re.search(r"\b\d{6}\b", entry.detail + caplog.text)


# --- through the relay, the dev sign-in, and the list ------------------------

class Outside:
    def __init__(self, app, site) -> None:
        self.client = TestClient(gateway.create_app(app, ch.Channel(site), REMOTE, lambda n: None))
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.site = site

    def post(self, path: str, payload: dict):
        head = {"t": int(time.time() * 1000), "m": "POST", "p": path,
                "h": {"content-type": "application/json"}}
        sealed = ch.seal_request(self.key, self.site.public_point, head,
                                 json.dumps(payload).encode(), os.urandom(12))
        r = self.client.post("/call", content=sealed)
        assert r.status_code == 200, r.text
        head, inner = ch.open_response(self.key, self.site.public_point, r.content)
        return head["s"], (json.loads(inner) if inner else {})


def test_both_paths_work_through_the_relay_with_the_same_answers(app, sara, live, mailbox,
                                                                 tmp_path):
    outside = Outside(app, ch.SiteKey.load_or_create(tmp_path / "site_key.pem"))
    known = outside.post("/auth/forgot", {"email": SARA})
    unknown = outside.post("/auth/forgot", {"email": "ghost@x.com"})
    assert known == (200, {"available": True, "expiresMinutes": 10, "resendSeconds": 60})
    assert unknown == (200, {"available": False, "reason": "no_account"})
    assert outside.post("/auth/reset", {"email": SARA, "code": "000000", "password": NEW})[0] == 400
    assert outside.post("/auth/reset", {"email": SARA, "code": mailbox.code(),
                                        "password": NEW}) == (200, {"ok": True})
    assert [e.detail for e in audit(live, "password.forgot")] == ["through the relay"] * 2


def test_the_dev_sign_in_changes_nothing_here(app, sara, mailbox):
    app.state.dev_signin = "admin"
    local = TestClient(app, client=("127.0.0.1", 50000), base_url="http://localhost")
    assert ask(local).json()["available"] is True
    assert reset(local, mailbox.code()).status_code == 200


def test_only_the_three_paths_are_public(client):
    assert {"/auth/forgot", "/auth/reset", "/auth/reset/check"} <= auth_deps.PUBLIC_PATHS
    for path in ("/auth/forgot/x", "/auth/reset/x", "/auth/forgot-me", "/auth/resets",
                 "/auth/reset/check/x"):
        assert not auth_deps.is_public(path)
        assert client.post(path, json={}).status_code == 401


# -- the code step (spec 046) ------------------------------------------------

def check(client, code, address=SARA):
    return client.post("/auth/reset/check", json={"email": address, "code": code})


def wrong(code):
    return "000000" if code != "000000" else "111111"


def test_a_right_code_is_not_spent_by_checking_it(client, sara, mailbox):
    ask(client)
    for _ in range(RECOVERY_TRIES + 2):                 # a right answer costs no try
        assert check(client, mailbox.code()).json() == {"ok": True}
    assert login(client, PASSWORD).status_code == 200   # nothing has changed yet
    assert reset(client, mailbox.code()).status_code == 200
    assert check(client, mailbox.code()).status_code == 400


def test_wrong_codes_at_the_check_use_up_the_code_and_are_audited(
        user_store, sara, live, client, mailbox):
    ask(client)
    code = mailbox.code()
    for _ in range(RECOVERY_TRIES):
        assert user_store.recovery_check(SARA, wrong(code)) is False
    assert user_store.recovery_check(SARA, code) is False
    refused = check(client, code)
    assert refused.status_code == 400
    assert refused.json() == reset(client, code).json()
    assert len(audit(live, "password.reset.refused")) == 2


def test_the_check_counts_against_the_device_and_says_nothing_about_accounts(client, sara):
    unknown = check(client, "123456", "ghost@x.com")
    assert unknown.json() == check(client, "123456").json()
    for _ in range(50):
        last = check(client, "123456").status_code
        if last == 429:
            break
    assert last == 429 and reset(client, "123456").status_code == 429


# -- the website's sender (spec 046) -----------------------------------------

class FakeSite:
    """The `box-mail` function, as this box calls it."""

    def __init__(self):
        self.calls, self.ready, self.status = [], True, 200
        self.accounts, self.token = {"web@x.com"}, None         # who has a website account

    def __call__(self, link, body, timeout):
        self.calls.append(body)
        if body is None:
            return 200, {"ready": self.ready}
        if body["kind"] == "signin":
            return self.status, {"token": self.token}
        return self.status, {"sent": body["kind"] == "code" or body["to"] in self.accounts}

    @property
    def sent(self):
        return [c for c in self.calls if c]


@pytest.fixture
def site(app, monkeypatch):
    from types import SimpleNamespace

    from vg.remote import box_mail
    from vg.remote.report import Link

    monkeypatch.delenv("GMAIL_USER", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    fake = FakeSite()
    link = Link(url="https://p.example", site="s1", secret="the-site-secret", key="pk", kind="vgs1")
    app.state.website = SimpleNamespace(link=lambda: link, stop=lambda: None)
    app.state.box_mail = box_mail.BoxMail(call=fake)
    return fake


def test_a_box_with_no_email_of_its_own_sends_through_the_website(client, sara, site):
    assert ask(client).json()["available"] is True
    [sent] = site.sent
    assert (sent["to"], sent["kind"], sent["site"]) == (SARA, "code", "s1")
    assert check(client, sent["code"]).status_code == 200
    assert reset(client, sent["code"]).status_code == 200
    assert login(client, NEW).status_code == 200


def test_a_website_account_is_asked_of_the_website_and_no_code_is_made_here(client, web, site):
    assert ask(client, "web@x.com").json()["available"] is True
    [sent] = site.sent
    assert sent["kind"] == "account" and "code" not in sent


def test_a_website_account_never_seen_on_this_box_gets_its_code(client, sara, site):
    # The bug (22 Dec 2026): the box knew only its own accounts, moved on to the code step and
    # nothing ever came.
    assert ask(client, "web@x.com").json()["available"] is True
    assert site.sent[-1]["kind"] == "account" and site.sent[-1]["to"] == "web@x.com"


def test_an_email_nobody_has_is_told_so(client, sara, site):
    assert ask(client, "ghost@x.com").json() == {"available": False, "reason": "no_account"}


def test_the_box_says_so_when_the_website_cannot_send_either(client, sara, site):
    site.ready = False
    assert ask(client).json() == {"available": False, "reason": "no_email"}
    assert site.sent == []


def test_a_refused_email_is_in_the_audit_without_the_code_or_the_secret(
        client, sara, live, site, caplog):
    site.status = 429
    with caplog.at_level(logging.DEBUG):
        assert ask(client).json() == {"available": False, "reason": "not_sent"}
    [entry] = audit(live, "password.forgot.failed")
    assert "website_refused 429" in entry.detail
    for hidden in (site.sent[0]["code"], "the-site-secret"):
        assert hidden not in entry.detail and hidden not in caplog.text


def test_the_boxs_own_email_is_used_first(client, sara, app, site, mailbox):
    assert ask(client).json()["available"] is True
    assert len(mailbox.mails) == 1 and site.calls == []


def test_ready_is_remembered_and_only_for_a_supabase_link():
    from vg.remote.box_mail import BoxMail
    from vg.remote.report import Link

    now, fake = [0.0], FakeSite()
    mail = BoxMail(call=fake, clock=lambda: now[0])
    link = Link(url="https://p.example", site="s", secret="x", key="k", kind="vgs1")
    assert mail.ready(link) and mail.ready(link) and len(fake.calls) == 1
    fake.ready = False
    now[0] = 601
    assert not mail.ready(link) and len(fake.calls) == 2
    fake.ready = True
    now[0] = 662                                        # "it cannot" is asked again sooner
    assert mail.ready(link)
    assert not mail.ready(None)
    assert not mail.ready(Link(url="https://p.example", site="s", secret="x", key="k"))


def test_a_sender_that_hangs_up_is_an_answer_not_a_crash():
    from vg.remote.box_mail import BoxMail
    from vg.remote.report import Link

    def broken(link, body, timeout):
        raise OSError("no network")

    link = Link(url="https://p.example", site="s", secret="x", key="k", kind="vgs1")
    assert BoxMail(call=broken).ready(link) is False
    assert BoxMail(call=broken).send(link, SARA, "en", "123456") == ("unreachable OSError", True)


def test_the_secret_is_not_carried_through_a_redirect():
    from website_support import FakeDirectory

    from vg.remote.box_mail import PATH, BoxMail
    from vg.remote.report import Link

    other = FakeDirectory()
    site = FakeDirectory(status=302, location=other.url + "/")
    try:
        link = Link(url=site.url, site="s", secret="x", key="k", kind="vgs1")
        assert BoxMail().send(link, SARA, "en", "123456") == ("website_refused 302", True)
        assert site.requests[0][0] == PATH and other.requests == []
    finally:
        site.close(), other.close()


def test_the_websites_function_says_the_same_words_and_keeps_no_password():
    from vg.auth import recovery

    root = ENGINE_DIR.parent / "supabase"
    source = (root / "functions" / "box-mail" / "index.ts").read_text(encoding="utf-8")
    for language in ("en", "ar"):
        for message in (recovery.code_message("123456", language),):
            assert message.subject in source
            for line in message.body.splitlines():
                if line and "123456" not in line and "10" not in line and "https" not in line:
                    assert line in source, line
    assert "Deno.env.get('GMAIL_APP_PASSWORD')" in source
    # Codes from a plain Gmail account landed in spam (22 Dec 2026): our own domain comes first.
    assert "Deno.env.get('RESEND_API_KEY')" in source and "no-reply@vision-guard.org" in source
    assert "port: 465" in source                        # 25 and 587 are closed to functions
    sql = (root / "migrations" / "004_box_mail.sql").read_text(encoding="utf-8")
    assert "vg_check_secret(p_site, p_secret)" in sql and "enable row level security" in sql
