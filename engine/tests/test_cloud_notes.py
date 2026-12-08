"""Spec 037: a cloud note never carries a person, a track or a face."""

from datetime import datetime, timedelta, timezone

import pytest

from vg.events.cloud_notes import CloudNote, CloudNoteStore

T0 = datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    s = CloudNoteStore(tmp_path / "vg.db")
    yield s
    s.close_db()


def test_no_identity_column_ever(store):
    columns = set(store.columns())
    assert columns == {"id", "camera_id", "at", "source", "alert_id", "text", "reason",
                       "model", "uploaded_at"}
    for word in ("person", "track", "face", "name", "identity"):
        assert not any(word in c for c in columns), word


def test_text_or_reason_exactly_one(store):
    with pytest.raises(ValueError):
        store.add(CloudNote("cam", T0, "sweep", "m"))
    with pytest.raises(ValueError):
        store.add(CloudNote("cam", T0, "sweep", "m", text="x", reason="no_answer"))
    with pytest.raises(ValueError):
        store.add(CloudNote("cam", T0, "sweep", "m", reason="made_up"))
    with pytest.raises(ValueError):
        store.add(CloudNote("cam", T0, "cloud", "m", text="x"))


def test_latest_newest_first_and_upload_marks(store):
    store.add(CloudNote("cam", T0, "sweep", "m", text="quiet room, empty"))
    b = store.add(CloudNote("cam", T0 + timedelta(minutes=10), "alert", "m",
                            reason="camera_offline", alert_id="a1"))
    got = store.latest("cam")
    assert [n.id for n in got][0] == b.id
    assert got[0].reason == "camera_offline" and got[0].text is None
    assert store.for_alert("a1")[0].id == b.id
    assert len(store.not_uploaded()) == 2
    store.mark_uploaded(b.id, T0)
    assert [n.id for n in store.not_uploaded()] != [b.id]
    assert len(store.not_uploaded()) == 1
