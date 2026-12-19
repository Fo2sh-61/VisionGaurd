# Implementation Plan: Shelf Events

**Branch**: `001-shelf-events` | **Date**: 2026-09-22 | **Spec**: [spec.md](spec.md)

## Summary

**The fact that decides this: a tub held in an outstretched hand measures about
30 x 30 px in MERL, and MERL is the generous case.** So the first hour of work
is not code — it is cutting those crops out and looking at them. If a person
cannot tell a bag from a tub at that size, no model will, and the answer is
"rejected" for the price of one afternoon and zero API calls.

The work is therefore four gates, cheapest kill first. Each gate can end the
project, and nothing after a gate gets built until it passes.

| Gate | What it answers | Cost | Kill condition |
|---|---|---|---|
| **1. Look** | can a *human* read a 30 px crop? | ~1 h, no API key | a person cannot name the kind on most crops |
| **2. Ask** | can the model match the human? | ~2 h, ~400 calls | model far under the human, or unknown rate is most of the sample |
| **3. Show** | does it work as a window? | ~2 h | — |
| **4. Shelf** | takes and put-backs | ~1 day | after the verdict, not before |

Gates 1–3 settle "real or rejected". Gate 4 is the expensive half — it is the
only piece with no ground truth in MERL at all — and it waits.

## Technical Context

**Language/Version**: Python 3.14 (the one on this machine)

**Primary Dependencies**: all already installed, nothing to fetch —
opencv-python 4.14, ultralytics with `yolo11m-pose.pt` and `yolo11m.pt` already
on disk in the sibling project, `google-genai`, tkinter (stdlib), numpy 2.4,
Pillow

**Storage**: files only. JSON cache of raw model replies, PNG crops, a CSV of
human labels. No database.

**Testing**: pytest, plus pyflakes clean — the constitution's Working rules

**Target Platform**: Windows desktop. Offline once the cache is warm.

**Project Type**: a small research package, three command-line tools, and one
window

**Performance Goals**: none. The window plays a two-minute clip. The model is
called **once per held-item episode, not per frame** — that is the quota
question answered.

**Constraints**: a free Gemini key, so the sample size is whatever the quota
allows and every reply is cached forever. MERL is research-and-education
licence: it can prove or kill the idea, never ship.

**Scale/Scope**: 106 MERL videos, 674 labelled `Inspect Product` moments, a
human-labelled sample of about 100.

## How each requirement is met, and with the smallest thing that meets it

| Requirement | Mechanism | Why not something bigger |
|---|---|---|
| FR-004 item detected in a hand | `yolo11m-pose` gives wrists; `yolo11m` looks for any object near the wrist. Both weight files already on disk. | 100DOH ships a purpose-built hand-object detector, but it is a download, a new dependency and a new failure mode. The stock detector already found 172 bottles in one of these videos untuned. Try the free thing first. |
| FR-005 crop is the item, size recorded | box centred on the wrist, sized from the person's shoulder width so it scales with distance; its pixel width is stored beside every answer | a fixed-size box would measure the camera, not the item |
| FR-006 count and kind, scored apart | one call, a JSON reply of `{count, kind}`, either may be `unknown` | two calls would double a free quota for nothing |
| FR-007 with the list and without | two prompts over the same crop, same cache | — |
| FR-008 accuracy against crop size | the pixel width is already stored; scoring bins by it and prints a curve | — |
| FR-009 unknown rate | counted in the same pass | — |
| FR-010–013 the window | tkinter, copying the background-thread + `queue.Queue` pattern the sibling project already proved | tkinter is the only toolkit already on this machine. A web UI is a server, a port and a build step for one window. |
| FR-014 human ceiling | Claude labels ~100 crops, Mohamed spot-checks ~30 | — |
| FR-015 the bar, before any model runs | written into `research.md` the moment labelling ends, with its reason | — |
| FR-016 cache | `sha256(crop bytes) + prompt version` → one JSON file per reply | — |
| FR-018 same clip, same answer | the cache is what makes it repeatable — a language model is not deterministic even at temperature 0, so the reply is frozen on first ask and re-read after | pretending temperature 0 is determinism would be a false claim |
| FR-001–003 shelf events, brackets, five numbers | `shelf.py` copied from the sibling, plus a direction test: did the slot lose an object or gain one | rewriting a 465-line detector that already works on this footage is not "fast" |

