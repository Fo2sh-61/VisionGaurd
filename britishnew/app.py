"""Unified launcher for the school-safety suite.

Single window: configure cameras, pick a feature, click Run. The chosen
feature spawns as a subprocess with BRITISH_NO_CONFIG=1 so the child reads
the camera config from disk instead of re-prompting.

Fight Detection has an extra source toggle in the same window: Live cameras
(use the camera config) OR upload a video file. Selecting Video and clicking
Run sets BRITISH_FIGHT_VIDEO=<path> for the spawned fight subprocess so it
reads from the file instead of the saved camera config.

One feature runs at a time — exclusive on the cameras and the GPU. Use Q
in the feature window or the Stop button to return to the launcher.
"""

import json
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from dual_camera_viewer import CameraConfigPanel

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LAUNCHER_STATE_PATH = os.path.join(SCRIPT_DIR, "last_launcher_state.json")

FEATURES = [
    ("Weapon Detection",
     "dual_camera_weapon_detector.py",
     "YOLO-World detection of knives, scissors, hammers, and other school-safety classes."),
    ("Fight Detection",
     "dual_camera_fight_detector.py",
     "Pose-based detection of strikes, grapples and falls between people."),
    ("Person Tracker (OSNet ReID)",
     "dual_camera_tracker_osnet.py",
     "Cross-camera person re-identification with appearance embeddings."),
    ("Item Search (color + clothing)",
     "dual_camera_item_search.py",
     "Find a person by clothing item and colour. Asks for criteria after Run."),
    ("Entrance Gate (Face Recognition)",
     "entrance_gate.py",
     "Recognise known people, log entries to CSV, save snapshots."),
]
FIGHT_FEATURE_INDEX = 1


