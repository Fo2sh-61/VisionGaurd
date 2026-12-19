"""
Dual-camera weapon detector — GPU + TensorRT, designed for wall-mounted
CCTV with small/partially-occluded targets (school safety).

Pipeline:
    1. Read native-resolution frame from each camera (no pre-detection
       downscale — small objects need every pixel).
    2. Run YOLO + ByteTrack on the native frame to get detections + per-
       object track IDs.
    3. Per-track evidence accumulator: each track has a score that grows
       additively with every frame's confidence and decays slowly when
       the object is occluded. Alert fires when score crosses threshold
       and persists as long as the score does (handles brief reveals
       through long occlusion gaps).
    4. Display panel is the native frame downscaled to CAM_W x CAM_H,
       with detection boxes scaled accordingly.

Model selection (highest priority first):
    1. weapon_model.engine / weapon_model.pt    - your custom-trained model
    2. yolov8m-worldv2-school-{imgsz}.engine    - YOLO-World v2 with the
       school-safety class list baked in (see WORLD_WEAPON_CLASSES).
       Built automatically on first run (~3-7 min). Open vocabulary, so
       it can detect classes that aren't in any fixed dataset (box cutter,
       utility knife, pocket knife, ...).
    3. yolov8n-oiv7.engine / .pt                - Open Images V7 fallback.
    4. yolov8n.pt (COCO)                         - last-resort fallback.

Controls:
    S       -> save a snapshot of the current view
    D       -> toggle diagnostic mode (shows weak / non-weapon detections)
    Q       -> quit
"""

import os
# Low-latency RTSP flags (must be set before cv2 instantiates a capture).
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0",
)

import sys
import time
import threading
import cv2
import numpy as np
import torch
from ultralytics import YOLO

from dual_camera_viewer import CameraConfigGUI
# threaded reader: kills RTSP delay
from dual_camera_tracker_osnet import FrameGrabber

try:
    import winsound
    HAVE_BEEP = True
except ImportError:
    HAVE_BEEP = False


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "output")
LOCAL_YOLO = os.path.join(MODELS_DIR, "yolov8n.pt")
ALT_YOLO = r"c:\Users\Fo2sh\OneDrive\Desktop\detection and control\yolov8n.pt"
CUSTOM_WEAPON_PT = os.path.join(MODELS_DIR, "weapon_model.pt")
CUSTOM_WEAPON_ENGINE = os.path.join(MODELS_DIR, "weapon_model.engine")
INFER_IMGSZ = 960         # bumped from 640 -> 960: better recall on small/
                          # thin objects from wall-mounted CCTV. Engine
                          # filename includes this so changing imgsz forces
                          # a rebuild rather than silently mismatching.

# YOLO-World v2 (open-vocabulary) — best fit for school-safety weapon coverage
# because it lets us detect classes that don't exist in any pretrained dataset
# (box cutter, utility knife, pocket knife, ...).
WORLD_BASE_PT = os.path.join(MODELS_DIR, "yolov8m-worldv2.pt")
WORLD_FROZEN_PT = os.path.join(MODELS_DIR, "yolov8m-worldv2-school.pt")
WORLD_ENGINE = os.path.join(MODELS_DIR,
                            f"yolov8m-worldv2-school-{INFER_IMGSZ}.engine")
WORLD_WEAPON_CLASSES = [
    "knife", "kitchen knife", "pocket knife",
    "box cutter", "utility knife", "razor blade",
    "screwdriver", "scissors",
    "hammer", "axe", "baseball bat",
    "handgun", "pistol", "rifle", "shotgun",
    "machete", "sword", "dagger",
]
OIV7_PT = os.path.join(MODELS_DIR, "yolov8n-oiv7.pt")
OIV7_ENGINE = os.path.join(MODELS_DIR, "yolov8n-oiv7.engine")
EVIDENCE_DIR = os.path.join(OUTPUT_DIR, "weapon_alerts")

CAM_W, CAM_H = 640, 480   # display-panel size (per camera)
STATUS_BAR_H = 32

# COCO IDs (only used as last-resort fallback).
COCO_WEAPON_IDS = {34: "bat", 43: "knife", 76: "scissors"}

