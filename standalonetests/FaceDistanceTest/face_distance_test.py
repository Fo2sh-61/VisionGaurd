"""Face distance test - how far away can VisionGuard's face engine name a face?

A standalone copy of VisionGuard's face engine (YuNet + SFace, same settings,
same matching rule, same enrolment checks), running on this laptop's webcam.
It imports nothing from VisionGuard and writes nothing outside this folder.

Run:  python face_distance_test.py
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

APP_DIR = Path(__file__).resolve().parent
MODELS_DIR = APP_DIR / "models"
GALLERY_DIR = APP_DIR / "gallery"
LOGS_DIR = APP_DIR / "logs"
SNAPSHOTS_DIR = APP_DIR / "snapshots"
YUNET_FILE = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_FILE = MODELS_DIR / "face_recognition_sface_2021dec.onnx"

WINDOW_NAME = "Face distance test"

# ---------------------------------------------------------------------------
# Copied from VisionGuard. Checked against its code on 13 Dec 2026.
# ---------------------------------------------------------------------------
# engine/vg/infer/faces.py  (FaceDetector, SFaceEmbedder, FacePipeline)
YUNET_SCORE_THRESHOLD = 0.7
YUNET_NMS_THRESHOLD = 0.3
YUNET_TOP_K = 5000
MAX_FACES = 8                 # observe(): only the 8 largest faces are used
MIN_FACE_PIXELS = 80          # smaller side of the box; from here up a face can be named
FAR_FACE_PIXELS = 50          # 50-79 px "too small to name"; under 50 px "too far"
SFACE_MODEL_NAME = "sface-2021dec"
SFACE_DIMENSIONS = 128

# engine/engine.yaml tracking.identity  +  engine/vg/events/anchors.py
MATCH_SCORE = 0.60            # cosine the best person must reach
MATCH_MARGIN = 0.10           # how far clear of the runner-up (runner-up = 0 with one person)
CONFIRM_LOOKS = 3             # separate looks...
CONFIRM_SECONDS = 1.5         # ...spread over at least this long
LOOK_GAP_SECONDS = 0.3        # frames closer than this to the look's start are the same look
RUN_GAP_SECONDS = 30.0        # a run with no evidence for this long is forgotten

# engine/vg/identity/enrolment.py
TOO_SIMILAR = 0.92            # a photo this similar to another one teaches nothing new
MIN_CONFIDENCE = 0.75         # below this the detector is not sure it is a face
GOOD_FACE_PIXELS = 200        # full marks for size from here up
REQUIRED_PHOTOS = 5

# ---------------------------------------------------------------------------
# NOT in VisionGuard - added for this test only (owner's choice, 13 Dec 2026).
# VisionGuard's enrolment has no sharpness, light, movement or edge check.
# ---------------------------------------------------------------------------
SHARPNESS_MIN = 25.0          # variance of the Laplacian on the 112x112 aligned face
                              # (measured: sharp webcam faces of 80-90 px score 42-67, blurred ones 3-15)
BRIGHTNESS_MIN = 45.0         # mean grey level (0-255) of the 112x112 aligned face
                              # (measured: lit room reads ~140; 60 would reject 30 % of dim clip frames)
MOVE_MAX = 0.06               # face centre moved more than 6 % of its width since last frame
                              # (measured: a person sitting still sits at ~5 % at the 95th percentile)
EDGE_MARGIN = 0.02            # box within 2 % of the picture edge counts as cut off
TOO_CLOSE_FRACTION = 0.60     # face taller than 60 % of the picture is too close
DRAW_FLOOR_PIXELS = 24        # smaller faces are ignored entirely (YuNet noise);
                              # VisionGuard draws nothing under 50 px
TIP_AFTER_SECONDS = 20.0      # same instruction this long with no progress -> show a tip
# Owner, 14 Dec 2026: "I need the recognition to happen at [far distances] regardless
# of quality". So in the live view any face the detector finds may be named, as long as
# the score, margin and 3 looks pass. VisionGuard itself names only from 80 px:
# start with --vg-sizes to use its 50/80 px rule. Enrolment still needs 80 px.
NAME_MIN_PIXELS = DRAW_FLOOR_PIXELS

# STRICTER than VisionGuard (owner decision, 13 Dec 2026: "make sure of the face
# before giving me any info"). VisionGuard keeps a confirmed run alive for up to
# RUN_GAP_SECONDS, so after one confirmation close up, a single lucky frame far
# away would name the person at once. Here the 3 looks over 1.5 s must ALL fall
# inside the last CONFIRM_WINDOW_SECONDS, so the name is earned again at every
# distance - and the "farthest distance" in the summary is an honest one.
CONFIRM_WINDOW_SECONDS = 3.0

# Pose slots. Angles are ESTIMATES from the five YuNet landmarks, in degrees.
# yaw > 0 = the person turned to THEIR OWN left. pitch > 0 = looking up.
POSES = ("front", "left", "right", "up", "down")
POSE_LABELS = {"front": "Front", "left": "Left", "right": "Right", "up": "Up", "down": "Down"}
FRONT_MAX_DEG = 8.0           # front: |yaw| and |pitch| at most this
SIDE_MIN_DEG, SIDE_MAX_DEG = 15.0, 30.0      # left / right: yaw in this band
SIDE_PITCH_MAX_DEG = 12.0                    # ...with the chin roughly level
TILT_MIN_DEG, TILT_MAX_DEG = 10.0, 28.0      # up / down: pitch in this band
TILT_YAW_MAX_DEG = 10.0                      # ...facing roughly forward
YAW_DEPTH = 0.5               # nose depth / eye distance, for yaw_deg = atan(ratio / YAW_DEPTH)
PITCH_DEPTH = 0.4             # nose depth / eye-to-mouth height, for pitch

# Colours, BGR.
GREEN = (60, 200, 60)
AMBER = (0, 176, 255)
RED = (60, 60, 230)
GREY = (150, 150, 150)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
PANEL_BG = (32, 32, 32)
DIM = (170, 170, 170)
CYAN = (230, 200, 60)        # the GPU engine line in the side panel


# ---------------------------------------------------------------------------
# Shared types. Every section below codes against exactly these.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Face:
    """One YuNet detection, in pixels of the ORIGINAL (unmirrored) camera frame."""

    x: int
    y: int
    w: int
    h: int
    confidence: float
    landmarks: np.ndarray   # (5, 2) float32: right eye, left eye, nose tip, right mouth, left mouth
    raw: np.ndarray         # the YuNet row (15 floats) - what alignCrop needs

    @property
    def size_px(self) -> int:
        """The smaller side. VisionGuard's size rules (50 / 80 px) use this."""
        return min(self.w, self.h)

    @property
    def area(self) -> int:
        return self.w * self.h

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)


@dataclass
class Person:
    """One enrolled person, loaded from gallery/<slug>/."""

    slug: str
    name: str
    folder: Path
    embeddings: np.ndarray  # (n, 128) float32, each row L2-normalised
    info: dict              # person.json contents


@dataclass(frozen=True)
class MatchResult:
    """Best candidate in the gallery. `slug` is None only when the gallery is empty.

    The candidate is reported even when it fails the bar; whether it counts is
    decided by is_evidence() and the Confirmer, never here.
    """

    slug: str | None
    name: str | None
    score: float            # best person's best cosine
    runner_up: float        # second person's best cosine; 0.0 with one person (as VisionGuard)

    @property
    def margin(self) -> float:
        return self.score - self.runner_up


@dataclass(frozen=True)
class ConfirmState:
    looks: int              # separate looks so far in this run
    span: float             # seconds from the run's first look to its latest frame
    confirmed: bool         # looks >= CONFIRM_LOOKS and span >= CONFIRM_SECONDS


@dataclass
class SlotPhoto:
    """The best photo held for one pose slot during enrolment."""

    pose: str
    frame: np.ndarray       # full camera frame, unmirrored BGR copy
    face: Face
    embedding: np.ndarray   # (128,) L2-normalised
    quality: float          # VisionGuard quality_score, 0-100
    yaw_deg: float
    pitch_deg: float
    face_px: int
    confidence: float
    sharpness: float
    brightness: float
    thumb: np.ndarray       # face crop (BGR, unmirrored), any size; the UI resizes/flips it


@dataclass
class EnrolFeedback:
    """What the enrolment screen shows this frame."""

    instruction: str                    # ONE big line
    tip: str | None                     # under it, after TIP_AFTER_SECONDS with no progress
    target_index: int | None            # index into the faces list of the watched face; others grey
    filled: dict[str, bool]             # pose -> filled
    done: bool                          # all 5 slots filled
    detail: str = ""                    # small line, e.g. "yaw +18, pitch +2, sharp 85, light 120"


@dataclass
class BoxView:
    """A box to draw. Coordinates come from `face` (unmirrored frame pixels);
    the Screen mirrors them itself when the display is mirrored."""

    face: Face
    color: tuple[int, int, int]
    label: str
    thickness: int = 2


# ---- engine ----



# ===========================================================================
# 10_engine.py - the face engine, the gallery and the "make sure" rule.
# ===========================================================================


class FaceEngine:
    """YuNet (find faces + 5 landmarks) and SFace (128-number face vector).

    Same settings as VisionGuard's engine/vg/infer/faces.py. The frame is never
    resized: YuNet is told the frame's own size, and told again whenever it
    changes. (VisionGuard pins OpenCV to one thread so cameras share the
    processor; this app has one camera and leaves OpenCV's default. The
    results are identical, only the speed differs.)
    """

    def __init__(self, yunet_path: Path = YUNET_FILE, sface_path: Path = SFACE_FILE) -> None:
        yunet_path, sface_path = Path(yunet_path), Path(sface_path)
        if not yunet_path.is_file():
            raise FileNotFoundError(
                f"The face finder model is missing: {yunet_path}. "
                f"Put {yunet_path.name} in the models folder."
            )
        if not sface_path.is_file():
            raise FileNotFoundError(
                f"The face recogniser model is missing: {sface_path}. "
                f"Put {sface_path.name} in the models folder."
            )
        self._size: tuple[int, int] = (320, 320)
        self._detector = cv2.FaceDetectorYN.create(
            str(yunet_path), "", self._size,
            YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD, YUNET_TOP_K,
        )
        self._recognizer = cv2.FaceRecognizerSF.create(str(sface_path), "")
        # Where the two models run. Not in VisionGuard: "fp32" / "fp16" run the same
        # models on the graphics card through TensorRT (trt_faces.py). Alignment stays
        # on the processor in every case - it is a small picture warp.
        self.backend = "cpu"
        self.used = {"cpu"}
        self._gpu: dict[str, object] = {}
        self.find_ms = 0.0                  # smoothed time to find faces in one picture
        self.name_ms = 0.0                  # smoothed time to turn one face into numbers

    def use(self, backend: str, say=print) -> None:
        """Switch to 'cpu', 'fp32' or 'fp16'. Raises if the graphics card cannot be used."""
        if backend != "cpu" and backend not in self._gpu:
            from trt_faces import TrtFaces
            self._gpu[backend] = TrtFaces(backend, YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
                                          YUNET_TOP_K, say)
        self.backend = backend
        self.used.add(backend)
        self.find_ms = self.name_ms = 0.0

    @staticmethod
    def _smooth(old: float, new: float) -> float:
        return new if old == 0 else old * 0.9 + new * 0.1

    def detect(self, frame: np.ndarray, min_size: int = 1) -> list[Face]:
        """Every face with min(w, h) >= min_size, largest area first. Not capped."""
        started = time.perf_counter()
        if self.backend == "cpu":
            h, w = frame.shape[:2]
            if (w, h) != self._size:
                self._size = (w, h)
                self._detector.setInputSize(self._size)
            _, raw = self._detector.detect(frame)
        else:
            raw = self._gpu[self.backend].detect_raw(frame)
        self.find_ms = self._smooth(self.find_ms, (time.perf_counter() - started) * 1000)
        if raw is None:
            return []
        faces: list[Face] = []
        for row in raw:
            fx, fy, fw, fh = (int(v) for v in row[:4])
            if fw < min_size or fh < min_size:
                continue
            faces.append(Face(
                x=fx, y=fy, w=fw, h=fh,
                confidence=float(row[-1]),
                landmarks=row[4:14].reshape(5, 2).astype(np.float32),
                raw=row,
            ))
        faces.sort(key=lambda f: f.area, reverse=True)
        return faces

    def aligned_crop(self, frame: np.ndarray, face: Face) -> np.ndarray:
        """The face warped upright to SFace's 112x112 pose (BGR)."""
        return self._recognizer.alignCrop(frame, face.raw)

    def embed(self, frame: np.ndarray, face: Face) -> np.ndarray:
        """Align, embed, L2-normalise. Cosine similarity is then a dot product.
        May raise cv2.error (for example a face cut off by the picture edge)."""
        aligned = self._recognizer.alignCrop(frame, face.raw)
        started = time.perf_counter()
        if self.backend == "cpu":
            feature = self._recognizer.feature(aligned)
        else:
            feature = self._gpu[self.backend].feature(aligned)
        self.name_ms = self._smooth(self.name_ms, (time.perf_counter() - started) * 1000)
        vector = np.asarray(feature, dtype=np.float32).flatten()
        norm = np.linalg.norm(vector)
        return vector / norm if norm > 0 else vector


def size_status(face: Face) -> str:
    """Size rule on the smaller side. With --vg-sizes it is VisionGuard's: <50 too far,
    50-79 too small, 80+ nameable. By default every face that is drawn can be named."""
    px = face.size_px
    if px < min(FAR_FACE_PIXELS, NAME_MIN_PIXELS):
        return "too_far"
    if px < NAME_MIN_PIXELS:
        return "too_small"
    return "nameable"


def quality_score(face_pixels: int, confidence: float) -> float:
    """0-100. Copy of identity/enrolment.py: size counts 55 %, detector confidence 45 %."""
    span = max(1, GOOD_FACE_PIXELS - MIN_FACE_PIXELS)
    size = 0.30 + 0.70 * min(1.0, max(0.0, (face_pixels - MIN_FACE_PIXELS) / span))
    return round(100.0 * (0.55 * size + 0.45 * min(1.0, max(0.0, confidence))), 1)


def head_pose(face: Face) -> tuple[float, float, float]:
    """(yaw_ratio, yaw_deg, pitch_ratio) from the five landmarks. ESTIMATES.

    Uses the unmirrored landmarks. yaw_ratio is VisionGuard's describe_angle
    number: (nose_x - eye_mid_x) / eye distance. Positive = nose toward the
    image's right = the person turned to THEIR OWN left. pitch_ratio is how far
    down the eye-to-mouth line the nose sits; it falls as the head tips up.
    The ratios are returned as numbers; turning pitch_ratio into degrees needs
    the front photo's ratio as a baseline (pitch_degrees).
    """
    lm = np.asarray(face.landmarks, dtype=np.float32)
    eye_a, eye_b, nose = lm[0], lm[1], lm[2]
    mouth_mid = (lm[3] + lm[4]) / 2.0
    eye_mid = (eye_a + eye_b) / 2.0

    eye_distance = abs(float(eye_b[0] - eye_a[0]))
    if eye_distance < 1.0:
        yaw_ratio = 0.0
    else:
        yaw_ratio = float((nose[0] - eye_mid[0]) / eye_distance)
    yaw_deg = math.degrees(math.atan(yaw_ratio / YAW_DEPTH))

    eye_to_mouth = float(mouth_mid[1] - eye_mid[1])
    if eye_to_mouth < 1.0:
        pitch_ratio = 0.5
    else:
        pitch_ratio = float((nose[1] - eye_mid[1]) / eye_to_mouth)
    return yaw_ratio, yaw_deg, pitch_ratio


