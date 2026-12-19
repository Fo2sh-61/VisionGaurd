"""Entrance Gate Monitor — single-camera face recognition with entry logging."""

import os

# Low-latency RTSP: TCP transport, no buffering, drop late packets.
# Must be set before any cv2q.VideoCapture call.q
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
    "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay|"
    "max_delay;500000|reorder_queue_size;0"
)

import csv
import json
import queue
import sys
import threading
import urllib.request
from datetime import datetime

import cv2
import numpy as np
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk

from dual_camera_viewer import ThreadedCapture

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(SCRIPT_DIR, "models")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "output")
PEOPLE_DIR = os.path.join(OUTPUT_DIR, "people")
LOGS_DIR = os.path.join(OUTPUT_DIR, "entrance_logs")
SNAPSHOTS_DIR = os.path.join(OUTPUT_DIR, "entrance_snapshots")
LAST_CONFIG_PATH = os.path.join(SCRIPT_DIR, "last_camera_config.json")
GUEST_COUNTER_PATH = os.path.join(LOGS_DIR, "guest_counter.json")

YUNET_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
             "face_detection_yunet/face_detection_yunet_2023mar.onnx")
SFACE_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
             "face_recognition_sface/face_recognition_sface_2021dec.onnx")
YUNET_PATH = os.path.join(MODELS_DIR, "face_detection_yunet_2023mar.onnx")
SFACE_PATH = os.path.join(MODELS_DIR, "face_recognition_sface_2021dec.onnx")

# How many consecutive recognition cycles the same face must appear before logging.
# Each cycle is RECOGNIZE_EVERY_N_FRAMES video frames, so at 30 fps this is ~0.5 s per cycle.
CONFIRM_CYCLES = 5         # for known persons
UNKNOWN_CONFIRM_CYCLES = 5  # was 8 — 5 is enough to filter passersby
RECOGNIZE_EVERY_N_FRAMES = 3
UNKNOWN_MATCH_THRESHOLD = 0.36  # cosine score above which two unknown faces are the same person
UNKNOWN_DB_ENC_NAME = "unknown_encodings.npy"
UNKNOWN_DB_NAMES_NAME = "unknown_names.json"

ROLE_COLORS = {
    "Staff":    "#27ae60",
    "Teacher":  "#8e44ad",
    "Student":  "#2980b9",
    "Visitor":  "#e67e22",
    "Unknown":  "#7f8c8d",
}


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

def _load_last_config():
    try:
        with open(LAST_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f).get("camera", {})
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def _save_last_config(cfg):
    try:
        with open(LAST_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"camera": cfg}, f, indent=2)
    except OSError as e:
        print(f"[warn] Could not save config: {e}")


def download_models():
    os.makedirs(MODELS_DIR, exist_ok=True)
    for name, url, path in [
        ("YuNet (face detector)", YUNET_URL, YUNET_PATH),
        ("SFace (face recognizer)", SFACE_URL, SFACE_PATH),
    ]:
        if not os.path.isfile(path):
            print(f"Downloading {name} ...")
            urllib.request.urlretrieve(url, path)
            print(f"  Saved → {path}")


def load_person_info(name: str) -> dict:
    info = {
        "full_name": name,
        "role": "Unknown",
        "id": "N/A",
        "department": "",
        "contact": "",
        "notes": "",
        "alert": False,
        "alert_message": "",
    }
    info_path = os.path.join(PEOPLE_DIR, name, "info.json")
    if os.path.isfile(info_path):
        try:
            with open(info_path, "r", encoding="utf-8") as f:
                info.update(json.load(f))
        except (json.JSONDecodeError, OSError):
            pass
    return info


# ---------------------------------------------------------------------------
# Camera setup dialog
# ---------------------------------------------------------------------------

class CameraConfigGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Entrance Gate — Camera Setup")
        self.root.resizable(False, False)
        self.source = None
        self.confirmed = False
        self._build(d=_load_last_config())

        tk.Button(
            self.root, text="Start Entrance Monitor",
            font=("Arial", 13, "bold"), bg="#27ae60", fg="white",
            command=self._on_start, padx=20, pady=8,
        ).grid(row=1, column=0, pady=15)

    def _build(self, d):
        frame = tk.LabelFrame(
            self.root, text="Entrance Gate Camera",
            padx=12, pady=12, font=("Arial", 12, "bold"),
        )
        frame.grid(row=0, column=0, padx=20, pady=12, sticky="n")

        tk.Label(frame, text="Source type:").grid(row=0, column=0, sticky="w")
        initial = d.get("type", "webcam")
        if initial not in ("webcam", "ip_camera", "dvr_channel"):
            initial = "webcam"
        self._src_var = tk.StringVar(value=initial)
        ttk.Combobox(
            frame, textvariable=self._src_var, state="readonly", width=26,
            values=["webcam", "ip_camera", "dvr_channel"],
        ).grid(row=0, column=1, pady=5)

        wf = tk.Frame(frame)
        tk.Label(wf, text="Device index:").grid(row=0, column=0, sticky="w")
        self._webcam_idx = tk.Entry(wf, width=10)
        self._webcam_idx.insert(0, str(d.get("webcam_idx", "0")))
        self._webcam_idx.grid(row=0, column=1, pady=3)

        ipf = tk.Frame(frame)
        for r, (lbl, key, show) in enumerate(
            [("IP Address:", "ip", ""), ("Username:", "user", ""), ("Password:"REDACTED"pass", "*")]
        ):
            tk.Label(ipf, text=lbl).grid(row=r, column=0, sticky="w")
            e = tk.Entry(ipf, width=24, show=show)
            e.insert(0, d.get(key, ""))
            e.grid(row=r, column=1, pady=3)
            setattr(self, f"_ip_{key}", e)

        dvrf = tk.Frame(frame)
        dvr_defaults = {"dvr_user": "admin", "dvr_ch": "1"}
        for r, (lbl, key, show) in enumerate([
            ("DVR IP:", "dvr_ip", ""), ("Username:", "dvr_user", ""),
            ("Password:"REDACTED"dvr_pass", "*"), ("Channel (1-16):", "dvr_ch", ""),
        ]):
            tk.Label(dvrf, text=lbl).grid(row=r, column=0, sticky="w")
            e = tk.Entry(dvrf, width=24, show=show)
            e.insert(0, str(d.get(key, dvr_defaults.get(key, ""))))
            e.grid(row=r, column=1, pady=3)
            setattr(self, f"_dvr_{key}", e)

        self._sub = {"webcam": wf, "ip_camera": ipf, "dvr_channel": dvrf}
        self._sub[initial].grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        def _switch(*_):
            for f in self._sub.values():
                f.grid_forget()
            self._sub[self._src_var.get()].grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self._src_var.trace_add("write", _switch)

    def _on_start(self):
        t = self._src_var.get()
        cfg = {"type": t}
        if t == "webcam":
            cfg["webcam_idx"] = self._webcam_idx.get().strip()
            self.source = int(cfg["webcam_idx"])
        elif t == "ip_camera":
            ip = self._ip_ip.get().strip()
            user = self._ip_user.get().strip()
            pw = self._ip_pass.get()
            cfg.update({"ip": ip, "user": user, "pass": pw})
            self.source = f"rtsp://REDACTED:REDACTED@{ip}:554/stream1"
        elif t == "dvr_channel":
            dvr_ip = self._dvr_dvr_ip.get().strip()
            dvr_user = self._dvr_dvr_user.get().strip()
            dvr_pass = self._dvr_dvr_pass.get()
            dvr_ch = self._dvr_dvr_ch.get().strip()
            cfg.update({"dvr_ip": dvr_ip, "dvr_user": dvr_user,
                        "dvr_pass": dvr_pass, "dvr_ch": dvr_ch})
            self.source = (f"rtsp://REDACTED:REDACTED@{dvr_ip}:554"
                           f"/Streaming/Channels/{dvr_ch}01")
        _save_last_config(cfg)
        self.confirmed = True
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        return self.source if self.confirmed else None


