"""
M4 Test — Sharpness selector and frame buffer (no camera needed).

Tests:
  1. Sharpest frame is always selected from a mixed buffer
  2. Selection overhead < 2ms for 10 frames
  3. Buffer rolls correctly (old frames dropped, maxlen respected)
  4. Unknown track returns None
  5. Multiple tracks are independent

Run: python test_m4_sharpness.py
"""

import sys
import time
import numpy as np
import cv2
from frame_buffer import FrameBuffer, sharpness

PASS = "[PASS]"
FAIL = "[FAIL]"

print("\n=== M4: Sharpness Selector + Frame Buffer ===\n")
failures = 0


def make_sharp(h=480, w=640) -> np.ndarray:
    """Synthetic sharp frame: high-frequency grid pattern."""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[::4, :] = 255
    img[:, ::4] = 255
    return img


def make_blurry(sigma=15, h=480, w=640) -> np.ndarray:
    """Synthetic blurry frame: smooth gradient."""
    img = np.random.randint(100, 180, (h, w, 3), dtype=np.uint8)
    return cv2.GaussianBlur(img, (0, 0), sigma)


# ------------------------------------------------------------------ Test 1
# Sharpest frame always selected
print("1. Sharpest frame selected from mixed buffer")

SHARP_IDX = [2, 5, 9]  # positions of the sharp frames in a 10-frame buffer

for sharp_pos in SHARP_IDX:
    fb = FrameBuffer(maxlen=10)
    track_id = 42

    sharp_frame = make_sharp()
    for i in range(10):
        if i == sharp_pos:
            fb.push(track_id, sharp_frame)
        else:
            fb.push(track_id, make_blurry(sigma=20))

    selected = fb.best(track_id)
    sharp_score   = sharpness(sharp_frame)
    selected_score = sharpness(selected)

    if selected_score >= sharp_score * 0.95:   # allow 5% tolerance
        print(f"  {PASS} Sharp at pos {sharp_pos}: selected score {selected_score:.1f} >= {sharp_score:.1f}")
    else:
        print(f"  {FAIL} Sharp at pos {sharp_pos}: selected {selected_score:.1f}, expected ~{sharp_score:.1f}")
        failures += 1

# ------------------------------------------------------------------ Test 2
# Overhead < 2ms for 10 frames
print("\n2. Selection overhead < 2ms for 10 frames")

fb = FrameBuffer(maxlen=10)
for i in range(10):
    fb.push(1, make_blurry() if i < 9 else make_sharp())

RUNS = 200
t0 = time.perf_counter()
for _ in range(RUNS):
    fb.best(1)
elapsed_ms = (time.perf_counter() - t0) * 1000 / RUNS
# Note: push() cost is ~0.3ms/frame (paid during inference loop, not here)

if elapsed_ms < 2.0:
    print(f"  {PASS} Average selection time: {elapsed_ms:.3f}ms  (< 2ms)")
else:
    print(f"  {FAIL} Average selection time: {elapsed_ms:.3f}ms  (too slow)")
    failures += 1

# ------------------------------------------------------------------ Test 3
# Buffer rolls — maxlen respected, oldest frames dropped
print("\n3. Buffer rolls correctly (maxlen=5)")

fb = FrameBuffer(maxlen=5)
# Push 8 frames — only last 5 should remain
for i in range(8):
    frame = np.full((100, 100, 3), i * 30, dtype=np.uint8)
    fb.push(99, frame)

buf = fb._buffers[99]
if len(buf) == 5:
    print(f"  {PASS} Buffer length = 5 after 8 pushes")
else:
    print(f"  {FAIL} Buffer length = {len(buf)} (expected 5)")
    failures += 1

# Oldest frame value should be i=3 (frames 0-2 were dropped)
oldest_val = int(buf[0][1].mean())  # buf stores (score, frame) tuples
expected   = 3 * 30   # frame index 3
if abs(oldest_val - expected) < 5:
    print(f"  {PASS} Oldest frame is correct (value ~{oldest_val})")
else:
    print(f"  {FAIL} Oldest frame value {oldest_val}, expected ~{expected}")
    failures += 1

# ------------------------------------------------------------------ Test 4
# Unknown track returns None
print("\n4. Unknown track returns None")

fb = FrameBuffer()
result = fb.best(track_id=9999)
if result is None:
    print(f"  {PASS} best() for unknown track returns None")
else:
    print(f"  {FAIL} Expected None, got {type(result)}")
    failures += 1

# ------------------------------------------------------------------ Test 5
# Multiple tracks are independent
print("\n5. Multiple tracks are independent")

fb = FrameBuffer(maxlen=10)

sharp_a = make_sharp()
sharp_b = np.full((480, 640, 3), 128, dtype=np.uint8)  # flat = blurry

# Track 1: mix of blurry + sharp_a
for i in range(9):
    fb.push(1, make_blurry(sigma=25))
fb.push(1, sharp_a)

# Track 2: all flat (blurry)
for i in range(10):
    fb.push(2, sharp_b)

best_1 = fb.best(1)
best_2 = fb.best(2)

score_1 = sharpness(best_1)
score_2 = sharpness(best_2)

if score_1 > score_2:
    print(f"  {PASS} Track 1 best ({score_1:.1f}) > Track 2 best ({score_2:.1f}) — independent")
else:
    print(f"  {FAIL} Track scores: {score_1:.1f} vs {score_2:.1f} — tracks may be sharing state")
    failures += 1

# ------------------------------------------------------------------ Summary
print("\n" + "=" * 44)
if failures == 0:
    print("  M4 PASSED -- sharpness selector works")
    print("  Next: M5 -- live integration into inference loop")
else:
    print(f"  M4 FAILED -- {failures} check(s) failed")
print("=" * 44 + "\n")

sys.exit(0 if failures == 0 else 1)
