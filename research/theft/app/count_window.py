"""Load a shop clip, follow each person, and show what is solid about them.

    python app/count_window.py --clip path/to/clip.mp4

What this window shows, and how much each part is worth
------------------------------------------------------
**Tracking: solid.** Each person gets a number and keeps it. Measured on a
real shop clip at 768x432: IDs held for 202 and 200 of 219 frames, no switches.
That is the part worth looking at.

**Reach counting: shown, but not trustworthy on low-resolution footage.** The
panel says so itself rather than presenting a number as a result. Measured on
the same clip against two hand-read reaches, the counter found either 2 real
plus 4 false, or 1 real plus 1 false, depending on a threshold that was itself
fitted to those same two events. The constitution's rule -- thresholds are
chosen away from the test set -- means the honest reading of that number is
"unverified", and the window prints exactly that.

It becomes trustworthy when the footage has enough pixels on the person:
shoulders at or above 50 px, which puts a held item over the 30 px floor from
docs/DATA_NOTES.md. Then the event that raises the count changes from "a wrist
crossed a line" to "an item appeared in a hand", and this file barely changes.

The threading rule, copied along with its reason
------------------------------------------------
Everything slow -- decoding, the pose model, the tracker -- runs on a
background thread that only ever writes to a `queue.Queue`. Widgets are
touched only from the main thread, inside `_poll_queue`. Same rule as
`app/window.py` and the sibling's `scripts/gui.py`, for the same reason.

What it will not do
-------------------
It reports what it saw. It does not decide what any of it meant, and it never
says anything about a person beyond a number to tell them apart with.
"""

from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from takevspay.people import ReachCounter, Zone, load_zones  # noqa: E402

WINDOW_TITLE = "Take vs Pay - who reached for what"

BANNER = (
    "Research prototype on research footage. It reports what it saw. It does "
    "not identify anyone, and must never be used to accuse anyone."
)

# Said on screen, permanently, next to the counts.  A number with no stated
# confidence gets read as a measurement, and this one is not.
UNVERIFIED = (
    "Reach counts are UNVERIFIED on low-resolution footage. Measured against "
    "hand-read reaches on a 768x432 clip, this counter produced 4 false "
    "reaches for every 2 real ones. Tracking is reliable; the counts are not."
)

NO_CLIP_TEXT = "No clip loaded."

# Wrist distance from the person's box centre, over box height, above which an
# arm counts as extended.
#
# **Fitted, not measured**, and only to two events -- see the module docstring.
# Normalised by box height rather than shoulder width on purpose: shoulder
# width on this footage swings 2.4x between the 10th and 90th percentile (22 px
# to 53 px), which made the shoulder-normalised version of this feature point
# the wrong way -- lower during real reaches than outside them.
EXTENDED_RATIO = 0.27

COCO_WRISTS = (9, 10)
KEYPOINT_CONF = 0.3

POSE_WEIGHTS = "../concealment-poc/yolo11m-pose.pt"

# Drawn once by hand for a fixed camera.  Point the camera elsewhere and these
# are silently wrong, which is the one assumption worth saying out loud.
DEFAULT_ZONES = [
    {"name": "gondola", "box": [200, 110, 470, 410]},
    {"name": "candy_rack", "box": [565, 30, 768, 340]},
    {"name": "back_cooler", "box": [380, 0, 565, 130]},
]

COLOURS = [
    (80, 220, 100), (240, 170, 60), (90, 170, 250), (220, 110, 220),
    (100, 220, 220), (250, 120, 120),
]


def colour_for(person: int) -> tuple[int, int, int]:
    return COLOURS[person % len(COLOURS)]


def panel_lines(totals: dict[int, int], frame: int, fps: float) -> list[str]:
    """Everything the side panel says.

    Built as plain strings so it can be checked without opening a window, the
    same way `app/window.py` does it.
    """
    if not totals:
        return ["Nobody tracked yet."]
    seconds = frame / fps if fps else 0.0
    lines = [f"At {int(seconds) // 60}:{int(seconds) % 60:02d}", ""]
    for person, count in totals.items():
        word = "reach" if count == 1 else "reaches"
        lines.append(f"Person {person} - {count} {word}")
    return lines


