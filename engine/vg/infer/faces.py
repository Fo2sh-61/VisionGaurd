"""Face detection, alignment and embedding.

Both models run through OpenCV directly — `cv2.FaceDetectorYN` and
`cv2.FaceRecognizerSF` — so there is no extra runtime to install and nothing to
keep in step with a CUDA build. That is the path that is always there.

On a machine with a CUDA card and TensorRT the same two networks can run on the
card instead (`faces_trt.py`, FP16 by default). `FacePipeline` picks, builds
what is missing on first start, and on ANY failure - no TensorRT, no card, a
build error, a wrong output shape, an error while running - stays on, or goes
back to, OpenCV and records why (`current_path()`, shown on System Health).
Alignment stays in OpenCV either way, and the box, landmark and score rows are
the same shape on both paths, so nothing downstream knows which one ran.

    YuNet    227 KB, finds faces and five landmarks (eyes, nose, mouth corners)
    SFace     37 MB, turns an aligned face into a 128-d vector

The landmarks matter more than they look. Recognition compares vectors, and two
photos of the same person taken at different angles only produce similar vectors
if both faces are warped to the same canonical position first. Skipping
alignment is the single biggest accuracy loss available.

Embedding is SFace, and that is settled (DEV_PLAN.md §0.2). It stays behind a
protocol anyway, because the protocol is what makes the guarantee below
enforceable rather than merely intended.

The guarantee: vectors from two different face models are NOT comparable.
Comparing them does not error — it returns plausible-looking nonsense, which is
far worse. So the model name is stored alongside every embedding and a mismatch
is refused rather than silently compared. Changing the face model means
re-enrolling every face in the school, which is why it is a decision and not a
setting.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

log = logging.getLogger(__name__)

REPO_DIR = Path(__file__).resolve().parents[3]
MODELS_DIR = REPO_DIR / "models"

# OpenCV Zoo's published operating point for SFace. Cosine similarity above
# this counts as the same person. It is a starting point, not a truth: the
# right value for a specific camera and population is measured, not assumed.
# `engine/tools/calibrate_faces.py` measures it.
SFACE_COSINE_THRESHOLD = 0.363

# Smallest face worth embedding, in pixels.
#
# Measured, not guessed. At 40 px the same person in consecutive frames scored
# 0.23-0.48 against themselves — below the 0.363 threshold, so they would fail
# to match their own enrolment while still being close enough to occasionally
# match somebody else. A face that small carries too little detail to embed and
# the result is not a weak signal but a meaningless one.
#
# Recognition needs a face that fills a reasonable part of the frame. On a
# 640x480 entrance camera that means roughly arm's length. Faces further away
# are detected and counted as people; they are simply not identified, which the
# UI already knows how to say.
MIN_FACE_PIXELS = 80

# Smallest face worth DRAWING, in pixels. Never embedded, never named.
#
# Below MIN_FACE_PIXELS a face carries too little detail to name, but it is
# still a face, and the operator watching somebody walk towards a doorway
# should see that the camera has found them long before it can say who they
# are. Mohamed asked for this on 15 Nov 2026: with the 80 px floor doing both
# jobs, a face only got a box once it was close enough to name, which on a
# 640x480 webcam is arm's length.
#
# 50 px is his cautious choice: noticeably further than 80 px, while YuNet's
# false faces on posters and patterns stay rare. A face this size gets an
# amber "too far to recognise" box and nothing else — no embedding, no
# match, no attendance.
FAR_FACE_PIXELS = 50

# OpenCV's own thread pool, for the whole process.
#
# Measured 4 Nov 2026 on the labelled clip (i7-9750H, 12 logical cores): with
# OpenCV's default of one thread per core, one pass of this pipeline took 46 ms
# but kept the processor busy for 395 ms — the extra threads mostly wait on
# each other. With one thread it took 64 ms and cost 63 ms. Four attendance
# cameras at 2 checks a second dropped from 1.87 cores busy to 0.56. Every
# camera already has its own worker thread (`features/base.py`), so the
# parallelism comes from cameras, not from inside one face.
#
# Process-wide on purpose: it is OpenCV's setting, not this class's, and the
# rest of the engine's OpenCV work (resize, encode) gains the same way.
OPENCV_THREADS = 1


# ---------------------------------------------------------------------------
# which path the face networks run on
# ---------------------------------------------------------------------------

DEVICES = ("auto", "gpu", "cpu")
PRECISIONS = ("fp16", "fp32")


@dataclass(frozen=True)
class FacePath:
    """Where the face networks run, and why - what System Health says.

    `kind` is "gpu" or "cpu". `reason` is empty when the processor was chosen
    on purpose; otherwise it is the words for why the card was not used.
    """

    kind: str
    precision: str = ""
    reason: str = ""
    build_seconds: float = 0.0
    #: True when the card was wanted and broke or was refused - worth a
    #: warning. False for a machine that simply has no usable card under
    #: "auto", which is a fact, not a fault.
    fault: bool = False

    @property
    def on_gpu(self) -> bool:
        return self.kind == "gpu"

    def describe(self) -> str:
        """One line, in the form the console translates (healthView.ts)."""
        if self.on_gpu:
            return f"GPU (TensorRT {self.precision.upper()})"
        return f"Processor. {self.reason}".strip() if self.reason else "Processor."


@dataclass
class FaceSettings:
    device: str = "cpu"
    precision: str = "fp16"
    #: Build and load the card's engines in a thread while the processor
    #: answers. The engine turns this on: the first build takes minutes and
    #: must not hold up the server. Tools and tests leave it off and wait.
    background: bool = False


# A bare `FacePipeline()` stays on the processor: tests and tools get the same
# answer on every machine. The engine asks for "auto" through `configure`, from
# the `face` entry in engine.yaml, when it starts.
_settings = FaceSettings()
_current: FacePath | None = None


def configure(device: str = "auto", precision: str = "fp16", background: bool = False) -> None:
    """Set where the next `FacePipeline()` runs. Called once at engine start."""
    _settings.background = background
    _settings.device = (device or "auto").strip().lower()
    _settings.precision = (precision or "fp16").strip().lower()


def current_path() -> FacePath | None:
    """The path the newest pipeline is on; None until one has been built."""
    return _current


def _wanted() -> tuple[str, str]:
    """(device, precision), with the environment above the configuration so an
    operator can force the processor without editing a file."""
    device = os.environ.get("VG_FACE_DEVICE", "").strip().lower() or _settings.device
    precision = os.environ.get("VG_FACE_PRECISION", "").strip().lower() or _settings.precision
    if device == "cuda":
        device = "gpu"
    if device not in DEVICES:
        log.warning("face device %r is not one of %s; using auto", device, DEVICES)
        device = "auto"
    if precision not in PRECISIONS:
        log.warning("face precision %r is not one of %s; using fp16", precision, PRECISIONS)
        precision = "fp16"
    return device, precision


class FaceRuntime:
    """The one place that knows whether the card is in use.

    The finder and the recogniser share it, so when either hits an error on
    the card BOTH go back to OpenCV together: half a pipeline on each would mix
    FP16 and FP32 numbers inside one comparison.
    """

    def __init__(self, trt=None, path: FacePath | None = None) -> None:
        self.trt = trt
        self.path = path or FacePath("cpu")

    def fail(self, what: str, exc: BaseException) -> None:
        """Leave the card for good, and say why."""
        if self.trt is None:
            return
        reason = f"the graphics card failed while {what} ({exc.__class__.__name__}: {exc})"
        log.error("face engine: %s - back on the processor", reason)
        self.trt = None
        self._publish(FacePath("cpu", reason=f"Fell back: {reason}.", fault=True))

    def _publish(self, path: FacePath) -> None:
        """Set this runtime's path, and System Health's only if this is still
        the newest runtime (a late thread must not overwrite a newer one)."""
        global _current
        was = self.path
        self.path = path
        if _current is was or _current is None:
            _current = path


BUILDING = ("Building the graphics-card engines; the processor answers until they "
            "are ready.")


def _try_gpu(runtime: FaceRuntime, device: str, precision: str,
             detector_weights: Path, embedder_weights: Path) -> None:
    """Build and load the card's engines, then switch `runtime` over. Never
    raises: any failure leaves it on the processor with the reason."""
    started = time.monotonic()
    fault = True
    try:
        from vg.infer import faces_trt
        if device == "auto" and faces_trt.available():
            fault = False       # no card here; nothing broke
        trt = faces_trt.TrtFaces(detector_weights, embedder_weights, precision)
        log.info("face engine on the GPU (TensorRT %s), ready in %.1f s "
                 "(%.0f s of that building engines)", precision.upper(),
                 time.monotonic() - started, trt.build_seconds)
        # Path first, then the engines: a picture that sees `trt` set is
        # already described as the card.
        runtime._publish(FacePath("gpu", precision, build_seconds=trt.build_seconds))
        runtime.trt = trt
    except Exception as exc:
        if device == "gpu":
            log.error("face engine: the GPU was asked for and cannot be used: %s", exc)
        else:
            log.info("face engine: staying on the processor: %s", exc)
        reason = str(exc) or exc.__class__.__name__
        runtime._publish(FacePath("cpu", reason=f"The graphics card is not used: {reason}.",
                                  fault=fault))


def _start_runtime(detector_weights: Path, embedder_weights: Path) -> FaceRuntime:
    """Pick the path for a new pipeline. Never raises, and with
    `background` set never waits for the build."""
    global _current
    device, precision = _wanted()
    runtime = FaceRuntime()
    if device == "cpu":
        _current = runtime.path
        return runtime
    if _settings.background:
        runtime.path = FacePath("cpu", reason=BUILDING)
        _current = runtime.path
        threading.Thread(
            target=_try_gpu, name="face-engine-build", daemon=True,
            args=(runtime, device, precision, detector_weights, embedder_weights),
        ).start()
        return runtime
    _current = runtime.path
    _try_gpu(runtime, device, precision, detector_weights, embedder_weights)
    return runtime


@dataclass(frozen=True)
class DetectedFace:
    """One face in a frame.

    Box is in PIXELS here because alignment needs pixels. It is converted to
    fractions of the frame at the API boundary, never before.
    """

    x: int
    y: int
    w: int
    h: int
    confidence: float
    landmarks: np.ndarray  # (5, 2) — right eye, left eye, nose, mouth corners
    raw: np.ndarray        # the detector row, needed by alignCrop

    @property
    def area(self) -> int:
        return self.w * self.h

    def to_fractions(self, frame_w: int, frame_h: int) -> tuple[float, float, float, float]:
        return (
            max(0.0, self.x / frame_w),
            max(0.0, self.y / frame_h),
            min(1.0, self.w / frame_w),
            min(1.0, self.h / frame_h),
        )

    def offset(self, dx: int, dy: int) -> "DetectedFace":
        """The same face, expressed in the coordinates of a larger image.

        Run YuNet on a crop and every coordinate it returns is relative to
        THE CROP. Convert those against the full frame and the box lands in
        the wrong place - and plausibly, which is the dangerous part: a box
        that is merely misplaced looks like a detection, not like a fault.

        Three things move together and it is a bug if they ever do not:

          - the box, which is what the operator sees drawn
          - `landmarks`, which is what the overlay draws the five points from
          - `raw`, which is what `alignCrop` warps the face upright with

        Leaving `raw` behind is the worst of the three, because nothing looks
        wrong. The box is right, the picture is right, and the embedding is
        computed from the wrong patch of image - so the wrong person is
        named. Width, height and score are not coordinates and do not move.
        """
        moved = self.raw.copy()
        moved[0] += dx
        moved[1] += dy
        # Landmarks are five (x, y) pairs at indices 4..13.
        moved[4:14:2] += dx
        moved[5:14:2] += dy
        return DetectedFace(
            x=self.x + dx,
            y=self.y + dy,
            w=self.w,
            h=self.h,
            confidence=self.confidence,
            landmarks=self.landmarks + np.array([dx, dy], dtype=np.float32),
            raw=moved,
        )


class FaceDetector:
    """YuNet.

    The detector is stateful about input size — it must be told the frame
    dimensions before every detect on a differently-sized frame, which is easy
    to forget and produces silently wrong boxes rather than an error.

    One instance is shared by recognition, work stations and the reach check,
    each on its own thread, so the size-then-detect pair is one locked step.
    """

    # Until a pipeline hands it the shared one: the processor, and no state.
    runtime: "FaceRuntime" = FaceRuntime()

    def __init__(
        self,
        weights: Path | None = None,
        score_threshold: float = 0.7,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
        runtime: FaceRuntime | None = None,
    ) -> None:
        self.weights = Path(weights or MODELS_DIR / "face_detection_yunet_2023mar.onnx")
        if not self.weights.is_file():
            raise FileNotFoundError(f"YuNet weights not found: {self.weights}")

        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.top_k = top_k
        self.runtime = runtime or FaceRuntime()
        self._size: tuple[int, int] = (320, 320)
        self._lock = threading.Lock()
        self._detector = cv2.FaceDetectorYN.create(
            str(self.weights), "", self._size, score_threshold, nms_threshold, top_k
        )

    def detect(
        self, image: np.ndarray, min_size: int = MIN_FACE_PIXELS
    ) -> list[DetectedFace]:
        """Faces in a BGR frame, largest first.

        `min_size` drops faces too small to recognise. Below roughly 80 px an
        embedding is not a weak signal but a meaningless one — see
        MIN_FACE_PIXELS. Pass a smaller value only to *count* faces, never to
        identify them.
        """
        h, w = image.shape[:2]
        raw = self._detect_raw(image, h, w)
        if raw is None:
            return []

        faces = []
        for row in raw:
            fx, fy, fw, fh = (int(v) for v in row[:4])
            if fw < min_size or fh < min_size:
                continue
            faces.append(DetectedFace(
                x=fx, y=fy, w=fw, h=fh,
                confidence=float(row[-1]),
                landmarks=row[4:14].reshape(5, 2).astype(np.float32),
                raw=row,
            ))

        faces.sort(key=lambda f: f.area, reverse=True)
        return faces

    def _detect_raw(self, image: np.ndarray, h: int, w: int) -> np.ndarray | None:
        """The detector's rows, from the card when it is in use, else OpenCV."""
        trt = self.runtime.trt
        if trt is not None and trt.supports(h, w):
            try:
                return trt.detect_raw(image, self.score_threshold,
                                      self.nms_threshold, self.top_k)
            except Exception as exc:
                self.runtime.fail("finding faces", exc)
        with self._lock:
            if (w, h) != self._size:
                self._size = (w, h)
                self._detector.setInputSize(self._size)
            _, raw = self._detector.detect(image)
        return raw


