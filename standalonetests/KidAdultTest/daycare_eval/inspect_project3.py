"""Count Project3's classes and draw examples of each, to learn what '-1', '0', '1' mean.
Usage: python -P inspect_project3.py <data folder> <out jpg>
"""
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

DATA, OUT = Path(sys.argv[1]), Path(sys.argv[2])
NAMES = ["-1", "0", "1", "caregiver", "child"]
COLS = [(0, 0, 255), (0, 255, 255), (255, 0, 255), (255, 128, 0), (0, 255, 0)]
for split in ("train", "valid", "test"):
    c, h = Counter(), {k: [] for k in range(5)}
    pics_with = Counter()
    for lab in (DATA / split / "labels").glob("*.txt"):
        seen = set()
        for line in lab.read_text().split("\n"):
            p = line.split()
            if len(p) == 5:
                k = int(p[0])
                c[k] += 1
                h[k].append(float(p[4]) * 416)
                seen.add(k)
        for k in seen:
            pics_with[k] += 1
    print(split, {NAMES[k]: c[k] for k in range(5)}, "| pictures holding each:",
          {NAMES[k]: pics_with[k] for k in range(5)},
          "| median box height px:", {NAMES[k]: round(float(np.median(v)), 0) for k, v in h.items() if v})

# Examples: for each class, 2 valid pictures that hold it, all boxes drawn with class names.
tiles = []
labs = sorted((DATA / "valid" / "labels").glob("*.txt"))
for k in range(5):
    found = 0
    for lab in labs:
        rows = [line.split() for line in lab.read_text().split("\n") if len(line.split()) == 5]
        if not any(int(r[0]) == k for r in rows):
            continue
        img = cv2.imread(str(DATA / "valid" / "images" / (lab.stem + ".jpg")))
        img = cv2.resize(img, (624, 624))
        for r in rows:
            q = int(r[0])
            cx, cy, bw, bh = (float(v) * 624 for v in r[1:])
            x1, y1, x2, y2 = int(cx - bw / 2), int(cy - bh / 2), int(cx + bw / 2), int(cy + bh / 2)
            cv2.rectangle(img, (x1, y1), (x2, y2), COLS[q], 2)
            cv2.putText(img, NAMES[q], (x1 + 2, max(12, y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLS[q], 2, cv2.LINE_AA)
        cv2.putText(img, f"example of '{NAMES[k]}'", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
        tiles.append(img)
        found += 1
        if found == 2:
            break
while len(tiles) % 3:
    tiles.append(np.zeros_like(tiles[0]))
grid = np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)])
cv2.imwrite(str(OUT), grid, [cv2.IMWRITE_JPEG_QUALITY, 80])
print("examples:", OUT)
