# Feature Specification: Nursery console (nursery-only VisionGuard)

**Feature Branch**: `038-nursery-console`
**Created**: 2026-12-14
**Status**: Draft
**Input**: User description: "VisionGuard becomes a nursery-only product on the Jetson, built to Mohamed's design "VisionGuard Console · Nursery" (artifact UvCA5EwCEHaHtfkd7tH35H), delivered in slices."

> The design is the source of truth for layout, order, components and wording
> (https://claude.ai/artifact/UvCA5EwCEHaHtfkd7tH35H, saved 14 Dec 2026 10:27). This spec says
> what each part must really do, and in which slice it arrives.

## Why this feature *(mandatory)*

VisionGuard is becoming a product for premium nurseries. A nursery manager's real worries are a
room left with children and no teacher, a child walking into a danger area, and a child leaving
with an adult who is not allowed to collect them. Today the console is built for offices and
schools (attendance, population, car plates, stations), so a nursery owner sees pages they do not
need and none of the answers they do. After this feature, the box on the nursery's own network
shows only nursery pages. It tells staff what is happening right now, and staff decide.

## User Scenarios & Testing *(mandatory)*

The work arrives in five slices. Each slice works on its own, is checked by Mohamed by eye, and
is then installed on the Jetson. Until a slice arrives, the pages that depend on it open and say
plainly that the part is not running yet. They never show sample numbers.

### Slice 1 — Nursery console, built on what already works (P1)

Dina, the manager, signs in and sees only the nursery: Home, Rooms, Danger areas, Incidents,
Pickup log, Staff attendance, People, Insights, Cameras, System health and Settings. Danger areas,
Staff attendance, Cameras, System health and Settings work fully from today's features. Sara, a
teacher, signs in and sees only Home, Rooms, Danger areas, Pickup log (today) and Cameras.

**Acceptance scenarios**

1. **Given** a fresh install, **When** Dina signs in, **Then** she sees the nursery navigation
   and Home exactly as the design draws it, and no office page (attendance as an office register,
   population, car plates, work stations) exists anywhere in the console.
2. **Given** a danger area drawn over the stairs, **When** a person stands inside it, **Then**
   the Danger areas page, Home and the bell show "someone inside" with the time they entered,
   and staff can acknowledge it.
3. **Given** Sara is signed in, **When** she types the address of Staff attendance, People,
   System health, Settings (other than appearance and language) or Accounts, **Then** the box
   refuses and nothing from those pages reaches her browser.
4. **Given** the Rooms feature is not built yet, **When** anyone opens Rooms, **Then** the page
   says plainly that room watching is not running yet, with no sample numbers.

### Slice 2 — Rooms: is a teacher with the children? (P2)

A room camera watches each classroom. The page shows, per room, how many children are there
(never their names) and whether a teacher is with them. It shows "children alone" when no teacher
is there, and "can't confirm a teacher" when it cannot tell. It also shows a target ratio, today's
timeline and the room's own camera.

**Acceptance scenarios**

1. **Given** Toddlers B has children and its teacher walks out, **When** the room stays without
   a teacher longer than the room's alone delay, **Then** the room turns red "children alone",
   the bell and Home show it, and the moment goes into today's timeline.
2. **Given** someone is in the room but no face is close enough to recognise, **When** the
   system cannot tell whether that adult is a teacher, **Then** the room shows the amber "can't
   confirm a teacher" and never claims a teacher is there.
3. **Given** more children than the target ratio allows for the teachers present, **When** this
   lasts past the delay, **Then** the room shows "below target ratio".
4. **Given** a room camera is offline, **When** anyone opens the room, **Then** it shows "not
   watched" for that time, never the last known state.

### Slice 3 — People and Pickup: who brought and who collected each child (P3)

The manager enrols staff, children and authorised adults. Each authorised adult is linked to
their children and can have a permission end date. At the pickup and arrival doors the box
recognises children and adults, pairs them and writes the Pickup log. It raises an alarm when an
adult is not authorised or when the permission has ended. When a match is not sure, it holds it
for a teacher to check. The "unknown adult" alarm waits for the owner's adult-or-child model.

**Acceptance scenarios**

1. **Given** Adam's authorised adults are his mother and a driver whose permission ended on
   30 Jun 2026, **When** the driver collects Adam, **Then** the log shows "not authorised ·
   permission ended 30 Jun 2026" in red, and the manager and teachers are alerted at once.
2. **Given** a child is at the pickup door with a face no one has enrolled, **When** the camera
   sees them together, **Then** the log shows "not sure" (unknown face) with the time and keeps the
   picture for staff, and a teacher is asked to check. The box never calls that face an "unknown
   adult" until the owner's adult-or-child model is supplied.
3. **Given** a match below the sure line, **When** Jana is collected, **Then** the pickup shows
   "not sure" and waits for a teacher's check instead of claiming who it was.
4. **Given** the manager removes a child, **When** they confirm, **Then** the child's face data,
   profile and links are erased. (There is no consent step: a child's face is enrolled like an
   adult's.)
5. **Given** the parent message channel is not connected, **When** a pickup happens, **Then**
   Settings and the pickup row say plainly that parent messages are not connected yet. Nothing
   claims a message was sent.

### Slice 4 — Incidents and the emergency roll call (P4)

Everything that needed attention becomes an incident with a status, who acknowledged it and how
fast, a note and its clip when one exists. In an emergency, staff start a roll call. The screen
shows who is out, who is not out yet, and by which room, until staff end it.

**Acceptance scenarios**

1. **Given** a "children alone" moment yesterday, **When** the manager opens Incidents with the
   week view, **Then** it is listed with its room, times, who acknowledged it and how long that
   took.
2. **Given** a roll call is started, **When** children and staff pass the exit doors, **Then**
   they move from "not out yet" to "out", and the elapsed timer runs until staff end it. Start
   and end are recorded with who did them.

### Slice 5 — Insights, the daily and weekly reports, and search (P5)

The manager sees supervision, ratio, occupancy, alerts and staff trends over today, the week or
the month. A Daily report (4 A4 pages) and a Weekly report (4 A4 pages) are made from the same
real numbers. Both can be printed and read in the console. A search box (Ctrl K) finds rooms,
people, adults and incidents.

**Acceptance scenarios**

1. **Given** a week of recorded room states, **When** the manager opens the Weekly report,
   **Then** every number on its 4 pages comes from that week's records. Any part without enough
   history says "no data yet" instead of a figure.
2. **Given** the daily report time, **When** the day closes, **Then** the report is ready in the
   console and the chosen recipients get a notice that it is ready.

### Edge cases

- A camera offline or a feature not running: the page shows that plainly, with the reason. Numbers
  turn to a dash and are never left at the last value. System Health stays reachable.
- The box itself not answering: the console shows "VisionGuard isn't answering", the real time of
  the last update, and dashes everywhere.
- Nothing to show vs zero vs unknown are different: "no rooms yet", "0 children" and "not watched"
  are three different states.
- A teacher kneels or sits with the children, faces turned away: the room says "can't confirm a
  teacher", not "children alone" and not "teacher present".
- A child's face seen on a room camera is never named, never stored and never written to any log.
- Two siblings collected by one adult, or two adults with one child at the door: every child gets
  their own pickup row. If the pairing is not certain, the row is held for a teacher.
- An authorised adult's permission ends while a child is waiting: the next pickup by that adult is
  "not authorised".
- Arabic and English, light and dark: every page works in all four, as the design shows.

## Requirements *(mandatory)*

### Slice 1 — Nursery console

- **N1-FR-001**: The console MUST show only the nursery pages and their order from the design.
  The office pages (office attendance register, population, car plates, work stations, zones under
  their office name) MUST be removed from the console. The shared camera and recognition
  capabilities they used MUST remain available to the nursery features.
- **N1-FR-002**: There MUST be exactly two account types. Manager is today's Admin, renamed, and
  sees everything. Teacher is today's IT account, changed to the design's limits: Home, Rooms,
  Danger areas, Pickup log and Incidents for today only, and Cameras; can acknowledge alerts; no staff records,
  System health, Settings (other than appearance and language) or Accounts. The box MUST enforce
  these limits itself, not only hide the links.
- **N1-FR-003**: Open self sign-up MUST NOT hand out Teacher accounts. Only a Manager creates
  accounts.
- **N1-FR-004**: Home MUST match the design for both roles: greeting, attention list with
  acknowledge, quality-of-service strip, today across rooms, staff today (Manager) or danger areas
  (Teacher), rooms card, live camera strip and the Ask panel. Every card whose source is not
  running yet MUST say so plainly instead of showing numbers.
- **N1-FR-005**: Danger areas MUST work end to end from today's restricted-zone capability: draw
  an area on a camera, watch it always or after hours, see "someone inside" with the time entered,
  entries today, an event list, acknowledge, pause (showing who paused it and when, as the design
  draws it), and the area's own live camera.
- **N1-FR-006**: Staff attendance MUST show the staff register for today (on time, late, not
  arrived, excused) and the week and month timesheet. Hours MUST be labelled "first to last seen",
  never as payroll hours. Excusing someone MUST be recorded with who did it.
- **N1-FR-007**: Cameras, System health and Settings MUST use the design's nursery wording and
  layout. The four per-camera features offered are Rooms, Danger areas, Staff attendance (faces)
  and Pickup door (faces). Settings MUST include the nursery profile, alert rules with channels
  (in-app, email, phone push), recipients, what was sent, reports, privacy log and appearance.
- **N1-FR-008**: The parent messages (WhatsApp) card MUST say plainly that it is not connected yet
  and why. Nothing anywhere may claim a parent message was sent.
- **N1-FR-009**: Ask VisionGuard is switched on or off for a box ONLY by the owner, from the
  developer app (the existing Ask switch in "Plan & features"). Nobody signed in to VisionGuard,
  Manager included, can change it. When it is off, Ask appears nowhere in the console and the box
  refuses to answer.
- **N1-FR-010**: Pages whose slice has not arrived (Rooms, Incidents, Pickup log, People
  children/adults, Insights) MUST open, use the design's frame and state plainly which part is not
  running yet.

### Slice 2 — Rooms

- **N2-FR-001**: A Manager MUST be able to add a room: draw its floor on a camera picture, name,
  places, target ratio (1 teacher to N children), who counts as a teacher, watched hours, alone
  delay and alert channels. A room can be edited, paused with a reason and deleted.
- **N2-FR-002**: For each watched room the system MUST keep a live state: with a teacher, children
  alone, can't confirm a teacher, empty, or not watched. It MUST also keep the number of children
  present.
- **N2-FR-003**: "With a teacher" MUST only be shown when a teacher is positively established at
  that moment. When the system cannot establish it, the state MUST be "can't confirm a teacher",
  never "with a teacher".
- **N2-FR-004**: Children in rooms MUST be counted without names. A child's face seen by a room
  camera MUST NOT be named, stored or logged, and room camera views MUST NOT show any child's
  name.
- **N2-FR-005**: "Children alone" and "below target ratio" MUST raise alerts after the room's
  delay, reach the bell, Home and the chosen channels once per episode, and be acknowledgeable.
- **N2-FR-006**: Today's timeline per room MUST be built from recorded states. A camera outage
  MUST appear as "not watched".
- **N2-FR-007**: The way a teacher is told from a child MUST be measured before release on footage
  that looks like a real nursery room, with the result recorded (see SC-004).
- **N2-FR-008**: A room reads "with a teacher" when a staff member's face was recognised on the room
  camera in the last 60 seconds, or when the child/adult model is very sure of an adult in the last
  20 seconds. No body-size rule. "Children alone" is switched on for a room only after that room
  passes the recorded test. Until then the room shows "with a teacher" or "can't confirm a teacher"
  (research.md R1).
  - **Overridden by the owner, 16 Dec 2026:** the earlier text said only a staff face could confirm
    a teacher. The owner decided presence = staff face OR a very sure adult from the child/adult
    model, no size rule, and the "no teacher seen" alert after 1 minute. Built: see
    `teacher-in-class.md` and `plan-teacher-in-class.md`.

- **N2-FR-009** (owner, 15 Dec 2026): The child count MUST NOT depend on one method. Four
  sources are kept apart, each shown with its own number, and none corrects or hides another:
  (1) the number a teacher taps for the room, with its age; (2) people in view, smoothed over a few
  seconds; (3) height while walking, from a one-time floor ruler per room camera (child-sized
  under 125 cm, adult-sized from 140 cm, unsure otherwise, and anyone sitting is unsure);
  (4) staff recognised by face in the room in the last minute, used only as a room-level number.
  The children figure is a range ("4–6 children"). The page says "sources agree" or "sources
  differ: not sure". Before the floor ruler is set, it says children are not measured yet
  (research.md R2).
- **N2-FR-010** (owner, 15 Dec 2026): A fifth source, "adult or child engine", MUST exist as a
  switched-off slot. It is filled later by a model the owner supplies, and is used only after it
  passes the room-video test. Until then the page never mentions it as working.
- **N2-FR-011** (owner, 15 Dec 2026): "Children alone" alerts are switched on now for testing,
  overriding N2-FR-008's wait for the recorded test. Every "children alone" alert and the room
  card MUST say the rule has not yet been checked on a real room video, until it passes SC-004.

### Slice 3 — People and Pickup

- **N3-FR-001**: People MUST hold three kinds: staff (role and team), children (room, family) and
  authorised adults (relation, phone, children they may collect, optional permission end date).
- **N3-FR-002**: A child's face is enrolled like an adult's, with no consent step (owner decision
  1). Removing a child MUST erase their face data, profile and links.
- **N3-FR-003**: Children MUST be recognised only by cameras marked as arrival, pickup or exit
  doors. Exit doors read faces only while an emergency roll call runs (owner, 16 Dec).
- **N3-FR-004**: The Pickup log MUST list arrivals and pickups. Each row shows the child, the
  adult, the time and the result: authorised, not authorised (with the reason, such as permission
  ended on a date), or not sure (held for a teacher). An unknown face paired with a child is "not
  sure", never "unknown adult". The pairing MUST be decided
  from what the door camera sees at that moment.
- **N3-FR-005**: Not authorised MUST alert Manager and Teachers at once. "Not sure" (including an
  unknown face) MUST alert in the app and wait for a teacher's check, and the check MUST be
  recorded. The "unknown adult" alarm waits for the owner's adult-or-child engine (owner decision
  7) and is a switched-off slot until then. A face below the sure line is always "not sure", never
  "not authorised".
- **N3-FR-006**: Teachers MUST see only today in the Pickup log. Managers see any date.
- **N3-FR-007**: The picture of an unknown face at the door is kept for staff to see. It MUST be
  deleted after the retention set in Settings (default 30 days); the row stays.

- **Owner decisions, 15 Dec 2026 (slice 3)**: (1) A child's face is enrolled like an adult's, with
  no consent step; this replaces N3-FR-002's consent rule and acceptance scenario 4 (removing a
  child still erases their face data and links). (2) A child and an adult recognised at the same
  door camera within 10 seconds are a pair; a child with no adult, or with two possible adults, is
  "not sure" and held for a teacher. (3) An unknown adult's picture is kept for 30 days by default
  (N3-FR-007). (4) Test faces of children come from a public source the owner approves; they are
  used for tests only, never to train anything, and are not shipped.
