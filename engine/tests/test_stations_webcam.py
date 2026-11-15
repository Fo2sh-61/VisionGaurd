"""Live-store side of the webcam fixes: who may be assigned to a station."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vg.areas import AreaError
from vg.api.live import LiveStore
from vg.identity.gallery import Person


def _store(person):
    gallery = SimpleNamespace(person=lambda pid: person)
    return SimpleNamespace(gallery=gallery)


def test_f2_a_person_with_no_photo_cannot_be_assigned():
    me = _store(Person(id="p1", name="Layla", photo_count=0))
    with pytest.raises(AreaError, match="no face photo"):
        LiveStore._check_assignee(me, "p1")


def test_f2_a_person_with_a_photo_can_be_assigned():
    me = _store(Person(id="p1", name="Layla", photo_count=2))
    LiveStore._check_assignee(me, "p1")
