from __future__ import annotations

import base64
import json
from urllib.parse import parse_qs, quote

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from conftest import decode_code, sample_report
from vgdir.watch import SILENT_S


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def verify(ticket: str, key_hex: str) -> dict:
    payload, sig = ticket.split(".")
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(key_hex)).verify(unb64(sig), unb64(payload))
    return json.loads(unb64(payload))


@pytest.fixture
def linked(world):
    """An owner, a customer with access, and a site that has reported with a relay."""
    world.make_account("owner@x.org", "owner")
    cust = world.make_account("Ali@Example.com")
    owner = world.signed_in("owner@x.org")
    code = decode_code(owner.post("/boxes", json={"name": "Gate house", "customer": "A"}
                                  ).json()["link_code"])
    world.store.grant("t", cust.id, "s1", True)
    assert world.report(code["secret"]).status_code == 204
    return world, code, owner, world.signed_in("ali@example.com")


def test_ticket_verifies_with_the_public_key_in_the_link_code(linked):
    world, code, _, ali = linked
    r = ali.post("/sites/s1/open")
    assert r.status_code == 200
    claims = verify(r.json()["ticket"], code["key"])
    assert claims["email"] == "ali@example.com" and claims["site"] == "s1"
    assert len(claims["id"]) == 32
    assert 0 < claims["exp"] - world.clock.t <= 60


def test_ticket_does_not_verify_when_changed_or_with_another_key(linked):
    world, code, _, ali = linked
    ticket = ali.post("/sites/s1/open").json()["ticket"]
    payload, sig = ticket.split(".")
    forged = json.loads(unb64(payload))
    forged["email"] = "someone@else.org"
    bad = base64.urlsafe_b64encode(json.dumps(forged).encode()).decode().rstrip("=") + "." + sig
    with pytest.raises(InvalidSignature):
        verify(bad, code["key"])
    with pytest.raises(InvalidSignature):
        other = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        verify(ticket, other)


def test_each_ticket_is_new(linked):
    _, _, _, ali = linked
    a = ali.post("/sites/s1/open").json()["ticket"]
    b = ali.post("/sites/s1/open").json()["ticket"]
    assert a != b


def test_link_is_the_app_open_route_with_the_site_link_inside(linked):
    _, _, _, ali = linked
    body = ali.post("/sites/s1/open").json()
    assert body["site_link"] == ("https://www.vision-guard.org/console/#site="
                                 + quote("https://name.shares.zrok.io", safe="") + "&fp=ab12cd34")
    head, frag = body["link"].split("#", 1)
    assert head == "https://www.vision-guard.org/console/"
    route, query = frag.split("?", 1)
    assert route == "/open"
    q = parse_qs(query)
    assert q["link"][0] == body["site_link"] and q["ticket"] == [body["ticket"]]


def test_audit_line_is_written_before_the_ticket_is_made(linked):
    world, _, _, ali = linked
    seen = []

    class Spy:
        def sign(self, data):
            seen.append([r["action"] for r in world.store.audit_rows()])
            raise RuntimeError("signing failed")

    world.d.ticket_key = Spy()
    with pytest.raises(RuntimeError):
        ali.post("/sites/s1/open")
    assert "ticket.issue" in seen[0]


def test_site_must_be_online_and_reachable(linked):
    world, code, _, ali = linked
    world.clock.advance(SILENT_S + 1)
    r = ali.post("/sites/s1/open")
    assert r.status_code == 409 and "offline" in r.json()["detail"]
    world.report(code["secret"], sample_report(relay=None))
    r = ali.post("/sites/s1/open")
    assert r.status_code == 409 and "outside" in r.json()["detail"]
    assert ali.get("/sites").json()[0]["can_open"] is False


def test_never_reported_cannot_be_opened(world):
    world.make_account("owner@x.org", "owner")
    world.make_site()
    r = world.signed_in("owner@x.org").post("/sites/s1/open")
    assert r.status_code == 409


def test_owner_can_open_any_site(linked):
    world, code, owner, _ = linked
    r = owner.post("/sites/s1/open")
    assert r.status_code == 200
    assert verify(r.json()["ticket"], code["key"])["email"] == "owner@x.org"


def test_signed_out_cannot_open(linked):
    world, *_ = linked
    assert world.client().post("/sites/s1/open").status_code == 401


def test_ticket_key_is_kept_across_restarts(world):
    from vgdir.store import load_or_create_ticket_key, public_hex
    import os

    again = load_or_create_ticket_key(os.path.dirname(world.store.path))
    assert public_hex(again) == public_hex(world.d.ticket_key)
