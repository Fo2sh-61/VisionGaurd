"""
Multi-camera person tracker.

Reuses the dual-camera setup GUI from dual_camera_viewer.py, then opens
both streams side-by-side. Click on any person in either camera to lock
onto them; the app builds a multi-view appearance gallery (ResNet50
features) and re-identifies that person across both cameras even when
viewed from a different angle (front / side / back).

Controls:
    LEFT-CLICK on a person  -> lock as target (resets gallery)
    R                       -> clear target
    Q                       -> quit
"""

import os
# Set FFmpeg low-latency flags before cv2 imports any backend. These tell
# OpenCV's FFmpeg backend to use TCP for RTSP, drop buffered frames, and not
# reorder packets — collectively these cut RTSP end-to-end delay drastically.
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0",
)

import sys
import threading
import time
import cv2
import numpy as np
import torch
import torch.nn.functional as F
from torchvision import models, transforms
from ultralytics import YOLO

from dual_camera_viewer import CameraConfigGUI

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_YOLO = os.path.join(SCRIPT_DIR, "yolov8n.pt")
ALT_YOLO = r"c:\Users\Fo2sh\OneDrive\Desktop\detection and control\yolov8n.pt"

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 28


def find_yolo_weights():
    if os.path.isfile(LOCAL_YOLO):
        return LOCAL_YOLO
    if os.path.isfile(ALT_YOLO):
        return ALT_YOLO
    # Ultralytics will auto-download on first use if neither exists.
    return "yolov8n.pt"


class ReIDExtractor:
    """L2-normalized appearance embeddings from a pretrained ResNet50.

    To make features comparable across cameras of different quality (sharp
    1080p IP cam vs. soft 480p webcam), every crop is normalized first:
      - downscaled to a common low resolution (kills sharpness gap),
      - CLAHE applied on L* (kills exposure/lighting gap),
    so ResNet50 sees similar visual statistics regardless of source camera.
    """

    NORM_SIZE = (64, 128)  # (w, h) — small enough to wash out per-camera detail

    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        weights = models.ResNet50_Weights.DEFAULT
        net = models.resnet50(weights=weights)
        # Drop the final classification layer; output is 2048-d after avgpool.
        self.backbone = torch.nn.Sequential(*list(net.children())[:-1]).eval().to(self.device)
        self.tf = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((256, 128)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                 std=[0.229, 0.224, 0.225]),
        ])
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))

    def _normalize_quality(self, crop_bgr):
        small = cv2.resize(crop_bgr, self.NORM_SIZE, interpolation=cv2.INTER_AREA)
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l = self._clahe.apply(l)
        return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)

    @torch.no_grad()
    def embed(self, crop_bgr):
        if crop_bgr is None or crop_bgr.size == 0:
            return None
        crop_bgr = self._normalize_quality(crop_bgr)
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        x = self.tf(rgb).unsqueeze(0).to(self.device)
        feat = self.backbone(x).flatten(1)
        feat = F.normalize(feat, dim=1)
        return feat.cpu().numpy()[0]


class TargetGallery:
    """Multi-view gallery of embeddings for the locked target.

    Cosine similarity (these are L2-normalized vectors) is just a dot product.
    The gallery grows as the target reappears in slightly new poses, so over
    time it captures front/side/back views.
    """

    LOCK_THRESHOLD = 0.78   # similarity required to declare a match in a frame
    GROW_THRESHOLD = 0.72   # similarity required to consider a view "the same person"
    REDUNDANT_AT = 0.92     # already-similar enough; don't add as a new view
    MAX_VIEWS = 30

    def __init__(self):
        self.embeddings = []

    def reset(self, embedding):
        self.embeddings = [embedding] if embedding is not None else []

    def clear(self):
        self.embeddings = []

    def is_set(self):
        return len(self.embeddings) > 0

    def best_match(self, embedding):
        if not self.embeddings or embedding is None:
            return 0.0
        return max(float(np.dot(e, embedding)) for e in self.embeddings)

    def maybe_add(self, embedding):
        """Add this embedding as a new view if it's clearly the same person
        but visually distinct from what we already have."""
        if not self.embeddings or embedding is None:
            return
        sims = [float(np.dot(e, embedding)) for e in self.embeddings]
        best = max(sims)
        if self.GROW_THRESHOLD <= best < self.REDUNDANT_AT:
            if len(self.embeddings) >= self.MAX_VIEWS:
                # Drop the second oldest; keep the original anchor at index 0.
                self.embeddings.pop(1)
            self.embeddings.append(embedding)


