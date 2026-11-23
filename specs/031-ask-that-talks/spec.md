# Feature Specification: Ask that talks

**Feature Branch**: `console-v2-jetson` (no new branch)
**Created**: 2026-11-22
**Status**: Draft
**Input**: Mohamed, 22 Nov 2026: "make the Ask more reliable and smart, it always seems that it's choosing from ready made replies, not an LLM responding smartly." Choices made the same day: the model writes the reply but code checks it; same question, different wording every time; no harder-question types; Ask learns everything VisionGuard does; normal small talk that always ends with a VisionGuard question tied to the talk; keep Gemma 4 E2B. Later the same day: interactive replies in the same spec - tables, charts, inline clips, choice buttons, person/car cards, live camera tile, small forms, export, "and think for more ideas"; full actions, each confirmed by the person in the chat; the model picks the pieces, code fills them.

## Why this feature *(mandatory)*

Today the model only picks one of 14 lookups, and code writes every word the operator reads. So every answer looks like the same form, follow-ups lose the thread, anything slightly off the list gets "I can't answer that", and small talk sounds scripted. Operators should feel they are talking to an assistant that knows the site — while it still never says anything untrue.

## User Scenarios & Testing *(mandatory)*

### Primary story

A guard opens Ask on the console or the phone and types the way they talk, in English, Egyptian Arabic or Franco-Arabic. They ask who came late, then "and yesterday?", then "I'm so tired today". Each time they get a short, natural reply in their own language, built from the site's real data, that ends with one useful question about VisionGuard that fits what they just said.

**Acceptance scenarios**

