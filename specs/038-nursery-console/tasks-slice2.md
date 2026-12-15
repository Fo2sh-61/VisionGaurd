# Tasks: Nursery console — Slice 2 (Rooms)

Plan: `plan-slice2.md`. Contract: `contracts/rooms-api.md`. Anchors: `notes/rooms*.md`.
Story: US2 (spec "Slice 2 — Rooms"). No commit until Mohamed's OK. Never run `dev.ps1`.

## Phase 1 — Engine core (pure rules, LF)

- [x] S2-T001 [US2] Floor ruler: build/validate from 2 marks, height-in-cm of a body, refusals with sentences, in `engine/vg/floor.py`
- [x] S2-T002 [US2] Rooms worker + pure rules (people-in-view range, walking size class, by-height range, staff-by-face gate, agreement, state, below target, episodes) in `engine/vg/features/rooms.py`
- [x] S2-T003 [US2] Unit tests for every rule in `engine/tests/test_rooms_core.py`

## Phase 2 — Engine wire (after Phase 1)

- [x] S2-T004 [US2] Store with tables `room`, `room_segment`, `room_count`, `room_alert` in `engine/vg/events/rooms.py`
- [x] S2-T005 [US2] Feature id `rooms` in every list (notes/rooms-engine.md §9), worker started and rated in `engine/vg/api/live.py`
- [x] S2-T006 [US2] Wire types in `engine/vg/api/schemas.py`; endpoints in `engine/vg/api/app.py`; `LiveStore` methods in `engine/vg/api/live.py`; `MockStore` answers empty in `engine/vg/api/store.py`
- [x] S2-T007 [US2] Path permissions (`/rooms` Manager-only writes, `/rooms/{id}/count` Teacher too) in `engine/vg/auth/deps.py`
- [x] S2-T008 [US2] Alert kind `room` (catalogue, defaults, attention items, untested line), `rooms` overlay branch above face boxes, health rows `rooms` + `roomAgeEngine` in `engine/vg/alerts/*`, `engine/vg/api/live.py`
- [x] S2-T009 [US2] API tests in `engine/tests/test_rooms_api.py`; update the slice-1 health test in `engine/tests/test_nursery_slice1.py`

## Phase 3 — Console (parallel with Phase 2, from the contract)

- [x] S2-T010 [P] [US2] Types, wire parsing, api calls in `web/src/types.ts`, `web/src/services/wire.ts`, `web/src/services/api.ts`; strings in `web/src/i18n/v2/rooms.ts` (+ index, parity list)
- [x] S2-T011 [US2] Rooms page: tiles, chips, legend, cards with range, ratio, timeline (hatch for not watched), note, in `web/src/pages/Rooms.tsx` + `web/src/styles/v2/rooms.css`
- [x] S2-T012 [US2] Room panel: Now (state, since, sources tiles, agree/differ, teacher's number Set, untested line, acknowledge, pause with reason) and History, in `web/src/components/rooms/RoomPanel.tsx`
- [x] S2-T013 [US2] Room editor (AreaEditor kind `room`, places, ratio, alone delay, notify) and floor ruler block in `web/src/components/rooms/RoomEditor.tsx`
- [x] S2-T014 [US2] Home: Supervision and Alone-today tiles, Today across rooms strips, Rooms card; bell/attention kind `room`; sidebar badge; Settings room alert rows; Health row; route replaces NotRunning
- [x] S2-T015 [US2] Copy parity files to `mobile/src`, `python tools/check_parity.py` clean, mobile builds

## Phase 4 — Check

- [x] S2-T016 Review (rules 1–11, contract match, design match, line endings), fix
- [ ] S2-T017 Gates: pytest full, tsc web + mobile, pyflakes, parity, numstat; by-eye on the clip

## Notes from the build (15 Dec 2026)

- A network drop cut three builder agents short; two audit rounds plus a third (engine and
  wire) filled ~20 gaps. A wire probe (`notes/wire_probe.py`) checks engine JSON keys against
  what the console reads.
- Event log shows changes of state only: no "acknowledged by" rows and no "Watch clip" link,
  because the engine does not link recordings or acknowledgements to moments yet. The panel says so.
- Room alerts: email needs the room's tick AND the Settings row; the phone follows the Settings
  row; below-target goes to the bell only.
- Time outside a room's watched hours writes no segment; a paused room writes "not watched".
- By eye on the clip (12:13–12:18): add room, floor, card "Can't confirm a teacher", 2–3 people
  in view, teacher's number 3 → "Sources differ: not sure", Home sentence, Settings rows,
  Health rows, full-screen wall, nameless boxes. Fixed then: card button background, tiles
  wrapping with the panel open, Home "every room had a teacher" said when none was confirmed,
  `/rooms` missing from the dev proxy.
- Not checked: a real child, the floor ruler with a real person, children-alone on a real
  room video (SC-004), Arabic wording (draft), Teacher role by eye (server rules are tested).
