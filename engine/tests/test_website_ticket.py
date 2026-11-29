"""Opening a site from the website: the ticket and POST /auth/website (spec 033)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from vg.auth import dev_signin
from vg.auth.store import UserStore
from vg.remote import report, ticket
from website_support import PASSWORD, close_box, keypair, make_code, open_box

NOW = 1_790_000_000.0
SITE = "s1"
PRIVATE, PUBLIC = keypair()


def fresh():
    seen: set[str] = set()

    def claim(ticket_id: str) -> bool:
        if ticket_id in seen:
            return False
        seen.add(ticket_id)
        return True
    return claim


def check(token, **kw):
    kw.setdefault("site", SITE)
    kw.setdefault("key_hex", PUBLIC)
    kw.setdefault("now", NOW)
    kw.setdefault("claim", fresh())
    return ticket.check(token, **kw)


def make(email="ali@example.com", site=SITE, exp=NOW + 60, ticket_id="a" * 32, key=PRIVATE):
    return ticket.make(key, email, site, exp, ticket_id)


class TestCheckingATicket:
    def test_a_good_ticket_returns_the_email(self):
        assert check(make()) == "ali@example.com"

    def test_ninety_seconds_ahead_is_the_most_allowed(self):
        assert check(make(exp=NOW + 90)) == "ali@example.com"
        with pytest.raises(ticket.Refused, match="longer than 90"):
            check(make(exp=NOW + 91))

    def test_a_ticket_for_another_site(self):
        with pytest.raises(ticket.Refused, match="another site"):
            check(make(site="s2"))

    @pytest.mark.parametrize("exp", [NOW, NOW - 1, NOW - 3600])
    def test_expired(self, exp):
        with pytest.raises(ticket.Refused, match="expired"):
            check(make(exp=exp))

    def test_replay_is_refused_the_second_time(self):
        claim = fresh()
        token = make()
        assert check(token, claim=claim)
        with pytest.raises(ticket.Refused, match="already used"):
            check(token, claim=claim)

    def test_a_bad_ticket_does_not_use_up_its_id(self):
        claim = fresh()
        with pytest.raises(ticket.Refused):
            check(make(site="s2"), claim=claim)
        assert check(make(), claim=claim)

    def test_signed_by_somebody_else(self):
        other, _ = keypair()
        with pytest.raises(ticket.Refused, match="not signed"):
            check(make(key=other))

    def test_changing_the_payload_breaks_the_signature(self):
        payload, signature = make().split(".")
        forged = make(email="boss@example.com").split(".")[0]
        with pytest.raises(ticket.Refused, match="not signed"):
            check(f"{forged}.{signature}")

    @pytest.mark.parametrize("token", ["", "x", "a.b.c", ".", "!!!.???", "a" * 5000, None, 5])
    def test_junk_is_refused_never_an_exception(self, token):
        with pytest.raises(ticket.Refused):
            check(token)

    def test_a_bad_key_in_the_link_is_a_refusal_not_a_crash(self):
        with pytest.raises(ticket.Refused):
            check(make(), key_hex="not hex")


@pytest.fixture
def users(tmp_path):
    store = UserStore(tmp_path / "auth.db")
    yield store
    store.close()


@pytest.fixture
def box(tmp_path, users):
    b = open_box(tmp_path, users)
    users.create_user("ali@example.com", "Ali", "it", PASSWORD)
    users.create_user("boss@example.com", "Boss", "admin", PASSWORD)
    off = users.create_user("off@example.com", "Off", "it", PASSWORD)
    b.website.save(report.parse_code(make_code(PUBLIC, site=SITE)), before=lambda: None)
    users.set_disabled(off.id, True)
    yield b
    close_box(b)


def open_with(box, token, headers=None):
    client = TestClient(box.app, headers=headers or {})
    return client.post("/auth/website", json={"ticket": token})


def tick(n: int, **kw):
    return make(ticket_id=f"{n:032x}", exp=time.time() + 60, **kw)


class TestTheEndpoint:
    def test_works_signed_out_and_signs_in_the_account_with_its_own_role(self, box):
        answer = open_with(box, tick(1, email="ali@example.com"))
        assert answer.status_code == 200
        body = answer.json()
        assert "refused" not in body and body["token"]
        assert body["user"]["email"] == "ali@example.com" and body["user"]["role"] == "it"
        me = TestClient(box.app).get("/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
        assert me.status_code == 200 and me.json()["email"] == "ali@example.com"

    def test_the_answer_has_the_same_shape_as_login(self, box):
        login = TestClient(box.app).post(
            "/auth/login", json={"email": "ali@example.com", "password": PASSWORD}).json()
        site = open_with(box, tick(2, email="ali@example.com")).json()
        assert set(site) == set(login) and set(site["user"]) == set(login["user"])

    def test_an_administrator_ticket_gives_an_administrator(self, box):
        assert open_with(box, tick(3, email="boss@example.com")).json()["user"]["role"] == "admin"

    def test_the_email_is_matched_the_way_sign_in_matches_it(self, box):
        answer = open_with(box, tick(4, email="  ALI@Example.COM".strip()))
        assert answer.json()["user"]["email"] == "ali@example.com"

    def test_no_account_with_this_email(self, box):
        answer = open_with(box, tick(5, email="nobody@example.com"))
        assert answer.status_code == 200 and "token" not in answer.json()
        assert answer.json() == {"refused": ticket.NO_ACCOUNT}

    def test_a_disabled_account(self, box):
        assert open_with(box, tick(6, email="off@example.com")).json() == {
            "refused": ticket.DISABLED}

    @pytest.mark.parametrize("name", ["other site", "expired", "bad signature", "garbage"])
    def test_expired_used_wrong_site_and_forged_all_say_the_same_thing(self, box, name):
        other, _ = keypair()
        token = {
            "other site": make(ticket_id="b" * 32, site="s2", exp=time.time() + 60),
            "expired": make(ticket_id="c" * 32, exp=time.time() - 5),
            "bad signature": make(ticket_id="d" * 32, exp=time.time() + 60, key=other),
            "garbage": "not-a-ticket",
        }[name]
        assert open_with(box, token).json() == {"refused": ticket.EXPIRED}

    def test_replay_is_refused(self, box):
        token = tick(7, email="ali@example.com")
        assert "token" in open_with(box, token).json()
        assert open_with(box, token).json() == {"refused": ticket.EXPIRED}

    def test_not_linked_says_so(self, box):
        box.website.forget(before=lambda: None)
        assert open_with(box, tick(8)).json() == {"refused": ticket.NOT_LINKED}

    def test_every_refusal_is_written_to_the_audit_log(self, box):
        open_with(box, tick(9, email="nobody@example.com"))
        open_with(box, "junk")
        actions = [(e.action, e.subject) for e in box.store.audit(20)]
        assert ("signin.website.refused", "nobody@example.com") in actions
        assert ("signin.website.refused", "ticket") in actions

    def test_a_success_is_audited_under_the_account(self, box):
        open_with(box, tick(10, email="ali@example.com"))
        assert any(e.action == "signin.website" and e.subject == "ali@example.com"
                   for e in box.store.audit(20))

    def test_nothing_but_a_ticket_is_accepted(self, box):
        client = TestClient(box.app)
        assert client.post("/auth/website", json={}).status_code == 422
        assert client.post("/auth/website", json={
            "email": "ali@example.com", "password": PASSWORD}).status_code == 422
        assert client.post("/auth/website", json={
            "ticket": tick(11), "password": PASSWORD}).status_code == 422
        assert client.get("/auth/website").status_code == 405

    def test_a_session_for_one_person_is_not_a_session_for_another(self, box):
        first = open_with(box, tick(12, email="ali@example.com")).json()["token"]
        second = open_with(box, tick(13, email="boss@example.com")).json()["token"]
        assert first != second


class TestSharedLockout:
    def test_wrong_passwords_lock_the_website_way_in_too(self, box):
        client = TestClient(box.app)
        for _ in range(5):
            client.post("/auth/login", json={"email": "ali@example.com", "password": "wrong-wrong-wrong"})
        assert client.post("/auth/login", json={
            "email": "ali@example.com", "password": PASSWORD}).status_code == 423
        assert open_with(box, tick(20, email="ali@example.com")).json() == {
            "refused": ticket.LOCKED}

    def test_refused_tickets_lock_the_email_for_login_as_well(self, box, users):
        for n in range(5):
            assert open_with(box, tick(30 + n, email="off@example.com")).json() == {
                "refused": ticket.DISABLED}
        assert users.locked_until("off@example.com") is not None
        # the lock is the same row the login reads
        assert open_with(box, tick(40, email="off@example.com")).json() == {
            "refused": ticket.LOCKED}

    def test_many_bad_tickets_from_one_address_make_it_wait(self, box):
        for n in range(20):
            open_with(box, "junk")
        assert open_with(box, tick(50, email="ali@example.com")).json() == {
            "refused": ticket.LOCKED}

    def test_a_good_sign_in_does_not_pay_off_the_failures_of_somebody_else(self, box, users):
        open_with(box, tick(60, email="nobody@example.com"))
        assert open_with(box, tick(61, email="ali@example.com")).json().get("token")


class TestTheDevSignInNeverReachesIt:
    @pytest.fixture
    def dev_box(self, tmp_path, users, monkeypatch):
        monkeypatch.delenv("VG_STRICT", raising=False)
        monkeypatch.setenv(dev_signin.ENV, "admin")
        b = open_box(tmp_path, users)
        b.website.save(report.parse_code(make_code(PUBLIC, site=SITE)), before=lambda: None)
        yield b
        close_box(b)

    def test_it_still_wants_a_real_ticket_and_hands_out_no_session(self, dev_box):
        client = TestClient(dev_box.app, base_url="http://localhost:5173",
                            client=("127.0.0.1", 50000))
        # the dev sign-in does work for ordinary pages on this machine...
        assert client.get("/auth/me").status_code == 200
        # ...but opening a site needs the ticket, whoever is asking
        refused = client.post("/auth/website", json={"ticket": "junk"})
        assert refused.json() == {"refused": ticket.EXPIRED}
        assert "token" not in refused.json()

    def test_no_account_for_the_dev_user_either(self, dev_box):
        client = TestClient(dev_box.app, base_url="http://localhost:5173",
                            client=("127.0.0.1", 50000))
        token = make(email="dev@example.com", ticket_id="e" * 32, exp=time.time() + 60)
        assert client.post("/auth/website", json={"ticket": token}).json() == {
            "refused": ticket.NO_ACCOUNT}
