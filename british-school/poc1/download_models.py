"""
Download ONNX models required for the attendance system.
Run once: python download_models.py
"""

import urllib.request
from pathlib import Path

MODELS_DIR = Path(__file__).parent / "models"

MODELS = {
    "face_detection_yunet_2023mar.onnx": {
        "url": "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "size_kb": 227,
    },
    "w600k_r50.onnx": {
        "url": "https://huggingface.co/public-data/insightface/resolve/main/models/buffalo_l/w600k_r50.onnx",
        "size_kb": 170296,
    },
}


def _progress(count, block_size, total_size):
    if total_size > 0:
        pct = min(count * block_size * 100 // total_size, 100)
        bar = "#" * (pct // 5) + "-" * (20 - pct // 5)
        print(f"\r  [{bar}] {pct:3d}%", end="", flush=True)


def download(name, info):
    path = MODELS_DIR / name
    if path.exists() and path.stat().st_size > 100_000:
        print(f"  Already exists: {name}  ({path.stat().st_size // 1024} KB)")
        return True
    print(f"  Downloading {name}  (~{info['size_kb']} KB)...")
    try:
        urllib.request.urlretrieve(info["url"], path, reporthook=_progress)
        print(f"\n  Saved: {path.stat().st_size // 1024} KB")
        return True
    except Exception as e:
        print(f"\n  FAILED: {e}")
        if path.exists():
            path.unlink()
        return False


if __name__ == "__main__":
    print("\nDownloading attendance system models\n")
    MODELS_DIR.mkdir(exist_ok=True)

    ok = True
    for name, info in MODELS.items():
        ok &= download(name, info)

    print()
    if ok:
        print("All models ready.\n")
    else:
        print("Some downloads failed. Check your connection and retry.\n")
        raise SystemExit(1)
