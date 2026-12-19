# Kid or adult? (test window)

A small window that answers one question: **can a model tell a child from an
adult on our kind of pictures?** Two models to choose from, at the top of the window:

| Model | Gives | Made for |
|---|---|---|
| **Taught child/adult (daycare)**, the default | a chance of a child, e.g. *Child, 87 % sure* | **ceiling cameras looking down** into a nursery room |
| **MiVOLO (age in years)** | an age, e.g. *Adult - 31 y* | faces and bodies at eye level |

It boxes every person and calls them a child or an adult. It is standalone: it
shares nothing with VisionGuard and writes only inside this folder.

**Check the taught model on real nursery ceiling footage, not the webcam.** It was
taught only on ceiling cameras. At eye level it is often wrong (see *Taught model*
below), and the window says so while it is on.

## Start

Double-click **`Start Kid Adult Test.bat`**. Or, in a terminal in this folder:

```
.venv\Scripts\python.exe kid_adult_test.py
```

The models take about 6 s to load, plus about 10 s for the taught model the first time
it is chosen. The window counts the seconds while it waits.

| Option | What it does |
|---|---|
| `--model mivolo` | Start on MiVOLO instead of the taught model |
| `--camera 1` | Open webcam 1 straight away (otherwise press Webcam) |
| `--video FILE` / `--photo FILE` | Open this file straight away |
| `--width 640 --height 480` | Ask the webcam for this size (default 1280x720) |
| `--cpu` | Run on the processor instead of the graphics card (much slower) |

## The window

