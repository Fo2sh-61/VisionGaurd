# Implementation Plan: Nursery console — Slice 2 (Rooms)

**Branch**: `038-nursery-console` (worktree `E:\VG-nursery`), on top of slice 1 (`8a3b754`)
**Scope**: N2-FR-001..011 in spec.md. Contract: `contracts/rooms-api.md`. Facts and anchors:
`notes/rooms.md` (design), `notes/rooms-engine.md`, `notes/rooms-console.md`. Research: R1, R2.

## Summary

Each room is a floor drawn on one camera. A new `rooms` worker decides, at every check, whether a
staff face says a teacher is there, and keeps four child-count sources apart (teacher's number,
people in view, height while walking, staff by face). The Rooms page, its panel and editor, Home's
room tiles and strip, the bell and Settings rows become real. Nothing about a child is named,
stored or logged.

## Decisions (smallest mechanism per requirement)

| # | Decision | Why |
|---|---|---|
| R-D1 | New feature id `rooms` everywhere a feature is listed (checklist: rooms-engine.md §9). Creating a room adds `rooms` to its camera with `_ensure_feature`. | Rule 9: no feature borrows another's switch. `counting` stays the office people counter. |
| R-D2 | New store `events/rooms.py` with tables `room`, `room_segment`, `room_count`, `room_alert`. Not `areas.KINDS`. | `AreaStore` forces zone/station fields (rooms-engine.md §2). |
| R-D3 | `engine/vg/floor.py` holds the ruler; `features/rooms.py` holds the worker and the pure rules in the contract, each a small function. | Four-files rule; rules testable without a camera. |
| R-D4 | Bodies are followed only between consecutive checks by nearest feet, for "walking" and p90 height. Nothing is kept after a body leaves; no tracker id; no `TrackingWorker`. | Rule 2; ByteTrack split one person into 4 IDs in 13 s (R2). |
| R-D5 | Staff face check gated to every 5th check, whole gallery, accept `Staff` only (any staff, owner 15 Dec). Non-staff faces discarded at once. | R1 cost; N2-FR-004. |
| R-D6 | "Children alone" needs the ruler (it needs child-sized bodies). Without a ruler the room says "can't confirm a teacher", and the editor says why. Alerts are on (owner, 15 Dec) with the "not yet checked on a real room video" line everywhere an alone state or alert shows. | N2-FR-008, N2-FR-011, rule 5. |
| R-D7 | Below target is info only: the room stays OK; amber info line on card and panel; a bell item after 5 min, not in Home's list or the badge. | Owner, 15 Dec. |
| R-D8 | Not watched draws the design's diagonal hatch; "No one seen" gets its own chip and plain grey. | Owner, 15 Dec. |
| R-D9 | The teacher's number is set on the room panel in the console ("Set" on its tile), both roles. Phone: parity copies only, no Rooms screen. | Owner, 15 Dec; no phone design. |
| R-D10 | Floor ruler lives in the room editor under the drawing buttons: "Measure here" twice (engine reads the one standing body), type each person's height, Save. | No design for it (rooms.md §4); smallest fit. |
| R-D11 | Adult-or-child engine: one System health row "Off · no model supplied". Nothing on Rooms. | N2-FR-010. |
| R-D12 | Full screen: the existing camera wall, filtered to room cameras, badge "{range} children". | Reuse; rooms.md §7. |
| R-D13 | Room camera picture uses `detections={false}` plus the nameless `rooms` overlay only. | N2-FR-004, rule 1, rule 3; `_boxes` trap (rooms-engine.md §0.4). |

Defaults taken (owner may overturn after the by-eye check): alone delay 30 s; can't-confirm alert
after 5 min; below-target alert after 5 min; teacher's number stale after 90 min; supervised %
counts can't-confirm minutes against the room (design's rule, said in a tooltip).

## Constitution check

Face names (only staff, only by face) ✓ · tracking carries nothing ✓ · each feature its own overlay
✓ · nothing untrue (ranges, "not measured yet", "untested" line) ✓ · geometry in fractions ✓ ·
degradation is payload (`notWatched` + why) ✓ · subsystem failure shows in Health ✓ · rooms needs
no other feature switched on ✓ · audit before write and before ack ✓.

## Build order

1. **Engine core** (LF only): `floor.py`, `features/rooms.py`, `tests/test_rooms_core.py`.
2. **Engine wire** (after 1): `events/rooms.py`, schemas, endpoints, `live.py`, `auth/deps.py`, alert
   kind `room`, health rows, feature id checklist, overlay branch, `tests/test_rooms_api.py`; fix the
   slice-1 test that expects the rooms row to say "Not running yet".
3. **Console** (in parallel with 2, from the contract): wire/types/api, `i18n/v2/rooms.ts`,
   `pages/Rooms.tsx` + card + panel + editor + ruler + timeline; then Home tiles and strip,
   attention kind `room`, bell, sidebar badge, Settings rows, Cameras feature badge, Health view;
   parity copies to mobile so it still builds.
4. Review (five lenses), fix, gates, by-eye check on the clip, then Mohamed.

## Gates

`python -m pytest engine` (baseline 3,534 passed, 14 skipped at `8a3b754`; flaky recording test
rerun alone) · `npx.cmd tsc -b --force` in web and mobile · `python -m pyflakes engine/vg
engine/tools engine/tests` · `python tools/check_parity.py` · `git diff --numstat
--ignore-space-at-eol` matches `--numstat` (no line-ending rewrites).