def _load_launcher_state():
    try:
        with open(LAUNCHER_STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def _save_launcher_state(state):
    try:
        with open(LAUNCHER_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError as e:
        print(f"[warn] Could not save launcher state: {e}")


class LauncherApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("School Safety Suite")
        self.root.resizable(False, False)
        self.proc = None
        self.proc_label = None
        self.selected = tk.IntVar(value=0)

        state = _load_launcher_state()
        self.fight_source = tk.StringVar(
            value=state.get("fight_source", "live"))
        self.fight_video_path = tk.StringVar(
            value=state.get("fight_video_path", ""))

        # ----- header -----
        tk.Label(self.root, text="School Safety Suite",
                 font=("Arial", 16, "bold"), pady=10
                 ).grid(row=0, column=0, sticky="w", padx=20)

        # ----- camera section: embed the config panel directly -----
        cam_section = tk.LabelFrame(self.root, text="Cameras",
                                     font=("Arial", 11, "bold"),
                                     padx=8, pady=4)
        cam_section.grid(row=1, column=0, padx=20, pady=(4, 8), sticky="ew")

        self.cam_panel = CameraConfigPanel(cam_section)
        self.cam_panel.frame.grid(row=0, column=0, padx=4, pady=4)

        # ----- feature radio buttons -----
        feat_section = tk.LabelFrame(self.root, text="Feature",
                                      font=("Arial", 11, "bold"),
                                      padx=12, pady=8)
        feat_section.grid(row=2, column=0, padx=20, pady=8, sticky="ew")

        for i, (name, _script, desc) in enumerate(FEATURES):
            tk.Radiobutton(feat_section, text=name,
                           variable=self.selected, value=i,
                           font=("Arial", 11, "bold"),
                           anchor="w"
                           ).grid(row=i * 2, column=0, sticky="w", pady=(4, 0))
            tk.Label(feat_section, text=desc, wraplength=540,
                     justify="left", font=("Arial", 9), fg="#555"
                     ).grid(row=i * 2 + 1, column=0,
                            sticky="w", padx=(24, 0), pady=(0, 4))

        # ----- fight-only source toggle (live cameras vs. uploaded video) -----
        self.fight_section = tk.LabelFrame(
            self.root, text="Fight Detection source",
            font=("Arial", 11, "bold"), padx=12, pady=8)
        self.fight_section.grid(row=3, column=0,
                                 padx=20, pady=(0, 8), sticky="ew")

        self.fight_live_rb = tk.Radiobutton(
            self.fight_section,
            text="Live cameras (use the camera config above)",
            variable=self.fight_source, value="live",
            font=("Arial", 10), anchor="w")
        self.fight_live_rb.grid(row=0, column=0, columnspan=3, sticky="w")

        self.fight_video_rb = tk.Radiobutton(
            self.fight_section, text="Video file:",
            variable=self.fight_source, value="video",
            font=("Arial", 10), anchor="w")
        self.fight_video_rb.grid(row=1, column=0, sticky="w")

        self.fight_video_entry = tk.Entry(
            self.fight_section, textvariable=self.fight_video_path, width=46)
        self.fight_video_entry.grid(row=1, column=1, padx=(4, 4), sticky="w")

        self.fight_browse_btn = tk.Button(
            self.fight_section, text="Browse...",
            command=self._browse_fight_video)
        self.fight_browse_btn.grid(row=1, column=2, sticky="w")

        # ----- run / stop -----
        action_frame = tk.Frame(self.root)
        action_frame.grid(row=4, column=0, padx=20, pady=(4, 14), sticky="ew")

        self.run_btn = tk.Button(action_frame, text="Run",
                                  command=self._launch,
                                  bg="#4CAF50", fg="white",
                                  padx=28, pady=10,
                                  font=("Arial", 13, "bold"))
        self.run_btn.grid(row=0, column=0, padx=(0, 8))

        self.stop_btn = tk.Button(action_frame, text="Stop",
                                   state="disabled",
                                   command=self._stop_proc,
                                   bg="#E53935", fg="white",
                                   padx=28, pady=10,
                                   font=("Arial", 13, "bold"))
        self.stop_btn.grid(row=0, column=1)

        self.status = tk.StringVar(value="Idle.")
        tk.Label(action_frame, textvariable=self.status,
                 font=("Arial", 10), fg="#333", anchor="w"
                 ).grid(row=0, column=2, sticky="w", padx=(16, 0))

        # Enable/disable the fight-source frame based on the selected feature.
        self.selected.trace_add("write", lambda *_: self._refresh_fight_state())
        self.fight_source.trace_add(
            "write", lambda *_: self._refresh_fight_state())
        self._refresh_fight_state()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ----- fight-source helpers -----

    def _browse_fight_video(self):
        path = filedialog.askopenfilename(
            title="Select a video file for Fight Detection",
            filetypes=[("Video files",
                        "*.mp4 *.avi *.mkv *.mov *.webm *.flv *.wmv *.m4v"),
                       ("All files", "*.*")],
        )
        if path:
            self.fight_video_path.set(path)
            # Picking a file implies the user wants video mode.
            self.fight_source.set("video")

    def _refresh_fight_state(self):
        is_fight = self.selected.get() == FIGHT_FEATURE_INDEX
        # Whole frame gray when not on Fight Detection.
        for w in (self.fight_live_rb, self.fight_video_rb):
            w.configure(state="normal" if is_fight else "disabled")
        # Path entry + browse only enabled when the user picked Video.
        path_state = ("normal"
                       if (is_fight and self.fight_source.get() == "video")
                       else "disabled")
        self.fight_video_entry.configure(state=path_state)
        self.fight_browse_btn.configure(state=path_state)

    # ----- subprocess management -----

    def _launch(self):
        if self.proc is not None and self.proc.poll() is None:
            return

        idx = self.selected.get()
        name, script, _desc = FEATURES[idx]
        env = os.environ.copy()
        env["BRITISH_NO_CONFIG"] = "1"

        # Fight Detection in video mode bypasses the camera-config check
        # because the video file replaces the camera streams entirely.
        is_fight_video = (idx == FIGHT_FEATURE_INDEX
                          and self.fight_source.get() == "video")

        if is_fight_video:
            video_path = self.fight_video_path.get().strip()
            if not video_path:
                messagebox.showerror(
                    "No video selected",
                    "Pick a video file (Browse...) before running.")
                return
            if not os.path.isfile(video_path):
                messagebox.showerror(
                    "Video not found",
                    f"The path doesn't exist:\n{video_path}")
                return
            env["BRITISH_FIGHT_VIDEO"] = video_path
        else:
            if not self.cam_panel.validate():
                messagebox.showerror(
                    "No camera enabled",
                    "Enable at least one camera before running.")
                return
            self.cam_panel.save()

        # Persist the launcher prefs (toggle + path) so they're remembered
        # across restarts.
        _save_launcher_state({
            "fight_source": self.fight_source.get(),
            "fight_video_path": self.fight_video_path.get(),
        })

        try:
            self.proc = subprocess.Popen(
                [sys.executable, os.path.join(SCRIPT_DIR, script)],
                env=env, cwd=SCRIPT_DIR,
            )
        except OSError as e:
            messagebox.showerror("Launch failed", str(e))
            return
        self.proc_label = name
        suffix = (f"  [video: {os.path.basename(env['BRITISH_FIGHT_VIDEO'])}]"
                  if is_fight_video else "")
        self.status.set(f"Running: {name}{suffix}  (PID {self.proc.pid})")
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.root.after(500, self._poll_proc)

    def _poll_proc(self):
        if self.proc is None:
            return
        rc = self.proc.poll()
        if rc is None:
            self.root.after(500, self._poll_proc)
            return
        finished = self.proc_label
        self.proc = None
        self.proc_label = None
        self.status.set(f"{finished} exited (code {rc}). Idle.")
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")

    def _stop_proc(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        self.status.set(f"Stopping {self.proc_label}...")
        try:
            self.proc.terminate()
        except OSError:
            pass

    def _on_close(self):
        if self.proc is not None and self.proc.poll() is None:
            if not messagebox.askyesno(
                    "Feature still running",
                    f"{self.proc_label} is still running.\n\nStop it and quit?"):
                return
            try:
                self.proc.terminate()
                self.proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    self.proc.kill()
                except OSError:
                    pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    LauncherApp().run()
