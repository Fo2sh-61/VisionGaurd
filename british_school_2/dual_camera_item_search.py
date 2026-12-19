"""
Search by item + color across two camera feeds.

Workflow:
  1) Same dual-camera setup GUI (last config is remembered).
  2) Small dialog: pick an ITEM (t-shirt, cap, bag, ...) and a COLOR.
  3) The app highlights anyone matching those criteria, in either camera.

How matching works:
  - For clothing items (t-shirt, cap, pants, ...) the app first detects persons
    with YOLO, then looks at the relevant body sub-region (e.g. torso for a
    t-shirt) and asks: what fraction of the pixels in that region fall inside
    the chosen color's HSV range? If above MATCH_RATIO_THRESHOLD, it's a hit.
  - For carried items (bag, tie, umbrella) the app uses the corresponding
    COCO classes directly and color-checks the entire detected bbox.

Press C while running to change item/color without restarting.
"""

import os
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0",
)

import sys
import json
import tkinter as tk
from tkinter import ttk
import cv2
import numpy as np
from ultralytics import YOLO

from dual_camera_viewer import CameraConfigGUI
from dual_camera_tracker import FrameGrabber, find_yolo_weights


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LAST_SEARCH_PATH = os.path.join(SCRIPT_DIR, "last_search_criteria.json")

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 28

