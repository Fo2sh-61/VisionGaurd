"""
Enrolled-person profile database.

Persisted as `data/enrolled/profiles.pkl`. Entity schema per
data-model.md § EnrolledPerson. At least one face or body embedding
must be present — a profile with neither is rejected.
"""

from __future__ import annotations

import pickle
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from .body_matcher import BodyMatcher
from .face_matcher import FaceMatcher


DEFAULT_DB_PATH = Path("data/enrolled/profiles.pkl")


@dataclass
class EnrolledPerson:
    profile_id: str
    name: str
    role: str
    department: str
    staff_student_id: str
    face_embeddings: list[np.ndarray] = field(default_factory=list)
    body_embeddings: list[np.ndarray] = field(default_factory=list)
    profile_photo_path: Path | None = None
    enrolled_at: datetime = field(default_factory=datetime.now)
    enrolled_by: str = ""


# ---------------------------------------------------------------- persistence


def _load_raw(db_path: Path) -> list[EnrolledPerson]:
    if not db_path.exists():
        return []
    with open(db_path, "rb") as f:
        return pickle.load(f)


def _save_raw(profiles: list[EnrolledPerson], db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with open(db_path, "wb") as f:
        pickle.dump(profiles, f)


def load_profiles(db_path: str | Path = DEFAULT_DB_PATH) -> list[EnrolledPerson]:
    """Return all enrolled profiles. Empty list if DB does not yet exist."""
    return _load_raw(Path(db_path))


def get_profile(
    profile_id: str, db_path: str | Path = DEFAULT_DB_PATH
) -> EnrolledPerson:
    """Return profile by id. Raises KeyError if not found."""
    for p in load_profiles(db_path):
        if p.profile_id == profile_id:
            return p
    raise KeyError(f"profile_id not found: {profile_id}")


# ---------------------------------------------------------------- enrollment


def _extract_face_embeddings(
    image_paths: Iterable[str | Path], matcher: FaceMatcher | None,
) -> list[np.ndarray]:
    if matcher is None:
        return []
    out: list[np.ndarray] = []
    for p in image_paths:
        img = cv2.imread(str(p))
        if img is None:
            continue
        emb = matcher.embed_face(img)
        if emb is not None:
            out.append(emb)
    return out


def _extract_body_embeddings(
    image_paths: Iterable[str | Path], matcher: BodyMatcher | None,
) -> list[np.ndarray]:
    if matcher is None:
        return []
    out: list[np.ndarray] = []
    for p in image_paths:
        img = cv2.imread(str(p))
        if img is None:
            continue
        emb = matcher.extract_crop(img)
        if emb is not None:
            out.append(emb)
    return out


def enroll_person(
    name: str,
    role: str,
    department: str,
    staff_id: str,
    face_images: Iterable[str | Path],
    body_images: Iterable[str | Path],
    db_path: str | Path = DEFAULT_DB_PATH,
    operator: str = "",
    *,
    face_matcher: FaceMatcher | None = None,
    body_matcher: BodyMatcher | None = None,
) -> str:
    """
    Create a new EnrolledPerson from reference images, persist to `db_path`,
    and return the new profile_id. At least one embedding (face or body)
    MUST be extracted or a ValueError is raised.

    `face_matcher` / `body_matcher` may be passed to share a model instance
    across many enrollments; otherwise they are constructed on demand.
    """
    face_paths = list(face_images)
    body_paths = list(body_images)

    if face_paths and face_matcher is None:
        face_matcher = FaceMatcher()
    if body_paths and body_matcher is None:
        body_matcher = BodyMatcher()

    face_embs = _extract_face_embeddings(face_paths, face_matcher)
    body_embs = _extract_body_embeddings(body_paths, body_matcher)

    if not face_embs and not body_embs:
        raise ValueError(
            "enrollment failed: no usable face or body embeddings produced "
            "from the supplied images"
        )

    profile = EnrolledPerson(
        profile_id=str(uuid.uuid4()),
        name=name,
        role=role,
        department=department,
        staff_student_id=staff_id,
        face_embeddings=face_embs,
        body_embeddings=body_embs,
        profile_photo_path=Path(face_paths[0]) if face_paths else (
            Path(body_paths[0]) if body_paths else None
        ),
        enrolled_by=operator,
    )

    db_path = Path(db_path)
    existing = _load_raw(db_path)
    existing.append(profile)
    _save_raw(existing, db_path)
    return profile.profile_id
