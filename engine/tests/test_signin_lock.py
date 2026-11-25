"""Sign-in lockout and sign-up on the relay (spec 020 P10-FR-118, -124).

Five wrong passwords for one account within 15 minutes lock it for 15 minutes.
While locked even the right password is refused, and more attempts do not
extend the lock. The count is per account, with the email matched exactly the
way sign-in matches it, and kept whether or not the account exists, so "locked"
never tells anyone which addresses are real. One address failing on many
accounts is slowed down too. Locks are audited, before the answer, with where
the attempts came from.

"Remote" here is a sealed call through the relay listener, the only way in from
outside the site network. A request straight to the engine is the site network.
Sign-up is refused through the relay and works as before on the site network.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

from vg import config as vgconfig  # noqa: E402
from vg.api import app as app_module  # noqa: E402
from vg.api.live import LiveStore  # noqa: E402
from vg.api.store import MockStore  # noqa: E402
from vg.auth.store import email_key  # noqa: E402
from vg.ingest.registry import CameraRegistry  # noqa: E402
from vg.remote import channel as ch  # noqa: E402
from vg.remote import gateway  # noqa: E402

PASSWORD = "a-long-enough-test-password"
WRONG = "not-the-password-at-all"
LAN = ("192.168.1.20", 50000)
T0 = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
ORIGIN = "https://apps.example"
REMOTE = vgconfig.RemoteConfig(enabled=True, app_origin=ORIGIN)


@pytest.fixture
def users(user_store):
    return user_store


@pytest.fixture
def live(users):
    store = LiveStore(config=vgconfig.load(), registry=CameraRegistry([]), users=users)
    app_module.set_store(store)
    yield store
    app_module.set_store(MockStore())


@pytest.fixture
def app(users, live):
    application = app_module.create_app()
    application.state.users = users
    return application


@pytest.fixture
def site(tmp_path):
    return ch.SiteKey.load_or_create(tmp_path / "site_key.pem")


class Outside:
    """A caller on the far side of the relay: every call is sealed, as relay.ts does."""

    def __init__(self, app, site: ch.SiteKey) -> None:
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
        return Answer(head["s"], json.loads(inner) if inner else {})


class Answer:
    def __init__(self, status_code: int, body: dict) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> dict:
        return self._body


@pytest.fixture
def outside(app, site):
    return Outside(app, site)


def login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def audit(live, action):
    return [e for e in live.audit(500) if e.action == action]


def make_admin(users):
    users.create_user(email="admin@x.com", name="Head", role="admin", password=PASSWORD)


# --- the store ---------------------------------------------------------------

class TestTheKey:
    def test_spaces_and_capitals_are_one_account(self):
        assert email_key("  Admin@X.com ") == email_key("admin@x.com") == "admin@x.com"

    def test_only_ascii_is_lower_cased_as_sign_in_does(self):
        # SQLite's NOCASE folds A-Z only, so sign-in treats É and é as
        # different addresses; the lock must count them apart too.
        assert email_key("ÉLodie@X.com") == "Élodie@x.com"

    def test_cut_to_the_longest_address(self):
        assert len(email_key("a" * 400)) == 254


class TestTheLockTable:
    def lock_after(self, users, email, n, start=T0, step=timedelta(seconds=10)):
        result = None
        for i in range(n):
            result = users.record_failure(email, "relay", attempts=5,
                                          window=timedelta(minutes=15),
                                          lock_for=timedelta(minutes=15),
                                          now=start + i * step)
        return result

    def test_the_fifth_failure_locks_for_fifteen_minutes(self, users):
        assert self.lock_after(users, "a@x.com", 4) is None
        assert users.locked_until("a@x.com", now=T0 + timedelta(minutes=1)) is None
        until = self.lock_after(users, "a@x.com", 1, start=T0 + timedelta(minutes=1))
        assert until == T0 + timedelta(minutes=16)
        assert users.locked_until(" A@X.COM", now=T0 + timedelta(minutes=2)) == until

    def test_the_lock_lifts_by_itself(self, users):
        until = self.lock_after(users, "a@x.com", 5)
        assert users.locked_until("a@x.com", now=until) is None

    def test_failures_spread_beyond_the_window_never_lock(self, users):
        assert self.lock_after(users, "a@x.com", 12, step=timedelta(minutes=4)) is None

    def test_failures_while_locked_do_not_extend_it(self, users):
        until = self.lock_after(users, "a@x.com", 5)
        assert self.lock_after(users, "a@x.com", 3, start=T0 + timedelta(minutes=5)) is None
        assert users.locked_until("a@x.com", now=T0 + timedelta(minutes=6)) == until

    def test_an_unknown_address_locks_the_same_way(self, users):
        assert self.lock_after(users, "nobody@x.com", 5) is not None

    def test_success_clears_the_count(self, users):
        self.lock_after(users, "a@x.com", 4)
        users.clear_failures(" A@x.com")
        assert self.lock_after(users, "a@x.com", 4, start=T0 + timedelta(minutes=1)) is None

    def test_expired_rows_are_deleted_on_the_next_write(self, users):
        self.lock_after(users, "old@x.com", 5)
        self.lock_after(users, "new@x.com", 1, start=T0 + timedelta(hours=1))
        assert users.lock_rows() == ["new@x.com"]

    def test_unlock_lifts_it_and_says_whether_there_was_one(self, users):
        self.lock_after(users, "a@x.com", 5)
        soon = T0 + timedelta(minutes=1)
        assert users.unlock("A@x.com", now=soon) is True
        assert users.locked_until("a@x.com", now=soon) is None
        assert users.unlock("a@x.com", now=soon) is False

    def test_active_locks_are_listed_by_key(self, users):
        until = self.lock_after(users, "a@x.com", 5)
        self.lock_after(users, "b@x.com", 2)
        assert users.active_locks(now=T0 + timedelta(minutes=1)) == {"a@x.com": until}


class TestTheLockoutNumbers:
    def test_the_defaults_are_five_in_fifteen_for_fifteen_and_twenty_per_address(self):
        auth = vgconfig.load().auth
        assert (auth.lockout_attempts, auth.lockout_window_min,
                auth.lockout_min, auth.address_attempts) == (5, 15, 15, 20)

    def test_an_unknown_key_is_refused(self):
        with pytest.raises(vgconfig.ConfigError):
            vgconfig.AuthConfig.parse({"lockout_attemps": 3}, "auth")

    def test_zero_is_refused(self):
        with pytest.raises(vgconfig.ConfigError):
            vgconfig.AuthConfig.parse({"lockout_min": 0}, "auth")


# --- through the API, on the site network ------------------------------------------

class TestSignInOnTheSiteNetwork:
    def test_the_fifth_wrong_password_locks_and_says_until_when(self, app, users):
        make_admin(users)
        client = TestClient(app, client=LAN)
        for _ in range(4):
            assert login(client, "admin@x.com", WRONG).status_code == 401
        locked = login(client, "admin@x.com", WRONG)
        assert locked.status_code == 423
        body = locked.json()
        assert body["detail"] == "This account is locked for now."
        assert datetime.fromisoformat(body["lockedUntil"]["utc"]) > datetime.now(timezone.utc)
        assert "tzOffsetMinutes" in body["lockedUntil"]

    def test_the_right_password_is_refused_while_locked(self, app, users):
        make_admin(users)
        client = TestClient(app, client=LAN)
        for _ in range(5):
            login(client, "admin@x.com", WRONG)
        refused = login(client, "admin@x.com", PASSWORD)
        assert refused.status_code == 423
        assert "token" not in refused.json()

    def test_attempts_while_locked_do_not_extend_it(self, app, users):
        make_admin(users)
        client = TestClient(app, client=LAN)
        for _ in range(5):
            first = login(client, "admin@x.com", WRONG)
        again = login(client, "admin@x.com", WRONG)
        assert again.json()["lockedUntil"] == first.json()["lockedUntil"]

    def test_padded_and_capitalised_emails_share_one_count(self, app, users):
        make_admin(users)
        client = TestClient(app, client=LAN)
        for email in ("admin@x.com", " Admin@X.com ", "ADMIN@x.com", "admin@X.COM"):
            assert login(client, email, WRONG).status_code == 401
        assert login(client, " admin@x.com", WRONG).status_code == 423

    def test_an_unknown_email_gets_the_same_answers(self, app):
        client = TestClient(app, client=LAN)
        answers = [login(client, "nobody@x.com", WRONG).status_code for _ in range(5)]
        assert answers == [401, 401, 401, 401, 423]

    def test_success_clears_the_count(self, app, users):
        make_admin(users)
        client = TestClient(app, client=LAN)
        for _ in range(4):
            login(client, "admin@x.com", WRONG)
        assert login(client, "admin@x.com", PASSWORD).status_code == 200
        for _ in range(4):
            assert login(client, "admin@x.com", WRONG).status_code == 401

    def test_one_address_failing_on_many_accounts_waits(self, app):
        client = TestClient(app, client=LAN)
        for i in range(20):
            assert login(client, f"guess{i}@x.com", WRONG).status_code == 401
        slowed = login(client, "another@x.com", WRONG)
        assert slowed.status_code == 429
        assert "Too many failed sign-ins" in slowed.json()["detail"]
        # Another address is not affected.
        other = TestClient(app, client=("192.168.1.21", 50000))
        assert login(other, "another@x.com", WRONG).status_code == 401

    def test_the_lock_is_audited_with_the_address(self, app, users, live):
        make_admin(users)
        client = TestClient(app, client=LAN)
        for _ in range(5):
            login(client, "admin@x.com", WRONG)
        [entry] = audit(live, "signin.locked")
        assert entry.actor == "admin@x.com"
        assert "from 192.168.1.20 (site network)" in entry.detail


# --- through the relay -------------------------------------------------------------

class TestSignInThroughTheRelay:
    def test_the_fifth_wrong_password_locks_here_too(self, outside, users):
        make_admin(users)
        for _ in range(4):
            assert outside.post("/auth/login", {"email": "admin@x.com",
                                                "password": WRONG}).status_code == 401
        locked = outside.post("/auth/login", {"email": "admin@x.com", "password": WRONG})
        assert locked.status_code == 423
        assert locked.json()["detail"] == "This account is locked for now."
        assert "utc" in locked.json()["lockedUntil"]

    def test_the_right_password_is_refused_while_locked(self, outside, users):
        make_admin(users)
        for _ in range(5):
            outside.post("/auth/login", {"email": "admin@x.com", "password": WRONG})
        refused = outside.post("/auth/login", {"email": "admin@x.com", "password": PASSWORD})
        assert refused.status_code == 423 and "token" not in refused.json()

    def test_the_lock_is_one_lock_on_the_site_network_and_through_the_relay(
            self, outside, app, users):
        make_admin(users)
        for _ in range(5):
            outside.post("/auth/login", {"email": "admin@x.com", "password": WRONG})
        assert login(TestClient(app, client=LAN), "admin@x.com", PASSWORD).status_code == 423

    def test_a_good_sign_in_works_and_is_audited_as_through_the_relay(
            self, outside, users, live):
        make_admin(users)
        answer = outside.post("/auth/login", {"email": "admin@x.com", "password": PASSWORD})
        assert answer.status_code == 200 and answer.json()["token"]
        [entry] = audit(live, "signin")
        assert (entry.actor, entry.subject) == ("Head", "admin@x.com")
        assert entry.detail == "through the relay"

    def test_a_failed_sign_in_and_the_lock_name_the_relay(self, outside, users, live):
        make_admin(users)
        for _ in range(5):
            outside.post("/auth/login", {"email": " Admin@X.com", "password": WRONG})
        assert {e.detail for e in audit(live, "signin.failed")} == {"through the relay"}
        [locked] = audit(live, "signin.locked")
        assert locked.actor == "admin@x.com"
        assert locked.detail.startswith("through the relay, until ")

    def test_one_callers_failures_slow_that_caller_down(self, outside):
        for i in range(20):
            assert outside.post("/auth/login", {"email": f"guess{i}@x.com",
                                                "password": WRONG}).status_code == 401
        assert outside.post("/auth/login", {"email": "another@x.com",
                                            "password": WRONG}).status_code == 429

    def test_one_callers_failures_never_lock_everybody_else_out(
            self, outside, app, site, users):
        """Regression (review, 25 Nov): one shared "relay" count let anybody on
        the internet block every remote sign-in with twenty wrong passwords."""
        make_admin(users)
        for i in range(21):
            outside.post("/auth/login", {"email": f"guess{i}@x.com", "password": WRONG})
        somebody_else = Outside(app, site)
        answer = somebody_else.post("/auth/login",
                                    {"email": "admin@x.com", "password": PASSWORD})
        assert answer.status_code == 200 and answer.json()["token"]


# --- sign-up -----------------------------------------------------------------------

REGISTER = {"name": "New Person", "email": "new@x.com", "password": PASSWORD}


class TestSignUp:
    def test_through_the_relay_it_is_refused_and_nothing_is_made(self, outside, users, live):
        answer = outside.post("/auth/register", REGISTER)
        assert answer.status_code == 403
        assert answer.json()["detail"] == "Sign up on the site network."
        assert users.count() == 0
        [entry] = audit(live, "signup.refused")
        assert (entry.actor, entry.subject) == ("new@x.com", "new@x.com")
        assert entry.detail == "through the relay"

    def test_on_the_site_network_it_still_works(self, app, users):
        answer = TestClient(app, client=LAN).post("/auth/register", json=REGISTER)
        assert answer.status_code == 200
        assert answer.json()["user"]["role"] == "it"
        assert users.count() == 1


# --- the workstation tool ------------------------------------------------------------

class TestUnlockTool:
    """`engine/tools/unlock_account.py`, for the owner at the workstation."""

    def tool(self):
        spec = importlib.util.spec_from_file_location(
            "unlock_account", ENGINE_DIR / "tools" / "unlock_account.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_it_lifts_a_lock(self, users, capsys):
        for _ in range(5):
            users.record_failure("ali@x.com", "relay")
        assert users.locked_until("ali@x.com") is not None
        assert self.tool().main(["ali@x.com"], users=users) == 0
        assert users.locked_until("ali@x.com") is None
        assert "unlocked" in capsys.readouterr().out

    def test_no_lock_says_so_and_changes_nothing(self, users, capsys):
        assert self.tool().main(["ali@x.com"], users=users) == 0
        assert "was not locked" in capsys.readouterr().out
