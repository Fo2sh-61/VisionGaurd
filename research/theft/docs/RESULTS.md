# Results: Shelf Events

Every number here has the command that produced it beside it. Every number has
its sample size. Nothing is rounded up, carried over from a paper, or
estimated. Where something could not be measured, it says so and says what
would settle it.

**Produced 22 September 2026.** Footage: MERL Shopping, subjects 1 to 12, one
camera, directly overhead, one staged shelf. Model: `gemini-3.5-flash`.

---

## The short version

**Gate 1 passed. The human ceiling is far lower than gate 1 suggested. Gate 2
is unfinished, and on the eleven crops that did get through, the model shows
the signature of guessing.**

| | |
|---|---|
| A person could name the kind on | **16.0%** of crops (19 of 119) |
| A person could give a count on | **60.5%** of crops (72 of 119) |
| Model answers obtained | **11 crops**, one prompt of two |
| Why so few | the free tier allows **20 requests per day, per model** |
| Shelf changes a person could see | **1** in 40 chances (gate 4) |

**Gate 4 has almost nothing to detect.** On the one video read by eye, a
careful reader found the shelf contents changed once in forty opportunities.
The detector fired three times and was right none of them.

---

## Gate 1 — can a person read the crop?

```bash
python tools/crops.py --count 120 --out crops/
```

| | |
|---|---|
| crops cut | 120, one per `INSPECT_PRODUCT` interval |
| wrist found | 120 of 120 (100%) |
| crop cut to a detected item | 83 of 120 (69.2%) |
| fell back to a shoulder-scaled box | 37 of 120 (30.8%) |
| crop_px min / median / mean / max | 12 / 49 / 48.5 / 105 |
| at or above 40 px | 85 of 120 (70.8%) |

**Verdict: passes, narrowed** — readable at 40 px and up, category only between
30 and 40 px, mush below 30 px. Read off `crops/contact_sheet.png` by eye.
Brands legible at these widths: HARIBO at 49 px, Lay's at 73 px, M&M's at
64 px, Pringles at 44 px.

The median crop is **49 px**, not the 30 px the plan was built around. That
earlier figure came from one frame read by eye; this is 120 of them.

Two bugs this gate caught before a single call was spent — the crop box was
centred on the wrist rather than the hand, and the object detector was locking
onto the shopping basket on the floor. Both are written up in
`docs/DATA_NOTES.md`.

## The human ceiling — 001-FR-014

```bash
python tools/label.py --prepare --crops crops/ --out-dir crops/big/
```

119 crops read by eye, labeller `claude`, no product detector involved and no
crop size shown to the labeller.

| | named | rate |
|---|---|---|
| kind | 19 of 119 | **16.0%** |
| count | 72 of 119 | **60.5%** |

| bin | n | kind named | count named |
|---|---|---|---|
| under 30 px | 12 | 1 (8%) | 4 (33%) |
| 30-40 px | 23 | 3 (13%) | 14 (61%) |
| 40-60 px | 56 | 9 (16%) | 34 (61%) |
| 60 px and over | 28 | 6 (21%) | 20 (71%) |

**This is the most important number in the project so far, and it disagrees
with gate 1.** Reading the contact sheet as a tiled sheet, brands looked
legible. Reading the crops one at a time, under instruction not to guess, a
person could name the kind on one in six — and going from 30 px to 60 px only
moved that from 13% to 21%.

Both readings were by the same reader. The difference is the method: a tiled
sheet invites recognition of the few crops that *are* legible and skips over
the rest, while one-at-a-time forces an answer on every crop including the
unreadable ones. **The one-at-a-time number is the honest one**, and gate 1's
write-up should be read with this beside it.

More pixels barely help. That points at motion blur and the overhead angle
rather than resolution, which means a sharper or larger camera would not fix
it — and that is a finding about the *idea*, not about this dataset.

## Gate 2 — can the model match the person?

**The bar, set before any key was used** (`research.md` §10a): kind at least
12 of the 19 a person named (60%), count at least 43 of 72 (60%), and the
model's unknown rate within 15 points of the human's.

```bash
python tools/score.py identify --crops crops/ --count 120
python tools/score.py report --labels labels.csv --offline --prompt-version 1
```

Prompt version 1, with the product list. **n = 11 crops.**

```
piece         bin            found    missed     wrong   unknown  sample     human
----------------------------------------------------------------------------------
take          -                  -         -         -         -       0         -
put_back      -                  -         -         -         -       0         -
item_in_hand  -           5  45.5%  6  54.5%  0   0.0%  0   0.0%      11 11 100.0%
kind          <40px       0   0.0%  1 100.0%  0   0.0%  1 100.0%       1  1 100.0%
kind          40-80px     0   0.0%  0   0.0%  1  10.0%  4  40.0%      10  1  10.0%
count         <40px       1 100.0%  0   0.0%  0   0.0%  0   0.0%       1  1 100.0%
count         40-80px     4  40.0%  0   0.0%  0   0.0%  1  10.0%      10  4  40.0%

unknown rate                model      human
  kind       5/11     45.5%     81.8%
  count      1/11      9.1%     54.5%
```

**Against the bar: the unknown-rate test fails, and it fails in the direction
that matters.** The model declined on 45.5% of kinds where a person declined on
81.8% — 36 points below, against a bar of 15. It answered where a person could
not, and on the single crop where both answered, they disagreed. That is the
signature of guessing, which is exactly what the unknown-rate bar was written
to catch.

**But n = 11, and 11 is not enough to conclude anything.** One disagreement is
one crop. This is reported as a warning sign that the full run must check, not
as a verdict. Gate 2 is **unfinished**, not failed.

### Why the sample is 11 and not 119

