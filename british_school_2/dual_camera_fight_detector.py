"""
Dual-camera fight detector.

Reuses the same camera-config GUI as the other apps. For each frame from
each camera it:

  1. Runs YOLO to find people (COCO class 0).
  2. Computes a frame-difference motion map vs. the previous frame.
  3. For every pair of people whose bounding boxes touch / overlap /
     sit close together, measures the average motion inside their union
     region.
  4. Accumulates a per-camera "fight score" over time. The score has to
     stay high for ~1 second before we raise an alarm — this filters out
     hugs, handshakes, crossing paths, and camera shake.

To plug in a real fight-classification model later, drop YOLO weights at:

    E:\\british_school_2\\fight_model.pt

When that file exists each of its classes is treated as a fight indicator
(same convention as the weapon detector's custom-model mode).

Controls:
    S       -> save a snapshot of the current view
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
from ultralytics import YOLO

from dual_camera_viewer import CameraConfigGUI
from dual_camera_tracker import FrameGrabber

try:
    import winsound
    HAVE_BEEP = True
except ImportError:
    HAVE_BEEP = False


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_YOLO = os.path.join(SCRIPT_DIR, "yolov8n.pt")
ALT_YOLO = r"c:\Users\Fo2sh\OneDrive\Desktop\detection and control\yolov8n.pt"
CUSTOM_FIGHT_MODEL = os.path.join(SCRIPT_DIR, "fight_model.pt")
EVIDENCE_DIR = os.path.join(SCRIPT_DIR, "fight_alerts")

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 32

PERSON_CLASS_ID = 0
PERSON_CONF = 0.40
CUSTOM_CONF = 0.45

# Pair-up rules for the heuristic mode.
PAIR_GAP_FRAC = 0.18      # bboxes within this fraction of frame width count as "close"
MIN_PAIR_AREA_FRAC = 0.005  # ignore tiny / very far away pairs

# Motion / temporal rules.
MOTION_THRESHOLD = 16.0   # mean abs frame-diff (0..255) considered "violent"
SCORE_SUSTAIN = 12.0      # consecutive high-motion frames required to alarm
SCORE_MAX = 24.0
SCORE_DECAY = 1.0
SCORE_GAIN = 1.0

ALERT_HOLD_S = 2.5
BEEP_COOLDOWN_S = 2.5
AUTO_SAVE_COOLDOWN_S = 4.0


def find_fight_weights():
    """Return (weights_path, mode) where mode is 'custom' or 'heuristic'."""
    if os.path.isfile(CUSTOM_FIGHT_MODEL):
        return CUSTOM_FIGHT_MODEL, "custom"
    if os.path.isfile(LOCAL_YOLO):
        return LOCAL_YOLO, "heuristic"
    if os.path.isfile(ALT_YOLO):
        return ALT_YOLO, "heuristic"
    return "yolov8n.pt", "heuristic"


def beep_async():
    if not HAVE_BEEP:
        return
    # Slightly lower / longer than the weapon beep so the two are distinguishable.
    threading.Thread(target=winsound.Beep, args=(900, 350), daemon=True).start()


def _bbox_center(b):
    x1, y1, x2, y2 = b
    return ((x1 + x2) * 0.5, (y1 + y2) * 0.5)


def _bbox_union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]),
            max(a[2], b[2]), max(a[3], b[3]))


def _bboxes_close(a, b, gap_px):
    """Overlap OR center-to-center distance within gap_px."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    overlap_x = (ax1 <= bx2) and (bx1 <= ax2)
    overlap_y = (ay1 <= by2) and (by1 <= ay2)
    if overlap_x and overlap_y:
        return True
    cax, cay = _bbox_center(a)
    cbx, cby = _bbox_center(b)
    return ((cax - cbx) ** 2 + (cay - cby) ** 2) ** 0.5 <= gap_px


def _motion_in_region(diff, bbox):
    h, w = diff.shape[:2]
    x1 = max(0, int(bbox[0]))
    y1 = max(0, int(bbox[1]))
    x2 = min(w, int(bbox[2]))
    y2 = min(h, int(bbox[3]))
    if x2 <= x1 or y2 <= y1:
        return 0.0
    return float(diff[y1:y2, x1:x2].mean())


