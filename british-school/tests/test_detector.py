"""T019 — PersonDetector finds a person in a populated frame and none in an empty one."""

import cv2

from conftest import require_fixture


def test_detects_person_in_populated_frame():
    path = require_fixture("frame_with_person.jpg")
    from tracking.detector import PersonDetector

    det = PersonDetector()
    dets = det.detect_persons(cv2.imread(str(path)))
    assert len(dets) >= 1
    for d in dets:
        assert "box" in d and "confidence" in d
        assert len(d["box"]) == 4


def test_no_detections_in_empty_frame():
    path = require_fixture("empty_corridor.jpg")
    from tracking.detector import PersonDetector

    det = PersonDetector()
    dets = det.detect_persons(cv2.imread(str(path)))
    assert len(dets) == 0
