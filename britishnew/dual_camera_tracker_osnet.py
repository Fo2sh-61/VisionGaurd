"""
Multi-camera person tracker — OSNet variant.

Same as dual_camera_tracker.py but with the ReID backbone swapped from
ImageNet ResNet50 to OSNet (Omni-Scale Network), a model purpose-built
for cross-camera person re-identification.

Why OSNet:
    ResNet50/ImageNet was trained for object classification ("dog vs cat")
    and produces generic features. OSNet was trained on person-ReID
    datasets (Market1501) with explicit cross-camera supervision, so its
    features cluster the same individual across viewpoint/lighting changes
    far more tightly. Same-person cross-camera similarity typically lands
    at 0.75-0.90 for OSNet vs 0.55-0.70 for ImageNet ResNet50.

Optional best-quality weights (one-time download, then no internet needed):
    1. Download osnet_x1_0_market1501.pth from torchreid's model zoo:
       https://kaiyangzhou.github.io/deep-person-reid/MODEL_ZOO
    2. Place it in this directory next to the script.
    Without this file, OSNet falls back to torchreid's ImageNet-pretrained
    weights on first run (still better than ResNet50, but not as good as
    Market1501-trained).

Controls:
    LEFT-CLICK on a person  -> lock as target (resets gallery)
    R                       -> clear target
    Q                       -> quit
"""

import os
# Set FFmpeg low-latency flags before cv2 imports any backend.
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0",
)

import json
import sys
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import ttk
import cv2
import numpy as np
import torch
import torch.nn.functional as F
from ultralytics import YOLO

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
LOCAL_YOLO_S = os.path.join(MODELS_DIR, "yolov8s.pt")
# Person-detector inference size. Kept at 480 so this tracker SHARES the
# weapon detector's yolov8s-480.engine instead of building its own — 480 is
# plenty for whole-body person detection. The engine filename is imgsz-
# tagged so the two apps reuse one cached engine instead of repeatedly
# renaming an untagged yolov8s.engine away from each other (which was
# forcing a multi-minute re-export on every launch).
TRACKER_INFER_IMGSZ = 480
LOCAL_YOLO_S_ENGINE = os.path.join(
    MODELS_DIR, f"yolov8s-{TRACKER_INFER_IMGSZ}.engine")
LAST_CONFIG_PATH = os.path.join(SCRIPT_DIR, "last_camera_config.json")

CAM_W, CAM_H = 640, 480
STATUS_BAR_H = 28


def _load_last_config():
    try:
        with open(LAST_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        cams = data.get("cameras", [])
        return [cams[0] if len(cams) > 0 else {}, cams[1] if len(cams) > 1 else {}]
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return [{}, {}]


def _save_last_config(cams_cfg):
    try:
        with open(LAST_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"cameras": cams_cfg}, f, indent=2)
    except OSError as e:
        print(f"[warn] Could not save last camera config: {e}")