# Each item maps to either:
#   - a sub-region of a detected person bbox (fractional offsets), or
#   - a set of COCO class IDs whose bboxes are the items themselves.
ITEM_DEFS = {
    # ---- Upper body clothing (person sub-region) ----
    "t-shirt":     {"source": "person_region", "y_lo": 0.18, "y_hi": 0.50, "x_lo": 0.25, "x_hi": 0.75},
    "shirt":       {"source": "person_region", "y_lo": 0.18, "y_hi": 0.50, "x_lo": 0.25, "x_hi": 0.75},
    "long-sleeve": {"source": "person_region", "y_lo": 0.18, "y_hi": 0.55, "x_lo": 0.08, "x_hi": 0.92},
    "jacket":      {"source": "person_region", "y_lo": 0.15, "y_hi": 0.55, "x_lo": 0.18, "x_hi": 0.82},
    "coat":        {"source": "person_region", "y_lo": 0.15, "y_hi": 0.65, "x_lo": 0.15, "x_hi": 0.85},
    "hoodie":      {"source": "person_region", "y_lo": 0.10, "y_hi": 0.55, "x_lo": 0.20, "x_hi": 0.80},
    "sweater":     {"source": "person_region", "y_lo": 0.18, "y_hi": 0.55, "x_lo": 0.20, "x_hi": 0.80},
    "vest":        {"source": "person_region", "y_lo": 0.20, "y_hi": 0.45, "x_lo": 0.30, "x_hi": 0.70},
    "suit":        {"source": "person_region", "y_lo": 0.15, "y_hi": 0.60, "x_lo": 0.15, "x_hi": 0.85},
    "uniform":     {"source": "person_region", "y_lo": 0.15, "y_hi": 0.85, "x_lo": 0.15, "x_hi": 0.85},

    # ---- Lower body clothing ----
    "pants":       {"source": "person_region", "y_lo": 0.55, "y_hi": 0.92, "x_lo": 0.30, "x_hi": 0.70},
    "trousers":    {"source": "person_region", "y_lo": 0.55, "y_hi": 0.92, "x_lo": 0.30, "x_hi": 0.70},
    "jeans":       {"source": "person_region", "y_lo": 0.55, "y_hi": 0.92, "x_lo": 0.30, "x_hi": 0.70},
    "shorts":      {"source": "person_region", "y_lo": 0.55, "y_hi": 0.78, "x_lo": 0.30, "x_hi": 0.70},
    "skirt":       {"source": "person_region", "y_lo": 0.50, "y_hi": 0.80, "x_lo": 0.25, "x_hi": 0.75},
    "dress":       {"source": "person_region", "y_lo": 0.20, "y_hi": 0.75, "x_lo": 0.25, "x_hi": 0.75},

    # ---- Footwear ----
    "shoes":       {"source": "person_region", "y_lo": 0.90, "y_hi": 1.00, "x_lo": 0.20, "x_hi": 0.80},
    "sneakers":    {"source": "person_region", "y_lo": 0.90, "y_hi": 1.00, "x_lo": 0.20, "x_hi": 0.80},
    "boots":       {"source": "person_region", "y_lo": 0.82, "y_hi": 1.00, "x_lo": 0.25, "x_hi": 0.75},
    "sandals":     {"source": "person_region", "y_lo": 0.93, "y_hi": 1.00, "x_lo": 0.25, "x_hi": 0.75},

    # ---- Headwear ----
    "cap":         {"source": "person_region", "y_lo": 0.00, "y_hi": 0.10, "x_lo": 0.30, "x_hi": 0.70},
    "hat":         {"source": "person_region", "y_lo": 0.00, "y_hi": 0.15, "x_lo": 0.25, "x_hi": 0.75},
    "helmet":      {"source": "person_region", "y_lo": 0.00, "y_hi": 0.18, "x_lo": 0.25, "x_hi": 0.75},
    "hijab":       {"source": "person_region", "y_lo": 0.00, "y_hi": 0.25, "x_lo": 0.18, "x_hi": 0.82},
    "turban":      {"source": "person_region", "y_lo": 0.00, "y_hi": 0.18, "x_lo": 0.22, "x_hi": 0.78},

    # ---- Face accessories ----
    "glasses":     {"source": "person_region", "y_lo": 0.05, "y_hi": 0.11, "x_lo": 0.28, "x_hi": 0.72},
    "sunglasses":  {"source": "person_region", "y_lo": 0.05, "y_hi": 0.11, "x_lo": 0.28, "x_hi": 0.72},
    "mask":        {"source": "person_region", "y_lo": 0.10, "y_hi": 0.18, "x_lo": 0.32, "x_hi": 0.68},

    # ---- Neck / waist ----
    "scarf":       {"source": "person_region", "y_lo": 0.12, "y_hi": 0.22, "x_lo": 0.30, "x_hi": 0.70},
    "belt":        {"source": "person_region", "y_lo": 0.50, "y_hi": 0.58, "x_lo": 0.30, "x_hi": 0.70},

    # ---- Carried items detected via COCO classes ----
    "bag":         {"source": "coco", "coco_classes": [24, 26, 28]},
    "backpack":    {"source": "coco", "coco_classes": [24]},
    "handbag":     {"source": "coco", "coco_classes": [26]},
    "suitcase":    {"source": "coco", "coco_classes": [28]},
    "tie":         {"source": "coco", "coco_classes": [27]},
    "umbrella":    {"source": "coco", "coco_classes": [25]},
    "phone":       {"source": "coco", "coco_classes": [67]},
    "bottle":      {"source": "coco", "coco_classes": [39]},
    "book":        {"source": "coco", "coco_classes": [73]},
    "laptop":      {"source": "coco", "coco_classes": [63]},
    "cup":         {"source": "coco", "coco_classes": [41]},
    "sports-ball": {"source": "coco", "coco_classes": [32]},
}

ITEM_NAMES = list(ITEM_DEFS.keys())

# HSV cubes used to classify colors. Each entry is a list of
# (h_lo, h_hi, s_lo, s_hi, v_lo, v_hi) ranges (OpenCV HSV convention:
# H in 0..179, S/V in 0..255). The ranges are intentionally a bit
# permissive to handle real-world lighting.
COLOR_RANGES = {
    "black":  [(0, 179,   0, 255,   0,  55)],
    "white":  [(0, 179,   0,  40, 200, 255)],
    "gray":   [(0, 179,   0,  50,  55, 200)],
    "red":    [(0,  10,  80, 255,  60, 255),
               (170, 179, 80, 255,  60, 255)],
    "orange": [(11,  22, 100, 255, 100, 255)],
    "yellow": [(23,  35,  80, 255, 100, 255)],
    "green":  [(36,  85,  50, 255,  40, 255)],
    "blue":   [(86, 130,  50, 255,  40, 255)],
    "purple": [(131, 158, 50, 255,  40, 255)],
    "pink":   [(159, 170, 50, 255, 100, 255)],
    "brown":  [(0,   22,  50, 200,  30, 130)],
}
COLOR_NAMES = list(COLOR_RANGES.keys())

