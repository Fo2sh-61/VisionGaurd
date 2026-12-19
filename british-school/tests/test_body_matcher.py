"""T016 — BodyMatcher produces 512-d L2-normalized embeddings."""

import cv2
import numpy as np

from conftest import require_fixture


def test_extract_crop_shape_and_norm():
    path = require_fixture("person_crop.jpg")

    from tracking.body_matcher import BodyMatcher
    matcher = BodyMatcher()
    crop = cv2.imread(str(path))
    emb = matcher.extract_crop(crop)

    assert emb is not None, "extract_crop returned None on valid person crop"
    assert emb.shape == (512,)
    assert abs(float(np.linalg.norm(emb)) - 1.0) < 1e-4
