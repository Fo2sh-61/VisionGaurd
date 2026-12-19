"""How much do grey, small pictures cost the taught model? Same daycare pictures and
same labels, three ways: as they are (colour), grey, and grey squeezed to 416 x 416
first (exactly how Project3 was made). Labels never change, so any drop is the
picture format alone. (These are the model's own teaching pictures, so all three
numbers are high; the DIFFERENCE is what matters.)
Usage: python -P grey_cost.py <daycare data> <out csv>
"""
import csv
import sys
import time
from pathlib import Path

import cv2
import numpy as np

DATA, OUT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ages import AgeEngine  # noqa: E402
from taught import TaughtEngine  # noqa: E402

SIZE = (1138, 640)
eng = TaughtEngine(AgeEngine())


def variants(src):
    colour = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
    g = cv2.cvtColor(cv2.cvtColor(colour, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    small = cv2.resize(src, (416, 416), interpolation=cv2.INTER_LINEAR)
    small = cv2.cvtColor(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    return {"colour": colour, "grey": g, "grey_416": cv2.resize(small, SIZE, interpolation=cv2.INTER_LINEAR)}


seen, todo = set(), []
for split in ("train", "valid", "test"):
    for img in sorted((DATA / split / "images").glob("*.jpg")):
        key = img.name.split(".rf.")[0]
        if key not in seen:
            seen.add(key)
            todo.append((img, DATA / split / "labels" / (img.stem + ".txt")))

start = time.time()
with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["picture", "version", "labelled_as", "box_h", "p_child"])
    for n, (img, lab) in enumerate(todo):
        src = cv2.imread(str(img))
        boxes = []
        for line in lab.read_text().split("\n") if lab.exists() else []:
            p = line.split()
            if len(p) == 5 and p[0] in ("0", "1"):
                cx, cy, bw, bh = map(float, p[1:])
                x1, y1 = max(0, round((cx - bw / 2) * SIZE[0])), max(0, round((cy - bh / 2) * SIZE[1]))
                x2, y2 = min(SIZE[0], round((cx + bw / 2) * SIZE[0])), min(SIZE[1], round((cy + bh / 2) * SIZE[1]))
                if x2 - x1 >= 4 and y2 - y1 >= 4:
                    boxes.append(((x1, y1, x2, y2), "child" if p[0] == "1" else "adult"))
        if not boxes:
            continue
        for name, frame in variants(src).items():
            crops = [frame[y1:y2, x1:x2] for (x1, y1, x2, y2), _ in boxes]
            for ((x1, y1, x2, y2), c), pc in zip(boxes, eng.chances(crops)):
                w.writerow([img.name.split(".rf.")[0], name, c, y2 - y1, f"{pc:.4f}"])
        if n % 200 == 0:
            print(f"{n + 1} / {len(todo)} pictures, {time.time() - start:.0f} s", flush=True)


def separation(k, a):
    k, a = np.sort(np.asarray(k)), np.asarray(a)
    lo = np.searchsorted(k, a, side="left")
    hi = np.searchsorted(k, a, side="right")
    return float(((len(k) - hi) + 0.5 * (hi - lo)).sum() / (len(k) * len(a)))


rows = list(csv.DictReader(open(OUT, encoding="utf-8")))
for name in ("colour", "grey", "grey_416"):
    k = [float(r["p_child"]) for r in rows if r["version"] == name and r["labelled_as"] == "child"]
    a = [float(r["p_child"]) for r in rows if r["version"] == name and r["labelled_as"] == "adult"]
    print(f"{name:9} separation {100 * separation(k, a):5.1f} %  kids right {100 * np.mean(np.array(k) >= 0.5):5.1f} %"
          f"  adults right {100 * np.mean(np.array(a) < 0.5):5.1f} %  ({len(k)} kids, {len(a)} adults)")
print(f"done in {time.time() - start:.0f} s")
