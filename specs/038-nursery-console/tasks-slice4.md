# Tasks: Nursery console — Slice 4 (Incidents and the emergency roll call)

Plan: `plan-slice4.md`. Contract: `contracts/incidents-api.md`. Anchors: `notes/incidents*.md`.
Story: US4 (spec "Slice 4 — Incidents and the emergency roll call"). Committed on Mohamed's OK (16 Dec), before his by-eye check.

## Phase 1 — Engine core (LF)

- [x] S4-T001 [US4] `incident_note` + `camera_outage` tables and methods (no DELETE), outage writer thread independent of the alert sender, in `engine/vg/alerts/store.py` (+ thread start/stop in `api/app.py`)
- [x] S4-T002 [US4] `alerted_at` on danger scenes in `engine/vg/events/zones.py`; door kind `exit` in `engine/vg/events/pickups.py`
- [x] S4-T003 [US4] `RollCallStore` in `engine/vg/events/rollcalls.py`; `PickupWorker` roll-call hook (all door kinds read during a call, windows ignored, exit doors idle otherwise, once per sure person) in `engine/vg/features/pickup.py`; tests `test_rollcall_store.py`, `test_rollcall_door.py`, `test_incidents_store.py`

## Phase 2 — Engine wire

- [x] S4-T004 [US4] Schemas; `LiveStore` incidents (derive, status, response, tiles, CSV) and roll call (members, marks, doors, reading); MockStore empties; capabilities
- [x] S4-T005 [US4] Routes `/incidents*`, `/rollcalls*`, `DoorKind`; auth paths; tests `test_incidents_api.py`, `test_rollcall_api.py`, `test_authorisation.py` rows

## Phase 3 — Console

- [x] S4-T006 [P] [US4] Types, wire, api; `i18n/v2/incidents.ts` EN/AR; parity list
- [x] S4-T007 [US4] Incidents page: period switch (Manager), filters, four tiles, table, detail panel (ack, note, clip only when saved), CSV export; Teacher today-only note; remove the NotRunning stub and Manager-only route
- [x] S4-T008 [US4] Header "Emergency roll call" button + confirm + overlay (out / not out yet by room, staff group, timer, hand mark/undo, add someone, end with confirm, honest door lines)
- [x] S4-T009 [US4] Exit door type in Camera sources; bell "See all in Incidents"; nav badge; mobile parity

## Phase 4 — Check

- [x] S4-T010 Review, completeness audit, wire probe, fix
- [ ] S4-T011 Gates + by-eye check (gates green: 4,097 passed, only the missing model weights fail; my by-eye check done; Mohamed's still open)

## Build notes (T001-T010)

- Built by workflow (24 agents: engine and console chains, 3 audit-fill rounds; verify 810 tests
  green, wire probes match). Then 3 known gaps fixed (Teacher "Add someone" through the new
  `GET /rollcalls/{id}/candidates`, the staff-note notice, the old probe's double sign-up) and an
  independent review: 13 defects confirmed, all fixed (no person ids in audit lines, Teacher can
  open an outage that ended today, roll-call staff = type Staff only, crafted ids give 404 not
  500, the timer uses the box's clock via `elapsedSeconds`, Arabic shows no engine English, and
  six console fixes).
- By eye on the clip (16 Dec): the dev proxy lacked `/incidents` and `/rollcalls` (fixed in
  `web/vite.config.ts`); a roll call on a site with no name read "Emergency roll call ·" (now
  "Whole site"); an empty list said "Everyone on the list is marked out" (now "Nobody is on the
  list"). Week view lists yesterday's real can't-confirm moments; acknowledge + note resolve one
  automatically; average response shows the real time; exit door option present; Arabic renders.
- Open: no enrolled people on this PC, so face and hand marks were checked by tests only; Teacher
  role not seen by eye; the Jetson cost of exit doors during a call is not measured.
