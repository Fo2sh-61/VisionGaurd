"""T020 — ReIDEngine scores same person above threshold, different person below."""

import cv2

from conftest import require_fixture


def test_same_and_different_person_scoring():
    face_ref = require_fixture("face_reference.jpg")
    body_ref = require_fixture("person_crop.jpg")
    same_crop = require_fixture("same_person_crop.jpg")
    diff_crop = require_fixture("different_person_crop.jpg")

    from tracking.enroll_db import EnrolledPerson
    from tracking.face_matcher import FaceMatcher
    from tracking.body_matcher import BodyMatcher
    from tracking.reid_engine import ReIDEngine

    # Build profile directly from matchers to avoid touching the live db.
    face = FaceMatcher()
    body = BodyMatcher()
    face_emb = face.embed_face(cv2.imread(str(face_ref)))
    body_emb = body.extract_crop(cv2.imread(str(body_ref)))
    assert face_emb is not None and body_emb is not None

    profile = EnrolledPerson(
        profile_id="test-pid",
        name="Test",
        role="Teacher",
        department="Science",
        staff_student_id="ST-000",
        face_embeddings=[face_emb],
        body_embeddings=[body_emb],
    )

    engine = ReIDEngine(body_matcher=body, face_matcher=face)

    same_score, _same_label = engine.score_person(cv2.imread(str(same_crop)), profile)
    diff_score, _diff_label = engine.score_person(cv2.imread(str(diff_crop)), profile)

    assert same_score >= 0.48, f"same-person score too low: {same_score:.3f}"
    assert diff_score < 0.48, f"different-person score too high: {diff_score:.3f}"