## Constitution Check

*GATE: passed before Phase 0, re-checked after Phase 1 design.*

| Principle | Verdict | How |
|---|---|---|
| I. A number or nothing | PASS | five scored things, each with its own command in `quickstart.md` |
| II. Never claim precision the data cannot give | PASS | no per-camera-hour figure — this footage has no idle stretches. Events carry brackets. |
| III. Suspiciously good means broken | PASS | any of the five at or above 0.90 stops for a leak check before it is written down |
| IV. Never a random split | PASS | MERL's own subject split, 60/18/28 by subject id — people split whole |
| V. Nothing on screen says "thief" | PASS | a fixed banner in the window, and a test that fails if any output string names a person or totals items |
| VI. Same clip, same answer | PASS **with a caveat stated in the plan** | seeds fixed, the cache freezes every reply. The model itself is not deterministic; the cache is what makes the *result* so, and the write-up must say that rather than claim the model is stable. |
| VII. Holds up in a shop it has never seen | PASS | scored on MERL's held-out test subjects. The unseen-*shop* number does not exist and is reported as missing, not estimated. |
| Boundaries — standalone | PASS | imports nothing from VisionGuard. `merl.py` and `shelf.py` are **copied** from `../concealment-poc`, not imported, so the sibling is never modified and this project keeps its own copy. MERL video files are read from the sibling's `data/`, read-only. |
| Boundaries — licences | PASS | MERL research-and-education only, in `docs/DATA_NOTES.md`. The `tcc-shoplifting` clips have no licence and may produce no score. |

## Project Structure

### Documentation (this feature)

```text
specs/001-shelf-events/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── naming.md
├── context.md
└── checklists/requirements.md
```

### Source Code (repository root)

```text
takevspay/
├── merl.py        copied from ../concealment-poc/custody/merl.py — reads MERL
│                  labels and knows the ReadMe's 15 fps is wrong
├── hands.py       wrist -> item crop; is anything in this hand
├── naming.py      the model call: count + kind, with the list and without,
│                  every raw reply cached to disk
├── scoring.py     catch rate and wrong rate, five of them, binned by crop size
└── shelf.py       gate 4: copied from ../concealment-poc/custody/shelf.py,
                   plus take-vs-put-back direction

tools/
├── cctv_frames.py already written — frames and a pixel ruler
├── crops.py       gate 1: cut the item-in-hand crops, tile them, look
├── label.py       gate 2: walk the crops, write kind and count to a CSV
└── score.py       run the scoring, print the table

app/
└── window.py      load a video, play it, box the item, show count and kind

tests/
├── test_merl.py   the copied 30 fps trap keeps its regression test
├── test_naming.py cache hit means no network; a bad reply is unknown, not a crash
├── test_scoring.py five separate numbers, never one
└── test_language.py no output string names a person, totals items, or accuses
```

**Structure Decision**: one flat package plus three tools and one window. No
`src/`, no layers, no services. This is a research project that has to reach a
yes or no; anything else is furniture.

## Complexity Tracking

No constitution violations. Nothing to justify.

One thing worth naming rather than hiding: **`merl.py` and `shelf.py` are
copied, not shared.** That duplicates about 650 lines with the sibling project.
The alternative — importing across two standalone research projects — would tie
their lifetimes together, and the constitution makes this one standalone on
purpose. Copying is the cheaper mistake, and each copy brings its regression
tests with it.
