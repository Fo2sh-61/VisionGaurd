"""
M3 Test — Static recognition (no camera needed).

Tests:
  1. Known person photo  -> correct name, confidence > 0.50
  2. Heavily blurred photo -> "unknown" (not a wrong confident guess)
  3. Random noise image  -> "unknown"
  4. Second known photo  -> same name (consistency across photos)

Run: python test_m3_recognition.py
"""

import sys
import pickle
from pathlib import Path

import cv2
import numpy as np

PASS = "[PASS]"
FAIL = "[FAIL]"
SKIP = "[SKIP]"

print("\n=== M3: Static Recognition Test ===\n")

# Load enrolled persons
PKL = Path(__file__).parent / "known_faces.pkl"
if not PKL.exists():
    print("known_faces.pkl not found. Run enroll.py first.")
    sys.exit(1)

with open(PKL, "rb") as f:
    db = pickle.load(f)

names   = list(db.keys())
kf_root = Path(__file__).parent / "known_faces"
print(f"Enrolled: {names}\n")

# Load recognizer
from recognizer import Recognizer
rec = Recognizer()

failures = 0

# ------------------------------------------------------------------ Test 1
# Known person photo -> recognised correctly
print("1. Known person recognised")

for name in names:
    person_dir = kf_root / name
    photos = sorted(person_dir.glob("*"))
    photos = [p for p in photos if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp"}]

    if not photos:
        print(f"  {SKIP} {name}: no photos found in known_faces/{name}/")
        continue

    # Use last photo (least likely to be the "average" the model memorised)
    test_photo = photos[-1]
    img = cv2.imread(str(test_photo))

    result_name, conf = rec.identify(img)

    if result_name == name and conf >= 0.50:
        print(f"  {PASS} {name}: identified as '{result_name}'  (confidence {conf:.3f})")
    elif result_name == name and conf < 0.50:
        print(f"  {FAIL} {name}: correct name but low confidence ({conf:.3f} < 0.50)")
        failures += 1
    else:
        print(f"  {FAIL} {name}: identified as '{result_name}' instead (confidence {conf:.3f})")
        failures += 1

# ------------------------------------------------------------------ Test 2
# Blurred known photo -> should return unknown (too degraded to be confident)
print("\n2. Heavily blurred photo -> unknown")

for name in names:
    person_dir = kf_root / name
    photos = sorted(p for p in person_dir.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not photos:
        print(f"  {SKIP} {name}: no photos")
        continue

    img = cv2.imread(str(photos[0]))
    # Apply extreme blur — face should become unrecognisable
    blurred = cv2.GaussianBlur(img, (99, 99), 30)

    result_name, conf = rec.identify(blurred)

    # Two acceptable outcomes: unknown (best) or low confidence match
    if result_name == "unknown":
        print(f"  {PASS} {name}: blurred -> 'unknown'  (score {conf:.3f})")
    elif conf < 0.55:
        # Matched but with low confidence — borderline acceptable for extreme blur
        print(f"  {PASS} {name}: blurred -> '{result_name}' with low conf {conf:.3f} (borderline ok)")
    else:
        print(f"  {FAIL} {name}: blurred -> high-confidence match '{result_name}' ({conf:.3f}) — threshold may be too low")
        failures += 1

# ------------------------------------------------------------------ Test 3
# Random noise -> unknown
print("\n3. Random noise image -> unknown")

noise = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
result_name, conf = rec.identify(noise)

if result_name == "unknown":
    print(f"  {PASS} Noise -> 'unknown'  (score {conf:.3f})")
else:
    print(f"  {FAIL} Noise -> '{result_name}' ({conf:.3f}) — false positive")
    failures += 1

# ------------------------------------------------------------------ Test 4
# All photos of same person -> all return same name (consistency)
print("\n4. Consistency across all photos of same person")

for name in names:
    person_dir = kf_root / name
    photos = sorted(p for p in person_dir.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if len(photos) < 2:
        print(f"  {SKIP} {name}: need at least 2 photos for consistency test")
        continue

    results = []
    for p in photos:
        img = cv2.imread(str(p))
        rname, conf = rec.identify(img)
        results.append((p.name, rname, conf))

    correct = sum(1 for _, rn, _ in results if rn == name)
    total   = len(results)
    confs   = [c for _, _, c in results]

    for fname, rname, conf in results:
        mark = "ok" if rname == name else "WRONG"
        print(f"    [{mark}] {fname}: '{rname}'  ({conf:.3f})")

    if correct == total:
        print(f"  {PASS} {name}: {correct}/{total} photos correct  (avg conf {np.mean(confs):.3f})")
    elif correct >= total * 0.75:
        print(f"  {PASS} {name}: {correct}/{total} photos correct  (>=75% pass)")
    else:
        print(f"  {FAIL} {name}: only {correct}/{total} photos correct")
        failures += 1

# ------------------------------------------------------------------ Summary
print("\n" + "=" * 38)
if failures == 0:
    print("  M3 PASSED -- recognition core works")
    print("  Next: M4 -- sharpness selector (frame buffer)")
else:
    print(f"  M3 FAILED -- {failures} check(s) failed")
    print("  Try: lower THRESHOLD in recognizer.py, or add more enrollment photos")
print("=" * 38 + "\n")

sys.exit(0 if failures == 0 else 1)
