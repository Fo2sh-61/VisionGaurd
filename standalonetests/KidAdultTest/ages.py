"""The engine of the kid/adult test: find people, find their faces, guess their age.

Three models, all in models/:
  yolov8s.pt                         finds people (a copy of the file VisionGuard uses)
  face_detection_yunet_2023mar.onnx  finds faces (a copy of the file VisionGuard uses)
  mivolo_v2/model.safetensors        guesses an age in years from a face and a body together

The age model is MiVOLO v2 (github.com/WildChlamydia/MiVOLO, weights from
huggingface.co/iitolstykh/mivolo_v2). Its weights are licensed CC BY-NC 4.0:
testing only, not for a product that is sold.

How the pictures are prepared copies MiVOLO's own code (mivolo/structures.py,
crop_object and collect_crops), because the model learned from pictures made
that way:
  - a face is matched to at most one person, by how much the boxes overlap
  - in each body picture, other people and every face are blacked out
    (the face goes in separately); edges of another person closer than 30 %
    to the crop's border are blacked out to the border
  - a body picture with less than 40 % left after blacking out is not used
  - a person box under 50 px on either side gives no body picture
  - each picture is letterboxed to 384 x 384 with black bars

Nothing here imports from or writes to E:\\VisionGuard.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import torch
from scipy.optimize import linear_sum_assignment

MODELS = Path(__file__).resolve().parent / "models"

# The three ways the app can feed the age model.
FACE_AND_BODY = "face_and_body"
BODY_ONLY = "body_only"
FACE_ONLY = "face_only"

# MiVOLO's own preparation numbers (mivolo/structures.py).
MIN_PERSON_SIZE = 50
CROP_ROUND_RATE = 0.3
MIN_BODY_LEFT = 0.4
INPUT = 384
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)

PERSON_CONFIDENCE = 0.4
FACE_CONFIDENCE = 0.7
BATCH = 8


@dataclass
class Person:
    box: tuple[int, int, int, int]                 # x1, y1, x2, y2 in frame pixels
    face: tuple[int, int, int, int] | None = None  # face box, if one was matched
    age: float | None = None                       # years, from this one frame (MiVOLO)
    p_child: float | None = None                   # chance of a child, 0..1, from this one frame (taught model)
    used: str = ""                                 # "face + body", "body only", "face only", "whole body"
    why_none: str = ""                             # why there is no age, in plain words


@dataclass
class Reading:
    people: list[Person] = field(default_factory=list)
    ms_people: float = 0.0
    ms_faces: float = 0.0
    ms_ages: float = 0.0


def _iou_matrix(a: np.ndarray, b: np.ndarray, over_second: bool = False) -> np.ndarray:
    """MiVOLO's box_iou. With over_second, the mean of IoU and (overlap / area of b)."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    lt = np.maximum(a[:, None, :2], b[None, :, :2])
    rb = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.clip(rb - lt, 0, None).prod(axis=2)
    iou = inter / (area_a[:, None] + area_b[None, :] - inter + 1e-9)
    if over_second:
        return (inter / (area_b[None, :] + 1e-9) + iou) / 2
    return iou


def _letterbox(img: np.ndarray) -> np.ndarray:
    """MiVOLO's class_letterbox: keep the shape, scale to fit 384 x 384, black bars."""
    h, w = img.shape[:2]
    if h == INPUT and w == INPUT:
        return img
    r = min(INPUT / h, INPUT / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    if (w, h) != (nw, nh):
        img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    dw, dh = (INPUT - nw) / 2, (INPUT - nh) / 2
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    return cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(0, 0, 0))


