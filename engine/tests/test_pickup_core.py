"""Pickup and people, the core (spec 038 slice 3, S3-T001..T003).

Plain numbers, no camera, no model weights. The worker tests use a fake face
pipeline and a real gallery of unit vectors; every time comes from
`frame.captured_at`, so ten seconds is ten seconds on every machine. No real
face is needed or used anywhere in this file.
"""

from __future__ import annotations

import logging
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vg.areas import AreaError
from vg.clock import FixedClock
from vg.events.pickups import NotCheckable, PickupStore
from vg.features import pickup as P
from vg.features.pickup import (
    AdultSeen, ChildSeen, Looks, PickupWorker, decide_pickup)
from vg.identity.gallery import FaceGallery, Match, Person
from vg.identity.links import LinkError, PersonLinks, as_date
from vg.ingest.source import Frame

T0 = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)      # inside 13:30-16:30
TODAY = date(2026, 12, 15)
MODEL = "sface"


def at(sec):
    return T0 + timedelta(seconds=sec)


def unit(seed, n=128):
    v = np.random.default_rng(seed).normal(size=n).astype(np.float32)
    return v / np.linalg.norm(v)


def blend(seed, score, other=9999):
    """A vector whose cosine with `unit(seed)` is `score` and with nobody else
    enrolled is about zero."""
    a, b = unit(seed), unit(other)
    b = b - a * float(a @ b)
    b /= np.linalg.norm(b)
    return (a * score + b * float(np.sqrt(1 - score ** 2))).astype(np.float32)


# ---------------------------------------------------------------------------
# looks and the sure line
# ---------------------------------------------------------------------------

class TestLooks:
    def make(self, *secs):
        looks = Looks()
        for s in secs:
            looks.add(at(s))
        return looks

    def test_three_looks_over_one_and_a_half_seconds_are_held(self):
        assert self.make(0, 0.8, 1.6).held

    def test_two_looks_are_not_held(self):
        assert not self.make(0, 2.0).held

    def test_three_looks_inside_a_second_are_not_held(self):
        assert not self.make(0, 0.4, 0.8).held

    def test_a_burst_of_frames_is_one_look(self):
        # five frames inside 0.3 s are one look at one moment
        looks = self.make(0, 0.05, 0.1, 0.15, 0.2, 2.0)
        assert looks.count == 2 and not looks.held

    def test_a_steady_stream_still_counts_separate_looks(self):
        looks = self.make(*[i * 0.2 for i in range(10)])
        assert looks.held


class TestSureLine:
    def test_sure_needs_score_and_margin(self):
        assert P.is_sure(0.70, 0.10)
        assert not P.is_sure(0.59, 0.0)          # score short
        assert not P.is_sure(0.70, 0.65)         # runner-up right behind
        assert P.is_sure(0.60, 0.50)             # on the lines is sure

    def test_one_enrolled_person_has_no_runner_up_and_the_score_decides(self):
        assert P.is_sure(0.61, 0.0)


class TestFaceClass:
    def test_each_kind_of_answer(self):
        def m(person=None, reason=""):
            return Match(person, 0.5, 0.1, reason)
        assert P.face_class(m(Person("c", "C", "Child"))) == "child"
        assert P.face_class(m(Person("a", "A", "Adult"))) == "adult"
        assert P.face_class(m(Person("s", "S", "Staff"))) == "staff"
        assert P.face_class(m(Person("v", "V", "Visitor"))) == "other"
        assert P.face_class(m(None, "below threshold (0.100 < 0.363)")) == "unknown"
        assert P.face_class(m(None, "too close to call (0.5 vs 0.49)")) == "ambiguous"
        assert P.face_class(m(None, "gallery is empty")) == "ambiguous"


# ---------------------------------------------------------------------------
# the pair and the result
# ---------------------------------------------------------------------------

def child(first=0.0, sure=True, cid="adam"):
    return ChildSeen(cid, at(first), at(first + 3), sure, 0.8)


def adult(aid="mum", first=0.0, last=3.0, sure=True):
    return AdultSeen(aid, at(first), at(last), sure, 0.8 if aid else None)


class TestPair:
    def test_an_adult_at_the_door_within_ten_seconds_is_a_candidate(self):
        c = child(0)
        assert P.adults_within(c, [adult(first=9, last=12)]) == \
            [adult(first=9, last=12)]
        assert P.adults_within(c, [adult(first=11, last=14)]) == []

    def test_an_adult_who_arrived_a_little_before_counts(self):
        assert P.adults_within(child(20), [adult(first=5, last=12)]) != []

    def test_an_adult_who_left_long_before_does_not(self):
        assert P.adults_within(child(30), [adult(first=0, last=5)]) == []

    def test_an_adult_standing_there_all_along_counts(self):
        assert P.adults_within(child(60), [adult(first=0, last=100)]) != []


