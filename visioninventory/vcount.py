"""Visual counting core: count objects that look like a drawn example.

Backend: YOLOE visual prompts (ultralytics). The example box(es) are turned
into a visual embedding once; every later image is a normal fast prediction
against that embedding. No class names, no training.

Negative examples become a second "class". Detections the model assigns to
that class are dropped, so they compete with the target instead of being
counted.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

Box = tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels


@dataclass
class Detection:
    box: Box
    conf: float


@dataclass
class CountResult:
    count: int
    detections: list[Detection]
    dropped_outside_roi: int
    dropped_negative: int
    inference_ms: float
    image_size: tuple[int, int]  # w, h
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        w, h = self.image_size
        return {
            "visible_count": self.count,
            "inference_ms": round(self.inference_ms, 1),
            "dropped_outside_roi": self.dropped_outside_roi,
            "dropped_negative": self.dropped_negative,
            # fractions of the frame, never pixels
            "detections": [
                {"box": [round(d.box[0] / w, 4), round(d.box[1] / h, 4),
                         round(d.box[2] / w, 4), round(d.box[3] / h, 4)],
                 "conf": round(d.conf, 3)}
                for d in self.detections
            ],
        }


class VisualCounter:
    def __init__(self, weights: str | Path, imgsz: int = 1024, device: str | None = None):
        weights = Path(weights)
        if not weights.exists():
            raise FileNotFoundError(
                f"Model file missing: {weights}\n"
                "Download yoloe-11l-seg.pt (see README.md) and put it there."
            )
        from ultralytics import YOLOE

        self.model = YOLOE(str(weights))
        self.weights = weights.name
        self.imgsz = imgsz
        self.device = device
        self.has_reference = False
        self.n_negative = 0

    def set_reference(self, image: np.ndarray, positives: list[Box], negatives: list[Box] = ()) -> None:
        """Build the visual embedding from example boxes on one image."""
        from ultralytics.models.yolo.yoloe import YOLOEVPSegPredictor

        if not positives:
            raise ValueError("Need at least one positive example box")
        boxes = list(positives) + list(negatives)
        cls = [0] * len(positives) + [1] * len(negatives)
        self.model.predict(
            image,
            visual_prompts={"bboxes": np.array(boxes, dtype=np.float32), "cls": np.array(cls)},
            refer_image=image,
            predictor=YOLOEVPSegPredictor,
            imgsz=self.imgsz,
            device=self.device,
            verbose=False,
        )
        self.has_reference = True
        self.n_negative = len(negatives)
        self.ref_score = self._score_examples(image, positives)

    def _score_examples(self, image: np.ndarray, positives: list[Box]) -> float | None:
        """How confident the model is about the example objects themselves.

        Visual-prompt scores are not on a fixed scale: measured here, crates
        drawn as the example scored 0.05-0.2 while trays scored 0.5+. So a fixed
        threshold cannot suit every object; a threshold relative to the
        example's own score can."""
        res = self.model.predict(image, conf=0.01, imgsz=self.imgsz, device=self.device,
                                 max_det=1000, verbose=False)[0]
        if res.boxes is None or not len(res.boxes):
            return None
        xyxy = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        cls = res.boxes.cls.cpu().numpy().astype(int)
        scores = []
        for p in positives:
            ious = _iou(np.array(p, np.float32), xyxy)
            ious[cls != 0] = 0
            j = int(ious.argmax())
            if ious[j] >= 0.5:
                scores.append(float(confs[j]))
        return float(np.median(scores)) if scores else None

    def count(self, image: np.ndarray, conf: float = 0.25, iou: float = 0.5,
              roi: np.ndarray | None = None, rel: float | None = None,
              contain: float | None = None) -> CountResult:
        """Count matches in `image`. `roi` is an Nx2 pixel polygon; a detection
        counts only if its box centre is inside it.

        rel: if given, the threshold is `rel` x the example's own score
        (falls back to `conf` if the model did not find the example itself)."""
        if not self.has_reference:
            raise RuntimeError("Call set_reference first")
        if rel is not None and self.ref_score:
            conf = max(0.01, rel * self.ref_score)
        t0 = time.perf_counter()
        res = self.model.predict(image, conf=conf, iou=iou, imgsz=self.imgsz,
                                 device=self.device, max_det=1000, verbose=False)[0]
        ms = (time.perf_counter() - t0) * 1000
        h, w = image.shape[:2]
        dets, out_roi, neg = [], 0, 0
        if res.boxes is not None and len(res.boxes):
            xyxy = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            classes = res.boxes.cls.cpu().numpy().astype(int)
            poly = roi.astype(np.float32).reshape(-1, 1, 2) if roi is not None else None
            for b, c, k in zip(xyxy, confs, classes):
                if k != 0:
                    neg += 1
                    continue
                if poly is not None:
                    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                    if cv2.pointPolygonTest(poly, (float(cx), float(cy)), False) < 0:
                        out_roi += 1
                        continue
                dets.append(Detection(tuple(float(v) for v in b), float(c)))
        before = len(dets)
        if contain is not None:
            dets = _drop_contained(dets, contain)
        return CountResult(len(dets), dets, out_roi, neg, ms, (w, h),
                           {"threshold": round(conf, 3), "dropped_contained": before - len(dets)})


