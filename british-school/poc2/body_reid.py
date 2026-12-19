"""
Body Re-ID — extracts appearance embeddings from person crops using OSNet.

Used to match the same person across cameras even without face visibility.
Embedding is 512-dim, L2-normalised. Cosine similarity for matching.
"""

import threading

import cv2
import numpy as np
import torch
import torchreid
from torchvision import transforms


class BodyReID:
    def __init__(self, device: int = 0):
        self.device = torch.device(f"cuda:{device}" if torch.cuda.is_available() else "cpu")
        self._model = self._load_model()
        self._gpu_lock = threading.Lock()   # serialise concurrent GPU calls (main + snapshot threads)
        self._transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                 std=[0.229, 0.224, 0.225]),
        ])

    def _load_model(self):
        # osnet_ain_x1_0: same architecture as osnet_x1_0 but with Attentive Instance
        # Normalization (AIN). AIN was specifically designed to reduce domain shift between
        # cameras — different lighting, viewpoints, color profiles all count as domain shifts.
        # Rank-1 on cross-domain benchmarks: osnet_ain ~91% vs osnet_x1_0 ~85%.
        model = torchreid.models.build_model(
            name="osnet_ain_x1_0", num_classes=1, pretrained=True
        )
        model.eval()
        model.to(self.device)
        print("[ReID] OSNet loaded on", self.device)
        return model

    def extract(self, frame: np.ndarray, xyxy: np.ndarray) -> np.ndarray | None:
        """
        Crop a person from frame using xyxy bbox, return 512-dim embedding.
        Returns None if crop is too small.
        """
        x1, y1, x2, y2 = map(int, xyxy)
        h, w = frame.shape[:2]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)

        crop = frame[y1:y2, x1:x2]
        if crop.shape[0] < 30 or crop.shape[1] < 15:
            return None

        # Resize to OSNet input: 256x128 (height x width)
        crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        crop_resized = cv2.resize(crop_rgb, (128, 256), interpolation=cv2.INTER_LINEAR)

        tensor = self._transform(crop_resized).unsqueeze(0).to(self.device)

        with self._gpu_lock:
            with torch.no_grad():
                emb = self._model(tensor)

        emb = emb.cpu().numpy().flatten()
        emb = emb / (np.linalg.norm(emb) + 1e-6)
        return emb.astype(np.float32)

    def extract_crop(self, crop: np.ndarray) -> np.ndarray | None:
        """
        Extract embedding from a pre-cropped BGR person image.
        Used by the background enrichment thread which holds a copy of the crop.
        Serialised via _gpu_lock to prevent concurrent GPU access with extract_batch.
        Returns None if the crop is too small.
        """
        if crop.shape[0] < 30 or crop.shape[1] < 15:
            return None
        crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        crop_resized = cv2.resize(crop_rgb, (128, 256), interpolation=cv2.INTER_LINEAR)
        tensor = self._transform(crop_resized).unsqueeze(0).to(self.device)
        with self._gpu_lock:
            with torch.no_grad():
                emb = self._model(tensor)
        emb = emb.cpu().numpy().flatten()
        emb = emb / (np.linalg.norm(emb) + 1e-6)
        return emb.astype(np.float32)

    def extract_batch(self, frame: np.ndarray, boxes: np.ndarray) -> list[np.ndarray | None]:
        """
        Extract embeddings for multiple person crops in one GPU batch.
        Much faster than calling extract() in a loop.
        """
        if len(boxes) == 0:
            return []

        tensors = []
        valid_indices = []
        h, w = frame.shape[:2]

        for i, xyxy in enumerate(boxes):
            x1, y1, x2, y2 = map(int, xyxy)
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)

            crop = frame[y1:y2, x1:x2]
            if crop.shape[0] < 30 or crop.shape[1] < 15:
                continue

            crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            crop_resized = cv2.resize(crop_rgb, (128, 256), interpolation=cv2.INTER_LINEAR)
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