class TestResult:
    links = {"mum": None}

    def test_one_adult_in_date_is_authorised(self):
        v = decide_pickup(child(), [adult()], self.links, TODAY)
        assert (v.result, v.reason, v.sure, v.adult_id) == \
            ("authorised", None, True, "mum")

    def test_an_adult_not_linked_is_not_authorised(self):
        v = decide_pickup(child(), [adult("stranger")], self.links, TODAY)
        assert (v.result, v.reason) == ("notAuthorised", "notLinked")

    def test_permission_ended_names_the_date(self):
        v = decide_pickup(child(), [adult("driver")],
                          {"driver": date(2026, 6, 30)}, TODAY)
        assert (v.result, v.reason, v.reason_date) == \
            ("notAuthorised", "permissionEnded", date(2026, 6, 30))

    def test_the_last_valid_day_itself_still_works(self):
        links = {"driver": TODAY}
        assert decide_pickup(child(), [adult("driver")], links, TODAY
                             ).result == "authorised"
        assert decide_pickup(child(), [adult("driver")], links,
                             TODAY + timedelta(days=1)).reason == "permissionEnded"

    def test_no_end_date_never_ends(self):
        assert decide_pickup(child(), [adult()], {"mum": None},
                             date(2099, 1, 1)).result == "authorised"

    def test_two_adults_is_not_sure_and_names_neither(self):
        v = decide_pickup(child(), [adult("mum"), adult("dad")],
                          {"mum": None, "dad": None}, TODAY)
        assert (v.result, v.reason, v.adult_id) == ("notSure", "twoAdults", None)

    def test_a_child_with_no_adult_is_not_sure(self):
        v = decide_pickup(child(), [], self.links, TODAY)
        assert (v.result, v.reason, v.adult_id) == ("notSure", "noAdult", None)

    def test_an_unknown_face_is_not_sure_and_its_picture_is_kept(self):
        v = decide_pickup(child(), [adult(None, sure=False)], self.links, TODAY)
        assert (v.result, v.reason, v.keep_picture) == \
            ("notSure", "unknownFace", True)

    def test_a_weak_face_in_date_is_not_sure_never_authorised(self):
        weak_adult = decide_pickup(child(), [adult(sure=False)], self.links, TODAY)
        weak_child = decide_pickup(child(sure=False), [adult()], self.links, TODAY)
        for v in (weak_adult, weak_child):
            assert (v.result, v.reason, v.sure) == ("notSure", "lowScore", False)

    def test_a_weak_face_never_raises_not_authorised(self):
        # rule 5: an alarm is never claimed on a face below the sure line
        cases = [
            (child(), [adult("stranger", sure=False)], self.links),
            (child(sure=False), [adult("stranger")], self.links),
            (child(), [adult("driver", sure=False)], {"driver": date(2026, 6, 30)}),
        ]
        for c, a, links in cases:
            v = decide_pickup(c, a, links, TODAY)
            assert (v.result, v.reason, v.sure) == ("notSure", "lowScore", False)
            assert v.adult_id == a[0].adult_id

    def test_siblings_each_get_a_decision_with_the_same_adult(self):
        both = {"mum": None}
        a = decide_pickup(child(0, cid="adam"), [adult()], both, TODAY)
        b = decide_pickup(child(2, cid="jana"), [adult()], both, TODAY)
        assert a.result == b.result == "authorised"

    def test_an_authorised_row_only_when_all_gates_hold(self):
        # property: authorised implies sure
        for csure in (True, False):
            for asure in (True, False):
                v = decide_pickup(child(sure=csure), [adult(sure=asure)],
                                  self.links, TODAY)
                assert (v.result == "authorised") == (csure and asure)
                assert v.sure == (v.result == "authorised") or v.result != "authorised"


class TestWindow:
    def test_inside_and_outside(self):
        local = lambda h, m: datetime(2026, 12, 15, h, m)
        assert P.in_window(local(13, 30), "13:30", "16:30")
        assert P.in_window(local(16, 30), "13:30", "16:30")
        assert not P.in_window(local(16, 31), "13:30", "16:30")
        assert not P.in_window(local(13, 29), "13:30", "16:30")

    def test_a_window_through_midnight(self):
        local = lambda h, m: datetime(2026, 12, 15, h, m)
        assert P.in_window(local(23, 0), "22:00", "02:00")
        assert P.in_window(local(1, 0), "22:00", "02:00")
        assert not P.in_window(local(12, 0), "22:00", "02:00")

    def test_a_bad_time_is_refused_in_words(self):
        with pytest.raises(AreaError):
            P.in_window(datetime(2026, 12, 15, 9, 0), "9am", "16:30")


class TestFaceCrop:
    def test_only_the_face_with_a_margin_and_inside_the_frame(self):
        image = np.zeros((480, 640, 3), np.uint8)
        crop = P.face_crop(image, 300, 200, 100, 100)
        assert crop.shape[:2] == (150, 150)             # 100 + 25% each side
        assert P.face_crop(image, 0, 0, 100, 100).shape[:2] == (125, 125)
        assert P.face_crop(image, 600, 440, 100, 100).shape[0] <= 480
        assert crop.shape[0] < 480 and crop.shape[1] < 640

    def test_encodes_a_jpeg(self):
        jpeg = P.encode_jpeg(np.full((50, 50, 3), 90, np.uint8))
        assert jpeg is not None and jpeg[:2] == b"\xff\xd8"
        assert P.encode_jpeg(np.zeros((0, 0, 3), np.uint8)) is None


