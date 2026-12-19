# Research: Shelf Events

Decisions taken before building, each with what was rejected and why. Anything
that could not be settled by reading is marked **open**, not guessed.

---

## 1. Gate order — look before paying

**Decision.** Cut the item-in-hand crops and *look at them* before writing a
single API call. Gate 1 costs an afternoon and no key.

**Rationale.** A tub in an outstretched hand measures about **30 x 30 px** in
MERL, read off a frame by eye and recorded in `../concealment-poc/docs/DATA_NOTES.md`.
MERL is a staged shelf two metres from the camera — the generous case. If a
person cannot tell a bag from a tub at 30 px, no model will, and the project is
answered for free.

**Rejected.** Building the pipeline first and discovering the crops are mush
after the quota is spent. That is how the previous project nearly spent weeks
tuning a two-tree model.

---

## 2. Finding an item in a hand

**Decision.** `yolo11m-pose` for wrists, then stock `yolo11m` looking for any
object near the wrist. Both weight files are already on disk in the sibling
project, and no new dependency is needed.

**Rationale.** `../concealment-poc/conceal/video.py` measured `yolo11m-pose`
finding a person in **96.9%** of frames on this kind of footage, wrist
confidence 0.74. Its `HANDOFF.md` records a stock detector finding **172
bottles** in one shoplifting video with no tuning. The cheap thing has already
been shown to work here.

**Rejected.** 100DOH, which ships a purpose-built hand-in-contact-with-object
detector and is what `SOLUTION.md` recommends. It is a download, a new
dependency, and a new way to fail. If the stock detector misses, 100DOH is the
first fallback, not the starting point.

**Also rejected.** Skipping detection and trusting MERL's `Inspect Product`
label to say when a hand holds something. That label is the *ground truth* the
detector is scored against; using it as the detector too would score the
detector against itself.

---

## 3. How big a crop, and where

**Decision.** A box centred on the wrist keypoint, sized as a fixed multiple of
the person's shoulder width in that frame. The box's pixel width is stored with
every answer it produces.

**Rationale.** Shoulder width shrinks with distance exactly as the held item
does, so one multiple works at every depth. Storing the pixel width is what
makes 001-FR-008 possible — accuracy read against crop size, so the point where
it collapses falls out of the data rather than being decreed.

**Rejected.** A fixed pixel box, which would measure how far the person stood
from the camera rather than how big the item is.

---

## 4. How often the model is called

**Decision.** **Once per held-item episode, not per frame.** An episode is a
run of consecutive frames where an item stays detected in the same hand. The
sharpest, largest crop in the episode is the one sent. The window draws its box
every frame locally, for free, and holds the one answer on screen for the whole
episode.

**Rationale.** This is the question Mohamed raised directly. At 30 fps a
two-minute clip is 3,600 frames; per-frame calling would exhaust any free quota
in seconds and would ask the same question hundreds of times.

**Rejected.** Calling on a timer (say once a second), which still multiplies
cost by the length of the episode for no new information.

---

## 5. The cache

**Decision.** One JSON file per reply, named
`sha256(crop PNG bytes + prompt version + model name)`. Written before the reply
is parsed, so a parse bug never costs a second call.

**Rationale.** The constitution's Working rules require it, and 001-FR-016 and
SC-007 turn it into a test: re-run the whole scoring with the network off and
every number must come out identical.

---

## 6. Determinism — the honest version

**Decision.** The **cache** is what makes results repeatable, not the model.
Every write-up says so.

**Rationale.** Principle VI says same clip, same answer. A language model is not
deterministic even at temperature 0, and claiming it is would be exactly the
kind of borrowed confidence this project exists to avoid. What *is* guaranteed:
a reply is frozen on first ask, and every re-run after that reads the frozen
copy. Temperature is still set to 0, because a narrower distribution is better
than a wider one — but it is not offered as a guarantee.

---

## 7. The window

**Decision.** tkinter, copying the background-thread + `queue.Queue` pattern
from `../concealment-poc/scripts/gui.py`.

**Rationale.** That file's own reason still holds: tkinter is the one toolkit
already on this machine — no network, no install, works today. Its threading
rule is the one that matters and is already solved there: everything slow runs
off the main thread and only ever writes to a queue; widgets are touched only
from the main thread.

**Rejected.** A browser UI, which means a server, a port and a build step for
one window. Rejected for a research tool nobody else will run.

---

