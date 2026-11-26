"""The sealed channel (spec 020, P10-FR-134; contracts/relay.md).

The shared vector pins the bytes: the apps' `relay.ts` is checked against the
same file by `npm run check:relay`, so the two sides cannot drift apart.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from vg.remote import channel as ch

VECTOR = json.loads((Path(__file__).parent / "data" / "relay_vector.json").read_text())


def _key(field: str) -> ec.EllipticCurvePrivateKey:
    return serialization.load_der_private_key(base64.b64decode(VECTOR[field]), None)


SITE = ch.SiteKey(_key("site_private_pkcs8_b64"))
APP = _key("app_private_pkcs8_b64")
NOW = VECTOR["now_ms"] / 1000.0


def _channel(clock: float = NOW, randoms: list[bytes] | None = None) -> ch.Channel:
    seq = iter(randoms or [])
    return ch.Channel(SITE, clock=lambda: clock,
                      random=(lambda n: next(seq)) if randoms else os.urandom)


def _request(head: dict | None = None, body: bytes = b"", nonce: bytes | None = None) -> bytes:
    head = head or {"t": VECTOR["now_ms"], "m": "GET", "p": "/auth/me", "h": {}}
    return ch.seal_request(APP, SITE.public_point, head, body, nonce or os.urandom(12))


class TestTheSharedVector:
    def test_keys_and_fingerprint(self):
        assert SITE.public_point.hex() == VECTOR["site_point_hex"]
        assert SITE.hello() == {"v": 1, "key": VECTOR["site_spki_b64url"],
                                "fp": VECTOR["fingerprint"]}
        app_point = ch.point(APP.public_key())
        assert app_point.hex() == VECTOR["app_point_hex"]
        k_up, k_down = ch.derive(APP, SITE.public_point, app_point, SITE.public_point)
        assert (k_up.hex(), k_down.hex()) == (VECTOR["k_up_hex"], VECTOR["k_down_hex"])
        # Both ends derive the same keys.
        assert ch.derive(SITE.private_key, app_point, app_point, SITE.public_point) \
            == (k_up, k_down)

    def test_request_envelope_bytes(self):
        r = VECTOR["request"]
        env = ch.seal_request(APP, SITE.public_point, r["head"],
                              r["body_utf8"].encode(), bytes.fromhex(r["nonce_hex"]))
        assert env.hex() == r["envelope_hex"]

    def test_the_site_opens_it_and_seals_the_same_answer(self):
        r, a, c = VECTOR["request"], VECTOR["response"], VECTOR["chunk"]
        channel = _channel(randoms=[bytes.fromhex(a["nonce_hex"]), bytes.fromhex(c["nonce_hex"])])
        opened = channel.open_request(bytes.fromhex(r["envelope_hex"]))
        assert opened.head == r["head"] and opened.body == r["body_utf8"].encode()
        sealed = channel.seal_response(opened, a["head"], a["body_utf8"].encode())
        assert sealed.hex() == a["sealed_hex"]
        framed = channel.seal_chunk(opened, c["kind"], c["payload_utf8"].encode())
        assert framed.hex() == c["framed_hex"]
        assert ch.open_response(APP, SITE.public_point, sealed) == (a["head"], a["body_utf8"].encode())
        assert ch.open_chunks(APP, SITE.public_point, framed) == [(2, c["payload_utf8"].encode())]


class TestRefusals:
    def test_one_changed_byte_does_not_open(self):
        env = bytearray(_request())
        env[-1] ^= 1
        with pytest.raises(ch.Refused):
            _channel().open_request(bytes(env))

    def test_a_different_site_key_cannot_open_it(self):
        other = ch.Channel(ch.SiteKey(ec.generate_private_key(ec.SECP256R1())),
                           clock=lambda: NOW)
        with pytest.raises(ch.Refused):
            other.open_request(_request())

    @pytest.mark.parametrize("offset_s", [-61, 61])
    def test_a_stale_or_future_timestamp_is_refused(self, offset_s):
        with pytest.raises(ch.Refused):
            _channel(clock=NOW + offset_s).open_request(_request())

    def test_the_same_envelope_twice_is_refused(self):
        channel, env = _channel(), _request()
        channel.open_request(env)
        with pytest.raises(ch.Refused):
            channel.open_request(env)

    def test_a_nonce_is_forgotten_only_after_the_window(self):
        clock = [NOW]
        channel = ch.Channel(SITE, clock=lambda: clock[0])
        nonce = b"\x07" * 12
        channel.open_request(_request(nonce=nonce))
        clock[0] = NOW + ch.NONCE_MEMORY_SECONDS + 1
        # Same nonce, but by now its timestamp is stale too: still refused.
        with pytest.raises(ch.Refused):
            channel.open_request(_request(nonce=nonce))

    @pytest.mark.parametrize("envelope", [b"", b"\x02" + b"\x00" * 100, b"\x01" * 50])
    def test_garbage_is_refused(self, envelope):
        with pytest.raises(ch.Refused):
            _channel().open_request(envelope)

    def test_an_answer_cannot_be_sent_back_as_a_request(self):
        channel = _channel()
        opened = channel.open_request(_request())
        sealed = channel.seal_response(opened, {"s": 200}, b"x")
        forged = bytes([1]) + opened.app_point + sealed
        with pytest.raises(ch.Refused):
            channel.open_request(forged)


class TestTheSiteKeyFile:
    def test_made_once_and_reused(self, tmp_path):
        path = tmp_path / "remote" / "site_key.pem"
        first = ch.SiteKey.load_or_create(path)
        again = ch.SiteKey.load_or_create(path)
        assert path.exists() and first.fingerprint == again.fingerprint
        assert not path.with_suffix(".tmp").exists()

    def test_fingerprint_is_32_base32_characters(self):
        fp = SITE.fingerprint
        assert len(fp) == 32 and fp == fp.lower() and set(fp) <= set("abcdefghijklmnopqrstuvwxyz234567")

    def test_a_key_of_another_kind_is_refused(self, tmp_path):
        path = tmp_path / "site_key.pem"
        path.write_bytes(ec.generate_private_key(ec.SECP384R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        with pytest.raises(ValueError, match="P-256"):
            ch.SiteKey.load_or_create(path)