# ---------------------------------------------------------------------------
# the gallery: kinds
# ---------------------------------------------------------------------------

@pytest.fixture
def parts():
    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name) / "vg.db"
    gallery = FaceGallery(path, MODEL, threshold=0.363)
    links = PersonLinks(path)
    try:
        yield SimpleNamespace(tmp=Path(tmp.name), path=path, gallery=gallery,
                              links=links)
    finally:
        # close the connections before the tempdir, or Windows fails
        links.close()
        gallery.close()
        tmp.cleanup()


def enrol(parts, pid, name, kind, seed):
    parts.gallery.add_person(pid, name, kind)
    parts.gallery.add_embedding(pid, unit(seed), MODEL)


class TestGalleryKinds:
    def test_the_default_asks_about_everybody(self, parts):
        enrol(parts, "t", "Teacher", "Staff", 1)
        enrol(parts, "c", "Child", "Child", 2)
        assert parts.gallery.match(unit(1), MODEL).person.id == "t"
        assert parts.gallery.match(unit(2), MODEL).person.id == "c"

    def test_match_only_looks_inside_the_kinds_given(self, parts):
        enrol(parts, "t", "Teacher", "Staff", 1)
        enrol(parts, "c", "Child", "Child", 2)
        assert parts.gallery.match(unit(2), MODEL, kinds={"Staff"}).person is None
        assert parts.gallery.match(unit(2), MODEL, kinds={"Child"}).person.id == "c"
        assert parts.gallery.match(unit(2), MODEL, kinds=["Child", "Adult"]
                                   ).person.id == "c"

    def test_the_staff_recogniser_never_names_a_child(self, parts):
        enrol(parts, "c", "Child", "Child", 2)
        enrol(parts, "t", "Teacher", "Staff", 1)
        m = parts.gallery.match(unit(2), MODEL, kinds={"Staff"})
        assert m.person is None and m.reason.startswith("below threshold")

    def test_nobody_of_those_kinds_is_a_refusal_in_words(self, parts):
        enrol(parts, "t", "Teacher", "Staff", 1)
        m = parts.gallery.match(unit(1), MODEL, kinds={"Child"})
        assert m.person is None and "kinds" in m.reason

    def test_the_margin_is_taken_inside_the_kinds(self, parts):
        # a child who looks like a teacher must not narrow a teacher's margin
        enrol(parts, "t", "Teacher", "Staff", 1)
        parts.gallery.add_person("c", "Child", "Child")
        parts.gallery.add_embedding("c", blend(1, 0.97), MODEL)
        assert parts.gallery.match(unit(1), MODEL).person is None     # too close
        assert parts.gallery.match(unit(1), MODEL, kinds={"Staff"}
                                   ).person.id == "t"


# ---------------------------------------------------------------------------
# people: types, profile, links, erasure
# ---------------------------------------------------------------------------

