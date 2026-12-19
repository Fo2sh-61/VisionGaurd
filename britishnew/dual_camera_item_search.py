"""
Search by item + color across two camera feeds — CCTV-grade.

Detection: YOLO-World v2 (TensorRT FP16) with a frozen-class engine that
covers persons + ~35 clothing/carried-item classes. Same TRT pipeline as
the school-safety weapon detector — one-time engine export, then cached.

Matching:
  - YOLO-World detects items as objects (not guessed body sub-regions).
  - Each item detection is associated with the closest person bbox.
  - ByteTrack assigns a stable track_id to each person across frames.
  - A per-track evidence accumulator scores every confirmed item-match;
    the track stays "flagged" (highlighted) for a hold period after the
    item goes back behind a hand/leg/body. This is how partial occlusion
    in real CCTV footage is handled — same pattern the weapon detector
    uses for partially visible knives.

Workflow:
  1) Same dual-camera setup GUI (last config is remembered).
  2) Small dialog: pick an ITEM (t-shirt, cap, bag, ...) and a COLOR.
  3) The app highlights anyone whose track has accumulated enough evidence
     of the chosen item + color, in either camera. Press C to change
     criteria; the engine doesn't get rebuilt — only the filter changes.
"""

import os
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0",
)

import sys
import json
import time
import tkinter as tk
from tkinter import ttk
import cv2
import numpy as np
import torch
from ultralytics import YOLO

from dual_camera_viewer import CameraConfigGUI
from dual_camera_tracker_osnet import FrameGrabber


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
LAST_SEARCH_PATH = os.path.join(SCRIPT_DIR, "last_search_criteria.json")

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 28
INFER_IMGSZ = 960

# ---- YOLO-World engine paths (mirrors the weapon-detector pattern) ----
WORLD_BASE_PT = os.path.join(MODELS_DIR, "yolov8m-worldv2.pt")
WORLD_SEARCH_PT = os.path.join(MODELS_DIR, "yolov8m-worldv2-search.pt")
WORLD_SEARCH_ENGINE = os.path.join(
    MODELS_DIR, f"yolov8m-worldv2-search-{INFER_IMGSZ}.engine")

# Classes baked into the search engine. "person" is required for tracking +
# item-to-person association; the rest cover the items the GUI offers. Order
# matters only for class indices in the engine output (we use names, not ids).
WORLD_SEARCH_CLASSES = [
    "person",
    # Upper body
    "t-shirt", "shirt", "jacket", "coat", "hoodie", "sweater", "vest", "dress",
    # Lower body
    "pants", "shorts", "skirt",
    # Footwear
    "shoes", "boots", "sandals",
    # Headwear
    "cap", "hat", "helmet", "hijab",
    # Face
    "glasses", "sunglasses", "mask",
    # Neck / waist
    "scarf", "belt", "tie",
    # Carried items
    "backpack", "handbag", "suitcase", "umbrella",
    "phone", "bottle", "book", "laptop", "cup", "sports ball",
]

