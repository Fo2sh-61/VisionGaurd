"""Faces too far away to name still get a box.

Mohamed, 15 Nov 2026: on the attendance camera a face got no box at all until
it was close enough to name, because the 80 px naming floor also decided what
was drawn. A face from 50 px up is now drawn amber as "too far to recognise",
and still never matched, recorded or offered to the gate. The rule with teeth
is the second half: a small face must never buy a name.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

from vg.api import schemas as S
from vg.features.recognition import RecognisedFace, RecognitionWorker
from vg.infer.faces import (
    FAR_FACE_PIXELS,
    MIN_FACE_PIXELS,
    DetectedFace,
    FaceObservation,
    FacePipeline,
)
from vg.ingest.source import Frame

NOW = datetime.now(timezone.utc) - timedelta(hours=1)


def face(px: int, x: int = 10) -> DetectedFace:
    raw = np.zeros(15, dtype=np.float32)
    raw[:4] = (x, 10, px, px)
    return DetectedFace(x=x, y=10, w=px, h=px, confidence=0.9,
                        landmarks=np.zeros((5, 2), dtype=np.float32), raw=raw)


class FakeDetector:
    """Returns the faces it was given, minus the ones under `min_size`, as
    YuNet's wrapper does."""

    def __init__(self, sizes: list[int]) -> None:
        self.sizes = sizes
        self.asked: list[int] = []

    def detect(self, image, min_size=MIN_FACE_PIXELS):
        self.asked.append(min_size)
        found = [face(px, x=i * 200) for i, px in enumerate(self.sizes)]
        return sorted((f for f in found if f.w >= min_size and f.h >= min_size),
                      key=lambda f: f.area, reverse=True)


class FakeEmbedder:
    name = "sface-2021dec"
    dimensions = 128
    threshold = 0.363

    def __init__(self) -> None:
        self.embedded: list[int] = []

    def embed(self, image, f):
        self.embedded.append(f.w)
        return np.ones(128, dtype=np.float32)

    def similarity(self, a, b):
        return 1.0


def pipeline(sizes):
    embedder = FakeEmbedder()
    return FacePipeline(detector=FakeDetector(sizes), embedder=embedder), embedder


IMAGE = np.zeros((480, 640, 3), dtype=np.uint8)


class TestThePipeline:
    def test_the_floor_values_are_his_choice(self):
        assert FAR_FACE_PIXELS == 50
        assert MIN_FACE_PIXELS == 80, "the naming floor is measured; it does not move"

    def test_without_asking_nothing_changes(self):
        # Stations, enrolment and the tools call observe() bare. They must
        # never see a face with no embedding.
        p, embedder = pipeline([60, 120])
        seen = p.observe(IMAGE)
        assert [o.face.w for o in seen] == [120]
        assert all(not o.too_far for o in seen)

    def test_far_faces_come_back_without_an_embedding(self):
        p, embedder = pipeline([60, 120, 40])
        seen = p.observe(IMAGE, far_min_size=FAR_FACE_PIXELS)

        assert [(o.face.w, o.too_far) for o in seen] == [(120, False), (60, True)]
        assert embedder.embedded == [120], "a far face is never embedded"
        assert seen[1].embedding is None


class FakeSightings:
    def __init__(self) -> None:
        self.recorded = []

    def seen_today(self, person_id, when=None):
        return False

    def record(self, sighting, force=False):
        self.recorded.append(sighting)
        return True


class ExplodingGallery:
    """Any match attempt is a failure: a far face must never be compared."""

    def match(self, embedding, model=None, kinds=None):  # pragma: no cover - the test
        raise AssertionError("a face too far to name was offered to the gallery")


class FakePipeline:
    model_name = "sface-2021dec"

    def __init__(self, px: int) -> None:
        self.px = px
        self.kw: dict = {}

    def observe(self, image, **kw):
        self.kw = kw
        return [FaceObservation(face=face(self.px), embedding=None, model=self.model_name)]


class NamingTracker:
    def __init__(self) -> None:
        self.named = []

    def note_face(self, *a, **kw):
        self.named.append(a)


class NoBus:
    def subscribe(self, *a, **kw):  # pragma: no cover
        raise AssertionError("not started in these tests")


def frame(seconds: float, sequence: int) -> Frame:
    return Frame(camera_id="cam-door", image=IMAGE,
                 captured_at=NOW + timedelta(seconds=seconds), sequence=sequence)


class TestTheWorker:
    def build(self):
        sightings, tracker = FakeSightings(), NamingTracker()
        p = FakePipeline(px=60)
        worker = RecognitionWorker(NoBus(), ExplodingGallery(), sightings,
                                   pipeline=p, cameras=["cam-door"], tracking=tracker)
        return worker, p, sightings, tracker

    def test_asks_the_pipeline_for_far_faces(self):
        worker, p, _, _ = self.build()
        worker.analyse(frame(0.0, 0))
        assert p.kw.get("far_min_size") == FAR_FACE_PIXELS

    def test_a_far_face_is_drawn_and_never_named(self):
        worker, _, sightings, tracker = self.build()
        for i, seconds in enumerate([0.0, 0.8, 1.6, 2.4, 3.2]):
            result = worker.analyse(frame(seconds, i))

        [f] = result.faces
        assert f.too_far and not f.identified
        assert f.label == "Unknown"
        assert sightings.recorded == [], "a far face is never attendance"
        assert tracker.named == [], "no amount of repetition buys a far face a name"
        assert worker.names_withheld == 0, "it never reached the gate at all"


class FakeRecogniser:
    def __init__(self, faces) -> None:
        self.faces = faces

    def faces_on(self, camera_id):
        return self.faces


class TestTheWire:
    def test_a_far_face_box_says_so(self, bare_live_store):
        far = RecognisedFace(x=0.1, y=0.1, w=0.1, h=0.1, detection_confidence=0.9,
                             person=None, score=0.0, reason="too far to recognise",
                             too_far=True)
        near = RecognisedFace(x=0.5, y=0.1, w=0.2, h=0.2, detection_confidence=0.9,
                              person=None, score=0.2, reason="below threshold")
        bare_live_store.recogniser = FakeRecogniser([far, near])

        boxes = bare_live_store._face_boxes("cam-door")
        wire = [b.model_dump(by_alias=True, mode="json") for b in boxes]

        assert wire[0]["tooFar"] is True
        assert wire[0]["severity"] == S.Severity.WARN.value, "amber, like any unnamed face"
        assert wire[0]["match"] == S.MatchKind.NONE.value
        assert wire[0]["confidence"] is None
        assert wire[1]["tooFar"] is None, "a face that was compared is not 'too far'"