# Open Images V7 IDs - the focus list.
# "Drill" and generic "Tool" are excluded by default (too many false positives
# in normal indoor scenes). Add 170/541 here if you want them flagged.
OIV7_WEAPON_IDS = {
    14:  "axe",
    26:  "baseball bat",
    150: "dagger",
    234: "hammer",
    238: "handgun",
    292: "kitchen knife",
    296: "knife",
    423: "rifle",
    438: "scissors",
    441: "screwdriver",
    457: "shotgun",
    512: "sword",
    580: "weapon",
}

# Detector-level confidence (intentionally low — the per-track evidence
# accumulator filters flicker, so we want maximum recall here).
CONF_THRESHOLD = 0.10
DEBUG_CONF_THRESHOLD = 0.03
ALERT_HOLD_S = 1.5
BEEP_COOLDOWN_S = 2.0
AUTO_SAVE_COOLDOWN_S = 3.0

# Person-aware crop pass: detect people first, then run the weapon model
# AGAIN on each person's bbox (with padding, batched). The weapon goes
# from ~2% of the input to ~25% of the input, which dramatically improves
# small-object recall — the "weapon-held-near-body / weapon-at-distance"
# false-negative case. Person detector is yolov8s (COCO class 0), used
# only for finding people; weapons are still scored by the main model.
PERSON_DETECTOR_PT = os.path.join(MODELS_DIR, "yolov8s.pt")
PERSON_DETECT_IMGSZ = 480        # 480 is plenty for whole-body persons
                                 # and ~2x faster than 640.
# Engine filename includes imgsz so changing PERSON_DETECT_IMGSZ forces a
# rebuild rather than silently mismatching the static engine shape.
PERSON_DETECTOR_ENGINE = os.path.join(MODELS_DIR,
                                      f"yolov8s-{PERSON_DETECT_IMGSZ}.engine")
PERSON_CONF = 0.30
# Padding around each person bbox before re-detecting weapons. Too small
# = weapon at the edge of the body gets clipped; too large = less zoom
# benefit. 0.15 means each side grows by 15% of the bbox dimension.
PERSON_CROP_PAD_RATIO = 0.15
# When merging full-frame and crop detections, dedupe boxes whose IOU is
# above this threshold (keep the one with higher confidence).
MERGE_IOU_THRESH = 0.45
# Crop-pass frequency: run the per-person crop inference every Nth frame.
# Each person costs an extra ~30 ms inference at imgsz=960 on a static
# batch=1 engine, so a scene with 3 people running every frame is ~90 ms
# of added latency. Setting this to 2 halves that cost while still
# checking person regions ~15 FPS — plenty for school CCTV. Set to 1 for
# every-frame coverage, or 0 to disable the crop pass entirely.
CROP_PASS_INTERVAL = 2

# Per-track evidence accumulator parameters.
#   EV_DECAY:           multiplicative score decay per processed frame.
#                       0.94 -> ~25% score loss in 5 frames, ~50% in 12.
#                       Slow enough that a track surviving 1-second occlusion
#                       at 30 FPS still keeps ~16% of its peak score.
#   EV_ALERT_SCORE:     score that promotes a track to "weapon detected".
#                       0.40 means a single conf=0.40 detection alerts
#                       immediately, OR ~3 conf=0.20 frames cumulatively.
#   EV_DROP_SCORE:      score below which a track is forgotten entirely.
#   EV_MAX_SCORE:       cap to prevent runaway scores on long-visible weapons.
EV_DECAY = 0.94
EV_ALERT_SCORE = 0.40
EV_DROP_SCORE = 0.03
EV_MAX_SCORE = 1.50


def _has_cuda():
    try:
        return torch.cuda.is_available()
    except Exception:
        return False


def _iou(b1, b2):
    """Intersection-over-Union for axis-aligned bboxes (x1,y1,x2,y2)."""
    ax1, ay1, ax2, ay2 = b1
    bx1, by1, bx2, by2 = b2
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    inter = iw * ih
    if inter == 0:
        return 0.0
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / max(union, 1)


def _nms_merge(detections, iou_thresh=MERGE_IOU_THRESH):
    """Greedy NMS dedupe across full-frame and crop-pass detections.
    Keeps the highest-confidence detection in each cluster of overlapping
    boxes (regardless of class label — same object detected twice with
    different labels is rare but always picks the more confident one)."""
    detections = sorted(detections, key=lambda d: -d["conf"])
    keep = []
    for d in detections:
        if any(_iou(d["bbox"], k["bbox"]) >= iou_thresh for k in keep):
            continue
        keep.append(d)
    return keep


