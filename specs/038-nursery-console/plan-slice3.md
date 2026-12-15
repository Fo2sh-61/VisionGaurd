# Implementation Plan: Nursery console — Slice 3 (People and Pickup)

**Branch**: `038-nursery-console` (worktree `E:\VG-nursery`), on top of slice 2 (`685a449`)
**Scope**: N3-FR-001..007 with the owner decisions of 15 Dec (spec). Contract:
`contracts/pickup-api.md`. Anchors: `notes/pickup.md` (design), `notes/pickup-engine.md`,
`notes/pickup-console.md`.

## Summary

People holds staff, children and authorised adults, with families, links and end dates. Door
cameras (arrival or pickup) recognise children and adults only inside their windows, pair them
within 10 s and write one Pickup log row per child. Not authorised and not sure are alerted and
held for a teacher's check. The unknown-adult alarm and its adult-or-child engine are a
switched-off slot.

## Decisions (smallest mechanism per requirement)

| # | Decision | Why |
|---|---|---|
| P-D1 | `Child` and `Adult` person types; profile and links in sidecar tables of the gallery DB with `ON DELETE CASCADE`. | Removal erases everything in one delete (N3-FR-002). |
| P-D2 | Links picked per child with an inclusive end date. | Owner, 15 Dec. |
| P-D3 | New `PickupWorker` (four-file rule): face pipeline + gallery only, door cameras only, inside the window. Existing recogniser restricted to `Staff`. | N3-FR-003; Jetson capacity (door faces are the cost). |
| P-D4 | Pair and result are pure functions (contract), no tracker id. | Rule 2; testable. |
| P-D5 | One row per child; Teacher today-only enforced in the handler. | Owner; N3-FR-006. |
| P-D6 | Unknown face with a child → `notSure/unknownFace` + kept face crop (30 days). No unknown-adult alarm. | Owner waits for the age model. |
| P-D7 | Match shown as words ("Sure" / "Not sure"), never a percent. | Rule 5: a similarity score is not a probability. |
| P-D8 | No picture for other "not sure" rows. | Keeps children's faces off disk. |
| P-D9 | No clip column, no WhatsApp fields; one saved "Phone" field ("Saved for later. No message is sent yet."). Rush chart and late-by-family wait for slice 5. | Rule 4; scope. |
| P-D10 | Children and adults left out of attendance, Teams and staff last-seen. | Regression found in the map. |
| P-D11 | Phone app: parity copies only; its People screen must not list children. | No phone design. |
| P-D12 | Test data: Roboflow "daycare" v2 (CC BY 4.0), 3,300 nursery CCTV stills with adult/child boxes, at `E:\VG-testdata\daycare`. Used for the Rooms people range and by-eye checks; never committed. | Owner, 15 Dec. |

## Build order

1. **Engine core** (LF): person types + sidecar store + gallery `kinds` filter; `features/pickup.py`
   pure rules + worker; `events/pickups.py`; tests.
2. **Engine wire**: schemas, endpoints, LiveStore, auth paths, door table, Settings windows and
   picture days, alerts and attention, health rows, attendance filters, replace every `pickup`
   stub; tests (update slice-1 tests that expect "not running yet").
3. **Console** (parallel with 2, from the contract): People (types, profile, links, ending tile,
   enrol steps), Pickup log page and panel with the check, door kind on Cameras, Settings rows,
   Home tiles and card, bell, parity copies.
4. Review, completeness audit, wire probe, gates, HDA test, by-eye check.

## Gates

As slice 2: full pytest (baseline 3,681 passed, 7 skipped at `685a449`; known: flaky recording
test, missing model weights in this worktree), tsc web + mobile, pyflakes, parity, numstat.
