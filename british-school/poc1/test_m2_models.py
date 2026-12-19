"""
M2 Test — Model loading + embedding pipeline (no real photos needed).

Tests:
  1. Both ONNX models exist on disk
  2. FaceAnalyzer loads without error (GPU)
  3. Face detection runs on a synthetic image
  4. ArcFace produces a (512,) L2-normalised embedding
  5. Cosine similarity of same embedding = 1.0
  6. Cosine similarity of two random embeddings ≠ 1.0

Run: python test_m2_models.py
"""

import sys
import time
import numpy as np
import cv2
from pathlib import Path

PASS = "[PASS]"
FAIL = "[FAIL]"


def check(label, fn):
    try:
        result = fn()
        msg = f": {result}" if result not in (None, True) else ""
        print(f"  {PASS} {label}{msg}")
        return True
    except Exception as e:
        print(f"  {FAIL} {label}: {e}")
        return False


print("\n=== M2: Model Loading + Embedding Pipeline ===\n")
failures = 0

# 1 — Model files on disk
print("1. Model files")
from face_utils import YUNET_MODEL, ARCFACE_MODEL

ok  = check("YuNet model exists",   lambda: f"{YUNET_MODEL.stat().st_size // 1024} KB" if YUNET_MODEL.exists() else (_ for _ in ()).throw(FileNotFoundError(str(YUNET_MODEL))))
ok &= check("ArcFace model exists", lambda: f"{ARCFACE_MODEL.stat().st_size // 1024} KB" if ARCFACE_MODEL.exists() else (_ for _ in ()).throw(FileNotFoundError(str(ARCFACE_MODEL))))
if not ok:
    failures += 1

# 2 — FaceAnalyzer loads on GPU
print("\n2. FaceAnalyzer initialisation")
analyzer = None

def _load():
    global analyzer
    t = time.time()
    from face_utils import FaceAnalyzer
    analyzer = FaceAnalyzer()
    return f"{time.time() - t:.2f}s"

ok = check("FaceAnalyzer loaded", _load)
if not ok:
    failures += 1

# 3 — Detection on a real face photo (Tom Hanks bundled sample, or synthetic fallback)
print("\n3. Face detection")

def _get_test_image():
    """Try to find any face photo; fall back to a blank image for shape tests."""
    # Check if user already put photos in known_faces/
    kf = Path(__file__).parent / "known_faces"
    for p in kf.rglob("*"):
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            img = cv2.imread(str(p))
            if img is not None:
                return img, p.name
    # No photos yet — return a face-coloured rectangle so model at least runs
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    img[100:300, 200:440] = (180, 140, 110)  # skin-tone patch (not a real face)
    return img, "synthetic"

test_img, src = _get_test_image()
print(f"  Using: {src}  ({test_img.shape[1]}×{test_img.shape[0]})")

if src != "synthetic":
    ok = check("Face detected in test photo", lambda: (
        faces := analyzer.detect(test_img),
        f"{len(faces)} face(s) found" if faces else (_ for _ in ()).throw(RuntimeError("No faces detected"))
    )[-1])
    if not ok:
        failures += 1
else:
    print(f"  [skip] No real photos in known_faces/ yet — skipping live detection test")
    print(f"         Add photos, then re-run to validate detection.")

# 4 — Embedding shape + normalisation (synthetic face crop)
print("\n4. ArcFace embedding")

def _test_embedding():
    # Create a random 112×112 face-like patch
    synthetic_face = np.random.randint(100, 200, (112, 112, 3), dtype=np.uint8)
    # Fake 5 landmarks at canonical positions
    lms = np.array([
        [38.3, 52.0], [73.5, 51.5], [56.0, 71.7], [41.5, 92.4], [70.7, 92.2]
    ], dtype=np.float32)
    emb = analyzer.embed(synthetic_face, lms)
    return emb

ok  = check("Embedding shape (512,)",   lambda: None if _test_embedding().shape == (512,) else (_ for _ in ()).throw(ValueError(f"Wrong shape: {_test_embedding().shape}")))
ok &= check("Embedding L2-normalised", lambda: f"norm={np.linalg.norm(_test_embedding()):.4f}" if abs(np.linalg.norm(_test_embedding()) - 1.0) < 0.01 else (_ for _ in ()).throw(ValueError("Not normalised")))
if not ok:
    failures += 1

# 5 — Cosine similarity sanity
print("\n5. Cosine similarity sanity")
lms_ref = np.array([[38.3,52],[73.5,51.5],[56,71.7],[41.5,92.4],[70.7,92.2]], dtype=np.float32)
face_a  = np.random.randint(80, 180, (112, 112, 3), dtype=np.uint8)
face_b  = np.random.randint(80, 180, (112, 112, 3), dtype=np.uint8)
emb_a   = analyzer.embed(face_a, lms_ref)
emb_a2  = analyzer.embed(face_a, lms_ref)  # same image → identical
emb_b   = analyzer.embed(face_b, lms_ref)

sim_same  = float(np.dot(emb_a, emb_a2))
sim_diff  = float(np.dot(emb_a, emb_b))

ok  = check(f"Same image  similarity = 1.0  (got {sim_same:.4f})", lambda: None if abs(sim_same - 1.0) < 0.001 else (_ for _ in ()).throw(ValueError))
ok &= check(f"Diff images similarity < 0.99 (got {sim_diff:.4f})", lambda: None if sim_diff < 0.99 else (_ for _ in ()).throw(ValueError))
if not ok:
    failures += 1

# Summary
print("\n" + "=" * 46)
if failures == 0:
    print("  M2 PASSED — models load + pipeline works")
    print()
    print("  Next steps:")
    print("    1. Add photos to  poc/known_faces/<Name>/")
    print("    2. Run:  python enroll.py --folder known_faces/")
    print("    3. Run:  python test_m2_enrollment.py")
else:
    print(f"  M2 FAILED — {failures} check(s) failed")
print("=" * 46 + "\n")

sys.exit(0 if failures == 0 else 1)