def _ensure_engine(pt_path, engine_path, imgsz=INFER_IMGSZ):
    """If engine is missing but .pt exists, build the engine once (FP16)."""
    if os.path.isfile(engine_path):
        return engine_path
    if not os.path.isfile(pt_path):
        return None
    if not _has_cuda():
        return None
    print(f"[trt] building engine from {os.path.basename(pt_path)} "
          f"(FP16, imgsz {imgsz}) — one-time, takes ~1-3 min ...")
    YOLO(pt_path).export(format="engine", half=True, imgsz=imgsz,
                         device=0, dynamic=False, simplify=True, verbose=False)
    # Ultralytics names the output <pt-stem>.engine regardless of imgsz; if
    # the caller wants a tagged filename, rename so the cache hits next run.
    default_engine = os.path.splitext(pt_path)[0] + ".engine"
    if os.path.isfile(default_engine) and default_engine != engine_path:
        os.replace(default_engine, engine_path)
    return engine_path if os.path.isfile(engine_path) else None


def _ensure_world_engine(imgsz=INFER_IMGSZ):
    """Prepare yolov8m-worldv2 with school-safety classes baked in, then
    export to TensorRT. All steps are idempotent — run repeatedly is safe."""
    if os.path.isfile(WORLD_ENGINE):
        return WORLD_ENGINE
    if not _has_cuda():
        return None
    # Step 1: download the base YOLO-World weights if missing (~50 MB).
    # Ultralytics auto-downloads from its CDN on YOLO("yolov8m-worldv2.pt").
    if not os.path.isfile(WORLD_FROZEN_PT):
        print("[world] loading yolov8m-worldv2 (auto-downloads ~50 MB if missing) ...")
        m = YOLO(WORLD_BASE_PT if os.path.isfile(WORLD_BASE_PT) else "yolov8m-worldv2.pt")
        print(f"[world] baking in {len(WORLD_WEAPON_CLASSES)} school-safety "
              f"classes: {WORLD_WEAPON_CLASSES}")
        m.set_classes(WORLD_WEAPON_CLASSES)
        m.save(WORLD_FROZEN_PT)
        print(f"[world] saved frozen-class weights -> "
              f"{os.path.basename(WORLD_FROZEN_PT)}")
    # Step 2: export the frozen-class .pt to a TRT engine.
    # Ultralytics names the output after the source .pt (no imgsz suffix),
    # but we cache under an imgsz-tagged name so changing INFER_IMGSZ forces
    # a rebuild instead of silently reusing the wrong engine. Rename after
    # export so the next run hits the cache.
    print(f"[world] building TensorRT engine "
          f"(FP16, imgsz {imgsz}) — one-time, ~3-7 min ...")
    YOLO(WORLD_FROZEN_PT).export(
        format="engine", half=True, imgsz=imgsz, device=0,
        dynamic=False, simplify=True, verbose=False,
    )
    default_engine = os.path.splitext(WORLD_FROZEN_PT)[0] + ".engine"
    if os.path.isfile(default_engine) and default_engine != WORLD_ENGINE:
        os.replace(default_engine, WORLD_ENGINE)
    return WORLD_ENGINE if os.path.isfile(WORLD_ENGINE) else None


def find_weapon_weights():
    """Return (weights_path, mode). Mode is one of:
       'custom' / 'world' / 'oiv7' / 'coco'."""
    # 1) Custom model (if user has trained one).
    if os.path.isfile(CUSTOM_WEAPON_ENGINE):
        return CUSTOM_WEAPON_ENGINE, "custom"
    eng = _ensure_engine(CUSTOM_WEAPON_PT, CUSTOM_WEAPON_ENGINE)
    if eng:
        return eng, "custom"
    if os.path.isfile(CUSTOM_WEAPON_PT):
        return CUSTOM_WEAPON_PT, "custom"

    # 2) YOLO-World v2 — open-vocabulary, school-safety class list.
    eng = _ensure_world_engine()
    if eng:
        return eng, "world"
    if os.path.isfile(WORLD_FROZEN_PT):
        return WORLD_FROZEN_PT, "world"

    # 3) Open Images V7 — broad weapon coverage but limited class list.
    if os.path.isfile(OIV7_ENGINE):
        return OIV7_ENGINE, "oiv7"
    eng = _ensure_engine(OIV7_PT, OIV7_ENGINE)
    if eng:
        return eng, "oiv7"
    if os.path.isfile(OIV7_PT):
        return OIV7_PT, "oiv7"

    # 4) Last resort: COCO.
    if os.path.isfile(LOCAL_YOLO):
        return LOCAL_YOLO, "coco"
    if os.path.isfile(ALT_YOLO):
        return ALT_YOLO, "coco"
    return "yolov8n.pt", "coco"


