# Implementation Plan: Ask that talks

**Branch**: `console-v2-jetson` (no new branch) | **Date**: 2026-11-22 | **Spec**: [spec.md](spec.md)

## Summary

Ask gets a second model call that **writes the reply** after the lookup has run, from the real result given to it as masked facts. A pure **truth check** drops any reply that states a number, time, date, person, plate or place that isn't in those facts; the console then falls back to today's bubble. The choosing call (router) is untouched, so its measured 95%/98% isn't put at risk. About 16 lookups are added, so Ask covers every v2 feature, setting and support question ([vg-study.md](vg-study.md)). Both apps show `reply` when it's there.

## Technical Context

**Language/Version**: Python 3.11 (engine), TypeScript/React (console `web/`, phone `mobile/`)
**Primary Dependencies**: llama.cpp `llama-server` + Gemma 4 E2B gguf (existing), FastAPI, Pydantic
**Storage**: none new
**Testing**: pytest (`conftest` stubs `model_for`; the writer gets a fake too), `engine/tools/ask_corpus.py` for real-model measuring
**Target Platform**: Windows dev PC (RTX 2080) now; new Jetson later
**Project Type**: web service + two web front ends
**Performance Goals**: whole answer ≤ 6 s (SC-006); router unchanged
**Constraints**: offline; names never reach the model; the cameras never slow down; same model (E2B), swappable by one setting (already `ask.local.weights`)
**Scale/Scope**: one question at a time per box (`-np 2` = one choose slot + one write slot)

## Constitution Check

| Rule | How this plan keeps it |
|---|---|
| 4/5 Never untrue, no false precision | Truth check before any reply is shown; on failure, today's code-built text. Counting facts carry "summed across cameras" into the facts block, so the writer is told. |
| 1/2 Face vs clothing, no recognition-tracking | Writer only sees results that already respect this; no new binding. |
| 7/8 Honest degradation | Writer down → `reply` null → today's bubble with the reason. |
| 11 Audit first | Same single audit row, written before the router call; the check result is appended to its `detail`. |
| Permissions by path | New lookups set `reads`; `requires_admin` and licence checks run unchanged. |
| Offline, names masked | Facts use placeholders; unmasking happens after the check. |

**Gate: pass.** No violations.

## Project Structure

```text
specs/031-ask-that-talks/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md  context.md
└── contracts/ask.md

engine/vg/ask/
├── writer.py        NEW  facts_for(answer, note, situation) + Writer.write(masked q, history, facts) -> str | None
├── truth.py         NEW  check(reply, facts, question, history, site_words) -> (ok, first_bad)   (pure)
├── local.py         two slots (-np 2, -c doubled), id_slot per call; LocalWriter beside LocalParser
├── menu.py          + the 16 lookups in vg-study.md §3
├── howto.py         NEW  the how-it-works sheet, read from the console's own on-screen text
└── parser.py        build_writer() beside build_parser()
engine/vg/api/
├── schemas.py       AskAnswer.reply
└── store.py         MockStore.ask: after the outcome is known, one writer call -> check -> unmask -> reply
engine/tools/ask_corpus.py   + --write mode: runs the writer, reports check pass rate + variety (SC-002/003/005)
engine/tests/
├── test_ask_truth.py    NEW  the check, both languages, digits, words, placeholders
├── test_ask_writer.py   NEW  store.ask with a fake writer: reply shown / dropped / model down
└── data/ask_refusals.yaml, ask_smalltalk.yaml   NEW  SC-004 / SC-005 sets
web/src/   services/wire.ts, app/askWords.ts, components/v2/AskPanel.tsx, app/askChat.ts
mobile/src/ services/wire.ts, app/askWords.ts, pages/Ask.tsx, app/askChat.ts
```

**Structure Decision**: Everything stays behind the Ask seam. The writer, like the parser, gets only strings: it can't reach the store. `store.ask` stays the single orchestration (`LiveStore.ask is MockStore.ask` still holds).

## Order of work (smallest working slice first)