- **Owner decisions, 15 Dec 2026 (slice 3, second round)**: (5) One Pickup log row per child,
  also when siblings leave together. (6) An authorised adult is linked to the children they may
  collect by picking them, each link with an optional end date. (7) "Unknown adult" alarms wait
  for the owner's adult-or-child model: until it is supplied, an unknown face at the door is listed
  as "unknown face" without an alarm, and the alarm is a switched-off slot (like N2-FR-010).
  (8) Test data: the owner wants full bodies, not face crops, so the face-only HDA sample was
  deleted. Used instead: Roboflow "daycare" v2 (CC BY 4.0), 3,300 real nursery-classroom CCTV
  stills (640x640, stretched) with 3,933 adult and 20,589 child boxes, at `E:\VG-testdata\daycare`.
  Kept outside the repo, never shipped, never used to train; credit "daycare dataset, Roboflow
  Universe, CC BY 4.0" wherever results are shown.
- **Owner decisions, 16 Dec 2026 (slice 4)**: (1) Roll call = the emergency headcount. A person
  moves to "Out safely" by a face at an exit, arrival or pickup door while the roll call runs
  (even outside the door's hours), or by a staff tap saved with who did it. Exit is a new door
  type set on the camera in Settings; exit doors do nothing outside a roll call. (2) The list is
  every enrolled child by room (those seen arriving today first, the rest marked "not seen arriving
  today"; children already picked up today shown as out) plus staff seen today. (3) Teachers open
  Incidents for today only and may acknowledge; notes and export are the Manager's. (4) Resolved is
  automatic: acknowledged and the situation has ended (a roll call is resolved when it ends). No
  Resolve button. Defaults taken: one roll-call flow from a header button for both roles, no
  phone push in this slice, every raised alert becomes an incident, Week = last 7 days with today,
  clips only where one was saved (danger areas), no PDF, the unknown-adult tile and chip wait for
  the owner's model.

- **Owner decisions, 16 Dec 2026 (slice 5)**: (1) Report targets are fixed in VG (the design's
  numbers: 98 % of the time with a teacher, 0 min children alone a day and 5 min a week, 90 % staff
  on time, at most 1 late pickup a day and 3 a week, 0 wrong adults), printed beside each figure.
  (2) A week is the nursery's working week (working days from Settings): Insights "Week" is this
  working week so far; the Weekly report covers the last full working week. (3) Reports are
  rebuilt from the records each time they are opened ("figures as of HH:MM"); no frozen copy.
  (4) **Children's names and information may be shown in reports, lists and notices** (owner:
  "safe to be reported or listed anywhere"). This lifts the no-child-name limit for reports and
  notices; recognising children on room cameras is unchanged (N2-FR-004). Defaults taken: the
  report opens in a console reader with A4 sheets and the browser's Print (no PDF made by the box);
  the notice is a bell item plus email, sent only after a Manager ticks email; daily report time
  16:30 in Settings, weekly on the first working day after the week at 08:00; follow-ups are
  rule-built suggestions with blank owner and date columns; no absence reasons, no "parents
  messaged", no "last week's actions"; children per room are sampled once a minute (two numbers)
  so occupancy can be shown; search is built in the console from lists the role may already read.

### Slice 4 — Incidents and roll call

- **N4-FR-001**: Every alert (children alone, can't confirm, below ratio, danger area, unknown
  adult, not authorised, not sure, camera offline, roll call) MUST become an incident kept with
  its times, status (open, acknowledged, resolved), who acknowledged it and how fast, and an
  editable note.
- **N4-FR-002**: Incidents MUST support the design's filters, period switch and detail panel. The
  clip is shown only where one was really saved.
- **N4-FR-003**: Any signed-in Manager or Teacher MUST be able to start an emergency roll call. It
  shows children and staff present today, moves them to "out" when an exit door recognises them,
  allows a manual mark with who made it, and records start, end and the final list.

### Slice 5 — Insights, reports and search

- **N5-FR-001**: Insights MUST show supervision, ratio, occupancy, alerts and staff for today, the
  week or the month, each with its table. It is for Managers only.
- **N5-FR-002**: The Daily and Weekly reports MUST match the design's 4 A4 pages each. Every figure
  comes from records. Every comment ("what went well", "needs attention") MUST be built by fixed
  rules from those figures. A part without enough history says "no data yet".
- **N5-FR-003**: Reports MUST be readable and printable in the console. The notice sent to
  recipients MUST carry no child's name and no picture.
- **N5-FR-004**: Search (Ctrl K) MUST find rooms, staff, children, authorised adults and incidents
  that the signed-in role is allowed to see.

### All slices

- **N0-FR-001**: Each slice MUST be checked by Mohamed by eye on this PC before it is installed on
  the Jetson. The install MUST keep a backup of every replaced file and say what changed.
- **N0-FR-002**: Every page MUST work in English and Arabic, light and dark, as the design shows.
- **N0-FR-003**: No production path may contain the design's sample people, rooms or times.

## Success Criteria *(mandatory)*

- **SC-001**: Every page and panel in the design opens on the real console and matches the design
  side by side, confirmed by Mohamed by eye, in both languages and both themes.
- **SC-002**: A Teacher account cannot open any Manager-only page or its data, even by typing the
  address. Checked for every Manager-only page.
- **SC-003**: A "children alone" room reaches the bell and Home within 5 seconds after its alone
  delay ends.
- **SC-004**: On a test recording of a nursery-like room (at least 30 minutes, with teachers
  leaving and returning), "with a teacher" is never shown while children are actually alone
  (0 dangerous errors). Nuisance "children alone" alarms stay at 1 per room-hour or fewer.
- **SC-005**: At the pickup door, when a face is large enough, the right child and adult are named
  in at least 95 of 100 passes, and no one is ever named as the wrong person.
- **SC-006**: A manager can see within 3 seconds of opening Home whether any room, danger area or
  pickup needs attention.
- **SC-007**: Each slice runs on the Jetson after an engine restart, with its backup in place.

## Out of scope

- Sending WhatsApp messages to parents. That comes in its own slice once the business account
  exists. Until then, the honest notice from N1-FR-008 is shown.
- The phone app's nursery version. It gets its own spec after the console.
- Moving the face engine to the GPU (TensorRT FP16) on the Jetson. That comes next, after this
  design, as its own piece of work.
- Office features for other customers (car plates, population, stations): removed from this
  product.
- Following a recognised person between cameras.

## Constitution check *(mandatory)*

- **Truthful data**: no sample data ships. Missing slices and offline cameras are stated plainly.
  "Can't confirm" protects the claim "a teacher is here".
- **Face vs clothing**: a teacher or a child is named only by a face. Clothing or body shape may
  only say "same body" or "adult-sized", and never names anyone.
- **Tracking never carries a name**: a teacher's name is shown only while their face is matched.
  "With a teacher" is decided again at every moment, never carried by following a body.
- **Minors**: children's faces are used only at doors and are erasable (no consent step, owner
  decision 1). Room cameras never name a child.
- **Server-side permissions**: Teacher limits are enforced by the box itself (SC-002).
- **Human decides**: alerts inform, staff acknowledge. Nothing is deleted from incident history.
- **Feature isolation**: each nursery page draws its own overlay. A slice that is not running does
  not stop the others.

## Assumptions

- Only one nursery per box. Its name, rooms and staff come from the box's own records, not from
  the design.
- The alone delay defaults to 60 seconds and the ratio delay to 5 minutes. The Manager can change
  both per room.
- Reports are made on the box and read or printed in the console. Recipients get a notice with a
  link, not the report itself, because the report names children.
- Clips for room and pickup moments come from the recording the box already keeps where it exists.
  Where no clip exists, the "watch clip" button is absent rather than dead.
- The teacher-or-child method is chosen in the plan from measured evidence. The models already on
  the box are preferred, and no new model is introduced without Mohamed supplying it.
- Deleting the office pages also removes their engine features from this product. The shared
  models (people, faces, poses) stay.
