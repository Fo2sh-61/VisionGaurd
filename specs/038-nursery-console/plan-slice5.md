# Implementation Plan: Nursery console — Slice 5 (Insights, reports and search)

**Branch**: `038-nursery-console` (worktree `E:\VG-nursery`), on top of slice 4 (`fd953c7`)
**Scope**: N5-FR-001..004 with the owner decisions of 16 Dec (spec, "slice 5" block). Contract:
`contracts/insights-api.md` (written first by the build, from `notes/insights-engine.md` §5.4).
Anchors: `notes/insights.md` (design), `notes/insights-engine.md`, `notes/insights-console.md`.

## Summary

Insights and the two reports are read-only views worked out from rows the engine already keeps
(room segments and alerts, incidents, staff register, pickup rows, danger scenes), plus one small
new write: children per room once a minute (`room_sample`). Comments are fixed rules that return
keys and numbers; the console turns them into English or Arabic. Reports open in a console reader
as A4 sheets and print from the browser. A notice "report ready" goes to the bell and, once a
Manager ticks it, by email. Search (Ctrl K) filters lists the signed-in role can already read.

## Decisions

| # | Decision | Why |
|---|---|---|
| R-D1 | `api/insights.py` mixin on `LiveStore` + pure `api/insights_rules.py`; endpoints `GET /insights`, `/reports/daily`, `/reports/weekly`, `/reports` — Manager-only by path. | Copy of slice 4's shape; no new store for the figures. |
| R-D2 | Each block carries `state` live / unavailable / noData with a reason; a figure without data is `null`, never 0; a room-day needs 10 min measured, a comparison 3 recorded days. | Rules 4, 5, 7. |
| R-D3 | Targets are fixed constants (design's numbers) sent with each figure. | Owner. |
| R-D4 | Week = the nursery's working week from Settings. Insights: Today / this working week so far / this month so far. Weekly report = last full working week, compared with the one before. | Owner. |
| R-D5 | Reports rebuilt on every open, footer "figures as of HH:MM"; `final: false` before the report time ("so far, as at HH:MM"). Each report open writes an audit entry first. | Owner; rule 11 spirit. |
| R-D6 | Comments are `{key, params}` from fixed rules with named thresholds; no causes the box cannot know. Follow-ups are suggestions with blank Owner / By columns. No absence reasons, parents messaged, last week's actions, reviewer names or design sample data. | N5-FR-002; rule 4. |
| R-D7 | New `room_sample` table (room, minute, children lo/hi, staff), written from a rooms-worker hook at most once a minute; occupancy and the true below-ratio share come from it; "no data yet" before it starts. | Nothing stored today can give occupancy. |
| R-D8 | Notice: alert kind `report` (off until a Manager ticks email), daily at the report time (Settings, default 16:30), weekly on the first working day after the week at 08:00; late up to midnight, then a logged skip. Plus a bell item for the Manager. Children's names are allowed (owner), but the notice needs only the date and a link. | Owner; N5-FR-003. |
| R-D9 | Console reader route for daily and weekly reports: A4 sheets, `@page A4`, `window.print()`; page count grows when tables are long. Language follows the console (Arabic right-to-left, draft wording). Insights "Export PDF" opens the reader (Daily for Today, Weekly for Week; hidden for Month). No new packages. | D has no reader; no PDF library. |
| R-D10 | Search (Ctrl K) in the TopBar, built in the console from `/rooms`, `/people` (Manager), `/incidents` (Teacher: today) and the page list; a 403 group is silently absent, a failed group says so. Off while a roll call runs. | N5-FR-004; the server already decides by path. |
| R-D11 | Phone: none in this slice. | No phone design. |

## Build order

1. **Contract** (one agent): `contracts/insights-api.md` with every wire type and endpoint.
2. **Engine**: rules + `room_sample` + mixin + endpoints + auth + notice + Settings keys; tests.
3. **Console** (parallel with 2, from the contract): Insights page, report reader (daily, weekly),
   Settings Reports rows, bell item, search overlay, Home links; strings EN/AR; parity.
4. Audit-fill rounds, verify, independent review, gates, by-eye check, commit.

## Gates

Full pytest (baseline at `fd953c7`: 4,097 passed, 7 skipped; known: model weights missing in this
worktree), tsc web + mobile, pyflakes, parity, numstat.