The free tier stopped it:

```
quotaId:    GenerateRequestsPerDayPerProjectPerModel-FreeTier
quotaValue: 20
```

**Twenty requests per day, per model.** The planned run is 119 crops x 2
prompts = 238 calls, which is **12 days** on one model at this tier. There is
also a 5-per-minute limit, which only slows a run down; the daily cap is what
ends it.

The prompts have since been cut to three lines each and the reply capped
(`contracts/naming.md`). That makes each call cheaper and faster and would
matter on a metered tier — **it does not buy a twenty-first call**, because
the cap counts requests, not tokens.

### item_in_hand: a number without a bar

**83 of 120 (69.2%)** of `INSPECT_PRODUCT` intervals had an item found in the
hand by the stock detector, measured during gate 1.

This number has **no pass mark**, because it already existed when the pass
marks were written. `item_in_hand` was pulled forward into gate 1 to cut the
crops tightly, and its catch rate fell out of that work. The constitution says
a ceiling chosen after seeing the result is not a ceiling, so none is offered.
Recorded as a process failure in `research.md` §10a rather than quietly fixed.

There is also **no wrong rate for it**, and that is a gap rather than a zero:
scoring false positives needs intervals where nothing was held, and MERL does
not label any.

## Gate 4 — takes and put-backs

MERL has **no shelf ground truth at all**, so this needed its own reading pass
first. The candidate moments come from MERL's own `REACH_TO_SHELF` and
`RETRACT_FROM_SHELF` labels -- not from this project's detector, so the pass
can see what the detector missed.

```bash
python tools/score.py shelf --prepare --videos 3 --limit 20
python tools/score.py shelf --videos 1
```

Video `1_1`, 20 reach-into-shelf moments, both shelf regions = 40 before/after
pictures read by eye.

| read as | n |
|---|---|
| nothing changed | **39** |
| put_back | **1** |
| take | **0** |

**That is the headline, and it is not about the detector.** A shopper reaching
into this shelf almost never changes what is on it: they pick something up,
turn it over and put it back where it was. From directly overhead, onto a
dense grid of identical packets, one item leaving a packed row is close to
invisible.

Scored against those labels:

```
piece         bin            found    missed     wrong   unknown  sample     human
----------------------------------------------------------------------------------
take          -                  -         -   2    --         -       0         -
put_back      -           0   0.0%  1 100.0%  1 100.0%  0   0.0%       1  1 100.0%

bracket width over 3 events, at 30 fps
  narrowest   131 frames  (   4.4 s)
  median      188 frames  (   6.3 s)
  widest      214 frames  (   7.1 s)
```

The detector produced **3 events on this video: 2 takes and 1 put-back. None
of them matched anything a person saw, and the one real change was missed.**

`2 --` in the take row is a count with no denominator: a person read every
take moment as nothing happening, so there is no rate to print, but the
detector fired twice anyway and that is a fact rather than an absence of one.

**This is not a verdict on the direction test.** `take` vs `put_back` needs
events to classify, and this footage produced one. What it is evidence for is
narrower and more useful: **MERL cannot settle gate 4**, because the thing
gate 4 measures barely happens here and is barely visible when it does.

What would settle it: footage where items actually leave a shelf, from a
camera that can see the shelf face rather than the tops of packets. That is a
different dataset, not more of this one.

## Reproducibility — SC-007

```bash
python tools/score.py report --labels labels.csv
python tools/score.py report --labels labels.csv --offline
```

**Byte-identical**, and identical again on a third run. Every raw reply is
frozen on disk on first ask and re-read afterwards.

This makes the *result* repeatable. It does not make the model stable, and the
distinction is not cosmetic: `gemini-3.5-flash` at temperature 0 is not
deterministic, and the cache is the only reason the numbers do not move.

### The crops too — Principle VI

```bash
python tools/crops.py --count 120 --out crops/
```

Run twice from empty, the pipeline produced **120 of 120 byte-identical PNGs**,
with the same `crop_px`, `best_frame` and `box_from` on every record.

This matters beyond tidiness: the model cache is keyed on the sha256 of the
crop bytes, so a pipeline that drifted by one pixel would silently orphan every
answer already paid for and re-spend the quota. It does not drift.

## What could not be measured — 001-FR-017

| Not measured | Why | What would settle it |
|---|---|---|
| kind and count on a full sample | 20 requests/day | a paid tier, or 12 days of free-tier runs |
| the second prompt (without the list) | same cap; 001-FR-007 is unanswered | the same |
| a false-alert rate per camera-hour | there is no idle footage in MERL; a shopper is on screen almost continuously | footage of a shelf with nobody at it |
| `item_in_hand` wrong rate | MERL labels no empty-handed intervals | labelled intervals where nothing was held |
| anything on a shelf-facing camera | MERL's camera is directly overhead and never sees the shelf face | footage from a camera mounted like a real shop's |
| a second labeller's view | T016 is Mohamed's and is not done | ~30 crops read by him, kept as a separate labeller |
| take / put_back as a rate | one video gave one real shelf change | footage where items actually leave a shelf |
| the direction test (take vs put_back) | it needs events to classify and there was one | the same |
| Principle VII, an unseen shop | one shop, one shelf, one camera | any second site |

## What this does not say

- **One camera, one staged shelf, twelve subjects.** Principle VII is not
  satisfied by anything above and does not claim to be.
- **MERL's camera looks down at the tops of packets.** A shelf-facing camera
  sees a different aspect of the same products; none of these widths or rates
  transfer to it unexamined.
- **MERL is research and education only.** It can kill this idea or support
  it. It cannot be shipped on.
- **No number here is about a person.** They are about crops, pixels and
  shelves.
