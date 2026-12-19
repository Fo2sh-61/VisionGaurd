# Quickstart: Shelf Events

Four gates, cheapest kill first. **Do not start a gate until the one before it
has passed.** Each gate can end the project.

Everything needed is already installed — opencv, ultralytics, `google-genai`
2.20.0, tkinter, numpy, Pillow. The `yolo11m-pose.pt` and `yolo11m.pt` weights
are already on disk in `../concealment-poc/`. MERL is already downloaded at
`../concealment-poc/data/merl_raw` (3.5 GB).

Work from `E:\VisionGuard\research\theft`.

---

## Gate 1 — Look. No API key, no labelling, about an hour.

Cut the item-in-hand crops at MERL's 674 `Inspect Product` moments and look at
them.

```bash
python tools/crops.py --count 120 --out crops/
```

Writes the crops, plus `crops/contact_sheet.png` tiling them with each one's
pixel width printed on it.

**Then open the contact sheet and look.**

| What you see | What it means |
|---|---|
| You can name the kind on most crops | Gate 1 passes. Go to gate 2. |
| Mush — you cannot tell a bag from a tub | **Rejected.** Write it up and stop. No model beats a person on the same pixels. |
| Readable only on the biggest crops | Passes, narrowed. Record the pixel width where it stops and carry it into gate 2. |

Also prints the distribution of `crop_px`, which is the single most useful number
in this gate: it says what size the rest of the work is actually operating on.

---

## Gate 2 — Ask. About 400 calls, two hours.

**First, read your own quota** at <https://aistudio.google.com/rate-limit> and
set `--count` under it. Two calls per crop: with the product list and without.

**2a. The human ceiling, before any key is used.**

```bash
python tools/label.py --crops crops/ --out labels.csv
```

Walks the crops one at a time; you type a kind and a count, or `?` for unknown.
Claude fills this first, then you spot-check about 30 rows — those are written as
a separate labeller and never merged (data-model.md).

**2b. Write down the bar, now, before the model runs.**

Append to `specs/001-shelf-events/research.md` §10: what fraction of the human's
kind accuracy, count accuracy and unknown rate counts as passing, and why that
number. 001-FR-015 makes this a requirement, not a habit.

**2c. Ask the model.**

```bash
set GEMINI_API_KEY=...
python tools/score.py identify --crops crops/ --count 100
```

Then the numbers:

```bash
python tools/score.py report --labels labels.csv
```

**Expected output** — five rows, never a sixth that averages them, each with its
sample size, and `kind` and `count` broken out by crop-size bin:

```
piece          found  missed  wrong  unknown  sample   human
take               -       -      -        -       -       -    (gate 4)
put_back           -       -      -        -       -       -    (gate 4)
item_in_hand      ..      ..     ..        -     674      ..
kind  <40px       ..      ..     ..       ..      ..      ..
kind  40-80px     ..      ..     ..       ..      ..      ..
count <40px       ..      ..     ..       ..      ..      ..
count 40-80px     ..      ..     ..       ..      ..      ..
```

| What you see | What it means |
|---|---|
| Model near the human, unknown rate modest | Gate 2 passes. |
| Model far under the human | **Rejected**, and cleanly — the ceiling is right there beside it. |
| Unknown is most of the sample | **Rejected.** Report the unknown rate as the headline, not as a footnote. |

**Prove the cache before believing anything:**

```bash
python tools/score.py report --labels labels.csv --offline
```

Same numbers with the network off, or SC-007 has failed.

---

## Gate 3 — Show. About two hours.

```bash
python app/window.py
```

Load a MERL clip. It plays; a box follows the item in the hand; the side panel
shows how many, what kind, and the moment.

Check by eye:

- The box follows the item while it is held, and goes when the hand is empty.
- The panel says **unknown** rather than guessing on a small crop.
- The panel shows *"item seen in a hand, 0:34"* — a moment. **No running total,
  no person numbered, no basket.** If it reads like a customer's shopping list,
  it has failed 001-FR-012 and SC-005.
- Pull the network out mid-clip: the panel says *identification unavailable*,
  not an empty box.

---

## Gate 4 — The shelf. A day, and only after the verdict.

Takes and put-backs. The expensive half: it is the only piece with **no ground
truth in MERL at all**, so it needs its own hand-labelling pass first.

```bash
python tools/score.py shelf --videos 20
python tools/score.py report --labels labels.csv --with-shelf
```

Fills the two blank rows at the top of the table.

---

## Before anything is called done

```bash
python -m pytest
python -m pyflakes takevspay tools app
```

Green and clean, per the constitution's Working rules.
