"""Signed developer commands (spec 032, research R2; P32-FR-004)."""

from __future__ import annotations

import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vg.developer import signing
from vg.developer.store import DeveloperStore
from vg.licence import keys as licence_keys

SERIAL = "VG-0000-0001"


@pytest.fixture
def key():
    return Ed25519PrivateKey.generate()


def _check(token, key, serial=SERIAL, method="POST", path="/developer/x", body=b"{}",
           now=None):
    return signing.check_command(token, serial, method, path, body,
                                 now if now is not None else time.time(), key.public_key())


def _sign(key, serial=SERIAL, method="POST", path="/developer/x", body=b"{}", now=None):
    return signing.sign_command(key, serial, method, path, body,
                                now if now is not None else time.time())


def test_a_signed_command_checks(key):
    checked = _check(_sign(key), key)
    assert len(checked.nonce) == 32


def test_signed_by_another_key_is_refused(key):
    other = Ed25519PrivateKey.generate()
    with pytest.raises(signing.Refused, match="not signed by the developer key"):
        _check(_sign(other), key)


def test_made_for_another_box_is_refused_and_names_both(key):
    with pytest.raises(signing.Refused, match="VG-0000-0002.*VG-0000-0001"):
        _check(_sign(key, serial="VG-0000-0002"), key)


@pytest.mark.parametrize("offset", [-301, 301])
def test_too_old_or_from_the_future_is_refused(key, offset):
    now = time.time()
    with pytest.raises(signing.Refused, match="clock"):
        _check(_sign(key, now=now + offset), key, now=now)


@pytest.mark.parametrize("change", [
    {"method": "DELETE"}, {"path": "/developer/y"}, {"body": b'{"a":1}'},
    {"path": "/developer/x?limit=5"},
])
def test_a_changed_method_path_or_body_is_refused(key, change):
    with pytest.raises(signing.Refused, match="changed after it was signed"):
        _check(_sign(key), key, **change)


def test_a_licence_key_is_not_a_command(key):
    with pytest.raises(signing.Refused, match="not a signed developer command"):
        _check("VGK1-AAAA-BBBB", key)


def test_damaged_and_truncated_tokens_are_refused(key):
    token = _sign(key)
    with pytest.raises(signing.Refused):
        _check(token[:-6], key)
    with pytest.raises(signing.Refused):
        _check(token[:10] + ("A" if token[10] != "A" else "B") + token[11:], key)


def test_no_public_key_or_no_serial_refuses_everything(key):
    with pytest.raises(signing.Refused, match="no developer key built in"):
        signing.check_command(_sign(key), SERIAL, "POST", "/developer/x", b"{}",
                              time.time(), None)
    with pytest.raises(signing.Refused, match="cannot read its own serial"):
        _check(_sign(key), key, serial=None)


def test_the_developer_key_is_not_the_licence_key():
    assert signing.DEV_PUBLIC_KEY_HEX
    assert signing.DEV_PUBLIC_KEY_HEX != licence_keys.PUBLIC_KEY_HEX


def test_a_nonce_works_once_even_across_a_restart(tmp_path):
    store = DeveloperStore(tmp_path / "d.db")
    now = time.time()
    assert store.use_nonce("ab" * 16, now) is True
    assert store.use_nonce("ab" * 16, now + 1) is False
    store.close_db()
    again = DeveloperStore(tmp_path / "d.db")
    try:
        assert again.use_nonce("ab" * 16, now + 2) is False
        # Long after the time window, the row is swept; the time check alone
        # refuses such an old command by then.
        assert again.use_nonce("cd" * 16, now + 10_000) is True
        assert again.use_nonce("ab" * 16, now + 10_001) is True
    finally:
        again.close_db()


def test_the_log_keeps_order_and_outcome(tmp_path):
    store = DeveloperStore(tmp_path / "d.db")
    try:
        first = store.log("local 127.0.0.1", "restart", "engine")
        store.log("relay abc", "apply")
        store.finish(first, "done")
        rows = store.recent(10)
        assert [r["action"] for r in rows] == ["apply", "restart"]
        assert rows[1]["outcome"] == "done"
    finally:
        store.close_db()