class Worker(threading.Thread):
    """Decode, track, count.  Writes only to the queue."""

    def __init__(self, video: Path, zones: list[Zone], out: queue.Queue,
                 every: int = 1, ratio: float = EXTENDED_RATIO):
        super().__init__(daemon=True)
        self.video = video
        self.zones = zones
        self.out = out
        self.every = every
        self.ratio = ratio
        self.stop_flag = threading.Event()

    def run(self) -> None:  # pragma: no cover - needs a video and a model
        try:
            self._work()
        except Exception as exc:
            self.out.put(("error", f"{type(exc).__name__}: {exc}"))

    def _work(self) -> None:  # pragma: no cover - needs a video and a model
        from ultralytics import YOLO

        # A fresh model per clip, deliberately.  `persist=True` keeps tracker
        # state inside the model object, so reusing one across clips carries
        # the previous clip's tracks over and person numbers climb forever.
        # Found by running three passes in a row and watching the first
        # person's id go 1, then 13, then 25.
        model = YOLO(POSE_WEIGHTS)
        counter = ReachCounter(self.zones)

        capture = cv2.VideoCapture(str(self.video))
        if not capture.isOpened():
            self.out.put(("error", f"could not open {self.video}"))
            return
        fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
        frame = 0

        while not self.stop_flag.is_set():
            ok, image = capture.read()
            if not ok:
                break
            frame += 1
            if frame % self.every:
                continue

            result = model.track(image, persist=True, conf=0.3, verbose=False,
                                 tracker="bytetrack.yaml")[0]
            drawn = []
            if (result.boxes is not None and result.boxes.id is not None
                    and result.keypoints is not None):
                ids = [int(i) for i in result.boxes.id.cpu().numpy()]
                boxes = result.boxes.xyxy.cpu().numpy()
                kps = result.keypoints.data.cpu().numpy()
                for person, box, kp in zip(ids, boxes, kps):
                    height = float(box[3] - box[1])
                    if height <= 1:
                        continue
                    cx = (box[0] + box[2]) / 2.0
                    cy = (box[1] + box[3]) / 2.0
                    wrists = []
                    reach_ratio = 0.0
                    for k in COCO_WRISTS:
                        if kp[k][2] >= KEYPOINT_CONF:
                            point = (float(kp[k][0]), float(kp[k][1]))
                            wrists.append(point)
                            reach_ratio = max(reach_ratio, float(
                                np.hypot(point[0] - cx, point[1] - cy)
                            ) / height)
                    counter.update(frame, person, wrists,
                                   extended=reach_ratio >= self.ratio)
                    drawn.append((person, [int(v) for v in box], wrists))
                counter.retire(frame, fps)

            self.out.put(("frame", frame, image, drawn,
                          counter.totals(), fps))

        capture.release()
        self.out.put(("done", frame))


