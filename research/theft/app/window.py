"""Gate 3: load a clip, watch the item get boxed, read the count and kind.

    python app/window.py

The one tkinter rule that is not negotiable, copied from
`../concealment-poc/scripts/gui.py` along with the reason: everything slow --
reading video, running a pose model, calling the network -- happens on a
background thread that only ever writes to a `queue.Queue`.  The tkinter
widgets are touched **only** from the main thread, inside `_poll_queue`.

What this window will not do
----------------------------
It shows **a moment and an item**.  It never attaches either to a person, and
it never totals anything across a visit (001-FR-012, SC-005).  There is no
basket, no running count, no "customer 3".  `tests/test_language.py` reads
every string in this file and fails the build if one of them names a person,
totals items, or accuses.

That is not decoration.  A window that lists what somebody is carrying is a
window that gets read as an accusation, and Principle V says the system reports
what it saw and a human decides.

When it cannot tell
-------------------
Quota spent, service unreachable, no key, crop too small: each says **which**,
in words, in the panel.  None of them renders as an empty box, because an empty
box reads as "the hand was empty" -- which is a claim, and a different one
(001-FR-013).
"""

from __future__ import annotations

import argparse
import queue
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402

from takevspay import hands, naming  # noqa: E402

# True of every clip this window could ever load, so it is written once, by
# hand, and never changes.  Copied from the sibling's FIXED_BANNER_TEXT, which
# explains why a banner like this is kept separate from anything measured: a
# hand-written number would quietly start lying the day something changed.
FIXED_BANNER_TEXT = (
    "Research prototype on research footage. It reports what it saw at one "
    "moment. It does not identify anyone, does not total anything, and must "
    "never be used to accuse anyone."
)

WINDOW_TITLE = "Take vs Pay - shelf events"
NO_CLIP_TEXT = "No clip loaded."
EMPTY_HAND_TEXT = "No item in a hand right now."
LOOKING_TEXT = "Item seen in a hand. Asking what it is..."

# The unavailable states.  Each says which one it is (001-FR-013).
NO_KEY_TEXT = "Identification unavailable - no API key set."
QUOTA_TEXT = "Identification unavailable - quota spent."
SERVICE_TEXT = "Identification unavailable - service unreachable."
TOO_SMALL_TEXT = "Crop too small to identify - {px} px across."
UNKNOWN_KIND_TEXT = "Kind: could not tell"
UNKNOWN_COUNT_TEXT = "How many: could not tell"

# Below this the crop is not worth a call.  docs/DATA_NOTES.md read the gate 1
# contact sheet and found nothing nameable under 30 px; asking anyway would
# spend quota to be told "unknown".
MIN_CROP_PX = 30

# Frames between pose runs.  The box is held between them.  The plan sets no
# performance goal -- this is a research viewer, not a player -- but running a
# pose model on all 3,600 frames of a two-minute clip makes it unwatchable.
EVERY_NTH_FRAME = 3

# Frames of no detection before the episode is considered over.
EPISODE_GAP = 12


def moment(frame_index: int, fps: float) -> str:
    """A frame number as a time, which is what a person can act on.

    MERL is 30 fps, measured -- see takevspay/merl.py.  The ReadMe's 15 fps
    does not describe the labels and does not describe this either.
    """
    seconds = frame_index / fps if fps else 0.0
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def panel_lines(state: dict) -> list[str]:
    """Everything the side panel says, as plain strings.

    Built here rather than inside the widget code so `tests/test_language.py`
    can read every line this window is capable of showing without opening a
    window.
    """
    if state.get("no_clip"):
        return [NO_CLIP_TEXT]
    if not state.get("item"):
        return [EMPTY_HAND_TEXT]

    lines = [f"Item seen in a hand, {state['moment']}"]
    trouble = state.get("unavailable")
    if trouble:
        lines.append(trouble)
        return lines
    if state.get("pending"):
        lines.append(LOOKING_TEXT)
        return lines

    kind = state.get("kind")
    count = state.get("count")
    lines.append(f"Kind: {kind}" if kind else UNKNOWN_KIND_TEXT)
    lines.append(f"How many: {count}" if count is not None
                 else UNKNOWN_COUNT_TEXT)
    lines.append(f"Crop: {state.get('crop_px', '?')} px across")
    return lines