# UI item-name -> list of YOLO-World class names that count as a match.
# Lets users pick familiar names ("bag", "jeans", "uniform") while the model
# detects whatever class label fits best.
ITEM_TO_CLASSES = {
    # Upper body
    "t-shirt":     ["t-shirt", "shirt"],
    "shirt":       ["shirt", "t-shirt"],
    "long-sleeve": ["shirt", "jacket"],
    "jacket":      ["jacket", "coat"],
    "coat":        ["coat", "jacket"],
    "hoodie":      ["hoodie", "sweater"],
    "sweater":     ["sweater", "hoodie"],
    "vest":        ["vest"],
    "suit":        ["jacket", "shirt"],
    "uniform":     ["shirt", "jacket"],
    # Lower body
    "pants":       ["pants"],
    "trousers":    ["pants"],
    "jeans":       ["pants"],
    "shorts":      ["shorts"],
    "skirt":       ["skirt"],
    "dress":       ["dress"],
    # Footwear
    "shoes":       ["shoes", "boots"],
    "sneakers":    ["shoes"],
    "boots":       ["boots"],
    "sandals":     ["sandals", "shoes"],
    # Headwear
    "cap":         ["cap", "hat"],
    "hat":         ["hat", "cap"],
    "helmet":      ["helmet"],
    "hijab":       ["hijab"],
    "turban":      ["hat"],
    # Face / accessories
    "glasses":     ["glasses"],
    "sunglasses":  ["sunglasses", "glasses"],
    "mask":        ["mask"],
    "scarf":       ["scarf"],
    "belt":        ["belt"],
    # Carried
    "tie":         ["tie"],
    "bag":         ["backpack", "handbag", "suitcase"],
    "backpack":    ["backpack"],
    "handbag":     ["handbag"],
    "suitcase":    ["suitcase"],
    "umbrella":    ["umbrella"],
    "phone":       ["phone"],
    "bottle":      ["bottle"],
    "book":        ["book"],
    "laptop":      ["laptop"],
    "cup":         ["cup"],
    "sports-ball": ["sports ball"],
}
ITEM_NAMES = list(ITEM_TO_CLASSES.keys())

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

# ---- Detection + matching tuning ----
PERSON_CONF = 0.30          # ByteTrack handles short occlusions; a lower
                            # threshold trades a few false starts for far
                            # better recall on partially-visible people.
ITEM_CONF = 0.20            # Items are often small/occluded in CCTV.
COLOR_MATCH_THRESHOLD = 0.18  # Min fraction of pixels in chosen color.

# ---- Per-track evidence accumulator (mirrors weapon detector tuning) ----
EV_DECAY = 0.94             # Multiplicative per-frame decay.
EV_FLAG_SCORE = 0.40        # Score at which a track is "flagged" (red).
EV_DROP_SCORE = 0.03        # Below this, evidence is forgotten.
EV_MAX_SCORE = 1.50         # Saturation cap.
FLAG_HOLD_S = 1.5           # Min hold time after the score crosses FLAG.


def _has_cuda():
    try:
        return torch.cuda.is_available()
    except Exception:
        return False


def _ensure_search_engine(imgsz=INFER_IMGSZ):
    """Bake WORLD_SEARCH_CLASSES into a frozen YOLO-World .pt and export to
    a TensorRT FP16 engine. Idempotent — caches on disk under MODELS_DIR.
    Engine filename includes imgsz so changing it triggers a rebuild
    instead of silently reusing a stale engine."""
    if os.path.isfile(WORLD_SEARCH_ENGINE):
        return WORLD_SEARCH_ENGINE
    if not _has_cuda():
        return None
    if not os.path.isfile(WORLD_SEARCH_PT):
        print("[search] loading yolov8m-worldv2 (auto-downloads ~50 MB if missing) ...")
        m = YOLO(WORLD_BASE_PT if os.path.isfile(WORLD_BASE_PT)
                 else "yolov8m-worldv2.pt")
        print(f"[search] baking in {len(WORLD_SEARCH_CLASSES)} item-search "
              f"classes: {WORLD_SEARCH_CLASSES}")
        m.set_classes(WORLD_SEARCH_CLASSES)
        m.save(WORLD_SEARCH_PT)
        print(f"[search] saved frozen-class weights -> "
              f"{os.path.basename(WORLD_SEARCH_PT)}")
    print(f"[search] building TensorRT engine "
          f"(FP16, imgsz {imgsz}) — one-time, ~3-7 min ...")
    YOLO(WORLD_SEARCH_PT).export(
        format="engine", half=True, imgsz=imgsz, device=0,
        dynamic=False, simplify=True, verbose=False,
    )
    # Ultralytics names the engine after the source .pt; rename to the
    # imgsz-tagged path so the cache check above hits next run.
    default_engine = os.path.splitext(WORLD_SEARCH_PT)[0] + ".engine"
    if os.path.isfile(default_engine) and default_engine != WORLD_SEARCH_ENGINE:
        os.replace(default_engine, WORLD_SEARCH_ENGINE)
    return WORLD_SEARCH_ENGINE if os.path.isfile(WORLD_SEARCH_ENGINE) else None


