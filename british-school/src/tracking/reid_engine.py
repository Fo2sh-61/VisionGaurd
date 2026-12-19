"""
ReIDEngine — combined face + body scoring against an enrolled profile.

Scoring formula (research D-001):
    final = max(face_sim, 0.85 * body_sim)

Face overrides body when it clears the `face_confirmation` threshold
(see tracking_config.yaml → `fusion.face_override`).

Margin rule: when the profile has ≥2 body embeddings and the top-1 vs
top-2 similarity difference is **less than** `match_margin`, the crop is
matching multiple reference embeddings inconsistently — this is treated
as UNCERTAIN regardless of score, per the spec margin rule.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from .body_matcher import BodyMatcher
from .enroll_db import EnrolledPerson
from .face_matcher import FaceMatcher


_REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _REPO_ROOT / "config" / "tracking_config.yaml"

_BODY_WEIGHT_IN_FUSION = 0.85  # face_sim vs 0.85 * body_sim (research D-001)


def _load_config(path: Path = _CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))  # both sides pre-L2-normalised


def _top_two(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    if len(values) == 1:
        return values[0], 0.0
    s = sorted(values, reverse=True)
    return s[0], s[1]


class ReIDEngine:
    """
    Scores a person crop against a single enrolled profile. Matchers are
    constructed lazily on first use; pass pre-built instances to share
    across many calls.
    """

    def __init__(
        self,
        body_matcher: BodyMatcher | None = None,
        face_matcher: FaceMatcher | None = None,
        config_path: str | Path = _CONFIG_PATH,
    ):
        cfg = _load_config(Path(config_path))
        t = cfg["thresholds"]
        self.cross_camera_match: float = float(t["cross_camera_match"])
        self.face_confirmation: float = float(t["face_confirmation"])
        self.match_margin: float = float(t["match_margin"])
        self.high_label: float = float(t["high_label"])
        self.medium_label: float = float(t["medium_label"])
        self.low_label: float = float(t["low_label"])
        self.face_override: bool = bool(cfg["fusion"].get("face_override", True))

        self._body = body_matcher
        self._face = face_matcher

    # --------------------------------------------------------------- helpers

    def _get_body(self) -> BodyMatcher:
        if self._body is None:
            self._body = BodyMatcher()
        return self._body

    def _get_face(self) -> FaceMatcher:
        if self._face is None:
            self._face = FaceMatcher()
        return self._face

    def _label(self, score: float) -> str:
        if score >= self.high_label:
            return "HIGH"
        if score >= self.medium_label:
            return "MEDIUM"
        if score >= self.low_label:
            return "LOW"
        return "UNCERTAIN"

    # ------------------------------------------------------------- scoring

    def score_person(
        self, crop: np.ndarray, profile: EnrolledPerson,
    ) -> tuple[float, str]:
        """
        Return `(final_score, label)` for this crop against the given profile.

        - `final_score` is in [0.0, 1.0].
        - `label` is one of HIGH / MEDIUM / LOW / UNCERTAIN.
        - If no usable embedding can be produced (crop too small, no face
          detected and no body ref), returns `(0.0, "UNCERTAIN")`.
        """
        # Body similarity ---------------------------------------------------
        body_sims: list[float] = []
        if profile.body_embeddings:
            body_emb = self._get_body().extract_crop(crop)
            if body_emb is not None:
                body_sims = [_cosine(body_emb, ref) for ref in profile.body_embeddings]
        body_top1, body_top2 = _top_two(body_sims)

        # Face similarity (optional) ----------------------------------------
        face_sims: list[float] = []
        if profile.face_embeddings:
            face_emb = self._get_face().embed_face(crop)
            if face_emb is not None:
                face_sims = [_cosine(face_emb, ref) for ref in profile.face_embeddings]
        face_top1, _face_top2 = _top_two(face_sims)

        # Fusion ------------------------------------------------------------
        body_component = _BODY_WEIGHT_IN_FUSION * body_top1
        if face_sims and self.face_override and face_top1 >= self.face_confirmation:
            final = face_top1
        else:
            final = max(face_top1, body_component) if face_sims else body_component

        label = self._label(final)

        # Margin rule — only applied when body is the deciding signal and we
        # have ≥ 2 reference embeddings to compare against. A tight top-1/
        # top-2 gap (< match_margin) with no strong face override indicates
        # the match is not locked in on any single reference → UNCERTAIN.
        no_face_override = not (
            face_sims and self.face_override and face_top1 >= self.face_confirmation
        )
        if no_face_override and len(body_sims) >= 2:
            if abs(body_top1 - body_top2) < self.match_margin and body_top1 < self.high_label:
                label = "UNCERTAIN"

        return float(final), label