class Embedder(Protocol):
    """Turns an aligned face into a comparable vector."""

    name: str
    dimensions: int
    threshold: float

    def embed(self, image: np.ndarray, face: DetectedFace) -> np.ndarray: ...
    def similarity(self, a: np.ndarray, b: np.ndarray) -> float: ...


class SFaceEmbedder:
    """OpenCV Zoo SFace. 128-d, cosine similarity."""

    name = "sface-2021dec"
    dimensions = 128

    def __init__(
        self, weights: Path | None = None, threshold: float = SFACE_COSINE_THRESHOLD,
        runtime: FaceRuntime | None = None,
    ) -> None:
        self.weights = Path(
            weights or MODELS_DIR / "face_recognition_sface_2021dec.onnx"
        )
        if not self.weights.is_file():
            raise FileNotFoundError(f"SFace weights not found: {self.weights}")
        self.threshold = threshold
        self.runtime = runtime or FaceRuntime()
        self._recognizer = cv2.FaceRecognizerSF.create(str(self.weights), "")

    def embed(self, image: np.ndarray, face: DetectedFace) -> np.ndarray:
        """Align to the canonical 112x112 pose, then embed.

        `alignCrop` uses the five landmarks to warp the face upright and
        centred. Without it, the same person at two angles lands far apart in
        embedding space and recognition collapses.
        """
        aligned = self._recognizer.alignCrop(image, face.raw)
        feature = None
        trt = self.runtime.trt
        if trt is not None:
            try:
                feature = trt.feature(aligned)
            except Exception as exc:
                self.runtime.fail("naming faces", exc)
        if feature is None:
            feature = self._recognizer.feature(aligned)
        # L2-normalise so similarity is a plain dot product and vectors from
        # different runs are directly comparable.
        vector = np.asarray(feature, dtype=np.float32).flatten()
        norm = np.linalg.norm(vector)
        return vector / norm if norm > 0 else vector

    def similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        """Cosine similarity in [-1, 1]; in practice [0, 1] for faces."""
        return float(np.dot(a, b))