MATCH_RATIO_THRESHOLD = 0.18  # min fraction of pixels in chosen color
PERSON_CONF = 0.4
COCO_ITEM_CONF = 0.30


def load_last_search():
    try:
        with open(LAST_SEARCH_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        item = data.get("item", "t-shirt")
        color = data.get("color", "gray")
        if item not in ITEM_DEFS:
            item = "t-shirt"
        if color not in COLOR_RANGES:
            color = "gray"
        return item, color
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return "t-shirt", "gray"


def save_last_search(item, color):
    try:
        with open(LAST_SEARCH_PATH, "w", encoding="utf-8") as f:
            json.dump({"item": item, "color": color}, f, indent=2)
    except OSError as e:
        print(f"[warn] Could not save last search criteria: {e}")


class SearchCriteriaGUI:
    def __init__(self, last_item, last_color):
        self.root = tk.Tk()
        self.root.title("Item Search Criteria")
        self.root.resizable(False, False)
        self.confirmed = False
        self.item = last_item
        self.color = last_color

        tk.Label(self.root, text="Item:", font=("Arial", 11)).grid(
            row=0, column=0, padx=10, pady=(12, 6), sticky="e")
        self.item_var = tk.StringVar(value=last_item)
        ttk.Combobox(self.root, textvariable=self.item_var, state="readonly",
                     width=20, values=ITEM_NAMES).grid(
            row=0, column=1, padx=10, pady=(12, 6))

        tk.Label(self.root, text="Color:", font=("Arial", 11)).grid(
            row=1, column=0, padx=10, pady=6, sticky="e")
        self.color_var = tk.StringVar(value=last_color)
        ttk.Combobox(self.root, textvariable=self.color_var, state="readonly",
                     width=20, values=COLOR_NAMES).grid(
            row=1, column=1, padx=10, pady=6)

        tk.Button(self.root, text="Find Matches",
                  font=("Arial", 12, "bold"),
                  bg="#4CAF50", fg="white", padx=20, pady=8,
                  command=self._confirm).grid(
            row=2, column=0, columnspan=2, pady=14)

    def _confirm(self):
        self.item = self.item_var.get()
        self.color = self.color_var.get()
        self.confirmed = True
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        return (self.item, self.color) if self.confirmed else None


class ItemSearcher:
    def __init__(self, weights_path, item, color):
        self.model = YOLO(weights_path)
        self.set_criteria(item, color)

    def set_criteria(self, item, color):
        self.item = item
        self.color = color
        self.item_def = ITEM_DEFS[item]
        if self.item_def["source"] == "person_region":
            self.classes_filter = [0]
            self.conf = PERSON_CONF
        else:
            self.classes_filter = self.item_def["coco_classes"]
            self.conf = COCO_ITEM_CONF

    def _color_match_ratio(self, region_bgr):
        if region_bgr is None or region_bgr.size == 0:
            return 0.0
        hsv = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2HSV)
        H, S, V = cv2.split(hsv)
        mask = np.zeros_like(H, dtype=bool)
        for h_lo, h_hi, s_lo, s_hi, v_lo, v_hi in COLOR_RANGES[self.color]:
            mask |= ((H >= h_lo) & (H <= h_hi) &
                     (S >= s_lo) & (S <= s_hi) &
                     (V >= v_lo) & (V <= v_hi))
        return float(mask.sum()) / float(H.size)

    def find(self, frame):
        results = self.model.predict(
            frame, classes=self.classes_filter, conf=self.conf, verbose=False)[0]
        matches = []
        if results.boxes is None:
            return matches

        H_img, W_img = frame.shape[:2]
        for box in results.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            x1 = max(0, x1); y1 = max(0, y1)
            x2 = min(W_img - 1, x2); y2 = min(H_img - 1, y2)
            if x2 - x1 < 8 or y2 - y1 < 16:
                continue

            if self.item_def["source"] == "person_region":
                w = x2 - x1; h = y2 - y1
                rx1 = x1 + int(w * self.item_def["x_lo"])
                rx2 = x1 + int(w * self.item_def["x_hi"])
                ry1 = y1 + int(h * self.item_def["y_lo"])
                ry2 = y1 + int(h * self.item_def["y_hi"])
                if rx2 - rx1 < 4 or ry2 - ry1 < 4:
                    continue
                ratio = self._color_match_ratio(frame[ry1:ry2, rx1:rx2])
                if ratio >= MATCH_RATIO_THRESHOLD:
                    matches.append({
                        "person_bbox": (x1, y1, x2, y2),
                        "item_bbox":   (rx1, ry1, rx2, ry2),
                        "ratio": ratio,
                    })
            else:
                ratio = self._color_match_ratio(frame[y1:y2, x1:x2])
                if ratio >= MATCH_RATIO_THRESHOLD:
                    matches.append({
                        "person_bbox": None,
                        "item_bbox":   (x1, y1, x2, y2),
                        "ratio": ratio,
                    })
        return matches

    def draw(self, frame, matches):
        for m in matches:
            ix1, iy1, ix2, iy2 = m["item_bbox"]
            cv2.rectangle(frame, (ix1, iy1), (ix2, iy2), (0, 255, 0), 3)
            if m["person_bbox"] is not None:
                px1, py1, px2, py2 = m["person_bbox"]
                cv2.rectangle(frame, (px1, py1), (px2, py2), (0, 200, 0), 2)
            text = f"{self.color} {self.item}  {m['ratio']:.0%}"
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
            ty = max(iy1 - 6, th + 4)
            cv2.rectangle(frame, (ix1, ty - th - 6),
                          (ix1 + tw + 8, ty + 4), (0, 255, 0), -1)
            cv2.putText(frame, text, (ix1 + 4, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 2)


class CameraStream:
    def __init__(self, src, label):
        self.src = src
        self.label = label
        self.grabber = FrameGrabber(src)

    def read(self):
        ok, frame = self.grabber.read()
        if not ok:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: No Signal",
                        (120, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (0, 0, 255), 2)
            return placeholder
        return cv2.resize(frame, (CAM_W, CAM_H))

    def release(self):
        self.grabber.release()


def make_window_title(item, color):
    return f"Item Search: {color} {item}   [Q=quit  C=change criteria]"


def run_search(sources, weights_path, item, color):
    searcher = ItemSearcher(weights_path, item, color)
    streams = [CameraStream(sources[0], "Camera 1"),
               CameraStream(sources[1], "Camera 2")]
    win = make_window_title(item, color)
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    print(f"Searching: {color} {item}.  Press Q to quit, C to change criteria.")

    try:
        while True:
            frames, all_matches = [], []
            for s in streams:
                frame = s.read()
                ms = searcher.find(frame)
                searcher.draw(frame, ms)
                cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
                cv2.putText(frame, s.label, (8, 16),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
                frames.append(frame)
                all_matches.append(ms)

            combined = np.hstack(frames)
            n1, n2 = len(all_matches[0]), len(all_matches[1])
            banner = np.zeros((STATUS_BAR_H, CAM_W * 2, 3), dtype=np.uint8)
            banner[:] = (0, 120, 0) if (n1 + n2) > 0 else (40, 40, 40)
            msg = (f"Looking for {color} {searcher.item}   |   "
                   f"matches  cam1={n1}  cam2={n2}   |   Q=quit  C=change")
            cv2.putText(banner, msg, (10, 19),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
            cv2.imshow(win, np.vstack([combined, banner]))

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("c"):
                cv2.destroyWindow(win)
                crit = SearchCriteriaGUI(searcher.item, searcher.color).run()
                if crit:
                    item, color = crit
                    save_last_search(item, color)
                    searcher.set_criteria(item, color)
                win = make_window_title(searcher.item, searcher.color)
                cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    finally:
        for s in streams:
            s.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    gui = CameraConfigGUI()
    gui.root.title("Item Search - Camera Setup")
    sources = gui.run()
    if not sources:
        print("Cancelled.")
        sys.exit(0)
    print(f"Camera 1: {sources[0]}")
    print(f"Camera 2: {sources[1]}")

    last_item, last_color = load_last_search()
    crit = SearchCriteriaGUI(last_item, last_color).run()
    if not crit:
        print("Cancelled.")
        sys.exit(0)
    item, color = crit
    save_last_search(item, color)

    weights = find_yolo_weights()
    print(f"Loading YOLO: {weights}")

    run_search(sources, weights, item, color)
