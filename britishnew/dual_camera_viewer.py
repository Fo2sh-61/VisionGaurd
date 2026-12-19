import os

# Low-latency RTSP: TCP transport, no buffering, drop late packets.
# Must be set before any cv2.VideoCapture call.
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|max_delay;0|reorder_queue_size;0"
)

import cv2
import tkinter as tk
from tkinter import ttk
import numpy as np
import json
import urllib.request
import threading
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "output")
PEOPLE_DIR = os.path.join(OUTPUT_DIR, "people")
LAST_CONFIG_PATH = os.path.join(SCRIPT_DIR, "last_camera_config.json")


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


def build_sources_from_cfg(cams_cfg):
    """Convert a list of camera-config dicts into the [src0, src1] form that
    feature scripts consume (None / webcam-int / RTSP-URL)."""
    sources = []
    for cfg in cams_cfg or []:
        if not cfg.get("enabled", True):
            sources.append(None)
            continue
        t = cfg.get("type", "webcam")
        if t == "webcam":
            try:
                sources.append(int(cfg.get("webcam_idx", "0")))
            except (TypeError, ValueError):
                sources.append(0)
        elif t == "ip_camera":
            sources.append(
                f"rtsp://{cfg.get('user','')}:{cfg.get('pass','')}"
                f"@{cfg.get('ip','')}:554/stream1"
            )
        elif t == "dvr_channel":
            sources.append(
                f"rtsp://{cfg.get('dvr_user','')}:{cfg.get('dvr_pass','')}"
                f"@{cfg.get('dvr_ip','')}:554/Streaming/Channels/"
                f"{cfg.get('dvr_ch','1')}01"
            )
        else:
            sources.append(None)
    while len(sources) < 2:
        sources.append(None)
    return sources