def _drop_contained(dets: list[Detection], thr: float) -> list[Detection]:
    """Count each object once: the model sometimes boxes half a crate as well
    as the whole crate. Normal NMS keeps both (their IoU is only ~0.5). Drop a
    box when `thr` of its own area lies inside a bigger box already kept."""
    order = sorted(dets, key=lambda d: (d.box[2] - d.box[0]) * (d.box[3] - d.box[1]), reverse=True)
    kept: list[Detection] = []
    for d in order:
        b = d.box
        area = (b[2] - b[0]) * (b[3] - b[1])
        inside = any(
            max(0.0, min(b[2], k.box[2]) - max(b[0], k.box[0])) *
            max(0.0, min(b[3], k.box[3]) - max(b[1], k.box[1])) >= thr * area
            for k in kept)
        if not inside:
            kept.append(d)
    return kept


def _iou(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    x1 = np.maximum(box[0], boxes[:, 0]); y1 = np.maximum(box[1], boxes[:, 1])
    x2 = np.minimum(box[2], boxes[:, 2]); y2 = np.minimum(box[3], boxes[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = (box[2] - box[0]) * (box[3] - box[1])
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    return inter / (area + areas - inter + 1e-9)


def draw(image: np.ndarray, result: CountResult, examples: list[Box] = (),
         negatives: list[Box] = (), roi: np.ndarray | None = None,
         truth: int | None = None) -> np.ndarray:
    out = image.copy()
    if roi is not None:
        cv2.polylines(out, [roi.astype(np.int32)], True, (0, 200, 255), 2)
    for i, d in enumerate(result.detections, 1):
        x1, y1, x2, y2 = map(int, d.box)
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 220, 0), 2)
        cv2.putText(out, f"{i}:{d.conf:.2f}", (x1 + 2, y1 + 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
    for b in examples:
        cv2.rectangle(out, tuple(map(int, b[:2])), tuple(map(int, b[2:])), (255, 120, 0), 3)
    for b in negatives:
        cv2.rectangle(out, tuple(map(int, b[:2])), tuple(map(int, b[2:])), (0, 0, 255), 3)
    label = f"count {result.count}"
    if truth is not None:
        label += f"  truth {truth}  error {result.count - truth:+d}"
    label += f"  {result.inference_ms:.0f} ms"
    cv2.rectangle(out, (0, 0), (min(out.shape[1], 14 * len(label)), 34), (0, 0, 0), -1)
    cv2.putText(out, label, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
    return out