1. `truth.py` + its tests (pure, no model).
2. `writer.py` facts block + fake writer + `store.ask` wiring + `reply` on the wire. Tests green with the fake.
3. Real writer in `local.py` (two slots). Measure on the dev PC: router on wide + hold-out unchanged, writer check pass rate, variety, latency.
4. Console + phone show `reply`. `npx tsc -b --force` in both.
5. New lookups in batches of ~4 (stations, zones, attention, counting first: the compound customer's needs), each with router examples + wide-corpus rows, re-measured on wide + hold-out. If the router drops below 95%, split choosing into feature → lookup.
6. Refusal and small-talk sets; Mohamed judges SC-005 by eye.

## Complexity Tracking

None.

---

## Part 2: interactive replies and confirmed actions (added 22 Nov 2026)

### Design

**Pieces ("blocks") ride on the answer.** `AskAnswer.blocks: list[AskBlock]`, one wire type per kind (`table`, `chart`, `clip`, `choices`, `card`, `camera`, `form`, `timeline`, `photos`, `suggestions`, `live`, `action`). Each lookup in `menu.py` gets a `blocks(result, params)` builder that returns the blocks it CAN show, filled from its own result: code only, never the model.

**The model picks, code fills.** The writer ends its reply with one line, `SHOW: table, chart` (plus `CHOICES: Today | Yesterday | This week` and up to 3 `NEXT:` questions). `writer.py` strips that line, keeps only kinds the lookup offered, and falls back to the lookup's default when the line is missing or junk. Choice and next-question labels are the model's words; they are questions to send, not facts, so they're checked only for invented names/numbers like the reply.

**Actions run on the server, from an allow-list.** New `vg/ask/actions.py`: each action has an id, the API path it stands for (so `requires_admin` and the licence check apply exactly as for the page), the store call, a code-built summary of what will change, whether it can be undone, and its undo. Two ways in:
1. **Buttons:** a card or table row offers the actions that fit it (an alert → Acknowledge; a car inside → Mark gone; an absence → Excuse). Built by code from real ids.
2. **Asked for:** the router's `action` kind (a refusal today) now names an action id and its parameters, like a lookup. The store resolves it to a real target and returns an `action` block, but **runs nothing**.

The console shows the action block as a card: what will change, Confirm and Cancel. Confirm → `POST /ask/actions {action, target, token}`. The server re-checks permissions, writes the audit row first (`via Ask`), runs the store call, and returns the result plus an undo token when undoable. The token is issued with the block, single-use, and expires in 5 minutes, so a confirm is always for exactly what was shown.

**Clips and stills** reuse what exists: `/ask/clips` jobs (already used by the row clip button), breach and pass snapshots, and `CameraFrame` for the live tile (`detections={false}` unless the answer's feature draws names on its own page).

**Live pieces and Pin:** a `live` block names its lookup and parameters; the chat re-asks it every 10 s **without the model** (`POST /ask/refresh`: runs the lookup and rebuilds the blocks, no writer). Pin stores that same `{query, params}` on the Home page (browser storage first; a server list once Mohamed wants it shared across devices).

### Source

```text
engine/vg/ask/blocks.py    NEW  block builders shared by lookups (table, chart, timeline, card, photos)
engine/vg/ask/actions.py   NEW  the action allow-list: id, reads path, run, summary, undo
engine/vg/ask/menu.py      each lookup: blocks(result, params) + row actions
engine/vg/ask/writer.py    SHOW/CHOICES/NEXT line: parse, filter, defaults
engine/vg/ask/local.py     router: kind "action" names an action id + params
engine/vg/api/schemas.py   AskBlock kinds, AskActionRequest/Result, AskRefreshRequest
engine/vg/api/store.py     ask(): blocks + action blocks; ask_action(); ask_refresh()
engine/vg/api/app.py       POST /ask/actions, POST /ask/refresh
web/src + mobile/src       components/ask/: Table, Chart, Clip, Choices, Card, CameraTile, Form, Timeline, Photos, ActionCard; askWords renders blocks
engine/tests/test_ask_blocks.py, test_ask_actions.py   NEW
```

### Order of work

7. Wire + renderer skeleton, **table** (sort, export), **choices**, **suggestions**. Both apps.
8. **Chart**, **live** refresh, **Pin to Home**.
9. **Clip inline**, **photo strip**, **timeline**, **cards**, **live camera tile**.
10. **Actions**: allow-list (start: acknowledge alert, acknowledge station absence, mark car gone, excuse absence, pause/resume zone, add/edit registered car, dismiss gate alert), confirm card, token, audit, undo; router `action` kind; **forms**. Then widen the allow-list to the rest of the pages' actions in batches, each with its test.
11. Measure: SC-007..SC-010, router wide + hold-out again.

### Constitution, part 2

Actions: never without a confirm tap; server re-checks the path rule and the licence; audit before running; weapon detections are never deleted and still wait for a human. Overlays: the live tile draws the answer's own feature (rule 3). No untrue pieces: every block value comes from the store.

---

## Part 3: memory indicator and past chats (added 22 Nov 2026)

**Memory percentage, from the engine.** `history_block` already decides what the model sees: the newest exchanges that fit `HISTORY_CHARS` (1,800 characters), at most 10. It will report what it kept. `AskAnswer.memory = {percent, forgetting}`: percent = the larger of characters used / `HISTORY_CHARS` and exchanges / 10. `forgetting` = an earlier exchange was left out. The chat draws a small ring by the input: amber at 80% with "Start a new chat?", red at 100% with "Ask is forgetting the start of this chat" and a New chat button. Computed where the cut happens, so the number can't drift from the truth.

**Past chats on the box.** New table `ask_chats (id, account, title, created_at, updated_at, messages_json)` in the existing database, via `vg/ask/chats.py` (copy `ask/usage.py`'s connection handling). The chat saves itself after each answer: `POST /ask/chats/{id}` with its messages (POST, not PUT: the consoles' HTTP client has no PUT). The title is the first question, cut to 60 characters. On save, everything past the account's 10 newest is deleted. `GET /ask/chats` (list, newest first), `GET /ask/chats/{id}`, `DELETE /ask/chats/{id}`. The account always comes from the session, never the request, so nobody can read another's chats. Deleting a user deletes their chats (`AskChats.delete_account`; as built, accounts are only ever disabled, so nothing calls it yet). The list is an **openable sidebar inside the Ask chat**, like other chatbots: a button at the top of the chat opens it; it lists the past chats (title and day, newest first) with New chat at the top, highlights the open one, and offers delete on each. On the console it slides in from the chat's start edge (right in Arabic) over the conversation: the Ask panel is about 300 px wide, too narrow to show both side by side. On the phone it is a drawer over the chat, closed by a tap outside or a swipe.

**Source:** `engine/vg/ask/chats.py` (new), `parser.py` (`history_block` reports kept/total), `schemas.py` (`AskMemory`, `AskChat*`), `store.py`/`live.py` (chat store), `app.py` (4 routes), `askChat.ts` + the Ask panel/page in both apps, `engine/tests/test_ask_chats.py` (new).
