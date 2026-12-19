"""
M1 Test — GPU Stack Verification
Checks that every component needed for the attendance system is GPU-ready.
Run: python test_m1_gpu_stack.py
"""

import sys
import time

PASS = "[PASS]"
FAIL = "[FAIL]"


def check(label, fn):
    try:
        result = fn()
        print(f"  {PASS} {label}{': ' + str(result) if result else ''}")
        return True
    except Exception as e:
        print(f"  {FAIL} {label}: {e}")
        return False


print("\n=== M1: GPU Stack Verification ===\n")

failures = 0

# 1 — PyTorch CUDA
print("1. PyTorch + CUDA")
import torch

ok = check("torch imported", lambda: torch.__version__)
ok &= check("CUDA available", lambda: torch.cuda.is_available() or (_ for _ in ()).throw(RuntimeError("CUDA not available")))
ok &= check("GPU device", lambda: torch.cuda.get_device_name(0))
ok &= check("GPU memory test", lambda: (
    setattr(check, '_t', torch.rand(1000, 1000, device='cuda')),
    f"{torch.cuda.memory_allocated() / 1e6:.1f} MB allocated"
)[-1])
if not ok:
    failures += 1

# 2 — onnxruntime-gpu
print("\n2. onnxruntime-gpu")
import onnxruntime as ort

providers = ort.get_available_providers()

ok = check("onnxruntime imported", lambda: ort.__version__)
ok &= check("CUDAExecutionProvider", lambda: None if 'CUDAExecutionProvider' in providers else (_ for _ in ()).throw(RuntimeError("Not available")))
ok &= check("TensorrtExecutionProvider", lambda: None if 'TensorrtExecutionProvider' in providers else (_ for _ in ()).throw(RuntimeError("Not available")))
if not ok:
    failures += 1

# 3 — OpenCV face detection class
print("\n3. OpenCV face detection")
import cv2
import os

ok = check("cv2 imported", lambda: cv2.__version__)
ok &= check("FaceDetectorYN class available", lambda: None if hasattr(cv2, 'FaceDetectorYN') else (_ for _ in ()).throw(RuntimeError("Not available")))
ok &= check("Haar cascade fallback exists", lambda: None if os.path.exists(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml') else (_ for _ in ()).throw(RuntimeError("Not found")))
if not ok:
    failures += 1

# 4 — numpy
print("\n4. numpy")
import numpy as np

ok = check("numpy imported", lambda: np.__version__)
ok &= check("cosine similarity (5 embeddings)", lambda: (
    setattr(check, '_emb', np.random.rand(5, 512).astype(np.float32)),
    f"{(check._emb @ check._emb[0]) .shape} — OK"
)[-1])
if not ok:
    failures += 1

# 5 — SQLite (stdlib, no install)
print("\n5. SQLite")
import sqlite3

ok = check("sqlite3 imported", lambda: sqlite3.sqlite_version)
if not ok:
    failures += 1

# Summary
print("\n" + "=" * 36)
if failures == 0:
    print("  M1 PASSED — GPU stack is ready")
    print("  Next: M2 — download ArcFace ONNX model + run enrollment")
else:
    print(f"  M1 FAILED — {failures} component(s) need attention")
print("=" * 36 + "\n")

sys.exit(0 if failures == 0 else 1)