class TestPeopleLinks:
    def family(self, parts):
        enrol(parts, "adam", "Adam", "Child", 1)
        enrol(parts, "jana", "Jana", "Child", 2)
        enrol(parts, "mum", "Mum", "Adult", 3)
        parts.links.set_extra("adam", family="Salem", room_id="babies")
        parts.links.set_extra("mum", relation="mother", phones=["0100"])
        parts.links.link("mum", "adam")
        parts.links.link("mum", "jana", "2026-06-30")

    def test_the_wire_enum_knows_the_new_types(self):
        from vg.api import schemas as S
        assert S.PersonType("Child") is S.PersonType.CHILD
        assert S.PersonType("Adult") is S.PersonType.ADULT
        assert S.PersonType("Student") and S.PersonType("Visitor")

    def test_a_family_links_children_and_adults(self, parts):
        self.family(parts)
        assert [k.child_id for k in parts.links.children_of("mum")] == \
            ["adam", "jana"]
        assert [k.adult_id for k in parts.links.adults_of("adam")] == ["mum"]
        assert parts.links.links_for_child("jana") == {"mum": date(2026, 6, 30)}
        assert parts.links.links_for_child("adam") == {"mum": None}
        extra = parts.links.extra("mum")
        assert (extra.relation, extra.phones) == ("mother", ("0100",))
        assert parts.links.extra("adam").family == "Salem"
        assert parts.links.extra("nobody").family is None

    def test_removing_a_child_erases_vectors_profile_and_links(self, parts):
        self.family(parts)
        assert parts.gallery.remove_person("adam")
        assert parts.links.extra("adam").family is None
        assert parts.links.adults_of("adam") == []
        assert [k.child_id for k in parts.links.children_of("mum")] == ["jana"]
        assert parts.gallery.match(unit(1), MODEL).person is None
        assert parts.gallery.embedding_count == 2

    def test_removing_an_adult_leaves_the_child_with_no_adults(self, parts):
        self.family(parts)
        parts.gallery.remove_person("mum")
        assert parts.links.adults_of("adam") == []
        assert parts.links.extra("mum").relation is None
        assert parts.gallery.person("adam") is not None

    def test_only_an_adult_can_be_linked_to_only_a_child(self, parts):
        enrol(parts, "adam", "Adam", "Child", 1)
        enrol(parts, "mum", "Mum", "Adult", 3)
        enrol(parts, "t", "Teacher", "Staff", 4)
        for adult_id, child_id in [("adam", "mum"), ("t", "adam"),
                                   ("mum", "t"), ("ghost", "adam")]:
            with pytest.raises(LinkError):
                parts.links.link(adult_id, child_id)

    def test_valid_until_is_a_date_not_an_instant(self, parts):
        enrol(parts, "adam", "Adam", "Child", 1)
        enrol(parts, "mum", "Mum", "Adult", 3)
        with pytest.raises(LinkError):
            parts.links.link("mum", "adam", datetime(2026, 6, 30, 12, 0))
        with pytest.raises(LinkError):
            parts.links.link("mum", "adam", "30/06/2026")
        assert parts.links.link("mum", "adam", "2026-06-30").valid_until == \
            date(2026, 6, 30)
        assert as_date("") is None and as_date(None) is None

    def test_saving_a_link_again_changes_its_end_date(self, parts):
        self.family(parts)
        parts.links.link("mum", "adam", "2027-01-01")
        assert parts.links.link_of("mum", "adam").valid_until == date(2027, 1, 1)
        assert len(parts.links.children_of("mum")) == 2
        assert parts.links.unlink("mum", "adam")
        assert not parts.links.unlink("mum", "adam")

    def test_ending_soon_is_from_today_to_the_horizon_only(self, parts):
        enrol(parts, "adam", "Adam", "Child", 1)
        for i, (pid, day) in enumerate([("a1", "2026-12-14"), ("a2", "2026-12-15"),
                                        ("a3", "2027-01-14"), ("a4", "2027-01-15")]):
            enrol(parts, pid, pid, "Adult", 10 + i)
            parts.links.link(pid, "adam", day)
        enrol(parts, "a5", "a5", "Adult", 30)
        parts.links.link("a5", "adam")                 # no end date: never
        ending = parts.links.ending(TODAY, 30)
        assert [k.adult_id for k in ending] == ["a2", "a3"]    # already ended: no

    def test_a_link_unreadable_in_the_database_reads_as_ended(self, parts):
        enrol(parts, "adam", "Adam", "Child", 1)
        enrol(parts, "mum", "Mum", "Adult", 3)
        parts.links.link("mum", "adam")
        parts.links._conn.execute("UPDATE person_link SET valid_until='junk'")
        parts.links._conn.commit()
        assert parts.links.link_of("mum", "adam").ended_on(TODAY)

    def test_profile_changes_touch_only_the_fields_given(self, parts):
        enrol(parts, "mum", "Mum", "Adult", 3)
        parts.links.set_extra("mum", relation="mother", family="Salem")
        parts.links.set_extra("mum", phones=[" 0100 ", "", "0111"])
        e = parts.links.extra("mum")
        assert (e.relation, e.family, e.phones) == ("mother", "Salem",
                                                    ("0100", "0111"))
        parts.links.set_extra("mum", family=None)
        assert parts.links.extra("mum").family is None
        assert parts.links.extra("mum").relation == "mother"

    def test_a_bad_profile_is_refused_in_words(self, parts):
        enrol(parts, "mum", "Mum", "Adult", 3)
        for bad in ({"relation": "cousin"}, {"nope": 1}, {"family": "x" * 200},
                    {"phones": ["1"] * 9}):
            with pytest.raises(LinkError) as err:
                parts.links.set_extra("mum", **bad)
            assert str(err.value).endswith(".")
        with pytest.raises(LinkError):
            parts.links.set_extra("ghost", family="x")


# ---------------------------------------------------------------------------
# the store
# ---------------------------------------------------------------------------

def decision(**over):
    base = dict(kind="pickup", camera_id="door-1", at=at(0), local_date="2026-12-15",
                child_id="adam", child_name="Adam", adult_id="mum",
                adult_name="Mum", relation="mother", family="Salem",
                result="authorised", reason=None, reason_date=None, sure=True,
                child_score=0.8, adult_score=0.8, picture=None)
    base.update(over)
    return SimpleNamespace(**base)


@pytest.fixture
def store():
    tmp = tempfile.TemporaryDirectory()
    s = PickupStore(Path(tmp.name) / "vg.db", Path(tmp.name) / "clips" / "pickup")
    try:
        yield s
    finally:
        s.close()
        tmp.cleanup()


JPEG = b"\xff\xd8fake-jpeg"


