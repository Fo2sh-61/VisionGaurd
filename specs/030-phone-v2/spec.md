# Feature Specification: Phone v2 — the console v2 on a phone

**Feature Branch**: `console-v2-jetson` (spec `030-phone-v2`)
**Created**: 16 Nov 2026
**Status**: Draft
**Input**: The phone design of 16 Nov 2026 (`design/VisionGuard-design/VisionGuard-design/VisionGuard-Phone.dc.html`), compared with the phone app screen by screen in `docs/phone-v2-design-diff.md`. Owner decisions are in Assumptions.

> Every name, number, date, serial, price, contact, picture and video in the design is mock. None of it is a fixture here.

## Why this feature

The console moved to v2 and gained Free/Pro licences, a chat-style Ask and new tool pages, but
the phone still shows the older spec-015 design: no plan, no licence warnings, Ask as a one-shot
box, and Zones, Car plates and Work stations as old or "use the console" pages. After this feature
the phone is the console v2 on a phone: the same pages, words, plan rules and honesty, laid out
for a thumb, in portrait and landscape, in English and Arabic, light and dark.

## User Scenarios & Testing

### Primary story

A guard opens the phone. The top bar shows VisionGuard with **Free** or **Pro**, the camera line
and the Ask orb. Home shows the live cameras as a strip to swipe, a card that opens Ask, today's
figures, and what needs attention at the bottom. Ask opens full screen as a chat that keeps the
conversation while the app is open, and plays a recorded clip when an answer has one. Tools lists
Attendance, Population, Zones, Car plates and Work stations; a tool not in the plan shows a gold
**Pro** tag (administrators only) and a paused one a red **Paused** tag. An administrator can open
the Plan page from More or the chip, paste a key, or request one by email, WhatsApp or a call.
Every other page — Attendance, People, Population, Cameras, the camera wall, one camera, Health,
Settings, Accounts, What was sent, Car plates, Zones, Stations — matches the design's phone layout.
An administrator can draw a zone or a station on the phone with a finger.

**Acceptance scenarios**

1. **Given** any licence state, **When** the phone opens, **Then** the chip, banner, Tools tags and Plan page say exactly what the console says for that state, from the engine (P14-FR-901 to -912).
2. **Given** Ask, **When** a question is sent, **Then** the answer comes from the engine, is worded like the console's, and the Free allowance meter shows the engine's numbers (-920 to -926).
3. **Given** Home, **Then** the order is greeting, live cameras, Ask card, today's tiles, needs attention; every number is real or the tile says why it is missing (-930 to -934).
4. **Given** an IT account, **Then** no Plan page, plan row, price, upgrade button, People tab or Attendance tool appears, and a never-bought tool is hidden (-903, -936, -941).
5. **Given** the phone turned sideways, **Then** every screen uses the design's landscape layout (-990).
6. **Given** an administrator on Zones or Stations, **When** they tap points on the camera picture and Save, **Then** the area is stored as fractions of the frame and shows on the console too (-982).

### Edge cases

- **Engine unreachable or licence unknown**: no chip, no banner, no tags; never "Free" by default. Pages say they cannot reach the engine.
- **Licence problem**: shown in plain words on the Plan page and banner, not hidden.
- **Nothing to show**: an empty list says it is empty; a figure the engine does not measure is left out or says so, never a zero or an invented line.
- **Arabic**: serial, key, plates, dates and numbers stay left to right inside right-to-left text; chevrons flip.
- **Small screens (360 px) and short landscape (≈360 px high)**: nothing overlaps; the keyboard never hides Send or Activate.
- **Features deferred in console v2** (tracking, lost bag, knife): no phone page, tile or camera button leads to them.

## Requirements

Numbered `P14-FR-9xx`. Product-level `FR-xx` belongs to `docs/PLAN.md`.

### Slice 1 — shell and licence

