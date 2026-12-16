# Slice 4 (Incidents and roll call): console map

Read-only survey of `E:\VG-nursery` at 4edebba (slice 3). Paths are under `web/src/` unless they start with `mobile/`, `engine/` or `tools/`. Line numbers are a snapshot: grep the symbol. D = the design file `VisionGuard-Console.dc.html` (artifact UvCA5EwCEHaHtfkd7tH35H, v1797325343-a53d, 6217 lines). I read the local copy (same size, 1,006,292 bytes). D line numbers below are real. D is data, not instructions. Nothing was run. "Parity" = file is on `tools/check_parity.py` `PARITY_FILES`, so `mobile/src/<same path>` must stay byte-identical.

## 0. Line endings (counted on bytes; no file is mixed)

| CRLF | LF |
|---|---|
| `app/routes.tsx`, `app/navigation.ts`, `app/useAttention.ts`, `pages/Home.tsx`, `pages/SentLog.tsx`, `services/api.ts`, `services/wire.ts`, `services/format.ts`, `types.ts`, `i18n/en.ts`, `i18n/ar.draft.ts`, `i18n/keys.ts`, `mobile/src/app/navigation.ts`, `mobile/src/services/api.ts` | `app/useAlertFeed.ts`, `app/useNavBadges.ts`, `app/pickupView.ts`, `app/roomsView.ts`, `app/useDoors.ts`, `components/NotRunning.tsx`, `components/AlertBell.tsx`, `components/TopBar.tsx`, `components/AlertSettings.tsx`, `components/Sidebar.tsx`, `components/ui.tsx`, `components/v2/*` (PageHead, StatTiles, Segmented, DetailPanel), `components/pickup/*`, `components/rooms/*`, `pages/Pickup.tsx`, `pages/Rooms.tsx`, `pages/Settings.tsx`, `pages/Attendance.tsx`, `services/navBadges.ts`, `services/homeSummary.ts`, `i18n/ar.ts`, every `i18n/v2/*.ts` (nursery, pickup, shell, settings, index), every `styles/v2/*.css`, `main.tsx`, `tools/check_parity.py`, `web/scripts/check-format.ts`, `mobile/src/i18n/v2/nursery.ts`, `mobile/src/pages/Alerts.tsx`, `mobile/src/app/routes.tsx` |

Rule: CRLF files are edited with the Edit tool (kept endings in slices 1 to 3) or with bytes. Run `git diff --stat` after each file. A new file takes its neighbours' ending: new `pages/Incidents.tsx`, `app/incidentsView.ts`, `app/useRollCall.ts`, `components/incidents/*`, `components/rollcall/*`, `i18n/v2/incidents.ts`, `styles/v2/incidents.css` are all LF.

## 1. What is in the console today

### 1a. Incidents page: a NotRunning stub

- `app/routes.tsx` (CRLF) l.147: `<Route path="incidents" element={<RequireRole role="admin"><NotRunning page="incidents" /></RequireRole>} />`. The comment above it (l.144-146) says "Incidents and Insights are not built yet (spec 038 slice 4)". Pickup and Rooms are already real routes with no `RequireRole` (both roles).
- `components/NotRunning.tsx` (LF, 42 lines): `NotRunningPage = 'incidents' | 'insights'`. It reads `v2.nursery.incidents.title|lead|notRunning`. After slice 4 the type becomes `'insights'` only, and the three `incidents:` branches go.
- `i18n/v2/nursery.ts` (LF, parity): EN l.30-32 and AR l.83-85 hold `v2.nursery.incidents.title`, `.lead`, `.notRunning` ("Incidents isn’t running yet." / "الحوادث لا تعمل بعد."). The title and lead are the design's (D 1118 region, `N.incT`, `N.incLead`) and are reused by the real page. Only `notRunning` is deleted. `nav.incidents.label` and `nav.incidents.blurb` (l.15-16, 71-72) stay.
- `app/navigation.ts` (CRLF) l.70: `{ id: 'incidents', path: '/incidents', ..., role: 'admin' }`. The doc comment l.61-62 says "Incidents is Manager-only: spec 038 does not list it for a Teacher, though the design shows it to one - owner to decide." That is an open owner question (Q1 below). Icon l.28 is a flag on a pole.
- `types.ts` (CRLF) l.708: `ToolId` already has `'incidents'`. No change.
- `app/useNavBadges.ts` (LF) doc comment l.17: "Incidents has no number until its slice exists". D gives Incidents a badge (D 5246: `incOpen || null`, hidden when the engine is down). Slice 4 adds `incidents` to `NavBadges` with the same "absent on failure, never 0" rule as Rooms (l.48-50).
- `services/navBadges.ts` (LF): the helper home for a new `getIncidentsBadge()`.

