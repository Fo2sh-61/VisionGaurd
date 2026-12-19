"""Kid or adult? A small test window.

Opens the webcam, a video file or a photo, boxes every person and says whether
they are a child or an adult. Two models to choose from:
  Taught child/adult  SigLIP2 + a small step taught on daycare ceiling cameras
                      (taught.py); gives a chance of a child, no age
  MiVOLO              guesses an age in years (ages.py); child if under the line

Start:  double-click "Start Kid Adult Test.bat", or
        .venv\\Scripts\\python.exe kid_adult_test.py [--model taught|mivolo] [--camera 1]
                                                   [--video FILE] [--photo FILE] [--cpu]

Standalone: shares nothing with VisionGuard. Everything it writes stays in this
folder (logs\\ and snapshots\\).
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import datetime as dt
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

import cv2
import numpy as np
import tkinter as tk
from tkinter import filedialog, ttk
from PIL import Image, ImageTk

HERE = Path(__file__).resolve().parent
LOGS = HERE / "logs"
SNAPS = HERE / "snapshots"

MIVOLO, TAUGHT = "mivolo", "taught"
UNSURE_YEARS = 2     # MiVOLO: "not sure" when the age is within this many years of the line
UNSURE_CHANCE = 0.1  # taught model: "not sure" when the chance of a child is 40-60 %

# Colours: BGR for drawing on the picture, hex for the window.
COLOURS = {
    "child": ((203, 80, 236), "#EC50CB"),
    "adult": ((235, 140, 40), "#288CEB"),
    "unsure": ((20, 190, 245), "#F5BE14"),
    "none": ((150, 150, 150), "#969696"),
}
WORDS = {"child": "Child", "adult": "Adult", "unsure": "Not sure", "none": "No reading"}


def call(value: float | None, s: dict) -> str:
    """value: an age in years (MiVOLO) or a chance of a child, 0..1 (taught model)."""
    if value is None:
        return "none"
    if s["model"] == TAUGHT:
        if value >= 0.5 + UNSURE_CHANCE:
            return "child"
        if value < 0.5 - UNSURE_CHANCE:
            return "adult"
        return "unsure"
    if value < s["cutoff"] - UNSURE_YEARS:
        return "child"
    if value >= s["cutoff"] + UNSURE_YEARS:
        return "adult"
    return "unsure"


def headline(value: float | None, s: dict) -> str:
    kind = call(value, s)
    if value is None:
        return WORDS[kind]
    if s["model"] == TAUGHT:
        if kind == "child":
            return f"Child, {value:.0%} sure"
        if kind == "adult":
            return f"Adult, {1 - value:.0%} sure"
        return f"Not sure, {value:.0%} child"
    return f"{WORDS[kind]} - {value:.0f} y"


# -- sources -------------------------------------------------------------------

class Webcam:
    kind = "webcam"

    def __init__(self, index: int, width: int, height: int):
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open webcam {index}. Is another program using it?")
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        ok, frame = self.cap.read()
        if not ok:
            raise RuntimeError(f"Webcam {index} opened but gave no picture.")
        self.name = f"Webcam {index} at {frame.shape[1]}x{frame.shape[0]}"
        self.fps = 0.0

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def where(self) -> str:
        return self.name

    def close(self):
        self.cap.release()


class VideoFile:
    kind = "video"

    def __init__(self, path: str):
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open this video: {Path(path).name}")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self.name = Path(path).name

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def where(self) -> str:
        pos = self.cap.get(cv2.CAP_PROP_POS_FRAMES) / self.fps
        total = self.frames / self.fps if self.frames else 0
        fmt = lambda s: f"{int(s // 60)}:{int(s % 60):02d}"
        return f"{self.name}  {fmt(pos)} / {fmt(total)}"

    def close(self):
        self.cap.release()


class Photo:
    kind = "photo"

    def __init__(self, path: str):
        try:
            data = np.fromfile(path, dtype=np.uint8)
        except OSError:
            data = np.zeros(0, np.uint8)
        self.image = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
        if self.image is None:
            raise RuntimeError(f"Could not read this photo: {Path(path).name}")
        self.name = Path(path).name
        self.fps = 0.0

    def read(self):
        return self.image.copy()

    def where(self) -> str:
        return f"{self.name}  {self.image.shape[1]}x{self.image.shape[0]}"

    def close(self):
        pass


# -- drawing -------------------------------------------------------------------

def draw(frame, people, steady, settings, mirror, max_w, max_h, upscale=True):
    """Draws boxes on a resized copy, so labels look the same size at any source size."""
    h, w = frame.shape[:2]
    s = min(max_w / w, max_h / h)
    if not upscale:
        s = min(s, 1.0)
    s = max(s, 0.05)
    img = cv2.resize(frame, (max(1, round(w * s)), max(1, round(h * s))),
                     interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    W = img.shape[1]
    if mirror:
        img = cv2.flip(img, 1)

    def box(b):
        x1, y1, x2, y2 = (v * s for v in b)
        if mirror:
            x1, x2 = W - x2, W - x1
        return int(x1), int(y1), int(x2), int(y2)

    font = cv2.FONT_HERSHEY_SIMPLEX
    for p, (value, n) in zip(people, steady):
        kind = call(value, settings)
        colour = COLOURS[kind][0]
        x1, y1, x2, y2 = box(p.box)
        cv2.rectangle(img, (x1, y1), (x2, y2), colour, 2)
        if p.face:
            fx1, fy1, fx2, fy2 = box(p.face)
            cv2.rectangle(img, (fx1, fy1), (fx2, fy2), (255, 255, 255), 1)
        top = headline(value, settings)
        sub = (p.used + (f", from {n} looks" if n > 1 else "")) if value is not None else p.why_none
        (tw, th), _ = cv2.getTextSize(top, font, 0.6, 2)
        (sw, sh), _ = cv2.getTextSize(sub, font, 0.42, 1)
        bw, bh = max(tw, sw) + 10, th + sh + 16
        ly = y1 - bh if y1 - bh >= 0 else y1
        cv2.rectangle(img, (x1, ly), (x1 + bw, ly + bh), colour, -1)
        ink = (20, 20, 20) if kind in ("unsure", "none") else (255, 255, 255)
        cv2.putText(img, top, (x1 + 5, ly + th + 5), font, 0.6, ink, 2, cv2.LINE_AA)
        cv2.putText(img, sub, (x1 + 5, ly + th + sh + 11), font, 0.42, ink, 1, cv2.LINE_AA)
    return img


# -- the worker: reads pictures and runs the models, off the window's thread ----

class Worker(threading.Thread):
    def __init__(self, app: "App", args):
        super().__init__(daemon=True)
        self.app, self.args = app, args
        self.out: queue.Queue = queue.Queue()               # messages: never dropped
        self.frames: queue.Queue = queue.Queue(maxsize=1)   # pictures: only the newest is kept
        self.want_source = None      # set by the window: ("webcam", i) / ("video", path) / ("photo", path)
        self.redo = False            # the window changed a setting: process the last picture again
        self.stopping = False
        self.engine = None
        self.taught = None           # loaded the first time the taught model is chosen
        self.taught_error = ""       # why it could not start, if it could not
        self.key_in_use = "age"      # which reading the smoother is steadying
        self.source = None
        self.last = None             # (frame, people, steady)
        self.log_file = None
        self.log_writer = None
        self.last_log = 0.0

    def post(self, *item):
        """Send to the window. If the window is slow, an old picture is thrown away
        for the new one; a message ("ready", "opened", ...) never is."""
        if item[0] != "frame":
            self.out.put(item)
            return
        while True:
            try:
                self.frames.put_nowait(item)
                return
            except queue.Full:
                try:
                    self.frames.get_nowait()
                except queue.Empty:
                    pass

    def run(self):
        try:
            from ages import AgeEngine, Smoother
            self.post("loading")
            self.engine = AgeEngine(force_cpu=self.args.cpu)
            self.smoother = Smoother()
            self.post("ready", self.engine.device_label)
        except Exception as e:  # say so in the window, not only in the console
            traceback.print_exc()
            self.post("failed", f"The models could not start: {type(e).__name__}: {e}")
            return

        while not self.stopping:
            try:
                self.step()
            except Exception as e:
                traceback.print_exc()
                self.post("message", f"Something went wrong: {type(e).__name__}: {e}")
                time.sleep(0.5)
        if self.source:
            self.source.close()
        if self.log_file:
            self.log_file.close()

    def open_source(self, want):
        """Opens the new source first; the old one keeps playing if the new one fails."""
        kind, what = want
        self.post("message", "Opening the webcam..." if kind == "webcam" else f"Opening {Path(what).name}...")
        try:
            if kind == "webcam":
                new = Webcam(what, self.args.width, self.args.height)
            elif kind == "video":
                new = VideoFile(what)
            else:
                new = Photo(what)
        except Exception as e:
            self.post("message", str(e))
            return
        if self.source:
            self.source.close()
        self.source = new
        self.smoother.reset()
        self.last = None
        self.app.paused = False
        self.post("opened", self.source.kind, self.source.where())

    def step(self):
        if self.want_source is not None:
            want, self.want_source = self.want_source, None
            self.open_source(want)

        settings = self.app.settings()
        model = settings["model"]
        if model == TAUGHT and self.taught is None:
            if not self.taught_error:
                self.load_taught()
            time.sleep(0.03)
            return
        src = self.source
        if src is None and self.last is None:
            self.redo = False
            time.sleep(0.03)
            return
        live = src is not None and src.kind != "photo" and not self.app.paused
        if not live and not self.redo and not (src is not None and self.last is None):
            time.sleep(0.03)
            return

        t0 = time.perf_counter()
        if live or self.last is None:
            frame = src.read() if src else None
            if frame is None:
                if src and src.kind == "video":
                    self.post("message", f"Video finished: {src.name}. Press Open video to play one again.")
                    src.close()
                    self.source = None
                return
            fresh = True
        else:
            frame, fresh = self.last[0], False
        self.redo = False

        key = "p_child" if model == TAUGHT else "age"
        if key != self.key_in_use:     # ages and chances must never be mixed in one steadied reading
            self.smoother.reset()
            self.key_in_use = key
        reading = self.taught.analyse(frame) if model == TAUGHT else self.engine.analyse(frame, settings["mode"])
        now = time.monotonic()
        if settings["steady"] and src is not None and src.kind != "photo" and fresh:
            steady = self.smoother.update(reading.people, now, key)
        else:
            if fresh:
                self.smoother.update(reading.people, now, key)  # keep following boxes even while it is off
            steady = [(getattr(p, key), 1 if getattr(p, key) is not None else 0) for p in reading.people]
        self.last = (frame, reading.people, steady, settings)

        img = draw(frame, reading.people, steady, settings,
                   settings["mirror"] and src is not None and src.kind == "webcam", *settings["size"])
        ms_total = 1000 * (time.perf_counter() - t0)
        counts = {k: 0 for k in COLOURS}
        for value, _ in steady:
            counts[call(value, settings)] += 1
        self.post("frame", cv2.cvtColor(img, cv2.COLOR_BGR2RGB), counts,
                  (reading.ms_people, reading.ms_faces, reading.ms_ages, ms_total),
                  src.where() if src else "", model)
        if fresh:
            self.write_log(src, settings, frame.shape, reading.people, steady)

        if src is not None and src.kind == "video" and live and src.fps > 0:
            spare = 1.0 / src.fps - (time.perf_counter() - t0)
            if spare > 0:
                time.sleep(spare)

    def load_taught(self):
        self.post("message", "Loading the taught child/adult model (SigLIP2)...")
        try:
            from taught import TaughtEngine
            self.taught = TaughtEngine(self.engine)
            self.post("message", "Taught child/adult model ready.")
        except Exception as e:  # say so in the window, not only in the console
            traceback.print_exc()
            self.taught_error = f"The taught model could not start: {type(e).__name__}: {e}"
            self.post("taught_failed", self.taught_error)

    def write_log(self, src, settings, shape, people, steady):
        now = time.time()
        if src is None or (src.kind != "photo" and now - self.last_log < 0.5):
            return
        self.last_log = now
        if self.log_writer is None:
            LOGS.mkdir(exist_ok=True)
            path = LOGS / f"readings_{dt.datetime.now():%Y-%m-%d_%H%M%S}.csv"
            self.log_file = open(path, "w", newline="", encoding="utf-8")
            self.log_writer = csv.writer(self.log_file)
            self.log_writer.writerow(["time", "source", "model", "read_from", "person", "frame_w", "frame_h",
                                      "box_x1", "box_y1", "box_x2", "box_y2", "face_seen", "used",
                                      "age_this_picture", "age_shown", "child_chance_this_picture",
                                      "child_chance_shown", "readings_in_shown", "child_if_under",
                                      "shown_as", "no_reading_because"])
        stamp = dt.datetime.now().isoformat(timespec="milliseconds")
        taught = settings["model"] == TAUGHT
        fmt = lambda v, f: "" if v is None else f.format(v)
        for i, (p, (value, n)) in enumerate(zip(people, steady), 1):
            self.log_writer.writerow([
                stamp, src.where(), settings["model"], "whole body" if taught else settings["mode"], i,
                shape[1], shape[0], *p.box, "yes" if p.face else "no", p.used,
                fmt(p.age, "{:.1f}"), "" if taught else fmt(value, "{:.1f}"),
                fmt(p.p_child, "{:.3f}"), fmt(value, "{:.3f}") if taught else "", n,
                "" if taught else settings["cutoff"], WORDS[call(value, settings)], p.why_none])
        self.log_file.flush()

    def save_picture(self) -> str:
        if self.last is None:
            return "Nothing to save yet."
        frame, people, steady, s = self.last
        src = self.source
        mirror = self.app.settings()["mirror"] and src is not None and src.kind == "webcam"
        img = draw(frame, people, steady, s, mirror, frame.shape[1], frame.shape[0], upscale=False)
        SNAPS.mkdir(exist_ok=True)
        path = SNAPS / f"kidadult_{dt.datetime.now():%Y-%m-%d_%H%M%S}.jpg"
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if ok:
            buf.tofile(str(path))
        return f"Saved {path.name} in the snapshots folder." if ok else "Could not save the picture."


# -- the window ----------------------------------------------------------------

class App:
    def __init__(self, root: tk.Tk, args):
        self.root, self.args = root, args
        self.paused = False
        self.started = time.monotonic()
        self.loading = True
        self.photo_ref = None
        self.source_kind = None
        self.checked = False
        self.closing = False

        root.title("Kid or adult? - test window")
        root.geometry("1280x900")
        root.minsize(900, 600)
        root.configure(bg="#1E1E1E")
        style = ttk.Style()
        style.configure("TButton", padding=(10, 4))

        self.model_var = tk.StringVar(value=args.model)
        self.mode_var = tk.StringVar(value="face_and_body")
        self.cutoff_var = tk.IntVar(value=12)
        self.steady_var = tk.BooleanVar(value=True)
        self.mirror_var = tk.BooleanVar(value=True)
        self._settings = {"model": args.model, "mode": "face_and_body", "cutoff": 12, "steady": True,
                          "mirror": True, "size": (1240, 700)}
        self.mivolo_only = []  # controls that only mean something for MiVOLO

        bar = ttk.Frame(root, padding=(8, 8, 8, 4))
        bar.pack(fill="x")
        ttk.Button(bar, text="Webcam", command=self.open_webcam).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Open video...", command=self.open_video).pack(side="left", padx=6)
        ttk.Button(bar, text="Open photo...", command=self.open_photo).pack(side="left", padx=6)
        self.pause_btn = ttk.Button(bar, text="Pause", command=self.toggle_pause)
        self.pause_btn.pack(side="left", padx=6)
        ttk.Button(bar, text="Save picture", command=self.save_picture).pack(side="left", padx=6)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Label(bar, text="Model:").pack(side="left")
        for value, text in ((TAUGHT, "Taught child/adult (daycare)"), (MIVOLO, "MiVOLO (age in years)")):
            ttk.Radiobutton(bar, text=text, value=value, variable=self.model_var,
                            command=self.changed).pack(side="left", padx=4)
        self.device = ttk.Label(bar, text="", foreground="#666666")
        self.device.pack(side="right")

        opts = ttk.Frame(root, padding=(8, 2, 8, 6))
        opts.pack(fill="x")
        ttk.Label(opts, text="Read from:").pack(side="left")
        for value, text in (("face_and_body", "Face + body"), ("body_only", "Body only (as if no face)"),
                            ("face_only", "Face only")):
            rb = ttk.Radiobutton(opts, text=text, value=value, variable=self.mode_var, command=self.changed)
            rb.pack(side="left", padx=4)
            self.mivolo_only.append(rb)
        ttk.Separator(opts, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Label(opts, text="Child if under").pack(side="left")
        self.slider = ttk.Scale(opts, from_=4, to=18, orient="horizontal", length=160, command=self.cutoff_moved)
        self.slider.pack(side="left", padx=6)
        self.mivolo_only.append(self.slider)
        self.cutoff_text = ttk.Label(opts, text="", width=24)
        self.cutoff_text.pack(side="left")
        ttk.Checkbutton(opts, text="Steady over 2 s (video)", variable=self.steady_var,
                        command=self.changed).pack(side="left", padx=8)
        ttk.Checkbutton(opts, text="Mirror webcam", variable=self.mirror_var,
                        command=self.changed).pack(side="left", padx=4)
        self.slider.set(12)

        self.view = tk.Label(root, bg="#1E1E1E", fg="#DDDDDD", font=("Segoe UI", 14), anchor="center",
                             bd=0, highlightthickness=0, padx=0, pady=0)
        self.view.pack(fill="both", expand=True)
        self.view.bind("<Configure>", self.resized)

        foot = ttk.Frame(root, padding=(8, 6))
        foot.pack(fill="x")
        self.count_labels = {}
        for kind in ("child", "adult", "unsure", "none"):
            box = tk.Label(foot, bg=COLOURS[kind][1], width=2)
            box.pack(side="left", padx=(0, 4))
            lab = ttk.Label(foot, text=f"{WORDS[kind]}: -", font=("Segoe UI", 12))
            lab.pack(side="left", padx=(0, 16))
            self.count_labels[kind] = lab
        self.timing = ttk.Label(foot, text="", foreground="#666666")
        self.timing.pack(side="right")
        self.status = ttk.Label(root, text="", padding=(8, 0, 8, 8))
        self.status.pack(fill="x")
        self.where = ""
        self.msg, self.msg_until = "", 0.0

        root.bind("<space>", lambda e: self.toggle_pause())
        root.bind("<Key-s>", lambda e: self.save_picture())
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.cutoff_moved(12)
        self.worker = Worker(self, args)
        self.worker.start()
        if args.video:
            self.worker.want_source = ("video", args.video)
        elif args.photo:
            self.worker.want_source = ("photo", args.photo)
        elif args.camera is not None:
            self.worker.want_source = ("webcam", args.camera)
        self.poll_id = self.root.after(15, self.poll)

    # settings are copied into a plain dict so the worker never touches Tk
    def settings(self) -> dict:
        return dict(self._settings)

    def changed(self, *_):
        if self.model_var.get() == TAUGHT and getattr(self, "worker", None) and self.worker.taught_error:
            self.model_var.set(MIVOLO)
            self.say(self.worker.taught_error, 15.0)
        self._settings.update(model=self.model_var.get(), mode=self.mode_var.get(),
                              cutoff=int(self.cutoff_var.get()),
                              steady=bool(self.steady_var.get()), mirror=bool(self.mirror_var.get()))
        self.show_model_controls()
        if hasattr(self, "worker"):
            self.worker.redo = True
            self.show_status()

    def show_model_controls(self):
        taught = self._settings["model"] == TAUGHT
        for w in self.mivolo_only:
            w.state(["disabled"] if taught else ["!disabled"])
        v = self._settings["cutoff"]
        self.cutoff_text.config(text="(MiVOLO only)" if taught else
                                f"{v} years  (not sure {v - UNSURE_YEARS}-{v + UNSURE_YEARS})")

    def cutoff_moved(self, value):
        self.cutoff_var.set(int(round(float(value))))
        self.changed()

    def resized(self, event):
        self._settings["size"] = (max(event.width - 4, 100), max(event.height - 4, 100))
        if hasattr(self, "worker"):
            self.worker.redo = True

    def open_webcam(self):
        self.worker.want_source = ("webcam", self.args.camera or 0)

    def open_video(self):
        path = filedialog.askopenfilename(title="Open a video", filetypes=[
            ("Videos", "*.mp4 *.avi *.mkv *.mov *.m4v *.wmv"), ("All files", "*.*")])
        if path:
            self.worker.want_source = ("video", path)

    def open_photo(self):
        path = filedialog.askopenfilename(title="Open a photo", filetypes=[
            ("Photos", "*.jpg *.jpeg *.png *.bmp *.webp"), ("All files", "*.*")])
        if path:
            self.worker.want_source = ("photo", path)

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.config(text="Play" if self.paused else "Pause")
        self.say("Paused. Settings still apply to the paused picture." if self.paused else "Playing.")

    def save_picture(self):
        self.say(self.worker.save_picture(), 6.0)

    def say(self, text: str, seconds: float = 4.0):
        self.msg, self.msg_until = text, time.monotonic() + seconds
        self.show_status()

    def show_status(self):
        msg = self.msg if time.monotonic() < self.msg_until else ""
        note = ("Taught model: knows ceiling cameras looking down only; often wrong at eye level."
                if self._settings["model"] == TAUGHT else "")
        self.status.config(text="     ".join(t for t in (self.where, msg, note) if t))

    def poll(self):
        try:
            while True:
                self.handle(self.worker.out.get_nowait())
        except queue.Empty:
            pass
        try:
            self.handle(self.worker.frames.get_nowait())
        except queue.Empty:
            pass
        if self.loading:
            secs = int(time.monotonic() - self.started)
            self.view.config(text=f"Loading the models... {secs} s", image="")
        if not self.closing:
            self.poll_id = self.root.after(15, self.poll)

    def handle(self, item):
        kind = item[0]
        if kind == "loading":
            self.loading = True
        elif kind == "ready":
            self.loading = False
            self.device.config(text=f"Running on the {item[1]}")
            if self.worker.want_source is None and self.worker.source is None:
                self.view.config(text="Choose Webcam, Open video or Open photo.", image="")
            else:
                self.view.config(text="Opening...", image="")
        elif kind == "failed":
            self.loading = False
            self.view.config(text=item[1], image="", wraplength=900)
        elif kind == "message":
            self.say(item[1], 8.0)
        elif kind == "taught_failed":
            self.model_var.set(MIVOLO)
            self.changed()
            self.say(item[1] + "  Switched back to MiVOLO.", 15.0)
        elif kind == "opened":
            self.source_kind = item[1]
            self.pause_btn.config(text="Pause")
            self.where = item[2]
            self.say("Opened.")
        elif kind == "frame":
            rgb, counts, (mp, mf, ma, mt), where, model = item[1:]
            self.photo_ref = ImageTk.PhotoImage(Image.fromarray(rgb))
            self.view.config(image=self.photo_ref, text="")
            for k, lab in self.count_labels.items():
                lab.config(text=f"{WORDS[k]}: {counts[k]}")
            rate = f"{1000 / mt:.0f} pictures/s  |  " if self.source_kind != "photo" and mt > 0 else ""
            steps = (f"child/adult {ma:.0f} ms" if model == TAUGHT else f"faces {mf:.0f} ms, ages {ma:.0f} ms")
            self.timing.config(text=f"{rate}people {mp:.0f} ms, {steps}")
            if where:
                self.where = where
            self.show_status()
            if self.args.check_window and not self.checked:
                self.checked = True
                self.root.attributes("-topmost", True)  # the picture must be of this window, not what is behind it
                self.root.lift()
                self.root.after(int(1000 * self.args.check_delay), self.check_window)

    def check_window(self):
        """--check-window: save a picture of the whole window, then close. For testing the app."""
        from PIL import ImageGrab
        self.root.update()
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(self.args.check_window)
        print("window saved to", self.args.check_window)
        self.close()

    def close(self):
        self.closing = True
        self.worker.stopping = True
        try:
            self.root.after_cancel(self.poll_id)
        except Exception:
            pass
        self.root.after(200, self.root.destroy)


def main():
    ap = argparse.ArgumentParser(description="Kid or adult? A test window.")
    ap.add_argument("--model", choices=(TAUGHT, MIVOLO), default=TAUGHT,
                    help="taught = child/adult taught on daycare cameras (default); mivolo = age in years")
    ap.add_argument("--camera", type=int, default=None, help="open this webcam at start (0, 1, ...)")
    ap.add_argument("--width", type=int, default=1280, help="webcam picture width to ask for")
    ap.add_argument("--height", type=int, default=720, help="webcam picture height to ask for")
    ap.add_argument("--video", help="open this video at start")
    ap.add_argument("--photo", help="open this photo at start")
    ap.add_argument("--cpu", action="store_true", help="run on the processor, not the graphics card")
    ap.add_argument("--check-window", metavar="PNG", help="save a picture of the window after the first result, then close")
    ap.add_argument("--check-delay", type=float, default=1.2, help="seconds to wait after the first result for --check-window")
    args = ap.parse_args()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp window on high-resolution screens
    except Exception:
        pass
    root = tk.Tk()
    App(root, args)
    root.mainloop()


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