1. **Given** three people came late today, **When** the guard asks "who came late today?", **Then** the reply names the three in a natural sentence (not a fixed form), and every name and time in it is real.
2. **Given** the model writes a number, time, name or camera that is not in the real result, **When** the reply is checked, **Then** the guard sees the plain real result instead, never the wrong sentence.
3. **Given** the guard just asked about today's late arrivals, **When** they ask "and yesterday?", **Then** Ask answers late arrivals for yesterday.
4. **Given** "I'm so tired today", **Then** Ask replies like a person would, then ends with one VisionGuard question linked to it (e.g. offering the shift's quiet periods), never a stock line.
5. **Given** a question about a feature that is switched off (e.g. plates), **Then** Ask says plainly that the feature is off on this site, instead of "I can't answer that".

### Interactive replies (added 22 Nov 2026)

6. **Given** "who came late today?", **Then** the reply comes with a table (name, time, gate, minutes late) the guard can sort and export, and a tap on a row plays that arrival's clip inside the chat.
7. **Given** "how busy was it today?", **Then** a small chart of people per hour appears under the reply, and it keeps updating while it is on screen.
8. **Given** "who entered from gate 2?", **Then** Ask asks "Cars or people?" with two buttons instead of making the guard type.
9. **Given** "mark car ABC 123 as gone", **Then** an action card says exactly what will change ("Close the visit of ABC 123, entered 08:14 at Gate 1") with Confirm and Cancel; nothing changes until Confirm; afterwards the chat says it was done, and offers Undo where the change can be undone.
10. **Given** an IT account asks to change a zone's schedule, **Then** Ask says only an administrator can, exactly as the Zones page would.

### Edge cases

- Model down, loading or crashed: today's honest "unavailable, with the reason" stays; greetings still get a kind reply.
- Nothing found vs zero vs unknown: the reply keeps them different ("nobody was late" is not "attendance is not running").
- A name the system does not know: Ask says it does not know that person; it never guesses who was meant.
- Very long results (e.g. 200 people seen): the reply summarises and the full list stays under it.
- A question truly outside the system (weather, football scores): a short honest "that's outside what I can see", then the nearest thing it can do.

- An action refused by the server (permissions, licence, a car already gone): the card shows the server's own reason, never "done".
- A clip asked for where nothing was recorded: the card says no video was kept, and why.
- The model asks for a piece that has no data (a chart of nothing): the piece is not shown.

## Requirements *(mandatory)*

- **P31-FR-001**: The reply an operator reads MUST be written by the model, live, from the real result, in the language the question was asked in. No reply text may come from a stored list of sentences while the model is running.
- **P31-FR-001a**: Asking the same question again MUST get a differently worded reply every time; only the facts stay the same.
- **P31-FR-002**: Before any model-written reply is shown, every number, time, date, person, plate and camera in it MUST be found in the real result; if any is not, the plain real result MUST be shown instead. The real result MUST always be available under the reply.
- **P31-FR-003**: Names and plates MUST stay hidden from the model as placeholders and be filled in only after the check.
- **P31-FR-004**: Every feature in this version MUST be reachable by Ask, as listed in [vg-study.md](vg-study.md): attendance, people and groups, counting, restricted zones, work stations, car plates, cameras, alerts and what was sent, system health, licence, site settings and the audit trail. Features deferred from this version (weapons, tracking, lost bags) get a plain "not in this version" reply under P31-FR-005.
- **P31-FR-004a**: Ask MUST help operate VisionGuard: how to do something on a screen (from the screens' own text), what a setting is set to now, and why something isn't working (from live health and each feature's own reason). Changing anything goes through P31-FR-018 (confirmed actions), never silently.
- **P31-FR-005**: A question about a feature that is off or not running MUST get a plain reply saying so and why, not a refusal.
- **P31-FR-009**: Small talk MUST be answered naturally by the model, and every reply MUST end with one question about VisionGuard tied to what the person was talking about.
- **P31-FR-010**: Follow-ups ("and yesterday?", "what about him?", "yes") MUST keep the earlier question's meaning, building on the conversation-history work already in the tree.
- **P31-FR-011**: Ask MUST refuse only questions outside what the system sees or knows, and every refusal MUST offer the nearest thing it can do.
- **P31-FR-012**: Permissions stay as today: a lookup a signed-in role may not open MUST NOT be answered through Ask, and track searches MUST still write their audit entry first.
- **P31-FR-013**: The console and the phone app MUST show the same reply for the same question.
- **P31-FR-014**: Ask MAY use all spare processing for longer, richer replies and more remembered conversation, but the cameras MUST never slow down or miss anything because someone is chatting.
- **P31-FR-015**: The model MUST be swappable with one setting, so a larger one can be tried later without other changes.

### Interactive replies

- **P31-FR-016**: A reply MAY carry interactive pieces under its text: **table** (sortable, export to Excel/CSV), **chart** (bars or line), **clip** that plays inside the chat, **choice buttons** (2-4 tappable answers), **person or car card** (photo or plate, status, last seen, quick buttons), **live camera tile**, **small form** (date range, zone, gate, station or person picker), **day timeline** (one person's or one car's day), **photo strip** (plate or zone-entry stills), **suggested next questions** (2-3 chips), and **live numbers** that keep updating while shown.
- **P31-FR-017**: The model chooses which pieces fit the question; every value inside a piece MUST come from the system's own data, built by code, never written by the model. A piece with no data is not shown.
- **P31-FR-018**: Ask MAY do anything the pages can do, as the signed-in person, through the same server rules, but ONLY after the person confirms on an action card that states exactly what will change and on what. Nothing is ever done without that tap. A change that cannot be undone says so on the card. Undoable changes offer Undo afterwards.
- **P31-FR-019**: Every action through Ask MUST be refused when the page would refuse it (role, licence, state), with the same reason, and MUST be written to the audit trail before it runs, marked as done through Ask.
- **P31-FR-020**: A small form fills in what a lookup or an action needs (a date range, which zone) and then runs it; the person never has to retype the question.
- **P31-FR-021**: Pieces follow the console's rules: green = face, blue = clothing, amber = unidentified; a live tile shows no names where its page would not; times are site times.
- **P31-FR-022**: The console and the phone show the same pieces; on the phone they fit the screen width (tables scroll sideways inside the bubble).
- **P31-FR-023**: An answer can be pinned to the Home page, where it stays live.

### Chat memory and past chats (added 22 Nov 2026)

- **P31-FR-024**: The chat MUST show how full Ask's memory of the conversation is, as a percentage, computed by the engine from what the model was actually shown. Near full (80%) it suggests starting a new chat; at 100% it says plainly that the earliest messages are being forgotten, with a "New chat" button.
- **P31-FR-025**: Past chats MUST be kept on the box under each person's account - the same list on the console and the phone - and each person sees only their own. Only each account's last 10 chats are kept; an 11th removes the oldest.
- **P31-FR-025a**: Past chats are in an openable sidebar inside the Ask chat, as in other chatbots: a button opens and closes it; New chat sits at its top.
- **P31-FR-026**: A past chat can be opened (read, and continued from where it stopped), and deleted by its owner. A new chat starts with an empty memory.
- **P31-FR-027**: Saved chats hold what was on screen, including names; deleting an account deletes its chats.

## Success Criteria *(mandatory)*

- **SC-001**: On the wide question set, Ask picks the right lookup at least as often as today (95%), and on the hold-out set at least 95%; the hold-out set is never used for tuning.
- **SC-002**: In a check of 200 answered questions, zero replies shown contain a number, time, name, plate or camera that is not in the real result.
- **SC-003**: The same question asked 5 times in a row gets 5 differently worded replies, each with the same facts.
- **SC-004**: On a 40-question set of ordinary site questions that today get "I can't answer that", at least 30 get a real answer.
- **SC-005**: On a 30-message small-talk set, every reply ends with a VisionGuard question, and Mohamed judges at least 25 of them as linked to what was said.
- **SC-006**: A typical answer appears within 6 seconds on the Jetson, and still fits in its memory next to the cameras.

- **SC-007**: In a test of every action Ask can offer, none runs without the person's confirm tap, and each refusal shows the page's own reason.
- **SC-008**: For 20 answered questions, every number in a table or chart equals what the matching page shows at the same moment.
- **SC-009**: A clip in the chat starts playing within 3 seconds of the tap on the dev PC (Jetson measured when the board arrives).
- **SC-010**: Mohamed, using the chat for 10 minutes, can do a whole task (find a late person, watch the arrival, excuse them) without leaving the chat.

- **SC-011**: The memory percentage reaches 100% exactly when the engine starts leaving the oldest exchange out, in a test that grows a chat message by message.
- **SC-012**: A chat started on the console appears in the phone's past chats for the same account within one refresh, and never in another account's list.

## Out of scope

- Two lookups in one question and "is this normal" comparisons (dropped by Mohamed, 22 Nov 2026). How-to help came back the same day as operating support (P31-FR-004a).
- A bigger or different model (kept: Gemma 4 E2B).
- Enrolling a face from the chat (needs the five-photo flow on its own page; Ask opens it).
- Deleting a weapon detection (rule 10: false alarms stay in history).
- Answers from the internet or general knowledge.
- Voice input.

## Constitution check *(mandatory)*

- **Never show anything untrue (rule 4/5)**: the check in P31-FR-002 is the core of this feature; a reply that fails it is never shown. Counting replies keep "summed across cameras, not de-duplicated".
- **Face vs clothing (rule 1)**: replies never call a clothing match a name.
- **Tracking never uses recognition (rule 2)**: Ask only reads results; it does not bind names to tracks.
- **Honest degradation (rules 7, 8)**: model down or feature off is said plainly with a reason.
- **Audit first (rule 11)**: track searches through Ask still log before returning.
- **Permissions by path**: unchanged; Ask runs lookups as the signed-in user.
- **Offline**: nothing leaves the site; names stay masked from the model.
- **Actions (P31-FR-018/019)**: never without a confirm tap; same server rules as the pages (permissions by path); audited before running; weapon detections still always wait for a human and are never deleted (rule 10).
- **Each feature draws its own overlay (rule 3)**: a live tile in the chat uses the feature of the answer, not another's.

## Assumptions

- Replies stay short (about 1–4 sentences) with the real result underneath.
- Defaults Mohamed can change: Excel export uses the existing plates export format where one exists, else CSV; live pieces refresh every 10 seconds like the Population page; Undo is offered for 30 seconds.
- The existing uncommitted conversation-history work is correct and is kept as the base.
- Start on Gemma 4 E2B. Move to a larger model (e.g. Gemma 4 E4B) only if E2B proves too weak after this work (Mohamed, 22 Nov 2026).