def beep_async():
    if not HAVE_BEEP:
        return
    threading.Thread(target=winsound.Beep, args=(1200, 250), daemon=True).start()


class WeaponDetector:
    def __init__(self, weights_path, mode):
        is_engine = weights_path.lower().endswith(".engine")
        # task=detect avoids ultralytics auto-detecting the wrong head when
        # loading bare engine files.
        self.model = YOLO(weights_path, task="detect")
        self.mode = mode
        self.is_engine = is_engine
        # Engine files are already FP16 + GPU-resident from the export step.
        # For .pt fallbacks we ask predict() to use GPU + FP16 explicitly.
        self.device = 0 if _has_cuda() else "cpu"
        self.use_half = (not is_engine) and _has_cuda()

        # Full class-name table for diagnostic mode (shows non-weapon classes).
        # Ultralytics may expose `names` as either a dict {idx: name} or a
        # list [name, ...] (YOLO-World after set_classes() uses a list).
        raw_names = getattr(getattr(self.model, "model", None), "names", None)
        if raw_names is None:
            raw_names = getattr(self.model, "names", {})
        if isinstance(raw_names, dict):
            self.all_names = dict(raw_names)
        else:
            self.all_names = {i: n for i, n in enumerate(raw_names)}

        if mode == "coco":
            self.label_for = dict(COCO_WEAPON_IDS)
            self.classes_filter = list(COCO_WEAPON_IDS.keys())
        elif mode == "oiv7":
            self.label_for = dict(OIV7_WEAPON_IDS)
            self.classes_filter = list(OIV7_WEAPON_IDS.keys())
        elif mode == "world":
            # YOLO-World engine: classes were baked in at export time, so
            # output indices map 0..N-1 to WORLD_WEAPON_CLASSES. Every class
            # is a weapon class — no extra filter needed.
            self.label_for = {i: name for i, name
                              in enumerate(WORLD_WEAPON_CLASSES)}
            self.classes_filter = None
            # Engine metadata for non-engine YOLO-World may not include the
            # frozen names — inject them so debug-mode labels are correct.
            if not self.all_names:
                self.all_names = dict(self.label_for)
        else:
            # Custom model: every class is a weapon class.
            self.label_for = dict(self.all_names)
            self.classes_filter = None  # no filter -> accept all

        # Diagnostic mode: lower threshold, no class filter -> see what the
        # model actually thinks. Toggle with D in the viewer.
        self.debug_mode = False

        # Person detector for the crop pass. Best-effort: prefer the
        # existing yolov8s.engine, fall back to .pt, fall back to None
        # (in which case we just skip the crop pass — no crash).
        self.person_model = self._load_person_detector()
        if self.person_model is None:
            print("[crop-pass] disabled — no yolov8s person detector found.")
        else:
            print("[crop-pass] enabled — running weapon model on each "
                  "detected person's crop.")

    def _load_person_detector(self):
        eng = _ensure_engine(PERSON_DETECTOR_PT, PERSON_DETECTOR_ENGINE,
                             imgsz=PERSON_DETECT_IMGSZ)
        if eng:
            return YOLO(eng, task="detect")
        if os.path.isfile(PERSON_DETECTOR_PT):
            return YOLO(PERSON_DETECTOR_PT, task="detect")
        return None

    def detect(self, frame, do_crop_pass=True):
        """Run weapon detection on a native-resolution frame.

        Two passes are merged: a full-frame pass (catches obvious weapons)
        and a person-aware crop pass (each person's bbox is re-detected
        zoomed-in, which is what saves the small-weapon-held-near-body
        case). NMS dedupes overlapping boxes. Detections are in INPUT
        FRAME coords; the caller is responsible for scaling to display.
        do_crop_pass=False skips the crop pass for this call (used by the
        monitor loop to throttle crop frequency)."""
        full_dets = self._detect_full_frame(frame)
        # Skip the crop pass in debug mode (the user wants to see what the
        # model thinks of the raw frame, no extra plumbing).
        if (not do_crop_pass) or self.person_model is None or self.debug_mode:
            return full_dets
        persons = self._detect_persons(frame)
        crops, offsets = self._make_person_crops(frame, persons)
        crop_dets = self._detect_in_crops(crops, offsets)
        return _nms_merge(full_dets + crop_dets)

    def _detect_full_frame(self, frame):
        """Full-frame detection path. Uses .predict() (not .track()) on
        purpose — Ultralytics keeps separate predictor objects for track
        vs predict, so mixing them on a TRT engine forces a fresh load
        every time you switch (visible as "Loading ... .engine" twice in
        the logs). Sticking to predict() means one engine load and one
        warm pipeline. TrackEvidence isn't wired into the monitor anyway,
        so we lose nothing by dropping ByteTrack here."""
        if self.debug_mode:
            kwargs = {"conf": DEBUG_CONF_THRESHOLD, "imgsz": INFER_IMGSZ,
                      "device": self.device, "verbose": False}
        else:
            kwargs = {"conf": CONF_THRESHOLD, "imgsz": INFER_IMGSZ,
                      "device": self.device, "verbose": False}
            if self.classes_filter is not None:
                kwargs["classes"] = self.classes_filter
        if self.use_half:
            kwargs["half"] = True
        result = self.model.predict(frame, **kwargs)[0]
        return self._boxes_to_dets(result, ox=0, oy=0, tracked=False)

    def _detect_persons(self, frame):
        """Returns list of (x1,y1,x2,y2) for each detected person."""
        if self.person_model is None:
            return []
        kwargs = {"conf": PERSON_CONF, "imgsz": PERSON_DETECT_IMGSZ,
                  "device": self.device, "verbose": False, "classes": [0]}
        # Person engine is FP16; person .pt fallback wants explicit half on GPU.
        person_is_engine = (PERSON_DETECTOR_ENGINE.lower().endswith(".engine")
                            and os.path.isfile(PERSON_DETECTOR_ENGINE))
        if (not person_is_engine) and _has_cuda():
            kwargs["half"] = True
        result = self.person_model.predict(frame, **kwargs)[0]
        persons = []
        if result.boxes is None:
            return persons
        for box in result.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            persons.append((x1, y1, x2, y2))
        return persons

    def _make_person_crops(self, frame, persons):
        """Crop each person's bbox with PERSON_CROP_PAD_RATIO padding.
        Returns (crops, offsets) where each crop is a sub-image and each
        offset is its (x, y) origin in the original frame's coordinate
        space (so we can map detections back)."""
        h, w = frame.shape[:2]
        crops, offsets = [], []
        for x1, y1, x2, y2 in persons:
            bw, bh = x2 - x1, y2 - y1
            pad = int(max(bw, bh) * PERSON_CROP_PAD_RATIO)
            cx1 = max(0, x1 - pad)
            cy1 = max(0, y1 - pad)
            cx2 = min(w, x2 + pad)
            cy2 = min(h, y2 + pad)
            if cx2 - cx1 < 16 or cy2 - cy1 < 16:
                # Crop too tiny to be useful.
                continue
            crops.append(frame[cy1:cy2, cx1:cx2])
            offsets.append((cx1, cy1))
        return crops, offsets

    def _detect_in_crops(self, crops, offsets):
        """Run the weapon model on each person crop and return detections
        mapped back to frame coords. Calls predict() once per crop because
        the existing TRT engine was exported with static batch=1
        (dynamic=False); batching would require rebuilding the engine."""
        if not crops:
            return []
        kwargs = {"conf": CONF_THRESHOLD, "imgsz": INFER_IMGSZ,
                  "device": self.device, "verbose": False}
        if self.classes_filter is not None:
            kwargs["classes"] = self.classes_filter
        if self.use_half:
            kwargs["half"] = True
        out = []
        for crop, (ox, oy) in zip(crops, offsets):
            result = self.model.predict(crop, **kwargs)[0]
            out.extend(self._boxes_to_dets(result, ox=ox, oy=oy, tracked=False))
        return out

    def _boxes_to_dets(self, result, ox, oy, tracked):
        """Convert a YOLO result's boxes into our detection-dict format.
        ox/oy are the crop origin (0/0 for full-frame) so bboxes land in
        original-frame coordinates."""
        out = []
        if result is None or result.boxes is None:
            return out
        weapon_ids = set(self.label_for.keys()) if self.classes_filter else None
        for box in result.boxes:
            cls = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            tid = None
            if tracked and box.id is not None:
                tid = int(box.id[0])
            if self.debug_mode:
                label = self.all_names.get(cls, str(cls))
                is_weapon = (weapon_ids is None) or (cls in weapon_ids)
            else:
                label = self.label_for.get(cls, str(cls))
                is_weapon = True
            out.append({"bbox": (x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        "label": label, "conf": conf, "cls": cls,
                        "track_id": tid, "is_weapon": is_weapon})
        return out


class TrackEvidence:
    """Per-track evidence accumulator for partial-occlusion robustness.

    Each track has a score that grows additively with detection confidence
    and decays multiplicatively per processed frame. A weapon visible briefly
    then occluded retains evidence — alert only drops after sustained absence.

    Tracks are keyed by (camera_index, track_id) so the same physical object
    seen on two cameras has independent evidence. Detections without a track
    ID (ByteTrack hasn't confirmed them yet) are stored under a synthetic
    transient key per frame, so they can flicker into the live view but
    don't accumulate evidence.
    """

    def __init__(self):
        self._tracks = {}   # (cam_i, tid) -> {"score","label","conf","bbox","cls"}
        self._transient = {}  # cam_i -> [det, ...] (this-frame only, no tid)

    def update(self, cam_i, dets):
        # Decay all known tracks; drop the dead ones.
        for k in list(self._tracks.keys()):
            self._tracks[k]["score"] *= EV_DECAY
            if self._tracks[k]["score"] < EV_DROP_SCORE:
                del self._tracks[k]
        # Bump scores for confirmed (tracked) detections; collect transients.
        transient = []
        for d in dets:
            if not d.get("is_weapon", True):
                # Pass non-weapon dets through as transients (debug-mode use).
                transient.append(d)
                continue
            tid = d.get("track_id")
            if tid is None:
                transient.append(d)
                continue
            key = (cam_i, tid)
            cur = self._tracks.get(key, {"score": 0.0})
            new_score = min(EV_MAX_SCORE, cur["score"] + d["conf"])
            self._tracks[key] = {
                "score": new_score,
                "label": d["label"],
                "conf": d["conf"],
                "bbox": d["bbox"],
                "cls": d["cls"],
                "is_weapon": True,
            }
        self._transient[cam_i] = transient

    def view_for(self, cam_i):
        """All things to draw for camera cam_i: confirmed tracks (with their
        score) + transient detections (no score)."""
        confirmed = []
        for (ci, tid), v in self._tracks.items():
            if ci != cam_i:
                continue
            confirmed.append({
                "track_id": tid, "score": v["score"],
                "label": v["label"], "conf": v["conf"], "bbox": v["bbox"],
                "is_weapon": v.get("is_weapon", True),
                "alerting": v["score"] >= EV_ALERT_SCORE,
            })
        return confirmed, list(self._transient.get(cam_i, []))

    def has_alert(self):
        return any(v["score"] >= EV_ALERT_SCORE
                   for v in self._tracks.values())

    def alert_summary(self):
        parts_by_cam = {}
        for (ci, tid), v in self._tracks.items():
            if v["score"] < EV_ALERT_SCORE:
                continue
            parts_by_cam.setdefault(ci, []).append(v)
        out = []
        for ci in sorted(parts_by_cam):
            top = max(parts_by_cam[ci], key=lambda v: v["score"])
            out.append(f"cam{ci+1}: {top['label']} "
                       f"(score {top['score']:.2f})")
        return " | ".join(out)


class CameraStream:
    def __init__(self, src, label):
        self.src = src
        self.label = label
        # For local webcams (integer device IDs) ask the driver for 1080p.
        # If the camera doesn't support it, the driver picks the closest
        # supported resolution; we just print whatever we got. RTSP/file
        # sources keep the source's native resolution.
        target_res = (1920, 1080) if isinstance(src, int) else None
        self.grabber = FrameGrabber(src, target_resolution=target_res)
        try:
            actual_w = int(self.grabber.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_h = int(self.grabber.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        except Exception:
            actual_w, actual_h = 0, 0
        self.native_w, self.native_h = actual_w, actual_h
        if actual_w and actual_h:
            print(f"[cam] {label}: capture resolution {actual_w}x{actual_h}")

    def read(self):
        """Returns the NATIVE-resolution frame (no pre-detection downscale).
        The display layer is responsible for resizing for the panel."""
        ok, frame = self.grabber.read()
        if not ok:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: No Signal",
                        (120, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (0, 0, 255), 2)
            return placeholder, False
        return frame, True

    def release(self):
        self.grabber.release()


class WeaponMonitor:
    WIN = "Dual-Cam Weapon Detector  [S=snapshot  Q=quit]"

    def __init__(self, sources, weights_path, mode):
        self.detector = WeaponDetector(weights_path, mode)
        self.streams = [
            CameraStream(sources[0], "Camera 1"),
            CameraStream(sources[1], "Camera 2"),
        ]
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        self.last_alert_t = 0.0
        self.last_beep_t = 0.0
        self.last_autosave_t = 0.0
        # Per-camera frame counters for the crop-pass interval gate.
        self._frame_idx = [0, 0]

    def _draw_camera_label(self, frame, label):
        cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
        cv2.putText(frame, label, (8, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

    def _draw_dets(self, frame, dets):
        for d in dets:
            x1, y1, x2, y2 = d["bbox"]
            # Red = weapon class, yellow = non-weapon (debug-mode only).
            color = (0, 0, 255) if d.get("is_weapon", True) else (0, 200, 255)
            text = f"{d['label']}  {d['conf']:.0%}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            ty = max(y1 - 6, th + 4)
            cv2.rectangle(frame, (x1, ty - th - 6), (x1 + tw + 8, ty + 4),
                          color, -1)
            cv2.putText(frame, text, (x1 + 4, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    def _summary(self, dets_per_cam):
        parts = []
        for i, dets in enumerate(dets_per_cam):
            weapon_dets = [d for d in dets if d.get("is_weapon", True)]
            if weapon_dets:
                top = max(weapon_dets, key=lambda d: d["conf"])
                parts.append(f"cam{i + 1}: {top['label']} {top['conf']:.0%}")
        return " | ".join(parts)

    def _save_snapshot(self, output, dets_per_cam, prefix):
        ts = time.strftime("%Y%m%d_%H%M%S")
        labels = []
        for dets in dets_per_cam:
            for d in dets:
                labels.append(d["label"])
        tag = "-".join(sorted(set(labels))) or "alert"
        fn = os.path.join(EVIDENCE_DIR, f"{prefix}_{ts}_{tag}.jpg")
        cv2.imwrite(fn, output)
        print(f"[snapshot] saved {fn}")

    def start(self):
        cv2.namedWindow(self.WIN, cv2.WINDOW_AUTOSIZE)
        print("Weapon detector running. S=snapshot, D=debug-mode toggle, Q=quit.")
        last_summary = ""

        while True:
            frames, dets_per_cam = [], []
            for cam_i, s in enumerate(self.streams):
                native_frame, ok = s.read()
                # Detection runs on native pixels — small/distant weapons
                # need every pixel. Display panel is downscaled separately.
                # Crop pass is throttled per CROP_PASS_INTERVAL to keep
                # latency low without giving up small-object recall.
                self._frame_idx[cam_i] += 1
                do_crop = (CROP_PASS_INTERVAL > 0
                           and (self._frame_idx[cam_i]
                                % CROP_PASS_INTERVAL == 0))
                dets = (self.detector.detect(native_frame, do_crop_pass=do_crop)
                        if ok else [])
                # Downscale to the display panel and scale bboxes to match.
                nh, nw = native_frame.shape[:2]
                if (nw, nh) != (CAM_W, CAM_H):
                    display_frame = cv2.resize(native_frame, (CAM_W, CAM_H))
                    sx = CAM_W / float(nw)
                    sy = CAM_H / float(nh)
                    display_dets = [
                        {**d, "bbox": (int(d["bbox"][0] * sx),
                                       int(d["bbox"][1] * sy),
                                       int(d["bbox"][2] * sx),
                                       int(d["bbox"][3] * sy))}
                        for d in dets
                    ]
                else:
                    display_frame = native_frame
                    display_dets = dets
                self._draw_dets(display_frame, display_dets)
                self._draw_camera_label(display_frame, s.label)
                frames.append(display_frame)
                dets_per_cam.append(dets)

            now = time.time()
            # Only weapon-class detections trigger the alert (matters in debug
            # mode, where non-weapon classes are also returned).
            any_alert = any(d.get("is_weapon", True)
                            for dets in dets_per_cam for d in dets)
            if any_alert:
                self.last_alert_t = now
                last_summary = self._summary(dets_per_cam)
                if now - self.last_beep_t >= BEEP_COOLDOWN_S:
                    self.last_beep_t = now
                    beep_async()

            combined = np.hstack(frames)

            in_alert = (now - self.last_alert_t) < ALERT_HOLD_S
            banner = np.zeros((STATUS_BAR_H, CAM_W * 2, 3), dtype=np.uint8)
            if in_alert:
                # Flash the banner — alternating bright red / dark red.
                bright = int((now * 4) % 2) == 0
                banner[:] = (0, 0, 255) if bright else (0, 0, 140)
                msg = f"!! WEAPON DETECTED !!   {last_summary}"
                txt_color = (255, 255, 255)
            else:
                banner[:] = (40, 40, 40)
                msg = "Monitoring...  no weapons detected"
                txt_color = (200, 200, 200)
            if self.detector.debug_mode:
                msg = f"[DEBUG MODE — showing all classes @ conf>={DEBUG_CONF_THRESHOLD:.2f}]  {msg}"
            cv2.putText(banner, msg, (10, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, txt_color, 2)

            output = np.vstack([combined, banner])
            cv2.imshow(self.WIN, output)

            # Auto-save evidence on alerts (rate-limited).
            if any_alert and now - self.last_autosave_t >= AUTO_SAVE_COOLDOWN_S:
                self.last_autosave_t = now
                self._save_snapshot(output, dets_per_cam, prefix="alert")

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s"):
                self._save_snapshot(output, dets_per_cam, prefix="manual")
            if key == ord("d"):
                self.detector.debug_mode = not self.detector.debug_mode
                print(f"[debug] mode {'ON' if self.detector.debug_mode else 'OFF'}"
                      f" (conf>={DEBUG_CONF_THRESHOLD if self.detector.debug_mode else CONF_THRESHOLD})")

        for s in self.streams:
            s.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    if os.environ.get("BRITISH_NO_CONFIG") == "1":
        from dual_camera_viewer import load_sources_from_last_config
        sources = load_sources_from_last_config()
        if not sources:
            print("No saved camera config — open the launcher and configure cameras first.")
            sys.exit(1)
    else:
        gui = CameraConfigGUI()
        gui.root.title("Weapon Detector - Camera Setup")
        sources = gui.run()
        if not sources:
            print("Cancelled.")
            sys.exit(0)

    print(f"Camera 1: {sources[0]}")
    print(f"Camera 2: {sources[1]}")

    weights, mode = find_weapon_weights()
    runtime = "TensorRT FP16 GPU" if weights.lower().endswith(".engine") \
        else ("PyTorch FP16 GPU" if _has_cuda() else "PyTorch CPU")
    print(f"Loading model: {weights}")
    print(f"  mode={mode}  runtime={runtime}")
    if mode == "coco":
        print("COCO mode -> detecting: knife, scissors, baseball bat only.")
        print("Drop a custom-trained YOLO model at one of these paths for "
              "better coverage:")
        print(f"  {CUSTOM_WEAPON_PT}   (will auto-export to .engine on first run)")
        print(f"  {CUSTOM_WEAPON_ENGINE}")
    elif mode == "oiv7":
        cls_list = ", ".join(sorted(OIV7_WEAPON_IDS.values()))
        print(f"OIV7 mode -> detecting: {cls_list}")
    elif mode == "world":
        cls_list = ", ".join(WORLD_WEAPON_CLASSES)
        print(f"YOLO-World mode -> detecting: {cls_list}")
    else:
        custom_classes = list(WeaponDetector(weights, mode).label_for.values())
        print(f"Custom model classes treated as weapons: {custom_classes}")

    monitor = WeaponMonitor(sources, weights, mode)
    monitor.start()
