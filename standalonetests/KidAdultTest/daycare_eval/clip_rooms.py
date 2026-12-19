"""Which Project3 clips show a room that is also in the teaching (daycare) set?
Both sets are compared in grey (Project3 is grey), whole pictures, SigLIP2 features.
Per clip: its picture most like any teaching picture. Writes clip_rooms.csv and
clip_rooms.jpg (each clip's best pair, most alike first) to judge by eye.
Usage: python -P clip_rooms.py <eval_set> <daycare data> <out folder>
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch

SET, DAY, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ages import AgeEngine  # noqa: E402
from taught import TaughtEngine  # noqa: E402

SIZE = (1138, 640)
eng = TaughtEngine(AgeEngine())


def grey(path):
    img = cv2.resize(cv2.imread(str(path)), SIZE, interpolation=cv2.INTER_LINEAR)
    return cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)


def feats(paths):
    out = []
    with torch.inference_mode():
        for s in range(0, len(paths), 32):
            rgb = [cv2.cvtColor(grey(p), cv2.COLOR_BGR2RGB) for p in paths[s:s + 32]]
            px = eng.proc(images=rgb, return_tensors="pt")["pixel_values"].to(eng.device, eng.dtype)
            v = eng.net(pixel_values=px).pooler_output.float()
            out.append(v / v.norm(dim=-1, keepdim=True))
    return torch.cat(out)


day = {}
for split in ("train", "valid", "test"):
    for p in sorted((DAY / split / "images").glob("*.jpg")):
        day.setdefault(p.name.split(".rf.")[0], p)
day_paths = list(day.values())
test_paths = sorted((SET / "valid" / "images").glob("*.jpg")) + sorted((SET / "test" / "images").glob("*.jpg"))
F_day, F_test = feats(day_paths), feats(test_paths)
sim = F_test @ F_day.T
best_val, best_idx = sim.max(1)

per_clip = defaultdict(list)
for i, p in enumerate(test_paths):
    per_clip[p.name.split("__")[1]].append((float(best_val[i]), p, day_paths[int(best_idx[i])]))
rows = sorted(((clip, max(v, key=lambda t: t[0]), len(v)) for clip, v in per_clip.items()),
              key=lambda r: -r[1][0])
with open(OUT / "clip_rooms.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["clip", "pictures", "likeness", "test_picture", "closest_teaching_picture"])
    for clip, (s, tp, dp), n in rows:
        w.writerow([clip, n, f"{s:.4f}", tp.name, dp.name])

tiles = []
for clip, (s, tp, dp), n in rows:
    a = cv2.resize(grey(tp), (240, 135))
    b = cv2.resize(grey(dp), (240, 135))
    pair = np.hstack([a, np.full((135, 3, 3), 255, np.uint8), b])
    cv2.rectangle(pair, (0, 0), (150, 20), (0, 0, 0), -1)
    cv2.putText(pair, f"clip {clip}  {s:.3f}", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    tiles.append(np.vstack([pair, np.full((6, pair.shape[1], 3), 60, np.uint8)]))
while len(tiles) % 3:
    tiles.append(np.zeros_like(tiles[0]))
sheet = np.vstack([np.hstack([t, np.full((t.shape[0], 10, 3), 60, np.uint8)] if False else tiles[i:i + 3])
                   for i, t in enumerate(tiles) if i % 3 == 0])
half = (len(sheet) // 2) // 141 * 141
cv2.imwrite(str(OUT / "clip_rooms_1.jpg"), sheet[:half], [cv2.IMWRITE_JPEG_QUALITY, 80])
cv2.imwrite(str(OUT / "clip_rooms_2.jpg"), sheet[half:], [cv2.IMWRITE_JPEG_QUALITY, 80])
for clip, (s, tp, dp), n in rows:
    print(f"clip {clip:>4}  {n:3d} pictures  likeness {s:.3f}")
