# What is actually true about this data

Facts read off the files, not off dataset descriptions. Everything here has a
source and a command. Nothing here is an assumption unless it says so.

Sizes marked *by eye* were read off a magnified crop with a pixel ruler drawn on
it, produced by `tools/cctv_frames.py`. There is no automatic answer — a product
detector would beg the question, since whether a product can be detected at all
is what is being decided.

---

# How big is a product on a real shop camera — September 2026

The question that decides this project: **Mohamed's supermarket already has
surveillance cameras, 4 MP, 2560 px wide. Is a product on a shelf big enough to
see?** No new cameras are being bought, so whatever those cameras give is what
there is.

## The answer is not about resolution

It is about **how many metres of shop one camera has to cover**. Resolution
divided by that width is the whole calculation:

    pixel density = 2560 px ÷ metres of scene across the frame

He can measure the metres himself with a tape, without any footage.

| Scene width one camera covers | px per metre | 25 cm box | 12 cm packet | 8 cm bottle |
|---|---|---|---|---|
| 7 m (the small shop measured below) | 366 | **91** | **44** | **29** |
| 10 m | 256 | 64 | 31 | 20 |
| 15 m | 171 | 43 | 20 | 14 |
| 20 m | 128 | 32 | 15 | 10 |
| 25 m | 102 | 26 | 12 | 8 |

`../concealment-poc/docs/SOLUTION.md` works to a rough line of **40 px** on the
item. A box-sized product stays above it out to about 15 m of coverage. A small
packet is above it only in the smallest shops, and a bottle never is.

### The published yardstick, for comparison

IEC 62676-4 (the DORI standard) fixes four pixel densities, anchored on 40 px
across a human face for the top one. **Carried over from the standard, not
measured here:**

| Level | px/m | What it buys |
|---|---|---|
| Detection | 25 | somebody is there |
| Observation | 63 | how many, what they are wearing |
| Recognition | 125 | is that the same person I saw before |
| Identification | 250 | who it is |

Source: <https://whitepapers.axis.com/en-us/pixel-density-based-on-iec-62676-4-2014>

So a camera covering 10 m of aisle is sitting at roughly the Identification
density — which is about a **face**, 16 cm wide. A 12 cm packet is smaller than
a face. That is the size of the problem in one line.

## What was measured, and on what

`../concealment-poc/data/scene_videos/sd2_shoplifting_shop_lifter_89.mp4`,
frame 208, native **704x576**.

    python tools/cctv_frames.py crop --video sd2_shoplifting_shop_lifter_89.mp4 \
        --frame 208 --box 120 50 230 250 --scale 5 --tick 10 --out frames/person/

A real ceiling-mounted wide-angle camera in a small general store, a shopper
standing at the shelf.

| Read by eye | Value |
|---|---|
| Shopper, top of head to sole, leaning over the counter | 157 px |
| Same, corrected for the lean (~×1.1) | about 172 px |
| So, taking a person as 1.70 m | **92–101 px/m**, call it 95 |
| Scene width across the frame at that depth | 704 ÷ 95 = **7.4 m** |
| Packets on the table nearest the camera | 30–40 px wide |
| Bottles on the table nearest the camera | about 15 px wide |
| Products along the side counter, seen edge-on | a few px to 25 px |

**Absolute pixels here are the upload's, not a camera's.** 704x576 is native D1
and this clip probably never was resized, but "probably" is not a licence to
quote it as a camera's pixels. What transfers is the ratio — 95 px/m in a
704-wide frame is 13.5% of frame width per metre, and that is what the table
above was built from.

## Two things this footage says that are not about size

**The side counter is seen edge-on, and products on it collapse to slivers.** A
camera looking *along* a run of shelving foreshortens every product on it. The
table above is for something seen face-on; anything measured down the length of
an aisle is worse, and by an amount nobody has measured yet.

**The small shop is the generous case, again.** Like MERL before it, this is a
room a few metres across, not a supermarket aisle. Every number above is an
upper bound on what Mohamed's cameras will give.

## What is wrong with the footage collection itself

Downloaded by the sibling project from the Hugging Face dataset
`Centrique/tcc-shoplifting`, 20 whole clips, `manifest.csv` alongside them.
Checked frame by frame with `tools/cctv_frames.py contact`:

- **18 of the 20 clips are the same camera in the same shop.** Same fisheye
  view, same counter, same `IPC` watermark, timestamps all in Feb 2024. It is
  one camera filmed repeatedly, not a sample of shops. No claim about "shop
  cameras in general" can rest on it.
- **The two "normal shopping" MNNIT clips are not a shop.** They are a
  university lab — desks, office chairs, a whiteboard, a person in a lab coat
  moving boxed items on a bench, filmed from chest height, not a ceiling. The
  manifest calls them `normal shopping`. They are staged, indoors, and the wrong
  geometry entirely.
- **Licence: not stated by the repo.** There is no licence file and no README.
  These clips were used here to read a ratio off a frame by eye. **They must not
  produce a score**, and nothing may be trained on them, until somebody
  establishes what they are and who owns them.

## What would settle it properly