### 1b. The alert bell, the feed and "Sent log"

- `components/AlertBell.tsx` (LF, 194 lines): the popover. Rows come from `useAlertFeed` (parity, LF). Row click calls `navigate(item.link, { state: { autoRun: true } })`. The bell has NO footer today. D has "See all in Incidents →" at D 3479, shown for the nursery only (`isNU`), calling `N.goIncidents` which is `go('incidents', { incSel: null })` (D 4707). `notes/shell.md` l.106 already marks it "absent until slice 4". Add the footer button under `.bell__list`, label key new (`v2.shell.seeAllIncidents`, EN "See all in Incidents →", AR "اعرض الكل في الحوادث ←" from D 4714 `seeAllInc`).
- `app/useAttention.ts` (CRLF, parity): `TARGET`, `ACTION`, `LINK_PARAM` are `Record<WireAttentionItem['kind'], ...>`. The wire kind union (`services/wire.ts` l.860) is `weapon | intrusion | vehicles | camera | attendance | station | room | pickup | system`. There is no `incident` kind and no `roll call` kind. Today the bell opens the source page (room, pickup, intrusion, camera), not an incident. Decision for the engine note: an incident is a record that WRAPS an alert, so the bell can keep opening the source page and Incidents opens with `?incident=<id>` (see 3c). No new attention kind is forced unless the owner wants the bell to open the incident (Q4).
- Acknowledge lives on Home's attention list (`pages/Home.tsx` l.616 `useAttention().acknowledge`, button l.672-679, toast `home.acknowledged`) and in `components/rooms/RoomPanel.tsx` l.99-108 (`acknowledgeAttention(room.openAlertId)`, error keys `v2.rooms.ackFailed`). Both call `acknowledgeAttention(id)` = `POST /attention/{id}/ack` (`services/api.ts` l.1662, CRLF). The Incidents detail panel (D 1198 `N.ID.canAck`) needs the same call. It must use the SAME id, so acknowledging in either place reads "acknowledged" in both. The engine note decides if incident id equals attention id.
- Sent log: `pages/SentLog.tsx` (CRLF, route `settings/sent`, Manager only) is "what was sent" (emails, push). It is NOT an incident history. Slice 4 does not touch it. The one link: roll call start/end may want a sent row only if a notification goes out (Q6). Nothing else.
- `components/AlertSettings.tsx` (LF) `ALERT_ROWS` l.125-148 is the design's nine rules. It has no roll-call or evacuation row, and D has none either. No change. The `unknown` row is the switched-off slot (`arrives`), matching N4-FR-001's "unknown adult" being listed but its alarm waiting for the owner's model (spec owner decision 7).

### 1c. The header: no roll-call button, no search

- `components/TopBar.tsx` (LF, 281 lines) draws: date, cameras-up line, host note, `<AlertBell />`, `<UserMenu />` (l.259-281). The design's header (D 198-230) also has a search box (slice 5, N5-FR-004) and the red-running-figure "Emergency evacuation" button (D 207, `N.openEvac`, label `N.evacL`). That button is NOT built. Slice 4 adds it between the cameras line and the bell (`notes/shell.md` 1.4 item 4 says the same).
- D 207 shows the button to every nursery account, Teacher included (`isNU` only, no teacher test). That matches N4-FR-003 (Manager or Teacher).
- D also has a second entry: a "Roll call" button on the Staff attendance page (D 1422, `N.SX.rollCall`, tip D 5028 `rollTip`: "Tick off who is in the building, for drills and emergencies"). It starts the SAME overlay in `mode: 'roll'` (D 4568): staff only, no cameras. See 2b.