def load_last_search():
    try:
        with open(LAST_SEARCH_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        item = data.get("item", "t-shirt")
        color = data.get("color", "gray")
        if item not in ITEM_TO_CLASSES:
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


def _color_match_ratio(region_bgr, color_name):
    if region_bgr is None or region_bgr.size == 0:
        return 0.0
    hsv = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2HSV)
    H, S, V = cv2.split(hsv)
    mask = np.zeros_like(H, dtype=bool)
    for h_lo, h_hi, s_lo, s_hi, v_lo, v_hi in COLOR_RANGES[color_name]:
        mask |= ((H >= h_lo) & (H <= h_hi) &
                 (S >= s_lo) & (S <= s_hi) &
                 (V >= v_lo) & (V <= v_hi))
    return float(mask.sum()) / float(H.size)


def _bbox_center(bbox):
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) // 2, (y1 + y2) // 2)


def _point_in_bbox(pt, bbox):
    x, y = pt
    x1, y1, x2, y2 = bbox
    return x1 <= x <= x2 and y1 <= y <= y2


def _associate_item_to_person(item_bbox, person_dets):
    """Return the person dict whose bbox best owns this item, or None.

    Rule: prefer a person whose bbox CONTAINS the item center (worn-item
    case). Otherwise pick the closest person by center-to-center distance,
    bounded to a sane radius so an item dropped on the floor far from
    anyone doesn't get bound to a random person."""
    if not person_dets:
        return None
    ic = _bbox_center(item_bbox)
    inside = [p for p in person_dets if _point_in_bbox(ic, p["bbox"])]
    if inside:
        return min(inside,
                   key=lambda p: (ic[0] - _bbox_center(p["bbox"])[0]) ** 2
                                + (ic[1] - _bbox_center(p["bbox"])[1]) ** 2)
    # Bag dangling at hand level can sit just outside the body bbox.
    iw = item_bbox[2] - item_bbox[0]
    ih = item_bbox[3] - item_bbox[1]
    max_d2 = (3 * max(iw, ih, 1)) ** 2 + 1
    best = None
    best_d2 = float("inf")
    for p in person_dets:
        pc = _bbox_center(p["bbox"])
        d2 = (ic[0] - pc[0]) ** 2 + (ic[1] - pc[1]) ** 2
        # Also allow if any item edge is inside the inflated person bbox.
        px1, py1, px2, py2 = p["bbox"]
        pad_x = (px2 - px1) // 4
        pad_y = (py2 - py1) // 4
        within_pad = (item_bbox[0] >= px1 - pad_x
                      and item_bbox[2] <= px2 + pad_x
                      and item_bbox[1] >= py1 - pad_y
                      and item_bbox[3] <= py2 + pad_y)
        if (d2 < best_d2) and (within_pad or d2 < max_d2):
            best = p
            best_d2 = d2
    return best


