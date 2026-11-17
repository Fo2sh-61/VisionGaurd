"""Licence state (spec 028): plans, the calendar, activation outcomes, a clock
set back, and a database that came from another box."""

from __future__ import annotations

import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vg.licence import FREE_PLACES, Licence, LicenceStore, state_on
from vg.licence import keys as K

PRIVATE = Ed25519PrivateKey.generate()
PUBLIC = PRIVATE.public_key()
SERIAL = "VG-3F7A-91C2"
UNTIL = date(2027, 12, 31)


class Calendar:
    def __init__(self, day: date) -> None:
        self.day = day

    def __call__(self) -> str:
        return self.day.isoformat()


def key(kind="pro", until=UNTIL, serial=SERIAL) -> str:
    return K.sign(K.Key(kind, serial, until), PRIVATE)


def licence(day=date(2026, 11, 16), store=None, serial=(SERIAL, None)):
    cal = Calendar(day)
    return Licence(store or LicenceStore(), serial, cal, PUBLIC), cal


@pytest.mark.parametrize("today,expected", [
    (UNTIL - timedelta(days=30), "active"),
    (UNTIL - timedelta(days=8), "active"),
    (UNTIL - timedelta(days=7), "expiring"),
    (UNTIL, "expiring"),
    (UNTIL + timedelta(days=1), "grace"),
    (UNTIL + timedelta(days=4), "grace"),
    (UNTIL + timedelta(days=5), "expired"),
])
def test_the_calendar(today, expected):
    assert state_on(today, UNTIL) == expected


def test_a_box_with_no_key_is_free():
    lic, _ = licence()
    snap = lic.snapshot()
    assert (snap.plan, snap.state, snap.valid_until) == ("free", None, None)
    assert snap.places_allowed == FREE_PLACES
    assert snap.status("vehicles") == "not_in_plan" and snap.status("stations") == "not_in_plan"
    assert all(snap.included(f) for f in ("attendance", "counting", "intrusion"))
    assert not snap.ask_unlimited


def test_a_pro_key_makes_the_box_pro():
    lic, _ = licence()
    assert lic.activate(key(), "admin").outcome == "activated"
    snap = lic.snapshot()
    assert (snap.plan, snap.state, snap.valid_until) == ("pro", "active", UNTIL)
    assert snap.places_allowed is None and snap.ask_unlimited
    assert snap.status("vehicles") == "included"


def test_the_story_end_to_end():
    lic, cal = licence()
    lic.activate(key(), "admin")
    cal.day = date(2027, 12, 1)
    assert lic.snapshot().state == "active" and lic.snapshot().days_left is None
    cal.day = date(2027, 12, 24)
    assert lic.snapshot().state == "expiring" and lic.snapshot().days_left == 7
    cal.day = date(2028, 1, 1)
    snap = lic.snapshot()
    assert snap.state == "grace" and snap.included("vehicles") and snap.days_left == 4
    cal.day = date(2028, 1, 5)
    snap = lic.snapshot()
    assert snap.state == "expired" and snap.status("vehicles") == "paused"
    assert snap.places_allowed == FREE_PLACES and not snap.ask_unlimited
    assert snap.grace_until == date(2028, 1, 5)
    renew = lic.activate(key("renew", date(2028, 12, 31)), "admin")
    assert renew.outcome == "activated"
    assert lic.snapshot().state == "active"


@pytest.mark.parametrize("text,outcome", [
    ("VGK1-NOTAKEY", "damaged"),
    (None, "other_box"),
    ("past", "past_date"),
    ("renew", "does_not_fit"),
])
def test_refused_keys_change_nothing(text, outcome):
    lic, _ = licence()
    text = {None: key(serial="VG-0000-0001"), "past": key(until=date(2026, 1, 1)),
            "renew": key("renew")}.get(text, text)
    attempt = lic.activate(text, "admin")
    assert attempt.outcome == outcome
    assert lic.snapshot().plan == "free"
    assert lic.store.rows() == []
    if outcome == "other_box":
        assert attempt.other_serial == "VG-0000-0001"
    if outcome == "past_date":
        assert attempt.valid_until == date(2026, 1, 1)


def test_the_same_key_twice_is_calm():
    lic, _ = licence()
    lic.activate(key(), "admin")
    assert lic.activate(key(), "admin").outcome == "unchanged"
    assert len(lic.store.rows()) == 1


def test_an_earlier_ending_key_does_not_shorten_the_licence():
    lic, _ = licence()
    lic.activate(key(), "admin")
    assert lic.activate(key(until=date(2027, 6, 1)), "admin").outcome == "does_not_fit"
    assert lic.activate(key(until=date(2028, 6, 1)), "admin").outcome == "activated"
    assert lic.snapshot().valid_until == date(2028, 6, 1)