class AgeEngine:
    def __init__(self, force_cpu: bool = False):
        from safetensors.torch import load_file
        from ultralytics import YOLO
        from mivolo.model.create_timm_model import create_model

        self.cuda = torch.cuda.is_available() and not force_cpu
        self.device = torch.device("cuda" if self.cuda else "cpu")
        self.dtype = torch.float16 if self.cuda else torch.float32
        if self.cuda:
            torch.backends.cudnn.benchmark = True
            self.device_label = f"graphics card ({torch.cuda.get_device_name(0)}), half precision"
        else:
            self.device_label = "processor (no graphics card used)"

        self.people_model = YOLO(str(MODELS / "yolov8s.pt"))
        self.face_model = cv2.FaceDetectorYN.create(
            str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (320, 320), FACE_CONFIDENCE, 0.3, 5000)

        cfg = json.loads((MODELS / "mivolo_v2" / "config.json").read_text(encoding="utf-8"))
        self.age_scale = float(cfg["max_age"]) - float(cfg["min_age"])
        self.age_mid = float(cfg["avg_age"])
        self.gender_classes = int(cfg["num_classes_gender"])
        net = create_model(model_name=cfg["model_name"], num_classes=cfg["num_classes"],
                           in_chans=cfg["in_chans"], pretrained=False)
        weights = load_file(str(MODELS / "mivolo_v2" / "model.safetensors"))
        prefix = "mivolo.model."
        net.load_state_dict({k[len(prefix):]: v for k, v in weights.items() if k.startswith(prefix)}, strict=True)
        self.age_model = net.to(self.device, self.dtype).eval()
        self._mean = torch.tensor(MEAN, device=self.device).view(1, 3, 1, 1)
        self._std = torch.tensor(STD, device=self.device).view(1, 3, 1, 1)

        # One warm-up pass, so the first real frame is not slow.
        self.analyse(np.zeros((480, 640, 3), np.uint8))

    # -- finding -------------------------------------------------------------

    def _find_people(self, frame: np.ndarray) -> np.ndarray:
        r = self.people_model.predict(frame, classes=[0], conf=PERSON_CONFIDENCE, verbose=False,
                                      device=0 if self.cuda else "cpu", half=self.cuda)[0]
        return r.boxes.xyxy.cpu().numpy().round().astype(int) if len(r.boxes) else np.zeros((0, 4), int)

    @staticmethod
    def _drop_double_boxes(people: np.ndarray) -> np.ndarray:
        """The person finder sometimes boxes one person twice: whole body, and upper
        body only. Each box would then black out the other. A box that sits at least
        85 % inside a bigger box and starts at the same head line (within 10 % of the
        bigger box's height) is dropped as the same person."""
        if len(people) < 2:
            return people
        area = (people[:, 2] - people[:, 0]) * (people[:, 3] - people[:, 1])
        drop = set()
        for i in range(len(people)):
            for j in range(len(people)):
                if i == j or j in drop or area[j] <= area[i]:
                    continue
                a, b = people[i], people[j]
                iw = max(0, min(a[2], b[2]) - max(a[0], b[0]))
                ih = max(0, min(a[3], b[3]) - max(a[1], b[1]))
                inside = iw * ih / max(area[i], 1)
                same_head = abs(a[1] - b[1]) <= 0.1 * (b[3] - b[1])
                if inside >= 0.85 and same_head:
                    drop.add(i)
                    break
        return people[[k for k in range(len(people)) if k not in drop]]

    def _find_faces(self, frame: np.ndarray) -> np.ndarray:
        """Faces on the whole picture: the finder needs the space around a face (a
        face scored 0.72 on the whole frame and 0.47 cut out with its person box).
        Pictures wider than 1280 px are shrunk to 1280 for this step only.
        Returns x1, y1, x2, y2, score in frame pixels."""
        fh, fw = frame.shape[:2]
        scale = min(1.0, 1280 / fw)
        small = cv2.resize(frame, (round(fw * scale), round(fh * scale)), interpolation=cv2.INTER_AREA) \
            if scale < 1.0 else frame
        self.face_model.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.face_model.detect(small)
        if faces is None:
            return np.zeros((0, 5))
        out = np.stack([faces[:, 0], faces[:, 1], faces[:, 0] + faces[:, 2], faces[:, 1] + faces[:, 3],
                        faces[:, -1]], axis=1) / np.array([scale, scale, scale, scale, 1.0])
        out[:, [0, 2]] = np.clip(out[:, [0, 2]], 0, fw)
        out[:, [1, 3]] = np.clip(out[:, [1, 3]], 0, fh)
        return out

    @staticmethod
    def _match_faces(people: np.ndarray, faces: np.ndarray) -> dict[int, int]:
        """MiVOLO's assign_faces: one face per person, best overlap wins. person -> face."""
        if len(people) == 0 or len(faces) == 0:
            return {}
        cost = _iou_matrix(people, faces[:, :4], over_second=True)
        rows, cols = linear_sum_assignment(cost, maximize=True)
        return {int(p): int(f) for p, f in zip(rows, cols) if cost[p, f] > 0.0001}

    @staticmethod
    def _body_picture(frame: np.ndarray, i: int, people: np.ndarray, faces: np.ndarray):
        """MiVOLO's crop_object for a person: black out other people and all faces."""
        x1, y1, x2, y2 = people[i]
        x1, y1 = max(0, x1), max(0, y1)
        crop = frame[y1:y2, x1:x2].copy()
        ch, cw = crop.shape[:2]
        if ch < MIN_PERSON_SIZE or cw < MIN_PERSON_SIZE:
            return None, "body too small to read"
        others = [(b, True) for j, b in enumerate(people) if j != i] + [(f[:4].astype(int), False) for f in faces]
        for (ox1, oy1, ox2, oy2), is_person in others:
            if ox2 <= x1 or ox1 >= x2 or oy2 <= y1 or oy1 >= y2:
                continue
            ox1, oy1 = max(ox1 - x1, 0), max(oy1 - y1, 0)
            ox2, oy2 = min(ox2 - x1, cw), min(oy2 - y1, ch)
            if is_person:
                if oy1 / ch < CROP_ROUND_RATE:
                    oy1 = 0
                if (ch - oy2) / ch < CROP_ROUND_RATE:
                    oy2 = ch
                if ox1 / cw < CROP_ROUND_RATE:
                    ox1 = 0
                if (cw - ox2) / cw < CROP_ROUND_RATE:
                    ox2 = cw
            crop[oy1:oy2, ox1:ox2] = 0
        if np.count_nonzero(crop) / crop.size < MIN_BODY_LEFT:
            return None, "body mostly hidden by other people"
        return crop, ""

    # -- ages ----------------------------------------------------------------

    def _to_input(self, pictures: list) -> torch.Tensor:
        """Letterbox on the processor, the rest on the graphics card."""
        batch = np.zeros((len(pictures), INPUT, INPUT, 3), np.uint8)  # an empty picture stays black
        for k, pic in enumerate(pictures):
            if pic is not None:
                batch[k] = _letterbox(pic)
        t = torch.from_numpy(batch).to(self.device).permute(0, 3, 1, 2).flip(1)  # BGR -> RGB
        t = (t.float() / 255.0 - self._mean) / self._std
        return t.to(self.dtype)

    def _ages(self, faces: list, bodies: list) -> list[float]:
        out = []
        with torch.inference_mode():
            for s in range(0, len(faces), BATCH):
                x = torch.cat((self._to_input(faces[s:s + BATCH]), self._to_input(bodies[s:s + BATCH])), dim=1)
                raw = self.age_model(x).float()[:, self.gender_classes]
                out.extend((raw * self.age_scale + self.age_mid).tolist())
        return out

    def analyse(self, frame: np.ndarray, mode: str = FACE_AND_BODY) -> Reading:
        reading = Reading()
        t0 = time.perf_counter()
        people = self._drop_double_boxes(self._find_people(frame))
        t1 = time.perf_counter()
        faces = self._find_faces(frame) if mode != BODY_ONLY else np.zeros((0, 5))
        matched = self._match_faces(people, faces)
        t2 = time.perf_counter()

        face_pics, body_pics, who = [], [], []
        for i, box in enumerate(people):
            p = Person(box=tuple(int(v) for v in box))
            fi = matched.get(i)
            face_pic = None
            if fi is not None:
                fx1, fy1, fx2, fy2 = faces[fi, :4].astype(int)
                p.face = (int(fx1), int(fy1), int(fx2), int(fy2))
                face_pic = frame[fy1:fy2, fx1:fx2].copy() if fx2 > fx1 and fy2 > fy1 else None
            body_pic, why = (None, "") if mode == FACE_ONLY else self._body_picture(frame, i, people, faces)
            if face_pic is None and body_pic is None:
                p.why_none = "no face seen" if mode == FACE_ONLY else (why or "nothing to read")
            else:
                p.used = ("face + body" if face_pic is not None and body_pic is not None
                          else "face only" if face_pic is not None else "body only")
                face_pics.append(face_pic)
                body_pics.append(body_pic)
                who.append(p)
            reading.people.append(p)

        if who:
            for p, age in zip(who, self._ages(face_pics, body_pics)):
                p.age = max(0.0, age)
        if self.cuda:
            torch.cuda.synchronize()
        t3 = time.perf_counter()
        reading.ms_people, reading.ms_faces, reading.ms_ages = 1000 * (t1 - t0), 1000 * (t2 - t1), 1000 * (t3 - t2)
        return reading