One frame from one of Mohamed's own cameras, with a shelf and a person in view.
Everything above is a stand-in for that, and says so. With his frame the same
two measurements take ten minutes and the answer stops being an upper bound.

Failing that: a tape measure. How many metres of aisle does one camera cover,
end to end? That number and the table above give the answer with no footage at
all.

---

# Gate 1: can a person read the crop? — 22 September 2026

**Verdict: passes, narrowed. Readable at 40 px and above. Category only
between 30 and 40 px. Mush below 30 px.**

Read off `crops/contact_sheet.png` by eye, as gate 1 requires. Brands legible
at these widths in this sample: HARIBO at 49 px, Lay's at 73 px, M&M's at
64 px, Pringles at 44 px. Below 30 px nothing is nameable — `8_3` at 12 px,
`4_3` at 19 px and `4_2` at 20 px are a smear of colour with no readable shape.

    python tools/crops.py --count 120 --out crops/

120 crops, one per `INSPECT_PRODUCT` interval, subjects 1 to 12.

| | |
|---|---|
| wrist found | 120 of 120 (100%) |
| crop cut to a detected item | 83 of 120 (69.2%) |
| fell back to a shoulder-scaled box | 37 of 120 (30.8%) |
| crop_px min / median / mean / max | 12 / 49 / 48.5 / 105 |
| at or above 40 px | 85 of 120 (70.8%) |

    0-20     2   1.7%
   20-30    10   8.3%
   30-40    23  19.2%
   40-60    56  46.7%
   60-80    28  23.3%
   80-120    1   0.8%

**This is better than the project was planned around.** The plan's deciding
fact was "a tub in an outstretched hand is about 30 x 30 px". The median here
is 49 px, and 70.8% of crops are at or above 40 px. The earlier 30 px figure
was read off a single frame by eye; this is 120 of them, measured.

## Two things the gate caught before any API call was spent

Both were bugs in this project's own code, and both would have been invisible
in a number.

**The box was on the wrist, not the hand.** The first run centred the crop on
the wrist keypoint. A wrist is not a hand — the palm and fingers continue past
it, and that is where the item is. A large share of the first 120 crops came
back showing forearm and shoulder with no product in them at all. Fixed by
pushing the centre along the elbow-to-wrist line by 0.45 of the forearm
(`takevspay/hands.py::HAND_PAST_WRIST`), which is roughly where a hand is.

**The detector was picking up the shopping basket.** Cutting the crop to a
detected object made the median crop jump from 51 px to 93 px, with 40% of
crops at 120 px or more and a maximum of 284 px. A thing held in one hand
cannot be three shoulder-widths across. Looking at the sheet showed what they
were: baskets on the floor, torsos, a chair. Fixed with two geometric guards
rather than a class list — a detection must be within 0.45 of a shoulder width
of the hand, and no larger than 0.85 of one
(`takevspay/hands.py::NEAR_HAND`, `MAX_ITEM_TO_SHOULDER`). Median returned to
49 px and the maximum to 105 px.

The second one is Principle III doing its job: the number got better, and
better was wrong.

## What this does not say

- **MERL's camera is directly overhead.** It sees the tops of packets, never
  the shelf face. A shelf-facing camera would show a different aspect of the
  same products and these widths do not transfer to it unexamined.
- **70.8% above 40 px is this footage**, at MERL's roughly two metres. The
  table at the top of this file says what happens at 10, 15 and 25 metres of
  coverage, and it is not this.
- **Readable by one reader.** Claude read the sheet. Whether Mohamed agrees at
  the same widths is 001-FR-014's job and is not settled here.


---

# Two things learned while measuring, September 2026

## A tiled contact sheet reads more optimistically than one crop at a time

Gate 1 read `crops/contact_sheet.png` and called the crops readable at 40 px
and up, naming HARIBO, Lay's, M&M's and Pringles off it. The labelling pass
then read the same 120 crops **one at a time**, under instruction not to
guess, and could name the kind on **19 of 119 (16.0%)**.

Same reader, same pixels, very different numbers. The method is the
difference: a tiled sheet invites the eye to land on the few crops that are
legible and slide over the rest, while one-at-a-time forces an answer on every
crop including the unreadable ones.

**The one-at-a-time number is the honest one.** A contact sheet is a good way
to decide whether to continue and a bad way to produce a rate. Anything in
this project that quotes a readability figure should say which of the two it
came from.

## MERL's shelf barely changes, and that is why gate 4 cannot be settled here

Forty before/after pictures of the shelf, taken either side of a shopper
reaching into it, read by eye: **39 showed no change at all**, one showed
something put back, none showed a take.

Two reasons, and they compound:

- **The shoppers put things back.** MERL is staged browsing. A shopper picks a
  packet up, turns it over, and returns it.
- **The shelf is a dense grid of identical products**, seen from directly
  above. Removing one packet from a packed row of nine changes almost nothing
  in the picture. Counting the row is the only way to see it, and at this
  resolution the rows are hard to count.

So MERL is a poor dataset for shelf events specifically, while remaining a
good one for item-in-hand. That is worth knowing before anyone spends a day on
it: the limitation is in the footage, not in the method being tested.