def all_strings() -> list[str]:
    """Every fixed string this window can show, **except the banner**.

    The banner is held out because it is the one string whose job is to name
    these things in order to deny them -- "does not identify anyone, does not
    total anything".  Scanning it for the words it exists to disclaim would
    fail the test for saying the right thing.  It gets its own checks in
    `tests/test_language.py`.
    """
    return [
        WINDOW_TITLE, NO_CLIP_TEXT, EMPTY_HAND_TEXT,
        LOOKING_TEXT, NO_KEY_TEXT, QUOTA_TEXT, SERVICE_TEXT,
        TOO_SMALL_TEXT, UNKNOWN_KIND_TEXT, UNKNOWN_COUNT_TEXT,
        "Item seen in a hand, 0:34", "Kind: crisps", "How many: 2",
        "Crop: 48 px across", "Open clip", "Play", "Pause",
    ]


class Worker(threading.Thread):
    """Decoding, pose, detection and the one network call.

    Writes only to the queue.  Never touches a widget -- that is the rule the
    sibling's gui.py states in its own docstring and the reason this class
    exists at all.
    """

    def __init__(self, video: Path, out: queue.Queue, namer, products):
        super().__init__(daemon=True)
        self.video = video
        self.out = out
        self.namer = namer
        self.products = products
        self.stop_flag = threading.Event()

    def run(self) -> None:  # pragma: no cover - needs video and models
        try:
            self._work()
        except Exception as exc:  # a worker that dies silently is worse
            self.out.put(("error", f"{type(exc).__name__}: {exc}"))

    def _work(self) -> None:  # pragma: no cover - needs video and models
        pose = hands.open_pose_model()
        detect = hands.open_detect_model()
        capture = cv2.VideoCapture(str(self.video))
        if not capture.isOpened():
            self.out.put(("error", f"could not open {self.video}"))
            return
        fps = capture.get(cv2.CAP_PROP_FPS) or 30.0

        index = 0
        box = None
        since_seen = EPISODE_GAP
        episode_answer: dict | None = None

        while not self.stop_flag.is_set():
            ok, image = capture.read()
            if not ok:
                break
            index += 1

            if index % EVERY_NTH_FRAME == 0:
                people = hands.poses_in(pose, image)
                found = None
                if people:
                    person = max(people, key=lambda p: p.shoulder_px)
                    hand, _ = hands.reaching_hand(person)
                    centre = person.hand_centre(hand)
                    found = hands.item_in_hand(detect, image, centre,
                                               person.shoulder_px)
                if found is not None:
                    new_episode = since_seen >= EPISODE_GAP
                    since_seen = 0
                    box = found[0]
                    if new_episode:
                        # Once per episode, not per frame.  The answer is held
                        # on screen for the whole episode (research.md 4).
                        episode_answer = self._name(image, box, index, fps)
                        self.out.put(("episode", episode_answer))
                else:
                    since_seen += EVERY_NTH_FRAME
                    if since_seen >= EPISODE_GAP:
                        box, episode_answer = None, None
                        self.out.put(("episode", None))

            self.out.put(("frame", index, image, box, moment(index, fps)))

        capture.release()
        self.out.put(("done", index))

    def _name(self, image, box, index, fps) -> dict:  # pragma: no cover
        """Ask once.  Every failure names itself rather than going blank."""
        crop_px = box[2] - box[0]
        state = {
            "item": True,
            "moment": moment(index, fps),
            "crop_px": crop_px,
            "kind": None,
            "count": None,
            "pending": False,
        }
        if crop_px < MIN_CROP_PX:
            state["unavailable"] = TOO_SMALL_TEXT.format(px=crop_px)
            return state
        patch = hands.cut(image, box)
        ok, encoded = cv2.imencode(".png", patch)
        if not ok:
            state["unavailable"] = SERVICE_TEXT
            return state
        try:
            answer = self.namer.identify(encoded.tobytes(), with_list=True)
        except naming.QuotaExhausted:
            state["unavailable"] = QUOTA_TEXT
            return state
        except naming.WouldCallNetwork:
            state["unavailable"] = SERVICE_TEXT
            return state
        except RuntimeError as exc:
            state["unavailable"] = (NO_KEY_TEXT if "GEMINI_API_KEY" in str(exc)
                                    else SERVICE_TEXT)
            return state
        except Exception:
            # Anything else is the service, as far as a viewer is concerned.
            state["unavailable"] = SERVICE_TEXT
            return state
        state["kind"] = naming.fold_to_list(answer.kind, self.products)
        state["count"] = answer.count
        return state


