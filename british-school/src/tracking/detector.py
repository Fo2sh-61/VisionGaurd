"""
PersonDetector — YOLOv8s person-only detection at 320px (GPU if available).

Returns a list of `{box: [x1,y1,x2,y2], confidence: float}` dicts. Class
filter hard-coded to COCO `person` (class id 0). Confidence threshold is
configurable; the YOLO defaults from poc2 are used if not overridden.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from ultralytics import YOLO


_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_WEIGHTS = _REPO_ROOT / "poc2" / "yolov8s.pt"

PERSON_CLASS_ID = 0


class PersonDetector:
    """YOLOv8s person-only detector."""

    def __init__(
        self,
        weights: str | Path | None = None,
        imgsz: int = 320,
        confidence: float = 0.50,
        device: int | str = 0,
    ):
        weights_path = Path(weights) if weights is not None else _DEFAULT_WEIGHTS
        if not weights_path.exists():
            raise FileNotFoundError(
                f"YOLO weights not found: {weights_path}. "
                f"Place yolov8s.pt in poc2/ or pass weights=..."
            )
        self._model = YOLO(str(weights_path))
        self.imgsz = imgsz
        self.confidence = confidence
        self.device = device

    def detect_persons(self, frame: np.ndarray) -> list[dict]:
        """
        Run detection on a BGR frame. Returns a list of detections, each a
        dict with integer xyxy box and float confidence. Non-person classes
        are filtered out; confidences below threshold are filtered out.
        """
        if frame is None or frame.size == 0:
            return []
        results = self._model.predict(
            source=frame,
            imgsz=self.imgsz,
            conf=self.confidence,
            classes=[PERSON_CLASS_ID],
            device=self.device,
            verbose=False,
        )
        out: list[dict] = []
        for result in results:
            if result.boxes is None:
                continue
            boxes = result.boxes
            xyxy = boxes.xyxy.cpu().numpy()
            confs = boxes.conf.cpu().numpy()
            for (x1, y1, x2, y2), c in zip(xyxy, confs):
                out.append({
                    "box": [int(x1), int(y1), int(x2), int(y2)],
                    "confidence": float(c),
                })
        return out
