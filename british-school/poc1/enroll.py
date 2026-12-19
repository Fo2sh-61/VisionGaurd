"""
Enrollment script — builds known_faces.pkl from a folder of person photos.

Usage:
    python enroll.py --folder known_faces/

Folder structure:
    known_faces/
        Ahmed/
            1.jpg, 2.jpg, 3.jpg ...
        Sara/
            1.jpg, 2.jpg, 3.jpg ...

Output:
    known_faces.pkl  — dict {name: list[embedding (512,)]}
"""

import argparse
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np

from face_utils import FaceAnalyzer

SUPPORTED = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
OUTPUT    = Path(__file__).parent / "known_faces.pkl"


def enroll_person(name: str, photos: list[Path], analyzer: FaceAnalyzer) -> list[np.ndarray] | None:
    embeddings = []

    for photo_path in sorted(photos):
        img = cv2.imread(str(photo_path))
        if img is None:
            print(f"    [skip] Cannot read {photo_path.name}")
            continue

        emb, conf = analyzer.best_face(img)
        if emb is None:
            print(f"    [skip] No face detected in {photo_path.name}")
            continue

        embeddings.append(emb.astype(np.float32))
        print(f"    [ok]   {photo_path.name}  (confidence {conf:.2f})")

    if not embeddings:
        print(f"    [warn] No valid faces — {name} skipped\n")
        return None

    print(f"    Enrolled: {len(embeddings)}/{len(photos)} photos used\n")
    return embeddings


def main():
    parser = argparse.ArgumentParser(description="Enroll known persons")
    parser.add_argument("--folder", required=True, help="Path to known_faces/ folder")
    args = parser.parse_args()

    folder = Path(args.folder)
    if not folder.exists():
        print(f"Folder not found: {folder}")
        sys.exit(1)

    person_dirs = sorted([d for d in folder.iterdir() if d.is_dir()])
    if not person_dirs:
        print(f"No subfolders found in {folder}. Create one folder per person.")
        sys.exit(1)

    print("\nLoading face analyzer (first run downloads TRT cache)...")
    analyzer = FaceAnalyzer()
    print("Ready.\n")

    db: dict[str, np.ndarray] = {}

    for person_dir in person_dirs:
        name   = person_dir.name
        photos = [p for p in person_dir.iterdir() if p.suffix.lower() in SUPPORTED]

        print(f"  {name}  ({len(photos)} photo(s))")

        if not photos:
            print(f"    [warn] No photos found — skipping\n")
            continue

        emb = enroll_person(name, photos, analyzer)
        if emb is not None:
            db[name] = emb

    if not db:
        print("No persons enrolled.")
        sys.exit(1)

    with open(OUTPUT, "wb") as f:
        pickle.dump(db, f)

    print(f"Saved {len(db)} person(s) to {OUTPUT}")
    print(f"Names: {list(db.keys())}\n")


if __name__ == "__main__":
    main()
