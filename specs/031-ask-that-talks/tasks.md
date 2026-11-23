# Tasks: Ask that talks

Order = plan.md "Order of work". `[x]` when done and tested.

## Slice 1: truth check (no model)
- [x] T01 `engine/vg/ask/truth.py`: `check(reply, allowed_text, site_names)` → `(ok, first_bad)`. Numbers (Western + Arabic-Indic digits, number words en/ar/franco 0–20), clock times, `PERSON_n`/`PLATE_n`, site names.
- [x] T02 `engine/tests/test_ask_truth.py`: passes true replies, catches each kind of invented fact, both languages.

## Slice 2: writer wiring (fake model)
- [x] T03 `engine/vg/ask/writer.py`: `facts_for(outcome, headline, rows, note, dictionary)` → masked facts text; `WRITER_RULES` prompt; `reply_for(...)` = write → check → unmask.
- [x] T04 `schemas.py` `AskAnswer.reply`; `store.py` `answer()` calls the parser's `write` when it has one (not when quota spent / model down); audit detail gets `-> reply ok|dropped: X`.
- [x] T05 `engine/tests/test_ask_writer.py`: reply shown; invented number → dropped, `reply` None, `say` kept; parser without `write` → unchanged; quota spent → writer not called; names unmasked in reply.

## Slice 3: real writer
- [x] T06 `local.py`: `-np 2`, `-c 2×`, `id_slot` 0/1; `LocalParser.write()` (temperature 0.8, random seed, max_tokens 220).
- [x] T07 `engine/tools/ask_write.py` (own tool, not `ask_corpus --write`): 34/36 shown, 0 untrue, variety 17/18, median 0.9 s. Router with two slots: wide 95.0% (unchanged), hold-out 100%.

## Slice 4: screens
- [x] T08 web + mobile `wire.ts` `reply`; `askWords.ts` shows `reply` in place of the fixed text; `askChat.ts` remembers `reply ?? say`; `check-api.ts` green; `tsc -b --force` both.

## Slice 5: lookups (vg-study.md §3), batches of ~4, re-measure after each
- [x] T08a FIRST (found live 22 Nov): "who came late today?" and "how many on site?" fail, because `attendance` needs a group/person and `headcount` a place. Whole site when none is named.
- [x] T09 Batch 1: `station_status`, `zone_status`, `attention_now`, `count_trend`. Router after it: wide 94.2% (262/278, below the 95% bar; 11 of 16 misses are old refusal misses), hold-out 98%. Real-model replies 12/12 shown.
- [ ] T10 Batch 2: `vehicle_visits`, `gate_traffic`, `gate_alerts`, `permits_expiring`
- [ ] T11 Batch 3: `camera_status`, `alert_setup`, `alerts_sent`, `licence_state`, `site_settings`
- [ ] T12 Batch 4: `who_did`, `people_not_seen`, `how_to` (+ `howto.py` sheet from the screens' text); attendance `left_early`/`excused`

## Slice 6: sets and sign-off
- [ ] T13 `ask_refusals.yaml` (40) and `ask_smalltalk.yaml` (30); SC-004/SC-005 runs
- [ ] T14 Full checks: pytest, tsc ×2, pyflakes; by-eye list in quickstart.md for Mohamed

## Part 2: interactive replies and confirmed actions (added 22 Nov 2026)
- [x] T15 Wire: `AskBlock` kinds + `AskAnswer.blocks`; renderer skeleton in both apps; `check-api` green
- [x] T16 Table (sort, export) + choices + suggestions; writer `SHOW/CHOICES/NEXT` line parsed and filtered
- [x] T17 Chart + live refresh (`POST /ask/refresh`, no model). Seen live 23 Nov: bars updated 3/0 -> 1/1 within one refresh. Also fixed: the Ask model stalled when started alongside the camera pipeline; it now waits 30 s (`hold_until_cameras_settle`).
- [ ] T17a Pin to Home (moved out of T17)
- [ ] T18 Clip inline + photo strip + day timeline + person/car cards + live camera tile
- [ ] T19 `actions.py` allow-list + `POST /ask/actions` (token, path rule, licence, audit first, undo) + action card with Confirm/Cancel
- [ ] T20 Router `action` kind -> action id + params; small forms
- [ ] T21 Widen actions to the rest of the pages' writes, in batches, each tested
- [ ] T22 Measure SC-007..SC-010; router wide + hold-out; Mohamed's 10-minute by-eye task

## Part 3: memory indicator and past chats (added 22 Nov 2026)
- [x] T23 `history_block` reports what it kept; `AskAnswer.memory {percent, forgetting}`; test SC-011
- [x] T24 Memory ring by the input (both apps): amber 80% "Start a new chat?", red 100% "forgetting" + New chat
- [x] T25 `ask_chats` table + `vg/ask/chats.py` + 4 routes, account from the session, last 10 per account; delete with the account; tests incl. SC-012 isolation
- [x] T26 Past chats as an openable sidebar inside the chat (console: slides in beside the conversation, start edge, RTL-aware; phone: drawer over the chat): list, open and continue, delete, New chat
