# Implementation Plan: Nursery console — Slice 4 (Incidents and the emergency roll call)

**Branch**: `038-nursery-console` (worktree `E:\VG-nursery`), on top of slice 3 (`4edebba`)
**Scope**: N4-FR-001..003 with the owner decisions of 16 Dec (spec). Contract:
`contracts/incidents-api.md`. Anchors: `notes/incidents.md` (design), `notes/incidents-engine.md`,
`notes/incidents-console.md`.

## Summary

Incidents is a list worked out on read from the rows the engine already keeps forever (room
alerts, danger-area scenes, pickup rows), plus two small new tables: camera outages (so a camera
that came back is still an incident) and a Manager's note. Acknowledge reuses `attention_ack`, so
one acknowledgement answers Home and Incidents. An emergency roll call is started from a header
button by any Manager or Teacher; door cameras (arrival, pickup and a new exit type) move people
to "Out safely" while it runs, and staff can mark by hand.

## Decisions (smallest mechanism per requirement)

| # | Decision | Why |
|---|---|---|
| I-D1 | Incidents derived on read, never copied. New tables `incident_note` and `camera_outage` in the alert store; no `DELETE` on either. | Source rows are already kept forever; a copy could drift. |
| I-D2 | Incident id = Home's attention id; acknowledge writes `attention_ack` (audit first). A teacher's check on a pickup row also counts as the acknowledgement. | One act, both pages agree; a teacher is not asked twice. |
| I-D3 | Status: open → acknowledged → resolved **automatically** when acknowledged and the moment has ended (room episode over, person left the area, camera back, pickup row = instant). A roll call is resolved when it ends. No Resolve button. | Owner, 16 Dec. |
| I-D4 | Teacher: today only (handler, like `_pickup_day`), may acknowledge. Note and CSV export are the Manager's (by path). | Owner, 16 Dec; D. |
| I-D5 | Every raised alert is an incident (no 5/15 min filter; D's rule line dropped). The In-app chip in Settings only controls Home and the bell. | N4-FR-001. |
| I-D6 | Danger scenes get `alerted_at` (small column migration) so the response time starts at the alert, not the entry. | Rule 5. |
| I-D7 | Clip only where a danger-area clip was really saved; every other kind says "No clip". No PDF. Average response = real mean of acknowledged ones, "No data yet" when none. | N4-FR-002, rule 4. |
| I-D8 | Unknown-adult tile and chip wait for the owner's model. Four tiles: Open, Children alone, Danger areas, Average response. | Switched-off slot. |
| I-D9 | One roll-call flow: header button "Emergency roll call" for both roles, confirm, every signed-in console shows it (poll). The Staff attendance "Roll call" button is not built. No phone push in this slice. | Owner default; N4-FR-003. |
| I-D10 | List = every enrolled child grouped by room from People (seen arriving today first; others "not seen arriving today"; children picked up today start as out) + staff seen today with last-seen time. Hand "Add someone". | Owner, 16 Dec: nobody can be missing. |
| I-D11 | New door type `exit`. While a roll call runs, every door camera (arrival, pickup, exit) reads faces even outside its hours; a sure face (slice 3's sure line) marks that person out once. Exit doors read nothing outside a roll call. Unknown faces only counted. | Owner, 16 Dec; Jetson cost zero when idle. |
| I-D12 | Hand mark and undo, each an event with who; "Out" never says "automatic" for a hand mark; "not out yet" means "not seen at a door", never "inside". | Rule 4; the worst failure is a list that looks complete. |
| I-D13 | Incident rows carry no person names (place only); the Pickup row holds names. Audit lines carry ids, not children's names. CSV has no child's name. | Privacy of minors. |

## Build order

1. **Engine core** (LF): alert store tables + outage writer; `events/rollcalls.py`; zone
   `alerted_at`; door kind `exit` + `PickupWorker` roll-call hook; pure status/response rules; tests.
2. **Engine wire**: schemas, `/incidents*`, `/rollcalls*`, LiveStore, auth paths, capabilities,
   MockStore empties; tests.
3. **Console** (parallel with 2, from the contract): Incidents page + detail panel, header roll-call
   button + overlay, exit door type in Camera sources, bell footer, nav badge, strings EN/AR,
   parity copies; remove the "not running yet" stub.
4. Review, completeness audit, wire probe, gates, by-eye check on the clip.

## Gates

Full pytest (baseline at `4edebba`: 3,890 passed, 7 skipped; known: `test_config` model weights
missing in this worktree, flaky recording test), tsc web + mobile, pyflakes, parity, numstat.
