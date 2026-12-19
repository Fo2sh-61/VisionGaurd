"""Does the app read people exactly as the tests did?
Runs the app's own TaughtEngine.chances on labelled daycare people and compares
with the saved step applied to the features stored by probe_embed.py.
Usage: python -P app_parity.py <dataset folder> <out folder> [pictures=40]
"""
import sys
from pathlib import Path

import cv2
import numpy as np

DATA, D = Path(sys.argv[1]), Path(sys.argv[2])
N = int(sys.argv[3]) if len(sys.argv) > 3 else 40
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ages import AgeEngine  # noqa: E402
from taught import TaughtEngine  # noqa: E402

z = np.load(D / "siglip2_features.npz")
step = np.load(D.parent / "models" / "kid_adult_teach" / "siglip2_child_adult.npz")
stored = 1 / (1 + np.exp(-(z["crop_emb"].astype(np.float32) @ step["weight"] * step["scale"] + step["bias"][0])))

paths = {}
for split in ("train", "valid", "test"):
    for img in (DATA / split / "images").glob("*.jpg"):
        paths.setdefault(img.name.split(".rf.")[0], (img, DATA / split / "labels" / (img.stem + ".txt")))

engine = TaughtEngine(AgeEngine())
app, ref = [], []
for fi in np.linspace(0, len(z["keys"]) - 1, N).round().astype(int):
    img, lab = paths[z["keys"][fi]]
    frame = cv2.resize(cv2.imread(str(img)), (1138, 640), interpolation=cv2.INTER_LINEAR)
    crops = []
    for line in lab.read_text().split("\n"):
        p = line.split()
        if len(p) != 5:
            continue
        cx, cy, bw, bh = map(float, p[1:])
        x1, y1 = max(0, round((cx - bw / 2) * 1138)), max(0, round((cy - bh / 2) * 640))
        x2, y2 = min(1138, round((cx + bw / 2) * 1138)), min(640, round((cy + bh / 2) * 640))
        if x2 - x1 >= 4 and y2 - y1 >= 4:
            crops.append(frame[y1:y2, x1:x2])
    idx = np.where(z["crop_frame"] == fi)[0]
    assert len(idx) == len(crops), (fi, len(idx), len(crops))
    app.extend(engine.chances(crops))
    ref.extend(stored[idx])
app, ref = np.array(app), np.array(ref)
diff = np.abs(app - ref)
print(f"{len(app)} people from {N} pictures: largest difference {diff.max():.4f}, middle {np.median(diff):.4f}; "
      f"same call (child/adult at 50 %): {((app >= 0.5) == (ref >= 0.5)).mean():.1%}")