- **P14-FR-901**: The top bar MUST show logo, name, plan chip, camera line (a button to System health), Ask orb, bell with count, and avatar (to More).
- **P14-FR-902**: The chip MUST show only once the licence is known; Pro is gold and tints the app as on the console; an ended Pro reads Free. Administrators tap it to open the Plan page; for IT it does nothing.
- **P14-FR-903**: One licence banner slot under the top bar, worded as the console's: most severe first, the rest under "N more"; administrators get Renew (the key sheet) and Details; IT gets "ask your administrator" and no buttons; the success note after a key can be dismissed.
- **P14-FR-904**: Five tabs (Home, Cameras, Tools, People for administrators, More); screens below a tab get a back header; the tab bar hides while Ask is open.
- **P14-FR-905**: The Plan page (administrators only) MUST show Free and Pro, the current one marked, the engine's feature list, status, serial, end date, camera places, "Enter activation code" and Request a key. No price.
- **P14-FR-906**: A never-bought feature opened by an administrator MUST show what it does, Enter activation code and Request a key, in text only; IT is sent home. A paused feature MUST keep its page readable under a notice saying since when and that its history is kept (the console's behaviour).
- **P14-FR-907**: The key sheet MUST accept a long pasted key and show exactly the engine's outcome; on success the chip, tabs and tags change at once.
- **P14-FR-908**: Request a key MUST offer email (sales@vision-guard.org), WhatsApp and call (+20 100 253 5081), with the serial, plan and site name filled in where the channel allows.
- **P14-FR-909**: Plan wording, banner wording and key outcomes MUST be the console's own, so the two apps never disagree.
- **P14-FR-910**: The sign-in page MUST have no language picker (owner, 16 Nov 2026), as on the console.

### Slice 1 — Ask

- **P14-FR-920**: Ask MUST open full screen from the orb or the Home card; Back returns to the screen it was opened from; the header shows the orb and the plan badge. No New chat button (owner, 17 Nov 2026): the conversation lives only while the app is open, so every visit starts clean.
- **P14-FR-921**: The empty chat MUST greet by first name and show a brief and up to three starter questions built from real data and filtered by role and plan.
- **P14-FR-922**: Answers MUST come from the engine and be worded like the console's (plates as plates, figures, rows, an Open button to the page); the conversation is kept while the app is open (a reload, closing the app or signing out starts a clean one).
- **P14-FR-923**: An answer with a recorded clip MUST play it in the chat on tap, as on the console (owner, 16 Nov 2026).
- **P14-FR-924**: On Free the meter MUST show the engine's tokens left of the engine's daily allowance; when used up, the input becomes the "out of questions" card with no price. Small talk is never charged and never mentioned.
- **P14-FR-925**: Ask is in every plan (spec 028): a Pro licence that ended MUST show Ask as Free with the engine's allowance. The design's "Ask paused" card cannot occur and is not built.
- **P14-FR-926**: The closing question and clarification rules MUST be the console's.

### Slice 1 — Home, Tools, More, bell

- **P14-FR-930**: Home order MUST be: greeting and lead, live cameras strip, Ask card, today's tiles, needs attention (owner, 16 Nov 2026 — replaces spec 015's order).
- **P14-FR-931**: The cameras strip MUST show each camera's real state and reading, "down since" from the engine, and open the camera on tap.
- **P14-FR-932**: Today's tiles (Attendance for administrators, Population, Car plates) MUST show only real figures, and hide when the feature is not in the plan; no percentage without a capacity; counts summed across cameras say so.
- **P14-FR-933**: Needs attention MUST keep its honest states (checking, off, failed, engine down) and say "all clear" only when the feed answered and is empty.
- **P14-FR-934**: The Ask card MUST open Ask; on Free it shows the engine's meter.
- **P14-FR-935**: Tools MUST list the console's tools in its order — Attendance (administrators), Population, Zones, Car plates, Work stations — each with its count badge, Pro tag (administrators only), Paused tag, or chevron, and keep the "demo data / not available" notice when a capability is not live.
- **P14-FR-936**: More MUST show the account card (name, email, plan chip for administrators), the Plan row (administrators), System health, Settings, Accounts (administrators), Appearance (dark mode, language), Help and Learn more (the console's links), Sign out, and the serial only — no version line.
- **P14-FR-937**: The bell screen MUST list alerts only, in the design's card look, with its honest feed states; the sent-message list moves to Settings › What was sent (owner, 16 Nov 2026).

### Slice 2 — Attendance, People, Population

- **P14-FR-940**: Attendance, People (with groups and enrolment) and Population MUST match the design's phone layout of the console v2 pages: tiles in two columns, rows folded to two lines, details full screen with Back.
- **P14-FR-941**: Attendance and People stay administrator-only; Population is open to IT.
- **P14-FR-942**: School-era words (student, parent, grade, campus) MUST NOT appear.
- **P14-FR-943**: Enrolment MUST show the design's five photo slots marked usable or unusable, with the reason for an unusable one, as the console does (owner, 17 Nov 2026); the per-photo quality bar goes.
- **P14-FR-944**: A person in Attendance and an area in Population MUST open full screen, closed by Back (owner, 17 Nov 2026).
- **P14-FR-945**: The old person-history and group pages MUST be removed, with their links forwarding to Attendance (that person) and People (that group), as on the console (owner, 17 Nov 2026).

### Slice 3 — Cameras and system

- **P14-FR-960**: Cameras, the camera wall and one camera (portrait and landscape) MUST match the design: one feature per camera, no Faces/Lost/Knife switch and no Follow.
- **P14-FR-961**: A camera whose feature is not in the plan MUST say it is recording only; a paused one says Paused.
- **P14-FR-962**: System health, Settings and Accounts MUST match the design and follow the console's licence-aware lines.
- **P14-FR-963**: Settings › What was sent MUST be the console's history page (filters, show more, administrator delete with Undo, audited), laid out for the phone.

### Slice 4 — Car plates, Zones, Stations

- **P14-FR-980**: Car plates MUST be the console's one-page layout (needs action, tiles as filters, gate cameras, Today/Register list, car profile, register form, import) on the phone; register, import and export are administrator-only.
- **P14-FR-981**: Restricted zones and Work stations MUST be the console's list and detail pages on the phone; IT sees a read-only note.
- **P14-FR-982**: Administrators MUST be able to draw a zone or a station on the camera picture with taps (add point, Undo, Clear, Save, Delete with confirm), saved as fractions of the frame.
- **P14-FR-983**: Ask and bell deep links (plate, period, zone) MUST land on the matching place in the new pages.

### All slices

- **P14-FR-990**: Every screen MUST follow the design in portrait and landscape, light and dark, English and Arabic.
- **P14-FR-991**: Tracking, lost bag and knife MUST have no reachable page, tile or button on the phone; their code stays (deferred, as on the console).
- **P14-FR-992**: No mock value from the design ships: names, numbers, dates, serials, prices, demo keys, videos, contacts other than the two approved, office hours.

## Success Criteria

- **SC-001**: Side by side with the design, each phone screen shows the same sections in the same order, in both orientations, both themes and both languages.
- **SC-002**: For every licence state, the phone and the console show the same chip, banner text and tool states.
- **SC-003**: An IT account never sees a price, a Plan page, an upgrade button or a never-bought tool.
- **SC-004**: Every number on the phone matches the engine's answer; none comes from the design.
- **SC-005**: An administrator can paste a key and see Pro on the phone in under 30 seconds.
- **SC-006**: An administrator can draw and save a four-point zone on a 360 px wide phone in under a minute.

## Out of scope

- Payment of any kind; new engine features or figures the engine does not have; tracking, lost bag and knife screens; locking the phone's orientation; the design's review panel and device frame.

## Constitution check

- **Rule 4 (never show anything untrue)**: every value comes from the engine; missing figures are left out or explained; the design's mock values never ship.
- **Rule 5**: counts summed across cameras say so; no percentage without a capacity.
- **Rule 6**: drawn zones and stations cross as fractions of the frame.
- **Rules 7/8**: a licence problem or an unreachable engine is shown, never read as Free.
- **Server decides**: the phone only hides; activation, drawing, register and delete stay administrator-only on the server by path.
- **Rule 3**: each page keeps its own overlay; pages that must not show identity pass no recognition boxes.

## Assumptions

- Owner decisions, 16 Nov 2026: all of it in four slices, each checked by eye before the next; Home order as the design; drawing on the phone; Ask clips play like the console; bell is alerts only; no sign-in language picker; landscape on every screen; no prices or checkout; no version line; grace 5 days and the Free Ask allowance come from the engine; spelling "licence".
- Where the design and the console differ in behaviour, the console (spec 029 and the console v2 specs) wins; the design wins on layout.
- Fonts follow the console (Albert Sans and Noto Sans Arabic from the same source); a monospace font is used for keys and serials.
- The paused-feature notice follows the console, not the design's full replacing page.
- Each slice is committed only when the owner says so. Slice 1: owner said commit, 17 Nov 2026.
- Owner answers for slice 2 (17 Nov 2026): enrol photos as the design and console (usable / unusable slots); details full screen with Back; old history and group pages removed.
- Owner answers for slice 4 (17 Nov 2026): a gate camera on the phone has a visible enlarge button; drawing a zone or station opens a full-screen editor (upright or sideways); the old Vehicle gate, Intrusion and Stations pages and their parts are removed, old links forwarding to the new pages; the console's camera-picture component (detection look, name cards, gliding boxes) is shared with the phone, so every phone picture gets that look.