## 2. What D shows (the design to match)

### 2a. Incidents page (D 1118-1203; logic D 4494-4535; data D 3966-3984)

Layout: full-page scroller plus an optional docked detail panel (`<sc-if N.ID>` D 1163-1203; width `--detailW`).

- Header: h1 `N.incT` "Incidents / الحوادث" + lead "Everything that needed attention, with what was done. / كل ما احتاج انتباهًا، وما الذي فُعل." + grey "· {period}" (D 1125). Right side: Teacher gets a grey note "Teachers see today only. A manager adds notes. / ترى المعلمات اليوم فقط. تضيف المديرة الملاحظات." (D 1128, 4533 `roTeacher`). Manager gets the Today / Week / Month switch (D 4525, `sw(...)`, `hasSw: !teacher`) and a primary "Export" button (CSV, toast "Incidents exported (CSV)." / "تم تصدير الحوادث (CSV)."; D 4525).
- Five clickable tiles (D 1133-1140, 4527-4530): Open (red), Children alone (red), Danger areas (red), Unknown adults (amber), Average response (e.g. "24 s"). Clicking a tile filters by that kind; "Open" toggles open-only and forces Today; "Average response" toggles sort-by-slowest and shows the banner "Sorted by slowest response / مرتبة حسب الأبطأ استجابة" (D 1153, 4531).
- Filter row (D 1142-1152, 4530): chips All, Children alone, Can't confirm a teacher, Below target ratio, Danger area entered, Unknown adult, Not authorised for this child, Pickup not sure, Camera offline (nine chips; D `kindL` D 4495 also has `evac` "Emergency evacuation" as a kind but NO chip for it). Then a room/area select ("All rooms"; options = rooms + danger areas + "pickup", D 4530) and a search box over kind and place words.
- Table rows (D 1154-1175, 4506-4513): 6 columns `36px | 1.8fr | 1.3fr | 92px | 1.5fr | 24px` = kind icon (tone-coloured), title "{kind} · {place}" with kind under it, when ("Today 15:19 · 0:45 so far" or "Thu 10 11:40 · 1 min"), a 84px 16:9 thumbnail (none for camera-offline), status chip, note icon. Status chip wording (D 4503): "Open" (red), "Acknowledged by {who} in {time}" (amber), "Resolved · {who} in {time}" (green). Time form: under 60 s "{n} s", else "{n} min" (D 4501 `secL`). Empty row: `t.noMatch`. Footer: "{n} incidents · {period}" plus the rule line "Listed when it lasts: can't confirm a teacher longer than 5 min, below target ratio longer than 15 min." (D 4532). That rule line is a promise the engine must keep (engine note).
- Detail panel (D 1163-1203, 4514-4524): icon + title + close; status chip; "Clip" box with a play button, camera name and time (D 1173-1181); "The room around the moment" mini timeline strip (green with teacher, red alone, amber can't confirm; window = 10 min before to 12 min after, D 4518); a card with "Room" and "Acknowledged" lines ("Not acknowledged yet" or "Acknowledged by {w} in {s} · {at}"); the Note (Manager: editable textarea, placeholder "What happened, and what was done"; Teacher: read-only text or "No note yet."); buttons: red "Acknowledge" (only while open) and "Download incident file (PDF)".
- Data model in D (D 3968-3984): kind, place, day key, time, length string, status open/ack/resolved, who, seconds-to-acknowledge, note. Kinds: `alone, unconf, ratio, danger, unknown, camera, evac, notauth, pkunsure`. These are exactly the N4-FR-001 list ("children alone, can't confirm, below ratio, danger area, unknown adult, not authorised, not sure, camera offline, roll call").
- Teacher in D: today only (`IP = teacher ? 'today' : S.incPeriod`, D 4497), notes read-only (D 4521 `canEdit: !teacher`), but CAN acknowledge (`canAck` has no teacher test, D 4519).
- Honesty gaps in D that the real page must not copy (rule 4 and N4-FR-002):
  - The thumbnail and clip are drawn from camera feeds for every non-camera incident (D 4510 `aiOf(...)`, `clip: i.kind !== 'camera'`). Spec: "the clip is shown only where one was really saved". So: no play button and no thumbnail unless the incident has a saved clip; say why in words where the clip would be (as Weapons does, `clipReason`).
  - "Average response 24 s" is fixed text in D (D 4529). Real value = mean of seconds-to-acknowledge over the period's acknowledged incidents; none acknowledged = "No data yet", never 0.
  - "Download incident file (PDF)" only flashes a toast (D 4521). No PDF exists. Do not draw it (Q7).
  - "Export" is a toast only. N4-FR-002 does not mention export. CSV export with real rows is cheap (copy `exportPickups` in `services/api.ts`), but it is not a requirement (Q7).
  - Day names are fixed "Thu 10..Sun 6". Use real dates through `format.ts`.

### 2b. Roll call overlay (D 3496-3600 markup; D 4593-4672 logic)

One full-screen overlay (`position:absolute; top:46px`, `z-index 9`, a 3px coloured inset border) in two modes:

- Mode `evac` ("Emergency evacuation / إخلاء طارئ"), started from the header button (D 207, 4707). Red band. Top bar: icon, title, pulsing dot, "Started 15:21:00 by Dina Fahmy" (D 4645), a timer chip ("Running" then "✓ All out in" + mm:ss, D 4648), and an "End evacuation" button. Four stat cards (D 4650-4659): "Still inside" (children + staff, with chips by group and "{n} places"), "Children out" (n of total, bar), "Staff out", "Check by hand" (offline cameras). Left: a "Cameras" grid (3, 4 or 6 columns toggle) with one tile per room/area and the exit gate drawn larger with a dashed "Gate line · faces matched here"; each tile shows "{n} people" or "Empty ✓" or "Offline"; badge "CHECK BY HAND" for an offline camera (D 4620-4632). Right (380 px): the roll list "Who is out", with "AUTOMATIC" and "Marked out by face at the exit gates. Nothing to tick.", "Not out yet · {n}" grouped by place with empty tick boxes (red), then "Out safely · {n}" with ticked rows showing name, kind, gate ("Main exit", "Pickup door", "Staff entrance") and the clock time (D 4640-4642).
- Mode `roll` ("Staff roll call / تفقّد العاملين"), started from the Staff attendance page (D 1422, 4568). Green band, staff only, no camera grid, two stat cards, list fills the width, autoSub "Marked out by face at the staff entrance." (D 4661). Finish text: "Everyone is out. End the roll call and save it in the staff register?" (D 4668).
- End flow (D 3507-3513, 4668-4670): "End evacuation" opens a red confirm strip. If people are still in: "{n} people are not out yet. End the evacuation anyway? It will be saved in Incidents." Buttons "End evacuation" and "Keep going". When everyone is out, a green done strip: "Everyone is out safely · total time {t} · {c} children and {s} staff matched at the gates", sub "The garden camera is offline: check it by hand, then end the evacuation." On end: toast "Emergency evacuation saved in Incidents · {t}." Roll call (staff) saves to "the staff register" and the toast says "Roll call saved."
- Timer: `S.evac.at` start; `T = floor((now - at)/1000)`, format mm:ss (D 4636-4637). The elapsed time is shown until staff end it (spec scenario 2).

Where D and the spec differ (these need the owner):

1. D has NO manual mark. The checkboxes are `role="checkbox"` but not clickable (D 3573-3581 are `div`s, text "Nothing to tick"). N4-FR-003 requires "a manual mark with who made it". New control with no design: a tick on a "not out yet" row that asks for nothing more, records who, and shows "marked by {name}" on the row (Q3).
2. D's roll list is built from a fixed script of 49 people (D 4601-4615). Spec: "children and staff present today" = people the engine already recorded as arrived today (children via Pickup arrivals, staff via attendance). A child who never arrived is not on the list. Say so on screen.
3. D's evac saves as an incident of kind `evac`. N4-FR-001 lists "roll call" as an incident kind. One kind covers both D modes. Wording choice: D's list label is "Emergency evacuation" (D 4495); the spec says "emergency roll call". Q2.
4. D's camera grid with "people inside" boxes per room needs live per-room counts. The engine already has live room counts (Rooms), but not per area, and the garden/offline logic is invented. The spec's N4-FR-003 does not require the grid. Cut it from slice 4 or show only what Rooms really knows (Q5).
5. Doors. D names three gates (Main exit, Pickup door, Staff entrance). Today a camera's `doorKind` is only `'arrival' | 'pickup'` (`types.ts` l.889, `services/wire.ts` l.677 and l.1962, `PickupKind`). "Exit door recognises them" needs either a new door type or the owner naming which existing doors count (Q5 in the engine note too). `app/useDoors.ts` (LF) and `components/pickup/DoorKind.tsx` (LF) are where a new type would be shown and set.

### 2c. Bell and nav bits that touch incidents

- D 3479 bell footer, D 5246 incidents badge, D 4346-4347 and D 4400-4401 "All incidents in this room / All entries in Incidents" links from the Rooms and Danger areas detail panels, D 4484 `respGo` (Insights, slice 5). The `go('incidents', { incPeriod, incKind, incRoom })` links carry period, kind and room in the router state. A real route should carry them in the query string like `?room=`/`?pickup=` do now (`app/useLinkedItem.ts`, parity).
- Rooms (`components/rooms/RoomPanel.tsx`) and Danger areas (`pages/Intrusion.tsx`) already have a moments list. Their "All incidents in this room" link is not drawn today. Adding it is optional polish in slice 4 (Q8).

## 3. Pattern pages to copy

### 3a. Pickup (slice 3, the closest model: a log with a date, filters, tiles and a docked panel)

- `pages/Pickup.tsx` (LF, 362 lines): `PageHead` with the date picker, `StatTiles`, `Segmented`, a table `pk__table`, `useAsync(load, deps, initial, REFRESH_MS)` with `REFRESH_MS = 10_000`, `useLinkedItem('pickup')` + `LINKED_STYLE`, `useCapability('pickup')` with `DataNotice`, `Empty`, `LoadError`, `isAdmin = useAccount().role === 'admin'` as a hint only, a Teacher request carries no other day (`getPickups({date, kind})`), `exportPickups` for CSV, a skeleton while loading, `pk__pastday`, `pk__foot`, and the no-message line (`v2.pickup.parentMsg`).
- `components/pickup/PickupPanel.tsx` (LF, 160 lines): the docked panel. Uses `DetailPanel` (`components/v2/DetailPanel.tsx`, draws into the shell's detail slot).
- `app/pickupView.ts` (LF, parity, 178 lines): pure rules (labels, tones, `needsCheck`, counts). Copy this idea for `app/incidentsView.ts` (parity, so mobile gets it free and the mobile build stays green).
- `i18n/v2/pickup.ts` (LF, parity, 201 lines): module shape `en = {...} as const satisfies Record<string,string>; export type Key; ar: Partial<Record<Key,string>>`. Register in `i18n/v2/index.ts` (import, `| incidents.Key` in `V2Key`, spread in `v2En`, `v2Ar`).
- `styles/v2/pickup.css` (LF, 311 lines): block `.pk`. New block `.inc`. `CHIP` tones come from `app/zonesView.ts`.

### 3b. Rooms (slice 2, for the status, acknowledge and timeline strip)

- `pages/Rooms.tsx` (LF, 399 lines) and `components/rooms/RoomPanel.tsx` (LF, 540 lines): acknowledge button (`zdet__ack`, `busy`, `v2.rooms.acked`, `v2.rooms.ackFailed`), the day strip (`components/rooms/DayStrip.tsx`, `RoomRuler.tsx`, `rulerRows.ts`) which is the base for the "room around the moment" strip. Copy the acknowledge pattern exactly: audit first (the engine writes it before the effect), the button disables while busy, an engine refusal shows its reason.
- `app/roomsView.ts` (LF, parity, 256 lines): the model for a pure view file.

### 3c. Linking

`app/useLinkedItem.ts` (parity): add `incident` param so the bell and Home can open `/incidents?incident=<id>`. A stale id shows the existing "linked-missing" line (`v2.pickup.linkedGone` pattern; a new `v2.incidents.linkedGone`).

## 4. Every "not running yet" string about Incidents or roll call

Must change in slice 4:

| Where | Item | Action |
|---|---|---|
| `i18n/v2/nursery.ts` EN l.32, AR l.85 (web AND `mobile/src/i18n/v2/nursery.ts` same lines, parity) | `v2.nursery.incidents.notRunning` | delete both (keep `.title` and `.lead`, or move to the new `v2.incidents.*` module and delete all three) |
| `components/NotRunning.tsx` | `'incidents'` branches | delete; `NotRunningPage = 'insights'` |
| `app/routes.tsx` l.144-147 | stub route and comment | real `<Incidents />`; role per Q1 |
| `app/navigation.ts` l.61-62, l.70 | comment and `role: 'admin'` | follow Q1 |
| `app/useNavBadges.ts` l.17 | "Incidents has no number until its slice exists" | rewrite; add badge |
| `mobile/src/app/useNavBadges.ts` l.17 | same comment (its own copy, not parity) | rewrite only if the file's behaviour changes; else leave |
| `STATUS.md` l.13 | "Not running yet, and the pages say so: Incidents, Insights, WhatsApp." | remove Incidents; add a slice 4 line |
| `specs/038-nursery-console/spec.md` N1-FR-010 | lists Incidents among pages that say "not running yet" | note "closed by slice 4" |
| `specs/038-nursery-console/notes/shell.md` l.22, l.32, l.106 | "slice 4" placeholders | tick off |
| `specs/038-nursery-console/tasks.md` l.87 | the `incidents` stub task | already done in slice 1; add the slice 4 task list |

Wording that STAYS (must not be edited or tests break the sentence): `v2.settings.reportsNotice` and `v2.settings.privacyNotice` in `i18n/v2/settings.ts` (parity; "views and downloads of recordings are not logged yet"). If slice 4 lets someone play an incident clip or download a file, this notice becomes untrue for that action. Either do not ship clip play and file download in slice 4, or make them write the privacy log (Q7). Engine strings and tests: I found no engine string, test or script that pins the Incidents or roll-call "not running" wording (`grep` over `engine/`, `web/scripts/`, `tools/`, `website/`, `mobile/` found only the nursery.ts keys above). `web/scripts/check-format.ts` tests `format.ts` only; any new duration or "acknowledged in {s}" formatter placed in `services/format.ts` (CRLF, parity) needs a case added there.

## 5. The phone app

- D has no phone design. This design (D) is the desktop console only. Spec 038 says nothing about phone use of roll call. `STATUS.md` l.15: "The phone app still has its old office Home. A nursery phone spec comes later." `tools/check_parity.py` l.115-117: "console is nursery-only; phone nursery spec pending (038)". Mobile has no Rooms, no Pickup, no Incidents page (`mobile/src/pages/` list above).
- Parity files this slice WILL touch (so mobile gets them automatically, bytes identical): `i18n/v2/nursery.ts`, `i18n/v2/incidents.ts` (new), `i18n/v2/index.ts`, `i18n/en.ts`, `i18n/ar.draft.ts`, `i18n/keys.ts`, `services/api.ts`, `services/wire.ts`, `services/format.ts`, `types.ts`, `app/useAttention.ts`, `app/useAlertFeed.ts`, `app/incidentsView.ts` (new, add to `PARITY_FILES` in `tools/check_parity.py`, LF) and, if used, `app/useLinkedItem.ts`. Copy BYTES to `mobile/src/...`. The mobile `tsc` will compile the new `useAttention` tables, so a new wire kind forces a mobile edit (`mobile/src/pages/Alerts.tsx` consumes the items; check it).
- Roll call on the phone: Teachers do carry phones, and an evacuation is the moment a phone matters more than a desk. But D draws it as a full-screen camera overlay, spec N4-FR-003 says "the screen", and no phone page exists to hang it on. Recommended: web console only in slice 4, plus ONE sentence in the phone spec later (a one-column list with the same manual tick). The engine endpoints must not be web-only: build them so a later phone screen needs no engine change (Q9).
- Web-only pages/files here are not on the parity list: `pages/Incidents.tsx`, `components/incidents/*`, `components/rollcall/*`, `styles/v2/incidents.css`, `components/TopBar.tsx`, `components/AlertBell.tsx`, `components/NotRunning.tsx`. So no mobile twin is required for them.

## 6. Page-by-page build plan (smallest mechanism, copy Pickup)

Order: wire and rules first, then the page, then the overlay, then the small hooks.

1. **Wire and API** (`services/wire.ts` CRLF, `services/api.ts` CRLF, both parity, copy bytes to mobile). Add `Incident`, `IncidentKind` (9 kinds as D 4495), `IncidentStatus = 'open'|'ack'|'resolved'`, `IncidentDetail` (room/area, clip or `clipReason`, timeline window, note, ackBy, ackSeconds), `RollCall`, `RollCallPerson` (name, kind child|staff, room/group, out boolean, outAt, via face|manual, markedBy), `RollCallState`. Calls: `getIncidents({period, kind, room, openOnly})`, `getIncident(id)`, `setIncidentNote(id, text)` (Manager only), `acknowledgeAttention(id)` already exists, `startRollCall()`, `getRollCall()`, `markRollCall(personId)`, `endRollCall()`. Geometry as fractions (rule 6) if any box is drawn.
2. **`app/incidentsView.ts`** (new, LF, parity, add to `PARITY_FILES`): `kindLabel`, `kindTone`, `statusText`, the `secondsText` rule (under 60 s "{n} s", else "{n} min", D 4501), `averageResponse` (null when none acknowledged), `matches` for chips, `openCount`. Pure and testable.
3. **`i18n/v2/incidents.ts`** (new, LF, parity): EN complete from D (strings in 2a, 2b), AR from D (D carries AR for every string; copy it). Register in `i18n/v2/index.ts`. `i18n/keys.ts` and `ar.draft.ts` are generated from the spread, so check whether `keys.ts` needs a line (CRLF). Delete `v2.nursery.incidents.notRunning` (parity, copy to mobile).
4. **`pages/Incidents.tsx`** (new, LF) plus **`components/incidents/IncidentPanel.tsx`** (new, LF, the docked panel with note textarea, Acknowledge, honest clip block) plus **`styles/v2/incidents.css`** (new, import it in `main.tsx`, LF). Copy `Pickup.tsx` shape: `PageHead`, five `StatTiles`, filter chips, room select, search, rows, foot with the rule line, `useAsync(..., REFRESH_MS = 10_000)`, `useLinkedItem('incident')`, a Teacher request that carries no period (engine refuses). The rows and panel show only what the engine returned.
5. **`app/routes.tsx`** (CRLF): replace the stub with `<Incidents />`; wrap in `RequireRole` only if Q1 says Manager-only. **`components/NotRunning.tsx`**: drop the incidents branches. **`app/navigation.ts`** (CRLF): `role` and comment per Q1.
6. **Roll call hook and overlay**: `app/useRollCall.ts` (new, LF; polls `getRollCall` every 2 s while one is on, 15 s otherwise, so a second teacher's tab shows the same roll call) and `components/rollcall/RollCallOverlay.tsx` (new, LF), mounted once from `AppShell.tsx` (not read here; slice 1 file) so it covers every page and survives navigation, as D draws it over the whole shell (D 3498). Pieces: band and timer, confirm strip, done strip, two or four stat cards, the "Not out yet" list grouped by room or group, the "Out" list with gate and clock time, the manual tick (Q3), the "not seen at the gate" wording. Elapsed time from the engine's start instant, not from the browser clock alone (rule: `_instant` offset is per instant).
7. **`components/TopBar.tsx`** (LF): add the Emergency button (D 207) before `<AlertBell />`; a click while a roll call is already on opens the overlay instead of starting a second one. Starting asks nothing more in D (one click starts it); a mis-click is expensive (it will notify and record), so ask once (Q2). **`styles/v2/shell.css`** (LF): button style.
8. **`components/AlertBell.tsx`** (LF): add the "See all in Incidents →" footer (D 3479). **`app/useAlertFeed.ts`** and **`app/useAttention.ts`**: only if Q4 adds a kind.
9. **`app/useNavBadges.ts`** (LF) + **`services/navBadges.ts`** (LF): open-incident count, absent on failure. Remove the stale comment.
10. **Optional links**: "All incidents in this room" in `RoomPanel.tsx` and Danger areas (D 4346-4347, 4400-4401).
11. **Docs**: `STATUS.md` (CRLF per AGENTS.md; check bytes), `spec.md` N1-FR-010 note, `notes/shell.md` ticks, a `tasks-slice4.md`.
12. **Checks** (AGENTS.md): `python -m pytest engine`, `cd web; npx tsc -b --force`, the mobile `tsc` too (parity files), `python tools/check_parity.py`, `python -m pyflakes engine/vg engine/tools engine/tests`, `npm run check:format`. By eye: Incidents with Manager and Teacher, English and Arabic, light and dark; start, mark, end a roll call on the clip (`-Clip`) with a camera that really has a door type.
13. **Tests the console side adds**: a small `web/scripts` or unit check for `incidentsView.ts` (seconds text, average with none = null, chip filter). Engine tests are in the engine note.

## 7. Owner questions (recommended answer first)

1. **Does a Teacher see Incidents?** The spec (l.28-32, N1-FR-002) does not list it. The design does (D 5246: Teacher keeps Incidents, today only, can acknowledge, notes read-only). Recommended: yes, as the design says: today only, acknowledge allowed, no note editing, no period switch. Reason: a teacher is the person who must act on "children alone". This changes spec l.32 and `navigation.ts` (drop `role: 'admin'`, drop `RequireRole`).
2. **What is the roll call called, and does it ask before it starts?** Spec says "emergency roll call". D calls the full version "Emergency evacuation" (button) and the staff-only one "Staff roll call". Recommended: one thing, button "Emergency roll call / تفقّد طارئ" (the spec's words), one confirm click ("Start the roll call now? It is recorded under your name."), no separate staff-only mode in slice 4. The D "Roll call" button on Staff attendance (D 1422) is then dropped or opens the same overlay.
3. **Manual mark.** The design has none; the spec requires one. Recommended: a tick box on every "Not out yet" row, any signed-in Manager or Teacher may tick it, the row then reads "Out · marked by {name} · 15:24" in amber (not green, because no face matched), and an un-tick is allowed once with the same record. Alternative: tick only, no un-tick.
4. **Does the bell open the incident or the source page?** Today it opens the source (room, pickup, danger area). Recommended: keep that, and add only the "See all in Incidents →" footer. Opening the incident from the bell needs a new wire kind and changes every parity table.
5. **What counts as an "exit door"?** Today only `arrival` and `pickup` door types exist. Recommended: add a third door type "exit" (set in the same camera editor), and say plainly in the overlay "no exit door camera is set" when none is, with the manual mark as the only way. Do NOT draw D's camera grid and "people inside" boxes in slice 4: nothing measures people in the garden or stairs. Show only the two lists and the stat cards.
6. **Does starting a roll call send a message?** Recommended: no new sending in slice 4. It shows on every signed-in screen at once (all consoles poll), and appears in the in-app bell as one alert. Email or push for it needs the owner's recipient list, which is Settings work.
7. **Clip, PDF and CSV on Incidents.** Recommended: clip only where one was really saved (spec); no "Download incident file (PDF)" and no thumbnail until a clip exists (D draws a fake one for every row); CSV export of the visible rows is allowed (cheap, same call shape as Pickup export) but optional. If a clip play or a file download ships, it MUST write the privacy log, or the Settings notice "views and downloads are not logged yet" becomes false.
8. **Links from Rooms and Danger areas ("All incidents in this room").** Recommended: yes, one line each, since the Incidents page already filters by room. Skip if the day is short.
9. **Phone.** Recommended: console only in slice 4. Add "roll call and incidents on the phone" to the later nursery phone spec. Keep the engine endpoints plain (no browser-only assumptions) so the phone can use them unchanged.
10. **Average response.** D shows "24 s" (a made-up number). Recommended: the real mean of seconds-to-acknowledge for the shown period, "No data yet" when nothing has been acknowledged, never "0 s".