# ---------------------------------------------------------------------------
# Face recognition
# ---------------------------------------------------------------------------

class FaceRecognizer:
    # match_threshold raised to 0.42 to reduce false positives
    def __init__(self, people_dir, score_threshold=0.9, nms_threshold=0.3, match_threshold=0.42):
        self.detector = cv2.FaceDetectorYN.create(
            YUNET_PATH, "", (320, 320), score_threshold, nms_threshold,
        )
        self.recognizer = cv2.FaceRecognizerSF.create(SFACE_PATH, "")
        self.match_threshold = match_threshold
        self.known_encodings: list = []
        self.known_names: list[str] = []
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
                img = cv2.imread(os.path.join(person_path, img_file))
                if img is None:
                    continue
                self.detector.setInputSize((img.shape[1], img.shape[0]))
                _, faces = self.detector.detect(img)
                if faces is not None and len(faces) > 0:
                    aligned = self.recognizer.alignCrop(img, faces[0])
                    self.known_encodings.append(self.recognizer.feature(aligned).copy())
                    self.known_names.append(person_name)
                    count += 1
            if count:
                print(f"  Loaded {count} image(s) for '{person_name}'")

    def recognize(self, frame) -> list[tuple]:
        """Return list of (name, x, y, w, h, score, encoding) for every detected face."""
        h, w = frame.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(frame)
        results = []
        if faces is None:
            return results
        for face in faces:
            x, y, fw, fh = int(face[0]), int(face[1]), int(face[2]), int(face[3])
            name, best_score = "Unknown", 0.0
            aligned = self.recognizer.alignCrop(frame, face)
            enc = self.recognizer.feature(aligned).copy()
            for known_enc, known_name in zip(self.known_encodings, self.known_names):
                score = self.recognizer.match(enc, known_enc, cv2.FaceRecognizerSF_FR_COSINE)
                if score > best_score:
                    best_score = score
                    if score >= self.match_threshold:
                        name = known_name
            results.append((name, x, y, fw, fh, best_score, enc))
        return results

    def compare(self, enc1, enc2) -> float:
        return self.recognizer.match(enc1, enc2, cv2.FaceRecognizerSF_FR_COSINE)


# ---------------------------------------------------------------------------
# Entry logger
# ---------------------------------------------------------------------------

