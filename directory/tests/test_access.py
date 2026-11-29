from __future__ import annotations

from conftest import PASSWORD, decode_code


def two_customers(world):
    world.make_account("owner@x.org", "owner")
    ali = world.make_account("ali@x.org")
    bob = world.make_account("bob@x.org")
    owner = world.signed_in("owner@x.org")
    for name in ("Site A", "Site B"):
        code = decode_code(owner.post("/boxes", json={"name": name, "customer": "C"}
                                      ).json()["link_code"])
        assert world.report(code["secret"]).status_code == 204
    world.store.grant("t", ali.id, "s1", False)
    world.store.grant("t", bob.id, "s2", False)
    return owner, ali, bob


def test_signed_out_is_401_everywhere_that_needs_a_session(world):
    c = world.client()
    for method, path in [("get", "/me"), ("get", "/sites"), ("get", "/boxes"),
                         ("post", "/boxes"), ("post", "/accounts"), ("post", "/access"),
                         ("delete", "/access"), ("post", "/auth/logout"), ("get", "/accounts"),
                         ("post", "/sites/s1/open")]:
        assert getattr(c, method)(path).status_code == 401, path


def test_customer_gets_403_on_every_owner_path(world):
    two_customers(world)
    c = world.signed_in("ali@x.org")
    assert c.get("/boxes").status_code == 403
    assert c.post("/boxes", json={"name": "x"}).status_code == 403
    assert c.get("/accounts").status_code == 403
    assert c.post("/accounts", json={"email": "z@x.org", "name": "Z"}).status_code == 403
    assert c.post("/access", json={"account_id": 2, "site_id": "s1"}).status_code == 403
    assert c.request("DELETE", "/access", json={"account_id": 2, "site_id": "s1"}).status_code == 403
    assert c.post("/accounts/1/invite").status_code == 403
    assert world.store.list_accounts().__len__() == 3     # nothing was created


def test_customer_sees_only_their_sites(world):
    two_customers(world)
    ali = world.signed_in("ali@x.org").get("/sites").json()
    assert [s["id"] for s in ali] == ["s1"]
    assert set(ali[0]) == {"id", "name", "state", "since", "as_of", "can_open"}
    assert ali[0]["state"] == "online" and ali[0]["can_open"] is True
    owner = world.signed_in("owner@x.org").get("/sites").json()
    assert [s["id"] for s in owner] == ["s1", "s2"]


def test_customer_cannot_open_another_customers_site(world):
    two_customers(world)
    c = world.signed_in("ali@x.org")
    assert c.post("/sites/s2/open").status_code == 404
    assert c.post("/sites/nope/open").status_code == 404     # same answer: it hides what exists
    assert not any(r["action"] == "ticket.issue" and r["subject"] == "s2"
                   for r in world.store.audit_rows())


def test_removing_access_ends_it_at_once(world):
    owner, ali, _ = two_customers(world)
    c = world.signed_in("ali@x.org")
    assert c.post("/sites/s1/open").status_code == 200
    assert owner.request("DELETE", "/access", json={"account_id": ali.id, "site_id": "s1"}
                         ).status_code == 200
    assert c.get("/sites").json() == []
    assert c.post("/sites/s1/open").status_code == 404
    assert [r for r in world.store.audit_rows() if r["action"] == "access.remove"]


def test_owner_creates_customer_and_first_link_works_once(world):
    world.make_account("owner@x.org", "owner")
    owner = world.signed_in("owner@x.org")
    r = owner.post("/accounts", json={"email": "New@X.org", "name": "New"})
    assert r.status_code == 200
    link = r.json()["first_sign_in_link"]
    assert link.startswith("https://dir.example.org/sign-in.html?first=")
    token = link.split("first=")[1]
    c = world.client()
    assert c.post("/auth/first", json={"token": token, "password": "short"}).status_code == 400
    assert c.post("/auth/first", json={"token": token, "password": PASSWORD}).status_code == 200
    assert c.get("/me").json() == {"name": "New", "kind": "customer"}
    assert world.client().post("/auth/first", json={"token": token, "password": PASSWORD}
                               ).status_code == 400
    assert world.client().post("/accounts", json={"email": "a@b.org", "name": "n"}).status_code == 401
    assert owner.post("/accounts", json={"email": "new@x.org", "name": "Dup"}).status_code == 409


def test_give_access_over_http_and_alerts_flag(world):
    owner, _, bob = two_customers(world)
    r = owner.post("/access", json={"account_id": bob.id, "site_id": "s1", "alerts": True})
    assert r.status_code == 200
    assert {a.email for a in world.store.alert_recipients("s1")} == {"owner@x.org", "bob@x.org"}
    assert world.signed_in("bob@x.org").get("/sites").json().__len__() == 2


def test_logout_ends_the_session(world):
    two_customers(world)
    c = world.signed_in("ali@x.org")
    assert c.post("/auth/logout").status_code == 200
    assert c.get("/me").status_code == 401


def test_disabled_account_cannot_sign_in_and_loses_its_session(world):
    _, ali, _ = two_customers(world)
    c = world.signed_in("ali@x.org")
    world.store.set_disabled("t", ali.id, True)
    assert c.get("/me").status_code == 401
    assert world.client().post("/auth/login", json={"email": "ali@x.org", "password": PASSWORD}
                               ).status_code == 401


def test_healthz_is_always_200_with_up_since(world):
    r = world.client().get("/healthz")
    assert r.status_code == 200 and r.json()["up_since"]["utc"].endswith("Z")


def test_wrong_password_and_unknown_email_look_the_same(world):
    world.make_account("a@x.org")
    c = world.client()
    a = c.post("/auth/login", json={"email": "a@x.org", "password": "wrong wrong wrong"})
    b = c.post("/auth/login", json={"email": "nobody@x.org", "password": "wrong wrong wrong"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
