"""
Recognition core — loads known_faces.pkl, matches a face in an image.

Usage (standalone test):
    python recognizer.py --image path/to/photo.jpg

Returns (name, confidence) for best face found, or ("unknown", score) if below threshold.
"""

import argparse
import pickle
from pathlib import Path

import cv2
import numpy as np

from face_utils import FaceAnalyzer

PKL        = Path(__file__).parent / "known_faces.pkl"
THRESHOLD  = 0.55   # cosine similarity — below this = unknown


class Recognizer:
    def __init__(self, analyzer: FaceAnalyzer | None = None):
        self.analyzer = analyzer or FaceAnalyzer()
        self.db: dict[str, np.ndarray] = self._load_db()

    def _load_db(self) -> dict:
        if not PKL.exists():
            raise FileNotFoundError(
                f"known_faces.pkl not found.\n"
                "Run: python enroll.py --folder known_faces/"
            )
        with open(PKL, "rb") as f:
            return pickle.load(f)

    def reload(self):
        """Hot-reload the DB without restarting (add new persons at runtime)."""
        self.db = self._load_db()

    def identify(self, img: np.ndarray) -> tuple[str, float]:
        """
        Detect the best face in img, compare to all enrolled persons.
        Returns (name, confidence) — name is "unknown" if below threshold.
        """
        emb, det_conf = self.analyzer.best_face(img)

        if emb is None:
            return "unknown", 0.0

        name, score = self._match(emb)

        if score < THRESHOLD:
            return "unknown", score

        return name, score

    def identify_embedding(self, emb: np.ndarray) -> tuple[str, float]:
        """
        Match a pre-computed embedding directly (used by inference.py).
        """
        name, score = self._match(emb)
        if score < THRESHOLD:
            return "unknown", score
        return name, score

    def _match(self, emb: np.ndarray) -> tuple[str, float]:
        """
        Cosine similarity against ALL individual enrollment embeddings.
        For each person, takes the MAX score across their photos.
        Real person will score high against at least one photo.
        Impostor won't score high against ANY photo.
        """
        best_name  = "unknown"
        best_score = -1.0

        for name, known_embs in self.db.items():
            # known_embs is a list of embeddings (one per enrollment photo)
            if isinstance(known_embs, np.ndarray) and known_embs.ndim == 1:
                # Backwards compat: old format was a single averaged embedding
                max_score = float(np.dot(emb, known_embs))
            else:
                max_score = max(float(np.dot(emb, ke)) for ke in known_embs)

            if max_score > best_score:
                best_score = max_score
                best_name  = name

        return best_name, best_score


# ------------------------------------------------------------------ CLI test

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, help="Image to identify")
    args = parser.parse_args()

    img = cv2.imread(args.image)
    if img is None:
        print(f"Cannot read image: {args.image}")
        return

    print("Loading models...")
    rec = Recognizer()
    print(f"Enrolled persons: {list(rec.db.keys())}\n")

    name, conf = rec.identify(img)
    print(f"Result: {name}  (confidence {conf:.3f})")
    if name == "unknown":
        print("Below threshold — not recognised.")


if __name__ == "__main__":
    main()
