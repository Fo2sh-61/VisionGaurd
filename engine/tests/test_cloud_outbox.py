"""Spec 037: the outbox keeps alert frames in order and drops stale sweeps."""

from datetime import datetime, timedelta, timezone

import pytest

from vg.cloud import outbox as O

T0 = datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc)


@pytest.fixture(params=["sqlite", "memory"])
def box(request, tmp_path):
    b = O.Outbox(tmp_path / "vg.db" if request.param == "sqlite" else None)
    yield b
    b.close_db()


def test_oldest_first_with_pictures(box):
    a = box.put(O.ALERT_FRAMES, {"alert_id": "a"}, [b"1", b"2", b"3"], T0)
    box.put(O.SWEEP, {"tiles": []}, [b"m"], T0 + timedelta(seconds=5))
    first = box.oldest()
    assert first.id == a and first.blobs == [b"1", b"2", b"3"]
    assert first.payload == {"alert_id": "a"}
    box.done(a)
    assert box.oldest().kind == O.SWEEP


def test_stale_sweeps_dropped_alert_frames_kept(box):
    box.put(O.SWEEP, {}, [b"m"], T0)
    box.put(O.ALERT_FRAMES, {"alert_id": "a"}, [b"1"], T0)
    box.put(O.SWEEP, {}, [b"m"], T0 + timedelta(minutes=51))
    dropped = box.drop_stale_sweeps(T0 + timedelta(minutes=60), 600)
    assert dropped == 1
    assert [i.kind for i in box.items()] == [O.ALERT_FRAMES, O.SWEEP]
    # An hour offline: the alert is still there, whatever its age.
    box.drop_stale_sweeps(T0 + timedelta(days=2), 600)
    assert [i.kind for i in box.items()] == [O.ALERT_FRAMES]


def test_failed_keeps_the_item_with_its_reason(box):
    i = box.put(O.ALERT_FRAMES, {}, [b"1"], T0)
    box.failed(i, "offline")
    item = box.get(i)
    assert item.attempts == 1 and item.last_error == "offline" and item.blobs == [b"1"]


def test_survives_a_restart(tmp_path):
    b = O.Outbox(tmp_path / "vg.db")
    b.put(O.ALERT_FRAMES, {"alert_id": "x"}, [b"jpeg"], T0)
    b.close_db()
    again = O.Outbox(tmp_path / "vg.db")
    try:
        assert again.oldest().payload == {"alert_id": "x"}
        assert again.oldest().blobs == [b"jpeg"]
    finally:
        again.close_db()


def test_unknown_kind_refused(box):
    with pytest.raises(ValueError):
        box.put("note", {}, [], T0)
