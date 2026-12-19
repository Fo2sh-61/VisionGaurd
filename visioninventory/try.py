"""Draw one example, see the count.

  python try.py photo.jpg                 # draw example box(es), Enter after each, Esc when done
  python try.py photo.jpg --truth 30      # also show the error against your own count
  python try.py photo.jpg --neg --roi     # also draw "do not count" boxes and an area polygon
  python try.py clip.mp4 --frame 120      # pick the example on frame 120, then count live
  python try.py rtsp://... --frame 0

Keys in the result window: any key closes. On video: q stops.
"""
from __future__ import annotations

import argparse
import collections
import json
import statistics
from pathlib import Path

import cv2
import numpy as np

from vcount import VisualCounter, draw

HERE = Path(__file__).parent
MAX_W, MAX_H = 1400, 900


def fit(img):
    s = min(MAX_W / img.shape[1], MAX_H / img.shape[0], 1.0)
    return (cv2.resize(img, None, fx=s, fy=s) if s < 1 else img), s


def pick_boxes(img, title):
    view, s = fit(img)
    rects = cv2.selectROIs(title, view, showCrosshair=False)
    cv2.destroyWindow(title)
    return [(x / s, y / s, (x + w) / s, (y + h) / s) for x, y, w, h in rects if w > 2 and h > 2]


def pick_polygon(img, title):
    view, s = fit(img)
    pts = []

    def on_mouse(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN:
            pts.append((x, y))

    cv2.namedWindow(title)
    cv2.setMouseCallback(title, on_mouse)
    while True:
        v = view.copy()
        if pts:
            cv2.polylines(v, [np.array(pts, np.int32)], len(pts) > 2, (0, 200, 255), 2)
        cv2.imshow(title, v)
        k = cv2.waitKey(30) & 0xFF
        if k in (13, 10):  # Enter
            break
        if k == 8 and pts:  # Backspace
            pts.pop()
        if k == 27:
            pts = []
            break
    cv2.destroyWindow(title)
    return np.array(pts, np.float32) / s if len(pts) >= 3 else None


def grab_frame(src, n):
    cap = cv2.VideoCapture(int(src) if src.isdigit() else src)
    if not cap.isOpened():
        raise SystemExit(f"Cannot open {src}")
    frame = None
    for _ in range(n + 1):
        ok, f = cap.read()
        if not ok:
            break
        frame = f
    if frame is None:
        raise SystemExit("No frame read")
    return cap, frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="image, video file, rtsp URL, or webcam index")
    ap.add_argument("--weights", default=str(HERE / "models" / "yoloe-11l-seg.pt"))
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--conf", type=float, default=0.25, help="used only if --rel 0")
    ap.add_argument("--rel", type=float, default=0.3,
                    help="threshold = this x the example's own score (0 = use --conf)")
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--truth", type=int)
    ap.add_argument("--neg", action="store_true", help="also draw negative examples")
    ap.add_argument("--roi", action="store_true", help="also draw a counting area")
    ap.add_argument("--frame", type=int, help="video/stream: frame to pick the example on")
    ap.add_argument("--every", type=int, default=5, help="video: run the model every N frames")
    ap.add_argument("--window", type=int, default=7, help="video: median over the last N counts")
    a = ap.parse_args()

    cap = None
    if a.frame is not None:
        cap, img = grab_frame(a.source, a.frame)
    else:
        img = cv2.imread(a.source)
        if img is None:
            raise SystemExit(f"Cannot read image {a.source}")

    pos = pick_boxes(img, "Draw EXAMPLE object(s): drag, Enter each, Esc to finish")
    if not pos:
        raise SystemExit("No example drawn")
    neg = pick_boxes(img, "Draw DO-NOT-COUNT object(s), Esc to finish") if a.neg else []
    roi = pick_polygon(img, "Click area corners, Enter to finish") if a.roi else None

    counter = VisualCounter(a.weights, imgsz=a.imgsz)
    counter.set_reference(img, pos, neg)
    res = counter.count(img, a.conf, a.iou, roi, rel=a.rel or None)
    out = {"source": a.source, "examples": len(pos), "negatives": len(neg),
           "model": counter.weights, "imgsz": a.imgsz, "conf": a.conf, **res.to_dict()}
    if a.truth is not None:
        out["truth"] = a.truth
        out["abs_error"] = abs(res.count - a.truth)
    print(json.dumps({k: v for k, v in out.items() if k != "detections"}, indent=2))
    vis = draw(img, res, pos, neg, roi, a.truth)
    stem = Path(a.source).stem if cap is None else "frame"
    (HERE / "results").mkdir(exist_ok=True)
    cv2.imwrite(str(HERE / "results" / f"{stem}_count.jpg"), vis)
    (HERE / "results" / f"{stem}_count.json").write_text(json.dumps(out, indent=2))

    if cap is None:
        cv2.imshow("Result - any key closes", fit(vis)[0])
        cv2.waitKey(0)
        return

    # Live: the count is what is visible NOW. Median of the last few raw counts
    # smooths flicker; a real change shows within `window` model runs.
    recent = collections.deque(maxlen=a.window)
    i, last = 0, res
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % a.every == 0:
            last = counter.count(frame, a.conf, a.iou, roi, rel=a.rel or None)
            recent.append(last.count)
        stable = int(statistics.median(recent)) if recent else last.count
        vis = draw(frame, last, roi=roi)
        cv2.putText(vis, f"stable {stable}", (8, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        cv2.imshow("Live - q stops", fit(vis)[0])
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
        i += 1


if __name__ == "__main__":
    main()