class Window:  # pragma: no cover - a window needs a screen
    """The main thread.  The only place a widget is touched."""

    def __init__(self, root, model: str, cache: Path, products):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.root = root
        self.model = model
        self.cache = cache
        self.products = products
        self.queue: queue.Queue = queue.Queue()
        self.worker: Worker | None = None
        self.state: dict = {"no_clip": True}
        self.playing = True

        root.title(WINDOW_TITLE)

        banner = ttk.Label(root, text=FIXED_BANNER_TEXT, wraplength=900,
                           justify="left", padding=8)
        banner.grid(row=0, column=0, columnspan=2, sticky="ew")

        self.canvas = tk.Canvas(root, width=640, height=480, bg="#111")
        self.canvas.grid(row=1, column=0, padx=8, pady=8)

        side = ttk.Frame(root, padding=8)
        side.grid(row=1, column=1, sticky="nw")
        self.panel = ttk.Label(side, text=NO_CLIP_TEXT, wraplength=260,
                               justify="left")
        self.panel.grid(row=0, column=0, sticky="nw")

        buttons = ttk.Frame(root, padding=8)
        buttons.grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Button(buttons, text="Open clip",
                   command=self.open_clip).grid(row=0, column=0)
        self.play_button = ttk.Button(buttons, text="Pause",
                                      command=self.toggle)
        self.play_button.grid(row=0, column=1, padx=6)
        self.status = ttk.Label(buttons, text="")
        self.status.grid(row=0, column=2, padx=12)

        self._photo = None
        self.root.after(50, self._poll_queue)

    def open_clip(self) -> None:
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Open a clip",
            filetypes=[("Video", "*.mp4 *.avi *.mov *.mkv"), ("All", "*.*")],
        )
        if not path:
            return
        if self.worker is not None:
            self.worker.stop_flag.set()
        namer = naming.Namer(model=self.model, cache_dir=self.cache,
                             products=self.products)
        self.state = {"no_clip": False}
        self.worker = Worker(Path(path), self.queue, namer, self.products)
        self.worker.start()

    def toggle(self) -> None:
        self.playing = not self.playing
        self.play_button.configure(text="Pause" if self.playing else "Play")

    def _poll_queue(self) -> None:
        """The one place widgets are touched.  Copied rule, copied reason."""
        try:
            while True:
                message = self.queue.get_nowait()
                self._handle(message)
        except queue.Empty:
            pass
        self.root.after(33, self._poll_queue)

    def _handle(self, message) -> None:
        kind = message[0]
        if kind == "frame":
            if self.playing:
                self._show(message[2], message[3])
                if not self.state.get("item"):
                    self.state["moment"] = message[4]
        elif kind == "episode":
            self.state = ({"no_clip": False} if message[1] is None
                          else dict(message[1]))
        elif kind == "error":
            self.status.configure(text=message[1])
        elif kind == "done":
            self.status.configure(text=f"end of clip ({message[1]} frames)")
        self.panel.configure(text="\n".join(panel_lines(self.state)))

    def _show(self, image, box) -> None:
        from PIL import Image, ImageTk

        shown = image.copy()
        if box is not None:
            cv2.rectangle(shown, (box[0], box[1]), (box[2], box[3]),
                          (60, 220, 60), 2)
        height, width = shown.shape[:2]
        scale = min(640 / width, 480 / height)
        shown = cv2.resize(shown, (int(width * scale), int(height * scale)))
        rgb = cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)
        self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)


def main() -> int:  # pragma: no cover - a window needs a screen
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=naming.DEFAULT_MODEL)
    parser.add_argument("--cache", type=Path, default=naming.CACHE_DIR)
    args = parser.parse_args()

    from tools.label import PRODUCT_LIST

    import tkinter as tk

    root = tk.Tk()
    Window(root, args.model, args.cache, PRODUCT_LIST)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
