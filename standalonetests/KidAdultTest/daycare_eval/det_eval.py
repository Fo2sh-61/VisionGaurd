"""Score a child/adult DETECTOR (finds people and calls child/adult in one go) on
the labelled daycare dataset. Pictures stretched back to 16:9 (1138 x 640), as in
the other tests. Each labelled person is matched to at most one detection
(box overlap >= 50 %); unmatched = "not found" (no reading).
Writes <out>/<name>.csv with one row per labelled person.
Usage: python -P det_eval.py <name> <weights.pt> <dataset folder> <out folder>
"""
import csv
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

NAME, WEIGHTS, DATA, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
SIZE = (1138, 640)
CLASSES = {0: "adult", 1: "child"}
CONF = 0.35  # the model card's own setting


def frames():
    seen, out = set(), []
    for split in ("train", "valid", "test"):
        for img in sorted((DATA / split / "images").glob("*.jpg")):
            key = img.name.split(".rf.")[0]
            if key not in seen:
                seen.add(key)
                out.append((img, DATA / split / "labels" / (img.stem + ".txt")))
    return out


def labels(path, w, h):
    boxes, cls = [], []
    for line in path.read_text().split("\n"):
        p = line.split()
        if len(p) != 5:
            continue
        c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
        x1, y1 = max(0, round((cx - bw / 2) * w)), max(0, round((cy - bh / 2) * h))
        x2, y2 = min(w, round((cx + bw / 2) * w)), min(h, round((cy + bh / 2) * h))
        if x2 - x1 >= 4 and y2 - y1 >= 4:
            boxes.append((x1, y1, x2, y2))
            cls.append(CLASSES[c])
    return np.array(boxes, float).reshape(-1, 4), cls


def iou(a, b):
    lt = np.maximum(a[:, None, :2], b[None, :, :2])
    rb = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.clip(rb - lt, 0, None).prod(2)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (area_a[:, None] + area_b[None, :] - inter + 1e-9)


def main():
    from ultralytics import YOLO
    model = YOLO(WEIGHTS)
    names = model.names
    child_id = [k for k, v in names.items() if v == "child"][0]
    todo = frames()
    start = time.time()
    extra_boxes = 0
    with open(OUT / f"{NAME}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["picture", "labelled_as", "box_w", "box_h", "found", "called", "p_child"])
        for n, (img, lab) in enumerate(todo):
            src = cv2.imread(str(img))
            if src is None:
                continue
            frame = cv2.resize(src, SIZE, interpolation=cv2.INTER_LINEAR)
            gt, cls = labels(lab, *SIZE)
            if not len(gt):
                continue
            r = model.predict(frame, conf=CONF, agnostic_nms=True, verbose=False, device=0, half=True)[0]
            pb = r.boxes.xyxy.cpu().numpy() if len(r.boxes) else np.zeros((0, 4))
            pc = r.boxes.cls.cpu().numpy().astype(int) if len(r.boxes) else np.zeros(0, int)
            pf = r.boxes.conf.cpu().numpy() if len(r.boxes) else np.zeros(0)
            match = {}
            if len(pb):
                m = iou(gt, pb)
                rows, cols = linear_sum_assignment(m, maximize=True)
                match = {int(i): int(j) for i, j in zip(rows, cols) if m[i, j] >= 0.5}
            extra_boxes += len(pb) - len(match)
            for i, (b, c) in enumerate(zip(gt, cls)):
                j = match.get(i)
                if j is None:
                    w.writerow([img.name.split(".rf.")[0], c, int(b[2] - b[0]), int(b[3] - b[1]), 0, "", ""])
                else:
                    called = names[pc[j]]
                    p_child = pf[j] if pc[j] == child_id else 1 - pf[j]
                    w.writerow([img.name.split(".rf.")[0], c, int(b[2] - b[0]), int(b[3] - b[1]), 1, called,
                                f"{p_child:.4f}"])
            if n % 50 == 0 or n == len(todo) - 1:
                (OUT / f"{NAME}_progress.txt").write_text(f"{n + 1} / {len(todo)} pictures, {time.time() - start:.0f} s\n")
    (OUT / f"{NAME}_progress.txt").write_text(
        f"done {len(todo)} pictures in {time.time() - start:.0f} s; detections not matching a labelled person: {extra_boxes}\n")


if __name__ == "__main__":
    main()