def load_sources_from_last_config():
    """Read last_camera_config.json and return sources, or None if no config /
    no enabled cameras. Used by the unified launcher (app.py) to skip the
    per-feature camera-config dialog."""
    try:
        with open(LAST_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None
    sources = build_sources_from_cfg(data.get("cameras", []))
    if all(s is None for s in sources):
        return None
    return sources

YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
SFACE_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"
YUNET_PATH = os.path.join(MODELS_DIR, "face_detection_yunet_2023mar.onnx")
SFACE_PATH = os.path.join(MODELS_DIR, "face_recognition_sface_2021dec.onnx")


def download_models():
    os.makedirs(MODELS_DIR, exist_ok=True)
    for name, url, path in [("YuNet (face detector)", YUNET_URL, YUNET_PATH),
                             ("SFace (face recognizer)", SFACE_URL, SFACE_PATH)]:
        if not os.path.isfile(path):
            print(f"Downloading {name}...")
            urllib.request.urlretrieve(url, path)
            print(f"  Saved to {path}")


class CameraConfigPanel:
    """Camera configuration widgets that can be embedded in any Tk container.

    Builds two side-by-side camera panels (Source Type + Device/IP/Credentials)
    inside `self.frame`. The caller owns the surrounding window and is
    responsible for adding action buttons (Start/Run/Save). Use
    ``get_cams_cfg()`` to read current values, ``get_sources()`` to convert
    to the [src0, src1] form, ``validate()`` to check at least one camera is
    enabled, and ``save()`` to persist to last_camera_config.json.
    """

    def __init__(self, parent, defaults=None):
        self.parent = parent
        self.frame = tk.Frame(parent)
        last = defaults if defaults is not None else _load_last_config()
        for i in range(2):
            self._build_camera_panel(i, last[i] if i < len(last) else {})

    def _build_camera_panel(self, idx, defaults=None):
        d = defaults or {}
        frame = tk.LabelFrame(self.frame, text=f"Camera {idx + 1}",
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

        frames_map = {"webcam": webcam_frame, "ip_camera": ip_frame,
                      "dvr_channel": dvr_frame}
        frames_map[initial_type].grid(row=2, column=0, columnspan=2, sticky="w")

        def on_type_change(*_):
            for f in frames_map.values():
                f.grid_forget()
            frames_map[source_var.get()].grid(row=2, column=0, columnspan=2,
                                              sticky="w")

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

    def get_cams_cfg(self):
        """Return the current widget values as a list of two dicts."""
        cams_cfg = []
        for i in range(2):
            cams_cfg.append({
                "enabled": getattr(self, f"_enabled_{i}").get(),
                "type": getattr(self, f"_src_{i}").get(),
                "webcam_idx": getattr(self, f"_webcam_idx_{i}").get().strip(),
                "ip": getattr(self, f"_ip_{i}").get().strip(),
                "user": getattr(self, f"_user_{i}").get().strip(),
                "pass": getattr(self, f"_pass_{i}").get(),
                "dvr_ip": getattr(self, f"_dvr_ip_{i}").get().strip(),
                "dvr_user": getattr(self, f"_dvr_user_{i}").get().strip(),
                "dvr_pass": getattr(self, f"_dvr_pass_{i}").get(),
                "dvr_ch": getattr(self, f"_dvr_ch_{i}").get().strip(),
            })
        return cams_cfg

    def get_sources(self):
        return build_sources_from_cfg(self.get_cams_cfg())

    def validate(self):
        return any(s is not None for s in self.get_sources())

    def save(self):
        _save_last_config(self.get_cams_cfg())


class CameraConfigGUI:
    """Standalone camera-setup window — used by feature scripts when run
    outside the unified launcher. Wraps a CameraConfigPanel and adds a
    Start button. Public API (``run()`` returns sources or None) is
    unchanged from earlier versions."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Dual Camera Setup")
        self.root.resizable(False, False)
        self.sources = [None, None]
        self.confirmed = False

        self.panel = CameraConfigPanel(self.root)
        self.panel.frame.grid(row=0, column=0)

        start_btn = tk.Button(
            self.root, text="Start Streams", font=("Arial", 14, "bold"),
            bg="#4CAF50", fg="white", command=self._on_start, padx=20, pady=8
        )
        start_btn.grid(row=1, column=0, pady=15)

    def _on_start(self):
        if not self.panel.validate():
            from tkinter import messagebox
            messagebox.showerror("No camera enabled",
                                 "Enable at least one camera before starting.")
            return
        self.panel.save()
        self.sources = self.panel.get_sources()
        self.confirmed = True
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        return self.sources if self.confirmed else None


class ThreadedCapture:
    """Background frame grabber that always exposes the latest frame.

    Why: cv2.VideoCapture.read() blocks, and FFmpeg's RTSP buffer accumulates
    frames even with CAP_PROP_BUFFERSIZE=1. Reading sequentially from two
    cameras in the main loop stacks both delays. A daemon thread per camera
    drains the buffer continuously so the main loop sees fresh frames.
    """

    def __init__(self, source, target_size=(640, 480)):
        self.source = source
        self.target_size = target_size
        self.cap = cv2.VideoCapture(source)
        if isinstance(source, str):
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._lock = threading.Lock()
        self._frame = None
        self._running = True
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _reader(self):
        while self._running:
            ret, frame = self.cap.read()
            if not ret:
                time.sleep(0.01)
                continue
            frame = cv2.resize(frame, self.target_size)
            with self._lock:
                self._frame = frame

    def read(self):
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def release(self):
        self._running = False
        self._thread.join(timeout=1.0)
        self.cap.release()


class FaceRecognizer:
    def __init__(self, people_dir, score_threshold=0.9, nms_threshold=0.3, match_threshold=0.36):
        self.detector = cv2.FaceDetectorYN.create(YUNET_PATH, "", (320, 320),
                                                   score_threshold, nms_threshold)
        self.recognizer = cv2.FaceRecognizerSF.create(SFACE_PATH, "")
        self.match_threshold = match_threshold
        self.known_encodings = []
        self.known_names = []
        self.known_matrix = None
        self._load_faces(people_dir)
        if self.known_encodings:
            mat = np.vstack(self.known_encodings).astype(np.float32)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            self.known_matrix = mat / np.maximum(norms, 1e-8)
            self.known_encodings = None

    def _load_faces(self, people_dir):
        if not os.path.isdir(people_dir):
            print(f"[WARNING] '{people_dir}' not found. Creating it.")
            os.makedirs(people_dir, exist_ok=True)
            return

        for person_name in os.listdir(people_dir):
            person_path = os.path.join(people_dir, person_name)
            if not os.path.isdir(person_path):
                continue

            count = 0
            for img_file in os.listdir(person_path):
                if not img_file.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
                    continue
                img_path = os.path.join(person_path, img_file)
                img = cv2.imread(img_path)
                if img is None:
                    continue

                self.detector.setInputSize((img.shape[1], img.shape[0]))
                _, faces = self.detector.detect(img)

                if faces is not None and len(faces) > 0:
                    aligned = self.recognizer.alignCrop(img, faces[0])
                    encoding = self.recognizer.feature(aligned)
                    self.known_encodings.append(encoding.copy())
                    self.known_names.append(person_name)
                    count += 1

            if count > 0:
                print(f"  Loaded {count} image(s) for '{person_name}'")

    def recognize(self, frame):
        h, w = frame.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(frame)

        results = []
        if faces is None:
            return results

        for face in faces:
            x, y, fw, fh = int(face[0]), int(face[1]), int(face[2]), int(face[3])

            name = "Unknown"
            best_score = 0.0

            if self.known_matrix is not None:
                aligned = self.recognizer.alignCrop(frame, face)
                enc = self.recognizer.feature(aligned).astype(np.float32).flatten()
                n = float(np.linalg.norm(enc))
                if n > 1e-8:
                    enc /= n
                scores = self.known_matrix @ enc
                best_idx = int(np.argmax(scores))
                best_score = float(scores[best_idx])
                if best_score >= self.match_threshold:
                    name = self.known_names[best_idx]

            results.append((name, x, y, fw, fh, best_score))

        return results


class DualStreamViewer:
    def __init__(self, sources, face_rec):
        self.sources = sources
        self.face_rec = face_rec
        self.caps = []
        self.frame_count = 0

    def _draw_results(self, frame, results):
        for name, x, y, w, h, score in results:
            color = (0, 255, 0) if name != "Unknown" else (0, 0, 255)
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)

            label = name if name == "Unknown" else f"{name} ({score:.0%})"
            cv2.rectangle(frame, (x, y + h), (x + w, y + h + 30), color, cv2.FILLED)
            cv2.putText(frame, label, (x + 4, y + h + 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        return frame

    def start(self):
        self.caps = [ThreadedCapture(src, target_size=(640, 480)) for src in self.sources]

        print("Streams opened. Press 'q' to quit.")
        cached_results = [[], []]
        time.sleep(0.3)

        while True:
            frames = []
            for i, cap in enumerate(self.caps):
                frame = cap.read()
                if frame is None:
                    placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
                    cv2.putText(placeholder, f"Camera {i+1}: No Signal", (120, 240),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                    frames.append(placeholder)
                else:
                    frames.append(frame)

            # Run recognition every 3 frames for performance
            self.frame_count += 1
            if self.frame_count % 3 == 0:
                for i, frame in enumerate(frames):
                    cached_results[i] = self.face_rec.recognize(frame)

            for i in range(len(frames)):
                frames[i] = self._draw_results(frames[i], cached_results[i])

            combined = np.hstack(frames)
            cv2.imshow("Dual Camera Viewer (press Q to quit)", combined)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

        for cap in self.caps:
            cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    gui = CameraConfigGUI()
    sources = gui.run()

    if sources:
        print(f"Camera 1: {sources[0]}")
        print(f"Camera 2: {sources[1]}")

        download_models()

        print(f"\nLoading known faces from '{PEOPLE_DIR}'...")
        face_rec = FaceRecognizer(PEOPLE_DIR)
        if face_rec.known_names:
            unique = len(set(face_rec.known_names))
            print(f"Loaded {len(face_rec.known_names)} encoding(s) for {unique} person(s).\n")
        else:
            print("No known faces loaded — all faces will show as 'Unknown'.\n")

        viewer = DualStreamViewer(sources, face_rec)
        viewer.start()
    else:
        print("Cancelled.")