class FightDetector:
    """Heuristic mode (proximity + motion) OR custom YOLO fight model."""

    def __init__(self, weights_path, mode):
        self.model = YOLO(weights_path)
        self.mode = mode
        # Per-camera state.
        self.prev_gray = {}
        self.score = {}
        if mode == "custom":
            self.label_for = dict(self.model.model.names)

    # --- heuristic mode ---------------------------------------------------

    def _detect_people(self, frame):
        result = self.model.predict(
            frame,
            classes=[PERSON_CLASS_ID],
            conf=PERSON_CONF,
            verbose=False,
        )[0]
        out = []
        if result.boxes is None:
            return out
        for box in result.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            out.append({"bbox": (x1, y1, x2, y2), "conf": float(box.conf[0])})
        return out

    def _frame_diff(self, frame, cam_id):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        prev = self.prev_gray.get(cam_id)
        self.prev_gray[cam_id] = gray
        if prev is None or prev.shape != gray.shape:
            return np.zeros_like(gray)
        return cv2.absdiff(gray, prev)

    def _heuristic(self, frame, cam_id):
        h, w = frame.shape[:2]
        people = self._detect_people(frame)
        diff = self._frame_diff(frame, cam_id)

        gap_px = PAIR_GAP_FRAC * w
        min_area = MIN_PAIR_AREA_FRAC * (w * h)

        interactions = []
        for i in range(len(people)):
            for j in range(i + 1, len(people)):
                a = people[i]["bbox"]
                b = people[j]["bbox"]
                if not _bboxes_close(a, b, gap_px):
                    continue
                u = _bbox_union(a, b)
                area = max(0, u[2] - u[0]) * max(0, u[3] - u[1])
                if area < min_area:
                    continue
                motion = _motion_in_region(diff, u)
                interactions.append({
                    "bbox": u,
                    "motion": motion,
                    "people": (a, b),
                })

        peak = max((it["motion"] for it in interactions), default=0.0)

        score = self.score.get(cam_id, 0.0)
        if peak >= MOTION_THRESHOLD and interactions:
            score = min(score + SCORE_GAIN, SCORE_MAX)
        else:
            score = max(score - SCORE_DECAY, 0.0)
        self.score[cam_id] = score

        is_fight = score >= SCORE_SUSTAIN
        return {
            "people": people,
            "interactions": interactions,
            "is_fight": is_fight,
            "score": score,
            "peak_motion": peak,
        }

    # --- custom-model mode ------------------------------------------------

    def _custom(self, frame, cam_id):
        result = self.model.predict(frame, conf=CUSTOM_CONF, verbose=False)[0]
        dets = []
        if result.boxes is not None:
            for box in result.boxes:
                cls = int(box.cls[0])
                conf = float(box.conf[0])
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                dets.append({
                    "bbox": (x1, y1, x2, y2),
                    "label": self.label_for.get(cls, str(cls)),
                    "conf": conf,
                })

        score = self.score.get(cam_id, 0.0)
        if dets:
            score = min(score + SCORE_GAIN, SCORE_MAX)
        else:
            score = max(score - SCORE_DECAY, 0.0)
        self.score[cam_id] = score

        return {
            "dets": dets,
            "is_fight": bool(dets),
            "score": score,
        }

    # --- public -----------------------------------------------------------

    def analyze(self, frame, cam_id):
        if self.mode == "custom":
            return self._custom(frame, cam_id)
        return self._heuristic(frame, cam_id)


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
            return placeholder, False
        return cv2.resize(frame, (CAM_W, CAM_H)), True

    def release(self):
        self.grabber.release()