@dataclass(frozen=True)
class FaceObservation:
    """A face found in a frame, with its vector. Identity comes later.

    `embedding` is None only for a face too small to name (see
    FAR_FACE_PIXELS), and only when the caller asked for those with
    `observe(far_min_size=...)`. Nothing else ever gets one.
    """

    face: DetectedFace
    embedding: np.ndarray | None
    model: str

    @property
    def too_far(self) -> bool:
        """Found, but too small to compare with anybody."""
        return self.embedding is None


class FacePipeline:
    """Detect, align, embed — the whole front half of recognition."""

    def __init__(
        self, detector: FaceDetector | None = None, embedder: Embedder | None = None
    ) -> None:
        cv2.setNumThreads(OPENCV_THREADS)
        if detector is None and embedder is None:
            # The two share one runtime, so they are on the card or off it
            # together. Built from the default weights' own paths.
            self.detector = FaceDetector()
            self.embedder = SFaceEmbedder()
            runtime = _start_runtime(self.detector.weights, self.embedder.weights)
            self.detector.runtime = self.embedder.runtime = runtime
        else:
            self.detector = detector or FaceDetector()
            self.embedder = embedder or SFaceEmbedder()

    def observe(
        self,
        image: np.ndarray,
        max_faces: int = 8,
        min_size: int = MIN_FACE_PIXELS,
        far_min_size: int | None = None,
    ) -> list[FaceObservation]:
        """Every usable face in the frame.

        Capped because a crowd shot at an entrance can contain dozens, and
        embedding all of them costs more than it is worth — the largest faces
        are the ones close enough to identify.

        `far_min_size` also returns faces from that size up to `min_size`,
        with no embedding (`too_far`). One detection pass serves both, so
        asking for them costs nothing but the list entries.
        """
        smallest = min(min_size, far_min_size) if far_min_size else min_size
        faces = self.detector.detect(image, min_size=smallest)[:max_faces]
        out = []
        for face in faces:
            if face.w < min_size or face.h < min_size:
                out.append(FaceObservation(face=face, embedding=None,
                                           model=self.embedder.name))
                continue
            try:
                out.append(FaceObservation(
                    face=face,
                    embedding=self.embedder.embed(image, face),
                    model=self.embedder.name,
                ))
            except cv2.error as exc:
                # A face clipped by the frame edge can fail to align. Skip it
                # rather than dropping the whole frame.
                log.debug("could not embed face at (%d,%d): %s", face.x, face.y, exc)
        return out

    @property
    def model_name(self) -> str:
        return self.embedder.name

    @property
    def threshold(self) -> float:
        return self.embedder.threshold
