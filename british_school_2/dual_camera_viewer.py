import cv2
import tkinter as tk
from tkinter import ttk
import numpy as np
import os
import json
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PEOPLE_DIR = os.path.join(SCRIPT_DIR, "people")
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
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


class CameraConfigGUI:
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
        frame = tk.LabelFrame(self.root, text=f"Camera {idx + 1}", padx=10, pady=10, font=("Arial", 12, "bold"))
        frame.grid(row=0, column=idx, padx=10, pady=10, sticky="n")

        tk.Label(frame, text="Source type:").grid(row=0, column=0, sticky="w")
        initial_type = d.get("type", "webcam")
        if initial_type not in ("webcam", "ip_camera", "dvr_channel"):
            initial_type = "webcam"
        source_var = tk.StringVar(value=initial_type)
        combo = ttk.Combobox(frame, textvariable=source_var, state="readonly", width=25,
                             values=["webcam", "ip_camera", "dvr_channel"])
        combo.grid(row=0, column=1, pady=5)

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
        frames_map[initial_type].grid(row=1, column=0, columnspan=2, sticky="w")

        def on_type_change(*_):
            for f in frames_map.values():
                f.grid_forget()
            frames_map[source_var.get()].grid(row=1, column=0, columnspan=2, sticky="w")

        source_var.trace_add("write", on_type_change)

        setattr(self, f"_src_{idx}", source_var)
        setattr(self, f"_webcam_idx_{idx}", webcam_idx)
        setattr(self, f"_ip_{idx}", ip_entry)
        setattr(self, f"_user_{idx}", user_entry)
        setattr(self, f"_pass_{idx}", pass_entry)
        setattr(self, f"_dvr_ip_{idx}", dvr_ip)
        setattr(self, f"_dvr_user_{idx}", dvr_user)
        setattr(self, f"_dvr_pass_{idx}", dvr_pass)
        setattr(self, f"_dvr_ch_{idx}", dvr_ch)

    def _on_start(self):
        cams_cfg = []
        for i in range(2):
            src_type = getattr(self, f"_src_{i}").get()
            cfg = {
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
            if src_type == "webcam":
                self.sources[i] = int(cfg["webcam_idx"])
            elif src_type == "ip_camera":
                self.sources[i] = f"rtsp://{cfg['user']}:{cfg['pass']}@{cfg['ip']}:554/stream1"
            elif src_type == "dvr_channel":
                self.sources[i] = (f"rtsp://{cfg['dvr_user']}:{cfg['dvr_pass']}"
                                   f"@{cfg['dvr_ip']}:554/Streaming/Channels/{cfg['dvr_ch']}01")
        _save_last_config(cams_cfg)
        self.confirmed = True
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        return self.sources if self.confirmed else None


class FaceRecognizer:
    def __init__(self, people_dir, score_threshold=0.9, nms_threshold=0.3, match_threshold=0.36):
        self.detector = cv2.FaceDetectorYN.create(YUNET_PATH, "", (320, 320),
                                                   score_threshold, nms_threshold)
        self.recognizer = cv2.FaceRecognizerSF.create(SFACE_PATH, "")
        self.match_threshold = match_threshold
        self.known_encodings = []
        self.known_names = []
        self._load_faces(people_dir)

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

            if self.known_encodings:
                aligned = self.recognizer.alignCrop(frame, face)
                encoding = self.recognizer.feature(aligned)

                for known_enc, known_name in zip(self.known_encodings, self.known_names):
                    score = self.recognizer.match(encoding, known_enc,
                                                  cv2.FaceRecognizerSF_FR_COSINE)
                    if score > best_score:
                        best_score = score
                        if score >= self.match_threshold:
                            name = known_name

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
        for src in self.sources:
            cap = cv2.VideoCapture(src)
            if isinstance(src, str):
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.caps.append(cap)

        print("Streams opened. Press 'q' to quit.")
        cached_results = [[], []]

        while True:
            frames = []
            for i, cap in enumerate(self.caps):
                ret, frame = cap.read()
                if ret:
                    frame = cv2.resize(frame, (640, 480))
                    frames.append(frame)
                else:
                    placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
                    cv2.putText(placeholder, f"Camera {i+1}: No Signal", (120, 240),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                    frames.append(placeholder)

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
