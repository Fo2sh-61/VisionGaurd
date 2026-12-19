"""T018 — enroll_person writes a profile retrievable by get_profile."""

import pathlib
import tempfile

from conftest import require_fixture


def test_enroll_and_get_profile_roundtrip():
    face_img = require_fixture("face_reference.jpg")
    body_img = require_fixture("person_crop.jpg")

    from tracking.enroll_db import enroll_person, get_profile

    with tempfile.TemporaryDirectory() as d:
        db = pathlib.Path(d) / "profiles.pkl"
        pid = enroll_person(
            name="Test Person",
            role="Teacher",
            department="Science",
            staff_id="ST-001",
            face_images=[face_img],
            body_images=[body_img],
            db_path=db,
            operator="admin",
        )
        profile = get_profile(pid, db_path=db)
        assert profile.name == "Test Person"
        assert profile.role == "Teacher"
        assert profile.staff_student_id == "ST-001"
        assert len(profile.face_embeddings) > 0
        assert len(profile.body_embeddings) > 0
