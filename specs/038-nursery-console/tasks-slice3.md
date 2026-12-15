# Tasks: Nursery console — Slice 3 (People and Pickup)

Plan: `plan-slice3.md`. Contract: `contracts/pickup-api.md`. Anchors: `notes/pickup*.md`.
Story: US3 (spec "Slice 3 — People and Pickup"). No commit until Mohamed's OK. Never run `dev.ps1`.

## Phase 1 — Engine core (LF)

- [x] S3-T001 [US3] `Child`/`Adult` types; sidecar `person_extra` + `person_link` with cascade; gallery `kinds` filter on `match` in `engine/vg/identity/`
- [x] S3-T002 [US3] Pure rules (looks, pair within 10 s, result, picture purge) + `PickupWorker` (door cameras, inside the window) in `engine/vg/features/pickup.py`
- [x] S3-T003 [US3] `PickupStore` (`pickup_event`, check columns, picture expire) in `engine/vg/events/pickups.py`; unit tests `engine/tests/test_pickup_core.py`

## Phase 2 — Engine wire

- [x] S3-T004 [US3] Schemas, `/people/{id}/profile`, links, ending, enrolment profile; `/pickups*`; door kind; Settings windows + picture days in `api/schemas.py`, `api/app.py`, `api/live.py`, `settings_store.py`
- [x] S3-T005 [US3] Auth paths (Teacher check, today-only in handler, export Manager); existing recogniser `Staff` only; attendance/Teams/last-seen leave out children and adults
- [x] S3-T006 [US3] Alerts `pickupNotAllowed` / `pickupNotSure`, attention `pickup`, health `pickup` + `pickupAgeEngine`, replace every `pickup` stub; tests `engine/tests/test_pickup_api.py`, update slice-1 tests

## Phase 3 — Console

- [x] S3-T007 [P] [US3] Types, wire, api; `i18n/v2/pickup.ts` + people strings; parity list
- [x] S3-T008 [US3] People: type chips, Child/Adult, profile panel, links with end dates, ending tile, enrol steps with profile
- [x] S3-T009 [US3] Pickup log page + panel + teacher check + picture; door kind on the camera; Settings rows
- [x] S3-T010 [US3] Home tiles and Pickup card, bell kind `pickup`, Health rows, untrue strings removed; mobile parity, phone People hides children

## Phase 4 — Check

- [ ] S3-T011 Review, completeness audit, wire probe, fix
- [ ] S3-T012 Gates + HDA face test + by-eye check

## Build notes (T001-T010)

- The contract now shows the shapes as built. Differences from the first draft: Settings windows are
  nested `arrivalWindow` / `pickupWindow` `{from, to}` with `unknownPictureDays`; the enrolment
  profile carries `children: [{childId, validUntil}]`; the door is `PUT /cameras/{id}/door` and is
  read back as `doorKind` on the camera.
- Rule fixed in code and docs: a face below the sure line is always `notSure/lowScore`, never
  `notAuthorised`. An unknown face with a child is `notSure/unknownFace` with the picture kept; no
  "unknown adult" alarm until the owner's adult-or-child model.
- Open: tested on generated vectors only, never a real door camera or a real nursery video. T011
  (review, wire probe) and T012 (gates, face test, by-eye check) are not done. Parent messages and
  the unknown-adult alarm stay off.