class Smoother:
    """Steadies each person's reading (an age, or a chance of a child) over the
    last few seconds, for video: the middle value of the readings in that time.

    It follows a box from frame to frame only by how much it overlaps the box in
    the frame before. It carries a reading, never a name. A new box, or a box
    that jumped, starts again from nothing.
    """

    def __init__(self, seconds: float = 2.0, overlap: float = 0.3, forget_after: float = 1.0):
        self.seconds, self.overlap, self.forget_after = seconds, overlap, forget_after
        self.tracks: list[dict] = []

    def reset(self):
        self.tracks = []

    def update(self, people: list[Person], now: float, key: str = "age") -> list[tuple[float | None, int]]:
        """Returns, for each person, (steadied reading, how many readings it is made of).
        key: which reading to steady, "age" or "p_child". Reset when it changes."""
        self.tracks = [t for t in self.tracks if now - t["seen"] <= self.forget_after]
        boxes = np.array([p.box for p in people]) if people else np.zeros((0, 4))
        old = np.array([t["box"] for t in self.tracks]) if self.tracks else np.zeros((0, 4))
        iou = _iou_matrix(boxes, old)
        taken, result = set(), []
        for i, p in enumerate(people):
            j = None
            if iou.shape[1]:
                order = [k for k in np.argsort(-iou[i]) if k not in taken and iou[i, k] >= self.overlap]
                j = order[0] if order else None
            if j is None:
                track = {"box": p.box, "seen": now, "ages": []}
                self.tracks.append(track)
                taken.add(len(self.tracks) - 1)
            else:
                track = self.tracks[j]
                taken.add(j)
                track["box"], track["seen"] = p.box, now
            value = getattr(p, key)
            if value is not None:
                track["ages"].append((now, value))
            track["ages"] = [(t, a) for t, a in track["ages"] if now - t <= self.seconds]
            ages = [a for _, a in track["ages"]]
            result.append((float(np.median(ages)), len(ages)) if ages else (None, 0))
        return result
