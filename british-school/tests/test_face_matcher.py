"""T017 — FaceMatcher embeds faces and produces high same-person similarity."""

import cv2
import numpy as np

from conftest import require_fixture


def test_embed_face_shape():
    path = require_fixture("face_reference.jpg")

    from tracking.face_matcher import FaceMatcher
    matcher = FaceMatcher()
    img = cv2.imread(str(path))
    emb = matcher.embed_face(img)

    assert emb is not None, "no face detected in fixture"
    assert emb.shape == (512,)


def test_embed_face_same_person_similarity_above_0p6():
    ref_path = require_fixture("face_reference.jpg")
    same_path = require_fixture("face_same_person.jpg")

    from tracking.face_matcher import FaceMatcher
    matcher = FaceMatcher()
    e1 = matcher.embed_face(cv2.imread(str(ref_path)))
    e2 = matcher.embed_face(cv2.imread(str(same_path)))
    assert e1 is not None and e2 is not None
    assert float(np.dot(e1, e2)) > 0.6
