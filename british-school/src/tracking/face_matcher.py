"""
FaceMatcher — YuNet face detection + ArcFace 512-d embeddings.

Promoted from poc1/face_utils.py. Attendance-specific logic removed; the
public surface is `embed_face(image) -> np.ndarray | None` which returns
the best-face L2-normalised embedding, or None if no usable face is present.

Model files default to the `poc1/models/` directory since poc1 is already
verified and the ONNX weights are large binaries. Override via the
`TRACKING_MODELS_DIR` environment variable or the `models_dir` ctor arg.

Research D-001. Alignment uses the ArcFace 5-landmark canonical template.
"""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

# onnxruntime needs CUDA DLLs. On Windows we piggy-back on the ones that
# pytorch ships — same approach as poc1.
try:
    import torch  # noqa: F401
    _torch_lib = os.path.join(os.path.dirname(torch.__file__), "lib")
    if os.path.isdir(_torch_lib):
        try:
            os.add_dll_directory(_torch_lib)  # type: ignore[attr-defined]
        except Exception:
            pass
except Exception:
    pass

import onnxruntime as ort


# Repo root is 2 levels up from this file (src/tracking/face_matcher.py → repo/).
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_MODELS_DIR = _REPO_ROOT / "poc1" / "models"

YUNET_FILENAME = "face_detection_yunet_2023mar.onnx"
ARCFACE_FILENAME = "w600k_r50.onnx"

# ArcFace 5-landmark reference template for 112×112 aligned crops.
_ARCFACE_REF = np.array([
    [38.2946, 51.6963],
    [73.5318, 51.5014],
    [56.0252, 71.7366],
    [41.5493, 92.3655],
    [70.7299, 92.2041],
], dtype=np.float32)

# Minimum face bbox side (pixels) below which recognition is unreliable.
MIN_FACE_PX = 30


def _resolve_models_dir(models_dir: str | Path | None) -> Path:
    if models_dir is not None:
        return Path(models_dir)
    override = os.environ.get("TRACKING_MODELS_DIR")
    if override:
        return Path(override)
    return _DEFAULT_MODELS_DIR


class FaceMatcher:
    """YuNet detector + ArcFace embedder. Thread-safe for read-only inference."""

    def __init__(
        self,
        det_size: tuple[int, int] = (320, 320),
        models_dir: str | Path | None = None,
    ):
        self.det_size = det_size
        self._models_dir = _resolve_models_dir(models_dir)
        self._load_detector()
        self._load_recognizer()

    def _load_detector(self) -> None:
        yunet_path = self._models_dir / YUNET_FILENAME
        if not yunet_path.exists():
            raise FileNotFoundError(
                f"YuNet model not found: {yunet_path}\n"
                f"Set TRACKING_MODELS_DIR or pass models_dir=..."
            )
        self.detector = cv2.FaceDetectorYN.create(
            str(yunet_path), "", self.det_size,
            score_threshold=0.75, nms_threshold=0.30, top_k=10,
        )

    def _load_recognizer(self) -> None:
        arcface_path = self._models_dir / ARCFACE_FILENAME
        if not arcface_path.exists():
            raise FileNotFoundError(
                f"ArcFace model not found: {arcface_path}\n"
                f"Set TRACKING_MODELS_DIR or pass models_dir=..."
            )
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(arcface_path),
            sess_options=opts,
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name

    # ---------------------------------------------------------- public methods

    def detect(self, image: np.ndarray) -> list[tuple[np.ndarray, np.ndarray, float]]:
        """
        Return list of (bbox[xywh int32], landmarks[5×2 float32], confidence).
        Empty list if nothing detected.
        """
        h, w = image.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(image)
        if faces is None:
            return []
        out = []
        for face in faces:
            bbox = face[:4].astype(np.int32)
            lms = face[4:14].reshape(5, 2).astype(np.float32)
            conf = float(face[14])
            out.append((bbox, lms, conf))
        return out

    def embed_face(self, image: np.ndarray) -> np.ndarray | None:
        """
        Detect the best face in `image`, return its L2-normalised 512-dim
        ArcFace embedding. Returns None if no usable face is present.
        """
        if image is None or image.size == 0:
            return None
        faces = self.detect(image)
        if not faces:
            return None
        faces.sort(key=lambda f: f[2], reverse=True)
        bbox, lms, _conf = faces[0]
        if bbox[2] < MIN_FACE_PX or bbox[3] < MIN_FACE_PX:
            return None
        aligned = self._align(image, lms)
        inp = self._preprocess(aligned)
        emb = self.session.run(None, {self.input_name: inp})[0][0]
        emb = emb / (np.linalg.norm(emb) + 1e-6)
        return emb.astype(np.float32)

    # --------------------------------------------------------- private helpers

    @staticmethod
    def _align(img: np.ndarray, landmarks: np.ndarray) -> np.ndarray:
        M, _ = cv2.estimateAffinePartial2D(landmarks, _ARCFACE_REF, method=cv2.LMEDS)
        if M is None:
            return cv2.resize(img, (112, 112))
        return cv2.warpAffine(img, M, (112, 112), flags=cv2.INTER_LINEAR)

    @staticmethod
    def _preprocess(face: np.ndarray) -> np.ndarray:
        x = face.astype(np.float32)
        x = (x - 127.5) / 127.5
        x = x.transpose(2, 0, 1)
        return np.expand_dims(x, 0)
