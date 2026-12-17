# Plan: teacher in class (spec 038, after empty start)

Owner decisions are in `teacher-in-class.md` (16 Dec 2026). This page is how they are built.
Baseline: commit 78238c7, `python -m pytest engine` = 4461 passed, 7 skipped, 3 known failures
(model weights missing in the worktree, the evening-hours rooms test, the relay-picture timing flake).

## Measured before planning (17 Dec 2026, RTX 2080 laptop)

- `models/child_adult/child_adult.onnx` (186 MB, FP16 inside, FP32 in and out): SigLIP2 vision +
  the taught step in one graph. Input `pixels` (N,3,224,224) in -1..1; output `child` (N) = chance
  of a child. Made by `engine/tools/export_child_adult.py` from the owner's hand-over folder.
- TensorRT 11 has no FP16 flag: precision comes from the ONNX, so the engine is built
  **strongly typed**. 187 MB, built in 27 s, ~7 ms for 3 people, ~12 ms for 8.
- The 12 hand-over check crops: largest difference 0.013, same call 12 of 12 (the hand-over's own
  pass mark is 0.02).
- Pre-processing must be Pillow `BILINEAR` resize to 224x224 (as the SigLIP processor). OpenCV
  linear differs by up to 0.11; area by 0.39.

## Decisions

- **T-D1 Reader** `engine/vg/infer/child_adult.py`: `ChildAdultReader.chances(crops_bgr) -> list[float]`.
  TensorRT only, no CPU path (owner: GPU). Engine file built on the machine from the ONNX, named
  for the TensorRT version and GPU, beside the ONNX, git-ignored. Built in a background thread at
  start; until ready, and if it cannot be built, `reason` says so in plain words. Crops under
  24 px on a side are not read (None). Batches of at most 32. Torch CUDA tensors as buffers (torch
  is on every box already).
- **T-D2 Sure adult** (inside Rooms, no tracker id, no name, no size): each followed body
  (`_Follow`, nearest feet) keeps its reads for the last 10 s. It is a *sure adult* when it has at
  least 3 reads and at least two thirds of them are under **0.15**. Unsure, unread or too small
  counts as no adult.
- **T-D3 Presence**: the room is `withTeacher` when a staff face was seen in the last 60 s
  (unchanged) **or** a sure adult was seen in the last **20 s**. A new `teacherBy` on the room
  status says `face` or `model` (face wins when both). Overrides N2-FR-008.
- **T-D4 Wording**: `withTeacher` by face reads **"Teacher in class"**, by model **"Adult with the
  children"**. `cantConfirm` reads **"No teacher seen · m:ss"**, counting up from when it began.
  Day figures, legends and history keep "With a teacher".
- **T-D5 Alert**: the `unconfirmed` episode ("no teacher in the class") raises after **60 s**
  (was 300 s). `alone` (red, ruler) is unchanged; a sure adult also stops it.
- **T-D6 Where it runs**: only on cameras that have a room, only on bodies inside a room's floor,
  every check, one batched call per check.
- **T-D7 Honest when off**: no reader (no GPU, engine missing, model file missing) means presence
  is by face only, and the room says so ("Adult check off: <reason>"), System health lists it.
  Never a 5xx.
- **T-D8 Files**: `engine.yaml` `models: child_adult` (weights `models/child_adult/child_adult.onnx`),
  `models/child_adult/NOTICE.md` (SigLIP2 Apache-2.0 notice; CC BY 4.0 credit for the two
  Roboflow datasets), `models/README.md` entry, `.gitignore` for the ONNX and engine files.
  The check crops stay outside VG: `engine/tools/check_child_adult.py <folder>` runs them, and its
  test skips when the folder is not on this PC.

## Not done here

- Re-teaching on the customer's camera, Jetson speed, a back-wall camera check (owner by eye).

## Build notes (17 Dec 2026)

- Built by one workflow (23 agents) plus my own fixes: the camera wall now carries
  `roomTeacherBy` and `roomSince`, so it reads "Teacher in class" / "Adult with the children"
  and "No teacher seen · m:ss" like the room screens; System Health shows the adult/child
  engine as running when it is (it always said Off).
- The reader turns itself off only after 3 failed reads in a row; a start failure is a warning.
- Checks: 4524 passed, 7 skipped, the 3 known failures; pyflakes, tsc (web, mobile), parity 89,
  line endings, `check_child_adult.py` 0.0125 / 12 of 12.
- By eye on a throwaway box (RTX 2080) with videos made from daycare test pictures (deleted
  after): children only -> "No teacher seen · m:ss" and the alert at about 1 minute; adults
  with children -> "Adult with the children", 2 adults by the model; System Health "Running on
  the GPU". One overhead fisheye picture had nobody found at all: the people finder (YOLOv8s)
  scored them 0.11-0.23, under its 0.35 bar. That limit sits before this feature.
- Not done: the reading cap (each body every 2-3 s, none while a staff face confirms), needed
  before the Jetson; owner's call.