class CameraConfigGUI:
    """Tk dialog that prompts for two camera sources (webcam index, IP/RTSP
    camera, or DVR channel) and remembers the last selection in a JSON file
    next to the script."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Dual Camera Setup")
        self.root.resizable(False, False)
        self.sources = [None, None]
        self.confirmed = False

        last = _load_last_config()
        for i in range(2):
            self._build_camera_panel(i, last[i])

        start_btn = tk.Button(
            self.root, text="Start Streams", font=("Arial", 14, "bold"),
            bg="#4CAF50", fg="white", command=self._on_start, padx=20, pady=8
        )
        start_btn.grid(row=2, column=0, columnspan=2, pady=15)

    def _build_camera_panel(self, idx, defaults=None):
        d = defaults or {}
        frame = tk.LabelFrame(self.root, text=f"Camera {idx + 1}",
                              padx=10, pady=10, font=("Arial", 12, "bold"))
        frame.grid(row=0, column=idx, padx=10, pady=10, sticky="n")

        enabled_var = tk.BooleanVar(value=bool(d.get("enabled", True)))
        enable_cb = tk.Checkbutton(frame, text="Enable this camera",
                                   variable=enabled_var,
                                   font=("Arial", 10, "bold"), fg="#2c3e50")
        enable_cb.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        tk.Label(frame, text="Source type:").grid(row=1, column=0, sticky="w")
        initial_type = d.get("type", "webcam")
        if initial_type not in ("webcam", "ip_camera", "dvr_channel"):
            initial_type = "webcam"
        source_var = tk.StringVar(value=initial_type)
        combo = ttk.Combobox(frame, textvariable=source_var, state="readonly",
                             width=25,
                             values=["webcam", "ip_camera", "dvr_channel"])
        combo.grid(row=1, column=1, pady=5)

        webcam_frame = tk.Frame(frame)
        tk.Label(webcam_frame, text="Device index:").grid(row=0, column=0, sticky="w")
        webcam_idx = tk.Entry(webcam_frame, width=10)
        webcam_idx.insert(0, str(d.get("webcam_idx", "0")))
        webcam_idx.grid(row=0, column=1, pady=3)

        ip_frame = tk.Frame(frame)
        tk.Label(ip_frame, text="IP Address:").grid(row=0, column=0, sticky="w")
        ip_entry = tk.Entry(ip_frame, width=22)
        ip_entry.insert(0, d.get("ip", ""))
        ip_entry.grid(row=0, column=1, pady=3)
        tk.Label(ip_frame, text="Username:").grid(row=1, column=0, sticky="w")
        user_entry = tk.Entry(ip_frame, width=22)
        user_entry.insert(0, d.get("user", ""))
        user_entry.grid(row=1, column=1, pady=3)
        tk.Label(ip_frame, text="Password:"REDACTED"w")
        pass_entry = tk.Entry(ip_frame, width=22, show="*")
        pass_entry.insert(0, d.get("pass", ""))
        pass_entry.grid(row=2, column=1, pady=3)

        dvr_frame = tk.Frame(frame)
        tk.Label(dvr_frame, text="DVR IP:").grid(row=0, column=0, sticky="w")
        dvr_ip = tk.Entry(dvr_frame, width=22)
        dvr_ip.insert(0, d.get("dvr_ip", ""))
        dvr_ip.grid(row=0, column=1, pady=3)
        tk.Label(dvr_frame, text="Username:").grid(row=1, column=0, sticky="w")
        dvr_user = tk.Entry(dvr_frame, width=22)
        dvr_user.insert(0, d.get("dvr_user", "admin"))
        dvr_user.grid(row=1, column=1, pady=3)
        tk.Label(dvr_frame, text="Password:"REDACTED"w")
        dvr_pass = tk.Entry(dvr_frame, width=22, show="*")
        dvr_pass.insert(0, d.get("dvr_pass", ""))
        dvr_pass.grid(row=2, column=1, pady=3)
        tk.Label(dvr_frame, text="Channel (1-16):").grid(row=3, column=0, sticky="w")
        dvr_ch = tk.Entry(dvr_frame, width=10)
        dvr_ch.insert(0, str(d.get("dvr_ch", "1")))
        dvr_ch.grid(row=3, column=1, pady=3)

        frames_map = {"webcam": webcam_frame, "ip_camera": ip_frame, "dvr_channel": dvr_frame}
        frames_map[initial_type].grid(row=2, column=0, columnspan=2, sticky="w")

        def on_type_change(*_):
            for f in frames_map.values():
                f.grid_forget()
            frames_map[source_var.get()].grid(row=2, column=0, columnspan=2, sticky="w")

        source_var.trace_add("write", on_type_change)

        setattr(self, f"_enabled_{idx}", enabled_var)
        setattr(self, f"_src_combo_{idx}", combo)
        setattr(self, f"_src_{idx}", source_var)
        setattr(self, f"_webcam_idx_{idx}", webcam_idx)
        setattr(self, f"_ip_{idx}", ip_entry)
        setattr(self, f"_user_{idx}", user_entry)
        setattr(self, f"_pass_{idx}", pass_entry)
        setattr(self, f"_dvr_ip_{idx}", dvr_ip)
        setattr(self, f"_dvr_user_{idx}", dvr_user)
        setattr(self, f"_dvr_pass_{idx}", dvr_pass)
        setattr(self, f"_dvr_ch_{idx}", dvr_ch)

        enabled_var.trace_add("write", lambda *_: self._apply_panel_state(idx))
        self._apply_panel_state(idx)

    def _apply_panel_state(self, idx):
        enabled = getattr(self, f"_enabled_{idx}").get()
        widgets = [getattr(self, f"_src_combo_{idx}"),
                   getattr(self, f"_webcam_idx_{idx}"),
                   getattr(self, f"_ip_{idx}"),
                   getattr(self, f"_user_{idx}"),
                   getattr(self, f"_pass_{idx}"),
                   getattr(self, f"_dvr_ip_{idx}"),
                   getattr(self, f"_dvr_user_{idx}"),
                   getattr(self, f"_dvr_pass_{idx}"),
                   getattr(self, f"_dvr_ch_{idx}")]
        for w in widgets:
            try:
                if isinstance(w, ttk.Combobox):
                    w.configure(state="readonly" if enabled else "disabled")
                else:
                    w.configure(state="normal" if enabled else "disabled")
            except tk.TclError:
                pass

    def _on_start(self):
        cams_cfg = []
        for i in range(2):
            enabled = getattr(self, f"_enabled_{i}").get()
            src_type = getattr(self, f"_src_{i}").get()
            cfg = {
                "enabled": enabled,
                "type": src_type,
                "webcam_idx": getattr(self, f"_webcam_idx_{i}").get().strip(),
                "ip": getattr(self, f"_ip_{i}").get().strip(),
                "user": getattr(self, f"_user_{i}").get().strip(),
                "pass": getattr(self, f"_pass_{i}").get(),
                "dvr_ip": getattr(self, f"_dvr_ip_{i}").get().strip(),
                "dvr_user": getattr(self, f"_dvr_user_{i}").get().strip(),
                "dvr_pass": getattr(self, f"_dvr_pass_{i}").get(),
                "dvr_ch": getattr(self, f"_dvr_ch_{i}").get().strip(),
            }
            cams_cfg.append(cfg)
            if not enabled:
                self.sources[i] = None
                continue
            if src_type == "webcam":
                self.sources[i] = int(cfg["webcam_idx"])
            elif src_type == "ip_camera":
                self.sources[i] = f"rtsp://{cfg['user']}:{cfg['pass']}@{cfg['ip']}:554/stream1"
            elif src_type == "dvr_channel":
                self.sources[i] = (f"rtsp://{cfg['dvr_user']}:{cfg['dvr_pass']}"
                                   f"@{cfg['dvr_ip']}:554/Streaming/Channels/{cfg['dvr_ch']}01")
        if all(s is None for s in self.sources):
            from tkinter import messagebox
            messagebox.showerror("No camera enabled",
                                 "Enable at least one camera before starting.")
            return
        _save_last_config(cams_cfg)
        self.confirmed = True
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        return self.sources if self.confirmed else None


def _ensure_engine(pt_path, engine_path, imgsz=TRACKER_INFER_IMGSZ):
    """Return path to an FP16 TensorRT engine for the given .pt model.

    First call exports the engine (one-time, a few minutes); subsequent
    calls return the cached imgsz-tagged `.engine`. Downloads the weights
    via ultralytics if the .pt is missing.

    The engine is stored under an imgsz-tagged name (e.g.
    ``yolov8s-640.engine``) so it survives other apps exporting the same
    ``yolov8s.pt`` at a different size — that collision was forcing a full
    re-export (and a regenerated ``yolov8s.onnx``) on every launch.
    """
    pt_path = Path(pt_path)
    engine_path = Path(engine_path)

    if engine_path.exists():
        print(f"[tracker] Using cached TensorRT engine: {engine_path}")
        return str(engine_path)

    if not pt_path.exists():
        print(f"[tracker] Downloading {pt_path.name}...")
        YOLO(pt_path.name)
        downloaded = Path(pt_path.name).resolve()
        if downloaded.exists() and downloaded != pt_path.resolve():
            downloaded.replace(pt_path)

    print(f"[tracker] Exporting {pt_path.name} -> TensorRT FP16 "
          f"(imgsz {imgsz}, one-time, ~minutes)...")
    exporter = YOLO(str(pt_path))
    exporter.export(format="engine", half=True, imgsz=imgsz, device=0)
    del exporter
    torch.cuda.empty_cache()

    # Ultralytics names the output <pt-stem>.engine regardless of imgsz;
    # move it to the imgsz-tagged path so the cache check above hits next
    # run and other apps' exports can't clobber it.
    default_engine = pt_path.with_suffix(".engine")
    if default_engine.exists() and default_engine != engine_path:
        os.replace(default_engine, engine_path)

    if not engine_path.exists():
        raise RuntimeError(f"TensorRT export failed: {engine_path} not produced")
    print(f"[tracker] Engine cached at {engine_path}")
    return str(engine_path)


def find_yolo_weights():
    return _ensure_engine(LOCAL_YOLO_S, LOCAL_YOLO_S_ENGINE)


class ReIDExtractor:
    """OSNet-based person ReID embeddings.

    OSNet (omni-scale aggregation) was designed for person re-identification:
    its multi-scale feature aggregation handles the variations in human
    appearance across cameras (different distance, angle, lighting) far
    better than a generic ImageNet backbone.

    Test-time augmentation: averages embeddings of the crop and its
    horizontal mirror — standard ReID trick, ~1-2% rank-1 boost.
    """

    def __init__(self):
        # torchreid 0.2.5 nests everything under torchreid.reid.*, but older
        # 1.x layouts put utils/models at the top level. Try both.
        try:
            from torchreid.reid.utils import FeatureExtractor
        except ImportError:
            try:
                from torchreid.utils import FeatureExtractor
            except ImportError as e:
                raise ImportError(
                    "torchreid is required for the OSNet variant.\n"
                    "Install with:\n"
                    "    pip install torchreid gdown tensorboard\n"
                    f"Underlying error: {e}"
                ) from e

        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        # Prefer Market1501-trained weights if dropped into the script dir.
        market_weights = os.path.join(MODELS_DIR, "osnet_x1_0_market1501.pth")
        model_path = market_weights if os.path.isfile(market_weights) else ""

        self.extractor = FeatureExtractor(
            model_name="osnet_x1_0",
            model_path=model_path,
            device=self.device,
            verbose=False,
        )

        if model_path:
            print(f"[reid] OSNet x1_0 + Market1501 weights ({model_path})")
        else:
            print("[reid] OSNet x1_0 + ImageNet weights "
                  "(drop osnet_x1_0_market1501.pth in script dir for best quality)")

    @torch.no_grad()
    def embed(self, crop_bgr):
        if crop_bgr is None or crop_bgr.size == 0:
            return None
        # FeatureExtractor handles resize + normalize internally. It expects
        # RGB numpy arrays (HWC, uint8); we feed it the original crop and a
        # horizontal mirror in one batch for TTA.
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        flipped = np.ascontiguousarray(rgb[:, ::-1])
        feats = self.extractor([rgb, flipped])  # (2, 512) tensor on self.device
        feats = F.normalize(feats, dim=1).mean(dim=0, keepdim=True)
        feats = F.normalize(feats, dim=1)
        return feats.cpu().numpy()[0]


class TargetGallery:
    """Multi-view gallery anchored to the user's click.

    The click embedding is stored at index 0 and never evicted — it is
    the ground-truth identity. Other views may be added later to bridge
    cross-camera/pose variation, but they only join the gallery if they
    *verify against the anchor*, and they carry less weight than the
    anchor when scoring.

    This design has two effects:
      1. Wrong locks can't pollute the gallery. If the system briefly
         locks onto the wrong person, that person's embeddings score
         poorly against the anchor and are never added.
      2. Even with a wrong lock held, scoring is anchor-weighted, so
         when the real target reappears (high anchor similarity), they
         outscore the wrong-locked person and reclaim the lock.
    """

    LOCK_THRESHOLD = 0.60     # similarity required to declare a match in a frame
    GROW_THRESHOLD = 0.60     # min similarity TO ANCHOR to admit a view to the gallery
    REDUNDANT_AT = 0.92       # already-similar enough; don't add as a new view
    MAX_VIEWS = 30
    ANCHOR_WEIGHT = 0.75      # how much the click embedding dominates scoring

    def __init__(self):
        self.embeddings = []  # embeddings[0] is the anchor

    def reset(self, embedding):
        self.embeddings = [embedding] if embedding is not None else []

    def clear(self):
        self.embeddings = []

    def is_set(self):
        return len(self.embeddings) > 0

    def best_match(self, embedding):
        """Anchor-weighted similarity. The anchor carries ANCHOR_WEIGHT;
        the best-matching other view splits the remainder. A wrong-locked
        track with high self-similarity to its own polluted views still
        loses to a real target with high anchor similarity."""
        if not self.embeddings or embedding is None:
            return 0.0
        anchor_sim = float(np.dot(self.embeddings[0], embedding))
        if len(self.embeddings) == 1:
            return anchor_sim
        other_sim = max(float(np.dot(e, embedding))
                        for e in self.embeddings[1:])
        w = self.ANCHOR_WEIGHT
        return w * anchor_sim + (1.0 - w) * other_sim

    def anchor_match(self, embedding):
        """Raw similarity against the anchor (the user's click)."""
        if not self.embeddings or embedding is None:
            return 0.0
        return float(np.dot(self.embeddings[0], embedding))

    def maybe_add(self, embedding):
        """Admit a new view only if it looks like the anchor (the user's
        original click). This is the gate against gallery pollution from
        a temporarily wrong-locked target."""
        if not self.embeddings or embedding is None:
            return
        anchor_sim = float(np.dot(self.embeddings[0], embedding))
        if anchor_sim < self.GROW_THRESHOLD:
            return
        # Skip near-duplicates of any existing view to keep diversity.
        existing = max(float(np.dot(e, embedding)) for e in self.embeddings)
        if existing >= self.REDUNDANT_AT:
            return
        if len(self.embeddings) >= self.MAX_VIEWS:
            # Always keep the anchor at index 0; evict the oldest non-anchor.
            self.embeddings.pop(1)
        self.embeddings.append(embedding)


_VIDEO_FILE_EXTS = (".mp4", ".avi", ".mkv", ".mov", ".webm",
                    ".flv", ".wmv", ".m4v", ".mpg", ".mpeg")


def _looks_like_video_file(src):
    """A string source ending in a known video extension is treated as a
    file. RTSP/HTTP URLs and webcam ints are handled in real-time mode."""
    return isinstance(src, str) and src.lower().endswith(_VIDEO_FILE_EXTS)


class FrameGrabber:
    """Frame source for cameras OR video files.

    Live sources (webcam, RTSP, HTTP): a daemon reader thread continuously
    drains the capture and exposes only the latest frame, so the consumer
    never sees stale data — essential for low-latency CCTV.

    Video files: sequential synchronous read in the consumer thread. We
    process every frame so detections aren't dropped between iterations,
    and EOF surfaces as read() == (False, None) which the callers already
    handle as "No Signal". Playback paces with inference speed (no clock
    sync needed for a fight/item search demo)."""

    def __init__(self, src, target_resolution=None):
        self.src = src
        self.cap = cv2.VideoCapture(src)
        self._is_file = _looks_like_video_file(src)
        if isinstance(src, str) and not self._is_file:
            # Live network source — keep the buffer tiny.
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # Webcam resolution bump: default USB-cam capture is 640x480 even
        # when the camera supports 1080p. Setting size BEFORE the reader
        # thread starts avoids racing with cap.read(). The driver may snap
        # to the closest supported resolution; check via cap.get(...) after.
        if target_resolution is not None and not self._is_file:
            tw, th = target_resolution
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(tw))
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(th))
        self._lock = threading.Lock()
        self._latest = None
        self._stopped = False
        self._thread = None
        if not self._is_file:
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
        if self._is_file:
            return self.cap.read()
        with self._lock:
            if self._latest is None:
                return False, None
            return True, self._latest

    def release(self):
        self._stopped = True
        if self._thread is not None:
            try:
                self._thread.join(timeout=1.0)
            except RuntimeError:
                pass
        self.cap.release()