class EntryLogger:
    """Logs one attendance record per known person per calendar day.
    Unknown faces are assigned a persistent guest number (Guest_001, …).
    """

    def __init__(self):
        os.makedirs(LOGS_DIR, exist_ok=True)
        os.makedirs(SNAPSHOTS_DIR, exist_ok=True)
        self._logged_today: dict[str, datetime] = {}  # name → time of first entry today
        self._unknown_enc_path = os.path.join(LOGS_DIR, UNKNOWN_DB_ENC_NAME)
        self._unknown_names_path = os.path.join(LOGS_DIR, UNKNOWN_DB_NAMES_NAME)
        self._unknown_encs: list = []
        self._unknown_names: list[str] = []
        self._load_today_log()
        self._load_unknown_db()
        # Snapshot save + CSV append run on a worker thread so the Tk main loop
        # never blocks on disk I/O (which is what caused the freeze on detection).
        self._save_queue: queue.Queue = queue.Queue()
        self._save_thread = threading.Thread(target=self._saver_loop, daemon=True)
        self._save_thread.start()

    def _load_unknown_db(self):
        """Load encodings + guest names of every unknown ever logged."""
        if not (os.path.isfile(self._unknown_enc_path)
                and os.path.isfile(self._unknown_names_path)):
            return
        try:
            arr = np.load(self._unknown_enc_path)
            with open(self._unknown_names_path, "r", encoding="utf-8") as f:
                names = json.load(f)
            if len(arr) == len(names):
                self._unknown_encs = [arr[i] for i in range(len(arr))]
                self._unknown_names = list(names)
                print(f"  Loaded {len(names)} previously-seen unknown(s).")
        except (OSError, ValueError, json.JSONDecodeError) as e:
            print(f"[warn] could not load unknown db: {e}")

    def _save_unknown_db(self):
        try:
            np.save(self._unknown_enc_path, np.stack(self._unknown_encs))
            with open(self._unknown_names_path, "w", encoding="utf-8") as f:
                json.dump(self._unknown_names, f)
        except (OSError, ValueError) as e:
            print(f"[warn] could not save unknown db: {e}")

    def _saver_loop(self):
        while True:
            task = self._save_queue.get()
            if task is None:
                break
            try:
                cv2.imwrite(task["snapshot_path"], task["frame"])
                self._write_row(task["log_file"], task["row"])
            except Exception as e:
                print(f"[warn] background save failed: {e}")
            finally:
                self._save_queue.task_done()

    def _load_today_log(self):
        """Read today's CSV so a restart doesn't re-log people already recorded."""
        log_file = os.path.join(LOGS_DIR, f"{datetime.now().strftime('%Y-%m-%d')}.csv")
        if not os.path.isfile(log_file):
            return
        with open(log_file, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader, None)  # skip header
            for row in reader:
                if len(row) >= 2:
                    name = row[1]
                    if name not in self._logged_today:
                        try:
                            t = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
                        except ValueError:
                            t = datetime.now()
                        self._logged_today[name] = t

    def already_logged_today(self, name: str) -> bool:
        return name in self._logged_today

    def get_today_entry_time(self, name: str) -> datetime | None:
        return self._logged_today.get(name)

    def find_matching_unknown(self, encoding, compare_fn,
                               threshold: float = UNKNOWN_MATCH_THRESHOLD) -> str | None:
        """Return the guest name if this encoding matches any previously-logged unknown."""
        best_name, best_score = None, threshold
        for name, enc in zip(self._unknown_names, self._unknown_encs):
            score = compare_fn(encoding, enc)
            if score > best_score:
                best_score = score
                best_name = name
        return best_name

    def _next_guest_number(self) -> str:
        """Increment and return a persistent guest counter across all days."""
        try:
            with open(GUEST_COUNTER_PATH, "r", encoding="utf-8") as f:
                n = json.load(f).get("count", 0) + 1
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            n = 1
        with open(GUEST_COUNTER_PATH, "w", encoding="utf-8") as f:
            json.dump({"count": n}, f)
        return f"Guest_{n:03d}"

    def _write_row(self, log_file: str, row: list):
        write_header = not os.path.isfile(log_file)
        with open(log_file, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if write_header:
                w.writerow(["timestamp", "name", "full_name", "role", "id",
                             "department", "confidence", "snapshot"])
            w.writerow(row)

    def log_entry(self, name: str, confidence: float, frame, info: dict) -> datetime:
        now = datetime.now()
        self._logged_today[name] = now

        ts = now.strftime("%Y%m%d_%H%M%S")
        snapshot_path = os.path.join(SNAPSHOTS_DIR, f"{name}_{ts}.jpg")
        log_file = os.path.join(LOGS_DIR, f"{now.strftime('%Y-%m-%d')}.csv")
        row = [now.strftime("%Y-%m-%d %H:%M:%S"), name,
               info.get("full_name", name), info.get("role", ""),
               info.get("id", ""), info.get("department", ""),
               f"{confidence:.3f}", snapshot_path]
        self._save_queue.put({"snapshot_path": snapshot_path,
                              "frame": frame.copy(),
                              "log_file": log_file, "row": row})
        return now

    def log_unknown(self, frame, encoding) -> tuple[str, datetime]:
        """Assign the next guest number, persist the encoding, save snapshot and CSV row."""
        now = datetime.now()
        guest_name = self._next_guest_number()
        self._unknown_names.append(guest_name)
        self._unknown_encs.append(encoding)
        self._save_unknown_db()

        ts = now.strftime("%Y%m%d_%H%M%S")
        snapshot_path = os.path.join(SNAPSHOTS_DIR, f"{guest_name}_{ts}.jpg")
        log_file = os.path.join(LOGS_DIR, f"{now.strftime('%Y-%m-%d')}.csv")
        row = [now.strftime("%Y-%m-%d %H:%M:%S"), guest_name,
               "Unknown Person", "Visitor", "N/A", "", "0.000", snapshot_path]
        self._save_queue.put({"snapshot_path": snapshot_path,
                              "frame": frame.copy(),
                              "log_file": log_file, "row": row})
        print(f"[guest] {guest_name} logged at {now.strftime('%H:%M:%S')}")
        return guest_name, now


# ---------------------------------------------------------------------------
# Main application window
# ---------------------------------------------------------------------------

class EntranceGateApp:
    _BG = "#1a1a2e"
    _PANEL = "#16213e"
    _CARD = "#0f3460"
    _ACCENT = "#e94560"

    def __init__(self, source, face_rec: FaceRecognizer, entry_logger: EntryLogger):
        self.source = source
        self.face_rec = face_rec
        self.entry_logger = entry_logger
        self.cap = None
        self.frame_count = 0
        self.cached_results: list[tuple] = []

        # Streak tracking — ensures the same face appears N cycles in a row before logging
        self._candidate: str | None = None  # current face being tracked ("__unknown__" for unknown)
        self._streak: int = 0               # consecutive recognition cycles with same candidate
        self._last_unknown_name: str | None = None  # keep showing the just-logged guest until they leave

        self._running = False

        self.root = tk.Tk()
        self.root.title("Entrance Gate Monitor")
        self.root.configure(bg=self._BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build_gui()

    # ------------------------------------------------------------------
    # GUI construction
    # ------------------------------------------------------------------

    def _build_gui(self):
        hdr = tk.Frame(self.root, bg=self._PANEL, pady=8)
        hdr.pack(fill="x")
        tk.Label(hdr, text="ENTRANCE GATE MONITOR",
                 font=("Arial", 18, "bold"), bg=self._PANEL, fg=self._ACCENT).pack()
        self._clock_var = tk.StringVar()
        tk.Label(hdr, textvariable=self._clock_var,
                 font=("Arial", 10), bg=self._PANEL, fg="#a8a8b3").pack()

        body = tk.Frame(self.root, bg=self._BG)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(body, bg=self._BG)
        left.pack(side="left", fill="both", expand=True)
        self._video_label = tk.Label(left, bg=self._CARD)
        self._video_label.pack()

        right = tk.Frame(body, bg=self._PANEL, width=330, padx=10, pady=10)
        right.pack(side="right", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        self._build_info_panel(right)

    def _build_info_panel(self, parent):
        tk.Label(parent, text="CURRENT DETECTION",
                 font=("Arial", 10, "bold"), bg=self._PANEL, fg=self._ACCENT).pack(anchor="w")

        card = tk.Frame(parent, bg=self._CARD, padx=10, pady=10)
        card.pack(fill="x", pady=(4, 14))

        self._v_name    = tk.StringVar(value="Waiting for detection…")
        self._v_role    = tk.StringVar()
        self._v_id      = tk.StringVar()
        self._v_dept    = tk.StringVar()
        self._v_contact = tk.StringVar()
        self._v_time    = tk.StringVar()
        self._v_conf    = tk.StringVar()
        self._v_status  = tk.StringVar()
        self._v_notes   = tk.StringVar()
        self._v_alert   = tk.StringVar()

        tk.Label(card, textvariable=self._v_name, font=("Arial", 14, "bold"),
                 bg=self._CARD, fg="white", wraplength=290, justify="left").pack(anchor="w")

        self._role_badge = tk.Label(card, textvariable=self._v_role,
                                    font=("Arial", 9, "bold"),
                                    bg=ROLE_COLORS["Unknown"], fg="white", padx=6, pady=2)
        self._role_badge.pack(anchor="w", pady=(2, 8))

        for label, var in [
            ("ID",          self._v_id),
            ("Dept / Class", self._v_dept),
            ("Contact",     self._v_contact),
            ("Entry time",  self._v_time),
            ("Confidence",  self._v_conf),
            ("Status",      self._v_status),
        ]:
            row = tk.Frame(card, bg=self._CARD)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=f"{label}:", font=("Arial", 9),
                     bg=self._CARD, fg="#a8a8b3", width=14, anchor="w").pack(side="left")
            tk.Label(row, textvariable=var, font=("Arial", 9, "bold"),
                     bg=self._CARD, fg="#e2e2e2", anchor="w").pack(side="left")

        tk.Label(card, textvariable=self._v_notes, font=("Arial", 9, "italic"),
                 bg=self._CARD, fg="#a8a8b3", wraplength=290, justify="left").pack(anchor="w", pady=(5, 0))

        self._alert_lbl = tk.Label(card, textvariable=self._v_alert,
                                   font=("Arial", 10, "bold"), bg="#c0392b",
                                   fg="white", padx=6, pady=5, wraplength=290, justify="left")

        tk.Label(parent, text="RECENT ENTRIES",
                 font=("Arial", 10, "bold"), bg=self._PANEL, fg=self._ACCENT).pack(anchor="w")

        list_wrap = tk.Frame(parent, bg=self._PANEL)
        list_wrap.pack(fill="both", expand=True, pady=(4, 0))
        sb = tk.Scrollbar(list_wrap)
        sb.pack(side="right", fill="y")
        self._lb = tk.Listbox(
            list_wrap, bg=self._CARD, fg="#e2e2e2", font=("Courier", 8),
            selectbackground=self._ACCENT, yscrollcommand=sb.set,
            relief="flat", bd=0, highlightthickness=0, activestyle="none",
        )
        self._lb.pack(fill="both", expand=True)
        sb.config(command=self._lb.yview)

    # ------------------------------------------------------------------
    # Info card states
    # ------------------------------------------------------------------

    def _show_idle(self):
        self._v_name.set("Waiting for detection…")
        self._v_role.set("")
        self._role_badge.configure(bg=ROLE_COLORS["Unknown"])
        for v in (self._v_id, self._v_dept, self._v_contact,
                  self._v_time, self._v_conf, self._v_status, self._v_notes):
            v.set("")
        self._alert_lbl.pack_forget()
        self._v_alert.set("")

    def _show_verifying(self, display_name: str, streak: int, required: int):
        """Shown while waiting for the confirmation streak to complete."""
        self._v_name.set(display_name)
        self._v_role.set(f"  Verifying… {streak}/{required}  ")
        self._role_badge.configure(bg="#d35400")  # orange
        for v in (self._v_id, self._v_dept, self._v_contact,
                  self._v_time, self._v_conf):
            v.set("—")
        self._v_status.set("Confirming identity…")
        self._v_notes.set("")
        self._alert_lbl.pack_forget()
        self._v_alert.set("")

    def _show_person(self, name: str, confidence: float,
                     info: dict, entry_time: datetime | None):
        role = info.get("role", "Unknown")
        self._v_name.set(info.get("full_name", name))
        self._v_role.set(f"  {role}  ")
        self._role_badge.configure(bg=ROLE_COLORS.get(role, ROLE_COLORS["Unknown"]))
        self._v_id.set(info.get("id", "N/A"))
        self._v_dept.set(info.get("department") or "—")
        self._v_contact.set(info.get("contact") or "—")
        self._v_time.set(entry_time.strftime("%H:%M:%S") if entry_time else "—")
        self._v_conf.set(f"{confidence:.0%}" if confidence > 0 else "—")
        self._v_status.set(
            f"Logged at {entry_time.strftime('%H:%M')} ✓" if entry_time else "Not yet logged"
        )
        self._v_notes.set(info.get("notes", "") or "")

        if info.get("alert"):
            self._v_alert.set(f"⚠  {info.get('alert_message', 'ALERT')}")
            self._alert_lbl.pack(fill="x", pady=(6, 0))
        else:
            self._alert_lbl.pack_forget()
            self._v_alert.set("")

    def _show_unknown(self, guest_name: str | None = None):
        display = guest_name if guest_name else "Unknown Person"
        self._v_name.set(display)
        self._v_role.set("  Visitor  ")
        self._role_badge.configure(bg=ROLE_COLORS["Unknown"])
        self._v_id.set("N/A")
        self._v_dept.set("—")
        self._v_contact.set("—")
        self._v_time.set(datetime.now().strftime("%H:%M:%S") if guest_name else "—")
        self._v_conf.set("—")
        self._v_status.set("Logged ✓" if guest_name else "Not in database")
        self._v_notes.set("Unidentified person — snapshot saved" if guest_name
                          else "Face not in database")
        self._alert_lbl.pack_forget()
        self._v_alert.set("")

    # ------------------------------------------------------------------
    # Frame drawing
    # ------------------------------------------------------------------

    def _draw_results(self, frame, results):
        for name, x, y, w, h, score, _enc in results:
            is_verifying = (name == self._candidate and
                            self._streak < (CONFIRM_CYCLES if name != "Unknown"
                                            else UNKNOWN_CONFIRM_CYCLES))
            if name == "Unknown":
                color = (0, 100, 220)   # blue for unknown
            elif is_verifying:
                color = (0, 165, 255)   # orange while verifying
            else:
                color = (0, 210, 0)     # green once confirmed

            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            if name == "Unknown":
                label = "Unknown"
            elif is_verifying:
                label = f"Verifying {name}… {self._streak}/{CONFIRM_CYCLES}"
            else:
                label = f"{name} ({score:.0%})"
            cv2.rectangle(frame, (x, y + h), (x + w, y + h + 28), color, cv2.FILLED)
            cv2.putText(frame, label, (x + 4, y + h + 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        return frame

    # ------------------------------------------------------------------
    # Main update loop
    # ------------------------------------------------------------------

    def _update(self):
        if not self._running:
            return

        self._clock_var.set(datetime.now().strftime("%A, %d %B %Y   |   %H:%M:%S"))

        frame = self.cap.read()
        if frame is not None:
            self.frame_count += 1

            if self.frame_count % RECOGNIZE_EVERY_N_FRAMES == 0:
                self.cached_results = self.face_rec.recognize(frame)
                self._process_results(self.cached_results, frame)

            drawn = self._draw_results(frame.copy(), self.cached_results)
            self._show_frame(drawn)
        else:
            blank = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(blank, "No Signal", (220, 240),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 200), 2)
            self._show_frame(blank)

        self.root.after(30, self._update)

    def _process_results(self, results: list[tuple], frame):
        known = [(r[0], r[5]) for r in results if r[0] != "Unknown"]

        if known:
            # Pick the highest-confidence known face
            name, score = max(known, key=lambda t: t[1])

            # Advance or reset the streak
            if name == self._candidate:
                self._streak += 1
            else:
                self._candidate = name
                self._streak = 1

            info = load_person_info(name)

            if self.entry_logger.already_logged_today(name):
                # Already recorded — just display their info
                self._show_person(name, score, info,
                                  self.entry_logger.get_today_entry_time(name))
            elif self._streak < CONFIRM_CYCLES:
                # Not enough consecutive detections yet — show verifying state
                self._show_verifying(info.get("full_name", name),
                                     self._streak, CONFIRM_CYCLES)
            else:
                # Streak met — log once and display
                entry_time = self.entry_logger.log_entry(name, score, frame, info)
                self._add_recent(name, info, entry_time)
                self._show_person(name, score, info, entry_time)

        elif results:
            # Unknown face(s) in frame — pick the largest one as primary
            unknowns = [r for r in results if r[0] == "Unknown"]
            primary = max(unknowns, key=lambda r: r[3] * r[4])
            enc = primary[6]

            # If this face matches an unknown we've ever logged, show their card and skip logging
            matched = self.entry_logger.find_matching_unknown(enc, self.face_rec.compare)
            if matched is not None:
                self._candidate = "__unknown__"
                self._streak = UNKNOWN_CONFIRM_CYCLES
                self._last_unknown_name = matched
                self._show_unknown(matched)
                return

            if self._candidate == "__unknown__":
                self._streak += 1
            else:
                self._candidate = "__unknown__"
                self._streak = 1
                self._last_unknown_name = None

            if self._last_unknown_name is not None:
                # Just-logged this unknown — keep showing their guest card while they linger.
                self._show_unknown(self._last_unknown_name)
            elif self._streak < UNKNOWN_CONFIRM_CYCLES:
                self._show_verifying("Unknown Person",
                                     self._streak, UNKNOWN_CONFIRM_CYCLES)
            else:
                guest_name, entry_time = self.entry_logger.log_unknown(frame, enc)
                guest_info = {"full_name": guest_name, "role": "Visitor"}
                self._add_recent(guest_name, guest_info, entry_time)
                self._last_unknown_name = guest_name
                self._show_unknown(guest_name)

        else:
            self._candidate = None
            self._streak = 0
            self._last_unknown_name = None
            self._show_idle()

    def _show_frame(self, bgr_frame):
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        img_tk = ImageTk.PhotoImage(Image.fromarray(rgb))
        self._video_label.configure(image=img_tk)
        self._video_label.image = img_tk

    def _add_recent(self, name: str, info: dict, entry_time: datetime):
        ts = entry_time.strftime("%H:%M:%S")
        full = info.get("full_name", name)
        role = info.get("role", "")
        self._lb.insert(0, f"{ts}  {full:<22} [{role}]")
        if self._lb.size() > 60:
            self._lb.delete(60, tk.END)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _on_close(self):
        self._running = False
        if self.cap:
            self.cap.release()
        # Wait briefly for any pending snapshot/CSV writes to finish so we don't
        # lose the most recent unknown when the user closes the app right after a log.
        try:
            self.entry_logger._save_queue.join()
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.cap = ThreadedCapture(self.source, target_size=(640, 480))
        self._running = True
        self.root.after(300, self._update)
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if os.environ.get("BRITISH_NO_CONFIG") == "1":
        from dual_camera_viewer import load_sources_from_last_config
        source = load_sources_from_last_config()
        if not source:
            print("No saved camera config — open the launcher and configure cameras first.")
            sys.exit(1)
    else:
        cfg_gui = CameraConfigGUI()
        source = cfg_gui.run()

    # CameraConfigGUI / load_sources_from_last_config return a two-camera
    # list [cam1, cam2]. The entrance gate is single-camera, so collapse to
    # the first enabled (non-None) source before opening the capture.
    if isinstance(source, (list, tuple)):
        source = next((s for s in source if s is not None), None)

    if source is None:
        print("Cancelled — no camera enabled in the configuration.")
    else:
        print(f"Camera source: {source}")
        download_models()

        print(f"\nLoading known faces from '{PEOPLE_DIR}' ...")
        face_rec = FaceRecognizer(PEOPLE_DIR)
        if face_rec.known_names:
            unique = len(set(face_rec.known_names))
            print(f"Loaded {len(face_rec.known_names)} encoding(s) for {unique} person(s).")
        else:
            print("No known faces loaded — all detections will show as 'Unknown'.")

        app = EntranceGateApp(source, face_rec, EntryLogger())
        app.run()
