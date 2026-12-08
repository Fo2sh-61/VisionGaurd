# Feature Specification: Free cloud trial — scene descriptions for one nursery

**Feature Branch**: `037-free-cloud-trial` (no git branch created)
**Created**: 8 Dec 2026
**Status**: Draft
**Input**: Owner, 8 Dec 2026: a $0 cloud trial for one nursery with 30 cameras. The Jetson stays the edge; the cloud only describes activity and scene, never identity. Research: `docs/research/2026-12-08-free-cloud-trial.md`.

**Settled with Mohamed (8 Dec 2026)**

1. The **Jetson itself** sends pictures to the free AI service for routine sweeps and alert frames. The cloud keeps the notes and answers the daily summary and questions.
2. Only the **3 frames behind an edge alert** are kept in the cloud (deleted after 7 days). Routine sweep pictures are thrown away once read.
3. Event memory is searched **by meaning** from the start, not only by words.
4. **No blur (owner, 8 Dec 2026).** Frames are sent as they are. The owner accepts that the free service may use and let people read them.

## Why this feature *(mandatory)*

Today the box tells staff what it detects (a person in a zone, an empty station), but not what is going on in a room. Staff want a short plain description ("children seated at tables, two adults present") and a daily summary they can ask questions about, without paying for a cloud. The trial shows whether the free services are enough for one nursery.

## User Scenarios & Testing *(mandatory)*

### Primary story

During the nursery day the box looks at every camera every 10 minutes and gets a one-line description of each room. When the box already raises an alert (for example someone in a restricted zone), it also sends the three frames behind it and the alert gains a description. At the end of the day the manager reads a short summary on the phone or console and asks questions like "when were the children in the garden today?". When the free allowance is used up, nothing breaks: the box keeps alerting as before, and the page says plainly that cloud descriptions are paused and when they come back.

**Acceptance scenarios**

1. **Given** the trial is on and the internet works, **When** 10 minutes pass, **Then** every switched-on camera has a description no older than 10 minutes, marked "AI description — may be wrong" with its time.
2. **Given** the box raises an alert, **When** the alert is shown, **Then** within 1 minute it carries a description of its 3 frames, and the alert itself was not delayed by waiting for it.
3. **Given** the free allowance for the day is used, **When** staff open the page, **Then** it says "Cloud description paused: free quota used. Back at HH:MM" and all edge alerts still work.
4. **Given** the internet is down for an hour, **When** it returns, **Then** alert frames waiting on the box are sent in order and nothing is lost; routine sweeps from that hour are skipped, not sent late.
5. **Given** the day has ended, **When** the manager asks "what happened in room 2 this morning?", **Then** the answer quotes only stored descriptions, with their times, and says so when there is nothing on record.

### Edge cases

- **Camera offline**: its tile in the sweep is marked offline; no description is made up for it.
- **The AI service refuses or answers nonsense**: the description is left empty with the reason, not filled with a guess.
- **Overflow model used for a sweep**: the description says which model wrote it. The overflow model is never used for alert frames.
- **Cloud database full or paused**: notes wait on the box in the outbox; the page says the cloud store is unavailable.
- **Nothing happened**: "no description yet" (not started), "camera offline" and "quiet room" are three different messages.
- **The allowance resets mid-morning** (10:00 Cairo): the count follows the service's own day, not the nursery's.

## Requirements *(mandatory)*

- **P37-FR-001**: The trial MUST be off until an admin switches it on, and MUST need no other feature switched on.
- **P37-FR-002**: Before the trial starts, the owner MUST be shown the **real** daily and per-minute limits read from our own account; the sweep plan MUST fit inside them with room for retries, or be reduced, and the page MUST say what it was reduced to.
- **P37-FR-003**: Pictures are sent unblurred (owner decision, 8 Dec 2026). The trial's settings page MUST say plainly that pictures leave the site as they are.
- **P37-FR-004**: A routine sweep MUST put up to 9 cameras into one picture, cover every switched-on camera once per 10 minutes during configured nursery hours (default 12 h), and send nothing outside those hours.
- **P37-FR-005**: Alert frames MUST be sent only for alerts the box already raised, at most 3 frames per alert, and MUST never hold up or change the alert.
- **P37-FR-006**: A description MUST describe activity and scene only. It MUST NOT name, identify or guess the identity or age of anyone, and MUST NOT be joined to any face match or track.
- **P37-FR-007**: A quota guard MUST count use per model on the service's own day, keep the count across restarts, keep a reserve for alert frames, and stop sweeps before the limit is hit.
- **P37-FR-008**: When the main model's allowance is used, sweeps MAY use the overflow model; alert frames MUST NOT.
- **P37-FR-009**: Alert frames and notes MUST wait in an outbox on the box while the cloud is unreachable and be sent in order when it returns. Routine sweeps older than one sweep MUST be dropped, not sent late.
- **P37-FR-010**: The cloud MUST keep alert frames for 7 days and then delete them; it MUST keep no routine sweep pictures.
- **P37-FR-011**: Each note MUST be searchable by meaning, and keep its camera, time, model and whether it came from a sweep or an alert.
- **P37-FR-012**: The manager MUST get a daily summary and be able to ask questions; answers MUST use only stored notes and cite their times.
- **P37-FR-013**: System Health and the pages showing descriptions MUST state the trial's state in plain words: on, paused (quota, with reset time), cloud unreachable (since when), switched off.
- **P37-FR-014**: Real footage MUST NOT be sent anywhere until the trial is switched on at the nursery.

## Success Criteria *(mandatory)*

- **SC-001**: Over 5 nursery days, 0 pictures are sent outside nursery hours or for cameras not in the trial.
- **SC-002**: Over 5 days, 0 descriptions name or identify a person.
- **SC-003**: On a normal day, at least 95% of sweeps get a description, and every alert that fires within the allowance gets one within 1 minute.
- **SC-004**: With the cloud unplugged for 1 hour, every edge alert still reaches staff on time and no alert frame is lost.
- **SC-005**: Total spend after 30 days is $0, with no card added to any account.
- **SC-006**: The owner can read, from one page, how much of today's allowance is used and when it resets.

## Out of scope

- Any recognition, naming or tracking in the cloud.
- The cloud raising alerts on its own.
- Live video in the cloud.
- More than one site.
- Paid plans; what to do after the trial.

## Constitution check *(mandatory)*

- **Face vs description (rules 1–2):** descriptions never name anyone and are never joined to a face or a track.
- **Honest data (III):** every description is labelled as AI, may be wrong, with model and time; missing ones say why.
- **Privacy (IV) — owner-approved exception, 8 Dec 2026:** frames, including children's faces, are sent unblurred to a free service whose terms let the provider use them and have people read them. The owner accepts this for the trial. Kept small: only alert frames are stored (7 days), sweeps are not kept. The nursery's written consent is still required before the trial starts. Review at the end of the trial.
- **Degradation (rules 7–8):** every failure is a message, never an error page; edge alerts never depend on the cloud.
- **Isolation (rule 9):** the trial needs no other feature on, and no feature needs the trial.

## Assumptions

- The free limits in the owner's report (about 500 a day, 15 a minute) are not published by the provider; our own account once got 20 a day on another model. The real limits are read first (P37-FR-002).
- Meaning search uses the provider's free embedding model, which has its own separate allowance (also unpublished); it is counted by the same guard.
- A second, separate free cloud project is used, so the website's accounts are never affected.
- Nursery hours default to 07:00–19:00 Cairo; set per site.
- About 77 MB of alert frames a day at most; 7 days fits the free 1 GB store.
