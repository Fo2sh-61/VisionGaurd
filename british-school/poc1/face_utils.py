"""
Face detection (YuNet) + alignment + ArcFace embedding.
Shared by enroll.py, recognizer.py, and inference.py.
"""

import os
from pathlib import Path

import cv2
import numpy as np

# Let onnxruntime find CUDA DLLs bundled with PyTorch (Windows)
try:
    import torch
    _lib = os.path.join(os.path.dirname(torch.__file__), "lib")
    if os.path.isdir(_lib):
        os.add_dll_directory(_lib)
except Exception:
    pass

import onnxruntime as ort

MODELS_DIR = Path(__file__).parent / "models"
YUNET_MODEL  = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
ARCFACE_MODEL = MODELS_DIR / "w600k_r50.onnx"

# Standard 5-landmark reference points for 112×112 ArcFace alignment
_ARCFACE_REF = np.array([
    [38.2946, 51.6963],
    [73.5318, 51.5014],
    [56.0252, 71.7366],
    [41.5493, 92.3655],
    [70.7299, 92.2041],
], dtype=np.float32)

# Minimum face size (pixels) to attempt recognition
MIN_FACE_PX = 30


class FaceAnalyzer:
    """
    Loads YuNet (face detection) and ArcFace (embedding) once at init.
    Thread-safe for read-only inference after construction.
    """

    def __init__(self, det_size: tuple[int, int] = (320, 320)):
        self.det_size = det_size
        self._load_detector()
        self._load_recognizer()

    # ------------------------------------------------------------------ setup

    def _load_detector(self):
        if not YUNET_MODEL.exists():
            raise FileNotFoundError(
                f"YuNet model not found: {YUNET_MODEL}\n"
                "Run: python download_models.py"
            )
        self.detector = cv2.FaceDetectorYN.create(
            str(YUNET_MODEL),
            "",
            self.det_size,
            score_threshold=0.75,
            nms_threshold=0.30,
            top_k=10,
        )

    def _load_recognizer(self):
        if not ARCFACE_MODEL.exists():
            raise FileNotFoundError(
                f"ArcFace model not found: {ARCFACE_MODEL}\n"
                "Run: python download_models.py"
            )
        opts = ort.SessionOptions()
        opts.log_severity_level = 3  # suppress verbose ORT logs
        self.session = ort.InferenceSession(
            str(ARCFACE_MODEL),
            sess_options=opts,
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name

    # ---------------------------------------------------------- public methods

    def detect(self, img: np.ndarray) -> list[tuple]:
        """
        Returns list of (bbox, landmarks, confidence).
        bbox  : [x, y, w, h]  int32
        landmarks : (5, 2)    float32  — left_eye, right_eye, nose, mouth_left, mouth_right
        confidence: float
        """
        h, w = img.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(img)
        if faces is None:
            return []
        out = []
        for face in faces:
            bbox = face[:4].astype(np.int32)
            lms  = face[4:14].reshape(5, 2).astype(np.float32)
            conf = float(face[14])
            out.append((bbox, lms, conf))
        return out

    def embed(self, img: np.ndarray, landmarks: np.ndarray) -> np.ndarray:
        """
        Align face to 112×112, run ArcFace, return L2-normalised 512-d vector.
        """
        aligned = self._align(img, landmarks)
        inp     = self._preprocess(aligned)
        emb     = self.session.run(None, {self.input_name: inp})[0][0]
        emb     = emb / (np.linalg.norm(emb) + 1e-6)
        return emb.astype(np.float32)

    def best_face(self, img: np.ndarray) -> tuple[np.ndarray | None, float]:
        """
        Convenience: detect all faces, return (embedding, confidence) for the
        largest, most-confident face, or (None, 0.0) if nothing usable found.
        """
        faces = self.detect(img)
        if not faces:
            return None, 0.0

        # Sort by confidence descending
        faces.sort(key=lambda f: f[2], reverse=True)
        bbox, lms, conf = faces[0]

        # Reject faces that are too small (blurry / far away)
        if bbox[2] < MIN_FACE_PX or bbox[3] < MIN_FACE_PX:
            return None, 0.0

        return self.embed(img, lms), conf

    # --------------------------------------------------------- private helpers

    @staticmethod
    def _align(img: np.ndarray, landmarks: np.ndarray) -> np.ndarray:
        """Affine-warp the face crop to the 112×112 ArcFace canonical pose."""
        M, _ = cv2.estimateAffinePartial2D(
            landmarks, _ARCFACE_REF, method=cv2.LMEDS
        )
        if M is None:
            # Fallback: just resize the face bbox
            return cv2.resize(img, (112, 112))
        return cv2.warpAffine(img, M, (112, 112), flags=cv2.INTER_LINEAR)

    @staticmethod
    def _preprocess(face: np.ndarray) -> np.ndarray:
        """BGR uint8 112×112  →  float32 NCHW [-1, 1]."""
        x = face.astype(np.float32)
        x = (x - 127.5) / 127.5
        x = x.transpose(2, 0, 1)   # HWC → CHW
        return np.expand_dims(x, 0) # → NCHW