class CameraStream:
    REFRESH_EVERY = 10
    STALE_AFTER = 30
    # Lock hysteresis & vote-based acquisition:
    #   - ACQUIRE_FRAMES: a track must be top-1 above LOCK_THRESHOLD for this
    #     many consecutive frames before becoming the lock. Prevents a passer-
    #     by from hijacking the lock the moment the real target leaves frame.
    #   - KEEP_THRESHOLD: held track keeps the lock down to this similarity,
    #     below which the lock is dropped outright.
    #   - SWITCH_MARGIN_HEALTHY/DEGRADED: how much better an alternative must
    #     score to steal the lock. Healthy held lock = strict margin (0.10);
    #     degraded held lock (below LOCK_THRESHOLD) = lenient margin (0.04)
    #     so the system can recover from a wrong lock when the real target
    #     reappears.
    KEEP_THRESHOLD = 0.45
    SWITCH_MARGIN_HEALTHY = 0.10
    SWITCH_MARGIN_DEGRADED = 0.04
    ACQUIRE_FRAMES = 3

    def __init__(self, src, weights_path, reid, label):
        self.src = src
        self.label = label
        self.grabber = FrameGrabber(src)
        self.model = YOLO(weights_path, task="detect")
        self.reid = reid
        self.frame_count = 0
        self.tracks = {}
        self.locked_tid = None       # currently held target id
        self.candidate_tid = None    # tid voting to become the lock
        self.candidate_streak = 0    # consecutive top-1 frames for candidate_tid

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
            frame, classes=[0], conf=0.35, iou=0.5, imgsz=TRACKER_INFER_IMGSZ,
            persist=True, tracker="botsort.yaml", verbose=False,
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

        stale = [tid for tid, t in self.tracks.items()
                 if self.frame_count - t['last_seen'] > self.STALE_AFTER]
        for tid in stale:
            del self.tracks[tid]

        return frame

    def best_target_track(self, gallery):
        if not gallery.is_set() or not self.tracks:
            self.locked_tid = None
            self.candidate_tid = None
            self.candidate_streak = 0
            return None

        best_tid, best_track = max(self.tracks.items(),
                                   key=lambda kv: kv[1].get('sim', 0.0))
        best_sim = best_track.get('sim', 0.0)

        # Update vote: a track must be top-1 above LOCK_THRESHOLD for
        # ACQUIRE_FRAMES in a row before it can claim or steal the lock.
        if best_sim >= gallery.LOCK_THRESHOLD:
            if self.candidate_tid == best_tid:
                self.candidate_streak += 1
            else:
                self.candidate_tid = best_tid
                self.candidate_streak = 1
        else:
            self.candidate_tid = None
            self.candidate_streak = 0

        # Held lock path.
        if self.locked_tid is not None and self.locked_tid in self.tracks:
            held = self.tracks[self.locked_tid]
            held_sim = held.get('sim', 0.0)

            if held_sim < self.KEEP_THRESHOLD:
                # Held track has decayed too far — drop the lock and let the
                # vote path acquire fresh.
                self.locked_tid = None
            else:
                # Decide how hard it is to steal this lock based on its health.
                margin = (self.SWITCH_MARGIN_HEALTHY
                          if held_sim >= gallery.LOCK_THRESHOLD
                          else self.SWITCH_MARGIN_DEGRADED)
                if (best_tid != self.locked_tid and
                        self.candidate_streak >= self.ACQUIRE_FRAMES and
                        (best_sim - held_sim) >= margin):
                    self.locked_tid = best_tid
                    self.candidate_tid = None
                    self.candidate_streak = 0
                    return best_tid, best_track
                return self.locked_tid, held

        # No held lock: acquire only after the candidate has built up
        # ACQUIRE_FRAMES consecutive top-1 frames.
        if (self.candidate_tid is not None and
                self.candidate_streak >= self.ACQUIRE_FRAMES and
                self.candidate_tid in self.tracks):
            self.locked_tid = self.candidate_tid
            cand_track = self.tracks[self.locked_tid]
            self.candidate_tid = None
            self.candidate_streak = 0
            return self.locked_tid, cand_track

        return None

    def find_track_at(self, x, y):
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
    WIN = "Multi-Cam Person Tracker (OSNet)  [click person to lock | R reset | Q quit]"

    def __init__(self, sources, weights_path):
        self.reid = ReIDExtractor()
        self.gallery = TargetGallery()
        self.streams = []
        for i, src in enumerate(sources):
            if src is None:
                continue
            self.streams.append(
                CameraStream(src, weights_path, self.reid, f"Camera {i + 1}")
            )
        if not self.streams:
            raise ValueError("No camera sources provided.")
        self.click_request = None

    def _on_mouse(self, event, x, y, flags, _):
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        if y >= CAM_H:
            return
        cam_idx = min(x // CAM_W, len(self.streams) - 1)
        local_x = x - cam_idx * CAM_W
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
        for s in self.streams:
            s.locked_tid = None
            s.candidate_tid = None
            s.candidate_streak = 0
        print(f"[click] Locked target = camera {cam_idx + 1} track #{tid}.")

    def _draw(self, frame, stream, target_tid):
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
        n = len(self.streams)
        where = "either camera" if n > 1 else "the camera"
        print(f"Stream(s) open ({n}). Click a person in {where} to start tracking.")
        print("Keys:  Q = quit   R = reset target")

        frame_times = deque(maxlen=30)
        last_t = time.perf_counter()

        while True:
            frames = [s.step(self.gallery) for s in self.streams]
            now = time.perf_counter()
            frame_times.append(now - last_t)
            last_t = now
            fps = len(frame_times) / sum(frame_times) if frame_times else 0.0

            self._handle_click()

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

            combined = frames[0] if len(frames) == 1 else np.hstack(frames)
            status_w = combined.shape[1]
            status_bg = np.zeros((STATUS_BAR_H, status_w, 3), dtype=np.uint8)
            status_bg[:] = (40, 40, 40)
            if self.gallery.is_set():
                pieces = [f"{s.label.lower().replace(' ', '')}: "
                          f"{'yes' if t is not None else 'no'}"
                          for s, t in zip(self.streams, cam_targets)]
                msg = (f"OSNet | TRACKING  |  {fps:5.1f} FPS"
                       f"  |  gallery views: {len(self.gallery.embeddings)}"
                       f"  |  {'   '.join(pieces)}"
                       f"  |  R=reset  Q=quit")
                color = (0, 255, 0)
            else:
                msg = (f"OSNet | {fps:5.1f} FPS  |  "
                       f"Click a person in {where} to lock target.   R=reset  Q=quit")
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
                for s in self.streams:
                    s.locked_tid = None
                    s.candidate_tid = None
                    s.candidate_streak = 0
                print("[reset] Target cleared.")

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
        gui.root.title("Multi-Cam Person Tracker (OSNet) - Camera Setup")
        sources = gui.run()
        if not sources:
            print("Cancelled.")
            sys.exit(0)

    for i, s in enumerate(sources):
        if s is None:
            print(f"Camera {i + 1}: (disabled)")
        else:
            print(f"Camera {i + 1}: {s}")

    weights = find_yolo_weights()
    print(f"Loading YOLO TensorRT engine: {weights}")
    print("Loading OSNet ReID backbone...")

    tracker = MultiCamTracker(sources, weights)
    tracker.start()
