from __future__ import annotations

import pytest

from conftest import PASSWORD
from vgdir import passwords
from vgdir.store import SESSION_IDLE_S, BadLogin, Locked


def test_first_sign_in_link_is_single_use_and_expires(world):
    s = world.store
    acc = s.create_account("t", "Ali@Example.com", "Ali", "customer")
    token, _ = s.issue_invite("t", acc.id)
    s.redeem_invite(token, PASSWORD)
    with pytest.raises(BadLogin):
        s.redeem_invite(token, PASSWORD)  # second use
    token2, _ = s.issue_invite("t", acc.id)
    world.clock.advance(24 * 3600 + 1)
    with pytest.raises(BadLogin):
        s.redeem_invite(token2, PASSWORD)  # expired


def test_short_password_is_refused_and_the_link_is_not_used_up(world):
    s = world.store
    acc = s.create_account("t", "a@x.org", "A", "customer")
    token, _ = s.issue_invite("t", acc.id)
    with pytest.raises(passwords.WeakPassword):
        s.redeem_invite(token, "short")
    s.redeem_invite(token, PASSWORD)


def test_email_is_case_insensitive_and_unique(world):
    world.make_account("Ali@Example.com")
    assert world.store.get_account_by_email("ali@example.COM") is not None
    with pytest.raises(Exception):
        world.store.create_account("t", "ALI@example.com", "x", "customer")


def test_lockout_after_five_wrong_in_fifteen_minutes(world):
    world.make_account("a@x.org")
    s = world.store
    for _ in range(5):
        with pytest.raises(BadLogin):
            s.login("a@x.org", "wrong wrong wrong")
    with pytest.raises(Locked):
        s.login("a@x.org", PASSWORD)  # even the right one, while locked
    world.clock.advance(15 * 60 + 1)
    assert s.login("a@x.org", PASSWORD).email == "a@x.org"


def test_four_wrong_do_not_lock(world):
    world.make_account("a@x.org")
    for _ in range(4):
        with pytest.raises(BadLogin):
            world.store.login("a@x.org", "wrong wrong wrong")
    assert world.store.login("a@x.org", PASSWORD)


def test_lockout_over_http_is_429(world):
    world.make_account("a@x.org")
    c = world.client()
    for _ in range(5):
        assert c.post("/auth/login", json={"email": "a@x.org", "password": "nope nope nope"}
                      ).status_code == 401
    assert c.post("/auth/login", json={"email": "a@x.org", "password": PASSWORD}).status_code == 429


def test_session_ends_after_twelve_hours_unused_but_not_when_used(world):
    acc = world.make_account("a@x.org")
    s = world.store
    token = s.new_session(acc.id)
    world.clock.advance(SESSION_IDLE_S - 60)
    assert s.session_account(token)            # used: the idle clock restarts
    world.clock.advance(SESSION_IDLE_S - 60)
    assert s.session_account(token)
    world.clock.advance(SESSION_IDLE_S + 1)
    assert s.session_account(token) is None


def test_only_hashes_are_stored(world):
    acc = world.make_account("a@x.org")
    token = world.store.new_session(acc.id)
    _, secret = world.make_site()
    assert world.store._one("SELECT 1 FROM session WHERE token_hash=?", (token,)) is None
    assert world.store._one("SELECT 1 FROM site WHERE secret_hash=?", (secret,)) is None
    assert world.store._one("SELECT 1 FROM account WHERE password_hash=?", (PASSWORD,)) is None


def test_disabling_an_account_ends_its_sessions(world):
    acc = world.make_account("a@x.org")
    token = world.store.new_session(acc.id)
    world.store.set_disabled("t", acc.id, True)
    assert world.store.session_account(token) is None
    with pytest.raises(BadLogin):
        world.store.login("a@x.org", PASSWORD)


def test_audit_line_exists_before_a_change_that_fails(world, monkeypatch):
    s = world.store

    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(s, "_do_create_account", boom)
    with pytest.raises(RuntimeError):
        s.create_account("owner@x.org", "new@x.org", "New", "customer")
    assert s.get_account_by_email("new@x.org") is None
    assert any(r["action"] == "account.create" and r["subject"] == "new@x.org"
               for r in s.audit_rows())

    monkeypatch.setattr(s, "_do_create_site", boom)
    with pytest.raises(RuntimeError):
        s.create_site("owner@x.org", "Gate", "A")
    assert any(r["action"] == "site.create" for r in s.audit_rows())
    assert s.list_sites() == []


def test_access_changes_are_audited_in_order(world):
    acc = world.make_account("a@x.org")
    site_id, _ = world.make_site()
    world.store.grant("o", acc.id, site_id, True)
    world.store.revoke("o", acc.id, site_id)
    actions = [r["action"] for r in world.store.audit_rows()]
    assert actions.index("access.give") < actions.index("access.remove")