class ItemSearcher:
    """Wraps the YOLO-World engine. Detects everything in WORLD_SEARCH_CLASSES
    every frame; the criteria filter (item + color) is applied at match time
    so changing criteria via [C] does not rebuild the engine."""

    def __init__(self, weights_path):
        is_engine = weights_path.lower().endswith(".engine")
        self.model = YOLO(weights_path, task="detect")
        self.is_engine = is_engine
        self.device = 0 if _has_cuda() else "cpu"
        self.use_half = (not is_engine) and _has_cuda()

        # Map model class index -> name (YOLO-World after set_classes() exposes
        # names as a list, not a dict — same gotcha as in the weapon detector).
        raw_names = getattr(getattr(self.model, "model", None), "names", None)
        if raw_names is None:
            raw_names = getattr(self.model, "names", {})
        if isinstance(raw_names, dict):
            self.idx_to_name = dict(raw_names)
        else:
            self.idx_to_name = {i: n for i, n in enumerate(raw_names)}
        self.name_to_idx = {n: i for i, n in self.idx_to_name.items()}

    def detect(self, frame):
        """Run detection + ByteTrack on a frame. Returns a tuple
        (person_dets, item_dets) where each is a list of dicts with
        keys: bbox, label, conf, cls, track_id (track_id is None until
        ByteTrack confirms the track)."""
        kwargs = {
            "conf": ITEM_CONF,
            "imgsz": INFER_IMGSZ,
            "device": self.device,
            "verbose": False,
            "persist": True,
            "tracker": "bytetrack.yaml",
        }
        if self.use_half:
            kwargs["half"] = True
        result = self.model.track(frame, **kwargs)[0]
        persons, items = [], []
        if result.boxes is None:
            return persons, items
        for box in result.boxes:
            cls = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            tid = None if box.id is None else int(box.id[0])
            label = self.idx_to_name.get(cls, str(cls))
            d = {"bbox": (x1, y1, x2, y2), "label": label, "conf": conf,
                 "cls": cls, "track_id": tid}
            if label == "person":
                if conf >= PERSON_CONF:
                    persons.append(d)
            else:
                items.append(d)
        return persons, items


class MatchEvidence:
    """Per-(camera, person-track-id) score that bumps when a target item is
    detected on this person and decays otherwise. Once the score crosses
    EV_FLAG_SCORE, the track is "flagged" (red highlight) and stays flagged
    until the score decays below EV_DROP_SCORE or its grace period expires.

    This is what makes the search robust to occluded items in CCTV: the
    bag visible for 2 frames in 30 still flags the carrier track, who then
    stays highlighted as long as their person bbox keeps tracking — even
    while the bag is fully hidden behind their leg."""

    def __init__(self):
        self._tracks = {}  # (cam_i, tid) -> {score, last_hit_t, last_bbox, last_item_bbox, last_label, last_color_ratio}

    def update(self, cam_i, person_dets, item_matches):
        """item_matches: list of dicts with keys {person_track_id, item_bbox,
        item_label, color_ratio} for THIS frame on THIS camera."""
        # Decay every known track on this camera.
        for k in list(self._tracks.keys()):
            if k[0] != cam_i:
                continue
            self._tracks[k]["score"] *= EV_DECAY
            if self._tracks[k]["score"] < EV_DROP_SCORE:
                del self._tracks[k]

        # Update last-seen bboxes for all currently-tracked persons (so we can
        # keep drawing a flag box even when the item is currently invisible).
        person_by_tid = {}
        for p in person_dets:
            tid = p.get("track_id")
            if tid is None:
                continue
            person_by_tid[tid] = p
            key = (cam_i, tid)
            if key in self._tracks:
                self._tracks[key]["last_bbox"] = p["bbox"]

        # Bump scores for confirmed matches.
        for m in item_matches:
            tid = m["person_track_id"]
            if tid is None:
                continue
            key = (cam_i, tid)
            cur = self._tracks.get(key, {"score": 0.0})
            new_score = min(EV_MAX_SCORE,
                            cur.get("score", 0.0) + m["color_ratio"])
            person_bbox = (person_by_tid[tid]["bbox"]
                           if tid in person_by_tid
                           else cur.get("last_bbox"))
            self._tracks[key] = {
                "score": new_score,
                "last_hit_t": time.time(),
                "last_bbox": person_bbox,
                "last_item_bbox": m["item_bbox"],
                "last_label": m["item_label"],
                "last_color_ratio": m["color_ratio"],
            }

    def view_for(self, cam_i):
        """Return list of {track_id, person_bbox, score, item_bbox, item_label,
        color_ratio, flagged} for camera cam_i. flagged means the track has
        either crossed EV_FLAG_SCORE or is still inside its FLAG_HOLD_S grace
        window since the last hit."""
        now = time.time()
        out = []
        for (ci, tid), v in self._tracks.items():
            if ci != cam_i:
                continue
            in_grace = (now - v.get("last_hit_t", 0.0)) < FLAG_HOLD_S
            flagged = (v["score"] >= EV_FLAG_SCORE) or (in_grace and v["score"] > EV_DROP_SCORE * 2)
            out.append({
                "track_id": tid,
                "person_bbox": v.get("last_bbox"),
                "score": v["score"],
                "item_bbox": v.get("last_item_bbox"),
                "item_label": v.get("last_label"),
                "color_ratio": v.get("last_color_ratio", 0.0),
                "flagged": flagged,
            })
        return out


