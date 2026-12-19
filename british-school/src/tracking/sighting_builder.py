"""
SightingBuilder — post-processes raw per-frame detections into a sorted,
deduplicated list of `Sighting` objects for the Historical Mode report.

Input: list of "raw detection" dicts emitted by `HistoricalQuery` as it
scans each camera's footage. Each dict must contain at minimum:

    {
        "camera_id":           str,
        "camera_display_name": str,
        "timestamp":           datetime,
        "confidence_score":    float,       # 0.0-1.0 from ReIDEngine
        "box":                 tuple[int, int, int, int] | None,
        "crop":                np.ndarray | None,   # optional BGR crop for thumbnail
        "face_score":          float | None,
        "body_score":          float | None,
    }

Output: `(confirmed, uncertain)` lists of `Sighting` objects.

Merge rule: consecutive raw detections on the SAME `camera_id` whose
timestamps are within `merge_gap_seconds` (default 5.0s, from
`tracking_config.yaml → historical.merge_gap_seconds`) collapse into a
single `Sighting`. The merged sighting inherits the detection with the
HIGHEST confidence score in the group (its timestamp, box, crop, and
scores).

Split rule: detections with `confidence_score < thresholds.cross_camera_match`
(default 0.48) are routed to the `uncertain` list; everything else goes
to `confirmed`.

Both output lists are sorted by timestamp ascending.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
import yaml

from .sighting import Sighting


_REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _REPO_ROOT / "config" / "tracking_config.yaml"
_DEFAULT_SIGHTINGS_DIR = _REPO_ROOT / "data" / "sightings"


def _load_config(path: Path = _CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _label_from_score(
    score: float,
    high: float,
    medium: float,
    low: float,
) -> str:
    if score >= high:
        return "HIGH"
    if score >= medium:
        return "MEDIUM"
    if score >= low:
        return "LOW"
    return "UNCERTAIN"


@dataclass
class _MergeGroup:
    camera_id: str
    camera_display_name: str
    detections: list[dict] = field(default_factory=list)

    @property
    def best(self) -> dict:
        return max(self.detections, key=lambda d: float(d.get("confidence_score", 0.0)))


class SightingBuilder:
    """Collapse raw detections into deduplicated, labelled, sorted Sightings."""

    def __init__(
        self,
        config_path: str | Path = _CONFIG_PATH,
        sightings_dir: str | Path = _DEFAULT_SIGHTINGS_DIR,
    ):
        cfg = _load_config(Path(config_path))
        t = cfg["thresholds"]
        self.cross_camera_match: float = float(t["cross_camera_match"])
        self.high_label: float = float(t["high_label"])
        self.medium_label: float = float(t["medium_label"])
        self.low_label: float = float(t["low_label"])
        self.merge_gap_seconds: float = float(cfg["historical"]["merge_gap_seconds"])
        self._sightings_root = Path(sightings_dir)

    # ---------------------------------------------------------------- merge

    def _group_consecutive(self, raw: list[dict]) -> list[_MergeGroup]:
        """
        Sort by (camera_id, timestamp), then walk forward collapsing runs of
        detections on the same camera whose timestamps are within
        `merge_gap_seconds` of the previous detection in the run.
        """
        ordered = sorted(
            raw,
            key=lambda d: (str(d["camera_id"]), d["timestamp"]),
        )
        groups: list[_MergeGroup] = []
        for d in ordered:
            cam_id = str(d["camera_id"])
            cam_name = str(d.get("camera_display_name") or cam_id)
            ts = d["timestamp"]
            current = groups[-1] if groups else None
            if (
                current is not None
                and current.camera_id == cam_id
                and (ts - current.detections[-1]["timestamp"]).total_seconds()
                <= self.merge_gap_seconds
            ):
                current.detections.append(d)
            else:
                groups.append(
                    _MergeGroup(
                        camera_id=cam_id,
                        camera_display_name=cam_name,
                        detections=[d],
                    )
                )
        return groups

    # ---------------------------------------------------------- thumbnail IO

    def _save_thumbnail(
        self,
        query_id: str,
        sighting_id: str,
        crop: np.ndarray | None,
    ) -> Path | None:
        if crop is None or crop.size == 0:
            return None
        out_dir = self._sightings_root / query_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{sighting_id}.jpg"
        ok = cv2.imwrite(str(out_path), crop)
        return out_path if ok else None

    # ------------------------------------------------------------------ build

    def build(
        self,
        raw_detections: Iterable[dict],
        query_id: str,
    ) -> tuple[list[Sighting], list[Sighting]]:
        """Return `(confirmed, uncertain)` — both sorted by timestamp ascending."""
        raw = list(raw_detections)
        if not raw:
            return [], []

        groups = self._group_consecutive(raw)

        confirmed: list[Sighting] = []
        uncertain: list[Sighting] = []

        for group in groups:
            best = group.best
            score = float(best["confidence_score"])
            label = _label_from_score(
                score, self.high_label, self.medium_label, self.low_label,
            )
            is_uncertain = score < self.cross_camera_match
            sighting_id = str(uuid.uuid4())
            thumbnail = self._save_thumbnail(query_id, sighting_id, best.get("crop"))

            sighting = Sighting(
                sighting_id=sighting_id,
                parent_id=query_id,
                camera_id=group.camera_id,
                camera_display_name=group.camera_display_name,
                timestamp=best["timestamp"],
                confidence_score=score,
                confidence_label=label,
                is_uncertain=is_uncertain,
                thumbnail_path=thumbnail,
                face_score=best.get("face_score"),
                body_score=best.get("body_score"),
                box=best.get("box"),
            )
            (uncertain if is_uncertain else confirmed).append(sighting)

        confirmed.sort(key=lambda s: s.timestamp)
        uncertain.sort(key=lambda s: s.timestamp)
        return confirmed, uncertain