def pitch_degrees(pitch_ratio: float, baseline: float) -> float:
    """Degrees up (+) or down (-) relative to the front photo's pitch_ratio."""
    return -math.degrees(math.atan((pitch_ratio - baseline) / PITCH_DEPTH))


def _grey(crop: np.ndarray) -> np.ndarray:
    if crop.ndim == 3:
        return cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return crop


# Sharpness and brightness are EXTRA checks, not in VisionGuard.
def sharpness(crop: np.ndarray) -> float:
    """Variance of the Laplacian of the grey crop. Higher = sharper."""
    return float(cv2.Laplacian(_grey(crop), cv2.CV_64F).var())


def brightness(crop: np.ndarray) -> float:
    """Mean grey level, 0-255."""
    return float(_grey(crop).mean())


def slugify(name: str) -> str:
    """'Mohamed Fouad' -> 'mohamed-fouad'. Folder-safe; empty -> 'person'.

    (VisionGuard's own ids carry a 'p-' prefix; this app uses the bare slug as
    the folder name.)
    """
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if slug in _WINDOWS_RESERVED:     # Windows refuses folders called "con", "nul", "com1"...
        slug += "-person"
    return slug or "person"


_WINDOWS_RESERVED = {"con", "prn", "aux", "nul",
                     *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def is_evidence(match: MatchResult, face_px: int) -> bool:
    """One frame counts only if it clears all three bars (events/anchors.py).

    Below the bar is not weak evidence, it is none: it is ignored.
    """
    return (
        match.slug is not None
        and match.score >= MATCH_SCORE
        and match.margin >= MATCH_MARGIN
        and face_px >= NAME_MIN_PIXELS
    )


# ---------------------------------------------------------------------------
# The gallery: gallery/<slug>/ folders on disk.
# ---------------------------------------------------------------------------
class Gallery:
    """Enrolled people, their five face vectors, and matching against them."""

    def __init__(self, folder: Path = GALLERY_DIR) -> None:
        self.folder = Path(folder)
        self.people: list[Person] = []
        self.warnings: list[str] = []
        self._matrix = np.zeros((0, SFACE_DIMENSIONS), dtype=np.float32)
        self._owners: list[str] = []
        self.reload()

    # -- loading ------------------------------------------------------------
    def reload(self) -> None:
        self.people = []
        self.warnings = []
        owners: list[str] = []
        rows: list[np.ndarray] = []
        if self.folder.is_dir():
            for sub in sorted(self.folder.iterdir()):
                if not sub.is_dir() or sub.name.startswith("."):
                    continue
                person = self._load_one(sub)
                if person is None:
                    continue
                self.people.append(person)
                for vec in person.embeddings:
                    rows.append(vec)
                    owners.append(person.slug)
        self.people.sort(key=lambda p: p.name.lower())
        if rows:
            self._matrix = np.vstack(rows).astype(np.float32)
        else:
            self._matrix = np.zeros((0, SFACE_DIMENSIONS), dtype=np.float32)
        self._owners = owners

    def _load_one(self, sub: Path) -> Person | None:
        try:
            info = json.loads((sub / "person.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.warnings.append(f"{sub.name}: skipped, person.json is missing or broken")
            return None
        if not isinstance(info, dict):
            self.warnings.append(f"{sub.name}: skipped, person.json is broken")
            return None
        if info.get("model") != SFACE_MODEL_NAME:
            self.warnings.append(
                f"{sub.name}: skipped, made with another face model "
                f"({info.get('model')!r}); vectors from different models cannot be compared"
            )
            return None
        try:
            emb = np.load(sub / "embeddings.npy", allow_pickle=False)
        except (OSError, ValueError):
            self.warnings.append(f"{sub.name}: skipped, embeddings.npy is missing or broken")
            return None
        if emb.ndim != 2 or emb.shape[1] != SFACE_DIMENSIONS or emb.shape[0] < 1:
            self.warnings.append(f"{sub.name}: skipped, embeddings have the wrong shape {emb.shape}")
            return None
        emb = emb.astype(np.float32)
        if not np.all(np.isfinite(emb)):
            self.warnings.append(f"{sub.name}: skipped, its face vectors hold broken numbers (NaN or infinity)")
            return None
        norms = np.linalg.norm(emb, axis=1, keepdims=True)
        if np.any(norms == 0):
            self.warnings.append(f"{sub.name}: skipped, one of its face vectors is all zeros")
            return None
        emb = emb / norms
        name = str(info.get("name") or sub.name)
        return Person(slug=sub.name, name=name, folder=sub, embeddings=emb, info=info)

    # -- matching -----------------------------------------------------------
    def match(self, embedding: np.ndarray) -> MatchResult:
        """Each person's best cosine, ranked. runner_up = 2nd person's best, 0.0 with one person.

        The best candidate is reported even when it is weak; whether it counts
        is decided by is_evidence() and the Confirmer.
        """
        if self._matrix.shape[0] == 0:
            return MatchResult(None, None, 0.0, 0.0)
        query = np.asarray(embedding, dtype=np.float32).flatten()
        if query.shape[0] != self._matrix.shape[1]:
            return MatchResult(None, None, 0.0, 0.0)
        scores = self._matrix @ query
        best: dict[str, float] = {}
        for owner, score in zip(self._owners, scores):
            value = float(score)
            if value > best.get(owner, -1.0):
                best[owner] = value
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        top_slug, top_score = ranked[0]
        runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
        name = next((p.name for p in self.people if p.slug == top_slug), top_slug)
        return MatchResult(top_slug, name, top_score, runner_up)

    def exists(self, name: str) -> bool:
        return self.person_for(name) is not None

    def person_for(self, name: str) -> Person | None:
        """The stored person a save under this name would replace, or None."""
        slug = slugify(name)
        return next((p for p in self.people if p.slug == slug), None)

    # -- writing ------------------------------------------------------------
    def save(self, name: str, photos: dict[str, SlotPhoto]) -> Person:
        """Write gallery/<slug>/ (replacing one that exists), then reload.

        Everything is written to a hidden temp folder first and renamed into
        place, so a crash never leaves half a person.
        """
        auto = bool(photos) and all(k.startswith("auto-") for k in photos)
        missing = [] if auto else [p for p in POSES if photos.get(p) is None]
        if missing:
            raise ValueError("Cannot save: missing photos for " + ", ".join(missing))
        name = name.strip() or "person"
        slug = slugify(name)
        self.folder.mkdir(parents=True, exist_ok=True)
        final = self.folder / slug
        tmp = self.folder / f".tmp-{slug}-{int(time.time() * 1000)}"
        backup = self.folder / f".old-{slug}-{int(time.time() * 1000)}"
        tmp.mkdir()
        try:
            entries = []
            vectors = []
            for pose in (list(photos) if auto else POSES):
                ph = photos[pose]
                ok, buf = cv2.imencode(".jpg", ph.frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                if not ok:
                    raise OSError(f"Could not encode the {pose} photo")
                (tmp / f"{pose}.jpg").write_bytes(buf.tobytes())
                vec = np.asarray(ph.embedding, dtype=np.float32).flatten()
                vectors.append(vec)
                entries.append({
                    "pose": pose,
                    "file": f"{pose}.jpg",
                    "quality": float(ph.quality),
                    "yaw_deg": round(float(ph.yaw_deg), 1),
                    "pitch_deg": round(float(ph.pitch_deg), 1),
                    "face_px": int(ph.face_px),
                    "confidence": round(float(ph.confidence), 4),
                    "sharpness": round(float(ph.sharpness), 1),
                    "brightness": round(float(ph.brightness), 1),
                })
            np.save(tmp / "embeddings.npy", np.vstack(vectors).astype(np.float32))
            info = {
                "name": name,
                "slug": slug,
                "model": SFACE_MODEL_NAME,
                "created": datetime.now().isoformat(timespec="seconds"),
                "photos": entries,
            }
            (tmp / "person.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
            had_old = final.exists()
            if had_old:
                final.rename(backup)
            try:
                tmp.rename(final)
            except OSError:
                if had_old:
                    backup.rename(final)
                raise
            if had_old:
                shutil.rmtree(backup, ignore_errors=True)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        self.reload()
        for person in self.people:
            if person.slug == slug:
                return person
        raise OSError(f"Saved {name} but could not load it back: " + "; ".join(self.warnings))

    def delete(self, slug: str) -> bool:
        """Remove gallery/<slug>/ and reload. False when there was no such person."""
        if not slug or slug != Path(slug).name or slug.startswith("."):
            return False
        target = self.folder / slug
        if not target.is_dir():
            return False
        shutil.rmtree(target)
        self.reload()
        return True


# ---------------------------------------------------------------------------
# The "make sure" rule (events/anchors.py): 3 separate looks over >= 1.5 s,
# here all inside the last CONFIRM_WINDOW_SECONDS.
# ---------------------------------------------------------------------------
class _Run:
    __slots__ = ("last_at", "look_started_at", "starts")

    def __init__(self, t: float) -> None:
        self.last_at = t
        self.look_started_at = t
        self.starts: list[float] = [t]


class Confirmer:
    """Counts separate looks at each person. A name needs CONFIRM_LOOKS looks
    spread over at least CONFIRM_SECONDS, all inside the last
    CONFIRM_WINDOW_SECONDS.

    The look rules are VisionGuard's: frames closer than LOOK_GAP_SECONDS to the
    START of a look are the same look (measured from the look's start, never
    from the last frame, or a steady stream of frames would fold forever).
    Frames that are not evidence are ignored. A run with no evidence for
    RUN_GAP_SECONDS is forgotten.

    STRICTER than VisionGuard, on purpose (owner decision: be sure before
    naming). VisionGuard keeps a confirmed run for up to 30 s, so one lucky
    frame far away would be named at once after a close-up. Here the looks are
    counted only inside the last CONFIRM_WINDOW_SECONDS, so a name has to be
    earned again at every distance.
    """

    def __init__(self) -> None:
        self._runs: dict[str, _Run] = {}

    @staticmethod
    def _state_of(run: _Run) -> ConfirmState:
        edge = run.last_at - CONFIRM_WINDOW_SECONDS
        recent = [s for s in run.starts if s >= edge]
        if not recent:
            return ConfirmState(looks=0, span=0.0, confirmed=False)
        span = run.last_at - recent[0]
        return ConfirmState(
            looks=len(recent),
            span=span,
            confirmed=len(recent) >= CONFIRM_LOOKS and span >= CONFIRM_SECONDS,
        )

    def offer(self, slug: str, score: float, runner_up: float, face_px: int, t: float) -> ConfirmState | None:
        """None when this frame is not evidence; else the run's state after it."""
        # Forget stale runs first, against this offer's time (as VisionGuard does).
        for key in [k for k, r in self._runs.items() if t - r.last_at > RUN_GAP_SECONDS]:
            del self._runs[key]

        if not (score >= MATCH_SCORE and (score - runner_up) >= MATCH_MARGIN
                and face_px >= NAME_MIN_PIXELS):
            return None

        run = self._runs.get(slug)
        if run is None:
            run = self._runs[slug] = _Run(t)
        elif t - run.look_started_at < LOOK_GAP_SECONDS:
            run.last_at = t
        else:
            run.starts.append(t)
            run.look_started_at = t
            run.last_at = t
        # Starts older than the window can never count again (time only moves on).
        old = t - CONFIRM_WINDOW_SECONDS - 1.0
        while run.starts and run.starts[0] < old:
            run.starts.pop(0)
        return self._state_of(run)

    def state(self, slug: str) -> ConfirmState | None:
        run = self._runs.get(slug)
        return self._state_of(run) if run is not None else None

    def forget(self, slug: str | None = None) -> None:
        if slug is None:
            self._runs.clear()
        else:
            self._runs.pop(slug, None)


# ---- enrolment ----



# ===========================================================================
# 20_enrolment.py - automatic five-pose enrolment
#
# One instruction at a time, chosen by priority; the best frame per pose slot
# is kept (VisionGuard quality_score); a photo too like another slot's photo
# (cosine > 0.92) is refused. It never stops on its own - only the caller ends
# it (all five filled -> done, or Esc in the app).
#
# Checks marked [extra] are NOT in VisionGuard's enrolment: movement, sharpness,
# light and picture-edge. They were added for this test (owner's choice).
# ===========================================================================

# Tip shown under the instruction after TIP_AFTER_SECONDS without progress.
_TIPS = {
    "light": "Try facing the window",
    "closer": "Sit about an arm's length from the laptop",
    "edge": "Move back until your whole head is well inside the picture",
    "several": "Ask others to step out of view",
    "still": "Pause for a second after each turn",
    "pose_front": "Look straight at the camera lens",
    "pose_side": "Turn your whole head, not just your eyes",
    "pose_tilt": "Move your chin, not just your eyes",
}
_TIP_STABLE_SECONDS = 1.5   # a new kind of instruction must last this long to restart the tip timer


def _pose_fits(pose: str, yaw: float, pitch: float, has_baseline: bool) -> bool:
    """Does (yaw, pitch) in degrees sit inside this slot's band?"""
    if pose == "front":
        return abs(yaw) <= FRONT_MAX_DEG and (not has_baseline or abs(pitch) <= FRONT_MAX_DEG)
    if pose == "left":
        return SIDE_MIN_DEG <= yaw <= SIDE_MAX_DEG and abs(pitch) <= SIDE_PITCH_MAX_DEG
    if pose == "right":
        return -SIDE_MAX_DEG <= yaw <= -SIDE_MIN_DEG and abs(pitch) <= SIDE_PITCH_MAX_DEG
    if pose == "up":
        return TILT_MIN_DEG <= pitch <= TILT_MAX_DEG and abs(yaw) <= TILT_YAW_MAX_DEG
    if pose == "down":
        return -TILT_MAX_DEG <= pitch <= -TILT_MIN_DEG and abs(yaw) <= TILT_YAW_MAX_DEG
    return False


def _pose_guidance(pose: str, yaw: float, pitch: float, has_baseline: bool) -> str | None:
    """What to tell the person to reach `pose`; None when already inside its band.
    The main axis is corrected first, then the other one."""
    if pose == "front":
        if abs(yaw) > FRONT_MAX_DEG:
            return "Face the camera"
        if has_baseline and abs(pitch) > FRONT_MAX_DEG:
            return "Keep your chin level"
    elif pose == "left":
        if yaw < SIDE_MIN_DEG:
            return "Turn a little to the left"
        if yaw > SIDE_MAX_DEG:
            return "Turn back a little"
        if abs(pitch) > SIDE_PITCH_MAX_DEG:
            return "Keep your chin level"
    elif pose == "right":
        if yaw > -SIDE_MIN_DEG:
            return "Turn a little to the right"
        if yaw < -SIDE_MAX_DEG:
            return "Turn back a little"
        if abs(pitch) > SIDE_PITCH_MAX_DEG:
            return "Keep your chin level"
    elif pose == "up":
        if pitch < TILT_MIN_DEG:
            return "Look slightly up"
        if pitch > TILT_MAX_DEG:
            return "Turn back a little"
        if abs(yaw) > TILT_YAW_MAX_DEG:
            return "Keep facing forward"
    elif pose == "down":
        if pitch > -TILT_MIN_DEG:
            return "Look slightly down"
        if pitch < -TILT_MAX_DEG:
            return "Turn back a little"
        if abs(yaw) > TILT_YAW_MAX_DEG:
            return "Keep facing forward"
    return None


_FURTHER = {
    "front": "Face the camera",
    "left": "Turn a little further to the left",
    "right": "Turn a little further to the right",
    "up": "Look a little further up",
    "down": "Look a little further down",
}


class EnrolmentSession:
    """Feed it one frame at a time with `update`; it returns what to show.

    `fitted_now` (extra, for the app): the pose slot that was filled or improved
    by the latest update, else None - the box turns green on it.
    """

    def __init__(self, engine: "FaceEngine"):
        self.engine = engine
        self.slots: dict[str, SlotPhoto | None] = {p: None for p in POSES}
        self.pitch_baseline: float | None = None
        self.fitted_now: str | None = None
        self._prev_center: tuple[float, float] | None = None
        # Tip timing: restarts on progress, or when the kind of instruction changes
        # and stays changed (so a flickering instruction cannot hide the tip).
        self._kind: str | None = None
        self._kind_since: float | None = None
        self._cand_kind: str | None = None
        self._cand_since: float | None = None
        self._progress_t: float | None = None

    @property
    def filled_count(self) -> int:
        return sum(1 for p in POSES if self.slots[p] is not None)

    @property
    def done(self) -> bool:
        return self.filled_count == len(POSES)

    # ------------------------------------------------------------------
    def update(self, frame: np.ndarray, faces: list[Face], t: float) -> EnrolFeedback:
        self.fitted_now = None
        instruction, kind, detail = self._decide(frame, faces, t)
        tip = self._tip_for(kind, t)
        filled = {p: self.slots[p] is not None for p in POSES}
        return EnrolFeedback(
            instruction=instruction,
            tip=tip,
            target_index=0 if faces else None,
            filled=filled,
            done=self.done,
            detail=detail,
        )

    # ------------------------------------------------------------------
    def _next_empty(self) -> str | None:
        for p in POSES:
            if self.slots[p] is None:
                return p
        return None

    def _decide(self, frame: np.ndarray, faces: list[Face], t: float) -> tuple[str, str, str]:
        """Returns (instruction, tip kind, detail). May fill a slot."""
        fh, fw = frame.shape[:2]

        # 1. nobody / several people
        if not faces:
            self._prev_center = None
            return ("All five photos taken" if self.done else "Stand in front of the camera"), "none", ""
        if sum(1 for f in faces if f.size_px >= MIN_FACE_PIXELS) >= 2:
            self._prev_center = None
            return "One person at a time", "several", ""

        f = faces[0]
        prev = self._prev_center
        self._prev_center = f.center

        # 2. size and picture edge
        # NOT VisionGuard (owner, 14 Dec 2026: "so I can go far and enrol"): enrolment takes
        # faces as small as the live view names them. With --vg-sizes it is 80 px again.
        if f.size_px < NAME_MIN_PIXELS:
            return "Come closer", "closer", f"face {f.size_px} px, needs {NAME_MIN_PIXELS} px"
        mx, my = EDGE_MARGIN * fw, EDGE_MARGIN * fh
        if (f.x <= mx or f.y <= my or f.x + f.w >= fw - mx or f.y + f.h >= fh - my  # [extra] edge check
                or f.h > TOO_CLOSE_FRACTION * fh):                                   # [extra] too close
            return "Step back a little", "edge", ""
        try:
            crop = self.engine.aligned_crop(frame, f)
        except Exception:                       # "cut off" in VisionGuard
            return "Step back a little", "edge", ""
        sharp = float(sharpness(crop))
        light = float(brightness(crop))

        # pose numbers (unmirrored landmarks)
        yaw_ratio, yaw, pitch_ratio = head_pose(f)
        has_base = self.pitch_baseline is not None
        pitch = pitch_degrees(pitch_ratio, self.pitch_baseline) if has_base else 0.0
        detail = (f"yaw {yaw:+.0f} deg, pitch {pitch:+.0f} deg, " if has_base
                  else f"yaw {yaw:+.0f} deg, pitch --, ") + f"sharp {sharp:.0f}, light {light:.0f}"

        # 3. [extra] movement and sharpness
        # A small face jitters a pixel or two even when still, hence the 3 px floor. A far face is
        # always soft (it is enlarged to 112 px: 34 px faces measure ~19), so blur is only
        # judged from 80 px up; movement still catches a moving far face.
        moved = prev is not None and math.hypot(f.center[0] - prev[0], f.center[1] - prev[1]) > max(MOVE_MAX * f.w, 3.0)
        if moved or (sharp < SHARPNESS_MIN and f.size_px >= MIN_FACE_PIXELS):
            return "Hold still", "still", detail

        # 4/5. pose, light, capture
        next_empty = self._next_empty()
        light_bad = light < BRIGHTNESS_MIN or f.confidence < MIN_CONFIDENCE   # light: [extra]; confidence: VisionGuard "unclear"

        fit: str | None = None
        if has_base or self.slots["front"] is None:
            # front first: until the front photo exists, only the front slot can match
            candidates = POSES if self.slots["front"] is not None else ("front",)
            for p in candidates:
                if _pose_fits(p, yaw, pitch, has_base):
                    fit = p
                    break

        sim_rejected = False
        if fit is not None and not light_bad:
            sim_rejected, fitted, cut_off = self._try_capture(frame, f, fit, yaw, pitch, pitch_ratio,
                                                              sharp, light, crop)
            if cut_off:
                return "Step back a little", "edge", detail
            if fitted:
                self.fitted_now = fit
                self._progress_t = t
            if sim_rejected and fit != next_empty:
                sim_rejected = False        # only matters for the slot being asked for

        next_empty = self._next_empty()
        if next_empty is None:
            return "All five photos taken", "none", detail

        # the pose guidance is relative to the baseline that may have just been set
        has_base = self.pitch_baseline is not None
        if has_base:
            pitch = pitch_degrees(pitch_ratio, self.pitch_baseline)
        guide = _pose_guidance(next_empty, yaw, pitch, has_base)
        if guide is not None:
            return guide, self._pose_kind(next_empty), detail
        if sim_rejected:
            return _FURTHER[next_empty], self._pose_kind(next_empty), detail
        if light_bad:
            return "More light on your face", "light", detail
        # In the band for the next slot and nothing blocks: it is being taken now.
        return "Hold it there", self._pose_kind(next_empty), detail

    @staticmethod
    def _pose_kind(pose: str) -> str:
        return {"front": "pose_front", "left": "pose_side", "right": "pose_side"}.get(pose, "pose_tilt")

    # ------------------------------------------------------------------
    def _try_capture(self, frame, f: Face, pose: str, yaw: float, pitch: float, pitch_ratio: float,
                     sharp: float, light: float, crop: np.ndarray) -> tuple[bool, bool, bool]:
        """Keep this frame for `pose` if it beats what the slot holds and is not too
        like another slot's photo. Returns (rejected_as_too_similar, kept, cut_off)."""
        quality = quality_score(f.size_px, f.confidence)
        held = self.slots[pose]
        if held is not None:
            if quality < held.quality or (quality == held.quality and sharp <= held.sharpness):
                return False, False, False  # no better: do not even embed
        try:
            emb = self.engine.embed(frame, f)
        except Exception:
            return False, False, True       # "cut off"
        for other in POSES:
            if other == pose:
                continue
            ph = self.slots[other]
            if ph is not None and float(np.dot(emb, ph.embedding)) > TOO_SIMILAR:
                return True, False, False
        if pose == "front" and self.pitch_baseline is None:
            self.pitch_baseline = pitch_ratio       # kept from the FIRST front photo
            pitch = 0.0
        fh, fw = frame.shape[:2]
        pad = int(0.2 * max(f.w, f.h))
        x0, y0 = max(0, f.x - pad), max(0, f.y - pad)
        x1, y1 = min(fw, f.x + f.w + pad), min(fh, f.y + f.h + pad)
        self.slots[pose] = SlotPhoto(
            pose=pose, frame=frame.copy(), face=f, embedding=emb, quality=quality,
            yaw_deg=float(yaw), pitch_deg=float(pitch), face_px=int(f.size_px),
            confidence=float(f.confidence), sharpness=float(sharp), brightness=float(light),
            thumb=frame[y0:y1, x0:x1].copy(),
        )
        return False, True, False

    # ------------------------------------------------------------------
    def _tip_for(self, kind: str, t: float) -> str | None:
        """Tip text once the same kind of instruction has run TIP_AFTER_SECONDS without a new photo."""
        if self._kind is None:
            self._kind, self._kind_since = kind, t
        elif kind != self._kind:
            if self._cand_kind != kind:
                self._cand_kind, self._cand_since = kind, t
            elif t - self._cand_since >= _TIP_STABLE_SECONDS:
                self._kind, self._kind_since = kind, self._cand_since
                self._cand_kind = None
        else:
            self._cand_kind = None
        start = self._kind_since
        if self._progress_t is not None and self._progress_t > start:
            start = self._progress_t
        if t - start >= TIP_AFTER_SECONDS:
            return _TIPS.get(self._kind)
        return None


# ---- ui ----



# ===========================================================================
# 30_ui.py - everything drawn on screen. Pure drawing + hit testing: no
# camera, no models, no files. OpenCV's Hershey fonts are ASCII only, so
# every string goes through _ui_ascii() and check marks / arrows are lines.
# ===========================================================================
_FS = cv2.FONT_HERSHEY_SIMPLEX
_FD = cv2.FONT_HERSHEY_DUPLEX
_AA = cv2.LINE_AA

_UI_VIDEO_BG = (18, 18, 18)
_UI_SCREEN_BG = (26, 26, 26)
_UI_BTN_BG = (66, 66, 66)
_UI_BTN_EDGE = (110, 110, 110)
_UI_BTN_GREEN = (52, 124, 52)
_UI_CARD_BG = (44, 44, 44)
_UI_LIGHT = (225, 225, 225)


# ===========================================================================
# Auto enrolment (owner, 14 Dec 2026): a worker presses one button while the
# visitor stands at reception; for a time window the app quietly keeps every
# clear look of the biggest face, then picks the most varied ones. No
# instructions, no sounds - the visitor does not have to do anything.
# NOT in VisionGuard.
# ===========================================================================
AUTO_SECONDS = 30               # default window; [ and ] change it, --auto-seconds sets it
AUTO_MAX_PHOTOS = 10            # most varied looks kept
AUTO_MIN_PHOTOS = 3             # a still person gives near-identical looks: top up to this many
AUTO_SAMPLE_SECONDS = 0.1       # at most 10 looks a second are considered
AUTO_MAX_CANDIDATES = 400       # memory bound (face crops only, never full frames)
AUTO_MAX_YAW = 40.0             # a face turned further than this is not used
AUTO_SAME_PERSON = 0.40         # a look this unlike the others is another person
AUTO_TWO_PEOPLE = 0.80          # second face at least 80 % of the biggest = unsure who to watch


class AutoEnrolment:
    """Collects candidate looks during the window; `finish()` picks the photos."""

    def __init__(self, engine: "FaceEngine", start: float, seconds: float):
        self.engine = engine
        self.start, self.end = start, start + seconds
        self.candidates: list[SlotPhoto] = []
        self.slots: dict[str, SlotPhoto | None] = {}      # filled by finish()
        self.rejected_other = 0
        self.distinct = 0
        self.last_reason = "Waiting for a face"
        self.last_kept_at = -1.0
        self._prev_center: tuple[float, float] | None = None
        self._last_sample = -1.0
        self._sum: np.ndarray | None = None

    def seconds_left(self, t: float) -> float:
        return max(0.0, self.end - t)

    def update(self, frame: np.ndarray, faces: list[Face], t: float) -> None:
        """Consider the biggest face in this frame as a candidate look."""
        if not faces:
            self._prev_center = None
            self.last_reason = "No face"
            return
        f = faces[0]
        prev, self._prev_center = self._prev_center, f.center
        if len(faces) > 1 and faces[1].size_px >= AUTO_TWO_PEOPLE * f.size_px:
            self.last_reason = "Two faces the same size - unsure who"
            return
        if t - self._last_sample < AUTO_SAMPLE_SECONDS or len(self.candidates) >= AUTO_MAX_CANDIDATES:
            return
        fh, fw = frame.shape[:2]
        mx, my = EDGE_MARGIN * fw, EDGE_MARGIN * fh
        if f.size_px < NAME_MIN_PIXELS:
            self.last_reason = "Face too small"
            return
        if f.confidence < MIN_CONFIDENCE:
            self.last_reason = "Face unclear"
            return
        if f.x <= mx or f.y <= my or f.x + f.w >= fw - mx or f.y + f.h >= fh - my or f.h > TOO_CLOSE_FRACTION * fh:
            self.last_reason = "Face cut off by the picture edge"
            return
        if prev is not None and math.hypot(f.center[0] - prev[0], f.center[1] - prev[1]) > max(MOVE_MAX * f.w, 3.0):
            self.last_reason = "Moving"
            return
        _, yaw, _ = head_pose(f)
        if abs(yaw) > AUTO_MAX_YAW:
            self.last_reason = "Face turned too far"
            return
        try:
            crop = self.engine.aligned_crop(frame, f)
            emb = self.engine.embed(frame, f)
        except Exception:
            self.last_reason = "Face cut off"
            return
        sharp, light = float(sharpness(crop)), float(brightness(crop))
        if light < BRIGHTNESS_MIN:
            self.last_reason = "Too dark"
            return
        if sharp < SHARPNESS_MIN and f.size_px >= MIN_FACE_PIXELS:
            self.last_reason = "Blurred"
            return
        if self._sum is not None:
            mean = self._sum / (np.linalg.norm(self._sum) or 1.0)
            if float(np.dot(emb, mean)) < AUTO_SAME_PERSON:
                self.rejected_other += 1
                self.last_reason = "Looks like another person - not used"
                return
        self._sum = emb.copy() if self._sum is None else self._sum + emb
        self._last_sample = t
        pad = int(0.5 * max(f.w, f.h))
        x0, y0 = max(0, f.x - pad), max(0, f.y - pad)
        x1, y1 = min(fw, f.x + f.w + pad), min(fh, f.y + f.h + pad)
        crop_photo = frame[y0:y1, x0:x1].copy()
        self.candidates.append(SlotPhoto(
            pose="", frame=crop_photo, face=f, embedding=emb,
            quality=quality_score(f.size_px, f.confidence), yaw_deg=float(yaw), pitch_deg=0.0,
            face_px=int(f.size_px), confidence=float(f.confidence), sharpness=sharp,
            brightness=light, thumb=crop_photo))
        self.last_kept_at = t
        self.last_reason = "Taking looks"

    def finish(self) -> bool:
        """Pick up to AUTO_MAX_PHOTOS looks: the best one first, then each time the look
        most unlike those already picked (never one over TOO_SIMILAR to a picked one,
        VisionGuard's "too similar" rule). Someone standing still gives looks that are
        nearly the same, so if fewer than AUTO_MIN_PHOTOS differ enough, the best of the
        rest are added (a repeat does no harm: matching takes each person's best score).
        True when at least one clear look was taken."""
        pool = sorted(self.candidates, key=lambda c: (c.quality, c.sharpness), reverse=True)
        picked: list[SlotPhoto] = []
        if pool:
            picked.append(pool.pop(0))
        while pool and len(picked) < AUTO_MAX_PHOTOS:
            best_i, best_sim = None, None
            for i, c in enumerate(pool):
                sim = max(float(np.dot(c.embedding, q.embedding)) for q in picked)
                if sim > TOO_SIMILAR:
                    continue
                if best_sim is None or sim < best_sim:
                    best_i, best_sim = i, sim
            if best_i is None:
                break
            picked.append(pool.pop(best_i))
        self.distinct = len(picked)
        while pool and len(picked) < AUTO_MIN_PHOTOS:
            picked.append(pool.pop(0))              # pool is still best-quality first
        self.slots = {}
        for i, ph in enumerate(picked, 1):
            ph.pose = f"auto-{i:02d}"
            self.slots[ph.pose] = ph
        return len(picked) >= 1


_UI_BUTTONS = (
    ("enrol", "Enrol a person (E)"),
    ("auto", "Auto enrol (A)"),
    ("calibrate", "Calibrate (C)"),
    ("snapshot", "Snapshot (S)"),
    ("delete", "Delete a person (D)"),
    ("engine", "CPU / GPU (G)"),
    ("quit", "Quit (Q)"),
)

_UI_SLOT_HELP = {
    "front": "Look straight at the camera",
    "left": "Turn your head to your left",
    "right": "Turn your head to your right",
    "up": "Tilt your head up a little",
    "down": "Tilt your head down a little",
}


def _ui_ascii(text) -> str:
    """Make any text safe for the Hershey fonts (printable ASCII only)."""
    s = str(text)
    for a, b in (("°", " deg"), ("–", "-"), ("—", "-"), ("’", "'"),
                 ("‘", "'"), ("“", '"'), ("”", '"'), ("…", "..."),
                 ("×", "x"), ("✓", ""), ("→", "->")):
        s = s.replace(a, b)
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in s)


def _ui_width(text: str, font, scale: float, th: int) -> int:
    return cv2.getTextSize(_ui_ascii(text), font, scale, th)[0][0]


def _ui_text(img, text, org, scale, color, th=1, font=_FS, shadow=False) -> None:
    s = _ui_ascii(text)
    if not s:
        return
    if shadow:
        cv2.putText(img, s, (org[0] + 2, org[1] + 2), font, scale, BLACK, th + 1, _AA)
    cv2.putText(img, s, (int(org[0]), int(org[1])), font, scale, color, th, _AA)


def _ui_text_centered(img, text, cx, y, scale, color, th=1, font=_FS, shadow=False) -> None:
    w = _ui_width(text, font, scale, th)
    _ui_text(img, text, (cx - w // 2, y), scale, color, th, font, shadow)


def _ui_fit(text, font, scale, th, max_w, min_scale=0.4) -> float:
    """Largest scale (down to min_scale) at which `text` fits in max_w pixels."""
    while scale > min_scale and _ui_width(text, font, scale, th) > max_w:
        scale -= 0.05
    return max(scale, min_scale)


def _ui_ellipsize(text, font, scale, th, max_w) -> str:
    """Cut `text` with "..." so it fits max_w pixels at the given size."""
    s = _ui_ascii(text)
    if _ui_width(s, font, scale, th) <= max_w:
        return s
    while len(s) > 1 and _ui_width(s + "...", font, scale, th) > max_w:
        s = s[:-1]
    return s.rstrip() + "..."


def _ui_wrap(text, font, scale, th, max_w) -> list[str]:
    """Word-wrap `text`; a single over-long word is cut by characters."""
    words = _ui_ascii(text).split(" ")
    lines: list[str] = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if _ui_width(trial, font, scale, th) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        while word and _ui_width(word, font, scale, th) > max_w and len(word) > 1:
            k = len(word) - 1
            while k > 1 and _ui_width(word[:k], font, scale, th) > max_w:
                k -= 1
            lines.append(word[:k])
            word = word[k:]
        cur = word
    if cur or not lines:
        lines.append(cur)
    return lines


def _ui_rrect(img, x0, y0, x1, y1, r, color, th=-1) -> None:
    """Rounded rectangle covering x0..x1-1, y0..y1-1 (filled when th < 0)."""
    x1 -= 1
    y1 -= 1
    r = int(max(0, min(r, (x1 - x0) // 2, (y1 - y0) // 2)))
    if th < 0:
        cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), color, -1)
        cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), color, -1)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            cv2.circle(img, (cx, cy), r, color, -1, _AA)
        return
    cv2.line(img, (x0 + r, y0), (x1 - r, y0), color, th, _AA)
    cv2.line(img, (x0 + r, y1), (x1 - r, y1), color, th, _AA)
    cv2.line(img, (x0, y0 + r), (x0, y1 - r), color, th, _AA)
    cv2.line(img, (x1, y0 + r), (x1, y1 - r), color, th, _AA)
    for cx, cy, a0 in ((x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270),
                       (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90)):
        cv2.ellipse(img, (cx, cy), (r, r), 0, a0, a0 + 90, color, th, _AA)


def _ui_blend(img, x0, y0, x1, y1, color, alpha, r=0) -> None:
    """Semi-transparent (rounded) rectangle, clipped to the image."""
    h, w = img.shape[:2]
    cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    roi = img[cy0:cy1, cx0:cx1]
    ov = roi.copy()
    _ui_rrect(ov, x0 - cx0, y0 - cy0, x1 - cx0, y1 - cy0, r, color, -1)
    cv2.addWeighted(ov, alpha, roi, 1.0 - alpha, 0, dst=roi)


def _ui_check(img, cx, cy, size, color, th) -> None:
    pts = np.array([(cx - 0.50 * size, cy + 0.02 * size),
                    (cx - 0.14 * size, cy + 0.38 * size),
                    (cx + 0.52 * size, cy - 0.38 * size)], dtype=np.int32)
    cv2.polylines(img, [pts], False, color, th, _AA)


def _ui_arrow(img, cx, cy, direction, size, color, th) -> None:
    d = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}[direction]
    a = (int(cx - d[0] * size), int(cy - d[1] * size))
    b = (int(cx + d[0] * size), int(cy + d[1] * size))
    cv2.arrowedLine(img, a, b, color, th, _AA, 0, 0.45)


def _ui_text_color_on(bg) -> tuple:
    """Black or white, whichever reads better on the colour bg (BGR)."""
    lum = 0.114 * bg[0] + 0.587 * bg[1] + 0.299 * bg[2]
    return BLACK if lum > 120 else WHITE


class Screen:
    """Draws every screen of the app and answers 'what is under the mouse'."""

    def __init__(self, frame_w: int, frame_h: int, mirror: bool = True,
                 video_max: tuple[int, int] = (960, 720), panel_w: int = 340):
        self.frame_w = int(frame_w)
        self.frame_h = int(frame_h)
        self.mirror = bool(mirror)
        self.panel_w = int(panel_w)
        s = min(video_max[0] / max(1, self.frame_w), video_max[1] / max(1, self.frame_h))
        self.vw = max(1, int(round(self.frame_w * s)))
        self.vh = max(1, int(round(self.frame_h * s)))
        self.W = self.vw + self.panel_w
        self.H = max(self.vh, 640)
        self.vy = (self.H - self.vh) // 2          # video is centred up/down
        self.canvas_size: tuple[int, int] = (self.W, self.H)
        # Buttons live in the panel, bottom. Only active on the live screen.
        bw, bh, gap, margin = self.panel_w - 36, 44, 10, 18
        top = self.H - margin - (len(_UI_BUTTONS) * bh + (len(_UI_BUTTONS) - 1) * gap)
        self._buttons: dict[str, tuple[int, int, int, int]] = {}
        for i, (key, _label) in enumerate(_UI_BUTTONS):
            y0 = top + i * (bh + gap)
            self._buttons[key] = (self.vw + 18, y0, self.vw + 18 + bw, y0 + bh)
        self._buttons_top = top
        self._buttons_on = False
        self._items: list[tuple[int, int, int, int]] = []

    # ------------------------------------------------------------------ hit testing
    def button_at(self, x: int, y: int) -> str | None:
        if not self._buttons_on:
            return None
        for key, (x0, y0, x1, y1) in self._buttons.items():
            if x0 <= x < x1 and y0 <= y < y1:
                return key
        return None

    def list_item_at(self, x: int, y: int) -> int | None:
        for i, (x0, y0, x1, y1) in enumerate(self._items):
            if x0 <= x < x1 and y0 <= y < y1:
                return i
        return None

    # ------------------------------------------------------------------ building blocks
    def _canvas(self, with_panel: bool) -> np.ndarray:
        c = np.full((self.H, self.W, 3), _UI_SCREEN_BG, np.uint8)
        if with_panel:
            c[:, :self.vw] = _UI_VIDEO_BG
            c[:, self.vw:] = PANEL_BG
            cv2.line(c, (self.vw, 0), (self.vw, self.H), (70, 70, 70), 1)
        return c

    def _video(self, canvas, frame, boxes, dim: float = 0.0) -> np.ndarray:
        """Put the (mirrored) frame in the video area and draw boxes on it.
        Returns the video-area view; drawing on it can never leak into the panel."""
        view = canvas[self.vy:self.vy + self.vh, 0:self.vw]
        if frame is None:
            return view
        fh, fw = frame.shape[:2]
        interp = cv2.INTER_AREA if self.vw < fw else cv2.INTER_LINEAR
        img = cv2.resize(frame, (self.vw, self.vh), interpolation=interp)
        if self.mirror:
            img = cv2.flip(img, 1)
        if dim > 0:
            img = (img.astype(np.float32) * (1.0 - dim)).astype(np.uint8)
        view[:] = img
        sx, sy = self.vw / fw, self.vh / fh
        for b in boxes or []:
            self._box(view, b, fw, sx, sy)
        return view

    def _box(self, view, b: BoxView, fw: int, sx: float, sy: float) -> None:
        f = b.face
        x = (fw - f.x - f.w) if self.mirror else f.x          # mirror BEFORE scaling
        x0, y0 = int(round(x * sx)), int(round(f.y * sy))
        x1, y1 = x0 + max(2, int(round(f.w * sx))), y0 + max(2, int(round(f.h * sy)))
        col = b.color
        cv2.rectangle(view, (x0, y0), (x1, y1), col, max(1, int(b.thickness)), _AA)
        if x1 - x0 >= 40:                                      # the five landmarks
            for lx, ly in f.landmarks:
                px = (fw - lx) if self.mirror else lx
                cv2.circle(view, (int(round(px * sx)), int(round(ly * sy))), 2, col, -1, _AA)
        label = _ui_ascii(b.label)
        if not label:
            return
        scale, th = 0.6, 1
        scale = _ui_fit(label, _FS, scale, th, max(60, self.vw - 16), 0.4)
        tw, tgh = cv2.getTextSize(label, _FS, scale, th)[0]
        tag_h = tgh + 12
        tag_w = tw + 14
        tx0 = max(0, min(x0, self.vw - tag_w))
        ty0 = y0 - tag_h
        if ty0 < 0:                                            # no room above: below the box
            ty0 = y1
            if ty0 + tag_h > self.vh:                          # no room below either: inside
                ty0 = min(max(0, y0), self.vh - tag_h)
        cv2.rectangle(view, (tx0, ty0), (tx0 + tag_w, ty0 + tag_h), col, -1)
        cv2.putText(view, label, (tx0 + 7, ty0 + tag_h - 6), _FS, scale,
                    _ui_text_color_on(col), th, _AA)

    def _toast(self, view, message: str | None, lift: int = 0) -> None:
        if not message:
            return
        msg = _ui_ascii(message)
        scale = _ui_fit(msg, _FS, 0.75, 1, self.vw - 80, 0.45)
        lines = [msg]
        if _ui_width(msg, _FS, scale, 1) > self.vw - 80:
            lines = _ui_wrap(msg, _FS, scale, 1, self.vw - 80)[:2]
        lh = int(34 * scale / 0.75) + 2
        bw = min(self.vw - 24, max(_ui_width(t, _FS, scale, 1) for t in lines) + 44)
        bh = lh * len(lines) + 18
        x0 = (self.vw - bw) // 2
        y1 = self.vh - 16 - lift
        y0 = y1 - bh
        _ui_blend(view, x0, y0, x0 + bw, y1, (15, 15, 15), 0.85, 12)
        _ui_rrect(view, x0, y0, x0 + bw, y1, 12, (120, 120, 120), 1)
        for i, t in enumerate(lines):
            _ui_text_centered(view, t, self.vw // 2, y0 + 12 + lh * (i + 1) - 8, scale, WHITE, 1)

    def _button(self, canvas, key: str, label: str) -> None:
        x0, y0, x1, y1 = self._buttons[key]
        bg = _UI_BTN_GREEN if key == "enrol" else _UI_BTN_BG      # red is kept for "not recognised"
        _ui_rrect(canvas, x0, y0 + 2, x1, y1 + 2, 10, (14, 14, 14), -1)    # soft shadow
        _ui_rrect(canvas, x0, y0, x1, y1, 10, bg, -1)
        _ui_rrect(canvas, x0, y0, x1, y1, 10, _UI_BTN_EDGE, 1)
        scale = _ui_fit(label, _FS, 0.68, 1, x1 - x0 - 20, 0.45)
        _ui_text_centered(canvas, label, (x0 + x1) // 2, (y0 + y1) // 2 + int(8 * scale / 0.68),
                          scale, WHITE, 1)

    def _panel_text(self, canvas, lines, y_top: int, y_bottom: int) -> None:
        """Wrapped (text, colour) lines in the panel, shrinking until they fit.
        If they still do not fit, the text ends with a "..." line above y_bottom."""
        x = self.vw + 18
        maxw = self.panel_w - 36
        avail = y_bottom - y_top
        rows, lh, scale = [], 20, 0.42
        for scale in (0.62, 0.56, 0.5, 0.46, 0.42):
            rows = []
            lh = int(round(37 * scale))
            for item in lines:
                text, color = item[0], item[1]
                if not str(text).strip():
                    rows.append(("", color, 1, 0.0))
                    continue
                th = 2 if str(text).startswith("Status") else 1
                parts = _ui_wrap(text, _FS, scale, th, maxw)
                for j, part in enumerate(parts):
                    last = j == len(parts) - 1
                    # a bold or wrapped line gets some air under it
                    gap = (0.45 if th == 2 or len(parts) > 1 else 0.12) if last else 0.0
                    rows.append((part, color, th, gap))
            total = sum(lh // 2 if not r[0] else lh + int(lh * r[3]) for r in rows)
            if total <= avail:
                break
        else:
            kept, used = [], 0
            for r in rows:
                h = lh // 2 if not r[0] else lh + int(lh * r[3])
                if used + h + lh > avail:          # keep room for the "..." line
                    break
                kept.append(r)
                used += h
            rows = kept + [("...", DIM, 1, 0.0)]
        y = y_top
        for text, color, th, gap in rows:
            if not text:
                y += lh // 2
                continue
            y += lh
            _ui_text(canvas, text, (x, y - 6), scale, color, th)
            y += int(lh * gap)

    # ------------------------------------------------------------------ screens
    def render_live(self, frame, boxes: list[BoxView], panel: list[tuple[str, tuple]],
                    message: str | None) -> np.ndarray:
        self._buttons_on = True
        self._items = []
        c = self._canvas(True)
        view = self._video(c, frame, boxes)
        self._toast(view, message)
        self._panel_text(c, panel or [], 14, self._buttons_top - 8)
        for key, label in _UI_BUTTONS:
            self._button(c, key, label)
        return c

    def render_enrol(self, frame, boxes: list[BoxView], fb: EnrolFeedback,
                     slots: dict[str, SlotPhoto | None], message: str | None) -> np.ndarray:
        self._buttons_on = False
        self._items = []
        c = self._canvas(True)
        view = self._video(c, frame, boxes)
        self._banner(view, fb)
        detail = _ui_ascii(fb.detail) if fb.detail else ""
        self._toast(view, message, lift=34 if detail else 0)
        if detail:                       # the small numbers sit low-left, off the face
            dsc = _ui_fit(detail, _FS, 0.55, 1, self.vw - 40, 0.4)
            dw = _ui_width(detail, _FS, dsc, 1)
            _ui_blend(view, 8, self.vh - 34, 8 + dw + 20, self.vh - 8, (12, 12, 12), 0.7, 6)
            _ui_text(view, detail, (18, self.vh - 15), dsc, DIM, 1)
        self._slot_panel(c, fb, slots)
        return c

    def _banner(self, view, fb: EnrolFeedback) -> None:
        maxw = self.vw - 56
        text = _ui_ascii(fb.instruction)
        th = 2
        scale = 1.0
        lines = [text]
        for s in (1.5, 1.4, 1.3, 1.2, 1.1, 1.0):
            if _ui_width(text, _FD, s, th) <= maxw:
                scale = s
                break
        else:
            lines = _ui_wrap(text, _FD, 1.0, th, maxw)[:2]
        big_lh = int(48 * scale)
        tip = _ui_ascii(fb.tip) if fb.tip else ""
        tip_lines = _ui_wrap(tip, _FS, 0.68, 1, maxw)[:2] if tip else []
        h = 18 + big_lh * len(lines) + 30 * len(tip_lines) + 8
        stripe = GREEN if fb.done else AMBER
        _ui_blend(view, 0, 0, self.vw, h, (12, 12, 12), 0.68)
        cv2.rectangle(view, (0, 0), (8, h), stripe, -1)
        y = 12
        for ln in lines:
            y += big_lh
            _ui_text(view, ln, (28, y - 12), scale, GREEN if fb.done else WHITE, th, _FD)
        for ln in tip_lines:
            y += 30
            _ui_text(view, ln, (28, y - 6), 0.68, AMBER, 1)

    def _slot_panel(self, c, fb: EnrolFeedback, slots: dict) -> None:
        px = self.vw + 18
        n_done = sum(1 for p in POSES if slots.get(p) is not None or fb.filled.get(p))
        _ui_text(c, "Enrolment", (px, 40), 0.9, WHITE, 1, _FD)
        _ui_text(c, f"{n_done} of {len(POSES)} done", (px, 82), 1.0,
                 GREEN if n_done == len(POSES) else AMBER, 2, _FD)
        bar_x0, bar_x1 = px, self.vw + self.panel_w - 18
        _ui_rrect(c, bar_x0, 98, bar_x1, 110, 5, (70, 70, 70), -1)
        if n_done:
            fill = bar_x0 + int((bar_x1 - bar_x0) * n_done / len(POSES))
            _ui_rrect(c, bar_x0, 98, max(fill, bar_x0 + 10), 110, 5, GREEN, -1)
        nxt = next((p for p in POSES if slots.get(p) is None and not fb.filled.get(p)), None)
        top, bottom = 126, self.H - 56
        row_h = (bottom - top) // len(POSES)
        tile = min(72, row_h - 10)
        for i, pose in enumerate(POSES):
            y0 = top + i * row_h
            ty0 = y0 + (row_h - tile) // 2
            photo = slots.get(pose)
            filled = photo is not None or bool(fb.filled.get(pose))
            self._slot_tile(c, px, ty0, tile, pose, photo, filled, pose == nxt)
            tx = px + tile + 16
            _ui_text(c, POSE_LABELS[pose], (tx, ty0 + 28), 0.8, WHITE if filled or pose == nxt else DIM, 1, _FD)
            if filled:
                q = f"done - quality {int(round(photo.quality))}" if photo is not None else "done"
                _ui_text(c, q, (tx, ty0 + 54), 0.52, GREEN, 1)
            elif pose == nxt:
                _ui_text(c, "next", (tx, ty0 + 54), 0.55, AMBER, 1)
            else:
                _ui_text(c, "waiting", (tx, ty0 + 54), 0.52, DIM, 1)
        _ui_text_centered(c, "Esc cancels", self.vw + self.panel_w // 2, self.H - 20, 0.62, DIM, 1)

    def _slot_tile(self, c, x0, y0, size, pose, photo, filled, is_next) -> None:
        x1, y1 = x0 + size, y0 + size
        cx, cy = x0 + size // 2, y0 + size // 2
        if filled:
            _ui_rrect(c, x0, y0, x1, y1, 10, (46, 110, 46), -1)
            if photo is not None and photo.thumb is not None and photo.thumb.size:
                inner = size - 12
                th_, tw_ = photo.thumb.shape[:2]
                k = inner / max(th_, tw_)
                t = cv2.resize(photo.thumb, (max(1, int(tw_ * k)), max(1, int(th_ * k))),
                               interpolation=cv2.INTER_AREA)
                if self.mirror:
                    t = cv2.flip(t, 1)
                ox, oy = cx - t.shape[1] // 2, cy - t.shape[0] // 2
                c[oy:oy + t.shape[0], ox:ox + t.shape[1]] = t
            _ui_rrect(c, x0, y0, x1, y1, 10, GREEN, 2)
            cv2.circle(c, (x1 - 8, y0 + 8), 11, GREEN, -1, _AA)
            _ui_check(c, x1 - 8, y0 + 8, 12, WHITE, 2)
            return
        col = AMBER if is_next else GREY
        _ui_rrect(c, x0, y0, x1, y1, 10, (40, 40, 40), -1)
        _ui_rrect(c, x0, y0, x1, y1, 10, col, 2 if is_next else 1)
        if pose == "front":
            cv2.circle(c, (cx, cy), size // 4, col, 2, _AA)
            cv2.circle(c, (cx, cy), 4, col, -1, _AA)
        else:
            direction = pose
            if pose in ("left", "right") and not self.mirror:
                direction = "right" if pose == "left" else "left"   # a plain camera is not a mirror
            _ui_arrow(c, cx, cy, direction, size // 4, col, 3)

    def render_enrol_done(self, slots: dict[str, SlotPhoto], name_text: str, note: str) -> np.ndarray:
        self._buttons_on = False
        self._items = []
        c = self._canvas(False)
        cx = self.W // 2
        title = "Enrolment complete"
        tscale = 1.6
        tw = _ui_width(title, _FD, tscale, 2)
        icon_r = 36
        total = icon_r * 2 + 24 + tw
        x = cx - total // 2
        cy = 84
        cv2.circle(c, (x + icon_r, cy), icon_r, GREEN, -1, _AA)
        _ui_check(c, x + icon_r, cy, 46, WHITE, 6)
        _ui_text(c, title, (x + icon_r * 2 + 24, cy + 20), tscale, WHITE, 2, _FD)
        keys = list(slots) or list(POSES)
        n = len(keys)
        gap = 24 if n <= 5 else 12
        size = int(min(170, (self.W - 120 - (n - 1) * gap) / n))
        row_w = n * size + (n - 1) * gap
        lscale = 0.85 if n <= 5 else 0.55
        sx0 = cx - row_w // 2
        sy0 = 160
        for i, pose in enumerate(keys):
            x0 = sx0 + i * (size + gap)
            photo = slots.get(pose)
            _ui_rrect(c, x0 - 4, sy0 - 4, x0 + size + 4, sy0 + size + 4, 12,
                      GREEN if photo is not None else GREY, 2)
            if photo is not None and photo.thumb is not None and photo.thumb.size:
                th_, tw_ = photo.thumb.shape[:2]
                k = size / max(th_, tw_)
                t = cv2.resize(photo.thumb, (max(1, int(tw_ * k)), max(1, int(th_ * k))),
                               interpolation=cv2.INTER_AREA)
                if self.mirror:
                    t = cv2.flip(t, 1)
                ox, oy = x0 + (size - t.shape[1]) // 2, sy0 + (size - t.shape[0]) // 2
                c[oy:oy + t.shape[0], ox:ox + t.shape[1]] = t
            label = POSE_LABELS.get(pose) or (f"{photo.face_px} px, yaw {photo.yaw_deg:+.0f}" if photo else pose)
            _ui_text_centered(c, label, x0 + size // 2, sy0 + size + 36, lscale, WHITE, 1, _FD if n <= 5 else _FS)
            q = f"quality {int(round(photo.quality))}" if photo is not None else "missing"
            _ui_text_centered(c, q, x0 + size // 2, sy0 + size + 64, 0.62 if n <= 5 else 0.5, DIM, 1)
        # name box
        box_w, box_h = min(820, self.W - 120), 70
        bx0 = cx - box_w // 2
        by0 = sy0 + size + 110
        _ui_rrect(c, bx0, by0, bx0 + box_w, by0 + box_h, 14, (14, 14, 14), -1)
        _ui_rrect(c, bx0, by0, bx0 + box_w, by0 + box_h, 14, AMBER, 2)
        shown = "Name: " + _ui_ascii(name_text) + "_"
        sc = 1.1
        while sc > 0.5 and _ui_width(shown, _FD, sc, 1) > box_w - 40:
            sc -= 0.05
        if _ui_width(shown, _FD, sc, 1) > box_w - 40:                # still too long: show the end
            while len(shown) > 8 and _ui_width("..." + shown, _FD, sc, 1) > box_w - 40:
                shown = shown[1:]
            shown = "..." + shown
        _ui_text(c, shown, (bx0 + 22, by0 + box_h // 2 + int(14 * sc)), sc, WHITE, 1, _FD)
        ncol = AMBER if "already" in _ui_ascii(note).lower() else DIM
        nlines = _ui_wrap(note, _FS, 0.75, 1, box_w)
        for i, ln in enumerate(nlines[:3]):
            _ui_text_centered(c, ln, cx, by0 + box_h + 44 + i * 32, 0.75, ncol, 1)
        return c

    def render_delete(self, frame, people: list[tuple[str, int]],
                      confirm_name: str | None) -> np.ndarray:
        self._buttons_on = False
        c = self._canvas(True)
        self._video(c, frame, [], dim=0.7)
        view = c[:, :self.vw]
        people = list(people)[:9]
        card_w = min(self.vw - 80, 640)
        x0 = (self.vw - card_w) // 2
        _ui_text(view, "Delete a person", (x0, 64), 1.1, WHITE, 1, _FD)
        hint = "Click a name or press 1-9. Esc cancels."
        _ui_text(view, hint, (x0, 96), 0.62, DIM, 1)
        self._items = []
        list_top = 120
        reserve = 130 if confirm_name else 40
        if not people:
            _ui_text(view, "Nobody is enrolled yet.", (x0, list_top + 40), 0.9, DIM, 1)
        else:
            avail = self.H - list_top - reserve
            row_h = int(min(54, avail / len(people) - 6))
            for i, (name, count) in enumerate(people):
                y0 = list_top + i * (row_h + 6)
                x1, y1 = x0 + card_w, y0 + row_h
                picked = confirm_name is not None and name == confirm_name
                dim = confirm_name is not None and not picked
                _ui_rrect(view, x0, y0, x1, y1, 10, (70, 40, 40) if picked else _UI_CARD_BG, -1)
                _ui_rrect(view, x0, y0, x1, y1, 10, RED if picked else (95, 95, 95), 2 if picked else 1)
                tc = DIM if dim else WHITE
                ymid = y0 + row_h // 2
                sc = min(0.9, 0.9 * row_h / 50)
                _ui_text(view, str(i + 1), (x0 + 18, ymid + int(10 * sc / 0.9)), sc, AMBER if not dim else DIM, 2, _FD)
                nm = _ui_ascii(name)
                nm = _ui_ellipsize(nm, _FD, sc, 1, card_w - 220)     # cut, never shrunk
                _ui_text(view, nm, (x0 + 62, ymid + int(10 * sc / 0.9)), sc, tc, 1, _FD)
                ptxt = f"{count} photo" + ("" if count == 1 else "s")
                pw = _ui_width(ptxt, _FS, 0.6, 1)
                _ui_text(view, ptxt, (x1 - 18 - pw, ymid + 7), 0.6, DIM, 1)
                self._items.append((x0, y0, x1, y1))
        if confirm_name:
            by0 = self.H - 118
            _ui_rrect(view, x0, by0, x0 + card_w, by0 + 96, 14, (20, 20, 60), -1)
            _ui_rrect(view, x0, by0, x0 + card_w, by0 + 96, 14, RED, 2)
            qs = 0.9                  # never smaller than the "Y = delete" line (0.8)
            q = _ui_ellipsize("Delete " + _ui_ascii(confirm_name), _FD, qs, 2, card_w - 70) + "?"
            _ui_text(view, q, (x0 + 22, by0 + 42), qs, WHITE, 2, _FD)
            _ui_text(view, "Y = delete, N = keep", (x0 + 22, by0 + 78), 0.8, AMBER, 1)
        # panel
        px = self.vw + 18
        _ui_text(c, "Delete", (px, 44), 0.9, WHITE, 1, _FD)
        for i, ln in enumerate(_ui_wrap("The photos and the face data of the person are removed from this computer. "
                                        "This cannot be undone.", _FS, 0.55, 1, self.panel_w - 36)):
            _ui_text(c, ln, (px, 84 + i * 24), 0.55, DIM, 1)
        if confirm_name:
            # The card above may cut a long name with "..."; the full name is shown here,
            # because this is a permanent delete.
            _ui_text(c, "You picked:", (px, 200), 0.6, DIM, 1)
            for i, ln in enumerate(_ui_wrap(_ui_ascii(confirm_name), _FD, 0.7, 1, self.panel_w - 36)):
                _ui_text(c, ln, (px, 232 + i * 28), 0.7, WHITE, 1, _FD)
        return c

    def render_busy(self, lines: list[str], kind: str = "warning") -> np.ndarray:
        """kind "wait" = calm ring of dots; "warning" = the "!" icon."""
        self._buttons_on = False
        self._items = []
        c = self._canvas(False)
        maxw = self.W - 160
        blocks = []
        total = 110
        for i, ln in enumerate(lines):
            sc, th, col = (1.1, 2, WHITE) if i == 0 else (0.95, 1, _UI_LIGHT)
            font = _FD if i == 0 else _FS
            wrapped = _ui_wrap(ln, font, sc, th, maxw)
            lh = int(46 * sc)
            blocks.append((wrapped, sc, th, col, font, lh))
            total += lh * len(wrapped) + (16 if i == 0 else 8)
        y = max(30, (self.H - total) // 2)
        cx = self.W // 2
        icy = y + 40
        if kind == "wait":
            for k in range(12):
                ang = 2 * math.pi * k / 12 - math.pi / 2
                v = 70 + int(150 * (k + 1) / 12)
                cv2.circle(c, (int(cx + 34 * math.cos(ang)), int(icy + 34 * math.sin(ang))),
                           3 + k // 4, (v, v, v), -1, _AA)
        else:
            cv2.circle(c, (cx, icy), 40, AMBER, 4, _AA)
            cv2.line(c, (cx, icy - 20), (cx, icy + 6), AMBER, 6, _AA)
            cv2.circle(c, (cx, icy + 21), 4, AMBER, -1, _AA)
        y += 110
        for wrapped, sc, th, col, font, lh in blocks:
            for w in wrapped:
                y += lh
                _ui_text_centered(c, w, cx, y - 10, sc, col, th, font)
            y += 16 if font is _FD else 8
        return c

    def render_summary(self, lines: list[str], full_note: str | None = None) -> np.ndarray:
        """Never cuts silently: shrinks a step or two, then ends with "... N more lines"."""
        self._buttons_on = False
        self._items = []
        c = self._canvas(False)
        left, maxw = 60, self.W - 120
        top, bottom = 30, self.H - 66

        def build(scale):
            out = []
            for ln in lines:
                if not str(ln).strip():
                    out.append(("", False, 0))
                    continue
                head = str(ln).rstrip().endswith(":")
                text = _ui_ascii(ln)
                indent = len(text) - len(text.lstrip(" "))
                for part in _ui_wrap(text.lstrip(" "), _FS, scale, 2 if head else 1,
                                     maxw - indent * 8):
                    out.append((part, head, indent))
            return out

        def height(rs, lh):
            return sum(lh // 2 if not r[0] else lh for r in rs)

        rows, scale, lh = [], 0.8, 35
        for scale in (0.8, 0.72, 0.65):
            rows = build(scale)
            lh = int(round(44 * scale))
            if height(rows, lh) <= bottom - top:
                break
        else:
            kept, used = [], 0
            for r in rows:
                h = lh // 2 if not r[0] else lh
                if used + h + lh > bottom - top:       # room for the "more lines" row
                    break
                kept.append(r)
                used += h
            while kept and (kept[-1][1] or not kept[-1][0]):      # no heading left hanging
                kept.pop()
            more = sum(1 for r in rows[len(kept):] if r[0])
            tail = f"... {more} more line" + ("" if more == 1 else "s")
            if full_note:
                tail += " - " + _ui_ascii(full_note)
            rows = kept + [(_ui_ellipsize(tail, _FS, scale, 1, maxw), False, 0)]
        y = top
        for text, head, indent in rows:
            if not text:
                y += lh // 2
                continue
            y += lh
            _ui_text(c, text, (left + indent * 8, y - 8), scale,
                     AMBER if head else _UI_LIGHT, 2 if head else 1)
        cv2.line(c, (left, self.H - 52), (self.W - left, self.H - 52), (70, 70, 70), 1)
        _ui_text_centered(c, "Press any key to close", self.W // 2, self.H - 18, 0.8, DIM, 1)
        return c


# ---- app ----


# ===========================================================================
# 40_app.py - camera, state machine, keys and clicks, logs, statistics, main()
# ===========================================================================

# Status words. Used on screen, in the CSV and in the summary.
ST_RECOGNISED = "recognised"
ST_CHECKING = "checking"
ST_NOT_RECOGNISED = "not recognised"
ST_TOO_SMALL = "too small to name"
ST_TOO_FAR = "too far"
ST_NO_FACE = "no face"
ST_ENROLLING = "enrolling"
ST_CAMERA_BUSY = "camera busy"

# App states.
LIVE, ENROL, NAME, DELETE, BUSY, SUMMARY = "LIVE", "ENROL", "NAME", "DELETE", "BUSY", "SUMMARY"
COUNTDOWN = "COUNTDOWN"
AUTO = "AUTO"                    # auto enrolment window running          # enrolment timer running: time to walk to your spot
TIMER_STEP, TIMER_MAX = 5, 120   # + / - change the enrolment timer by 5 s, up to 2 min


CAMERA_TEST_SECONDS = 2.0       # how long to wait for a first picture
CAMERA_LOST_SECONDS = 2.0       # reads failing this long = the camera is gone
MAX_FRAME_GAP = 1.0             # a gap between two frames longer than this is waiting, not work
CALIBRATE_SECONDS = 1.0         # C uses the median face width over this long
PUMP_MS = 30                    # window refresh while the webcam opens in the background
BUSY_SENTENCE = "The webcam is in use by another program. Close it and press R to retry."
# No "--" here: OpenCV draws it as one long bar on screen. The README gives the command.
VG_CAMERA_NOTE = ("VisionGuard opens this webcam at its default size (usually 640x480) - "
                  "the README shows how to test at that size")
TOAST_SECONDS = 3.5
NAME_MAX_CHARS = 40
FLASH_SECONDS = 0.6             # green box after a photo was taken in enrolment
DEFAULT_NOTE = "Type the name, then press Enter. Esc discards."

KEY_ESC, KEY_ENTER, KEY_BACKSPACE = 27, 13, 8


# ---------------------------------------------------------------------------
# Keyboard: works whatever keyboard language is selected
# ---------------------------------------------------------------------------
# With the Arabic keyboard selected, OpenCV hands over Arabic letters, which this
# window cannot use, so E, C, Q and typing a name did nothing. On Windows the
# window's messages are read here instead: a plain English character is used as
# typed, any other character is replaced by the English letter printed on the
# same key (the E key always means E).
_US_KEYS = {0x20: " ", 0xBA: ";:", 0xBB: "=+", 0xBC: ",<", 0xBD: "-_", 0xBE: ".>",
            0xBF: "/?", 0xC0: "`~", 0xDB: "[{", 0xDC: "\\|", 0xDD: "]}", 0xDE: "'\""}
_US_KEYS.update({0x30 + i: d + s for i, (d, s) in enumerate(zip("0123456789", ")!@#$%^&*("))})


def english_key(vk: int, shift: bool, caps: bool) -> str | None:
    """The character the key `vk` gives on an English (US) keyboard."""
    if 0x41 <= vk <= 0x5A:
        ch = chr(vk)
        return ch if shift != caps else ch.lower()
    if 0x60 <= vk <= 0x69:                      # number pad
        return str(vk - 0x60)
    pair = _US_KEYS.get(vk)
    if pair is None:
        return None
    return pair[1] if shift and len(pair) > 1 else pair[0]


class Keyboard:
    """wait(ms) works like cv2.waitKeyEx(ms): keeps the window alive, returns one key or -1."""

    def __init__(self):
        self.win = None
        # Only on Windows, and only with OpenCV's real waitKeyEx (offline tests replace it).
        if sys.platform == "win32" and type(cv2.waitKeyEx).__name__ == "builtin_function_or_method":
            try:
                import ctypes
                from ctypes import wintypes
                u = ctypes.WinDLL("user32")
                u.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                           wintypes.UINT, wintypes.UINT, wintypes.UINT]
                u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
                u.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
                u.DispatchMessageW.restype = ctypes.c_ssize_t
                u.GetKeyState.restype = ctypes.c_short
                self.win, self.msg, self.byref = u, wintypes.MSG(), ctypes.byref
            except (OSError, AttributeError):
                self.win = None
        self.vk, self.shift, self.caps = 0, False, False

    def wait(self, ms: int) -> int:
        if self.win is None:
            return cv2.waitKeyEx(ms)
        u, msg, ref = self.win, self.msg, self.byref
        deadline = time.monotonic() + max(ms, 1) / 1000.0
        while True:
            while u.PeekMessageW(ref(msg), None, 0, 0, 1):          # 1 = PM_REMOVE
                if msg.message == 0x0100:                           # WM_KEYDOWN
                    self.vk = int(msg.wParam)
                    self.shift = u.GetKeyState(0x10) < 0            # VK_SHIFT
                    self.caps = bool(u.GetKeyState(0x14) & 1)       # VK_CAPITAL
                    u.TranslateMessage(ref(msg))
                u.DispatchMessageW(ref(msg))
                if msg.message == 0x0102:                           # WM_CHAR
                    code = int(msg.wParam)
                    if code < 128:
                        return code
                    ch = english_key(self.vk, self.shift, self.caps)
                    if ch:
                        return ord(ch)
            if time.monotonic() >= deadline:
                return -1
            time.sleep(0.001)

# Threads: OpenCV's default is left alone. VisionGuard pins OpenCV to 1 thread so
# several cameras share the processor; the results are identical, only the speed
# differs, and this test has one camera, so the default is the fairer speed test.


# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------
def open_camera(index: int, width: int = 0, height: int = 0):
    """Open the webcam the way VisionGuard does (DirectShow first), asking for MJPG.

    width/height 0 = the biggest size the webcam gives (the driver snaps a huge
    request to its maximum). Returns (capture, first_frame), or None when the
    camera will not open or gives no picture within about 2 seconds.
    """
    cap = None
    for backend in (cv2.CAP_DSHOW, None):
        cap = cv2.VideoCapture(index, backend) if backend is not None else cv2.VideoCapture(index)
        if cap.isOpened():
            break
        cap.release()
        cap = None
    if cap is None:
        return None
    # NOT in VisionGuard: it opens the webcam at the driver default (usually 640x480);
    # the owner chose the biggest size, so MJPG is asked for and a huge size is requested.
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    want_w, want_h = (width, height) if width > 0 and height > 0 else (10000, 10000)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, want_w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, want_h)
    deadline = time.monotonic() + CAMERA_TEST_SECONDS
    while time.monotonic() < deadline:
        ok, frame = cap.read()
        if ok and frame is not None and frame.size:
            return cap, frame
        time.sleep(0.05)
    cap.release()
    return None


def camera_busy_lines(first: str | None = None) -> list[str]:
    """The busy screen text. `first` (optional) is a headline above the usual sentence."""
    lines = [first] if first else []
    lines += [
        BUSY_SENTENCE,
        "",
        "If nothing else is using it, check the webcam is switched on.",
        "Q quits.",
    ]
    return lines


# ---------------------------------------------------------------------------
# What one frame says about one face
# ---------------------------------------------------------------------------
@dataclass
class FaceReading:
    face: Face
    status: str                     # one of the ST_* words (not no-face / enrolling / busy)
    person: str = ""                # only when status is recognised
    score: float | None = None      # best cosine in the gallery; None when nobody is enrolled
    margin: float | None = None
    looks: int | None = None        # None = this frame was not evidence
    span: float = 0.0
    confirmed: bool = False

    @property
    def color(self) -> tuple[int, int, int]:
        if self.status == ST_RECOGNISED:
            return GREEN
        if self.status in (ST_CHECKING, ST_TOO_SMALL, ST_TOO_FAR):
            return AMBER
        return RED

    @property
    def label(self) -> str:
        if self.status == ST_RECOGNISED:
            return f"{self.person} {self.score:.2f}"
        if self.status == ST_CHECKING:
            return f"checking {min(self.looks or 0, CONFIRM_LOOKS)} of {CONFIRM_LOOKS}"
        return self.status


def estimate_metres(calib_w: float | None, width: float) -> float | None:
    """1 m x (face width at 1 m) / (face width now). None until C was pressed."""
    if not calib_w or width <= 0:
        return None
    return 1.0 * calib_w / width


# ---------------------------------------------------------------------------
# Statistics for the quit summary
# ---------------------------------------------------------------------------
class RunStats:
    """Keeps widths (not distances) so the final calibration decides the distances."""

    def __init__(self, started: float):
        self.started = started
        self.frames = 0                 # frames that were part of a normal run of frames
        self.work_seconds = 0.0         # time between those frames (gaps over 1 s left out)
        # name -> [smallest green width, green seconds, smaller side of that face]
        self.people: dict[str, list[float]] = {}
        self.too_small: tuple[int, int] | None = None   # (widest width, its smaller side)
        self.too_far: tuple[int, int] | None = None

    def note_frame(self, dt: float) -> None:
        """`dt` = seconds since the previous frame; 0 for the first frame after a wait.
        A gap over MAX_FRAME_GAP is waiting (typing a name, camera closed), not work."""
        if 0 < dt <= MAX_FRAME_GAP:
            self.frames += 1
            self.work_seconds += dt

    def note_faces(self, readings: list[FaceReading], dt: float) -> None:
        """`readings` are largest face first; only the first counts for too small / too far."""
        dt = dt if 0 < dt <= MAX_FRAME_GAP else 0.0
        seen: set[str] = set()
        for r in readings:
            if r.status == ST_RECOGNISED and r.person not in seen:
                seen.add(r.person)
                entry = self.people.setdefault(r.person, [float(r.face.w), 0.0, float(r.face.size_px)])
                if r.face.w < entry[0]:
                    entry[0], entry[2] = float(r.face.w), float(r.face.size_px)
                entry[1] += dt
        if readings:
            big = readings[0]
            if big.status == ST_TOO_SMALL and (self.too_small is None or big.face.w > self.too_small[0]):
                self.too_small = (big.face.w, big.face.size_px)
            elif big.status == ST_TOO_FAR and (self.too_far is None or big.face.w > self.too_far[0]):
                self.too_far = (big.face.w, big.face.size_px)

    def average_fps(self) -> float:
        """Frames processed / time spent processing frames (not wall time)."""
        return self.frames / self.work_seconds if self.work_seconds > 0 else 0.0

    @staticmethod
    def _where(calib_w: float | None, width: float) -> str:
        est = estimate_metres(calib_w, width)
        return "an unknown distance" if est is None else f"about {est:.1f} m"

    def summary_lines(self, now: float, calib_w: float | None, camera_text: str) -> list[str]:
        run = int(now - self.started)
        lines = [
            "Face distance test - summary",
            f"Run time {run // 60} min {run % 60} s, average {self.average_fps():.1f} FPS",
            f"Camera {camera_text} pixels. {VG_CAMERA_NOTE}",
            (f"Faces could be named from {NAME_MIN_PIXELS} px (VisionGuard names only from {MIN_FACE_PIXELS} px)"
             if NAME_MIN_PIXELS < MIN_FACE_PIXELS else f"VisionGuard's size rule: named from {MIN_FACE_PIXELS} px"),
        ]
        if calib_w:
            lines.append(f"Calibration: face {int(round(calib_w))} px wide at 1 m")
        else:
            lines.append("Distance unknown - press C at 1 m next time")
        lines.append("")
        if self.people:
            lines.append("Named (green):")
            for name, (min_w, seconds, _side) in self.people.items():
                est = estimate_metres(calib_w, min_w)
                far = "farthest distance unknown" if est is None else f"farthest {est:.1f} m"
                lines.append(f"  {name}: {far}, "
                             f"smallest face {int(min_w)} px wide, green for {seconds:.1f} s in total")
        else:
            lines.append("Nobody was named in this run.")
        lines.append("")
        for label, seen in (("Too small to name started at", self.too_small),
                            ("Too far started at", self.too_far)):
            if seen:
                width, side = seen
                lines.append(f"{label} {self._where(calib_w, width)} "
                             f"(face {width} px wide, smaller side {side} px)")
            else:
                lines.append(label.replace(" started at", "") + ": not seen")
        return lines


# ---------------------------------------------------------------------------
# CSV logs
# ---------------------------------------------------------------------------
LOG_HEADER = ["time", "person", "face_width_px", "size_px", "est_distance_m", "score", "margin", "status"]
ENROL_HEADER = ["time", "name", "poses", "quality_scores", "yaw_deg", "pitch_deg"]


class CsvLogs:
    """Appends rows; opens and closes the file each time so a crash loses nothing."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.error: str | None = None      # shown in the panel, never hidden

    def _append(self, path: Path, header: list[str], row: list) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            is_new = not path.exists()
            with open(path, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if is_new:
                    writer.writerow(header)
                writer.writerow(row)
            self.error = None
        except OSError as e:
            self.error = f"Log not saved: {e.strerror or e}"

    def second(self, when: datetime, status: str, reading: FaceReading | None = None,
               calib_w: float | None = None) -> None:
        row = [when.strftime("%Y-%m-%d %H:%M:%S"), "", "", "", "", "", "", status]
        if reading is not None:
            f = reading.face
            est = estimate_metres(calib_w, f.w)
            row[1] = reading.person if reading.status == ST_RECOGNISED else ""
            row[2], row[3] = f.w, f.size_px
            row[4] = "" if est is None else f"{est:.2f}"
            row[5] = "" if reading.score is None else f"{reading.score:.3f}"
            row[6] = "" if reading.margin is None else f"{reading.margin:.3f}"
        self._append(self.folder / f"face_distance_{when:%Y-%m-%d}.csv", LOG_HEADER, row)

    def enrolment(self, when: datetime, name: str, slots: dict[str, SlotPhoto]) -> None:
        poses = [p for p in slots if slots.get(p) is not None]
        row = [
            when.strftime("%Y-%m-%d %H:%M:%S"), name, ";".join(poses),
            ";".join(f"{slots[p].quality:.1f}" for p in poses),
            ";".join(f"{slots[p].yaw_deg:.1f}" for p in poses),
            ";".join(f"{slots[p].pitch_deg:.1f}" for p in poses),
        ]
        self._append(self.folder / f"enrolments_{when:%Y-%m-%d}.csv", ENROL_HEADER, row)


# ---------------------------------------------------------------------------
# The app
# ---------------------------------------------------------------------------
class App:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.mirror = not args.no_mirror
        self.engine: FaceEngine | None = None
        self.gallery = Gallery()
        self.confirmer = Confirmer()
        self.logs = CsvLogs(LOGS_DIR)
        self.screen = Screen(args.width or 1280, args.height or 720, self.mirror)
        self.cap = None
        self.frame_size = (0, 0)
        self.state = BUSY
        self.busy_lines: list[str] = []
        self.clicks: list[tuple[int, int]] = []
        self.keys = Keyboard()
        self.quit = False
        self.window_closed = False
        self.message = ""
        self.message_until = 0.0
        self.last_canvas: np.ndarray | None = None
        self.want_snapshot = False
        self.calib_w: float | None = None
        self.widths: list[tuple[float, int]] = []    # (time, width of the biggest face), last 1 s
        self.readings: list[FaceReading] = []
        self.fps = 0.0
        self.last_frame_at: float | None = None
        self.last_good_read = 0.0
        self.next_log_at = 0.0
        self.stats = RunStats(time.monotonic())
        # enrolment / naming / deleting
        self.session: EnrolmentSession | None = None
        self.flash_until = 0.0
        self.name_text = ""
        self.name_note = DEFAULT_NOTE
        self.replace_armed = False
        self.delete_pick: int | None = None
        self.enrol_timer = max(0, min(TIMER_MAX, args.enrol_timer))
        self.auto_seconds = max(5, min(TIMER_MAX, args.auto_seconds))
        self.auto: AutoEnrolment | None = None
        self.countdown_end = 0.0
        self.countdown_mode = "enrol"      # what starts when the timer ends: "enrol" or "auto"

    # ----- small helpers -------------------------------------------------
    def say(self, text: str, now: float | None = None) -> None:
        self.message = text
        self.message_until = (time.monotonic() if now is None else now) + TOAST_SECONDS

    def toast(self, now: float) -> str | None:
        return self.message if self.message and now < self.message_until else None

    def go_busy(self, first: str | None = None) -> None:
        """Release the webcam and show the busy screen. `first` = an extra headline."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.session = None
        self.last_frame_at = None
        self.busy_lines = camera_busy_lines(first)
        self.state = BUSY

    def back_to_live(self, now: float) -> None:
        """Leave NAME / DELETE: the first frame back must not count the time spent waiting."""
        self.state = LIVE
        self.last_good_read = now
        self.last_frame_at = None

    def connect_camera(self) -> None:
        """Try to (re)open the webcam; end up in LIVE or BUSY (or quitting).

        The opening can take seconds (the fallback driver alone can take 5 s), so it
        runs in one background thread while this loop keeps the window alive, with
        moving dots. Q or closing the window is remembered and acted on as soon as
        the thread returns.
        """
        self.last_frame_at = None
        box: dict = {}

        def work() -> None:
            try:
                box["result"] = open_camera(self.args.camera, self.args.width, self.args.height)
            except Exception:                       # a driver error = "cannot open"
                box["result"] = None

        worker = threading.Thread(target=work, name="open-webcam", daemon=True)
        worker.start()
        started = time.monotonic()
        self.clicks.clear()
        while worker.is_alive():
            if not self.window_closed:
                dots = "." * (1 + int((time.monotonic() - started) * 3) % 3)
                text = "Closing" + dots if self.quit else "Opening the webcam" + dots
                cv2.imshow(WINDOW_NAME, self.screen.render_busy([text], kind="wait"))
            key = self.keys.wait(PUMP_MS)
            if 32 <= key < 127 and chr(key).lower() == "q":
                self.quit = True
            if self.window_gone():
                self.window_closed = self.quit = True
        worker.join()
        self.clicks.clear()
        result = box.get("result")
        if self.quit:
            if result is not None:
                result[0].release()
            return
        if result is None:
            self.go_busy()
            return
        self.cap, frame = result
        h, w = frame.shape[:2]
        print(f"Webcam {self.args.camera} opened at {w}x{h} pixels", flush=True)
        if (w, h) != self.frame_size:
            self.frame_size = (w, h)
            self.screen = Screen(w, h, self.mirror)
        self.last_good_read = time.monotonic()
        self.last_frame_at = None
        self.state = LIVE

    # ----- one pass of the main loop --------------------------------------
    def step(self, now: float) -> np.ndarray | None:
        if self.state == BUSY:
            self.log_second(now, None)
            return self.screen.render_busy(self.busy_lines)
        if self.state == NAME:
            self.log_second(now, None)
            return self.screen.render_enrol_done(self.session.slots, self.name_text, self.name_note)
        ok, frame = self.cap.read()
        if not ok or frame is None or not frame.size:
            if now - self.last_good_read > CAMERA_LOST_SECONDS:
                self.go_busy("The webcam stopped sending pictures.")
            return self.last_canvas
        self.last_good_read = now
        dt = 0.0 if self.last_frame_at is None else now - self.last_frame_at
        self.last_frame_at = now
        if dt > MAX_FRAME_GAP:          # we were waiting (not processing): do not count it
            dt = 0.0
        if dt > 0:
            self.fps = (1.0 / dt) if self.fps == 0.0 else 0.9 * self.fps + 0.1 * (1.0 / dt)
        self.stats.note_frame(dt)
        if self.state == ENROL:
            canvas = self.enrol_frame(frame, now)
        elif self.state == COUNTDOWN:
            canvas = self.countdown_frame(frame, now, dt)
        elif self.state == AUTO:
            canvas = self.auto_frame(frame, now)
        elif self.state == DELETE:
            canvas = self.delete_frame(frame)
        else:
            canvas = self.live_frame(frame, now, dt)
        self.last_canvas = canvas
        return canvas

    # ----- LIVE ------------------------------------------------------------
    def read_face(self, frame: np.ndarray, face: Face, now: float) -> FaceReading:
        size = size_status(face)
        if size == "too_far":
            return FaceReading(face, ST_TOO_FAR)
        if size == "too_small":
            return FaceReading(face, ST_TOO_SMALL)
        try:
            embedding = self.engine.embed(frame, face)
        except Exception:                           # cut-off face, bad crop, anything
            return FaceReading(face, ST_NOT_RECOGNISED)
        match = self.gallery.match(embedding)
        if match.slug is None:                      # nobody enrolled
            return FaceReading(face, ST_NOT_RECOGNISED)
        state = self.confirmer.offer(match.slug, match.score, match.runner_up, face.size_px, now)
        reading = FaceReading(face, ST_NOT_RECOGNISED, score=match.score, margin=match.margin)
        if state is None:                           # this frame was not evidence
            return reading
        reading.looks, reading.span, reading.confirmed = state.looks, state.span, state.confirmed
        if state.confirmed:
            reading.status, reading.person = ST_RECOGNISED, match.name or match.slug
        else:
            reading.status = ST_CHECKING
        return reading

    def live_frame(self, frame: np.ndarray, now: float, dt: float) -> np.ndarray:
        faces = self.engine.detect(frame, DRAW_FLOOR_PIXELS)[:MAX_FACES]
        self.readings = [self.read_face(frame, f, now) for f in faces]
        self.widths = [(t, w) for t, w in self.widths if now - t <= CALIBRATE_SECONDS]
        if faces:
            self.widths.append((now, faces[0].w))
        self.stats.note_faces(self.readings, dt)
        self.log_second(now, self.readings[0] if self.readings else None)
        boxes = [BoxView(r.face, r.color, r.label) for r in self.readings]
        canvas = self.screen.render_live(frame, boxes, self.panel_lines(), self.toast(now))
        if self.want_snapshot:
            self.save_snapshot(canvas)
        return canvas

    def panel_lines(self) -> list[tuple[str, tuple]]:
        lines: list[tuple[str, tuple]] = []
        people = self.gallery.people
        if not people:
            lines.append(("Nobody enrolled - press E", AMBER))
        r = self.readings[0] if self.readings else None
        if r is None:
            lines.append(("No face in view", DIM))
        else:
            lines.extend(self.face_lines(r, len(people)))
        warnings = self.gallery.warnings
        if warnings:
            lines.append((warnings[0], AMBER))
            if len(warnings) > 1:
                lines.append((f"+{len(warnings) - 1} more warnings", AMBER))
        if self.logs.error:
            lines.append((self.logs.error, RED))
        lines.append((f"Auto enrol window: {self.auto_seconds} s  ([ / ] to change)", DIM))
        lines.append((f"Enrol timer: {self.enrol_timer} s  (+ / - to change)" if self.enrol_timer
                      else "Enrol timer: off  (+ to add one)", DIM))
        e = self.engine
        lines.append((f"Engine: {ENGINE_NAMES[e.backend]}  (G to switch)", WHITE if e.backend == "cpu" else CYAN))
        ms = lambda v: f"{v:.1f} ms" if v > 0 else "-"
        lines.append((f"find faces {ms(e.find_ms)}, name a face {ms(e.name_ms)}", DIM))
        lines.append((f"FPS {self.fps:.1f}   Camera {self.frame_size[0]}x{self.frame_size[1]}", DIM))
        return lines

    def face_lines(self, r: FaceReading, people_count: int) -> list[tuple[str, tuple]]:
        f = r.face
        lines: list[tuple[str, tuple]] = [
            (f"Face width: {f.w} px", WHITE),
            (f"smaller side {f.size_px} px", DIM),
        ]
        if NAME_MIN_PIXELS < MIN_FACE_PIXELS and f.size_px < MIN_FACE_PIXELS:
            lines.append((f"Under {MIN_FACE_PIXELS} px: VisionGuard would not name this face", AMBER))
        est = estimate_metres(self.calib_w, f.w)
        if est is None:
            lines.append(("Press C at 1 m to estimate distance", DIM))
        else:
            lines.append((f"About {est:.1f} m (estimate)", WHITE))
        if r.status not in (ST_TOO_FAR, ST_TOO_SMALL):
            if r.score is not None:
                lines.append((f"Score {r.score:.2f} (needs {MATCH_SCORE:.2f})",
                              GREEN if r.score >= MATCH_SCORE else RED))
                if people_count == 1:
                    lines.append(("Margin: only one person enrolled", DIM))
                else:
                    lines.append((f"Margin {r.margin:.2f} (needs {MATCH_MARGIN:.2f})",
                                  GREEN if r.margin >= MATCH_MARGIN else RED))
            looks = r.looks or 0
            lines.append((f"Looks {min(looks, CONFIRM_LOOKS)} of {CONFIRM_LOOKS}, "
                          f"{min(r.span, CONFIRM_SECONDS):.1f} of {CONFIRM_SECONDS:.1f} s "
                          f"(in the last {CONFIRM_WINDOW_SECONDS:.0f} s)",
                          GREEN if r.confirmed else (AMBER if looks else RED)))
        if r.status == ST_RECOGNISED:
            lines.append((f"Status: Recognised - {r.person}", GREEN))
        else:
            lines.append((f"Status: {r.label}", r.color))
        return lines

    def log_second(self, now: float, reading: FaceReading | None) -> None:
        """One CSV row per second, for the biggest face (or the state)."""
        if now < self.next_log_at or self.state in (DELETE, SUMMARY):
            return
        self.next_log_at = now + 1.0
        if self.state == BUSY:
            status = ST_CAMERA_BUSY
        elif self.state in (ENROL, NAME, AUTO):
            status = ST_ENROLLING
        else:
            status = reading.status if reading else ST_NO_FACE
        self.logs.second(datetime.now(), status, reading if self.state == LIVE else None, self.calib_w)

    def calibrate(self, now: float) -> None:
        """Median WIDTH of the biggest face over the last second (look straight at the camera)."""
        recent = [w for t, w in self.widths if now - t <= CALIBRATE_SECONDS]
        if not recent:
            self.say("No face found - stand 1 m away and press C", now)
            return
        self.calib_w = float(np.median(recent))
        self.say(f"Calibrated at 1 m: face {int(round(self.calib_w))} px wide", now)

    def save_snapshot(self, canvas: np.ndarray) -> None:
        self.want_snapshot = False
        path = SNAPSHOTS_DIR / f"snapshot_{datetime.now():%Y%m%d_%H%M%S}.png"
        try:
            SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
            saved = cv2.imwrite(str(path), canvas)
        except (OSError, cv2.error):
            saved = False
        self.say(f"Saved {path.relative_to(APP_DIR).as_posix()}" if saved else "Could not save the snapshot")

    # ----- AUTO ENROL ------------------------------------------------------
    def start_auto(self, now: float) -> None:
        self.auto = AutoEnrolment(self.engine, now, self.auto_seconds)
        self.state = AUTO

    def auto_frame(self, frame: np.ndarray, now: float) -> np.ndarray:
        a = self.auto
        if a.seconds_left(now) <= 0:
            return self.auto_finish(frame, now)
        faces = self.engine.detect(frame, DRAW_FLOOR_PIXELS)
        a.update(frame, faces, now)
        self.log_second(now, None)
        boxes = []
        for i, face in enumerate(faces):
            if i == 0:
                fresh = now - a.last_kept_at < 0.3
                boxes.append(BoxView(face, GREEN if fresh else AMBER, "enrolling"))
            else:
                boxes.append(BoxView(face, GREY, "other face"))
        left = a.seconds_left(now)
        lines: list[tuple[str, tuple]] = [
            ("Auto enrolment", WHITE),
            (f"{int(math.ceil(left))} s left of {self.auto_seconds} s", AMBER),
            (f"Looks taken: {len(a.candidates)}", GREEN if len(a.candidates) >= AUTO_MIN_PHOTOS else WHITE),
            (f"Now: {a.last_reason}", DIM),
        ]
        if a.rejected_other:
            lines.append((f"Not used, another person: {a.rejected_other}", AMBER))
        if a.candidates and self.gallery.people:
            m = self.gallery.match(a.candidates[-1].embedding)
            if m.slug is not None and m.score >= MATCH_SCORE:
                lines.append((f"Already looks like {m.name} ({m.score:.2f})", AMBER))
        lines += [("", DIM), ("The person does not need to do anything.", DIM),
                  ("Esc cancels.", DIM)]
        return self.screen.render_live(frame, boxes, lines, self.toast(now))

    def auto_finish(self, frame: np.ndarray, now: float) -> np.ndarray:
        a, self.auto = self.auto, None
        taken = len(a.candidates)
        if not a.finish():
            self.back_to_live(now)
            self.say("No clear look of a face in the whole window - nothing saved. Try again.", now)
            return self.last_canvas if self.last_canvas is not None else self.screen.render_busy(["..."])
        self.session = a
        self.name_text, self.replace_armed = "", False
        self.name_note = (f"{len(a.slots)} photos kept from {taken} looks "
                          f"({a.distinct} clearly different). " + DEFAULT_NOTE)
        self.state = NAME
        return self.screen.render_enrol_done(a.slots, self.name_text, self.name_note)

    # ----- COUNTDOWN ---------------------------------------------------------
    def start_countdown(self, now: float, mode: str = "enrol") -> None:
        """The same timer for both kinds of enrolment. Timer off = start at once. No sounds."""
        self.countdown_mode = mode
        if self.enrol_timer <= 0:
            self.begin_now(now)
            return
        self.countdown_end = now + self.enrol_timer
        self.state = COUNTDOWN

    def begin_now(self, now: float) -> None:
        """Timer over (or skipped): start the enrolment the countdown was for. Silent (owner, 14 Dec)."""
        if self.countdown_mode == "auto":
            self.start_auto(now)
        else:
            self.start_enrol()

    def change_timer(self, step: int, now: float) -> None:
        self.enrol_timer = max(0, min(TIMER_MAX, self.enrol_timer + step))
        if self.state == COUNTDOWN:
            self.countdown_end = max(now, self.countdown_end + step)
        else:
            self.say(f"Enrol timer: {self.enrol_timer} s" if self.enrol_timer else "Enrol timer off", now)

    def countdown_frame(self, frame: np.ndarray, now: float, dt: float) -> np.ndarray:
        left = self.countdown_end - now
        if left <= 0:
            self.begin_now(now)
            return self.auto_frame(frame, now) if self.state == AUTO else self.enrol_frame(frame, now)
        canvas = self.live_frame(frame, now, dt)
        secs = int(math.ceil(left))
        view = canvas[:, :self.screen.vw]
        dim = view.copy()
        cv2.rectangle(dim, (0, 0), (view.shape[1], view.shape[0]), (0, 0, 0), -1)
        cv2.addWeighted(dim, 0.45, view, 0.55, 0, dst=view)
        cx, cy = view.shape[1] // 2, view.shape[0] // 2
        _ui_text_centered(view, str(secs), cx, cy + 60, 6.0, WHITE, 10, _FD, shadow=True)
        _ui_text_centered(view, "Walk to your spot and face the camera", cx, cy - 120, 1.1, WHITE, 2, _FD, shadow=True)
        what = "Auto enrolment" if self.countdown_mode == "auto" else "Enrolment"
        _ui_text_centered(view, f"{what} starts when the count reaches 0.  + / - change the time,  Esc cancels",
                          cx, cy + 130, 0.65, AMBER, 1, _FS, shadow=True)
        return canvas

    # ----- ENROL -----------------------------------------------------------
    def start_enrol(self) -> None:
        self.session = EnrolmentSession(self.engine)
        self.flash_until = 0.0
        self.state = ENROL

    def enrol_frame(self, frame: np.ndarray, now: float) -> np.ndarray:
        faces = self.engine.detect(frame, DRAW_FLOOR_PIXELS)
        before = {p: id(s) for p, s in self.session.slots.items()}
        fb = self.session.update(frame, faces, now)
        if any(id(s) != before.get(p) for p, s in self.session.slots.items() if s is not None):
            self.flash_until = now + FLASH_SECONDS     # a photo was just taken or improved
        self.log_second(now, None)
        boxes = []
        for i, face in enumerate(faces):
            if i == fb.target_index:
                color = GREEN if now < self.flash_until else AMBER
                boxes.append(BoxView(face, color, "this face"))
            else:
                boxes.append(BoxView(face, GREY, "other face"))
        canvas = self.screen.render_enrol(frame, boxes, fb, self.session.slots, self.toast(now))
        if fb.done:
            self.name_text, self.name_note, self.replace_armed = "", DEFAULT_NOTE, False
            self.state = NAME
        return canvas

    # ----- NAME ------------------------------------------------------------
    def name_key(self, key: int, now: float) -> None:
        if key == KEY_ESC:
            self.session = None
            self.back_to_live(now)
            self.say("Enrolment discarded", now)
        elif key == KEY_BACKSPACE:
            self.name_text = self.name_text[:-1]
            self.name_note, self.replace_armed = DEFAULT_NOTE, False
        elif key == KEY_ENTER:
            self.name_enter(now)
        elif 32 <= key < 127 and len(self.name_text) < NAME_MAX_CHARS:
            self.name_text += chr(key)
            self.name_note, self.replace_armed = DEFAULT_NOTE, False

    def name_enter(self, now: float) -> None:
        name = self.name_text.strip()
        if not name:
            return
        stored = self.gallery.person_for(name)
        if stored is not None and not self.replace_armed:
            self.replace_armed = True
            if stored.name == name:
                self.name_note = f"{name} is already enrolled - press Enter again to replace"
            else:
                self.name_note = (f"'{name}' uses the same folder as {stored.name} - "
                                  "press Enter again to replace")
            return
        photos = {p: s for p, s in self.session.slots.items() if s is not None}
        try:
            person = self.gallery.save(name, photos)
        except OSError as e:
            self.name_note = f"Could not save: {e.strerror or e}"
            return
        self.logs.enrolment(datetime.now(), name, photos)
        self.gallery.reload()
        self.confirmer.forget(person.slug)
        self.session = None
        self.back_to_live(now)
        self.say(f"Saved {name}. Walk backwards to test distance.", now)

    # ----- DELETE ----------------------------------------------------------
    def start_delete(self, now: float) -> None:
        if not self.gallery.people:
            self.say("Nobody to delete", now)
            return
        self.delete_pick = None
        self.state = DELETE

    def delete_frame(self, frame: np.ndarray) -> np.ndarray:
        people = [(p.name, len(p.embeddings)) for p in self.gallery.people]
        pick = self.delete_pick
        confirm = self.gallery.people[pick].name if pick is not None and pick < len(people) else None
        return self.screen.render_delete(frame, people, confirm)

    def delete_key(self, key: int, now: float) -> None:
        ch = chr(key).lower() if 32 <= key < 127 else ""
        if key == KEY_ESC or ch == "n":
            self.back_to_live(now)
        elif ch in "123456789" and ch and int(ch) <= len(self.gallery.people):
            self.delete_pick = int(ch) - 1
        elif ch == "y" and self.delete_pick is not None and self.delete_pick < len(self.gallery.people):
            person = self.gallery.people[self.delete_pick]
            if self.gallery.delete(person.slug):
                self.say(f"Deleted {person.name}", now)
            else:
                self.say(f"Could not delete {person.name}", now)
            self.gallery.reload()
            self.confirmer.forget(person.slug)
            self.back_to_live(now)

    # ----- keys and clicks --------------------------------------------------
    def action(self, name: str, now: float) -> None:
        if name == "enrol":
            self.start_countdown(now)
        elif name == "auto":
            self.start_countdown(now, "auto")
        elif name == "calibrate":
            self.calibrate(now)
        elif name == "snapshot":
            self.want_snapshot = True
        elif name == "delete":
            self.start_delete(now)
        elif name == "engine":
            self.switch_engine(ENGINE_ORDER[(ENGINE_ORDER.index(self.engine.backend) + 1) % len(ENGINE_ORDER)], now)
        elif name == "quit":
            self.quit = True

    def switch_engine(self, backend: str, now: float | None = None) -> bool:
        """CPU -> GPU FP32 -> GPU FP16 -> CPU. The first GPU switch loads TensorRT (a few
        seconds; about a minute per model the very first time, to build the engines)."""
        if backend != "cpu" and backend not in self.engine._gpu:
            cv2.imshow(WINDOW_NAME, self.screen.render_busy(
                [f"Loading {ENGINE_NAMES[backend]}...",
                 "The first time ever this builds the engines (about a minute)."], "wait"))
            cv2.waitKey(1)
        try:
            self.engine.use(backend)
        except Exception as e:                  # no card, no TensorRT, build failed
            reason = str(e).splitlines()[0] if str(e) else type(e).__name__
            print(f"Could not switch to {ENGINE_NAMES[backend]}: {reason}", file=sys.stderr)
            self.say(f"GPU not available: {reason} - still on {ENGINE_NAMES[self.engine.backend]}", now)
            return False
        self.confirmer = Confirmer()            # a name must be earned again on the new engine
        self.say(f"Now on {ENGINE_NAMES[backend]}", now)
        return True

    def handle_key(self, key: int, now: float) -> None:
        if key == -1:
            return
        if self.state == NAME:
            self.name_key(key, now)
            return
        if self.state == DELETE:
            self.delete_key(key, now)
            return
        ch = chr(key).lower() if 32 <= key < 127 else ""
        if ch in ("+", "=", "-", "_") and self.state in (LIVE, COUNTDOWN):
            self.change_timer(TIMER_STEP if ch in ("+", "=") else -TIMER_STEP, now)
        elif ch in ("[", "]") and self.state == LIVE:
            self.auto_seconds = max(5, min(TIMER_MAX, self.auto_seconds + (TIMER_STEP if ch == "]" else -TIMER_STEP)))
            self.say(f"Auto enrol window: {self.auto_seconds} s", now)
        elif self.state == AUTO:
            if key == KEY_ESC:
                self.auto = None
                self.back_to_live(now)
                self.say("Auto enrolment cancelled - nothing saved", now)
            elif ch == "q":
                self.quit = True
        elif self.state == COUNTDOWN:
            if key == KEY_ESC:
                self.state = LIVE
                self.say("Enrolment cancelled", now)
            elif ch in ("e", "a"):
                self.begin_now(now)                     # E or A again: start now
            elif ch == "q":
                self.quit = True
        elif self.state == ENROL:
            if key == KEY_ESC:
                self.session = None
                self.state = LIVE
                self.say("Enrolment cancelled - photos discarded", now)
        elif self.state == BUSY:
            if ch == "r":
                self.connect_camera()
            elif ch == "q":
                self.quit = True
        elif ch in KEY_ACTIONS:
            self.action(KEY_ACTIONS[ch], now)

    def handle_click(self, x: int, y: int, now: float) -> None:
        if self.state == AUTO:
            if self.screen.button_at(x, y) == "quit":
                self.quit = True
        elif self.state == COUNTDOWN:
            button = self.screen.button_at(x, y)
            if button in ("enrol", "auto"):
                self.begin_now(now)                     # clicked again: start now
            elif button == "quit":
                self.quit = True
        elif self.state == LIVE:
            button = self.screen.button_at(x, y)
            if button:
                self.action(button, now)
        elif self.state == DELETE:
            row = self.screen.list_item_at(x, y)
            if row is not None and row < len(self.gallery.people):
                self.delete_pick = row

    def on_mouse(self, event, x, y, flags, param) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            self.clicks.append((x, y))

    def window_gone(self) -> bool:
        try:
            return cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1
        except cv2.error:
            return True

    # ----- run / finish -----------------------------------------------------
    def run(self) -> int:
        cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(WINDOW_NAME, self.on_mouse)
        try:
            self.engine = FaceEngine()
        except FileNotFoundError as e:
            print(f"Cannot start: {e}", file=sys.stderr)
            self.wait_for_key(["Cannot start", str(e)], "Press any key to close")
            cv2.destroyAllWindows()
            return 1
        if self.args.gpu and not self.switch_engine(self.args.gpu):
            self.wait_for_key([f"Could not start on {ENGINE_NAMES[self.args.gpu]}",
                               "Starting on the processor instead (see the console for why)."],
                              "Press any key to continue")
        self.stats = RunStats(time.monotonic())
        self.connect_camera()
        while not self.quit:
            now = time.monotonic()
            canvas = self.step(now)
            if canvas is not None:
                cv2.imshow(WINDOW_NAME, canvas)
            key = self.keys.wait(50 if self.state == BUSY else 1)
            now = time.monotonic()
            clicks, self.clicks = self.clicks, []
            for x, y in clicks:
                self.handle_click(x, y, now)
            self.handle_key(key, now)
            if self.window_gone():
                self.window_closed = self.quit = True
        self.finish()
        return 0

    def wait_for_key(self, lines: list[str], hint: str) -> None:
        self.clicks.clear()
        canvas = self.screen.render_busy(lines + ["", hint])
        while True:
            cv2.imshow(WINDOW_NAME, canvas)
            if self.keys.wait(50) != -1 or self.clicks or self.window_gone():
                return

    def finish(self) -> None:
        now = time.monotonic()
        camera_text = ("never opened" if self.frame_size == (0, 0)
                       else f"{self.frame_size[0]}x{self.frame_size[1]}")
        lines = self.stats.summary_lines(now, self.calib_w, camera_text)
        if self.engine is not None:
            used = [ENGINE_NAMES[b] for b in ENGINE_ORDER if b in self.engine.used]
            lines.append(f"Face engines used: {', '.join(used)} (ended on {ENGINE_NAMES[self.engine.backend]})")
        text = "\n".join(lines)
        print(text.encode("ascii", "replace").decode("ascii"))
        full_note = None
        try:
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            path = LOGS_DIR / f"summary_{datetime.now():%Y-%m-%d_%H%M%S}.txt"
            path.write_text(text + "\n", encoding="utf-8")
            print(f"Summary saved to {path.relative_to(APP_DIR).as_posix()}")
            full_note = f"full summary in logs/{path.name}"
        except OSError as e:
            print(f"Could not save the summary: {e}", file=sys.stderr)
        if self.cap is not None:
            self.cap.release()
        if not self.window_closed:
            self.state = SUMMARY
            self.clicks.clear()
            canvas = self.screen.render_summary(lines, full_note)
            while True:
                cv2.imshow(WINDOW_NAME, canvas)
                if self.keys.wait(50) != -1 or self.clicks or self.window_gone():
                    break
        cv2.destroyAllWindows()


KEY_ACTIONS = {"a": "auto", "e": "enrol", "c": "calibrate", "s": "snapshot", "d": "delete",
               "g": "engine", "q": "quit"}
ENGINE_ORDER = ("cpu", "fp32", "fp16")
ENGINE_NAMES = {"cpu": "CPU (OpenCV, as VisionGuard)", "fp32": "GPU FP32 (TensorRT)",
                "fp16": "GPU FP16 (TensorRT)"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="How far away can VisionGuard's face engine name a face?")
    p.add_argument("--camera", type=int, default=0, help="webcam number (default 0)")
    p.add_argument("--width", type=int, default=0, help="picture width (default: the biggest the webcam gives)")
    p.add_argument("--height", type=int, default=0, help="picture height (default: the biggest the webcam gives)")
    p.add_argument("--no-mirror", action="store_true", help="show the picture as the camera sees it")
    p.add_argument("--enrol-timer", type=int, default=10,
                   help="seconds to walk to your spot after pressing E (default 10; + / - change it)")
    p.add_argument("--auto-seconds", type=int, default=AUTO_SECONDS,
                   help="length of the auto enrolment window (default 30; [ / ] change it)")
    p.add_argument("--gpu", choices=("fp32", "fp16"), default=None,
                   help="start with both face models on the graphics card (TensorRT); G switches")
    p.add_argument("--vg-sizes", action="store_true",
                   help="name faces only from 80 px, like VisionGuard (default: any size the detector finds)")
    args = p.parse_args(argv)
    if (args.width > 0) != (args.height > 0):
        p.error("give both --width and --height, or neither")
    if args.width < 0 or args.height < 0:
        p.error("--width and --height must be positive")
    return args


def main(argv: list[str] | None = None) -> None:
    global NAME_MIN_PIXELS
    args = parse_args(argv)
    if args.vg_sizes:
        NAME_MIN_PIXELS = MIN_FACE_PIXELS
    sys.exit(App(args).run())


if __name__ == "__main__":
    main()