class TestPickupStore:
    def test_a_row_round_trips_with_its_snapshots(self, store):
        row = store.record(decision(result="notAuthorised", reason="permissionEnded",
                                    reason_date=date(2026, 6, 30)))
        got = store.get(row.id)
        assert (got.child_name, got.adult_name, got.relation, got.family) == \
            ("Adam", "Mum", "mother", "Salem")
        assert (got.reason, got.reason_date, got.at) == \
            ("permissionEnded", date(2026, 6, 30), at(0))
        assert got.sure is True and got.local_date == "2026-12-15"

    def test_newest_first_and_filters(self, store):
        store.record(decision(at=at(0), child_id="a", child_name="Adam"))
        store.record(decision(at=at(5), child_id="b", child_name="Jana",
                              kind="arrival", adult_name="Dad"))
        store.record(decision(at=at(9), child_id="c", child_name="Omar",
                              local_date="2026-12-14"))
        assert [r.child_name for r in store.list()] == ["Omar", "Jana", "Adam"]
        assert [r.child_name for r in store.list("2026-12-15")] == ["Jana", "Adam"]
        assert [r.child_name for r in store.list(kind="arrival")] == ["Jana"]
        assert [r.child_name for r in store.list(q="dad")] == ["Jana"]
        assert [r.child_name for r in store.list(q="ADA")] == ["Adam"]

    def test_the_same_visit_written_twice_is_one_row(self, store):
        first = store.record(decision())
        second = store.record(decision())
        assert second.id == first.id and len(store.list()) == 1

    def test_the_alert_hook_hears_only_rows_that_need_a_person(self, store):
        heard = []
        store.on_alert = heard.append
        store.record(decision(at=at(0)))
        store.record(decision(at=at(1), result="notSure", reason="noAdult",
                              adult_id=None, adult_name=None, sure=False))
        store.record(decision(at=at(2), result="notAuthorised", reason="notLinked"))
        assert [r.result for r in heard] == ["notSure", "notAuthorised"]

    def test_a_failing_alert_hook_never_loses_the_row(self, store):
        def boom(row):
            raise RuntimeError("x")
        store.on_alert = boom
        row = store.record(decision(result="notSure", reason="noAdult"))
        assert store.get(row.id) is not None

    def test_a_check_is_recorded_once_and_only_where_it_applies(self, store):
        ok = store.record(decision(at=at(0)))
        unsure = store.record(decision(at=at(1), result="notSure",
                                       reason="noAdult"))
        with pytest.raises(NotCheckable) as err:
            store.check(ok.id, "Sara")
        assert err.value.why == "wrongResult"
        done = store.check(unsure.id, "Sara", at(60))
        assert (done.checked_by, done.checked_at, done.result) == \
            ("Sara", at(60), "notSure")         # the original result stays
        with pytest.raises(NotCheckable) as err:
            store.check(unsure.id, "Omar")
        assert err.value.why == "already"
        with pytest.raises(NotCheckable) as err:
            store.check("nope", "Sara")
        assert err.value.why == "missing"
        assert store.get(unsure.id).checked_by == "Sara"

    def test_waiting_and_the_summary(self, store):
        store.record(decision(at=at(0)))
        store.record(decision(at=at(1), child_id="b", result="notSure",
                              reason="noAdult", kind="arrival"))
        r = store.record(decision(at=at(2), child_id="c", result="notAuthorised",
                                  reason="notLinked"))
        assert len(store.waiting()) == 2
        store.check(r.id, "Sara")
        s = store.summary("2026-12-15")
        assert (s.pickups, s.arrivals, s.authorised, s.not_authorised,
                s.not_sure, s.waiting_check, s.children_collected) == \
            (2, 1, 1, 1, 1, 1, 1)
        assert store.summary("2026-01-01").pickups == 0

    def test_the_door_table(self, store):
        assert store.door_kind("cam") is None
        store.set_door("cam", "pickup", "Mohamed")
        store.set_door("cam2", "arrival", "Mohamed")
        store.set_door("cam", "arrival", "Mohamed")
        assert store.doors() == {"cam": "arrival", "cam2": "arrival"}
        with pytest.raises(ValueError):
            store.set_door("cam", "garden", "Mohamed")
        store.set_door("cam3", "exit", "Mohamed")      # slice 4: a door kind, never a row kind
        assert store.door_kind("cam3") == "exit"
        assert store.remove_door("cam") and store.door_kind("cam") is None

    def test_a_picture_is_a_file_under_the_folder_with_an_ascii_name(self, store):
        row = store.record(decision(picture=JPEG, camera_id="باب-1"))
        path = Path(row.picture)
        assert path.read_bytes() == JPEG
        assert path.parent == store.pictures_dir
        assert path.name.isascii() and path.suffix == ".jpg"
        assert "Adam" not in path.name and "adam" not in path.name
        assert row.has_picture and store.picture_path(row.id) == path

    def test_a_picture_outside_the_folder_is_never_served(self, store):
        row = store.record(decision(picture=JPEG))
        store._conn.execute("UPDATE pickup_event SET picture = ?",
                            (str(store.path),))
        store._conn.commit()
        assert store.picture_path(row.id) is None

    def test_expiry_deletes_the_file_and_keeps_the_row(self, store):
        old = store.record(decision(at=at(0), picture=JPEG))
        new = store.record(decision(at=at(86400 * 40), child_id="b",
                                    picture=JPEG))
        old_path, new_path = Path(old.picture), Path(new.picture)
        cleared = store.expire(at(86400 * 30))
        assert cleared == 1
        assert not old_path.exists() and new_path.exists()
        gone = store.get(old.id)
        assert gone is not None and gone.picture is None and not gone.has_picture
        assert gone.child_name == "Adam"
        assert store.picture_path(old.id) is None
        assert store.expire(at(86400 * 30)) == 0
        assert len(store.list()) == 2

    def test_expiry_survives_a_file_already_gone(self, store):
        row = store.record(decision(picture=JPEG))
        Path(row.picture).unlink()
        assert store.expire(at(86400)) == 1

    def test_a_disk_that_will_not_write_costs_the_picture_never_the_row(self, store):
        store.pictures_dir.parent.mkdir(parents=True, exist_ok=True)
        store.pictures_dir.write_bytes(b"i am a file, not a folder")
        row = store.record(decision(picture=JPEG))
        assert row is not None and row.picture is None and not row.has_picture
        assert store.get(row.id).child_name == "Adam"

    def test_a_repeat_does_not_leave_a_second_picture(self, store):
        first = store.record(decision(picture=JPEG))
        store.record(decision(picture=JPEG))
        assert len(list(store.pictures_dir.iterdir())) == 1
        assert Path(first.picture).exists()