class FrameGrabber:
    """Background reader that always exposes the most recent decoded frame.

    Synchronous cv2.VideoCapture.read() returns the *next buffered* RTSP
    frame, so a slow consumer makes the IP-camera feed lag further every
    iteration. This grabber spins a daemon thread that keeps draining the
    decoder; consumers always read the latest frame, eliminating queueing
    latency.
    """

    def __init__(self, src):
        self.src = src
        self.cap = cv2.VideoCapture(src)
        if isinstance(src, str):
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._lock = threading.Lock()
        self._latest = None
        self._stopped = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._stopped:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.05)
                continue
            with self._lock:
                self._latest = frame

    def read(self):
        with self._lock:
            if self._latest is None:
                return False, None
            return True, self._latest

    def release(self):
        self._stopped = True
        try:
            self._thread.join(timeout=1.0)
        except RuntimeError:
            pass
        self.cap.release()


class CameraStream:
    """Wraps a video capture + its own YOLO+ByteTrack instance.

    Each camera needs an independent tracker state, so we instantiate a
    separate YOLO object per camera (yolov8n is ~6 MB; cheap).
    Embeddings are cached per track_id and refreshed every REFRESH_EVERY
    frames so we don't run ResNet50 on every detection every frame.
    """

    REFRESH_EVERY = 10
    STALE_AFTER = 30

    def __init__(self, src, weights_path, reid, label):
        self.src = src
        self.label = label
        self.grabber = FrameGrabber(src)
        self.model = YOLO(weights_path)
        self.reid = reid
        self.frame_count = 0
        # track_id -> {bbox, embedding, last_embed_frame, last_seen, sim}
        self.tracks = {}

    def _read_frame(self):
        ret, frame = self.grabber.read()
        if not ret:
            placeholder = np.zeros((CAM_H, CAM_W, 3), dtype=np.uint8)
            cv2.putText(placeholder, f"{self.label}: No Signal",
                        (120, CAM_H // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        1, (0, 0, 255), 2)
            return placeholder, False
        return cv2.resize(frame, (CAM_W, CAM_H)), True

    def step(self, gallery):
        frame, live = self._read_frame()
        if not live:
            self.tracks.clear()
            return frame
        self.frame_count += 1

        results = self.model.track(
            frame, classes=[0], conf=0.4, iou=0.5,
            persist=True, tracker="bytetrack.yaml", verbose=False,
        )[0]

        active_ids = set()
        if results.boxes is not None and results.boxes.id is not None:
            ids = results.boxes.id.cpu().numpy().astype(int)
            xyxy = results.boxes.xyxy.cpu().numpy().astype(int)
            for tid, box in zip(ids, xyxy):
                tid = int(tid)
                x1, y1, x2, y2 = box
                x1 = max(0, x1); y1 = max(0, y1)
                x2 = min(CAM_W - 1, x2); y2 = min(CAM_H - 1, y2)
                if x2 - x1 < 20 or y2 - y1 < 40:
                    continue
                active_ids.add(tid)
                track = self.tracks.get(tid)
                need_embed = (track is None or
                              self.frame_count - track['last_embed_frame'] >= self.REFRESH_EVERY)
                if need_embed:
                    crop = frame[y1:y2, x1:x2]
                    emb = self.reid.embed(crop)
                    track = track or {}
                    track['embedding'] = emb
                    track['last_embed_frame'] = self.frame_count
                track['bbox'] = (x1, y1, x2, y2)
                track['last_seen'] = self.frame_count
                track['sim'] = (gallery.best_match(track['embedding'])
                                if gallery.is_set() else 0.0)
                self.tracks[tid] = track

        # Drop tracks we haven't seen in a while.
        stale = [tid for tid, t in self.tracks.items()
                 if self.frame_count - t['last_seen'] > self.STALE_AFTER]
        for tid in stale:
            del self.tracks[tid]

        return frame

    def best_target_track(self, gallery):
        """Return (tid, track) of this camera's most-likely target, or None."""
        if not gallery.is_set() or not self.tracks:
            return None
        best_tid, best_track = max(self.tracks.items(),
                                   key=lambda kv: kv[1].get('sim', 0.0))
        if best_track.get('sim', 0.0) >= gallery.LOCK_THRESHOLD:
            return best_tid, best_track
        return None

    def find_track_at(self, x, y):
        """Find the track whose bbox contains (x, y); pick the closest centroid
        if several overlap. Returns (tid, track) or None."""
        candidates = []
        for tid, t in self.tracks.items():
            x1, y1, x2, y2 = t['bbox']
            if x1 <= x <= x2 and y1 <= y <= y2:
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0
                candidates.append((tid, t, (x - cx) ** 2 + (y - cy) ** 2))
        if not candidates:
            return None
        candidates.sort(key=lambda c: c[2])
        return candidates[0][0], candidates[0][1]

    def release(self):
        self.grabber.release()


class MultiCamTracker:
    WIN = "Multi-Cam Person Tracker  [click person to lock | R reset | Q quit]"

    def __init__(self, sources, weights_path):
        self.reid = ReIDExtractor()
        self.gallery = TargetGallery()
        self.streams = [
            CameraStream(sources[0], weights_path, self.reid, "Camera 1"),
            CameraStream(sources[1], weights_path, self.reid, "Camera 2"),
        ]
        self.click_request = None  # (cam_idx, x_local, y)

    def _on_mouse(self, event, x, y, flags, _):
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        cam_idx = 0 if x < CAM_W else 1
        local_x = x if cam_idx == 0 else x - CAM_W
        if y >= CAM_H:
            return  # clicked the status bar
        self.click_request = (cam_idx, local_x, y)

    def _handle_click(self):
        if self.click_request is None:
            return
        cam_idx, cx, cy = self.click_request
        self.click_request = None

        hit = self.streams[cam_idx].find_track_at(cx, cy)
        if hit is None:
            print(f"[click] No person at ({cx},{cy}) in camera {cam_idx + 1}.")
            return
        tid, track = hit
        emb = track.get('embedding')
        if emb is None:
            print("[click] Selected person has no embedding yet — try again in a moment.")
            return
        self.gallery.reset(emb)
        print(f"[click] Locked target = camera {cam_idx + 1} track #{tid}.")

    def _draw(self, frame, stream, target_tid):
        # Camera label strip.
        cv2.rectangle(frame, (0, 0), (CAM_W, 22), (0, 0, 0), -1)
        cv2.putText(frame, stream.label, (8, 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

        for tid, t in stream.tracks.items():
            x1, y1, x2, y2 = t['bbox']
            sim = t.get('sim', 0.0)
            is_target = (tid == target_tid)
            if is_target:
                color = (0, 255, 0)
                label = f"TARGET  {sim:.0%}"
                thick = 3
            elif self.gallery.is_set():
                color = (0, 0, 220)
                label = f"#{tid}  {sim:.0%}"
                thick = 2
            else:
                color = (200, 200, 200)
                label = f"person #{tid}"
                thick = 2
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, thick)
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            ty = max(y1 - 6, th + 4)
            cv2.rectangle(frame, (x1, ty - th - 4), (x1 + tw + 6, ty + 2), color, -1)
            cv2.putText(frame, label, (x1 + 3, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    def start(self):
        cv2.namedWindow(self.WIN, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(self.WIN, self._on_mouse)
        print("Streams open. Click a person in either camera to start tracking.")
        print("Keys:  Q = quit   R = reset target")

        while True:
            frames = [s.step(self.gallery) for s in self.streams]

            # Resolve click after detection so the new tracks are available.
            self._handle_click()

            # Pick the best target per camera AFTER click handling so a fresh
            # selection lights up immediately.
            cam_targets = []
            for s in self.streams:
                hit = s.best_target_track(self.gallery)
                if hit is not None:
                    self.gallery.maybe_add(hit[1]['embedding'])
                    cam_targets.append(hit[0])
                else:
                    cam_targets.append(None)

            for frame, stream, tid in zip(frames, self.streams, cam_targets):
                self._draw(frame, stream, tid)

            combined = np.hstack(frames)
            # Status bar.
            status_bg = np.zeros((STATUS_BAR_H, CAM_W * 2, 3), dtype=np.uint8)
            status_bg[:] = (40, 40, 40)
            if self.gallery.is_set():
                seen = ["yes" if t is not None else "no" for t in cam_targets]
                msg = (f"TRACKING  |  gallery views: {len(self.gallery.embeddings)}"
                       f"  |  cam1: {seen[0]}   cam2: {seen[1]}"
                       f"  |  R=reset  Q=quit")
                color = (0, 255, 0)
            else:
                msg = "Click a person in either camera to lock target.   R=reset  Q=quit"
                color = (255, 255, 255)
            cv2.putText(status_bg, msg, (10, 19),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1)
            output = np.vstack([combined, status_bg])
            cv2.imshow(self.WIN, output)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            if key == ord('r'):
                self.gallery.clear()
                print("[reset] Target cleared.")

        for s in self.streams:
            s.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    gui = CameraConfigGUI()
    gui.root.title("Multi-Cam Person Tracker - Camera Setup")
    sources = gui.run()
    if not sources:
        print("Cancelled.")
        sys.exit(0)

    print(f"Camera 1: {sources[0]}")
    print(f"Camera 2: {sources[1]}")

    weights = find_yolo_weights()
    print(f"Loading YOLO weights: {weights}")

    tracker = MultiCamTracker(sources, weights)
    tracker.start()
