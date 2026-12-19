# Take vs Pay

Catch supermarket theft by comparing two moments instead of following an item
around a shop.

- **Phase 1 — the shelf.** Someone takes an item. What is it?
- **Phase 2 — the till.** What did they pay for?
- A difference between the two is the theft.

**Nothing is built yet.** This folder is a spec-kit project, set up and empty,
waiting for its first spec.

## Where this came from

`../concealment-poc` asked whether body movement alone can tell concealment
from normal handling. The answer, measured honestly, was **no**: AUC 0.6373 on
the published test set, **0.5857 with a confidence interval containing 0.5** on
independent footage, and 0% of thefts caught at any tolerable false-alert rate.
Pocketing your own phone and concealing an unpaid item are the same seventeen
joint positions.

Its replacement idea — watch where the item goes, not how the arm moved — is
written up in `../concealment-poc/docs/SOLUTION.md`. **Read that before
planning anything here.** This project is the next step past it: not just
*where* the item went, but *what* it was, so the shelf and the till can be
compared.

## What is already known, so it is not rediscovered

- A tub held in an outstretched hand measures about **30 x 30 px** in MERL
  Shopping — and MERL is the generous case, a staged shelf two metres from an
  overhead camera. A real aisle is further away. Measured by eye, recorded in
  `../concealment-poc/docs/DATA_NOTES.md`.
- **1,621 hand retractions, 674 "Inspect Product" labels.** Within 3 seconds of
  a hand coming out of a shelf, 60% have no Inspect Product at all. A hand
  leaving a shelf is not a product leaving a shelf.
- MERL Shopping is **already downloaded** (3.5 GB) at
  `../concealment-poc/data/merl_raw`, and `custody/merl.py` there reads its
  labels correctly — including the trap that its ReadMe's "15 fps" does not
  apply to the labels.
- Published work: multimodal models asked open-ended get grocery products wrong
  more often than right, and improve markedly when handed a product list to
  choose from. The prompt is always "which of these, or unknown".
- Already rejected and settled in `SOLUTION.md` §13: shelf-count against
  till-sales (people abandon items on other shelves), store-wide item tracking,
  empty-packaging detection, and the Kaggle `simuletic` dataset (fully
  computer-generated, person-only labels, conflicting licence).

## Running spec-kit here

This project has its own `.specify/`. Spec-kit finds its root by walking up for
that folder, so **work from this directory** and it will use these templates,
this constitution, and this `specs/` — not VisionGuard's.

```powershell
cd E:\VisionGuard\research\take-vs-pay
```

If a command ever resolves to the wrong project, set the override explicitly:

```powershell
$env:SPECIFY_INIT_DIR = "E:\VisionGuard\research\take-vs-pay"
```

Then `/speckit-specify` -> `/speckit-plan` -> `/speckit-tasks` ->
`/speckit-implement`, as usual.

## Rules

`.specify/memory/constitution.md`. Short, and worth the two minutes.