class CameraStream:
    def __init__(self, src, label):
        self.src = src
        self.label = label
        self.grabber = FrameGrabber(src) if src is not None else None

    def read(self):
        """Return the NATIVE-resolution frame so detection sees full CCTV
        detail. Downscaling to the display size is done once, after
        annotation, in the render loop — never before inference."""
        if self.grabber is None:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: Disabled",
                        (140, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (160, 160, 160), 2)
            return placeholder
        ok, frame = self.grabber.read()
        if not ok:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: No Signal",
                        (120, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (0, 0, 255), 2)
            return placeholder
        return frame

    def release(self):
        if self.grabber is not None:
            self.grabber.release()


def make_window_title(item, color):
    return f"Item Search: {color} {item}   [Q=quit  C=change criteria]"


def _draw_track_view(frame, view, color_name, item_name):
    """Draw flagged tracks (persistent red box on the person) + transient item
    bboxes (green, only in frames where the item was actually detected this
    cycle)."""
    for v in view:
        if not v["flagged"] or v["person_bbox"] is None:
            continue
        px1, py1, px2, py2 = v["person_bbox"]
        cv2.rectangle(frame, (px1, py1), (px2, py2), (0, 0, 255), 3)
        text = f"MATCH: {color_name} {item_name}  T#{v['track_id']}  s={v['score']:.2f}"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
        ty = max(py1 - 6, th + 4)
        cv2.rectangle(frame, (px1, ty - th - 6),
                      (px1 + tw + 8, ty + 4), (0, 0, 255), -1)
        cv2.putText(frame, text, (px1 + 4, ty),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
        # Show the item bbox (last seen) inside, in green, faintly.
        if v["item_bbox"] is not None:
            ix1, iy1, ix2, iy2 = v["item_bbox"]
            cv2.rectangle(frame, (ix1, iy1), (ix2, iy2), (0, 220, 0), 2)


def run_search(sources, weights_path, item, color):
    searcher = ItemSearcher(weights_path)
    evidence = [MatchEvidence(), MatchEvidence()]  # one per camera
    streams = [CameraStream(sources[0], "Camera 1"),
               CameraStream(sources[1], "Camera 2")]

    # Active criteria — applied at match time, swappable via [C].
    criteria = {"item": item, "color": color}

    win = make_window_title(criteria["item"], criteria["color"])
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    print(f"Searching: {criteria['color']} {criteria['item']}.  "
          f"Press Q to quit, C to change criteria.")

    try:
        while True:
            frames = []
            flagged_counts = [0, 0]

            for cam_i, s in enumerate(streams):
                frame = s.read()

                # When stream is disabled or has no signal, skip detection.
                if s.grabber is None:
                    frames.append(frame)
                    continue

                # Detection + all geometry (color crops, item-to-person
                # association, evidence) run in NATIVE resolution so small
                # items keep their pixels. The frame is downscaled to the
                # display size only at the very end of this block.
                persons, items = searcher.detect(frame)

                # Filter items to those matching the chosen criteria.
                target_classes = ITEM_TO_CLASSES.get(criteria["item"], [])
                matches_this_frame = []
                for it in items:
                    if it["label"] not in target_classes:
                        continue
                    x1, y1, x2, y2 = it["bbox"]
                    if x2 - x1 < 6 or y2 - y1 < 6:
                        continue
                    crop = frame[max(0, y1):y2, max(0, x1):x2]
                    ratio = _color_match_ratio(crop, criteria["color"])
                    if ratio < COLOR_MATCH_THRESHOLD:
                        continue
                    person = _associate_item_to_person(it["bbox"], persons)
                    if person is None or person.get("track_id") is None:
                        continue  # need a stable track to flag
                    matches_this_frame.append({
                        "person_track_id": person["track_id"],
                        "item_bbox": it["bbox"],
                        "item_label": it["label"],
                        "color_ratio": ratio,
                    })

                evidence[cam_i].update(cam_i, persons, matches_this_frame)
                view = evidence[cam_i].view_for(cam_i)
                _draw_track_view(frame, view, criteria["color"], criteria["item"])

                # Downscale the annotated native frame to the display tile,
                # then draw the (resolution-independent) header on top.
                frame = cv2.resize(frame, (CAM_W, CAM_H))
                flagged_counts[cam_i] = sum(1 for v in view if v["flagged"])
                cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
                cv2.putText(frame, s.label, (8, 16),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
                frames.append(frame)

            combined = np.hstack(frames)
            n1, n2 = flagged_counts
            banner = np.zeros((STATUS_BAR_H, CAM_W * 2, 3), dtype=np.uint8)
            banner[:] = (0, 120, 0) if (n1 + n2) > 0 else (40, 40, 40)
            msg = (f"Looking for {criteria['color']} {criteria['item']}   |   "
                   f"flagged  cam1={n1}  cam2={n2}   |   Q=quit  C=change")
            cv2.putText(banner, msg, (10, 19),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
            cv2.imshow(win, np.vstack([combined, banner]))

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("c"):
                cv2.destroyWindow(win)
                crit = SearchCriteriaGUI(criteria["item"], criteria["color"]).run()
                if crit:
                    criteria["item"], criteria["color"] = crit
                    save_last_search(criteria["item"], criteria["color"])
                    # Reset evidence — old flags don't apply to new criteria.
                    evidence = [MatchEvidence(), MatchEvidence()]
                win = make_window_title(criteria["item"], criteria["color"])
                cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    finally:
        for s in streams:
            s.release()
        cv2.destroyAllWindows()


def find_search_weights():
    """Return the path of the search engine. Falls back to the frozen .pt
    if no GPU / engine export not possible — runtime will be slower but
    detection still works."""
    eng = _ensure_search_engine()
    if eng:
        return eng, "engine"
    if os.path.isfile(WORLD_SEARCH_PT):
        return WORLD_SEARCH_PT, "pt"
    # Last resort: bake classes into a fresh model in memory and run from
    # the base .pt. No persistent .pt is created in this branch.
    print("[search] no engine / frozen .pt — falling back to in-memory "
          "yolov8m-worldv2 with set_classes() (slower).")
    return WORLD_BASE_PT, "world-pt-inmem"


if __name__ == "__main__":
    if os.environ.get("BRITISH_NO_CONFIG") == "1":
        from dual_camera_viewer import load_sources_from_last_config
        sources = load_sources_from_last_config()
        if not sources:
            print("No saved camera config — open the launcher and configure cameras first.")
            sys.exit(1)
    else:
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

    weights, kind = find_search_weights()
    runtime = "TensorRT FP16 GPU" if kind == "engine" else (
        "PyTorch FP16 GPU" if _has_cuda() else "PyTorch CPU")
    print(f"Loading model: {weights}")
    print(f"  runtime={runtime}  imgsz={INFER_IMGSZ}")
    print(f"  classes baked in: {len(WORLD_SEARCH_CLASSES)}")

    run_search(sources, weights, item, color)
