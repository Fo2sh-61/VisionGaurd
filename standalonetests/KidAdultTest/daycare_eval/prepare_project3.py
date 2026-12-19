"""Make a clean test set from Roboflow 'Project3' v1 (workspace2-ys4oh, CC BY 4.0).

Its labels '0' and '1' mean caregiver/child in some clips and child/caregiver in
others (see project3_clips.py). Decided from the boxes alone, no model:
  - per picture: kids' label = the one with more boxes (kids outnumber caregivers)
    AND the other label has the taller boxes (adults are bigger); both must agree
  - a picture without that clear evidence takes its clip's answer (the number
    after 'G1234__' in the file name), only if 90 % of the clip's clear pictures
    agree; otherwise it is left out 'caregiver'/'child' map directly;
'-1' is left out. Only valid/ and test/ are used: Roboflow rotated and blurred
the train/ pictures.
Writes <out>/{valid,test}/{images,labels} with 0 = adult, 1 = child, and
<out>/check.jpg (9 random pictures drawn as adult/child, to look at by eye).
Usage: python -P prepare_project3.py <data folder> <out folder>
"""
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

DATA, OUT = Path(sys.argv[1]), Path(sys.argv[2])
CAREGIVER, CHILD = 3, 4

def picture_kid_label(rows):
    """The file's class id (1 = '0', 2 = '1') that means 'kid' in this picture, when both
    checks agree inside it: more boxes, and the OTHER label has the taller boxes."""
    h = {1: [], 2: []}
    for r in rows:
        if int(r[0]) in (1, 2):
            h[int(r[0])].append(float(r[4]))
    if not h[1] or not h[2]:
        return None
    by_count = 1 if len(h[1]) > len(h[2]) else 2 if len(h[2]) > len(h[1]) else None
    by_height = 2 if np.mean(h[1]) > np.mean(h[2]) else 1 if np.mean(h[2]) > np.mean(h[1]) else None
    return by_count if by_count is not None and by_count == by_height else None


items, votes = [], defaultdict(list)
for split in ("valid", "test"):
    for lab in sorted((DATA / split / "labels").glob("*.txt")):
        rows = [line.split() for line in lab.read_text().split("\n") if len(line.split()) == 5]
        pk = picture_kid_label(rows)
        items.append((split, lab, rows, pk))
        if pk is not None:
            votes[lab.name.split("__")[1]].append(pk)

# A clip's own answer, for its pictures that show no clear evidence: only if at
# least 90 % of its clear pictures agree.
kid_label = {}
for clip, v in votes.items():
    top = max((1, 2), key=v.count)
    kid_label[clip] = top if v.count(top) >= 0.9 * len(v) else None
left_clips = sorted(c for c, k in kid_label.items() if k is None)
flipped = sum(1 for _, lab, _, pk in items
              if pk is not None and kid_label.get(lab.name.split("__")[1]) not in (None, pk))
print(f"pictures whose own evidence disagrees with their clip (kept, using their own): {flipped}")

kept_pics, kept = 0, {"adult": 0, "child": 0}
for split, lab, rows, pk in items:
    k = pk if pk is not None else kid_label.get(lab.name.split("__")[1])
    out_rows = []
    for r in rows:
        c = int(r[0])
        if c == CAREGIVER:
            new = 0
        elif c == CHILD:
            new = 1
        elif c in (1, 2) and k is not None:
            new = 1 if c == k else 0
        else:
            continue
        out_rows.append(" ".join([str(new)] + r[1:]))
        kept["child" if new else "adult"] += 1
    if not out_rows:
        continue
    (OUT / split / "images").mkdir(parents=True, exist_ok=True)
    (OUT / split / "labels").mkdir(parents=True, exist_ok=True)
    shutil.copy2(DATA / split / "images" / (lab.stem + ".jpg"), OUT / split / "images" / (lab.stem + ".jpg"))
    (OUT / split / "labels" / lab.name).write_text("\n".join(out_rows) + "\n")
    kept_pics += 1
print(f"clips: {len(votes)}, not consistent enough to fill gaps: {len(left_clips)} {left_clips}")
print(f"kept {kept_pics} pictures: {kept['child']} kids, {kept['adult']} adults")

# By-eye check: 9 random kept pictures, green = adult, magenta = child.
labs = sorted((OUT / "test" / "labels").glob("*.txt")) + sorted((OUT / "valid" / "labels").glob("*.txt"))
random.seed(11)
tiles = []
for lab in random.sample(labs, 9):
    img = cv2.resize(cv2.imread(str(lab.parent.parent / "images" / (lab.stem + ".jpg"))), (520, 520))
    for line in lab.read_text().split("\n"):
        p = line.split()
        if len(p) != 5:
            continue
        cx, cy, bw, bh = (float(v) * 520 for v in p[1:])
        col, word = ((0, 220, 0), "adult") if p[0] == "0" else ((255, 0, 255), "kid")
        cv2.rectangle(img, (int(cx - bw / 2), int(cy - bh / 2)), (int(cx + bw / 2), int(cy + bh / 2)), col, 2)
        cv2.putText(img, word, (int(cx - bw / 2) + 2, max(12, int(cy - bh / 2) - 3)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, col, 2, cv2.LINE_AA)
    tiles.append(img)
cv2.imwrite(str(OUT / "check.jpg"), np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, 9, 3)]),
            [cv2.IMWRITE_JPEG_QUALITY, 80])
print("by-eye check:", OUT / "check.jpg")
