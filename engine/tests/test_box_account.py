"""A website account used at the box itself (spec 049): sign in with its password, and
"Forgot password?" for it. The website is a fake; nothing leaves this machine."""

from __future__ import annotations

import logging
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import test_website_supabase as supabase
from test_website_supabase import assigned, audit_actions, tok
from vg.remote.box_account import HOLD_S, BoxAccounts, TooMany, Unreachable
from vg.remote.report import Link

ALI, WEB_PASSWORD, NEW = "ali@example.com", "ali-website-password", "a-brand-new-long-password"
users, project, box = supabase.users, supabase.project, supabase.box       # its fixtures
LINK = Link(url="https://p.example", site="s1", secret="the-site-secret", key="pk", kind="vgs1")


class Site:
    """The function `box-mail` and the accounts service."""

    def __init__(self, token="person-token"):
        self.password, self.code, self.token = WEB_PASSWORD, "12345678", token
        self.function_status, self.put, self.down = 200, (200, {}), False
        self.asked, self.calls, self.spent = [], [], False

    def function(self, link, body, timeout):
        self.asked.append(body)
        if self.down:
            raise OSError("no network")
        right = body["to"] == ALI and body["password"] == self.password
        return self.function_status, {"token": self.token if right else None}

    def service(self, link, method, path, body, token=None):
        self.calls.append((method, path, body, token))
        if self.down:
            raise OSError("no network")
        if path == "/verify":
            if self.spent or (body["email"], body["token"]) != (ALI, self.code):
                return 403, {"error_code": "otp_expired"}
            self.spent = True                                   # the real one works once
            return 200, {"access_token": "reset-token"}
        if path == "/user":
            if self.put[0] == 200:
                self.password = body["password"]
            return self.put
        return 204, {}


@pytest.fixture
def site(box):
    fake = Site(token=tok(box.project, **assigned("admin")))
    box.app.state.box_accounts = BoxAccounts(call=fake.service, function=fake.function)
    return fake


@pytest.fixture
def client(box):
    return TestClient(box.app, client=("192.168.1.20", 50000))


def login(client, password=WEB_PASSWORD, email=ALI, **more):
    return client.post("/auth/login", json={"email": email, "password": password, **more})


def reset(client, code="12345678", password=NEW, email=ALI):
    return client.post("/auth/reset", json={"email": email, "code": code, "password": password})


def check(client, code="12345678", email=ALI):
    return client.post("/auth/reset/check", json={"email": email, "code": code})


class TestSignIn:
    def test_the_website_password_opens_the_box(self, client, site):
        answer = login(client)
        assert answer.status_code == 200 and answer.json()["user"]["email"] == ALI
        assert answer.json()["user"]["role"] == "admin"
        assert login(client).status_code == 200                 # and again, now it is known here

    def test_remember_me_lasts_longer(self, client, site):
        short, long = (datetime.fromisoformat(login(client, remember=r).json()["expiresAt"]["utc"])
                       for r in (False, True))
        assert (long - short).days >= 6

    def test_a_wrong_password_is_the_same_words_and_counted(self, client, site):
        answer = login(client, "wrong")
        assert answer.status_code == 401 and answer.json()["detail"] == "Email or password is wrong."
        for _ in range(4):
            last = login(client, "wrong")
        assert last.status_code == 423
        assert login(client).status_code == 423                 # locked: the website is not asked
        assert len(site.asked) == 5

    def test_a_box_accounts_password_never_leaves_the_box(self, client, site):
        assert login(client, "wrong", "boss@example.com").status_code == 401
        assert site.asked == []

    def test_an_unreadable_account_list_asks_nobody(self, client, site, box, monkeypatch):
        login(client)
        site.asked.clear()

        def unreadable(key):
            raise OSError
        monkeypatch.setattr(box.settings, "get_private", unreadable)
        assert login(client).status_code != 200 and site.asked == []

    def test_somebody_not_assigned_here_is_told_so(self, client, site, box):
        site.token = tok(box.project, **assigned("admin", site="s2"))
        answer = login(client)
        assert answer.status_code == 403 and "not assigned" in answer.json()["detail"]

    def test_the_developer_gets_in_and_no_account_is_made(self, client, site, box, users):
        site.token = tok(box.project, app_metadata={"vg_super": True})
        assert login(client).status_code == 200
        assert users.find_by_email(ALI) is None

    def test_a_website_that_does_not_answer_is_said_and_not_counted(self, client, site):
        site.down = True
        for _ in range(6):
            assert login(client).status_code == 502
        site.down = False
        assert login(client).status_code == 200

    def test_nothing_secret_is_logged(self, client, site, caplog):
        caplog.set_level(logging.DEBUG)
        login(client), login(client, "wrong-but-secret"), check(client), reset(client)
        for hidden in (WEB_PASSWORD, "wrong-but-secret", NEW, "12345678", "reset-token", site.token):
            assert hidden not in caplog.text


