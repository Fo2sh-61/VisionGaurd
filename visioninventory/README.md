# Visual counting — proof of concept

Question this answers: **can you draw a box around one object and get a reliable
count of the others like it, with no class names and no training?**

Standalone. Nothing in `E:\VisionGuard` is touched or imported.

## How it works

YOLOE (Ultralytics) with **visual prompts**. Your example box is turned into an
embedding once; every picture after that is a normal fast YOLO pass against it.
Several examples are averaged into one. "Do-not-count" examples become a second
class that competes with the target, and anything assigned to it is dropped.
An optional area polygon keeps only detections whose box centre is inside.

## Setup (once)

Packages are already on this PC (ultralytics 8.4.127, torch with CUDA, OpenCV).
On another machine: `pip install ultralytics opencv-python`.

Put the model here — **yoloe-11l-seg.pt, 71 MB**, official Ultralytics release
(not the `-pf` file; that one cannot take prompts):

```
https://github.com/ultralytics/assets/releases/download/v8.3.0/yoloe-11l-seg.pt
→ E:\VisionInventory\models\yoloe-11l-seg.pt
```

Until it is there, both scripts stop with "Model file missing".

## Measure it (the real answer)

```powershell
cd E:\VisionInventory
python evaluate.py --conf 0.15 0.25 0.35
```

Runs every example box **alone**, then all together, on 5 tests in
`testset/truth.json` (public photos, sources in `testset/SOURCES.txt`):

| Photo | True count | What it tests |
|---|---|---|
| fruit_boxes | 19 | stacked trays, two different prints of the same tray |
| crates (red) | 6 | same crate shape in red/yellow/green: count only red |
| crates (yellow) | 2 | same, yellow |
| crates (blue, left stack) | 8 | tight stack, area polygon |
| rice_sacks (left area) | 14 ±1 | overlapping sacks, yellow and white mixed |

Counts were made by eye by Claude; check them before trusting the score.
Output: `results/eval/results.csv`, `summary.json`, and a picture per run with
every box drawn and the error printed on it.

Two numbers decide "reliable or not":
- **accuracy** — how close the count is to the truth;
- **spread** — how much the count changes when you pick a *different* example
  object. A big spread means the answer depends on luck of the click.

## Result, 21 Nov 2026 (RTX 2080, yoloe-11l-seg, 1024 px, ~55 ms per picture)

Threshold = 0.3 × the example's own score (the default). One example drawn:

| Test | Truth | Counts (one per example tried) | All examples together |
|---|---|---|---|
| Fruit trays | 19 | 15, 20, 17 | 18 |
| Red crates | 6 | 9, 11 | 15 |
| Red crates + yellow/green as do-not-count | 6 | 8, 10 | 14 |
| Yellow crates (red/green as do-not-count) | 2 | 1 | — |
| Blue crates, one stack | 8 | 9, 7 | 11 |
| Rice sacks, mixed colours | 14 | 11, **3**, 11 | 13 |

Average accuracy from one example is about 64 %, and the worst run is 17 %. No
run was within 5 %. **Not reliable enough for an inventory number yet.**

What was learned:
- **A fixed threshold cannot work.** The model scored blue crates 0.05–0.2 and
  trays 0.5+. At a fixed 0.25 the blue crates counted 0 of 8. Measuring the
  example's own score fixed that (8 → 9 and 7).
- **The answer depends on which object you click.** On rice, a white sack as the
  example found 3 of 14; a yellow sack found 11.
- **Same shape, different colour leaks in.** Red-crate counts include yellow and
  green crates. Drawing those as "do not count" barely helped.
- **Half-objects get counted.** The model sometimes boxes half a crate as well as
  the whole crate. A "drop boxes inside bigger boxes" filter exists
  (`count(..., contain=0.8)`) but is off: it also removed real stacked trays.
- These thresholds were picked on the same 6 tests they are scored on, so the
  numbers above are, if anything, optimistic.

## CountGD vs YOLOE (same 6 tests, same example boxes, 21 Nov 2026)

CountGD (MIT code, `checkpoint_fsc147_best.pth`), threshold 0.23 (authors'
default, not tuned). No object name given (caption " ."). Counts per example tried:

| Test | Truth | YOLOE | CountGD |
|---|---|---|---|
| Fruit trays | 19 | 15, 20, 17 | **19, 19, 19** |
| Blue crates, one stack | 8 | 9, 7 | **8, 8** |
| Rice sacks, mixed colours | 14 | 11, 3, 11 | **14, 14, 14** |
| Red crates only (yellow/green present) | 6 | 9, 11 | 24, 22 |
| Yellow crates only | 2 | 1 | 21 |
| Red, with do-not-count examples | 6 | 8, 10 | 24, 22 (no negatives in CountGD) |
| Time per picture (RTX 2080) | | ~55 ms | ~570 ms |

- **Same kind of object, different look** (white vs yellow sacks, two tray prints):
  CountGD was exact every time and did not care which object was clicked. YOLOE
  missed a lot and depended on the click.
- **Same shape, different colour = different product**: CountGD fails badly. It
  counts every crate whatever the colour, and also counts the two side panels of
  a crate as extra objects. It has no "do not count" examples.
- Speed: about 10× slower. It runs here without its compiled GPU step (no CUDA
  compiler on this PC), so about 0.6 s per picture is the worst case. Still fine for
  counting stock every few seconds, not for every video frame.
- Weights: the checkpoint's licence is not stated anywhere. Ask the authors
  before using it in a product.

Run it: `countgd_env\Scripts\python.exe evaluate.py --backend countgd --conf 0.23`
(pictures in `results/eval_countgd`). The one change to the authors' code is in
`third_party/CountGD/models_inference/GroundingDINO/ms_deform_attn.py`: it uses
the plain-PyTorch version of that step when the compiled one is missing.

## Try it yourself — the window

Double-click **`Count by example.bat`** (in `E:\VisionInventory`).

1. **Open photo / video…** (a video uses its first frame).
2. Drag a blue box around **one** object. More boxes = more examples.
3. Optional: **Area** — click its corners, right-click to close it.
4. Optional: type the true count to see the error.
5. Pick a model and press **COUNT**. The first count loads the model (10–30 s).

CountGD's threshold: 0.23 is the authors' default. YOLOE's sensitivity is
relative to its score for your example. Lower means more boxes for both.
"Don't count" boxes work only with YOLOE. **Save result picture** writes a
`.jpg` and `.json` into `results\`.

## Try it by hand (command line)

```powershell
python try.py testset\crates.jpg --truth 6 --neg --roi
python try.py your_photo.jpg --truth 30
python try.py clip.mp4 --frame 100      # live count on video, q stops
```

Drag a box, Enter; repeat for more examples; Esc when done. With `--roi`, click
the area corners, Enter. Saves `results/<name>_count.jpg` and `.json`.
On video it shows the raw count and a "stable" count (median of the last 7
model runs) — the current visible count, never a running total.

## Licence — read before it goes in the product

YOLOE code and weights are **AGPL-3.0** (Ultralytics). That is the same position
VisionGuard is already in with its YOLO models: shipping closed-source needs an
Ultralytics Enterprise licence. CountGD and SAM 3 were **not** tested here; their
APIs and licences are unverified.

## Not done (on purpose, proof of concept)

No desktop app, no tracking IDs, no saved settings, no RTSP reconnect.
`vcount.py` (`VisualCounter.set_reference` / `.count`) is the piece that would
move into VisionGuard; its output uses frame fractions, as VisionGuard requires.
