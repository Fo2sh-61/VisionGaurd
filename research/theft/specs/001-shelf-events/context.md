# Implementation context: Shelf Events

**Written by `/speckit-plan` on 2026-09-22.** No commit SHA — see §3, this
project is not in version control yet.

The point of this file: the planning chat has just read every file the plan
names. The implementing chat has not. Read this **before** opening any source
file, then open only the named anchors.

> Verify before trusting. If this disagrees with the code, the code wins.
> Anchors drift — search for the symbol, never the line number.

---

## 1. Anchors — where each edit lands

| File | Anchor | Shape today | The edit |
|---|---|---|---|
| `takevspay/merl.py` | whole file | **Does not exist yet.** Copy `../concealment-poc/custody/merl.py` verbatim (184 lines). Module constants `REACH_TO_SHELF=1 … INSPECT_SHELF=5` and `ACTION_NAMES`. Functions: `seconds(frames)`, `split_of(subject)`, `_read_one(path)`, `load_labels(root)`. Dataclasses `Interval`, `MerlVideo`. | copy as-is, plus its test (see §3) |
| `takevspay/hands.py` | new | — | `episodes(video)` → `list[HeldItem]`. Uses `yolo11m-pose` for wrists, stock `yolo11m` for an object near the wrist. Box scaled from shoulder width; stores `crop_px`. |
| `takevspay/naming.py` | new | — | `identify(crop_png, with_list) -> Identification`. Cache first, network second. Contract in `contracts/naming.md`. |
| `takevspay/scoring.py` | new | — | five `Score` rows, `kind`/`count` per crop-size bin. Must refuse to emit a combined figure. |
| `takevspay/shelf.py` | whole file | **Gate 4 only.** Copy `../concealment-poc/custody/shelf.py` (465 lines). Key symbols: `Change`, `QuietRun`, `motion_profile`, `quiet_runs`, `_changes_between`, `open_pose_model(weights=POSE_WEIGHTS)`, `region_state`, `arms_in_region`, `_difference_in`, `Diagnostics`, `analyse`, `shelf_changes`. `POSE_WEIGHTS = "yolo11m-pose.pt"`. | copy, then add direction: did the region lose an object or gain one. `shelf.py` explicitly says today "which of those it is, is not decided here". |
| `tools/crops.py` | new | — | gate 1: cut crops at `INSPECT_PRODUCT` intervals, tile them, print the `crop_px` distribution |
| `tools/label.py` | new | — | gate 2a: walk crops, write `kind`/`count`/`?` to CSV, `labeller` column |
| `tools/score.py` | new | — | `identify`, `report`, `shelf`, `--offline` |
| `app/window.py` | new | — | tkinter window, pattern copied from the sibling's `scripts/gui.py` |
| `tools/cctv_frames.py` | `magnify`-style ruler in `crop()` | **Already written this session**, pyflakes clean. Has `frame_at(video, index)` (0-based seek), `frame_count`, `label`, `contact`, `strip`, `crop`. | reuse `frame_at` / `frame_count` rather than rewriting them |

---

## 2. Things to copy, not invent

- **Reading MERL labels** → copy `../concealment-poc/custody/merl.py` whole.
  It already knows every trap in §3.
- **Pulling a frame at a labelled moment, with a pixel ruler** → copy the
  approach in `../concealment-poc/tools/merl_frames.py::magnify(image, scale,
  tick)`. Nearest-neighbour on purpose — smoothing invents edges, and an
  invented edge is exactly what a size gets read off.
- **The window's threading** → copy `../concealment-poc/scripts/gui.py`. Its
  rule, stated in its own docstring: everything slow (reading video, running a
  pose model, scoring) runs on a background thread that only ever writes to a
  `queue.Queue`; tkinter widgets are touched **only** from the main thread,
  inside `_poll_queue`. That is the one tkinter rule that is not negotiable.
- **The never-an-accusation banner** → that same file has `FIXED_BANNER_TEXT`
  and a comment above its results tree explaining why. Copy both.
- **Shelf change detection** → `../concealment-poc/custody/shelf.py`, gate 4.

---

## 3. Traps

Things the code does that the plan does not say, and a reader would not guess.