- **Webcam / Open video... / Open photo...** choose what to look at.
- **Pause** (or Space) freezes the picture. Changing a setting still re-reads the paused picture.
- **Save picture** (or S) saves the picture with its boxes in `snapshots\`.
- **Model**: *Taught child/adult* or *MiVOLO* (above). Switching re-reads the picture.
  *Read from* and *Child if under* are MiVOLO's only and grey out for the taught model.
- **Read from** (MiVOLO):
  - *Face + body*: how MiVOLO normally works. If no face is found, it uses the body alone.
  - *Body only (as if no face)*: ignores faces completely, which is what a room camera often gets.
  - *Face only*: only people whose face was found get an age.
- **Child if under**: the age line, 12 years at start. Within 2 years of the line the
  answer is **Not sure** (at 12: under 10 is a child, 14 and over an adult).
- **Steady over 2 s (video)**: on video and webcam, the reading shown (age, or chance of
  a child) is the middle value of that person's readings over the last 2 s. One picture
  alone wobbles. It follows a box only by its overlap with the box before. It carries a
  reading, never a name. Switching model starts it again from nothing.

| Colour | Taught model | MiVOLO | Meaning |
|---|---|---|---|
| Pink | Child, 87 % sure | Child - 5 y | Chance of a child 60 % or more / age under the line minus 2 |
| Blue | Adult, 92 % sure | Adult - 31 y | Chance of a child under 40 % / age at the line plus 2 or more |
| Amber | Not sure, 52 % child | Not sure - 11 y | Chance 40 to 60 % / within 2 years of the line |
| Grey | No reading | No reading | Nothing read, with the reason under it |

The small line under each label says what the reading came from (*whole body* for the
taught model; *face + body*, *body only*, *face only* for MiVOLO), or why there is none:

- *too small to read* (taught model): the person box is under 24 px on one side.
- *body too small to read*: the person box is under 50 px on one side.
- *body mostly hidden by other people*: after other people are blacked out, less than
  40 % is left. MiVOLO's own code does the same and gives no age then.
- *no face seen*: only in Face only mode.

A thin white box marks a face that was used.

## What it writes

- `logs\readings_<date>_<time>.csv`: one file per run. Every person, at most twice a second:
  model, box, face seen, what was used, the age or chance of a child from that picture,
  the one shown, and the call. Use it to count right and wrong answers later.
- `snapshots\`: pictures saved with S.

## Taught model (added 16 Dec 2026)

**What it is.** Google's SigLIP2 picture model (`models\siglip2_base`, only its picture
half is loaded) turns each person box into 768 numbers. A small step taught on our daycare
pictures (`models\kid_adult_teach\siglip2_child_adult.npz`, 3.8 KB) turns those into a
chance of a child. Code: `taught.py`. People are found by the same `yolov8s.pt` as MiVOLO.

**What it was taught on.** 12,162 labelled people (9,758 kids, 2,404 adults) in 1,444
ceiling-camera pictures from daycares: `E:\VG-testdata\daycare` (Roboflow "daycare" v2,
CC BY 4.0). Every model tested is scored in `daycare_eval\` (`score.py` prints them all).

**Scores on the daycare pictures** (separation: the chance a random kid scores more
child-like than a random adult; 50 % is a coin toss):

| Model | Separation | Kids called child | Adults called adult |
|---|---|---|---|
| room110 (a child/adult finder from one classroom) | 56 % | found only 6 % of kids | |
| MiVOLO, line at 16.5 y | 59 % | 14 % | 83 % |
| SigLIP2 with words ("a photo of a child") | 66 % | 61 % | 58 % |
| Awiros person attributes | 71 % | 58 % | 71 % |
| **Taught, on a nursery it never saw** | **92 %** | **94 %** | **73 %** |
| Taught, on its own nurseries' cameras | 99 % | 96 % | 95 % |

"A nursery it never saw": the pictures come from 3 nurseries (grouped by eye from
`daycare_eval\camera_groups.jpg`). Each nursery was scored by a step taught on the other
two only (`fairness_sites.py`). Adults are its weak side: in one nursery only half the
adults were called adults. Big, clear people do best (97 % for people 150 px or taller).
A first, looser grouping by look-alike rooms gave 93 %; the contact sheet showed it had
split the same rooms, so the 92 % is the honest one.

**Same reading as the tests.** `daycare_eval\app_parity.py` runs the app's own code on
346 daycare people: largest difference 0.002, every call the same.

**At eye level it is often wrong** (16 Dec, this window):

| Picture | Seen as | Right? |
|---|---|---|
| Gate still: mum, kneeling helper | Adult, 100 % sure | Right |
| Gate still: girl about 8, from behind | Adult, 100 % sure | **Wrong** |
| Class still: 5 kids at a table, side view | 1 child, 1 adult, 3 not sure | Mostly wrong |
| Class still: teacher standing | Adult, 100 % sure | Right |
| Walk-through clip: Mohamed close to the laptop camera | Child, 81 % sure (30 looks) | **Wrong** |

It learned what kids and adults look like **from above, small, whole body**. A half body
filling the picture, or a child at eye level, is something it never saw. So: judge it on
nursery ceiling footage, and if it is to be used elsewhere it needs pictures from there.

**Final test on Project3, 16 Dec 2026 - not a new nursery after all.** Roboflow "Project3" v1
(workspace2-ys4oh, CC BY 4.0), in `E:\VG-testdata\project3`. It films the **same nurseries**
as the teaching set (the same room names are burnt into the video; most clips are 0.98-0.99
alike to a teaching picture, `final_test_project3\clip_rooms_*.jpg`). It is grey, squeezed to
416 x 416, and its labels swap meaning between pictures (`daycare_eval\prepare_project3.py`
sorts them; 9 pictures checked by eye). On its 835 cleaned pictures (8,527 kids, 1,596 adults):

| | Separation | Kids called child | Adults called adult |
|---|---|---|---|
| Taught, all Project3 | 86 % | 94 % | 59 % |
| SigLIP2 with words | 48 % (coin toss) | 12 % | 87 % |

Same teaching pictures, same labels, only the picture changed (`grey_cost.py`): colour 99.5 %,
grey 96.7 %, grey at 416 px 95.0 % (adults called adult 97 % -> 84 %). So grey, small pictures
cost a few points; the rest of the drop is another labeller and other moments. The honest
new-nursery number is still the 92 % above. Awiros and MiVOLO were not re-run: same rooms.

**Taught again with Project3 added, 16 Dec 2026** (`daycare_eval\embed_project3.py`,
`retrain_compare.py`). Because Project3 films the same nurseries, each test nursery was held
out of BOTH sets. Mean separation over the held-out nurseries, old -> with Project3:

| Camera kind | Old | With all Project3 | Kids called child | Adults called adult |
|---|---|---|---|---|
| Colour (nurseries A, B, C) | about 92 % | about 93 % (within noise) | 94 % -> 89 % | 73 % -> 76 % |
| Black-and-white (nurseries B, C only) | 84 % | 89 % (real, +5) | 95 % -> 87 % | 54 % -> 74 % |

Two independent checks found no leak (doubtful clips removed from both sides: same ranking)
and no label error (about 2 % of Project3 labels may be wrong). Grey copies of the daycare
pictures added nothing. The new step is saved as `models\kid_adult_teach\siglip2_child_adult_p3.npz`
(`teach_final_p3.py`). **Chosen 16 Dec: the window now uses it** (the old step is kept as a
backup), and it is handed to VisionGuard as `ready_for_vg\` — read `ready_for_vg\HANDOFF.md`.

Speed on this laptop: finding people about 20 ms, child/adult about 60 ms for 3 people
(half precision), about 11 pictures/s on video.

## First check of MiVOLO, 15 Dec 2026 (stills from the nursery ad, adults from the walk-through clip)

| Who | Seen as | Note |
|---|---|---|
| Girls at a table, side view, about 5 years old | 10 to 12 y | With the line at 12 they show **Not sure**, not Child |
| Teacher standing, seen from behind | 12 y | Wrong, but the ad's name card covers her head |
| Mum at the door, face visible | 32 y | Right |
| Girl at the door, from behind | 9 y | Right |
| Two boys mostly behind other people | No reading | Honest: too little body left |
| Mohamed in the walk-through clip | 22 y | Right, steady |

So small children seen from the side or behind read **older than they are**. Try the
line at 14 to 16 for a nursery. None of this is a measurement yet: it needs real room
footage with known children and adults.

## Speed (RTX 2080 Max-Q laptop)

About 11 pictures/s on one person: finding people about 20 ms, faces 30 to 45 ms,
ages about 12 ms per person (half precision, in groups of 8).

## How it prepares pictures (copied from MiVOLO's own code)

MiVOLO learned from pictures made a certain way, so this app makes them the same way
(`mivolo/structures.py` and its training reader). A face is matched to at most one person
by overlap. In each body picture, every face (including the person's own) and every other
person is blacked out. The face goes in as its own picture. Both are letterboxed to
384 x 384.

Two of our own steps are **not** MiVOLO's:
- Faces are found by YuNet on the whole picture (shrunk to 1280 px wide if bigger).
  MiVOLO uses its own YOLOv8x person+face finder, which we do not have.
- If one person is boxed twice (whole body, and upper body only), the smaller box is
  dropped. Otherwise each box blacks out the other.

## Licences

- **Taught model**: SigLIP2 is Apache-2.0 (business use allowed). The daycare pictures it
  was taught on are CC BY 4.0: business use allowed if the source is credited
  (Roboflow Universe, workspace "daycare", project "daycare", version 2).
- Tested but not used by the window: Awiros (`models\awiros_par`, their own licence, access
  meant to go through a form: testing only) and room110 (`models\room110`, AGPL-3.0).
- The MiVOLO v2 **weights** (`models\mivolo_v2\model.safetensors`) are CC BY-NC 4.0:
  non-commercial. Fine for this test. **Not for a product that is sold**, unless the
  authors agree.
- The MiVOLO **code** is Apache-2.0 (`models\MiVOLO-code-LICENSE.txt`).
- Its authors say it cannot be turned into TensorRT (no `col2im`; README, Aug 2023). On a
  Jetson it would run in PyTorch.
- `yolov8s.pt` and the YuNet file are copies of the files VisionGuard already uses.

## Setup (already done)

The app runs in its own Python copy in `.venv`. It reuses the system Python's PyTorch,
OpenCV, ultralytics, SciPy and Pillow, and adds only what is listed in `requirements.txt`.
The system Python and VisionGuard are not touched. To build it again:

```
python -m venv --system-site-packages .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
git clone https://github.com/WildChlamydia/MiVOLO.git  (commit 37475e3)
copy its mivolo\ folder into .venv\Lib\site-packages\
```

The model files are already in `models\`. `models\mivolo_v2` came from
huggingface.co/iitolstykh/mivolo_v2, revision e8bdd8a.

## Files

| File | What |
|---|---|
| `kid_adult_test.py` | The window |
| `ages.py` | Finds people and faces and guesses ages (MiVOLO). Can be used without the window |
| `taught.py` | The taught child/adult model. Can be used without the window |
| `models\` | yolov8s.pt, YuNet, mivolo_v2, siglip2_base, kid_adult_teach; awiros_par and room110 (tested only) |
| `daycare_eval\` | Every test on the daycare pictures: scripts, results (`*.csv`), `score.py`, `teach_final.py` |
| `Start Kid Adult Test.bat` | Double-click to start |
