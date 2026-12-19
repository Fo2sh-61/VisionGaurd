"""
Sighting dataclass — shared by real-time and historical pipelines.

Schema per data-model.md § Sighting. Thumbnails live in
`data/sightings/<session_or_query_id>/`; the path is recorded here but
the file write happens in the consumer (realtime_session writes live,
sighting_builder writes during historical merge).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class Sighting:
    sighting_id: str
    parent_id: str               # session_id or query_id
    camera_id: str
    camera_display_name: str
    timestamp: datetime
    confidence_score: float
    confidence_label: str        # HIGH / MEDIUM / LOW / UNCERTAIN
    is_uncertain: bool
    thumbnail_path: Path | None = None
    face_score: float | None = None
    body_score: float | None = None
    box: tuple[int, int, int, int] | None = None  # xyxy — kept for overlay rendering
