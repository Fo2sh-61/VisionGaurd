"""
BodyMatcher — OSNet AIN body embeddings for re-identification.

Promoted from poc2/body_reid.py. 512-dim L2-normalized embeddings. GPU lock
preserved so concurrent threads (reader/inference) do not race on the GPU.

Research D-001. Model: osnet_ain_x1_0 (Rank-1 ~91% cross-domain).
"""

from __future__ import annotations

import threading

import cv2
import numpy as np
import torch
import torchreid
from torchvision import transforms


# Minimum crop size below which OSNet cannot produce a reliable embedding.
_MIN_H = 30
_MIN_W = 15

# OSNet canonical input size: (height, width)
_OSNET_H = 256
_OSNET_W = 128


class BodyMatcher:
    """OSNet AIN feature extractor. Thread-safe via an internal GPU lock."""

    def __init__(self, device: int = 0):
        self.device = torch.device(f"cuda:{device}" if torch.cuda.is_available() else "cpu")
        self._model = self._load_model()
        self._gpu_lock = threading.Lock()
        self._transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                 std=[0.229, 0.224, 0.225]),
        ])

    def _load_model(self):
        model = torchreid.models.build_model(
            name="osnet_ain_x1_0", num_classes=1, pretrained=True
        )
        model.eval()
        model.to(self.device)
        return model

    def extract_crop(self, crop: np.ndarray) -> np.ndarray | None:
        """
        Extract 512-dim L2-normalized embedding from a pre-cropped BGR person image.
        Returns None if the crop is below the minimum usable size.
        """
        if crop is None or crop.size == 0:
            return None
        if crop.shape[0] < _MIN_H or crop.shape[1] < _MIN_W:
            return None

        crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        crop_resized = cv2.resize(crop_rgb, (_OSNET_W, _OSNET_H), interpolation=cv2.INTER_LINEAR)
        tensor = self._transform(crop_resized).unsqueeze(0).to(self.device)

        with self._gpu_lock:
            with torch.no_grad():
                emb = self._model(tensor)

        emb = emb.cpu().numpy().flatten()
        emb = emb / (np.linalg.norm(emb) + 1e-6)
        return emb.astype(np.float32)

    def extract_batch(self, frame: np.ndarray, boxes: np.ndarray) -> list[np.ndarray | None]:
        """
        Extract embeddings for multiple crops from one frame in a single GPU batch.
        Each box is xyxy. Returns list aligned with `boxes` (None entries for skipped).
        """
        if len(boxes) == 0:
            return []

        tensors: list[torch.Tensor] = []
        valid_indices: list[int] = []
        h, w = frame.shape[:2]

        for i, xyxy in enumerate(boxes):
            x1, y1, x2, y2 = map(int, xyxy)
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            crop = frame[y1:y2, x1:x2]
            if crop.shape[0] < _MIN_H or crop.shape[1] < _MIN_W:
                continue
            crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            crop_resized = cv2.resize(crop_rgb, (_OSNET_W, _OSNET_H), interpolation=cv2.INTER_LINEAR)
            tensors.append(self._transform(crop_resized))
            valid_indices.append(i)

        results: list[np.ndarray | None] = [None] * len(boxes)
        if not tensors:
            return results

        batch = torch.stack(tensors).to(self.device)
        with self._gpu_lock:
            with torch.no_grad():
                embs = self._model(batch).cpu().numpy()

        for idx, emb in zip(valid_indices, embs):
            emb = emb.flatten()
            emb = emb / (np.linalg.norm(emb) + 1e-6)
            results[idx] = emb.astype(np.float32)

        return results
