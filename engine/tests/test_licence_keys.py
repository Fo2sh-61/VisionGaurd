"""Licence keys (spec 028, P14-FR-720/721): a key works on one box, cannot be
forged, and survives being pasted out of an email or WhatsApp."""

from __future__ import annotations

from datetime import date

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vg.licence import keys as K
from vg.licence.serial import read_serial, short

PRIVATE = Ed25519PrivateKey.generate()
PUBLIC = PRIVATE.public_key()
KEY = K.Key("pro", "VG-3F7A-91C2", date(2027, 12, 31))


def test_a_key_reads_back_as_it_was_made():
    text = K.sign(KEY, PRIVATE)
    assert text.startswith("VGK1-")
    assert K.read(text, PUBLIC) == KEY


def test_a_key_is_about_a_hundred_and_twenty_characters():
    assert 100 <= len(K.sign(KEY, PRIVATE)) <= 150


def test_pasting_mangles_nothing_that_matters():
    text = K.sign(KEY, PRIVATE)
    mangled = "  " + text.lower().replace("-", " ") + "\n"
    assert K.read(mangled, PUBLIC) == KEY
    no_dashes = text.replace("-", "")
    assert K.read(no_dashes, PUBLIC) == KEY


def test_look_alike_digits_are_forgiven():
    text = K.sign(KEY, PRIVATE)
    body = text[5:].replace("O", "0").replace("I", "1").replace("B", "8")
    assert K.read("VGK1-" + body, PUBLIC) == KEY


def test_every_single_character_change_is_refused():
    text = K.sign(KEY, PRIVATE)
    flat = text.replace("-", "")
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
    for i in range(len("VGK1"), len(flat)):
        swapped = alphabet[(alphabet.index(flat[i]) + 1) % len(alphabet)]
        changed = flat[:i] + swapped + flat[i + 1:]
        with pytest.raises(K.KeyDamaged):
            K.read(changed, PUBLIC)


def test_another_signer_is_refused():
    forged = K.sign(KEY, Ed25519PrivateKey.generate())
    with pytest.raises(K.KeyDamaged):
        K.read(forged, PUBLIC)


@pytest.mark.parametrize("text", ["", "hello", "VGK1-", "VGK1-AAAA-BBBB", "XYZ1-" + "A" * 116])
def test_nonsense_is_damaged_not_an_error(text):
    with pytest.raises(K.KeyDamaged):
        K.read(text, PUBLIC)


def test_a_build_without_a_public_key_accepts_nothing():
    with pytest.raises(K.KeyDamaged):
        K.read(K.sign(KEY, PRIVATE), None)


def test_renew_keys_and_dates_round_trip():
    for kind, until in (("renew", date(2028, 1, 1)), ("pro", date(2020, 1, 1)), ("pro", date(2199, 6, 6))):
        key = K.Key(kind, "VG-0000-0001", until)
        assert K.read(K.sign(key, PRIVATE), PUBLIC) == key


def test_bad_serials_and_kinds_are_refused_when_making_a_key():
    with pytest.raises(ValueError):
        K.pack(K.Key("pro", "VG-XYZ", date(2027, 1, 1)))
    with pytest.raises(ValueError):
        K.pack(K.Key("gold", "VG-0000-0001", date(2027, 1, 1)))


def test_the_serial_is_short_and_stable():
    assert short("abc") == short("abc ")
    assert short("abc") != short("abd")
    assert len(short("abc")) == len("VG-XXXX-XXXX")
    K.serial_bytes(short("abc"))  # always a valid serial


def test_a_jetson_serial_is_read_from_the_device_tree(tmp_path):
    path = tmp_path / "serial-number"
    path.write_bytes(b"1423521063421\x00")
    assert read_serial("linux", (path,)) == (short("1423521063421"), None)


def test_no_serial_says_why_and_invents_nothing(tmp_path):
    serial, why = read_serial("linux", (tmp_path / "missing",))
    assert serial is None and "no board serial" in why
    empty = tmp_path / "empty"
    empty.write_bytes(b"\x00")
    serial, why = read_serial("linux", (empty,))
    assert serial is None and "empty" in why
