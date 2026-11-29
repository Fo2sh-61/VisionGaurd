from __future__ import annotations

from conftest import decode_code, sample_report
from vgdir.app import REPORT_KEYS, instant

# What contracts/report.md lists. If this and the contract disagree, the contract wins.
CONTRACT_KEYS = {"v", "site_name", "serial", "version", "licence", "cameras", "relay"}


def test_whitelist_is_exactly_the_contract():
    assert set(REPORT_KEYS) == CONTRACT_KEYS
    assert set(sample_report()) == CONTRACT_KEYS


def test_good_report_is_accepted_with_204_and_directory_clock(world):
    site_id, secret = world.make_site()
    r = world.report(secret)
    assert r.status_code == 204 and r.content == b""
    assert world.store.get_report(site_id)["received_at"] == world.clock.t


def test_the_boxs_own_time_is_never_used(world):
    site_id, secret = world.make_site()
    world.report(secret)
    world.clock.advance(100)
    world.report(secret, sample_report(version="0.2.0"))
    rep = world.store.get_report(site_id)
    assert rep["received_at"] == world.clock.t and rep["body"]["version"] == "0.2.0"


def test_extra_key_is_rejected_with_the_reason(world):
    site_id, secret = world.make_site()
    r = world.report(secret, sample_report(plates=["ABC123"]))
    assert r.status_code == 400
    assert "plates" in r.json()["detail"]
    assert world.store.get_report(site_id) is None


def test_extra_key_inside_a_block_is_rejected(world):
    _, secret = world.make_site()
    bad = sample_report(cameras={"configured": 1, "down": 0, "reason": None, "names": []})
    assert world.report(secret, bad).status_code == 400
    bad = sample_report(relay={"url": "https://x", "fingerprint": "ab", "ip": "1.2.3.4"})
    assert world.report(secret, bad).status_code == 400


def test_missing_key_and_bad_values_are_400(world):
    _, secret = world.make_site()
    body = sample_report()
    del body["serial"]
    assert world.report(secret, body).status_code == 400
    assert world.report(secret, sample_report(v=2)).status_code == 400
    unknown_without_why = sample_report(cameras={"configured": 3, "down": None, "reason": None})
    assert world.report(secret, unknown_without_why).status_code == 400
    unknown_with_why = sample_report(
        cameras={"configured": 3, "down": None, "reason": "The camera subsystem is not running."})
    assert world.report(secret, unknown_with_why).status_code == 204


def test_wrong_or_missing_secret_is_401(world):
    world.make_site()
    assert world.report("not-the-secret").status_code == 401
    assert world.client().post("/report", json=sample_report()).status_code == 401


def test_relay_null_is_accepted(world):
    _, secret = world.make_site()
    assert world.report(secret, sample_report(relay=None)).status_code == 204


def test_not_json_is_400(world):
    _, secret = world.make_site()
    r = world.client().post("/report", content=b"{nope",
                            headers={"Authorization": f"Bearer {secret}"})
    assert r.status_code == 400


def test_instant_has_the_engines_shape():
    assert instant(0) == {"utc": "1970-01-01T00:00:00Z", "tzOffsetMinutes": 0}
    assert instant(None) is None


def test_link_code_carries_site_secret_and_key(world):
    world.make_account("o@x.org", "owner")
    c = world.signed_in("o@x.org")
    r = c.post("/boxes", json={"name": "Gate house", "customer": "Compound A"})
    assert r.status_code == 200
    code = decode_code(r.json()["link_code"])
    assert code["v"] == 1 and code["url"] == "https://dir.example.org" and code["site"] == "s1"
    assert set(code) == {"v", "url", "site", "secret", "key"} and len(code["key"]) == 64
    assert world.report(code["secret"]).status_code == 204   # the secret in the code works
    # the secret is not shown again anywhere
    assert code["secret"] not in c.get("/boxes").text


def test_session_cookie_is_httponly_secure_lax_by_default():
    import os
    import tempfile

    from fastapi.testclient import TestClient

    from conftest import PASSWORD
    from vgdir.app import create_app

    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(os.path.join(tmp, "d.sqlite"))
        try:
            s = app.state.directory.store
            acc = s.create_account("t", "a@x.org", "A", "customer")
            tok, _ = s.issue_invite("t", acc.id)
            s.redeem_invite(tok, PASSWORD)
            r = TestClient(app).post("/auth/login", json={"email": "a@x.org", "password": PASSWORD})
            header = r.headers["set-cookie"].lower()
            assert "vgd_session=" in header and "httponly" in header
            assert "secure" in header and "samesite=lax" in header
        finally:
            app.state.directory.store.close()


def test_a_box_that_cannot_read_its_licence_reports_null_not_free(world):
    # The engine sends plan/state/valid_until null when it has no licence service
    # (found by running the real engine against this directory, 29 Nov 2026).
    site_id, secret = world.make_site()
    lic = {"plan": None, "state": None, "valid_until": None}
    r = world.report(secret, sample_report(licence=lic, serial=None, site_name=""))
    assert r.status_code == 204
    assert world.store.get_report(site_id)["body"]["licence"]["plan"] is None