# ---------------------------------------------------------------------------
# the worker
# ---------------------------------------------------------------------------

class NoBus:
    def subscribe(self, *a, **kw):  # pragma: no cover
        raise AssertionError("never started")


class FakePipeline:
    """`faces` is a list of (vector, x, y, size) the test says are visible."""

    def __init__(self):
        self.faces = []
        self.observed = 0

    def observe(self, image, **kw):
        self.observed += 1
        return [SimpleNamespace(
            face=SimpleNamespace(x=x, y=y, w=size, h=size),
            embedding=vec, model=MODEL) for vec, x, y, size in self.faces]


class Door:
    """A worker on one door camera with a real gallery of unit vectors."""

    def __init__(self, parts, kind="pickup", windows=None, clock=None):
        self.parts = parts
        self.pipe = FakePipeline()
        self.decisions = []
        self.kind = kind
        self.windows = windows or {"arrival": ("07:30", "09:00"),
                                   "pickup": ("13:30", "16:30")}
        self.w = PickupWorker(
            NoBus(), ["door-1"], pipeline=self.pipe, gallery=parts.gallery,
            links=parts.links, clock=clock or FixedClock(0),
            door_of=lambda cid: self.kind,
            window_of=lambda kind: self.windows.get(kind),
            on_pickup=self.decisions.append)
        self.now = 0.0
        self.i = 0

    def frame(self, sec, stale=False):
        return Frame(camera_id="door-1", image=np.zeros((480, 640, 3), np.uint8),
                     captured_at=at(sec), sequence=self.i, is_stale=stale)

    def run(self, seconds, faces, step=0.5):
        end = self.now + seconds
        while self.now < end:
            self.pipe.faces = faces
            self.result = self.w.analyse(self.frame(self.now))
            self.i += 1
            self.now += step
        return self.result


def face(vec, x=100, size=100):
    return (vec, x, 100, size)


@pytest.fixture
def door(parts):
    enrol(parts, "adam", "Adam", "Child", 1)
    enrol(parts, "jana", "Jana", "Child", 2)
    enrol(parts, "mum", "Mum", "Adult", 3)
    enrol(parts, "driver", "Driver", "Adult", 4)
    enrol(parts, "teacher", "Teacher", "Staff", 5)
    parts.links.set_extra("mum", relation="mother", family="Salem")
    parts.links.link("mum", "adam")
    parts.links.link("mum", "jana")
    parts.links.link("driver", "adam", "2026-06-30")
    return Door(parts)


