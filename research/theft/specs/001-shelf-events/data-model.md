# Data model: Shelf Events

Five things are written down. Nothing here is a database — these are dataclasses
and the files they serialise to.

---

## HeldItem

One run of frames where an item stays detected in the same hand. **The unit the
model is asked about, once** (research.md §4).

| Field | Type | Notes |
|---|---|---|
| `video` | str | MERL file stem, e.g. `5_3` |
| `first_frame`, `last_frame` | int | 1-based, inclusive, native video frames — **never divided by 15** |
| `hand` | `"left" \| "right"` | which wrist the crop was centred on |
| `best_frame` | int | the frame actually sent: largest and sharpest in the episode |
| `crop_box` | (x0, y0, x1, y1) | in the full frame's pixels |
| `crop_px` | int | box width. **Stored on every record** — 001-FR-008 is impossible without it |
| `shoulder_px` | float | what the box was scaled from |

Rules:

- An episode with `crop_px` below what the scoring bins can hold is still
  recorded. It is not dropped — the small ones are the finding.
- `first_frame` to `last_frame` must lie inside the video's real frame count.

---

## Identification

One answer from the model about one `HeldItem`. **Two per item**: with the
product list and without (001-FR-007).

| Field | Type | Notes |
|---|---|---|
| `crop_sha` | str | sha256 of the crop PNG bytes — the cache key |
| `with_list` | bool | which of the two prompts this was |
| `count` | `int \| None` | `None` means unknown |
| `kind` | `str \| None` | `None` means unknown |
| `model` | str | exact model id, recorded per answer (001-FR-018) |
| `prompt_version` | str | bumped whenever the wording changes |
| `raw_path` | Path | the untouched reply on disk |

Rules:

- `count` and `kind` are independent. **Either may be unknown on its own**
  (001-FR-006) — "two of something I can't name" and "chips, I can't tell how
  many" are both legal and both get recorded.
- A reply that cannot be parsed becomes `count=None, kind=None` and is **not** a
  crash and **not** a retry. The raw file is kept for reading later.
- Nothing is ever written back over an existing `crop_sha` + `prompt_version` +
  `model`. The first answer stands, forever.

---

## HumanLabel

What a person saw in the same crop, by eye. The ceiling every model number is
printed beside (001-FR-014).

| Field | Type | Notes |
|---|---|---|
| `crop_sha` | str | joins to `Identification` |
| `count` | `int \| None` | `None` = the human could not tell either |
| `kind` | `str \| None` | free text, then folded to the product list |
| `labeller` | str | `claude` or `mohamed` — spot-checks are kept separate, never merged |
| `at` | datetime | |

Rules:

- A human `None` is a real answer, not a missing value. "A person could not tell
  either" is the most useful thing a 30 px crop can say.
- Mohamed's spot-check rows never overwrite Claude's. Disagreement is measured,
  not resolved by precedence.

---

## ShelfEvent — gate 4

An item left or returned to part of the shelf.

| Field | Type | Notes |
|---|---|---|
| `video` | str | |
| `direction` | `"take" \| "put_back"` | |
| `bracket` | (int, int) | last quiet frame before, first quiet frame after |
| `region` | (x0, y0, x1, y1) | the part of the shelf that changed |
| `item` | `HeldItem \| None` | `None` when nothing was seen in a hand |

Rules:

- `bracket`, never an instant (001-FR-002). A shelf is only observed when nobody
  is standing in front of it, and the two ends can be 50 seconds apart.
- A `ShelfEvent` with no `HeldItem` is legal and is **kept**. It is a restock, a
  nudged box, or a miss — and which of those is exactly what gets counted.

---

## Score

One row per scored thing. **Five rows, never a sixth that averages them**
(001-FR-003).

| Field | Type |
|---|---|
| `piece` | `take \| put_back \| item_in_hand \| kind \| count` |
| `found` / `missed` / `wrong` | int |
| `unknown` | int |
| `sample` | int |
| `crop_px_bin` | `int \| None` — `None` for the two shelf pieces |
| `human_found` / `human_unknown` | int — the ceiling, on the same rows |

Rules:

- Printing a combined accuracy across pieces is a **test failure**, not a
  style choice. `tests/test_scoring.py` asserts it.
- Every row carries its own `sample`. A rate without the count under it does not
  get printed.
- `kind` and `count` rows are emitted **per `crop_px_bin`**, so the result reads
  as a curve against crop size (SC-008).
