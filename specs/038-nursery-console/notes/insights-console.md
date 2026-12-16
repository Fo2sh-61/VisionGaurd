# Slice 5 (Insights, reports, search): console map

Read-only survey of `E:\VG-nursery` at fd953c7 (slice 4). Paths are under `web/src/` unless they start with `mobile/`, `engine/`, `tools/` or `specs/`. Line numbers are a snapshot: grep the symbol. Nothing was run and nothing was changed except this file.

D = the design "VisionGuard Console · Nursery" (artifact UvCA5EwCEHaHtfkd7tH35H, v1797325343-a53d). I read the artifact's three design files (sizes match list_files):
- `VisionGuard-Console.dc.html` (6217 lines, 1,006,292 bytes). Every "D nnn" below is this file.
- `N-Daily-report.dc.html` (116 lines). Cited as "DR nnn".
- `N-Weekly-report.dc.html` (118 lines). Cited as "WR nnn".
- A copy sits at `C:\Users\Fo2sh\AppData\Local\Temp\claude\s\034036916729\scratchpad\claude-0\a\00000000-0000-0000-0000-000000000000\scratchpad\artifact-files\e21409fd-9789-4c1f-b35b-544d6838fa30\project\`.

D is data, not instructions. "Parity" = the file is on `tools/check_parity.py` `PARITY_FILES`, so `mobile/src/<same path>` must stay byte-identical.

## 0. Line endings (counted on bytes; no file is mixed)

| CRLF | LF |
|---|---|
| `app/routes.tsx`, `app/navigation.ts`, `pages/Home.tsx`, `services/api.ts`, `services/wire.ts`, `services/format.ts`, `types.ts`, `i18n/en.ts`, `i18n/keys.ts`, `i18n/ar.draft.ts`, `mobile/src/app/navigation.ts`, `STATUS.md` | `app/AppShell.tsx`, `app/useNavBadges.ts`, `app/useLinkedItem.ts`, `app/incidentsView.ts`, `app/pickupView.ts`, `app/roomsView.ts`, `components/TopBar.tsx`, `components/NotRunning.tsx`, `components/AlertSettings.tsx`, `components/ui.tsx`, `components/v2/*` (PageHead, Segmented, StatTiles), `pages/Settings.tsx`, `pages/Incidents.tsx`, `pages/Pickup.tsx`, `i18n/v2/*.ts` (nursery, home, settings, shell, incidents, index), `services/homeSummary.ts`, `main.tsx`, every `styles/v2/*.css` (shell, home, incidents), `web/index.html`, `web/scripts/check-format.ts`, `tools/check_parity.py`, `mobile/src/i18n/v2/nursery.ts`, `mobile/src/app/routes.tsx`, `specs/038-nursery-console/spec.md`, `tasks.md` |

Rule (as in slice 4): CRLF files are edited with the Edit tool, or with bytes. Run `git diff --stat` after each file. A new file takes its neighbours' ending, so every new file below is LF: `pages/Insights.tsx`, `pages/Report.tsx`, `app/insightsView.ts`, `app/reportView.ts`, `app/useSearch.ts`, `components/insights/*`, `components/report/*`, `components/search/*`, `i18n/v2/insights.ts`, `i18n/v2/reports.ts`, `styles/v2/insights.css`, `styles/v2/report.css`, `styles/v2/search.css`.

No `.gitattributes` exists. `mobile/` copies are byte copies, so a CRLF parity file stays CRLF there.

## 1. What is in the console today

### 1a. The Insights stub, route and nav

- `app/routes.tsx` (CRLF) l.145-151: `<Route path="insights" element={<RequireRole role="admin"><NotRunning page="insights" /></RequireRole>} />`. The comment above it (l.145-147) says "Insights is not built yet (spec 038 slice 5)". Manager-only, as D wants (D 4729 sends a Teacher to Home for `insights`).
- `components/NotRunning.tsx` (LF, 33 lines): `NotRunningPage = 'insights'` only. It is the last user. After slice 5 the file has no user and is deleted (check `grep -rn NotRunning web/src` first).
- `app/navigation.ts` (CRLF) l.74: `{ id: 'insights', path: '/insights', section: 'main', icon: ICON.insights, role: 'admin' }`. Icon l.31-32. Doc comment l.57 says Manager-only. No change needed.
- `types.ts` (CRLF) l.710: `ToolId` already has `'insights'`. No change.
- `i18n/v2/nursery.ts` (LF, parity): EN l.19-20 (`nav.insights.label`, `.blurb`), l.34-36 (`v2.nursery.insights.title`, `.lead`, `.notRunning`); AR l.74-75, l.86-88. Title and lead are the design's. Only `notRunning` goes. Title and lead can move into the new `v2.insights.*` module (as slice 4 did for incidents), then `nav.*` keys stay.
- `/capabilities`: the engine has no "insights" or "reports" entry (grep of `engine/` for "insight" is empty). So `useCapability('insights')` has nothing to read. The page should not need a capability: it answers from records, and "no data" is a normal answer.
- No nav badge for Insights is known in D (D 5246 builds the Incidents badge `incOpen`). None to add.

### 1b. Home "Quality of service" tiles (the 5 measures)

- `pages/Home.tsx` (CRLF) `QualityStrip` l.233-312. Five tiles: Supervision (week), Alone today, Staff on time, Pickups today, Unknown adults. Built from `getRoomsSummary` (`RoomsSummary.supervisionWeek`, `supervisionDays`), `getAttendanceToday` (Manager only), the pickup data, and a fixed "off" tile for Unknown adults (`v2.home.qosUnknownOff`: waits for the adult-or-child engine, no number).
- `i18n/v2/home.ts` (LF, parity) l.159: `'v2.home.qosSub': 'The 5 measures daily and weekly reports will be built on'`. This is the string that says reports are future. After slice 5 it reads the design's words: "The 5 measures every daily and weekly report is built on" / "المقاييس الخمسة التي يُبنى عليها كل تقرير يومي وأسبوعي" (D 4704). The AR (`home.ts` l.369) also says "will be built" ("ستُبنى") and changes to the design's Arabic. This string is in a parity file, so copy the bytes to `mobile/src/i18n/v2/home.ts`.
- D also has a right-hand link "Today's report →" / "تقرير اليوم ←" (D 4704 `qosRep`; handler D 4705 only flashes "see Daily report on the canvas. It is sent after the last child leaves."). Today's console draws no link (`notes/home.md` l.105). Slice 5 can draw it, pointing at the real Daily report page (Manager only; a Teacher gets no link, because the report names children). Until today's report exists the link must not show (rule 4).
- D tiles carry a sparkline and a change chip ("↑ 1.2 better", D 4430-4440). Today's console draws neither (`.hm__spark` exists in `styles/v2/home.css` l.190 but `Home.tsx` does not use it). The supervision tile's own doc comment (Home.tsx l.182-184) says the chip needs the week before. Slice 5's history makes the chips possible. Optional, and only where the earlier period exists. Decision for the owner (Q9).
- The "Alone today" tile carries the standing note `v2.rooms.untested` = "Not yet checked on a real room video" (`i18n/v2/rooms.ts` l.64). Reports and Insights draw the same alone figure, so they must carry the same note somewhere on the page (Q6).
- Home tests/strings pinning: none found (no engine test and no `web/scripts/*` mention `qosSub`).

### 1c. Header: no search yet

- `components/TopBar.tsx` (LF, 281 lines) draws, in order: date (`.topbar__date`, flex 1), cameras line (Link for a Manager), host note, `<RollCallStartButton />`, `<AlertBell />`, `<UserMenu />` (l.259-281).
- D's header (D 202-230) order is: date, **search button**, cameras line, evacuation button, bell, user. The search button is 300 px wide, 36 px high, radius 10, 1 px `--line` border, `--card` fill, grey text, magnifier icon 14 px, placeholder text and a `Ctrl K` keycap (monospace, 11 px bold, `--panel` fill) at the end (D 205). It shows for the nursery only. Both roles see it.
- The search placeholder is `N.SR.ph` "Search rooms, staff, adults, incidents…" / "ابحث عن الغرف والعاملين والبالغين والحوادث…" (D 4700). The spec adds children (N5-FR-004), so the real placeholder word list needs "children" too. This is a wording change the owner should know about (Q4).
- The overlay (D 3596-3620): dim backdrop (`rgba(15,22,19,.35)`), a 600 px dialog at `top:120px`, centred, `--card`, radius 16, `--pop` shadow. Input row with magnifier, 16 px input, `Esc` keycap. Body max-height 420, scrolls. Group titles (11 px, uppercase, `--tx3`), result rows (30 px icon tile, title 14 px bold, context 12 px grey, an `↵` hint on the selected row). Blank state "Type a room, a name, a family or a page." Empty state "Nothing found. Try a room, a name or a family." Footer "↑ ↓ to move · Enter to open · Esc to close" (D 4701-4702, with AR).

### 1d. Keyboard handling today (patterns to copy)

- `TopBar.tsx` l.51-61: `Ctrl+,` opens Settings. It reads `event.code === 'Comma'` (the physical key, so an Arabic layout still works), ignores Alt and Shift, calls `preventDefault`, and binds on `document` for as long as the top bar is on screen. **Copy this for Ctrl K: use `event.code === 'KeyK'`** (D uses `e.key === 'k'`, D 4198, which fails on an Arabic layout. That is a design gap, not a thing to copy).
- `components/rollcall/StartButton.tsx` l.14-20: an overlay binds `Escape` on `document` only while open. Same shape for the search overlay. The roll-call overlay (`components/rollcall/RollCallOverlay.tsx`) also owns Escape while a call runs (D 4204: Escape asks to end it). **Search must not open over a running roll call**, or Esc closes the wrong thing. D's handler does not guard this; the real one should (Q5).
- `components/AlertBell.tsx` l.65 and `components/TopBar.tsx` l.75 close a popover with Escape and return focus to the button. Same.
- Z-index to respect: roll-call ask dialog 80-81, overlay 90 (`styles/v2/rollcall.css` l.23-86). Search sits below both, at `z-index: 70`, and closes when a call starts.
- The browser may use Ctrl K itself (Chrome's search bar). Inside a page `preventDefault()` on `keydown` wins in a normal tab, and the launcher opens `chromium-browser --app` (no address bar), so it is safe on the box.

### 1e. Charts, print, PDF: what the repo has

- **No chart library.** `web/package.json` dependencies are only `react`, `react-dom`, `react-router-dom`. The only drawn graphics are hand-written inline SVG (`components/ZoneScene.tsx`, `components/rooms/RoomScene.tsx`, `AreaEditor.tsx` `<polyline>`) and CSS bars (`components/rooms/DayStrip.tsx`, `RoomRuler.tsx`). D's Insights draws everything the same way: inline `<svg>` rings with `stroke-dasharray`, `<polyline>` lines, and `div` bars with percentage heights (D 996-1000, 1060, 1075, 1096, 1106). **Copy D. Add no dependency.** The "ring" maths is `ring(p) = p + ' ' + (100 - p)` on a circle `r=15.9155` (D 4421).
- **No print CSS.** `grep` finds no `@page`, `@media print`, or `window.print` anywhere in `web/`, `mobile/` or `index.html`. The only media queries are `max-width` and `prefers-reduced-motion`.
- **No PDF library anywhere.** `engine/requirements.txt` has no reportlab, weasyprint, fpdf or similar (it has `openpyxl`, `opencv`, FastAPI). Nothing in `web/package.json` either. Recommended: **browser print with `@page { size: A4; margin: 0 }` and `window.print()`**. Chrome's print dialog has "Save as PDF", so the manager can make a PDF without any new package. This adds no dependency. If the owner wants a PDF file the box produces itself (e.g. to attach to an email), that needs a new library and is a bigger decision (Q1).
- D pages are exactly 794 x 1123 CSS px (A4 at 96 dpi), `box-sizing:border-box; padding:34px 42px 26px`, `overflow:hidden`, white (DR 15, WR 15). Each page repeats the header (logo tile "LS", title, nursery name · date range, `Ref.` and `Page n of 4`, DR 19-21) and a footer line "Built by VisionGuard from the room, door and staff-entrance cameras · generated … · Confidential · nursery management" (DR 66, WR 66). The footer says "compared with Sun 29 Nov – Thu 3 Dec" in the Weekly. Print rules needed:
  - `@page { size: A4; margin: 0 }`, and `.rp__page { width: 210mm; height: 297mm; break-after: page; }`.
  - Hide everything except the report. The shell is a locked 100vh frame with inner scrollers (`AppShell.tsx` doc, `.shell`, `.shell__body`, `.shell__pagecol`), so print would show only one screenful. Under `@media print` set `html, body, #root, .shell, .shell__main, .shell__row, .shell__pagecol, .shell__body { height:auto; overflow:visible; display:block }` and `display:none` on `.sidebar`, `.topbar`, banners, `.shell__detail`, `.shell__cover`, the roll-call overlay, the toast, the report's own toolbar. Best done with one class on `<body>` while the report page is mounted, so no other page's print changes.
  - Force the light palette. Dark mode is `body.dark` (`styles/tokens.css` l.55). Remove that class from the printed output (or give `.rp__page` its own fixed colours, as D does: `#ffffff`, `#1f2b26`, `#33705b`, `#eef5f1`, `#b4473a`). **Own fixed colours is simpler and safe.**
  - `-webkit-print-color-adjust: exact; print-color-adjust: exact` so the green summary box and the bars keep their fill.
  - Arabic: the D pages are English only. The console has `html[lang=ar]` right-to-left. A report page needs `dir` per language and the Noto Sans Arabic font (`styles/app.css` l.33-41). Whether the report itself must exist in Arabic is a question (Q8).
- **Fonts.** D loads Albert Sans from Google Fonts. The console already does the same in `web/index.html` l.14-17 (`fonts.googleapis.com`). On the box that is never online (`jetson-production-board`: "NOT really on site", Cloudflare tunnel only), so print falls back to `system-ui`. Page overflow risk: D's pages are `overflow:hidden` at fixed height, so a wider fallback font can push a line off the page. Build with `overflow:visible` plus a "page full" check in the page tests, and never clip silently (Q7).
- **Download pattern** (if a file is wanted): `services/http.ts` `download()` l.432 and `exportPickups` / `exportIncidents` (`services/api.ts` l.2007, 2057) are the model for CSV. They return a Blob and name it. A server-made PDF could use the same helper, but there is no PDF maker (see above).

### 1f. Settings: the Reports card

- `pages/Settings.tsx` (LF) l.541-546: `<Section title={t('v2.settings.reportsTitle')} lead={t('v2.settings.reportsLead')}>` with one `role="status"` line `v2.settings.reportsNotice` = "Not running yet: daily and weekly reports arrive later. Nothing is sent from here." (`i18n/v2/settings.ts` l.54, AR l.112; parity). **This sentence becomes false in slice 5 and must go.** No engine test or script pins it (grep of `engine/`, `web/scripts/`, `tools/` found none; only the two i18n files and `Settings.tsx`).
- D's Reports card (D 1903-1917, data D 4674-4676): lead "Summaries that go out by themselves."; a "Preview" button; row "Daily report" with sub "After the last child leaves · 4-page PDF: quality of service, rooms, children, pickups, staff, events, follow-ups" and two fixed chips "In-app" and "Email" (always on, not toggles: every chip is drawn in the same accent fill); row "Weekly report" with sub "Every Sunday · 4-page PDF: the week against last week, rooms, children, staff history, pickups, events, actions", a **When** `<select>` with one option ("Sunday") and a `<input type="time" value="08:00">` that has no handler in D; then **Recipients** chips with × ("Dina Fahmy", "Owner · Hany Fahmy", "Nursery office") and a dashed "+ Add".
- Gaps in D that the real card must settle (see `notes/settings.md` l.32-37, l.62, l.71-73):
  1. The Alerts card also has a "Daily report" row with a **time input default 16:30, email chip only** (D 5196, `nReportAt`). That is a second place to set the daily time, and "After the last child leaves" (the Reports card) is a different rule from a clock time. The real slice must have ONE daily-report setting (Q2).
  2. D's recipients are three samples (a Manager, "Owner · Hany Fahmy", "Nursery office"). Real recipients come from the box: existing alert recipients (`AlertSettingsCards afterRecipients`, `components/AlertSettings.tsx`) already hold the email list. Reuse that list and do not invent a second one (Q3).
  3. The "Preview" button must open the real report for today or last week, not a toast.
  4. The old "noon report" (`ReportStatus`, `AlertSettings.tsx` l.250-323, `engine/vg/alerts/catalogue.py` REPORT_LIMIT) is the school's noon attendance message and is still wired to the alert row `{ id: 'report', kind: 'attendance' }` (l.147-148: "The engine's daily attendance message is the design's 'Daily report'"). That line stops being true once the real report exists. Owner decides: replace it, keep both, or retire the noon message (Q2).

## 2. What D shows (the design to match)

### 2a. Insights page (D 961-1117; logic D 4454-4491; data N_HIST etc.)

Layout: one scrolling column (`max-width: var(--maxw)`, gap 18), no docked panel. **No engine-down banner** (`notes/placeholders.md` l.11: Insights, Incidents and People have none in D). Manager only.

- Header (D 965-973): h1 "Insights / الرؤى", lead "How the nursery is doing over time." plus grey "· {period cover}" (`per(P)`), Today / Week / Month switch (`Segmented`), and a primary **"Export PDF" / "تصدير PDF"** button. In D the button only flashes "Report ready: see 'Weekly report' on the canvas." (D 4468). Real: it opens the Weekly report (Week), the Daily report (Today). "Month" has no report in D (Q10).
- **A. Supervision** (D 975-1037): title, a "See the numbers / Show the chart" text toggle (`N.IN.t.sup`, `numsT`), a one-sentence take (`supTake`, D 4470), a live strip titled "The rooms behind these numbers, live" with three room tiles that carry an AI overlay and a pulsing red dot (D 980-991; rooms chosen by D 4465 as fixed ids `tb`, `kg1`, `ta`); a donut (150 px) with the average and "supervised" and a delta chip vs the last period; a per-room list (name, small ring, %, "{m} min alone", five tiny day bars) sorted lowest first, each row opens the room (`rTab` week or now); a numbers table as the alternative view; then **the alone heat map**: rows = rooms, 17 half-hour columns 07:30-15:30, red depth by minutes alone, hatched = not watched (garden is only watched 10:00-11:30 in D), each cell opens Incidents filtered by period, kind and room (D 4463 `go('incidents', {incPeriod, incKind:'alone', incRoom})`), a "min alone in total" sub-line, and its own numbers table.
- **B. Ratio** (D 1042-1052): one stacked bar per room (within target vs below target, "! n% below"), a take, a numbers table. **C. Occupancy** (D 1053-1065): per-room "about {avg} average, peak {p}, {places} places" bar, a line chart of people in the building by half hour with ticks, "peak about 64 at 10:30", a numbers table.
- **D. Alerts and response** (D 1067-1090): stacked bar chart per day (alone red, danger, unknown), a take, a table; beside it a button card "Average response {n} s" that opens Incidents sorted slowest first (`incSort 'slow'`, which slice 4 built: `slowestFirst` in `app/incidentsView.ts`).
- **E. Staff and pickups** (D 1091-1112): bar chart "staff on time" per day, "Late this week: Nour 2x, Omar absent 1x" (a name list), and the **pickup rush** chart (20 five-or-ten-minute bars, a shaded 13:30-15:00 window, "The rush is 15:00-15:10, about 6 pickups on an average day", and a link "Late pickups this week: 3 (2 families)" to the Pickup log). Footer hint `N.hoverHint`.
- D's honesty gaps the real page must not copy (rule 4, rule 5):
  - Every sentence "take" in D is fixed text ("KG1 is lowest today because a teacher can't be confirmed since 14:10"). N5-FR-002 says comments are **built by fixed rules from the figures**. The takes must come from one pure function per take (`app/insightsView.ts`), with a test per rule, and say nothing when the numbers do not support it.
  - Fixed example names (Nour, Omar, Saleh family), fixed counts ("3 (2 families)"), and fixed room ids drive D. All of it is data on the real page.
  - The live strip uses `aiOf(...)`, a drawn fake overlay. Real: the three rooms that need attention now, drawn with `RoomScene` (`components/rooms/RoomScene.tsx`, own `rooms` overlay, nameless, rule 3). If no room needs attention, the strip says so in words and draws nothing (`Empty`).
  - Percentages with one decimal and "target 98%": the target is D's, not a setting. The real target must come from a setting or be left out (Q11).
  - D's "Supervision" uses Sun-Thu (five nursery days, `N_WDAYS`). The real week is the box's **working days** setting (default Saturday to Thursday, STATUS.md l.105). Today's `periodRange('week')` in `app/incidentsView.ts` l.204 is the **last 7 days** (rolling), not the working week. Insights and the Weekly report must agree with each other (Q10).
  - Hatched "not watched" cells mean "no data". Zero, "none", and "not watched" are three states (spec Edge cases): zero minutes alone is a light cell, not hatched.
  - Occupancy: "{places} places" uses the room's `places`. No capacity set means no percentage (AGENTS rule 5). Several fields exist: `Room.places`, `RoomsSummary`, `RoomDay` (supervised, aloneSeconds, aloneEpisodes, cantConfirmSeconds, notWatchedSeconds). **There is no per-room ratio history, occupancy history, half-hour alone data or pickup rush data on the wire today** (`services/wire.ts` l.2053-2120). That is the engine note's work; the console needs new wire types (§6).

### 2b. Daily report (DR; 4 A4 pages)

| Page | Parts (DR line) | What each part needs |
|---|---|---|
| 1 | Header; **Summary of the day** (DR 24-30): one paragraph plus four tiles (children came, staff came, alerts all answered, follow-ups); **1 Quality of service** (DR 32-61): the 5 measures today against the last 5 nursery days, each with a bar series, a chip ("1.5 below usual"), and a target line; **2 Rooms** (DR 63): table room, teachers, children/places, target ratio, supervised, alone, over ratio, status; **3 The day at a glance** (DR 64): per-room timeline strip with legend | records for every figure; the summary text is rule-built |
| 2 | **4 Children** (DR 76): came, absent (reported/not), average arrival, in by 09:00, outdoor time, matched at door; per-room table (enrolled, came, absent, first in); arrivals by half hour; "Absent today" list with reasons. **5 Pickups** (DR 77): children home with N adults, matched by face / checked by staff, busiest half hour, **parents messaged (WhatsApp)**, "Who picked up" by relation (mothers, fathers, drivers, grandparents, nannies, aunt/uncle), pickups by half hour, an **Exceptions** table | see gaps below |
| 3 | **6 Staff** (DR 89): name, role, room, in, out, hours, status; totals (came, average in/out, hours, on time); notes. **7 Danger areas** (DR 90): count per area | staff register, danger-area history |
| 4 | **8 Events log** (DR 102): every alert in order with who answered and how fast; **9 Follow-ups for tomorrow** (DR 103): action, reason, owner, by date; signature line "Prepared by VisionGuard, automatically / Reviewed by / Date" (DR 104) | incidents, rule-built follow-ups |

Honesty gaps (each one is a decision for the owner, none may ship as D draws it):
- **"68 parents messaged · 2 held · 1 failed"** (DR 77). WhatsApp is not connected and not built (STATUS.md l.14). The part must be absent or say "not connected" (Q12).
- **Absent reasons** ("Sick · mother called 07:40", "Family trip · till Tue", DR 76). Nothing records why a child is absent. Show names only and "No notice recorded", or leave the reasons out.
- **"Who picked up" by relation** and **"Face match only 71%. Sara Adel checked and released her"** (DR 77): depends on whether an authorised adult has a relation field and whether the teacher's check records the match score and the name. The engine note owns this; if absent, show only what exists (matched by face, checked by staff).
- **Outdoor time** (DR 76): only exists where an outdoor room is watched. Else "not measured".
- **Unknown adult count / "Unknown adults" quality tile** (DR 57-61): the adult-or-child engine has no model; the Home tile is already "Off". The report tile must also say "Off", with the same sentence, and never print 0 (owner decision 7, spec l.238).
- **"Follow-ups"** (DR 103) have an owner and a date. D invents both ("Dina + installer", "Wed 16 Dec"). Rule-built follow-ups can name a *reason* and a *room* from the figures. An owner and a due date are human choices: leave them blank for the manager to write, or leave them out (Q13).
- **Staff statuses** "Excused", "Absent", the sentence "doctor's appointment, approved Thu" and "2nd time this month" (DR 89). A reason needs a record. "2nd time this month" can be rule-built from the register.
- **"Reviewed by Dina Fahmy, Manager"** and the weekly **"Approved by Hany Fahmy, Owner"** (WR 106): names must come from real accounts or the lines become empty signature lines, as paper has. A pre-printed name would claim someone reviewed it.
- **"Ref. LS-D-2026-12-13"**: make the reference from real values (`D`/`W`, year, month, day or ISO week). **Generated time** says "after the last child left" (DR 66, 17:05). Real: the real clock time the box made it.
- The report names children. **Teachers do not read reports** (spec l.355 and the engine rule that `/people` etc. are Manager-only). The notice sent to recipients carries no names and no picture (N5-FR-003).

### 2c. Weekly report (WR; 4 A4 pages)

| Page | Parts (WR line) |
|---|---|
| 1 | Header; **Summary of the week** (WR 24-28) with "Targets met 4 of 5, last week 3 of 5"; **1 Quality of service** (WR 29-58): the 5 measures for the week against last week with chip and target line ("met" / "missed"); **2 Day by day** (WR 60): table per day (children, supervised, alone, danger area, staff on time, pickups, late, unknown); **What went well** / **needs attention** lists (WR 61-63); **3 Answer time** chart per day (WR 64); **4 Danger areas** this week |
| 2 | **5 Rooms** (WR 76): per room average / peak / places, target, week %, five day values, alone, over ratio; **6 When children were left alone** (WR 77): half-hour heat map plus "10 of 11 minutes between 10:00 and 10:30"; **7 Children** (WR 78): enrolled (+1 this week), attendance %, days absent (4 without notice), average arrival, peak at once, outdoor a day, per-room table |
| 3 | **8 Staff history** (WR 90): arrival time every day, hours on site, late; **9 Pickups and the door** (WR 91): children home, matched by face, late pickups (list), unknown adults, parents messaged (WhatsApp), late pickups table |
| 4 | **10 Events log** (WR 103): every alert of the week; **11 Last week's actions** (WR 104): "Done / Not started / Open" with notes; **12 Actions for next week** (WR 105): action, reason, owner, by; signatures "Prepared / Reviewed / Approved by Hany Fahmy, Owner" |

Extra gaps beyond the Daily ones:
- **"Last week's actions" with status Done / Open** (WR 104) needs an actions record the product does not have. The only honest build: list last week's rule-built follow-ups and let the Manager mark each Done or Open (a tiny new record), or leave this part out (Q13).
- **"Targets met 4 of 5"** needs five targets (supervision 98%, alone ≤ 5 min a week, staff on time 90%, pickups ≤ 3 late, unknown all stopped). D hard-codes them (WR 34, 40, 46, 52, 58; DR 37, 43, 49, 55, 61). They are the nursery's choice; they need a place to live, or the report prints no target line (Q11).
- **"compared with Sun 29 Nov – Thu 3 Dec"** (WR 66): a real previous period; with no previous period every chip says "no earlier week" and "Targets met" shows only this week.
- **"Reviewed by"/"Approved by"** as above.
- "What went well" / "needs attention" (WR 61-63) are **the comments N5-FR-002 says are rule-built**. Each line needs a rule id, a threshold and a test. Keep the rule list short and write them in `app/reportView.ts` or on the engine side, not both (one source: the engine builds, the console words them, as slices 3-4 did).

### 2d. The reader and print in the console: D has none

D draws the reports as canvas boards only (`canvas.json` boards `N-Daily-report.dc.html`, `N-Weekly-report.dc.html`). Every in-console entry point just flashes "see 'Weekly report' on the canvas": Insights Export (D 4468), Home link (D 4705), Settings Preview (D 4676). There is **no in-console report page, no print button, no "ready" notice, no reports list** in D. Spec N5-FR-003 requires "readable and printable in the console". So slice 5 must make the console reader with no design to match: show the 4 A4 pages stacked in a grey well (as the canvas does: `background:#cdd3ce`, pages with a drop shadow), a thin toolbar (Daily / Weekly switch, date or week stepper, "Print" button) and nothing else. Build it from the canvas pages (copy their layout, sizes and colours). State it plainly as "no design for the reader, built from the canvas pages" (Q1).

D's privacy log (D 3988) lists "Dina Fahmy · downloaded · Weekly report · Sun 6, 08:01". So D expects **opening or downloading a report to be logged**. Today the Privacy log is "Not running yet" (`v2.settings.privacyNotice`, parity; slice-4 note l.40-41 says "make it write the privacy log or do not ship"). A report names children, so reading and printing it is a privacy event. Writing the audit entry before returning the pages follows AGENTS rule 11's idea. Whether the privacy log itself is built in slice 5 is out of scope (the spec lists no slice for it); the **audit entry** (`self._log(actor, action, subject, detail)`) is cheap and should be written when a report is opened (Q14).

## 3. Search (Ctrl K) design to build

D's logic (D 4681-4703, key handling D 4196-4204):
- Opens with Ctrl K or Cmd K, which toggles; the button in the header also opens it. Closes with Esc, the backdrop, or choosing a result. The other popover (`pop`) closes on open.
- With no query it shows the blank hint and nothing else (no recents, no suggestions).
- Groups, in this order: **Rooms** (match on EN or AR name; context = the room's state chip), **Staff** (name; context "role · team"; opens attendance with that person), **Authorised adults** (name; context "relation, {family} family"; opens People list with the name; also family rows: "{f} family", opens Pickup filtered by family), **Incidents** (match on the kind word or the place; at most 4; context "day time"; opens Incidents with that incident selected, period today or week), **Pages** (Late pickups, Insights, Incidents, Timesheet, Pickup log, Privacy log, Settings > Reports, with hidden keywords; for a Teacher only Incidents and Pickup log).
- ↑ ↓ move (wrapping), Enter opens the selected, selection resets to the first row on every keystroke.
- **D does not search children** (D 4686-4692 has no children group). N5-FR-004 adds them, so this is new design: a **Children** group, same row shape (context = room, "Child"), and opens the child (People list with `?query=`, a Manager only). A Teacher cannot read `/people` (Manager-only prefix in `engine/vg/auth/deps.py` l.92), so a Teacher's search shows rooms, today's incidents and pages only, plus children only if the engine decides a Teacher may see a child by name (a child is named at the pickup door and in today's pickup list, which a Teacher can read). Q4.
- **D leaks to a Teacher**: the Staff and Authorised adults groups have no role test in D (D 4684-4690). Real search must follow the role (spec N5-FR-004, "the signed-in role is allowed to see").

Where the search runs (decision, owner-light): **one engine call `GET /search?q=` that filters by role on the server** is the smaller mechanism and the safe one (permissions by path/role live on the server, AGENTS "Permissions are decided by path"). The alternative, loading rooms, incidents, people and staff into the console and filtering there, makes four calls per keystroke or one big load and cannot hide children from a Teacher except by hiding the call. Recommended: engine endpoint with a short debounce (about 200 ms) and a minimum of 2 characters. A search results link is built from a typed result `{ kind, id, title, context, path }` and the console only navigates. The engine note should cover the endpoint.

Result links already supported (checked with `useLinkedItem` and `useSearchParams`):

| Result | Opens | Works today? |
|---|---|---|
| Room | `/rooms?room=<id>` | yes (`Rooms.tsx` l.56 `useLinkedItem('room')`) |
| Incident | `/incidents?incident=<id>` | yes (slice 4; `Incidents.tsx` l.45) |
| Pickup row | `/pickup?pickup=<id>` | yes (`Pickup.tsx` l.59) |
| Child / adult | `/people?query=<name>` | yes (`People.tsx` l.46) |
| Staff | `/attendance?person=<key>` | yes (`Attendance.tsx` l.111) |
| Family | none today | needs a Pickup `?family=` param or drop the family row (D opens `pkFamily`) |
| Pages | route paths | yes |

For Insights drill-downs (D 1003, 1027-1030, 1071-1082 click-throughs), `Incidents.tsx` reads only `?incident=`. To open "Incidents, alone, this room, this week" the page needs `?period=&kind=&room=&sort=` (D passes `incPeriod, incKind, incRoom, incSort`, D 4463, 4476). That is a small edit to `pages/Incidents.tsx` (LF): initialise its state from the search params (mirror `People.tsx` l.45-56). `Pickup.tsx` needs `?period=week` for "Late pickups this week" (D `pkPeriod`). Attendance has no "timesheet" view matching D's `saView: 'timesheet'` (check `Attendance.tsx` before linking; D 4478 links there).

## 4. Pattern pages to copy

- **`pages/Incidents.tsx`** (LF, 13.9 KB, 312 lines) and **`pages/Pickup.tsx`** (LF, 16.8 KB): `PageHead` with `Segmented` period, `StatTiles`, `useAsync(load, deps, initial, REFRESH_MS)`, `DataNotice`/`Empty`/`LoadError` from `components/ui.tsx`, `useAccount().role === 'admin'` as a hint only, `useLinkedItem`, `useSite().site?.today` for the site's own date, `formatCount`, `formatShortDate`, `formatList` from `services/format.ts` (CRLF, assertions in `web/scripts/check-format.ts`).
- **`app/incidentsView.ts`** (LF, parity, 9.9 KB): pure rules, `Period`, `periodRange`, `coverText`, `averageText` ("No data yet" when none), `slowestFirst`. Copy the idea into `app/insightsView.ts` and `app/reportView.ts`. New files must be added to `PARITY_FILES` (`tools/check_parity.py` l.130-135 has the slice-4 line `app/incidentsView.ts`) and byte-copied to `mobile/src/app/`, or the mobile `tsc` step and the parity gate fail.
- **`i18n/v2/incidents.ts`** (LF, parity, 20.8 KB): module shape `en = {...} as const satisfies Record<string,string>; export type Key; ar: Partial<Record<Key,string>>`. New `insights.ts` and `reports.ts` (and `search.ts` or put it in `shell.ts`) register in `i18n/v2/index.ts` (import, `| X.Key` in `V2Key`, spread in `v2En`, `v2Ar`) and in `PARITY_FILES`. `i18n/keys.ts` and `ar.draft.ts` (CRLF) are generated from the spread, so check whether they need a line.
- **`styles/v2/incidents.css`** (LF, 5.3 KB): block `.inc`. New blocks `.ins`, `.rp`, `.srch`; add the `import` lines in `main.tsx` l.14-33 (LF).
- **`components/v2/DetailPanel.tsx`**: not needed (Insights has no panel; the reader has none).
- **`components/rollcall/RollCallOverlay.tsx`**: the mounting pattern for the search overlay: one component mounted in `AppShell.tsx` (LF) beside `<RollCallOverlay />`, state in a small provider (`app/useRollCall.tsx` is the model) so the header button and the keyboard shortcut share one `open` flag.
- **`components/rooms/DayStrip.tsx`** and `RoomRuler.tsx`: the per-room timeline strip for "The day at a glance" (DR 64); reuse `rulerRows.ts`.

## 5. Every "not running yet" / "will be built" string to change

| Where | Item | Action |
|---|---|---|
| `i18n/v2/nursery.ts` EN l.36, AR l.88 (web and `mobile/src/i18n/v2/nursery.ts`, parity) | `v2.nursery.insights.notRunning` | delete both; move title and lead to the new module or keep them |
| `components/NotRunning.tsx` | the whole file | delete (last user) |
| `app/routes.tsx` (CRLF) l.145-151 | comment and stub route | real `<Insights />`; keep `RequireRole role="admin"`; add `reports/daily` and `reports/weekly` (or `report/:kind`) routes, also Manager-only |
| `i18n/v2/home.ts` l.159 and AR twin (web and mobile, parity) | `v2.home.qosSub` "will be built on" | change to "every daily and weekly report is built on" (D 4704) |
| `pages/Home.tsx` (CRLF) | add "Today's report →" link (Manager, only when a report exists) | new key `v2.home.qosReport` EN/AR (D 4704) |
| `i18n/v2/settings.ts` l.54, AR l.112 (web and mobile, parity) | `v2.settings.reportsNotice` | delete; replace with the real Reports card strings |
| `pages/Settings.tsx` l.541-546 | the notice-only Reports section | the real card (daily, weekly, recipients, Preview) |
| `i18n/v2/settings.ts` l.57, AR l.115 | `v2.settings.privacyNotice` ("views and downloads of recordings are not logged yet") | **leave as is** unless slice 5 starts the privacy log. If a report is logged to the audit entry only, the sentence about "recordings" stays true |
| `components/AlertSettings.tsx` l.147-148 | comment "the engine's daily attendance message is the design's Daily report" | rewrite per Q2 |
| `STATUS.md` (CRLF) l.14 | "Not running yet, and the pages say so: Incidents, Insights, WhatsApp." (the line still lists Incidents, which slice 4 built: remove it too) | remove Insights; keep WhatsApp |
| `specs/038-nursery-console/spec.md` N1-FR-010 | lists Insights among pages that say "not running yet" | add "closed by slice 5" |
| `specs/038-nursery-console/notes/placeholders.md` l.49-50, l.73; `notes/shell.md`; `notes/home.md` l.17, l.105 | older notes | tick off (docs only) |
| `specs/038-nursery-console/tasks.md` | stub task from slice 1 | add a slice-5 task list (`tasks-slice5.md`) |

Engine strings and tests: I found nothing in `engine/` that pins Insights or a report "not running" wording (`engine/tests/test_pickup_alerts.py:298` asserts the OTHER way: `"not running yet" not in row["detail"]`). `engine/vg/alerts/catalogue.py` REPORT_LIMIT and the noon report text are the existing "daily report" in the engine, see 1f.4. `specs/038-nursery-console/contracts/engine-api.md` has no Insights or reports endpoint yet.

## 6. Wire and API the console will need (names only; the engine note owns the shapes)

- `getInsights(period)` -> per-room supervision, alone minutes, ratio %, occupancy avg and peak, a per-day series, alone minutes by half hour per room, incident counts per day by kind, average and slowest response, staff on time per day, late staff names, pickup rush per slot, late pickups count. All **fractions or counts, never pre-made sentences**. The console words them. Every field is nullable: `null` = no data, never 0. (`RoomDay` already has the first part for a room; the half-hour, ratio, occupancy and rush series do not exist on the wire.)
- `getReport(kind: 'daily'|'weekly', date)` -> the whole report as typed sections, plus `generatedAt`, `ref`, the previous period for the chips, and each rule-built comment as `{ rule, tone, args }` for the console to word (so the same rule words in English and Arabic). 404 with a reason when the day or week is not closed yet, not a 5xx.
- `getReportsList()` -> which reports exist (date, kind, ready) so Home's link and the Settings Preview know what to open.
- Settings: `getReportSettings` / `saveReportSettings` -> daily time or "after last child", weekly day and time, recipients.
- `searchAll(q)` -> typed results (see §3).
- A report request must write the audit entry **before** returning the pages (AGENTS idiom `self._log(...)`).
- All go through `services/api.ts` (CRLF) and `services/wire.ts` (CRLF), which are parity files: edit, then byte-copy to `mobile/src/services/`.

## 7. The phone app

- D has **no phone design**. D is the desktop console only. Spec 038 puts Insights, reports and search on the console. `tools/check_parity.py` l.115-117: "console is nursery-only; phone nursery spec pending (038)". The phone has no Rooms, Pickup or Incidents page (mobile `pages/` has no nursery pages). So: **no Insights, report or search page on the phone in slice 5.**
- Parity files this slice WILL touch (mobile gets them for free, bytes identical): `i18n/v2/nursery.ts`, `home.ts`, `settings.ts`, `index.ts`, new `i18n/v2/insights.ts`, `reports.ts` (and a search module), `i18n/en.ts`, `ar.draft.ts`, `keys.ts`, `services/api.ts`, `wire.ts`, `format.ts` (if a report date helper is added), `types.ts`, and new `app/insightsView.ts`, `app/reportView.ts` (add both to `PARITY_FILES`). The mobile `tsc` will compile them, so a changed type that mobile code reads is a mobile edit.
- Reports to the phone: spec l.355 says recipients get **a notice with a link, not the report**. A link opens `/reports/...` on the site, which on a phone is the console in a browser or the phone app via `app/siteLinks.ts` (parity). If a phone app screen for a report is wanted it is a later phone spec. State this in the plan, not as a hidden gap (Q15).
- `mobile/src/app/navigation.ts` (CRLF) and `mobile/src/app/routes.tsx` (LF): no Insights route. Leave alone.

## 8. Page-by-page build plan (smallest mechanism)

Order: wire and rules, then Insights, then the report reader (Daily, then Weekly), then search, then the small hooks. Every pure rule has a test; every number the page draws is from the engine answer.

1. **Wire and API** (`services/wire.ts` CRLF, `services/api.ts` CRLF; byte-copy to mobile): types for `Insights`, `Report` (sections), `ReportComment`, `ReportSettings`, `SearchResult`; calls from §6. `parseX` helpers fill nulls ("nobody said"), as `parseRoom` does. Add a check to `web/scripts/check-api.ts` only if the pattern exists for the other calls.
2. **`app/insightsView.ts`** (new, LF, parity): `ring(p)`, `barHeight`, `cellShade(minutes, max)`, `takeLine(...)` per rule (supervision, heat, ratio, occupancy, incidents, staff, rush; each returns `null` when the figures do not support a sentence), `coverText(period)`, the "numbers vs chart" toggle state. Pure, tested.
3. **`app/reportView.ts`** (new, LF, parity): page order and section lists, "targets met" count, `refText`, chip text "1.5 below usual" / "1.2 better" (`null` without the earlier period), `commentText(rule)` mapping, `pageFits` helper.
4. **`i18n/v2/insights.ts`, `reports.ts`** (new, LF, parity): EN complete from D; AR from D (D carries Arabic for every Insights string: D 4454-4491 `tr(en, ar)`; the report boards are English only, so report AR is new text, Q8). Register in `i18n/v2/index.ts`; delete `v2.nursery.insights.notRunning` and the now-duplicate title and lead.
5. **`pages/Insights.tsx`** + **`components/insights/*`** + **`styles/v2/insights.css`** (new, LF): `PageHead` + `Segmented` (Today/Week/Month) + **Export PDF** = open the report reader for that period. Sections A to E as D. One `Card` shell per section with the "See the numbers / Show the chart" toggle (local state, `useState`, no persistence). Charts: `Ring`, `Bars`, `StackedBars`, `Heat`, `LineChart` as tiny inline-SVG/CSS components in `components/insights/charts.tsx`, no dependency. Each chart has a table twin (D does: that is its accessibility story). Live strip: only rooms needing attention now (from `getRooms`), drawn with `RoomScene`, else an `Empty`. Refresh: `useAsync(..., 60_000)` (these are slow figures). No engine-down banner (D has none), but a `LoadError` and "VisionGuard isn't answering" state where the load fails, never old numbers (spec Edge cases: dashes, not last value).
6. **Insights drill-downs**: edit `pages/Incidents.tsx` (LF) to read `period`, `kind`, `room`, `sort` from the URL; `pages/Pickup.tsx` (LF) `period`. Confirm each target page's real filter names before linking.
7. **`pages/Report.tsx`** + **`components/report/*`** + **`styles/v2/report.css`** (new, LF): route `/reports/:kind` with `?date=` (daily) or `?week=` (weekly), Manager only. Toolbar (`Segmented` Daily/Weekly, a date or week stepper that only offers closed days that have a report, **Print** button -> `window.print()`), then 4 `.rp__page` boxes stacked in a grey well. Page components: `ReportHeader`, `ReportFooter`, `Summary`, `QualityStrip` (5 measures, the Unknown-adults tile says Off), `RoomsTable`, `DayStrips`, `Children`, `Pickups`, `StaffTable`, `DangerAreas`, `EventsLog`, `Actions`. A part with no data prints "No data yet" in its own box (WR/DR wording: "no data yet", spec N5 scenario 1). `@media print` per §1e. Test by opening print preview on the recorded clip; page-overflow check in a unit test counting rows.
8. **`pages/Settings.tsx`** (LF): replace the Reports notice with D's card: Preview (opens the reader for today), Daily row (time or after-last-child per Q2; In-app and Email chips shown as fixed, not as toggles unless they are real), Weekly row (day select from the working days, time), Recipients (reuse the alert recipient list, Q3). Remove `v2.settings.reportsNotice`. Engine-side endpoints from §6.
9. **`components/TopBar.tsx`** (LF) + **`components/search/SearchButton.tsx`** + **`SearchOverlay.tsx`** + **`app/useSearch.ts`** (new, LF) + **`styles/v2/search.css`**: the button between the date and the cameras line (D 205), the overlay (D 3596-3620), `Ctrl K` on `event.code === 'KeyK'` with `ctrlKey || metaKey`, no Alt or Shift, `preventDefault`, bound on `document` while the top bar exists (copy `TopBar.tsx` l.51-61). Mount overlay and provider in `AppShell.tsx` (LF) next to `RollCallOverlay`. Close on Esc / backdrop / choose; do not open while a roll call runs; close if one starts. Debounce 200 ms, min 2 characters, ignore a slow answer for an older query (keep the latest request id), `aria` role `dialog`, results `role="listbox"` with `aria-activedescendant`. Teacher gets the shorter groups.
10. **`pages/Home.tsx`** (CRLF) + `i18n/v2/home.ts`: reword `qosSub`; add the "Today's report" link only for a Manager and only when `getReportsList` says today's report is ready; optional sparkline and chip from `getInsights` (Q9).
11. **Notice to recipients**: engine sends the email/in-app line with a link and no names or picture (engine note). Console: nothing except the in-app bell row that opens `/reports/daily?date=…` (a new attention kind `report`, or an existing `system` item; decide with the engine note since `app/useAttention.ts` is a CRLF parity file with `Record<kind, ...>` tables, and a new kind forces a mobile edit; Q16).
12. **Hooks and cleanup**: delete `components/NotRunning.tsx`; update `routes.tsx` comment; add new files to `tools/check_parity.py` (LF); byte-copy parity files to `mobile/src`; `STATUS.md` (CRLF), `spec.md`, `tasks-slice5.md`.
13. **Checks before done**: `python -m pytest engine`, `cd web; npx tsc -b --force`, `cd mobile; npx tsc -b --force`, `python tools/check_parity.py`, `npm run check:format`, `python -m pyflakes engine/vg engine/tools engine/tests`, `git diff --stat` for the CRLF files. By eye (Mohamed): the printed A4 pages, the Arabic layout, Ctrl K on the Jetson's `chromium --app` window.

## 9. Owner questions (recommended answer first)

1. **PDF: browser print or a server PDF?** Recommended: **browser print** (`@page A4`, `window.print()`, "Save as PDF" in the print window). No new package, no new model, the same pages as the canvas. A server-made PDF (to attach to the email) needs a new library and a new thing to test. Also: D has no in-console reader; I will build one from the canvas pages. OK?
2. **One daily-report setting.** D has two (Alerts "Daily report" with a time default 16:30, and Reports "after the last child leaves"). Recommended: **one row, in Reports**, "after the last child has left, but not later than {time}"; the Alerts card row goes. And the old noon attendance message: **keep it separate until you say stop**, or retire it? (Recommended: keep, rename its row "Noon attendance message".)
3. **Recipients.** Recommended: **reuse the alert email list** as the report recipients, with the Manager able to tick who gets reports. D's three sample recipients (Owner, Nursery office) are not records. Owner and office: add them as normal email recipients if wanted.
4. **Search scope.** Spec says rooms, staff, children, authorised adults, incidents; D has no children and shows staff and adults to a Teacher. Recommended: **Manager = all five plus pages; Teacher = rooms, today's incidents, pages only (no names of adults or staff).** Children for a Teacher: only those in today's Pickup log. Is that right?
5. **Search during a roll call.** Recommended: **Ctrl K does nothing while a roll call runs**, so Escape stays with the roll call.
6. **The "alone" figures are "not yet checked on a real room video".** Recommended: **print that note once under the Quality of service tile on the report and on Insights** (small grey line), until a real-room test passes. Else the report claims more than we know (rule 5).
7. **Fonts and page fit.** The box has no internet, so Albert Sans and Noto Sans Arabic from Google Fonts do not load there. Recommended: **ship the two font files with the console** (they are already named in `app.css`), or accept `system-ui` in print. Your choice affects how many table rows fit a page.
8. **Arabic reports.** D's report boards are English only. Recommended: **the report prints in the language the console is set to**, with the Arabic written by us from the same strings (you review). Or English only for now?
9. **Home tile chips and sparklines** (the "↑ 1.2 better" and the small line, D 4430-4440): recommended **yes, but only when the earlier period has data**; otherwise no chip. Or leave Home as built?
10. **What is a "week" and does "Month" have a report?** Recommended: **the week = the box's working days (Settings > working week), ending the last closed working day**; Insights Week = the same week; Today and Month have no PDF in D, so **Export PDF opens the Daily report for Today, the Weekly report for Week, and is hidden for Month**.
11. **Targets** (supervision 98%, alone ≤ 5 min a week, staff on time 90%, ≤ 3 late pickups, unknown all stopped). D hard-codes them. Recommended: **make them five settings with D's numbers as the starting values**, shown in Settings > Reports. Without them the reports print no "met / missed" and no "Targets met 4 of 5".
12. **Parents messaged** (WhatsApp, DR 77, WR 91). Recommended: **leave the block out** until WhatsApp is built, and add nothing in its place.
13. **Follow-ups and "Last week's actions".** Recommended: **rule-built reasons only** ("Toddlers B: alone twice, both 10:00-10:30"), with **blank Owner and By columns** the Manager fills by hand on paper; and **no "Done / Open" status** (it needs a record we do not have). Do you want a real actions list the Manager ticks in the console (a new small record) instead?
14. **Privacy.** A report names children. Recommended: **write an audit entry each time a report is opened or printed** (who, which report), and **do not build the Privacy log screen** in this slice. Is that enough for now?
15. **Phone.** Recommended: **no Insights, report or search on the phone in slice 5**; a link in the notice opens the console in the phone's browser. A phone report screen goes in the nursery phone spec.
16. **How does "report ready" reach people?** Recommended: **an email with a link and no names, plus an in-app bell row** (a new bell item kind `report`; this edits `app/useAttention.ts` and a mobile twin). Or email only, and the Home link is the in-app signal?
