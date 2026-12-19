"""Run MiVOLO v2 (the kid/adult test app's engine) on the labelled daycare dataset.

The dataset's own person boxes are used as the people, so this measures the
age reading alone. The app's person finder (YOLOv8s) is run too, only to count
how many labelled people it would have found.

Two versions of every picture:
  as_is       the 640 x 640 picture as the dataset has it (squashed from the camera)
  widescreen  stretched back to 16:9 (1138 x 640), the usual camera shape

Reads E:\\VG-testdata\\daycare (never writes there). Writes only to this folder.
Usage: python -I run_eval.py <app folder> <dataset folder> <out folder>
"""
import csv
import random
import sys
import time
from pathlib import Path

APP, DATA, OUT = (Path(a) for a in sys.argv[1:4])
sys.path.insert(0, str(APP))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import ages  # noqa: E402

CLASSES = {0: "adult", 1: "child"}
VARIANTS = {"as_is": None, "widescreen": (1138, 640)}


def frames():
    seen, out = set(), []
    for split in ("train", "valid", "test"):
        for img in sorted((DATA / split / "images").glob("*.jpg")):
            key = img.name.split(".rf.")[0]
            if key in seen:
                continue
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
        if x2 - x1 >= 2 and y2 - y1 >= 2:
            boxes.append((x1, y1, x2, y2))
            cls.append(CLASSES[c])
    return np.array(boxes, int).reshape(-1, 4), cls


def read_given(engine, frame, people):
    """engine.analyse, but with the people given instead of found."""
    faces = engine._find_faces(frame)
    matched = engine._match_faces(people, faces)
    rows, face_pics, body_pics, idx = [], [], [], []
    for i in range(len(people)):
        fi = matched.get(i)
        face_pic = None
        if fi is not None:
            fx1, fy1, fx2, fy2 = faces[fi, :4].astype(int)
            face_pic = frame[fy1:fy2, fx1:fx2].copy() if fx2 > fx1 and fy2 > fy1 else None
        body_pic, why = engine._body_picture(frame, i, people, faces)
        if face_pic is None and body_pic is None:
            rows.append({"used": "", "why_none": why or "nothing to read", "age": None})
        else:
            rows.append({"used": "face + body" if face_pic is not None and body_pic is not None
                         else "face only" if face_pic is not None else "body only",
                         "why_none": "", "age": None})
            face_pics.append(face_pic)
            body_pics.append(body_pic)
            idx.append(i)
    if idx:
        for i, a in zip(idx, engine._ages(face_pics, body_pics)):
            rows[i]["age"] = max(0.0, a)
    return rows


def found_by_finder(engine, frame, people):
    found = engine._drop_double_boxes(engine._find_people(frame))
    iou = ages._iou_matrix(people, found)
    return (iou.max(axis=1) >= 0.5) if iou.shape[1] else np.zeros(len(people), bool)


def draw(frame, people, cls, rows):
    img = frame.copy()
    for (x1, y1, x2, y2), c, r in zip(people, cls, rows):
        col = (203, 80, 236) if c == "child" else (235, 140, 40)
        cv2.rectangle(img, (x1, y1), (x2, y2), col, 2)
        txt = f"{c[0].upper()} {r['age']:.0f}" if r["age"] is not None else f"{c[0].upper()} -"
        cv2.putText(img, txt, (x1 + 2, max(12, y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv2.putText(img, txt, (x1 + 2, max(12, y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "examples").mkdir(exist_ok=True)
    todo = frames()
    random.seed(7)
    show = set(random.sample(range(len(todo)), 16))
    engine = ages.AgeEngine()
    start = time.time()
    with open(OUT / "readings.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["picture", "version", "labelled_as", "box_w", "box_h", "finder_found",
                    "used", "age", "no_reading_because"])
        for n, (img_path, lab_path) in enumerate(todo):
            src = cv2.imread(str(img_path))
            if src is None:
                continue
            for name, size in VARIANTS.items():
                frame = src if size is None else cv2.resize(src, size, interpolation=cv2.INTER_LINEAR)
                h, wd = frame.shape[:2]
                people, cls = labels(lab_path, wd, h)
                if len(people) == 0:
                    continue
                rows = read_given(engine, frame, people)
                found = found_by_finder(engine, frame, people)
                for b, c, r, fnd in zip(people, cls, rows, found):
                    w.writerow([img_path.name.split(".rf.")[0], name, c, b[2] - b[0], b[3] - b[1], int(fnd),
                                r["used"], "" if r["age"] is None else f"{r['age']:.1f}", r["why_none"]])
                if n in show and name == "widescreen":
                    cv2.imwrite(str(OUT / "examples" / f"ex{n:04d}.jpg"), draw(frame, people, cls, rows))
            if n % 20 == 0 or n == len(todo) - 1:
                (OUT / "progress.txt").write_text(
                    f"{n + 1} / {len(todo)} pictures, {time.time() - start:.0f} s\n", encoding="utf-8")
    (OUT / "progress.txt").write_text(f"done {len(todo)} pictures in {time.time() - start:.0f} s\n",
                                      encoding="utf-8")


if __name__ == "__main__":
    main()
