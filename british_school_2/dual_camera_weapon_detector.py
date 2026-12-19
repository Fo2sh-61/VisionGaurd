"""
Dual-camera weapon detector.

Reuses the same camera-config GUI as the other apps (so the last-used setup
is auto-loaded). For each frame from each camera, runs YOLO to find weapons
and raises a visible + audible alert.

Default model: YOLOv8n on COCO, which only knows about a small subset of
weapons -> knife / scissors / baseball bat. To cover guns and other weapons
you must drop a custom-trained YOLO weights file at:

    E:\\british_school_2\\weapon_model.pt

When that file exists it is used in place of COCO and ALL of its classes
are treated as weapons.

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
from dual_camera_tracker import FrameGrabber  # threaded reader: kills RTSP delay

try:
    import winsound
    HAVE_BEEP = True
except ImportError:
    HAVE_BEEP = False


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_YOLO = os.path.join(SCRIPT_DIR, "yolov8n.pt")
ALT_YOLO = r"c:\Users\Fo2sh\OneDrive\Desktop\detection and control\yolov8n.pt"
CUSTOM_WEAPON_MODEL = os.path.join(SCRIPT_DIR, "weapon_model.pt")
EVIDENCE_DIR = os.path.join(SCRIPT_DIR, "weapon_alerts")

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 32

COCO_WEAPON_IDS = {34: "bat", 43: "knife", 76: "scissors"}

CONF_THRESHOLD = 0.35
ALERT_HOLD_S = 1.5      # banner stays red this long after the last detection
BEEP_COOLDOWN_S = 2.0   # min seconds between alarm beeps
AUTO_SAVE_COOLDOWN_S = 3.0  # min seconds between auto-saved alert snapshots


def find_weapon_weights():
    """Return (weights_path, mode) where mode is 'custom' or 'coco'."""
    if os.path.isfile(CUSTOM_WEAPON_MODEL):
        return CUSTOM_WEAPON_MODEL, "custom"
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
        self.model = YOLO(weights_path)
        self.mode = mode
        if mode == "coco":
            self.label_for = dict(COCO_WEAPON_IDS)
            self.classes_filter = list(COCO_WEAPON_IDS.keys())
        else:
            # Custom model: assume every class is a weapon class.
            self.label_for = dict(self.model.model.names)
            self.classes_filter = None  # no filter -> accept all

    def detect(self, frame):
        kwargs = {"conf": CONF_THRESHOLD, "verbose": False}
        if self.classes_filter is not None:
            kwargs["classes"] = self.classes_filter
        result = self.model.predict(frame, **kwargs)[0]
        out = []
        if result.boxes is None:
            return out
        for box in result.boxes:
            cls = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            label = self.label_for.get(cls, str(cls))
            out.append({"bbox": (x1, y1, x2, y2), "label": label, "conf": conf})
        return out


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

    def _draw_camera_label(self, frame, label):
        cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
        cv2.putText(frame, label, (8, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

    def _draw_dets(self, frame, dets):
        for d in dets:
            x1, y1, x2, y2 = d["bbox"]
            text = f"{d['label']}  {d['conf']:.0%}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 3)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            ty = max(y1 - 6, th + 4)
            cv2.rectangle(frame, (x1, ty - th - 6), (x1 + tw + 8, ty + 4),
                          (0, 0, 255), -1)
            cv2.putText(frame, text, (x1 + 4, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    def _summary(self, dets_per_cam):
        parts = []
        for i, dets in enumerate(dets_per_cam):
            if dets:
                top = max(dets, key=lambda d: d["conf"])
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
        print("Weapon detector running. S=snapshot, Q=quit.")
        last_summary = ""

        while True:
            frames, dets_per_cam = [], []
            for s in self.streams:
                frame, _ = s.read()
                dets = self.detector.detect(frame)
                self._draw_dets(frame, dets)
                self._draw_camera_label(frame, s.label)
                frames.append(frame)
                dets_per_cam.append(dets)

            now = time.time()
            any_alert = any(dets_per_cam[0]) or any(dets_per_cam[1])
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

        for s in self.streams:
            s.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    gui = CameraConfigGUI()
    gui.root.title("Weapon Detector - Camera Setup")
    sources = gui.run()
    if not sources:
        print("Cancelled.")
        sys.exit(0)

    print(f"Camera 1: {sources[0]}")
    print(f"Camera 2: {sources[1]}")

    weights, mode = find_weapon_weights()
    print(f"Loading model: {weights}  (mode={mode})")
    if mode == "coco":
        print("COCO mode -> detecting: knife, scissors, baseball bat.")
        print("To detect guns or other weapons, train a YOLO model and save it as:")
        print(f"  {CUSTOM_WEAPON_MODEL}")
    else:
        custom_classes = list(WeaponDetector(weights, mode).label_for.values())
        print(f"Custom model classes treated as weapons: {custom_classes}")

    monitor = WeaponMonitor(sources, weights, mode)
    monitor.start()