## 8. Copied, not imported

**Decision.** `merl.py` and `shelf.py` are **copied** out of
`../concealment-poc/custody/`, each with its regression tests.

**Rationale.** The constitution makes this project standalone on purpose, and
`AGENTS.md` says the sibling is read, never modified. Importing across two
standalone research projects would tie their lifetimes together. `merl.py`
carries hard-won knowledge — that the ReadMe's "15 fps" does not describe the
labels, and that 101 of 106 label files are out of order — and its test
`test_labels_are_video_frames_not_fifteen_fps_frames` must come with it or the
trap returns.

**Cost, stated plainly.** About 650 duplicated lines. Accepted as the cheaper
mistake.

---

## 9. Which model, and how much of it — **open**

**Open, and it stays open.** Google's own rate-limit page no longer publishes
free-tier numbers: it says limits depend on the account and directs you to AI
Studio. Third-party pages contradict each other by two orders of magnitude —
one says 20 requests a day, another says 1,500.

**So this is not guessed.** Mohamed reads his own limit off
<https://aistudio.google.com/rate-limit> and it sets the sample size. The design
does not depend on the number: every reply is cached, a run that hits the quota
stops and says so (001-FR-013) and resumes from the cache next time rather than
starting over.

Installed and ready: `google-genai` 2.20.0. The specific model is chosen at
implementation time from what the account actually has, and is recorded next to
every number (001-FR-018).

---

## 10. The pass/fail line — deliberately not set yet

**Not decided, by design.** 001-FR-015 requires it to be written down after the
human labelling and before any model runs, as a fraction of what the human
managed. Setting it now, against nothing, would be the guess the constitution
forbids.

What it will be set against: the human's own kind accuracy, count accuracy and
unknown rate on the labelled sample, which Gate 1 and the labelling pass
produce. It gets appended to this file at that moment, with its reason, and
before any key is used.

### 10a. The pass/fail line, set 22 September 2026

**Written after the human labelling and before any API key was used**, which is
what 001-FR-015 requires. The numbers it is set against, from
`labels.csv`, labeller `claude`, 119 crops:

| | named | rate |
|---|---|---|
| kind | 19 of 119 | **16.0%** |
| count | 72 of 119 | **60.5%** |

By crop size, which is the part that matters:

| bin | n | kind named | count named |
|---|---|---|---|
| under 30 px | 12 | 1 (8%) | 4 (33%) |
| 30-40 px | 23 | 3 (13%) | 14 (61%) |
| 40-60 px | 56 | 9 (16%) | 34 (61%) |
| 60 px and over | 28 | 6 (21%) | 20 (71%) |

**The ceiling is low, and it barely rises with pixels.** A person could name
the kind on one crop in six, and going from 30 px to 60 px only takes that from
13% to 21%. That is the single most important number this project has produced
so far and it was produced without spending one call.

#### The bar

- **kind** -- of the 19 crops where a person could name the kind, the model
  must agree on **at least 12 (60%)**. Chosen because the whole idea rests on
  the model being at least as good as a person on the same pixels; a model that
  cannot match a person on the crops a person *could* read has nothing to
  offer here. Anything under 60% is a fail.
- **count** -- of the 72 crops where a person gave a count, the model must
  agree on **at least 43 (60%)**, for the same reason and with the same
  arithmetic.
- **unknown rate** -- the model's unknown rate must land within **15 points**
  of the human's, in either direction. Far above and it is useless; far below
  and it is guessing, and a guess that happens to be right is indistinguishable
  from a reading. The human's is 84.0% for kind and 39.5% for count.
- **take** and **put_back** -- no bar. They are gate 4, MERL has no shelf
  ground truth at all, and a bar set against nothing is the guess the
  constitution forbids.

#### One bar that cannot honestly be set, and why

**`item_in_hand` has no bar, because its number was already known when this
section was written.** The detector was measured during gate 1 at **69.2%**
(83 of 120 intervals). The constitution's Working rules say a ceiling chosen
after seeing the results is not a ceiling, so no figure is offered here.

This is a process failure, not a data problem. `item_in_hand` was pulled
forward out of gate 2 into gate 1 in order to cut the crops tightly to the
item, and its catch rate fell out of that work as a by-product. The right
order would have been to set its bar in this file first. Recorded here rather
than quietly fixed, and the number is reported in `docs/RESULTS.md` labelled as
what it is: measured before its bar existed.