class TestReset:
    def test_code_then_a_new_password_then_sign_in(self, client, site, box):
        old = login(client).json()["token"]
        assert check(client).status_code == 200                 # the website spends it here
        assert reset(client).status_code == 200
        assert login(client, NEW).status_code == 200
        me = TestClient(box.app).get("/auth/me", headers={"Authorization": f"Bearer {old}"})
        assert me.status_code == 401                            # signed out everywhere
        assert ("password.reset", ALI) in audit_actions(box)
        assert ("POST", "/logout?scope=global") in [c[:2] for c in site.calls]

    def test_a_reset_lifts_the_lock(self, client, site):
        for _ in range(5):
            login(client, "wrong")
        assert check(client).status_code == 200 and reset(client).status_code == 200
        assert login(client, NEW).status_code == 200

    def test_a_wrong_code(self, client, site):
        assert check(client, "11111111").status_code == 400
        assert reset(client, "11111111").status_code == 400
        assert site.password == WEB_PASSWORD

    def test_a_right_code_does_not_open_another_email(self, client, site):
        assert check(client).status_code == 200
        assert reset(client, email="other@example.com").status_code == 400

    def test_a_short_password_spends_nothing(self, client, site):
        assert check(client).status_code == 200
        assert reset(client, password="short").status_code == 422
        assert reset(client).status_code == 200

    def test_the_same_password_again_is_fine(self, client, site):
        site.put = (422, {"error_code": "same_password"})
        assert check(client).status_code == 200
        assert reset(client, password=WEB_PASSWORD + "!").status_code == 200

    def test_the_code_survives_the_website_going_away_for_a_moment(self, client, site):
        assert check(client).status_code == 200
        site.down = True
        assert reset(client).status_code == 502
        site.down = False
        assert reset(client).status_code == 200

    def test_a_box_account_is_never_reset_through_the_website(self, client, site):
        assert check(client, email="boss@example.com").status_code == 400
        assert site.calls == []


class TestTheParts:
    def test_the_proof_is_forgotten_after_ten_minutes_and_once_used(self):
        now, site = [0.0], Site()
        accounts = BoxAccounts(call=site.service, function=site.function, clock=lambda: now[0])
        assert accounts.check(LINK, ALI, "12345678")
        now[0] = HOLD_S + 1
        assert not accounts.check(LINK, ALI, "12345678") and accounts._held == {}

    @pytest.mark.parametrize("status,error", [(429, TooMany), (500, Unreachable)])
    def test_other_answers(self, status, error):
        accounts = BoxAccounts(call=lambda *a: (status, {}), function=lambda *a: (status, {}))
        with pytest.raises(error):
            accounts.sign_in(LINK, ALI, "x")
        with pytest.raises(error):
            accounts.check(LINK, ALI, "12345678")

    def test_a_code_that_is_not_digits_is_not_sent_anywhere(self):
        site = Site()
        assert not BoxAccounts(call=site.service).check(LINK, ALI, "12345678&x")
        assert site.calls == []

    def test_wrong_codes_are_limited_for_one_email_whatever_device_asks(self):
        now, site = [0.0], Site()
        accounts = BoxAccounts(call=site.service, function=site.function, clock=lambda: now[0])
        for n in range(5):
            assert not accounts.check(LINK, ALI, f"0000000{n}")
        with pytest.raises(TooMany):
            accounts.check(LINK, ALI.upper(), "12345678")
        assert len(site.calls) == 5
        now[0] = HOLD_S + 1
        assert accounts.check(LINK, ALI, "12345678")

    def test_a_password_the_website_refuses_is_said_truly(self, client, site):
        site.put = (422, {"error_code": "weak_password"})
        assert check(client).status_code == 200
        answer = reset(client)
        assert answer.status_code == 422 and "different" in answer.json()["detail"]

    def test_a_connection_that_breaks_half_way_is_not_a_crash(self):
        import http.client

        def broken(*args):
            raise http.client.IncompleteRead(b"")
        accounts = BoxAccounts(call=broken, function=broken)
        with pytest.raises(Unreachable):
            accounts.sign_in(LINK, ALI, "x")
        with pytest.raises(Unreachable):
            accounts.check(LINK, ALI, "12345678")

    def test_a_password_longer_than_any_account_has_is_just_wrong(self):
        site = Site()
        assert BoxAccounts(function=site.function).sign_in(LINK, ALI, "س" * 400) is None
        assert site.asked == []
