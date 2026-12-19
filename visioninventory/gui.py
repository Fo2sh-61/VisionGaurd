"""Count by example — a small window to try it yourself.

  countgd_env\\Scripts\\python.exe gui.py        (or double-click "Count by example.bat")

1. Open a photo (or a video: it takes the first frame).
2. Drag a box around ONE object you want counted. More boxes = more examples.
3. Optional: "Area" tool — click corners, right-click to close. Only objects
   whose centre is inside are counted.
4. Optional: type the true count to see the error.
5. Press Count.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from vcount import VisualCounter, draw  # noqa: E402

COLORS = {"pos": "#2f8cff", "neg": "#ff3b3b", "roi": "#ffc400", "det": "#22d34a"}
MODELS = {
    "CountGD (accurate, ~0.6 s)": "countgd",
    "YOLOE (fast, ~0.05 s)": "yoloe",
}


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Count by example")
        root.geometry("1400x900")
        self.img = None          # BGR, full size
        self.scale = 1.0
        self.pos, self.neg, self.roi = [], [], []
        self.result = None
        self.counters = {}       # loaded models, kept for reuse
        self.busy = False
        self.drag = None

        side = ttk.Frame(root, padding=10)
        side.pack(side="left", fill="y")
        ttk.Button(side, text="Open photo / video…", command=self.open).pack(fill="x")

        ttk.Label(side, text="\nDraw:").pack(anchor="w")
        self.tool = tk.StringVar(value="pos")
        for val, txt in (("pos", "Example (count these)"), ("neg", "Don't count (YOLOE only)"),
                         ("roi", "Area — click corners, right-click to close")):
            ttk.Radiobutton(side, text=txt, value=val, variable=self.tool).pack(anchor="w")
        row = ttk.Frame(side); row.pack(fill="x", pady=4)
        ttk.Button(row, text="Undo last", command=self.undo).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Clear all", command=self.clear).pack(side="left", expand=True, fill="x")

        ttk.Label(side, text="\nModel:").pack(anchor="w")
        self.model = tk.StringVar(value=list(MODELS)[0])
        cb = ttk.Combobox(side, textvariable=self.model, values=list(MODELS), state="readonly", width=28)
        cb.pack(fill="x")
        cb.bind("<<ComboboxSelected>>", lambda e: self.model_changed())

        self.thr_label = ttk.Label(side, text="")
        self.thr_label.pack(anchor="w", pady=(10, 0))
        self.thr = tk.DoubleVar()
        self.thr_scale = ttk.Scale(side, from_=0.05, to=0.9, variable=self.thr,
                                   command=lambda v: self.thr_text())
        self.thr_scale.pack(fill="x")
        self.thr_hint = ttk.Label(side, text="", foreground="#666", wraplength=240)
        self.thr_hint.pack(anchor="w")

        ttk.Label(side, text="\nTrue count (optional):").pack(anchor="w")
        self.truth = tk.StringVar()
        ttk.Entry(side, textvariable=self.truth, width=10).pack(anchor="w")

        self.count_btn = ttk.Button(side, text="COUNT", command=self.run)
        self.count_btn.pack(fill="x", pady=(16, 4), ipady=8)
        ttk.Button(side, text="Save result picture…", command=self.save).pack(fill="x")

        self.big = ttk.Label(side, text="–", font=("Segoe UI", 40, "bold"))
        self.big.pack(pady=(20, 0))
        self.info = ttk.Label(side, text="Open a photo to start.", wraplength=260, justify="left")
        self.info.pack(anchor="w")

        self.canvas = tk.Canvas(root, bg="#222", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Button-3>", self.close_roi)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.model_changed()

    # ---------- settings ----------
    def kind(self):
        return MODELS[self.model.get()]

    def model_changed(self):
        if self.kind() == "countgd":
            self.thr.set(0.23)
            self.thr_hint.config(text="Score a box needs to count. 0.23 is the authors' default. "
                                      "Lower = more boxes.")
        else:
            self.thr.set(0.30)
            self.thr_hint.config(text="Fraction of the score your example itself got. 0.30 tested "
                                      "best. Lower = more boxes.")
        self.thr_text()

    def thr_text(self):
        name = "Threshold" if self.kind() == "countgd" else "Sensitivity (relative)"
        self.thr_label.config(text=f"{name}: {self.thr.get():.2f}")

    # ---------- image ----------
    def open(self):
        path = filedialog.askopenfilename(
            initialdir=HERE / "testset",
            filetypes=[("Images and videos", "*.jpg *.jpeg *.png *.bmp *.mp4 *.avi *.mkv *.mov"),
                       ("All files", "*.*")])
        if not path:
            return
        img = cv2.imread(path)
        if img is None:  # maybe a video
            cap = cv2.VideoCapture(path)
            ok, img = cap.read()
            cap.release()
            if not ok:
                messagebox.showerror("Cannot open", f"Could not read an image or video frame from\n{path}")
                return
        self.img, self.path = img, Path(path)
        self.clear()
        self.info.config(text=f"{self.path.name}  ({img.shape[1]}×{img.shape[0]})\n"
                              "Now drag a box around one object.")

    def clear(self):
        self.pos, self.neg, self.roi, self.result = [], [], [], None
        self.big.config(text="–")
        self.redraw()

    def undo(self):
        t = self.tool.get()
        lst = {"pos": self.pos, "neg": self.neg, "roi": self.roi}[t]
        if lst:
            lst.pop()
        self.result = None
        self.redraw()

    def redraw(self):
        c = self.canvas
        c.delete("all")
        if self.img is None:
            return
        cw, ch = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        h, w = self.img.shape[:2]
        self.scale = min(cw / w, ch / h)
        shown = self.img
        if self.result is not None:
            shown = draw(self.img, self.result)
        rgb = cv2.cvtColor(cv2.resize(shown, (int(w * self.scale), int(h * self.scale))), cv2.COLOR_BGR2RGB)
        self.tkimg = ImageTk.PhotoImage(Image.fromarray(rgb))
        c.create_image(0, 0, anchor="nw", image=self.tkimg)
        s = self.scale
        for b in self.pos:
            c.create_rectangle(b[0] * s, b[1] * s, b[2] * s, b[3] * s, outline=COLORS["pos"], width=3)
        for b in self.neg:
            c.create_rectangle(b[0] * s, b[1] * s, b[2] * s, b[3] * s, outline=COLORS["neg"], width=3)
        if self.roi:
            pts = [v * s for p in self.roi for v in p]
            if len(self.roi) > 1:
                c.create_line(*pts, *(pts[:2] if self.roi_closed() else []), fill=COLORS["roi"], width=2)
            for x, y in self.roi:
                c.create_oval(x * s - 3, y * s - 3, x * s + 3, y * s + 3, fill=COLORS["roi"], outline="")

    def roi_closed(self):
        return getattr(self, "_roi_closed", False)

    # ---------- mouse ----------
    def to_img(self, e):
        return e.x / self.scale, e.y / self.scale

    def press(self, e):
        if self.img is None or self.busy:
            return
        if self.tool.get() == "roi":
            if self.roi_closed():
                self.roi, self._roi_closed = [], False
            self.roi.append(self.to_img(e))
            self.result = None
            self.redraw()
            return
        self.drag = (e.x, e.y)
        self.rect = self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline=COLORS[self.tool.get()],
                                                 width=2, dash=(4, 2))

    def motion(self, e):
        if self.drag:
            self.canvas.coords(self.rect, *self.drag, e.x, e.y)

    def release(self, e):
        if not self.drag:
            return
        x0, y0 = self.drag
        self.drag = None
        if abs(e.x - x0) < 4 or abs(e.y - y0) < 4:
            self.redraw()
            return
        s = self.scale
        box = (min(x0, e.x) / s, min(y0, e.y) / s, max(x0, e.x) / s, max(y0, e.y) / s)
        (self.pos if self.tool.get() == "pos" else self.neg).append(box)
        self.result = None
        self.redraw()

    def close_roi(self, e):
        if len(self.roi) >= 3:
            self._roi_closed = True
            self.redraw()

    # ---------- counting ----------
    def get_counter(self, kind):
        if kind not in self.counters:
            if kind == "countgd":
                from countgd_backend import CountGDCounter
                self.counters[kind] = CountGDCounter()
            else:
                self.counters[kind] = VisualCounter(HERE / "models" / "yoloe-11l-seg.pt", imgsz=1024)
        return self.counters[kind]

    def run(self):
        if self.img is None:
            return messagebox.showinfo("No photo", "Open a photo first.")
        if not self.pos:
            return messagebox.showinfo("No example", "Drag a box around one object you want counted.")
        if self.roi and not self.roi_closed():
            if len(self.roi) >= 3:
                self._roi_closed = True
            else:
                return messagebox.showinfo("Area", "The area needs at least 3 corners, or clear it.")
        kind, thr = self.kind(), round(self.thr.get(), 3)
        self.busy = True
        self.count_btn.config(state="disabled")
        loading = kind not in self.counters
        self.info.config(text=("Loading model (first time only, ~10–30 s)…" if loading else "Counting…"))
        threading.Thread(target=self._work, args=(kind, thr), daemon=True).start()

    def _work(self, kind, thr):
        try:
            c = self.get_counter(kind)
            roi = np.array(self.roi, np.float32) if self.roi else None
            negs = self.neg if kind == "yoloe" else []
            t0 = time.perf_counter()
            c.set_reference(self.img, self.pos, negs)
            if kind == "countgd":
                r = c.count(self.img, conf=thr, roi=roi)
            else:
                r = c.count(self.img, roi=roi, rel=thr)
            total = (time.perf_counter() - t0) * 1000
            self.root.after(0, self._done, kind, r, total, None)
        except Exception as ex:  # shown to the user, never swallowed
            self.root.after(0, self._done, kind, None, 0, ex)

    def _done(self, kind, r, total_ms, err):
        self.busy = False
        self.count_btn.config(state="normal")
        if err is not None:
            self.info.config(text=f"Failed: {err}")
            messagebox.showerror("Counting failed", str(err))
            return
        self.result = r
        self.big.config(text=str(r.count))
        lines = [f"Model: {kind}", f"Model time: {r.inference_ms:.0f} ms (total {total_ms:.0f} ms)",
                 f"Threshold used: {r.extra.get('threshold')}"]
        if r.dropped_outside_roi:
            lines.append(f"Outside the area (not counted): {r.dropped_outside_roi}")
        if r.dropped_negative:
            lines.append(f"Matched a don't-count example: {r.dropped_negative}")
        if kind == "countgd" and self.neg:
            lines.append(f"Note: CountGD cannot use don't-count boxes; {len(self.neg)} ignored.")
        t = self.truth.get().strip()
        if t.isdigit() and int(t) > 0:
            tv = int(t)
            lines.append(f"True count {tv} → error {r.count - tv:+d}, accuracy "
                         f"{max(0.0, 1 - abs(r.count - tv) / tv):.0%}")
        self.info.config(text="\n".join(lines))
        self.redraw()

    def save(self):
        if self.result is None:
            return messagebox.showinfo("Nothing yet", "Press Count first.")
        out = HERE / "results"
        out.mkdir(exist_ok=True)
        stem = f"{self.path.stem}_{self.kind()}_{time.strftime('%H%M%S')}"
        cv2.imwrite(str(out / f"{stem}.jpg"), draw(self.img, self.result, self.pos, self.neg,
                                                    np.array(self.roi, np.float32) if self.roi else None))
        (out / f"{stem}.json").write_text(json.dumps({
            "source": str(self.path), "model": self.kind(), "examples": self.pos, "negatives": self.neg,
            "area": self.roi, "true_count": self.truth.get() or None, **self.result.to_dict()}, indent=2))
        self.info.config(text=self.info.cget("text") + f"\nSaved results\\{stem}.jpg")


def selftest():
    """Headless check: both models count a test photo through the same code the window uses."""
    img = cv2.imread(str(HERE / "testset" / "fruit_boxes.jpg"))
    ex = [(0, 870, 954, 1133)]
    from countgd_backend import CountGDCounter
    for name, c, kw in (("countgd", CountGDCounter(), {"conf": 0.23}),
                        ("yoloe", VisualCounter(HERE / "models" / "yoloe-11l-seg.pt", imgsz=1024), {"rel": 0.3})):
        c.set_reference(img, ex)
        r = c.count(img, **kw)
        print(f"{name}: count {r.count} (truth 19), {r.inference_ms:.0f} ms")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        root = tk.Tk()
        App(root)
        root.mainloop()
