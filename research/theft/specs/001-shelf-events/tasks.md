---
description: "Task list for 001-shelf-events"
---

# Tasks: Shelf Events

**Input**: Design documents from `/specs/001-shelf-events/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/naming.md, quickstart.md, context.md

**Tests**: included. The constitution's Working rules require `python -m pytest`
green and pyflakes clean before any task is called done.

**Organization**: one phase per gate, cheapest kill first. **Each gate can end
the project.** Do not start a gate until the one before it has passed.

**Everything stays inside `E:\VisionGuard\research\theft`.** The sibling
`../concealment-poc` is read only — files are copied out of it, never into it.
Nothing in VisionGuard is read or written.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on unfinished work)
- **[Story]**: US1 = gate 1 Look, US2 = gate 2 Ask, US3 = gate 3 Show, US4 = gate 4 Shelf

---

## Phase 1: Setup

**Purpose**: somewhere to put the code.

- [X] T001 Create the package layout from plan.md: `takevspay/__init__.py`, `tools/`, `app/`, `tests/__init__.py` under `E:\VisionGuard\research\theft`
- [X] T002 [P] Add `pytest.ini` at `E:\VisionGuard\research\theft\pytest.ini` with `-q` and `testpaths = tests`
- [X] T003 [P] Add `.gitignore` at `E:\VisionGuard\research\theft\.gitignore` for `frames/`, `crops/`, `cache/`, `__pycache__/`, `*.csv`

> Version control was task T001 in the draft and has been **removed** at
> Mohamed's request — no `git init` here. Noted because `context.md` §3 flags
> that Principles I and VI do not survive a project with no history, so this is
> a known, accepted gap, not an oversight.

---

## Phase 2: Foundational (blocks every gate)

**Purpose**: read MERL correctly, and cut a crop out of a frame.

- [X] T004 Copy `../concealment-poc/custody/merl.py` verbatim to `takevspay/merl.py` — read-only on the source
- [X] T005 Copy the sibling's MERL label tests to `tests/test_merl.py`, keeping `test_labels_are_video_frames_not_fifteen_fps_frames` — without it the 15 fps trap returns (context.md §3)
- [X] T006 [P] Create the five dataclasses from data-model.md in `takevspay/models.py`: `HeldItem`, `Identification`, `HumanLabel`, `ShelfEvent`, `Score`
- [X] T007 Implement wrist location and crop box in `takevspay/hands.py`: `yolo11m-pose` wrists, box scaled from shoulder width, storing `crop_px` and `shoulder_px` on every `HeldItem`
- [X] T008 [P] Add `tests/test_hands.py`: MERL's 1-based inclusive label frames convert to 0-based OpenCV seeks, and `crop_px` scales with `shoulder_px`

**Checkpoint**: MERL labels read correctly and a crop can be cut.

---

## Phase 3: User Story 1 — Gate 1: Look (Priority: P1) — MVP

**Goal**: find out whether a *human* can read a 30 px crop. No API key, no
labelling, no model.

**Independent Test**: run `tools/crops.py`, open `crops/contact_sheet.png`, and
be able to say yes or no out loud.

- [X] T009 [US1] Implement `tools/crops.py`: cut crops at MERL's `INSPECT_PRODUCT` intervals using `takevspay/merl.py` and `takevspay/hands.py`, writing PNGs to `crops/`
- [X] T010 [US1] Add contact-sheet tiling to `tools/crops.py` with each tile's `crop_px` printed on it — copy the tiling from `tools/cctv_frames.py::contact`
- [X] T011 [US1] Print the `crop_px` distribution (min, median, max, histogram) from `tools/crops.py` — this is the most useful number in the gate
- [X] T012 [US1] Run `python tools/crops.py --count 120 --out crops/`, look at the sheet, and write the verdict into `docs/DATA_NOTES.md`: readable, mush, or readable only above N px

**Checkpoint — GATE 1.** Mush means **rejected**: write it up and stop. No model
beats a person on the same pixels.

---

## Phase 4: User Story 2 — Gate 2: Ask (Priority: P2)

**Goal**: can the model match the human on the same crops.

**Independent Test**: `tools/score.py report` prints five rows with the human
score beside the model's, and `--offline` reproduces them exactly.

- [X] T013 [US2] Add item-in-hand detection to `takevspay/hands.py`: stock `yolo11m` looking for any object near the wrist. Check it on 20 `INSPECT_PRODUCT` moments first — context.md §5 names this as the real risk, since the 172-bottles result came from a different camera angle
- [X] T014 [US2] Implement `tools/label.py`: walk the crops, accept a kind, a count, or `?`, and write `labels.csv` with a `labeller` column
- [X] T015 [US2] Label about 100 crops (Claude) into `labels.csv`
- [ ] T016 [US2] Mohamed spot-checks about 30 rows, appended as a separate `labeller` — never merged with Claude's, so disagreement is measured not resolved (data-model.md)
- [X] T017 [US2] **Before any API key is used**, append the pass/fail line for each piece to `specs/001-shelf-events/research.md` §10, with its reason — 001-FR-015
- [X] T018 [US2] Implement `takevspay/naming.py` to `contracts/naming.md`: both prompts, temperature 0, `sha256(crop + prompt_version + model)` cache, raw reply written to disk before parsing
- [X] T019 [P] [US2] Add `tests/test_naming.py`: a warm cache makes zero network calls; an unparseable reply becomes `count=None, kind=None` without crashing or retrying; an existing key is never overwritten
- [X] T020 [US2] Implement `takevspay/scoring.py`: five `Score` rows, `kind` and `count` emitted per `crop_px` bin, the human ceiling on the same rows
- [X] T021 [P] [US2] Add `tests/test_scoring.py`: emitting a combined accuracy across pieces **fails the test**, and no rate prints without its sample size
- [X] T022 [US2] Implement `tools/score.py identify`: run both prompts over the crops, resume from cache, stop cleanly on quota and say how many are left
- [X] T023 [US2] Implement `tools/score.py report`: print the table from quickstart.md gate 2
- [X] T024 [US2] Run identify, then report, then `report --offline`, and confirm the numbers are identical — SC-007
- [X] T025 [US2] Write the numbers into `docs/RESULTS.md` with the command beside each, plus what could not be measured and what footage would settle it — 001-FR-017

> **T016 is not done and is not Claude's to do.** `labels.csv` holds 119 rows,
> all `labeller=claude`. The tool is ready:
>
>     python tools/label.py --crops crops/ --out labels.csv --labeller mohamed
>
> Until those rows exist the human ceiling has been read by one pair of eyes,
> and `docs/RESULTS.md` says so.

**Checkpoint — GATE 2.** Model far under the human, or unknown covering most of
the sample, means **rejected** — and cleanly, with the ceiling printed right
beside it.

---

## Phase 5: User Story 3 — Gate 3: Show (Priority: P3)

**Goal**: the window Mohamed asked for — load a video, watch the item get boxed,
read the count and kind.

**Independent Test**: load a MERL clip and check the four things in quickstart.md
gate 3 by eye.

- [X] T026 [US3] Create `app/window.py`: tkinter shell that loads and plays a video, copying the background-thread + `queue.Queue` pattern from `../concealment-poc/scripts/gui.py` — widgets touched only from the main thread
- [X] T027 [US3] Draw the box each frame around the item in the hand in `app/window.py`, following it while held and clearing when the hand is empty
- [X] T028 [US3] Add the side panel to `app/window.py`: how many, what kind, and the moment — calling the model **once per held-item episode**, holding the answer for the episode (research.md §4)
- [X] T029 [US3] Add the unavailable states to `app/window.py`: quota spent, service down, crop too small — each says which, and never renders as an empty box — 001-FR-013
- [X] T030 [P] [US3] Add `tests/test_language.py`: no output string names or numbers a person, totals items across a visit, or accuses — 001-FR-012, SC-005. Copy `FIXED_BANNER_TEXT` from the sibling's `scripts/gui.py`
- [ ] T031 [US3] Run `python app/window.py` on a MERL clip and check it against quickstart.md gate 3, including pulling the network mid-clip

> **T031 is not done and cannot be done by Claude.** `tests/test_language.py`
> checks that the window builds, that the queue drives the panel, and that
> every unavailable state names its cause. The four checks in quickstart.md
> gate 3 are by eye on a playing clip -- does the box follow the item, does it
> clear when the hand empties, does the panel read as a moment rather than a
> shopping list, and does pulling the network mid-clip say "unavailable"
> rather than going blank. Those need a person at the screen.

**Checkpoint — GATE 3.** Gates 1–3 settle **real or rejected**. Stop here and
get the verdict before spending a day on gate 4.

---

## Phase 6: User Story 4 — Gate 4: Shelf (Priority: P4 — after the verdict)

**Goal**: takes and put-backs, the two blank rows at the top of the table.

**Independent Test**: `tools/score.py report --with-shelf` fills those rows, each
with a bracket rather than an instant.

- [X] T032 [US4] Copy `../concealment-poc/custody/shelf.py` to `takevspay/shelf.py` with its tests — read-only on the source
- [X] T033 [US4] Add take-vs-put-back direction to `takevspay/shelf.py`: did the changed region lose an object or gain one. The file says today that this "is not decided here"
- [X] T034 [US4] Hand-label shelf events on a sample into `labels_shelf.csv` — MERL has **no** shelf ground truth at all, so this cannot be skipped
- [X] T035 [US4] Extend `takevspay/scoring.py` with `take` and `put_back` rows carrying brackets, never instants — 001-FR-002
- [X] T036 [US4] Implement `tools/score.py shelf` and `report --with-shelf`

**Checkpoint**: all five pieces scored.

---

## Phase 7: Polish

- [X] T037 [P] Fold anything learned back into `docs/DATA_NOTES.md`
- [X] T038 Run `quickstart.md` end to end from a clean `crops/` and warm cache
- [X] T039 `python -m pytest` green and `python -m pyflakes takevspay tools app` clean

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: needs Setup. **Blocks every gate.**
- **US1 Gate 1 (Phase 3)**: needs Foundational
- **US2 Gate 2 (Phase 4)**: needs **Gate 1 to have passed** — not merely finished
- **US3 Gate 3 (Phase 5)**: needs Gate 2's `naming.py` and `hands.py`
- **US4 Gate 4 (Phase 6)**: needs the verdict from Gates 1–3
- **Polish (Phase 7)**: last

### Why these gates are *not* independent

The template's usual promise — any story can start once Foundational is done —
**does not hold here, on purpose**. Each gate exists to stop the next one being
built. Running Gate 2 in parallel with Gate 1 would spend the quota on crops
Gate 1 might have shown to be unreadable, which is the exact failure this plan
is shaped to avoid.

### Parallel opportunities

- T002, T003 together
- T006, T008 alongside T007
- T019, T021 alongside their implementations
- T030 any time after T026

---

## Implementation Strategy

### MVP is Gate 1, and it may be the whole project

1. Phase 1 Setup — about an hour
2. Phase 2 Foundational — the copy plus the crop box
3. Phase 3 Gate 1 — cut the crops and **look**
4. **STOP.** If a person cannot read them, write it up. Answered, for the price
   of an afternoon and no API calls.

### If Gate 1 passes

5. Phase 4 Gate 2 — the human ceiling first, the bar second, the key third
6. **STOP.** Model against human decides it.

### If Gate 2 passes

7. Phase 5 Gate 3 — the window
8. **Verdict: real or rejected.** Gate 4 only after that.

---

## Notes

- [P] = different files, no dependency on unfinished work
- Commit after each task or logical group — if version control is added later
- Every task ends the same way: `pytest` green, pyflakes clean
- The only network call in the whole project is `takevspay/naming.py`
- Nothing in this list reads or writes anything in VisionGuard
