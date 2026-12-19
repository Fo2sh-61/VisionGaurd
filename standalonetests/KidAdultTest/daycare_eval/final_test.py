"""Final test of the taught child/adult model on a dataset it was never taught on.

Runs the APP'S OWN code (taught.TaughtEngine) on every labelled person, exactly as
the daycare tests: picture stretched to 1138 x 640, person box cut out, read.
Also checks that no test picture repeats a teaching picture: SigLIP2 features of
each whole test picture against all 1,444 daycare teaching pictures; the closest
pairs are put side by side in overlap_check.jpg to look at by eye.

Input: <dataset> with valid/ and/or test/ folders (images/, labels/), labels
already as 0 = adult, 1 = child (prepare_project3.py makes them).
Writes <out>/taught.csv (for score.py) and <out>/overlap.csv.
Usage: python -P final_test.py <dataset> <daycare_eval folder> <out folder>
"""
import csv
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch

DATA, EVAL, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(EVAL.parent))
from ages import AgeEngine  # noqa: E402
from taught import TaughtEngine  # noqa: E402

SIZE = (1138, 640)
CLASSES = {0: "adult", 1: "child"}


def frames():
    out = []
    for split in ("train", "valid", "test"):
        for img in sorted((DATA / split / "images").glob("*.jpg")) if (DATA / split / "images").is_dir() else []:
            out.append((img, DATA / split / "labels" / (img.stem + ".txt")))
    return out


def labels(path, w, h):
    out = []
    for line in path.read_text().split("\n") if path.exists() else []:
        p = line.split()
        if len(p) != 5 or int(p[0]) not in CLASSES:
            continue
        c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
        x1, y1 = max(0, round((cx - bw / 2) * w)), max(0, round((cy - bh / 2) * h))
        x2, y2 = min(w, round((cx + bw / 2) * w)), min(h, round((cy + bh / 2) * h))
        if x2 - x1 >= 4 and y2 - y1 >= 4:
            out.append(((x1, y1, x2, y2), CLASSES[c]))
    return out


engine = TaughtEngine(AgeEngine())
taught_frames = torch.tensor(np.load(EVAL / "siglip2_features.npz")["frame_emb"].astype(np.float32),
                             device=engine.device)
taught_keys = np.load(EVAL / "siglip2_features.npz")["keys"]


def frame_features(bgr):
    with torch.inference_mode():
        px = engine.proc(images=[cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)], return_tensors="pt")["pixel_values"]
        v = engine.net(pixel_values=px.to(engine.device, engine.dtype)).pooler_output.float()
        return v / v.norm(dim=-1, keepdim=True)


todo = frames()
start = time.time()
closest = []
with open(OUT / "taught.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["picture", "labelled_as", "box_w", "box_h", "p_child", "all_groups"])
    for n, (img, lab) in enumerate(todo):
        src = cv2.imread(str(img))
        if src is None:
            continue
        frame = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
        sims = (frame_features(frame) @ taught_frames.T)[0]
        j = int(sims.argmax())
        closest.append((img, float(sims[j]), str(taught_keys[j])))
        people = labels(lab, *SIZE)
        if not people:
            continue
        crops = [frame[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in people]
        for ((x1, y1, x2, y2), c), p in zip(people, engine.chances(crops)):
            w.writerow([img.name.split(".rf.")[0], c, x2 - x1, y2 - y1, f"{p:.4f}", ""])
        if n % 100 == 0:
            print(f"{n + 1} / {len(todo)} pictures, {time.time() - start:.0f} s", flush=True)

with open(OUT / "overlap.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["test_picture", "closest_teaching_picture", "likeness"])
    for img, s, k in sorted(closest, key=lambda t: -t[1]):
        w.writerow([img.name, k, f"{s:.4f}"])
sims = np.array([s for _, s, _ in closest])
print(f"likeness to the closest teaching picture: middle {np.median(sims):.3f}, highest {sims.max():.3f}, "
      f"pictures above 0.95: {(sims > 0.95).sum()}, above 0.90: {(sims > 0.90).sum()} of {len(sims)}")

# The 6 closest pairs side by side, to judge by eye whether any is the same room.
paths = {}
DAY = Path(r"E:\VG-testdata\daycare\data")
for split in ("train", "valid", "test"):
    for p in (DAY / split / "images").glob("*.jpg"):
        paths.setdefault(p.name.split(".rf.")[0], p)
rows = []
for img, s, k in sorted(closest, key=lambda t: -t[1])[:6]:
    a = cv2.resize(cv2.imread(str(img)), (400, 225))
    b = cv2.resize(cv2.imread(str(paths[k])), (400, 225))
    cv2.putText(a, f"test, likeness {s:.3f}", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(b, "closest teaching picture", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
    rows.append(np.hstack([a, np.full((225, 6, 3), 255, np.uint8), b]))
cv2.imwrite(str(OUT / "overlap_check.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
print(f"done {len(todo)} pictures in {time.time() - start:.0f} s")