class TestWorker:
    def test_a_linked_adult_with_a_child_is_authorised_after_ten_seconds(self, door):
        door.run(9, [face(unit(1), 100), face(unit(3), 300)])
        assert door.decisions == []                    # not decided before ten
        door.run(2, [face(unit(1), 100), face(unit(3), 300)])
        (d,) = door.decisions
        assert (d.result, d.reason, d.sure) == ("authorised", None, True)
        assert (d.child_name, d.adult_name, d.relation, d.family, d.kind) == \
            ("Adam", "Mum", "mother", "Salem", "pickup")
        assert (d.at, d.local_date, d.camera_id) == (at(0), "2026-12-15", "door-1")

    def test_a_child_standing_there_is_one_row_not_many(self, door):
        door.run(40, [face(unit(1), 100), face(unit(3), 300)])
        assert len(door.decisions) == 1

    def test_the_child_comes_back_much_later_and_is_a_new_row(self, door):
        door.run(12, [face(unit(1)), face(unit(3), 300)])
        door.run(40, [])
        door.run(12, [face(unit(1)), face(unit(3), 300)])
        assert len(door.decisions) == 2

    def test_a_permission_that_ended_is_not_authorised_with_its_date(self, door):
        door.run(12, [face(unit(1)), face(unit(4), 300)])
        (d,) = door.decisions
        assert (d.result, d.reason, d.reason_date, d.adult_name) == \
            ("notAuthorised", "permissionEnded", date(2026, 6, 30), "Driver")

    def test_an_enrolled_adult_who_is_not_linked_is_not_authorised(self, door):
        door.run(12, [face(unit(2)), face(unit(4), 300)])        # Jana with the driver
        (d,) = door.decisions
        assert (d.result, d.reason) == ("notAuthorised", "notLinked")

    def test_a_child_with_nobody_is_not_sure_no_adult(self, door):
        door.run(12, [face(unit(1))])
        (d,) = door.decisions
        assert (d.result, d.reason, d.adult_id) == ("notSure", "noAdult", None)

    def test_two_adults_for_one_child_is_not_sure(self, door):
        door.run(12, [face(unit(1)), face(unit(3), 300), face(unit(4), 450)])
        (d,) = door.decisions
        assert (d.result, d.reason, d.adult_name) == \
            ("notSure", "twoAdults", None)

    def test_siblings_with_one_adult_get_a_row_each(self, door):
        door.run(12, [face(unit(1), 50), face(unit(2), 200), face(unit(3), 400)])
        assert sorted(d.child_name for d in door.decisions) == ["Adam", "Jana"]
        assert {d.result for d in door.decisions} == {"authorised"}

    def test_an_adult_arriving_after_the_ten_second_pair_window_is_too_late(self, door):
        door.run(12, [face(unit(1))])
        door.run(12, [face(unit(3), 300)])
        (d,) = door.decisions
        assert d.reason == "noAdult"

    def test_staff_at_the_door_are_not_an_adult(self, door):
        door.run(12, [face(unit(1)), face(unit(5), 300)])
        (d,) = door.decisions
        assert d.reason == "noAdult"

    def test_staff_beside_a_linked_adult_do_not_make_two_adults(self, door):
        door.run(12, [face(unit(1)), face(unit(3), 300), face(unit(5), 450)])
        (d,) = door.decisions
        assert d.result == "authorised"

    def test_an_adult_alone_makes_no_row(self, door):
        door.run(15, [face(unit(3))])
        assert door.decisions == []

    def test_a_weak_match_is_not_sure_never_authorised(self, door):
        weak = blend(1, 0.45)             # matches Adam, below the sure line
        door.run(12, [face(weak), face(unit(3), 300)])
        (d,) = door.decisions
        assert (d.result, d.reason, d.sure) == ("notSure", "lowScore", False)

    def test_an_unknown_face_with_a_child_is_not_sure_and_its_face_is_kept(self, door):
        door.run(12, [face(unit(1)), face(unit(77), 300)])
        (d,) = door.decisions
        assert (d.result, d.reason, d.adult_id) == ("notSure", "unknownFace", None)
        assert d.picture is not None and d.picture[:2] == b"\xff\xd8"

    def test_the_kept_picture_is_the_face_not_the_frame(self, door):
        door.run(12, [face(unit(1)), face(unit(77), 300)])
        (d,) = door.decisions
        import cv2
        shape = cv2.imdecode(np.frombuffer(d.picture, np.uint8),
                             cv2.IMREAD_COLOR).shape
        assert shape[0] < 480 and shape[1] < 640        # 100 px face + margin
        assert shape[0] <= 160

    def test_other_not_sure_rows_keep_no_picture(self, door):
        door.run(12, [face(unit(1)), face(unit(3), 300), face(unit(4), 450)])
        door.run(40, [])
        door.run(12, [face(unit(1))])
        assert all(d.picture is None for d in door.decisions)

    def test_one_bad_frame_is_not_an_unknown_face(self, door):
        door.run(0.5, [face(unit(1)), face(unit(77), 300)])      # one look only
        door.run(11, [face(unit(1))])
        (d,) = door.decisions
        assert d.reason == "noAdult"                     # the stranger never held

    def test_an_unknown_face_that_moves_a_little_is_still_one_face(self, door):
        for k in range(24):
            door.run(0.5, [face(unit(1)), face(unit(77), 300 + k * 3)])
        (d,) = door.decisions
        assert d.reason == "unknownFace"

    def test_an_unknown_face_held_against_the_adult_is_not_a_second_adult(self, door):
        # Mum's face fails to match for a moment: a stranger-looking face at
        # her spot. It is her, not a second adult.
        door.run(6, [face(unit(1)), face(unit(3), 300)])
        door.run(6, [face(unit(1)), face(unit(3), 300), face(unit(77), 340)])
        (d,) = door.decisions
        assert (d.result, d.adult_name) == ("authorised", "Mum")

    def test_an_unknown_face_far_from_the_adult_still_counts_as_one(self, door):
        door.run(12, [face(unit(1)), face(unit(3), 300), face(unit(77), 550)])
        (d,) = door.decisions
        assert d.reason == "twoAdults"

    def test_faces_too_far_are_never_matched(self, door):
        door.run(15, [face(unit(1), size=79), face(unit(3), 300, size=79)])
        assert door.decisions == [] and door.result.faces == 0

    def test_a_door_with_no_kind_recognises_nobody(self, door):
        door.kind = None
        door.run(15, [face(unit(1)), face(unit(3), 300)])
        assert door.decisions == [] and door.pipe.observed == 0
        assert (door.result.watching, door.result.why) == (False, "doorNotSet")

    def test_outside_the_window_nothing_is_looked_at(self, door):
        door.windows["pickup"] = ("08:00", "09:00")        # the frames are 15:00
        door.run(15, [face(unit(1)), face(unit(3), 300)])
        assert door.pipe.observed == 0 and door.decisions == []
        assert (door.result.watching, door.result.why) == (False, "outsideWindow")

    def test_arrival_and_pickup_use_their_own_windows(self, door):
        door.kind = "arrival"                              # 07:30-09:00; it is 15:00
        door.run(5, [face(unit(1))])
        assert door.pipe.observed == 0
        door.windows["arrival"] = ("14:00", "16:00")
        door.run(12, [face(unit(1)), face(unit(3), 300)])
        assert door.decisions and door.decisions[0].kind == "arrival"

    def test_no_window_set_is_not_watched(self, door):
        door.windows.clear()
        door.run(5, [face(unit(1))])
        assert door.pipe.observed == 0 and door.result.why == "noWindow"

    def test_the_window_is_the_sites_hour_not_the_servers(self, parts):
        # 15:00 UTC is 17:00 in a +2 site: outside a 13:30-16:30 window
        d = Door(parts, clock=FixedClock(120))
        enrol(parts, "adam", "Adam", "Child", 1)
        d.run(5, [face(unit(1))])
        assert d.pipe.observed == 0

    def test_a_stale_camera_is_not_watched(self, door):
        r = door.w.analyse(door.frame(0, stale=True))
        assert (r.watching, r.why) == (False, "cameraOffline")
        assert door.pipe.observed == 0

    def test_leaving_the_window_decides_what_was_seen(self, door):
        door.run(4, [face(unit(1)), face(unit(3), 300)])
        assert door.decisions == []
        door.windows["pickup"] = ("08:00", "09:00")        # the window closes
        door.run(1, [face(unit(1)), face(unit(3), 300)])
        (d,) = door.decisions
        assert d.result == "authorised"

    def test_stopping_the_worker_decides_what_was_seen(self, door):
        door.run(4, [face(unit(1)), face(unit(3), 300)])
        door.w._closing("door-1")
        assert len(door.decisions) == 1

    def test_a_child_removed_mid_visit_makes_no_row(self, door, parts):
        door.run(4, [face(unit(1)), face(unit(3), 300)])
        parts.gallery.remove_person("adam")
        door.run(10, [face(unit(3), 300)])
        assert door.decisions == []

    def test_a_removed_adult_is_not_counted(self, door, parts):
        door.run(4, [face(unit(1)), face(unit(3), 300)])
        parts.gallery.remove_person("mum")
        door.run(10, [face(unit(1))])
        (d,) = door.decisions
        assert d.reason == "noAdult"

    def test_the_overlay_has_geometry_and_a_state_never_a_name(self, door):
        r = door.run(3, [face(unit(1)), face(unit(3), 300), face(unit(77), 450),
                         face(blend(2, 0.45), 20)])
        assert {b.state for b in r.boxes} == {"sure", "unknown", "notSure"}
        fields = set(P.DoorBox.__dataclass_fields__)
        assert fields == {"x", "y", "w", "h", "state"}
        assert all(0 <= b.x <= 1 and 0 < b.w <= 1 for b in r.boxes)

    def test_no_tracker_id_and_nothing_about_a_child_is_logged(self, door, caplog):
        caplog.set_level(logging.DEBUG)
        door.run(12, [face(unit(1)), face(unit(3), 300), face(unit(77), 450)])
        text = " ".join(r.getMessage() for r in caplog.records).lower()
        for word in ("adam", "jana", "mum", "salem"):
            assert word not in text
        assert not hasattr(P, "tracker_id")
        assert "track" not in " ".join(
            f for f in P.PickupDecision.__dataclass_fields__)

    def test_a_failing_callback_does_not_stop_the_door(self, door):
        def boom(d):
            raise RuntimeError("x")
        door.w.on_pickup = boom
        door.run(12, [face(unit(1)), face(unit(3), 300)])
        assert door.result.watching

    def test_a_pickup_needs_no_other_feature(self, door):
        # the worker takes a pipeline, a gallery and the links, nothing else
        import inspect
        params = set(inspect.signature(PickupWorker.__init__).parameters)
        assert not {"detector", "tracker", "recogniser", "attendance"} & params

    def test_the_worker_writes_straight_into_the_store(self, door, parts):
        store = PickupStore(parts.path, parts.tmp / "clips" / "pickup")
        try:
            door.w.on_pickup = store.record
            door.run(12, [face(unit(1)), face(unit(77), 300)])
            (row,) = store.list("2026-12-15")
            assert (row.child_name, row.result, row.reason) == \
                ("Adam", "notSure", "unknownFace")
            assert row.has_picture
        finally:
            store.close()