class FightMonitor:
    WIN = "Dual-Cam Fight Detector  [S=snapshot  Q=quit]"

    def __init__(self, sources, weights_path, mode):
        self.detector = FightDetector(weights_path, mode)
        self.mode = mode
        self.streams = [
            CameraStream(sources[0], "Camera 1"),
            CameraStream(sources[1], "Camera 2"),
        ]
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        self.last_alert_t = 0.0
        self.last_beep_t = 0.0
        self.last_autosave_t = 0.0

    # --- drawing ----------------------------------------------------------

    def _draw_camera_label(self, frame, label, score):
        cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
        bar = f"{label}   score={score:.1f}/{SCORE_SUSTAIN:.0f}"
        cv2.putText(frame, bar, (8, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

    def _draw_heuristic(self, frame, info):
        # Faint boxes for every person.
        for p in info["people"]:
            x1, y1, x2, y2 = p["bbox"]
            cv2.rectangle(frame, (x1, y1), (x2, y2), (140, 140, 140), 1)

        # Highlight interaction regions; color = motion intensity.
        for it in info["interactions"]:
            x1, y1, x2, y2 = it["bbox"]
            hot = it["motion"] >= MOTION_THRESHOLD
            color = (0, 0, 255) if hot else (0, 200, 255)
            thickness = 3 if hot else 2
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
            tag = f"motion {it['motion']:.0f}"
            cv2.putText(frame, tag, (x1 + 4, max(y1 - 6, 14)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    def _draw_custom(self, frame, info):
        for d in info["dets"]:
            x1, y1, x2, y2 = d["bbox"]
            text = f"{d['label']}  {d['conf']:.0%}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 3)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            ty = max(y1 - 6, th + 4)
            cv2.rectangle(frame, (x1, ty - th - 6), (x1 + tw + 8, ty + 4),
                          (0, 0, 255), -1)
            cv2.putText(frame, text, (x1 + 4, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    # --- helpers ----------------------------------------------------------

    def _summary(self, infos):
        parts = []
        for i, info in enumerate(infos):
            if not info.get("is_fight"):
                continue
            if self.mode == "custom":
                top = max(info["dets"], key=lambda d: d["conf"], default=None)
                if top is not None:
                    parts.append(f"cam{i + 1}: {top['label']} {top['conf']:.0%}")
            else:
                parts.append(f"cam{i + 1}: motion {info['peak_motion']:.0f}")
        return " | ".join(parts)

    def _save_snapshot(self, output, prefix):
        ts = time.strftime("%Y%m%d_%H%M%S")
        fn = os.path.join(EVIDENCE_DIR, f"{prefix}_{ts}.jpg")
        cv2.imwrite(fn, output)
        print(f"[snapshot] saved {fn}")

    # --- main loop --------------------------------------------------------

    def start(self):
        cv2.namedWindow(self.WIN, cv2.WINDOW_AUTOSIZE)
        print(f"Fight detector running (mode={self.mode}). S=snapshot, Q=quit.")
        last_summary = ""

        while True:
            frames, infos = [], []
            for idx, s in enumerate(self.streams):
                frame, _ = s.read()
                info = self.detector.analyze(frame, cam_id=idx)
                if self.mode == "custom":
                    self._draw_custom(frame, info)
                else:
                    self._draw_heuristic(frame, info)
                self._draw_camera_label(frame, s.label, info.get("score", 0.0))
                frames.append(frame)
                infos.append(info)

            now = time.time()
            any_alert = any(info.get("is_fight") for info in infos)
            if any_alert:
                self.last_alert_t = now
                summary = self._summary(infos)
                if summary:
                    last_summary = summary
                if now - self.last_beep_t >= BEEP_COOLDOWN_S:
                    self.last_beep_t = now
                    beep_async()

            combined = np.hstack(frames)

            in_alert = (now - self.last_alert_t) < ALERT_HOLD_S
            banner = np.zeros((STATUS_BAR_H, CAM_W * 2, 3), dtype=np.uint8)
            if in_alert:
                bright = int((now * 4) % 2) == 0
                banner[:] = (0, 0, 255) if bright else (0, 0, 140)
                msg = f"!! POSSIBLE FIGHT !!   {last_summary}"
                txt_color = (255, 255, 255)
            else:
                banner[:] = (40, 40, 40)
                msg = "Monitoring...  no fight detected"
                txt_color = (200, 200, 200)
            cv2.putText(banner, msg, (10, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, txt_color, 2)

            output = np.vstack([combined, banner])
            cv2.imshow(self.WIN, output)

            if any_alert and now - self.last_autosave_t >= AUTO_SAVE_COOLDOWN_S:
                self.last_autosave_t = now
                self._save_snapshot(output, prefix="fight")

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s"):
                self._save_snapshot(output, prefix="manual")

        for s in self.streams:
            s.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    gui = CameraConfigGUI()
    gui.root.title("Fight Detector - Camera Setup")
    sources = gui.run()
    if not sources:
        print("Cancelled.")
        sys.exit(0)

    print(f"Camera 1: {sources[0]}")
    print(f"Camera 2: {sources[1]}")

    weights, mode = find_fight_weights()
    print(f"Loading model: {weights}  (mode={mode})")
    if mode == "heuristic":
        print("Heuristic mode -> proximity + motion analysis on detected people.")
        print("To use a trained fight-classification YOLO model instead, save it as:")
        print(f"  {CUSTOM_FIGHT_MODEL}")
    else:
        print("Custom fight model: every detected class is treated as a fight indicator.")

    monitor = FightMonitor(sources, weights, mode)
    monitor.start()