def draw(image, drawn, zones: list[Zone]):
    """Zones, person boxes, numbers and wrists.  Pure, so it can be tested."""
    vis = image.copy()
    for zone in zones:
        x0, y0, x1, y1 = zone.box
        cv2.rectangle(vis, (x0, y0), (x1, y1), (70, 70, 200), 1)
        cv2.putText(vis, zone.name, (x0 + 4, y0 + 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (70, 70, 200), 1,
                    cv2.LINE_AA)
    for person, box, wrists in drawn:
        colour = colour_for(person)
        cv2.rectangle(vis, (box[0], box[1]), (box[2], box[3]), colour, 2)
        cv2.putText(vis, f"person {person}", (box[0], max(12, box[1] - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 2, cv2.LINE_AA)
        for wx, wy in wrists:
            cv2.circle(vis, (int(wx), int(wy)), 4, colour, -1)
    return vis


class Window:  # pragma: no cover - a window needs a screen
    """The main thread.  The only place a widget is touched."""

    def __init__(self, root, zones: list[Zone], clip: Path | None = None):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.root = root
        self.zones = zones
        self.queue: queue.Queue = queue.Queue()
        self.worker: Worker | None = None
        self.totals: dict[int, int] = {}
        self.playing = True
        self._photo = None

        root.title(WINDOW_TITLE)
        ttk.Label(root, text=BANNER, wraplength=940, justify="left",
                  padding=8).grid(row=0, column=0, columnspan=2, sticky="ew")

        self.canvas = tk.Canvas(root, width=768, height=432, bg="#111")
        self.canvas.grid(row=1, column=0, padx=8, pady=8)

        side = ttk.Frame(root, padding=8)
        side.grid(row=1, column=1, sticky="nw")
        self.panel = ttk.Label(side, text=NO_CLIP_TEXT, wraplength=240,
                               justify="left", font=("Segoe UI", 11))
        self.panel.grid(row=0, column=0, sticky="nw")
        ttk.Label(side, text=UNVERIFIED, wraplength=240, justify="left",
                  foreground="#a33", font=("Segoe UI", 8)).grid(
                      row=1, column=0, sticky="nw", pady=(14, 0))

        buttons = ttk.Frame(root, padding=8)
        buttons.grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Button(buttons, text="Open clip",
                   command=self.open_clip).grid(row=0, column=0)
        self.play_button = ttk.Button(buttons, text="Pause",
                                      command=self.toggle)
        self.play_button.grid(row=0, column=1, padx=6)
        self.status = ttk.Label(buttons, text="")
        self.status.grid(row=0, column=2, padx=12)

        self.root.after(30, self._poll_queue)
        if clip is not None:
            self.start(clip)

    def open_clip(self) -> None:
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Open a clip",
            filetypes=[("Video", "*.mp4 *.avi *.mov *.mkv"), ("All", "*.*")])
        if path:
            self.start(Path(path))

    def start(self, clip: Path) -> None:
        if self.worker is not None:
            self.worker.stop_flag.set()
        self.totals = {}
        self.status.configure(text=clip.name)
        self.worker = Worker(clip, self.zones, self.queue)
        self.worker.start()

    def toggle(self) -> None:
        self.playing = not self.playing
        self.play_button.configure(text="Pause" if self.playing else "Play")

    def _poll_queue(self) -> None:
        try:
            while True:
                self._handle(self.queue.get_nowait())
        except queue.Empty:
            pass
        self.root.after(30, self._poll_queue)

    def _handle(self, message) -> None:
        kind = message[0]
        if kind == "frame":
            _, frame, image, drawn, totals, fps = message
            self.totals = totals
            if self.playing:
                self._show(draw(image, drawn, self.zones))
            self.panel.configure(
                text="\n".join(panel_lines(totals, frame, fps)))
        elif kind == "error":
            self.status.configure(text=message[1])
        elif kind == "done":
            self.status.configure(text=f"end of clip ({message[1]} frames)")

    def _show(self, image) -> None:
        from PIL import Image, ImageTk

        height, width = image.shape[:2]
        scale = min(768 / width, 432 / height)
        shown = cv2.resize(image, (int(width * scale), int(height * scale)))
        rgb = cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)
        self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)


def main() -> int:  # pragma: no cover - a window needs a screen
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clip", type=Path)
    parser.add_argument("--zones", type=Path,
                        help="JSON list of {name, box}; defaults to the "
                             "zones drawn for the Getty demo clip")
    args = parser.parse_args()

    records = DEFAULT_ZONES
    if args.zones and args.zones.exists():
        records = json.loads(args.zones.read_text(encoding="utf-8"))
    zones = load_zones(records)

    import tkinter as tk

    root = tk.Tk()
    Window(root, zones, args.clip)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