def test_no_serial_means_free_and_no_activation():
    lic, _ = licence(serial=(None, "no board serial was found"))
    snap = lic.snapshot()
    assert snap.plan == "free" and "no board serial" in snap.problem
    assert lic.activate(key(), "admin").outcome == "no_serial"


def test_the_audit_hook_runs_before_the_change_and_can_stop_it():
    lic, _ = licence()
    seen = []

    def audit(attempt):
        seen.append((attempt.outcome, len(lic.store.rows())))
        raise RuntimeError("audit store down")

    with pytest.raises(RuntimeError):
        lic.activate(key(), "admin", before_change=audit)
    assert seen == [("activated", 0)]
    assert lic.snapshot().plan == "free"


def test_setting_the_clock_back_never_lengthens_a_licence():
    lic, cal = licence()
    lic.activate(key(), "admin")
    cal.day = date(2028, 2, 1)
    assert lic.snapshot().state == "expired"
    cal.day = date(2027, 1, 1)
    assert lic.snapshot().state == "expired"
    assert lic.snapshot().today == date(2028, 2, 1)


def test_the_licence_and_the_mark_survive_a_restart():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "vg.db"
        store = LicenceStore(db)
        lic, cal = licence(store=store)
        lic.activate(key(), "admin")
        cal.day = date(2028, 2, 1)
        lic.snapshot()
        store.close_db()

        store2 = LicenceStore(db)
        again, _ = licence(day=date(2026, 1, 1), store=store2)
        snap = again.snapshot()
        assert (snap.plan, snap.state) == ("pro", "expired")
        assert store2.persistent
        store2.close_db()


def test_a_database_from_another_box_counts_for_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "vg.db"
        store = LicenceStore(db)
        lic, _ = licence(store=store)
        lic.activate(key(), "admin")
        store.close_db()

        store2 = LicenceStore(db)
        other, _ = licence(store=store2, serial=("VG-0000-0001", None))
        snap = other.snapshot()
        assert snap.plan == "free"
        assert SERIAL in snap.problem and "VG-0000-0001" in snap.problem
        store2.close_db()


def test_a_build_without_a_public_key_says_so():
    lic = Licence(LicenceStore(), (SERIAL, None), Calendar(date(2026, 11, 16)), None)
    assert "public key" in lic.snapshot().problem
    assert lic.activate(key(), "admin").outcome == "damaged"


def test_tick_reports_a_change_of_state_once():
    lic, cal = licence()
    lic.activate(key(), "admin")
    assert lic.tick() is False
    cal.day = date(2028, 1, 5)
    assert lic.tick() is True
    assert lic.tick() is False


# -- review fixes, 16 Nov 2026 -------------------------------------------------

def test_a_database_failure_does_not_forget_the_keys_already_accepted():
    """A broken file used to leave only keys added after it broke, so a renewal
    answered 'activated' while the box silently became Free."""
    with tempfile.TemporaryDirectory() as tmp:
        store = LicenceStore(Path(tmp) / "vg.db")
        lic, _ = licence(store=store)
        lic.activate(key(), "admin")
        store._fall_back(RuntimeError("database is locked"))
        assert lic.activate(key("renew", date(2028, 12, 31)), "admin").outcome == "activated"
        snap = lic.snapshot()
        assert (snap.plan, snap.valid_until) == ("pro", date(2028, 12, 31))
        assert "could not be saved" in snap.problem
        store.close_db()


def test_a_clock_that_ran_ahead_is_cleared_by_a_new_key():
    """One trip into the future must not age the licence for ever."""
    lic, cal = licence()
    lic.activate(key(), "admin")
    cal.day = date(2099, 1, 1)
    lic.snapshot()
    cal.day = date(2026, 11, 20)
    snap = lic.snapshot()
    assert snap.state == "expired" and "box clock reads" in snap.problem
    assert lic.activate(key(until=date(2028, 6, 30)), "admin").outcome == "activated"
    snap = lic.snapshot()
    assert (snap.state, snap.problem) == ("active", None)


def test_setting_the_clock_back_and_repasting_the_old_key_gains_nothing():
    lic, cal = licence()
    lic.activate(key(), "admin")
    cal.day = date(2028, 2, 1)
    lic.snapshot()
    cal.day = date(2027, 6, 1)
    assert lic.activate(key(), "admin").outcome == "unchanged"
    assert lic.snapshot().state == "expired"


def test_an_unreadable_stored_day_does_not_stop_the_licence():
    lic, _ = licence()
    lic.store.set_mark("not-a-date")
    assert lic.snapshot().plan == "free"
