# Tasks: Nursery console — Slice 5 (Insights, reports and search)

Plan: `plan-slice5.md`. Contract: `contracts/insights-api.md`. Anchors: `notes/insights*.md`.
Story: US5 (spec "Slice 5 — Insights, the daily and weekly reports, and search"). Committed after
all gates pass (owner: commit, then continue).

## Phase 0 — Contract

- [x] S5-T001 Write `contracts/insights-api.md` from the notes and the plan (wire types, endpoints, auth, comment keys, targets, states)

## Phase 1 — Engine

- [x] S5-T002 [US5] `api/insights_rules.py` (pure rules, targets, thresholds, report ref) + tests `test_insights_rules.py`
- [x] S5-T003 [US5] `room_sample` table + rooms-worker hook (once a minute per room) in `events/rooms.py`, `features/rooms.py`, `api/app.py`; tests
- [x] S5-T004 [US5] `api/insights.py` mixin: insights, daily_report, weekly_report, report list; schemas; routes; auth (`/insights`, `/reports` Manager-only); audit on report open; tests `test_insights_api.py`, `test_authorisation.py` rows
- [x] S5-T005 [US5] Notice: alert kind `report`, daily/weekly ready gate shared with the endpoint, Settings keys `daily_report_time`, `weekly_report_time`; tests

## Phase 2 — Console

- [x] S5-T006 [P] [US5] Types, wire, api; `i18n/v2/insights.ts` EN/AR; parity list
- [x] S5-T007 [US5] Insights page (Today / Week / Month, the five sections, states, links); remove the NotRunning stub
- [x] S5-T008 [US5] Report reader: Daily and Weekly, 4+ A4 sheets each, print; Settings Reports rows; bell item; Home links
- [x] S5-T009 [US5] Search (Ctrl K) overlay in the TopBar

## Phase 3 — Check

- [x] S5-T010 Audit, wire probe, independent review, fix
- [x] S5-T011 Gates + by-eye check (gates green except 2 known; Mohamed's by-eye check still open)

## Build notes (16 Dec)

- Built by workflow wf_e4c0a07a-ac5 (34 agents, 99 min): contract, engine and console chains, 3 audit/fill
  rounds (42 gaps found, real ones fixed), verify, independent review (7 defects confirmed, all fixed).
- My follow-ups: delivery reason `reportMissed` had no console label (added EN/AR); by eye on the clip:
  a room at 0 % read "Covered" (room status now "unconfirmed" when any can't-confirm time keeps it below
  99 %; regression test), staff/pickups blocks blamed "no room was watched" (neutral reason now), two
  summary tiles both read "came", "1 alerts" wording, rooms column header missing "places".
- `test_rooms_api::test_attention_follows_the_newest_episode_not_an_old_answer` fails at this hour on
  the slice 4 commit too (time of day), not caused by slice 5.
- Not checked: printing on paper, Arabic by eye, the Teacher view by eye, the email notice (no mail
  account on the dev PC), occupancy with real counts (the clip room has no ruler).