- **MERL's ReadMe says 15 fps. The labels are not at 15 fps.** All 106 videos
  are 920x680 at **30 fps** and label frames are native video frames. Dividing
  by 15 makes every duration twice as long as it is. `merl.seconds()` exists so
  nobody divides by hand, and the sibling has a regression test named
  `test_labels_are_video_frames_not_fifteen_fps_frames` that fails if this is
  ever re-assumed. **Copy that test with the module.**
- **Label rows are not in order.** 101 of 106 files list intervals out of
  order — a later interval can be the first row. `load_labels` sorts them.
  Nothing downstream may assume file order.
- **Labels are 1-based and inclusive; OpenCV seeks 0-based.** Every frame fetch
  must offset. `tools/cctv_frames.py::frame_at` already takes a 0-based index —
  convert at the call site, not inside it.
- **A hand retracting is not a product leaving.** 1,621 retractions, 674
  `Inspect Product`. Within 3 seconds of a retraction, **60.1%** have no
  `Inspect Product` at all. This is why 001-FR-004 fires on an item in a hand,
  not on a hand coming out.
- **`INSPECT_PRODUCT` is defined as holding a product in the hand**, which makes
  it real ground truth for `item_in_hand` — the only one of the five pieces with
  ground truth already in the data. Do not also use it as the detector; that
  would score the detector against itself.
- **"No motion" is not "no arm".** A motionless outstretched arm passes a motion
  threshold exactly as well as a shelf does. `shelf.py` solved this with
  `arms_in_region` (a direct wrist/elbow check), after a persistence filter was
  tried and was the wrong tool. It still leaks occasionally — the sibling names
  video `4_1`.
- **A shelf change is a bracket, not an instant**, and the two ends can be 50
  seconds apart when somebody stands at the shelf. Scoring against the end of
  the bracket punishes the detector for a claim it never made.
- **MERL's camera is directly overhead**, looking at the tops of boxes. It never
  sees the shelf face. Results from it do not transfer to a shelf-facing camera
  unexamined.
- **The network on this machine drops DNS intermittently.** Every downloader in
  the sibling retries with backoff. If a call fails with `getaddrinfo failed`,
  retry before believing anything is broken.
- **Design problem found while writing this, not a note:** `research/theft` is
  **not in git**. It shows as untracked in the VisionGuard repo. Principle I
  says every claim is reproducible with a command, and Principle VI says the
  same clip gives the same answer — neither survives a project with no commits.
  `git init` here, or add it to VisionGuard's index, **before** gate 2 produces
  a number anyone quotes.

---

## 4. Baseline

- **No test suite exists yet.** `python -m pytest` in `research/theft` collects
  nothing — there is no `tests/` directory. The baseline is zero, and the first
  task that adds code adds its test file with it.
- `python -m pyflakes tools/cctv_frames.py` → clean, at time of writing. That
  is the only source file in the project.
- New test files this feature adds: `tests/test_merl.py` (carried over with the
  copy), `tests/test_naming.py`, `tests/test_scoring.py`, `tests/test_language.py`.
- Nothing is failing, because nothing runs yet.

---

## 5. Still unknown

The implementing chat must check these in code or by running, not assume.

- **Does stock `yolo11m` find a held item in MERL's overhead view at all?** The
  172-bottles result the plan leans on came from the `sd2` shop footage, which
  is a completely different camera angle. This is gate 1's real risk and it is
  cheap to check — run the detector over 20 `INSPECT_PRODUCT` moments first.
- **Which Gemini model, and what quota.** Google no longer publishes free-tier
  numbers; Mohamed reads his own off AI Studio. Nothing may be hard-coded.
- **How many distinct products are on MERL's shelf?** The product list for
  prompt A is written by eye and nobody has counted them yet. If it runs to
  hundreds, prompt A needs rethinking.
- **Do `INSPECT_PRODUCT` intervals line up with the item being visible?** The
  label means a product is held. It does not promise the camera can see it —
  the hand may be turned away or behind the body for most of the interval.
- **`shelf_changes()`'s actual signature and return shape.** Only its name and
  neighbours were read, not its body. Gate 4 depends on what `Change` carries.
