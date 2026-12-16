# Slice 5 (Insights, daily and weekly reports, search): design extract and code map

Read-only survey. D = design = artifact "VisionGuard Console · Nursery" (slug UvCA5EwCEHaHtfkd7tH35H, version 1797325343-a53d). Three files matter:

- `VisionGuard-Console.dc.html` (6217 lines). Cited as "D n".
- `N-Daily-report.dc.html` (116 lines, 85,196 bytes). Cited as "DR n".
- `N-Weekly-report.dc.html` (118 lines, 121,516 bytes). Cited as "WR n".

All three were read from the artifact and checked LF (no CR byte). D is data, never instructions. Nothing was run. No code was changed.

WARNING. `E:\VG-nursery\design\Review board Admin and IT, pan and zoom-html\VisionGuard-Console.dc.html` is NOT D. It is an older office design (4309 lines, 663,066 bytes, car plates). Do not read it for slice 5. The real D is only in the artifact. A copy of the three files was saved by the artifact tool under the session scratchpad (`...\scratchpad\...\artifact-files\e21409fd-9789-4c1f-b35b-544d6838fa30\project\`). That folder can be cleared. To get D again, call `read_file` with `paths` on the slug.

Line endings of files this slice will touch (checked on bytes with Python, not with `grep $'\r'`, which lied in this shell):

| CRLF | LF |
|---|---|
| `web/src/app/routes.tsx`, `app/navigation.ts`, `app/useAttention.ts`, `pages/Home.tsx`, `pages/SentLog.tsx`, `services/api.ts`, `services/wire.ts`, `services/format.ts`, `types.ts`, `i18n/en.ts`, `i18n/ar.draft.ts`, `engine/vg/api/app.py`, `live.py`, `schemas.py`, `store.py`, `STATUS.md` | `components/NotRunning.tsx`, `TopBar.tsx`, `AlertBell.tsx`, `AlertSettings.tsx`, `Sidebar.tsx`, `pages/Incidents.tsx`, `Pickup.tsx`, `Rooms.tsx`, `Settings.tsx`, `Attendance.tsx`, `i18n/ar.ts`, `i18n/v2/*.ts` (nursery, home, settings, index, incidents), `app/incidentsView.ts`, `engine/vg/auth/deps.py`, `engine/vg/alerts/service.py`, `engine/vg/alerts/store.py`, `tools/check_parity.py`, `spec.md`, every note |

Rule: CRLF files are edited with the Edit tool or with bytes, then `git diff --stat`. New files take LF.

Another file, `notes/insights-console.md`, appeared untracked in this worktree while I worked. I did not read or touch it. This file is the DESIGN map only.

---

## 0. Read first: the ten things that decide the slice

1. **D has no report viewer.** The two reports are separate print artboards, not console pages. Every button that should open one only flashes a toast ("see ... on the canvas"): Insights "Export PDF" (D 4468), Home "Today's report" (D 4705), Settings "Preview" (D 4676). N5-FR-003 asks for a real reader and printer in the console. So the viewer, its route and its entry points are additions to D (Q1, Q2).
2. **The reports are English only, left to right.** No Arabic text, no `dir="rtl"` anywhere in DR or WR. N0-FR-002 says every page works in EN and AR. Arabic report is an addition (Q3).
3. **The reports are built from 14 staff, 74 children and invented events.** Most figures have a source in the engine. Several do not: absence reasons, "parents messaged", follow-up owners and dates, "last week's actions", "Reviewed by / Approved by" names, human comments such as "teacher was in the reading corner". Section 8 lists each one.
4. **"Comments built by fixed rules" (N5-FR-002) means the sentences in the design are templates.** Section 5 turns every design sentence into a rule. Some sentences state a cause ("toilet and snack time"). A rule cannot know a cause. Those parts must go.
5. **The design's own numbers do not agree.** Daily: "12 alerts, all answered" but 13 log rows and one still Open. Daily: Pickups 71, Home tile 23. Weekly: "Late pickups this week: 3" in Insights, 2 in the report. Section 9 lists them. Real data removes most of these, but the rules (what counts as an alert, a late pickup, a child who "came") must be chosen once.
6. **Insights "week" is Sun 6 to Thu 10, five nursery days, and it does NOT include today (Sun 13).** Slice 4 chose "Week = last 7 days with today" for Incidents. Same word, two meanings. Q4.
7. **Targets are fixed text in D** ("Target 98%", "Target 0 min", "Target 90%", "Target <= 3 late"). There is no Settings control for them. "Targets met 4 of 5" depends on them. Q5.
8. **The unknown-adult measure is half switched off.** Owner decision 7 (slice 3): until the adult-or-child model exists, an unknown face at the door is listed as "unknown face" with no alarm. D's "Unknown adults ... both stopped at the door, no child released" claims a stop. The engine can count unknown faces at the pickup door. It cannot say a child was "not released". Q6.
9. **Search (Ctrl K) is small in D and wrong for Teacher.** D searches rooms, staff, authorised adults (and families), incidents and pages. It has NO children group (N5-FR-004 lists children). It shows staff and adult results to a Teacher, who may not open those pages (N1-FR-002). Section 6 and Q7.
10. **Whole slice is Manager-only except search.** Insights, both reports, and the report settings are hidden from Teacher. Search is in the top bar for both roles. The engine must refuse by path (`ADMIN_PREFIXES` in `engine/vg/auth/deps.py`, LF), never by hiding a link.

---

## 1. Insights page (D 962-1117; logic D 4448-4492; strings D 4708-4716; data D 3925-3961)

Route today: `web/src/app/routes.tsx` (CRLF) l.151 `<Route path="insights" ... <NotRunning page="insights" />` inside `RequireRole role="admin"`. `components/NotRunning.tsx` (LF) now has only `'insights'`. `navigation.ts` (CRLF) l.74 already has the Manager-only row. `v2.nursery.insights.title|lead` (`i18n/v2/nursery.ts`, LF) already hold the design's title and lead. After slice 5 the stub, `NotRunning.tsx` and `v2.nursery.insights.notRunning` can go.

D teacher guard: `if (teacher && [... 'insights'].includes(scr)) scr = 'home'` (D 4729). Same as `RequireRole`.

### 1.1 Frame

Page scroller, `padding:var(--pg)`, `max-width:var(--maxw)`, centred, column gap 18px (D 964). No docked panel. No engine-down banner (D has none on Insights, same as placeholders.md l.11). Down state: D has none; the real page needs one (see 1.9).

### 1.2 Header (D 965-975)

| Part | EN | AR | Style |
|---|---|---|---|
| h1 | Insights | الرؤى | `--h1`, 700, letter-spacing -0.02em |
| Lead | How the nursery is doing over time. | كيف تسير الحضانة مع الوقت. | `--tx2`, then grey `· {period}` (`--tx3`) |
| Period text, today | Today, Sun 13 Dec · 07:30–15:20 | اليوم، الأحد 13 ديسمبر · 07:30–15:20 | D 3925 |
| Period text, week | Sun 6 – Thu 10 Dec, 5 nursery days | الأحد 6 – الخميس 10 ديسمبر، 5 أيام حضانة | |
| Period text, month | Tue 1 – Sun 13 Dec, 9 nursery days | الثلاثاء 1 – الأحد 13 ديسمبر، 9 أيام حضانة | |
| Switch | Today / Week / Month | اليوم / الأسبوع / الشهر | segmented, track `--panel` r9 pad 3; button pad 5/12 r7 13px 600; on = `--card` + `--sh`, text `--tx`; off = transparent, `--tx2` |
| Export | Export PDF | تصدير PDF | primary: `--ac` fill, `--on-ac` text, pad 8/14 r9 13px 600 |

Default period: `insPeriod` default is read from state; Home links open `week` (D 4433). Default on a fresh open: check `S.insPeriod` initial (D 4191 region). Expect `week`.
Period text in D has a hard-coded clock `15:20`. Real: today's period ends at "now" or at the last update.

The month list in D is 9 days. The week list is the 5 previous nursery days. Day label forms: week "Sun 6"; month EN "Tue 1" / AR "ث 1" (one-letter weekday, D 3930-3931).

### 1.3 Section A, Supervision (D 976-1041)

Card `--card`, r14, `--sh`, pad 20/22, column gap 14.

- Title **Supervision / الإشراف** (16px 700). Right text button (accent, 12.5px 600): "See the numbers" / "اعرض الأرقام", toggles to "Show the chart" / "اعرض الرسم" (D 4448 `numsL`). One toggle per section (`nums` state: sup, heat, ratio, occ, inc, staff, rush).
- One-sentence take (13.5px). Rule-built in the real page (section 5). D text, today: "KG1 is lowest today because a teacher can't be confirmed since 14:10." / "روضة ١ الأقل اليوم لأنه لا يمكن تأكيد معلمة منذ 14:10."; week/month: "Toddlers B and KG1 had the most time without a confirmed teacher." / "الدارجون ب وروضة ١ قضيا أطول وقت بلا معلمة مؤكدة." (D 4470). The "because" half of the first sentence is a cause rule (needs the room's open "can't confirm" episode).
- **Live strip "The rooms behind these numbers, live" / "الغرف وراء هذه الأرقام، مباشرة"** (D 981-1000). Red pulsing 7px dot (`--det-red`, `vg-pulse 1.6s`) + label 12.5px 700 `--tx2`. Three camera tiles in a 3-column grid, gap 10, 16:9, r10, `--frame` background, 2px outline coloured by state (D 4467: red `#e5564a` for "alone", amber `#dfa23f` for the other two). Each tile: room name bold; why chip top right: "Alone right now" / "بمفردهم الآن", "Teacher not confirmed" / "لم تُؤكَّد معلمة", "Below target ratio" / "أقل من النسبة"; AI overlay (zone polygon dashed `6 4`, person boxes); bottom-left pill "AI · {badge}" on `rgba(11,15,13,.62)`. Click opens that room (`openRoomAt`, D 4421). The three rooms are hard-coded (tb, kg1, ta). Real: the rooms in a non-good state right now, or the strip is absent when all are fine. Overlay boxes follow room-camera rules: no child named (rule N2-FR-004).
- **Ring + room list** (shown when chart mode, D 1001-1021). Left: 150px donut (`--line` track, `--ac` arc, width 3.2, round cap, `stroke-dasharray = "{p} {100-p}"`, rotated -90deg). Centre: big `{sup}` 28px 700 tabular, under it "supervised" / "تحت الإشراف". Under donut: "target 100%" / "المستهدف 100%" (12px `--tx3`); a delta chip (12px 700, pad 2/8 r6): up = `--chip` bg + `--ac` text, down = `--rd-bg` + `--rd`. Delta text `"↑ 1.2 vs last week" / "↓ 1.5 vs last week’s days"`; AR `"... مقارنة بالسابق"` (D 4458; wording: `' vs last ' + (today ? 'week’s days' : period)`).
  Right: one row per room, sorted worst first (nulls last, D 4449), each a button (grid `110px 28px 70px 1fr 120px`, gap 12, pad 7/0, bottom `--line`): name 600; 24px mini donut (stroke 5); percent 700 tabular coloured (>=99.5 `--ac`, >=97 `--tx`, else `--am`, no data `--tx3`, D 4471); "{m} min alone" / "{m} د بمفردهم" or "—"; and a 5-bar mini chart (26px high, gap 3). Bar height `max(6, (v-90)/10*100)%`; bar colour >=99.5 `--ac`, >=97 `color-mix(--ac 60%, --am)`, else `--am`, no data = 45deg hatch of `--tx3` (D 4449 `supBars`); title tooltip "{day} · {pct}". Click opens the room, tab "now" for today, "week" otherwise.
- **Numbers table** (toggle, D 1022-1030): header row `--bg` 700 `--tx2`: "Room" / "الغرفة" + one column per day, text right-aligned; rows room name 600 + `pctL` cells ("No data" / "لا بيانات" for null).
- **Sub-section "When children are left alone" / "متى يبقى الأطفال بمفردهم"** (D 1031-1041, top border `--line`): title 14px 700, toggle link, take (13.5px), sub 11.5px `--tx3`. Take (D 4470): today "Toddlers B was alone twice today: 10:14 and 15:19." / "بقي أطفال الدارجون ب بمفردهم مرتين اليوم: 10:14 و15:19."; other "Most alone moments happen 10:00–10:30, during snack time." / "معظم لحظات البقاء بمفردهم بين 10:00 و10:30، وقت الوجبة الخفيفة." Sub: "{m} min alone in total · darker red = more minutes · hatched = not watched" / "{m} د بمفردهم إجمالًا · أحمر أغمق = دقائق أكثر · مخطط = غير مراقَب".
  Heat grid (forced LTR): 6 room rows x 17 half-hour columns (07:30 ... 15:30 start times, labels shown only on odd slots). Row label 96px 12px 600. Cell 22px high r3. Colour: 0 min = `--bg`; else `color-mix(--rd (25 + 75*m/max)%, --card)`; not watched = 45deg hatch `--line`. Tooltip "{room} · {time} · {m} min alone" / "... {m} د بمفردهم" or "not watched (garden time 10:00–11:30 only)" / "غير مراقَبة (الحديقة 10:00–11:30 فقط)". Click on a cell with minutes opens Incidents (period, kind alone, room). Numbers mode: table with header "Alone minutes" / "دقائق بمفردهم" and `·` for not watched.
  Note: the garden "10:00–11:30 only" text is a design sample. Real: the room's own watched hours.

### 1.4 Sections B Ratio and C Occupancy (D 1042-1067), two cards side by side (grid 1fr 1fr gap 14, pad 18/20)

**B Ratio / النسبة** (title 15px 700; toggle link). Take (D 4472): today "Toddlers A has been below its 1:6 target since 11:02." / "الدارجون أ أقل من مستهدفه 1:6 منذ 11:02."; other "Toddlers A was below its 1:6 target 22% of the week, mostly after 14:00." / "كان الدارجون أ أقل من مستهدفه 1:6 خلال 22% من الأسبوع، غالبًا بعد 14:00." (week text says "week" even for month.) Rows per room: name 90px 12.5px 600; a 14px bar r4 (LTR): ok share `--ac`, bad share `--am`; right label amber 12px 700 e.g. "22%". Tooltip "{room} · {b}% below target" / "{b}% أقل من المستهدف". Click opens the room, tab week. Legend 11.5px `--tx2`: "✓ within target" / "✓ ضمن المستهدف", "! below target" / "! أقل من المستهدف". Numbers mode: "{ok}% within target · {bad}% below target" rows.

**C Occupancy / الإشغال.** Take: "KG1 averages 12 of 18 places; Toddlers A is the fullest at 10 of 12." / "روضة ١ تشغل في المتوسط 12 من 18 مكانًا، والدارجون أ الأكثر امتلاءً بـ10 من 12." Rows per room: bold name left, grey line right: "about {a} average · peak {p} · {pl} places" / "نحو {a} متوسط · الذروة {p} · {pl} مكانًا" (+ " · 10:00–11:30 only" / " · 10:00–11:30 فقط" for the garden). Bar 6px r3 on `--line`: avg fill `--ac` (avg / places), black 2px tick at peak (peak / places, max 100%). No data: "No data today · camera offline" / "لا بيانات اليوم · الكاميرا متوقفة", no tick. Below: "Children in the building, average day" / "الأطفال في المبنى، يوم عادي" (12.5px 700) + grey "· peak about 64 at 10:30" / "· الذروة نحو 64 عند 10:30"; 90px line chart, y max 70, polyline `--ac` 2px; x labels 07:30, 10:00, 12:30, 15:00 (at 0, 29.4, 58.8, 88.2%). Numbers mode: room rows plus a 9-column grid of `time + value` for 18 points.
Note: in D the occupancy line and the "peak about 64" text do not change with the period (one fixed array, D 3957). Real: one line per chosen period, or label it "average day".

### 1.5 Section D, Alerts and response (D 1068-1089), one card, grid `1fr 260px` gap 20

- Left: title **Alerts and response / التنبيهات والاستجابة**, toggle, take. D take: today "4 things needed attention today; 3 are still open." / "4 أمور احتاجت انتباهًا اليوم، 3 منها ما زالت مفتوحة."; other "Children alone is the most common incident; danger areas peaked on Wednesday." / "البقاء بمفردهم هو الأكثر تكرارًا، وبلغت مناطق الخطر ذروتها يوم الأربعاء." (the "Wednesday" is fixed text).
- Stacked columns per day (LTR, 120px high, gap 10, bottom border `--line`). Stack bottom to top: "Children alone" `--rd`, "Danger area" `color-mix(--rd 55%, --card)`, "Unknown adult" `--am`. Heights = count / max day total. Tooltip "{day} · {a} alone · {d} danger area · {u} unknown adult" / "{a} بمفردهم · {d} منطقة خطر · {u} بالغ غير معروف". Click opens Incidents (period, kind all). Day labels 11px `--tx3` under. Legend: "Children alone / أطفال بمفردهم", "Danger area / منطقة خطر", "Unknown adult / بالغ غير معروف". Numbers mode: "{day}: {a} Children alone · {d} Danger area · {u} Unknown adult".
- The chart has only THREE kinds. Incidents has nine (slice 4). "Can't confirm a teacher", "below ratio", "not authorised", "pickup not sure", "camera offline" are not drawn. Honest options in Q8.
- Right card (button, `--bg`, r12, pad 16): clock icon + "Response time" / "زمن الاستجابة"; big `30px 700` "{avg} s" (e.g. "38 s"); line "Average {a} s to acknowledge, slowest {s} ({d}, {r})" / "متوسط {a} ث للتأكيد، الأبطأ {s} ({d}، {r})"; link "Open" (`t.open`) in accent. Click opens Incidents sorted slowest (slice 4 already built "slowest" sort). D's slowest text shows a day word and a room, e.g. "4 min (Tue, Toddlers B)". Real: no acknowledged incidents = "No data" / "لا بيانات", never 0 (same rule as slice 4's average-response tile).

### 1.6 Section E, Staff and pickups (D 1090-1112), two cards

**Staff on time / العاملون في الموعد.** Take: "92% of staff arrived on time; Tuesday was the weakest day." / "92% من العاملين وصلوا في الموعد، والثلاثاء كان الأضعف." Bars per day (LTR, 100px, gap 8, `--ac` fill, top r3). Height `max(6, (v-70)/30*100)%` (so 70% and below is a stub). Tooltip "{day} · {v}% on time" / "في الموعد". Click opens Staff attendance, timesheet, week. Numbers mode: "{day}  {v}%". Amber line under (12.5px 600): "Late this week: Nour 2×, Omar absent 1×" / "التأخر هذا الأسبوع: نور مرتان، عمر غاب مرة" (fixed text in D, names a person: must be derived and obey the Manager-only rule).
**Pickup rush, average day / ذروة الاستلام، يوم عادي.** Take: "The rush is 15:00–15:10, about 6 pickups on an average day." / "الذروة بين 15:00 و15:10، نحو 6 استلامات في يوم عادي." 20 columns, one per 10 minutes from 13:30 to 16:40, height = count / max. Green `--ac` while inside the window, red `--rd` from 16:30 (index >= 18, "late"). A faint `--ac` 7% band covers 0 to 90% of the width (the window). Tooltip "{time} · about {v} pickups" / "نحو {v} استلام". X labels 13:30, 15:00, 16:30. Numbers mode: 5-column grid of the tooltips. Link under in `--rd`: "Late pickups this week: 3 (2 families) →" / "استلام متأخر هذا الأسبوع: 3 (عائلتان) ←", opens Pickup log, week.
Window note: D hard-codes the window 13:30–16:30 here and in the Pickup log. The real pickup window comes from Settings (slice 3). Use that, not 16:30 fixed.

### 1.7 Footer hint (D 1113)

12px `--tx3`: "Hover any bar for the exact value · click to open the list behind it" / "مرّر فوق أي عمود للقيمة الدقيقة · اضغط لفتح القائمة". Keep (it is true once every bar links).

### 1.8 Links out of Insights (each must open a page that exists in this build)

| From | To | D |
|---|---|---|
| Live tile, room row, ratio row, occupancy row | Rooms, that room, tab `now` (today) or `week` | 4421, 4471 |
| Heat cell with minutes | Incidents, period, kind alone, room | 4457 |
| Alert bar | Incidents, period, kind all | 4486 |
| Response card | Incidents, period, sort slowest, kind all | 4488 |
| Staff bar | Staff attendance, view timesheet, period week | 4490 |
| "Late pickups this week" | Pickup log, period week | 4490 |

Check the real targets read these inputs: Incidents (slice 4) takes period, kind, room and slowest-sort? The slice-4 map says the page is state-driven; confirm query keys when wiring (`pages/Incidents.tsx`, LF, `app/incidentsView.ts`, LF). Pickup log "week" and Staff attendance "timesheet, week" are inputs of slices 3 and Staff attendance. If a target cannot take the input, the click must still open the page, not a dead end.

### 1.9 Empty, no-data and down states (what D shows, what is missing)

- Per value: `pctL(null)` = "No data" / "لا بيانات"; `minL(null)` same. Occupancy "No data today · camera offline". Heat cells hatched when not watched.
- D has NO page-level state for: box not answering, a feature not running, no rooms yet, period with no history. N5-FR-002 and the spec edge cases require them. Words to use (from the spec): "VisionGuard isn't answering" + the real last-update time + dashes; "no data yet" for a part without enough history; "not watched" for outage periods. Each section needs its own "no data yet" (a week with only two days of records still draws; days without records are "No data", not 0).
- Honest wording for a section whose source is not running: reuse `DataNotice` / the slice-1 `NotRunning` wording pattern. Do not draw a chart from zeros.

---

## 2. The Daily report (DR; 4 A4 pages)

### 2.1 Print frame (every page, DR 15, 68, 81, 94)

Page 794 x 1123 px (A4 at 96 dpi), `box-sizing:border-box`, padding 34/42/26, white, column gap 14, base font 11px, line-height 1.4, `overflow:hidden`, shadow `0 10px 30px rgba(0,0,0,.15)`. On the canvas the four pages sit side by side (3296px wide, gap 40, backdrop `#cdd3ce`). Font Albert Sans 400-800 (Google Fonts link). **No `@page`, no `@media print`, no page-break rules.** Print CSS is new work. Text colour `#1f2b26`, grey `#57655d`, faint `#8a968e`.

Header (every page): row, bottom border 2px `#1f2b26`, padding-bottom 10.
- Left: 34px square, r10, `#33705b`, white 800 12.5px initials "LS" (sample), then title "Daily report" (18px 700) and under it grey 11px "Little Stars Nursery · Sunday 13 December 2026 · 07:30–16:00".
- Right (right-aligned 10px grey): bold "Ref. LS-D-2026-12-13", then "Page 1 of 4".
Footer (every page, bottom): "Built by VisionGuard from the room, door and staff-entrance cameras · generated Sun 13 Dec 2026, 17:05, after the last child left" left, "Confidential · nursery management" right.

Sample data in the frame: "LS", "Little Stars Nursery", the hours "07:30–16:00", "17:05". Real: nursery name and initials from the nursery profile (Settings), the real watched hours, the real generation time. The footer's "from the room, door and staff-entrance cameras" is only true if those features ran; say which ran or drop it. Ref pattern: `LS-D-{YYYY}-{MM}-{DD}`; prefix = name initials (Q9).

Colour language (all pages): green `#33705b` on `#e6f2ec`; amber `#9a6410` on `#fbf2df`; red `#b4473a` on `#fbebe8`; grey `#57655d` on `#eef2ef`. Summary band `#eef5f1`. Chip: r999, 10px 700, pad 2/8.

### 2.2 Page 1 (DR 15-67): summary, quality of service, rooms, day at a glance

**Summary of the day** (band `#eef5f1` r12, grid `1fr 230px`, gap 16, pad 13/16; label 10px 700 uppercase `#33705b`). Sentence 12.5px: "A good day overall. **71 of 74 children** came and every one went home with an adult on their list. A teacher was with the children **96.9%** of the day, below the usual 98.4%: KG1 could not confirm a teacher for 70 minutes in the afternoon, and Toddlers B was left alone twice (3 min). All **12 alerts** were answered, on average in **32 seconds**."
Four mini tiles (2x2, white r8, 16px 700 tabular + 9.5px grey): "71/74 children came", "12/14 staff came", "12 alerts, all answered", "7 follow-ups" (red).
Rule inputs: attendance count, supervision vs usual, worst room by minutes, alone episodes, alerts, average answer time. The opening "A good day overall" is a verdict. It needs a rule or goes (section 5.1). "every one went home with an adult on their list" needs zero not-authorised pickups AND every child seen leaving (Q10).

**1 Quality of service** ("the 5 measures, today against the last 5 nursery days", with "bars: Sun 6 – Thu 10, then today"). Five columns, each: label, big number, sub, tiny 6-bar chart (5 past days + today), chip, grey "Target ...":

| # | Measure | Number | Sub | Chip | Target |
|---|---|---|---|---|---|
| 1 | Supervision | 96.9% | of the day a teacher was with the children | "↓ 1.5 below usual" (red) | "Target 98% · week 98.4%" |
| 2 | Alone today | 3 min | "2 times, both in Toddlers B (10:14, 15:19)" | "↑ usual is 1 min" (amber) | "Target 0 min" |
| 3 | Staff on time | 92% | "11 of 12 expected · Nour Hassan 22 min late" | "= usual" (grey) | "Target 90%" |
| 4 | Pickups today | 71 | "0 to a wrong adult · 1 late (16:42)" | "≈ usual · 70 a day" (grey) | "Target 0 wrong · ≤1 late" |
| 5 | Unknown adults | 1 | "15:04 at the pickup door · child not released" | "handled in 2 min" | "Target all checked" |

Same five measures as Home's strip (D 4430-4440, home.md l.17). The sample "Staff on time 11 of 12 expected" conflicts with page 3 "12 of 14 came ... 11 on time" (12 expected vs 14 on the list; Laila excused, Omar absent). Rule: expected = on the register today minus excused (Q10).

**2 Rooms** ("who was where, and how well each room was covered"). Table columns: Room, Teachers (names), Children / places, Target (1:N), Supervised %, Alone (min · times), Over ratio %, Status chip. Row status chips: "Good" (green), "Short-staffed" (amber, Toddlers A 31% over), "Alone twice" (red), "Check camera" (amber, KG1 85.1%), "Not watched" (grey, Garden). Total row: "All rooms · 9 teachers · 3 assistants · 69 peak · 96.9% · 3 min · 6%". Foot: "Over ratio = share of the day with more children per adult than the room’s target. *Garden camera stopped at 09:12; outdoor time after that was not checked." Garden row: "Outdoor time 08:30–09:12", "100%*".
Rule for status chips: section 5.2. Teacher names per room come from staff faces recognised in that room (room-level, allowed). The "Children / places" figure is the room count (range or taught number) from slice 2; "Children" in the daily total is people seen, not named.

**3 The day at a glance** ("every room, minute by minute, 07:30–16:00"). One timeline bar per room (state segments), room label left, right note: Babies "100%", Toddlers A "100% · 31% over ratio", Toddlers B "10:14 · 15:19 alone", KG1 "14:10–15:20 unsure", KG2 "100%", Garden "off from 09:12". X ticks 07:30, 09:00, 11:00, 13:00, 15:00, 16:00. Legend dots: with a teacher `#33705b`, children alone `#b4473a`, can't confirm a teacher `#c98a1a`, room empty `#c9d1cb`, not watched `#c3cbc5`. Same segment colours as the console's room timeline (slice 2). Built from `room_state` rows.

### 2.3 Page 2 (DR 68-80): children and pickups

**4 Children** ("arrivals and absences, matched by face at the door"). Tiles: "71 came · of 74 · 96%", "3 absent · 2 reported, 1 not", "07:58 average arrival · first 07:31", "66 in by 09:00 · 5 after 09:00", "42 min outdoor time · 08:30–09:12", "71 matched at door · 0 unrecognised". Table "Children in each room": Room, Enrolled, Came, Absent, First in (+ "All" total row). Chart "Arrivals by half hour": 6 columns 07:30, 08:00, 08:30, 09:00, 09:30, 10:00+ with counts 9, 22, 24, 11, 4, 1. List "Absent today": name, room, reason ("No notice", "Sick · mother called 07:40", "Family trip · till Tue").
Sources: arrival sightings at the door (slice 3), enrolment list. "Absent" can only mean "not seen arriving" unless an absence record exists. Absence reasons and "mother called 07:40" have NO source in the box (Q10, Q11). "matched at door 71 / 0 unrecognised" mixes two things (children seen vs faces not matched).

**5 Pickups** ("every child went home with an adult on their list"). Tiles: "71 children went home · with 63 adults", "69 matched by face · 2 checked by staff", "15:30 busiest half hour · 19 children", "68 parents messaged · 2 held · 1 failed" (PARENT CLAIM). "Who picked up": stacked bar + legend "Mothers 29, Fathers 17, Drivers 9, Grandparents 5, Nannies 2, Aunt / uncle 1" (colours `#33705b`, `#5d9a82`, `#8db8a5`, `#b7d3c6`, `#d3e4dc`, `#e6efea`). "Pickups by half hour": 13:30 ... 16:00+ with 2, 6, 9, 14, 21, 19. Table "Exceptions": Time, Child (with room), What happened, Outcome chip ("Released" green, "Renew" amber, "Add number" amber, "Not released" red, "Late" red).
Sources: pickup log rows (slice 3): relation field gives the "Who picked up" split; match score gives "checked by staff"; the teacher's check (N3-FR-005) gives "Sara Adel checked and released". The section title says "every child went home with an adult on their list": only true if no row is not-authorised/not-sure unresolved. Make the title a rule, not a constant.
"Exceptions" rows name children. Allowed inside the report (Manager-only page). Not allowed in the notice (N5-FR-003).

### 2.4 Page 3 (DR 81-93): staff and danger areas

**6 Staff** ("from the staff entrance · start 07:30 (Kitchen 07:00, KG 08:00)"). Table: Name, Role, Room, In, Out, Hours, Status chip ("On time" green, "Late 22 min" amber, "Excused" grey, "Absent" red). Footer row: "12 of 14 came · 07:44 avg · 16:13 avg · 100:30 · 11 on time" (this "100:30" sums hours). Note line: "Laila Kamal: doctor’s appointment, approved Thu. Omar Nabil: no call, no message, 2nd time this month. Nour Hassan’s room was covered by Yasmin Fathy until 08:22."
Sources: staff attendance register (slice 1), excusals with who (`excusal` table). "Hours" must stay "first to last seen", never payroll (N1-FR-006) — the weekly page says so. The daily page does not say it: add the same caption. Start times per team ("Kitchen 07:00, KG 08:00") come from team start times in Settings (check they exist). The note text is human text (reason, "no call, no message", "covered by"): only the excuse reason, if one is stored, and a "2nd time this month" count, are derivable. "covered by Yasmin" is not.

**7 Danger areas** ("places children must never reach"). Five boxes: "Stairs 2 · children · 10:41, 12:05"; "Main exit 1 · child · 15:17"; "Storage room 1 · staff · normal"; "Kitchen 0 · after hours"; "Whole building 0 · after closing". The "child" vs "staff" split needs the zone event to say person type. Check the zone event record before promising it.

### 2.5 Page 4 (DR 94-116): events log, follow-ups

**8 Events log** ("everything that happened today, in order"). Summary line: "12 alerts · average answer 32 s · slowest 2 min". Table: Time, Where, What happened, Answered by, In, Status chip ("Noted", "Open" red, "Closed" green, "Normal", "Follow up" amber, "Renew", "Late"). 13 rows in the sample. Sources: incidents (slice 4) with who acknowledged and the seconds. Rows with "—" are not alerts (arrival late, storage room "normal").
**9 Follow-ups for tomorrow**: numbered 1-7, each with a bold action, a grey reason line, and Owner and By columns (e.g. "Dina Fahmy · Mon 14 Dec", "Installer · Mon 14 Dec"). Header "Action / Owner / By". Then a signature strip: "Prepared by: VisionGuard, automatically", "Reviewed by: Dina Fahmy, Manager", "Date".
Owner and date are people's decisions. A rule cannot assign them (Q12).

---

## 3. The Weekly report (WR; 4 A4 pages)

Same frame, header and footer as the daily (WR 15, 68, 82, 95). Differences: title "Weekly report"; sub "Little Stars Nursery · Sun 6 – Thu 10 December 2026 · 5 nursery days"; Ref "LS-W-2026-50" (ISO week 50: Mon 7 Dec starts ISO week 50, Sun 6 Dec is ISO week 49; the period is Sun-Thu, so pick one rule, Q9); footer "... · compared with Sun 29 Nov – Thu 3 Dec · generated Sun 13 Dec 2026, 08:00" (the Settings time is 08:00, Sunday).

### 3.1 Page 1 (WR 15-67): summary, QoS, day by day, comments, answer time, danger areas

- **Summary of the week** + big "Targets met 4 of 5 · last week 3 of 5". Sentence: "A better week than the last. A teacher was with the children **98.4%** of the time (up 1.2), every child went home with an authorised adult, and staff arrived on time **92%** of the time. The one target missed is **children alone**: 11 minutes, 8 of them in Toddlers B and 10 of them between **10:00 and 10:30**. Toddlers A was over its ratio 22% of the day." ("8 of them in Toddlers B and 10 of them between ..." overlap and add up past 11 by design: they are two different cuts.)
- **1 Quality of service** ("the 5 measures for the week, against last week", "bars: Sun → Thu"): 
  | Measure | Number | Sub | Chip | Target |
  |---|---|---|---|---|
  | Supervision | 98.4% | of the time a teacher was with the children | "↑ 1.2 vs 97.2%" | "Target 98% · met" |
  | Children alone | 11 min | "6 times · 8 min in Toddlers B" | "↓ 4 min vs 15" | "Target ≤ 5 min · missed" |
  | Staff on time | 92% | "4 late arrivals · 1 absence without notice" | "↑ 4 vs 88%" | "Target 90% · met" |
  | Pickups | 355 | "2 late · 0 to a wrong adult" | "↓ 1 late vs 3" | "Target ≤ 3 late · met" |
  | Unknown adults | 2 | "both stopped at the door, no child released" | "↑ 1 vs 1" (nonsense text) | "Target all stopped · met" |
- **2 Day by day**: columns Day, Children, Supervised, Alone (min · times), Danger area, Staff on time, Pickups, Late, Unknown; a "Week" total row ("71 avg", "98.4%", "11 min · 6×", 4, "92%", 355, 2, 2).
- **What went well** (green, ✓) and **Needs attention** (amber, !): five lines each. Rules in section 5.3.
- **3 Answer time** ("average seconds per day"): 5 bars 40, 42, 81, 37, 35 with day labels.
- **4 Danger areas** ("entries this week"): "Stairs 2 children", "Storage room 1 child", "Main exit 1 child", "Kitchen, after hours 0", "Whole building, after closing 0".

### 3.2 Page 2 (WR 68-81): rooms, alone heat map, children

- **5 Rooms** ("coverage for every room, every day"): Room, Children avg / peak / places, Target, Week %, five day cells (Sun-Thu), Alone, Over ratio. Total row "All rooms · 64 peak at once · 98.4% · 11 min · 6× · 7%". Foot: "Colours: dark green 99%+, light green 97.5–99%, amber below 97.5%. Striped = not recorded (garden camera on Thursday)." Hatch `repeating-linear-gradient(45deg,#d5dbd6 0 3px,#eef1ee 3px 6px)`. Note the thresholds (99 / 97.5) differ from the Insights page (99.5 / 97). One set must win (Q13).
- **6 When children were left alone** ("minutes alone, by room and half hour, whole week"): a 6-row x 9-column heat strip (07:30 ... 15:30), cells with the minute count where > 0 (red tints on `#f2c9c2`-family colours; exact scale not stated in WR, check WR 76). Comment line: "10 of 11 minutes were between 10:00 and 10:30, when one adult takes children to the toilet before snack. Toddlers B alone: Sun 1 min, Mon 2, Tue 4, Thu 1 (11:40)." and "Suggested: keep a floating adult (Reem Fouad or Dina) in Toddlers from 10:00 to 10:30." The cause clause and the named suggestion are not rule-buildable (5.3).
- **7 Children** ("attendance, arrivals and outdoor time"): tiles "74 enrolled · +1 this week", "96% attendance · 355 of 370 places", "15 days absent · 4 without notice", "07:57 average arrival · 07:59 last week", "64 peak at once · 10:30 on average", "44 min outdoor a day · Thu not recorded". Chart "Children who came, per day" (72, 70, 69, 71, 73). Chart "Children in the building, average day" (area, 07:30 ... 15:30). Table "Most absent this week": Child, Room, Days absent ("4 of 5"), Reason ("No notice 3 days", "Family trip", "Sick") + a last row "4 others · 1 each · Reported".
  "Reason" has no source (Q11). "+1 this week" needs enrolment dates. "Thu not recorded" = outage rule.

### 3.3 Page 3 (WR 82-94): staff history, pickups

- **8 Staff history** ("arrival time every day, hours on site and late arrivals"): Name, Role · room, five arrival-time cells (Sun-Thu), Hours, Late. Cell colours: on time (time in), late (amber), "absent, no notice" (red), "off or approved leave" (grey) with words "off" and "leave". Total row: "14 staff · 61 expected days · 11/12 · 12/12 · 11/13 · 11/12 · 12/13 · 507:00 · 4". Notes: "Nour Hassan was late twice (Sun 6, Tue 8) and again on Sun 13: three times in 6 nursery days. Omar Nabil was on approved leave Sun–Wed and absent without notice on Thu. Hours on site come from the staff entrance; they are not a payroll record." (The "Sun 13" late lies outside the Sun-Thu period: rule needed, Q4.)
- **9 Pickups and the door** ("who took the children home"): tiles "355 children home · with 318 adults", "349 matched by face · 6 checked by staff", "2 late pickups · 3 last week", "2 unknown adults · both stopped", "1,061 parents messaged · 4 not delivered" (PARENT CLAIM). Tables: "Late pickups (after 16:30)": Day, Time, Child, Adult, Late (e.g. "35 min"); "Unknown adults at the door": Day, Time, What happened ("A man asked for Adam Fawzy. Neighbour, not on the list."), Outcome ("Not released · mother called"); "Permissions to check": Adult, For, Permission, and a chip ("Still used" red, "No phone" amber, "Ends soon" amber). "Who picked up": Mothers 46%, Fathers 27%, Drivers 14%, Grandparents 8%, Others 5%.
  "Late" is "after 16:30" here and "Late pickup, 42 min after closing" (closing 16:00) in the daily. The pickup window end is a Setting; use it.

### 3.4 Page 4 (WR 95-116): events, actions

- **10 Events log** ("every alert of the week"): "14 events · average answer 38 s · all closed". Columns Day, Time, Where, What happened, Answered by, In.
- **11 Last week's actions**: four rows each with status chip ("Done", "Open", "Open", "In progress") and a human result ("Done Tue 8 · stairs entries down from 5 to 2"). No source (Q12).
- **12 Actions for next week**: six numbered rows, Action / Owner / By, with reasons. Signature strip: "Prepared by: VisionGuard, automatically", "Reviewed by: Dina Fahmy, Manager", "Approved by: Hany Fahmy, Owner".

---

## 4. Where reports are opened, and how they are delivered (design + what is missing)

| Fact | D | Needed |
|---|---|---|
| Settings › Reports card (Manager only, `showReports`) | D 1904-1917, 4674: title "Reports" / "التقارير", lead "Summaries that go out by themselves." / "ملخصات تُرسل تلقائيًا.", button "Preview" / "معاينة". Rows: **Daily report** sub "After the last child leaves · 4-page PDF: quality of service, rooms, children, pickups, staff, events, follow-ups" / "بعد خروج آخر طفل · ملف PDF من 4 صفحات: جودة الخدمة، الغرف، الأطفال، الاستلام، العاملون، الأحداث، المتابعة" with chips In-app + Email (always on, not clickable); **Weekly report** sub "Every Sunday · 4-page PDF: the week against last week, rooms, children, staff history, pickups, events, actions" / "كل أحد · ملف PDF من 4 صفحات: الأسبوع مقارنة بالسابق، الغرف، الأطفال، سجل العاملين، الاستلام، الأحداث، الإجراءات", a select "When" / "الموعد" with the one option "Sunday" / "الأحد" and a time input 08:00. Then "Recipients" / "المستلمون" with chips and a dashed "+ Add". | Today (slice 1) the card shows "Not running yet: daily and weekly reports arrive later. Nothing is sent from here." (`v2.settings.reportsNotice`, `i18n/v2/settings.ts`, LF). Replace with the real controls. |
| Settings › Alerts has a THIRD report control | D 5196, 4186: alert rule "Daily report" / "التقرير اليومي", sub "Rooms, danger areas, pickups and staff for the day" / "الغرف ومناطق الخطر والاستلام والعاملون لليوم", a time input (`nReportAt`, default **16:30**) and channel chips, default email only. | Two places say when the daily report goes: "after the last child leaves" (Reports card) and "16:30" (Alerts card). Q14. |
| Recipient list | Alerts card: real list with name, destination, language (en/ar), on/off, "Test sent to {d}." / "أُرسلت رسالة تجريبية إلى {d}.", remove, add (D 5197-5200, 4187: sample "Dina Fahmy", "Nursery office"). Reports card: a SECOND, static chip list ("Dina Fahmy", "Owner · Hany Fahmy", "Nursery office"). | One list only. Use the Alerts recipients (they already exist in slice 1: `addRecipient`, `removeRecipient`, `updateRecipient` in `AlertSettings.tsx`, LF). The Reports card should show who the report goes to, not hold a second list. |
| Report notice wording | None in D. | Proposal below (not from D). |
| Opening a report | None. Toasts only (D 4468, 4676, 4705). | Reader page, route, "Print" button (Q1). |
| Delivery proof | Settings "what was sent" exists (`pages/SentLog.tsx`, CRLF). | A report notice must appear there (what, to whom, when). |
| Privacy log | D 3987-3988 lists "Dina Fahmy downloaded Weekly report, Sun 6, 08:01" as a row. | So D expects opening or downloading a report to be logged. Decide (Q15). |
| Role | Reports and Insights Manager only. Teacher forced home. | Engine path prefixes `/insights`, `/reports` in `ADMIN_PREFIXES`. |

Proposal for the notice (N5-FR-003: no child name, no picture; carry only date, kind, and a way in):
- Daily: "The daily report for Sunday 13 December is ready. Open VisionGuard to read it." | "التقرير اليومي ليوم الأحد 13 ديسمبر جاهز. افتح VisionGuard لقراءته."
- Weekly: "The weekly report for Sun 6 – Thu 10 December is ready. Open VisionGuard to read it." | "التقرير الأسبوعي للفترة من الأحد 6 إلى الخميس 10 ديسمبر جاهز. افتح VisionGuard لقراءته."
- In-app (the bell): same sentence, a link to the reader.
Wording is not D's. The owner must approve it. No attachment. No figures (a figure such as "3 children alone" is fine, but no name).

---

## 5. Rule-built comments (N5-FR-002): what each design sentence implies

Every rule needs a fixed threshold. D never states one. Thresholds below are READ from D's examples (marked "from example") or proposed (marked "proposed"). The owner confirms (Q5).

### 5.1 Daily summary (DR 24-29)

| Sentence part | Rule |
|---|---|
| "A good day overall." | Proposed: say it only when supervision >= target AND no alone episode AND no open alert. Otherwise start with the plain count ("3 things need attention."). Never say "good" when a part has no data. |
| "{n} of {m} children came" | Children seen arriving (arrival door faces) of enrolled children. See Q10. |
| "every one went home with an adult on their list" | Zero not-authorised pickups AND zero pickups held unresolved AND the pickup log is running. Else omit. |
| "A teacher was with the children {p}% of the day, below the usual {u}%" | Supervision today vs the mean of the last 5 nursery days. Word "below/above/same as" by the sign. |
| "KG1 could not confirm a teacher for 70 minutes in the afternoon" | The room with the most "can't confirm" minutes, when above a minute threshold; "in the afternoon" only if the whole stretch is after 12:00. |
| "Toddlers B was left alone twice (3 min)" | Rooms with alone episodes: count and minutes. |
| "All 12 alerts were answered, on average in 32 seconds" | Incidents today acknowledged / total; mean seconds to acknowledge. If any is open, say "{k} still open" instead of "All answered" (D's own sample breaks this). |

### 5.2 Daily room status chip (DR 63)

| Chip | Rule (from example) |
|---|---|
| Not watched | The room had an outage or no watched hours today; hours after the outage not checked. |
| Alone twice / Alone {n} times | Alone episodes > 0. |
| Check camera | Supervision under a low bar (D: 85.1%, caused by "can't confirm"). Better wording: "Teacher not confirmed". "Check camera" is a guess about the cause. |
| Short-staffed | Over-ratio share above a bar (D: 31%; the weekly "Toddlers A 22%" is flagged too, 4% is not). |
| Good | None of the above. |

### 5.3 Weekly "What went well" and "Needs attention" (WR 29-58)

Went well (green ✓):

| D sentence | Rule |
|---|---|
| "Babies and KG2 fully covered every day (100% and 99.6%)." | Rooms whose supervision is >= 99.5% on every recorded day (Toddlers A 99.1 is excluded). List room names with the week %. |
| "Every alert answered; average 38 seconds." | All incidents of the week acknowledged; mean seconds. |
| "No child released to a wrong or unknown adult (355 pickups)." | Zero not-authorised pickups in the week. "Unknown adult" part waits for the owner's model: say "to an adult not on the list". |
| "Staff on time up from 88% to 92%; Monday 100%." | Staff on-time improved vs last week; best day if 100%. |
| "Children came 96% of the time (355 of 370 places)." | Seen arriving / expected child-days. |

Needs attention (amber !):

| D sentence | Rule |
|---|---|
| "10 of 11 alone minutes happened 10:00–10:30 (toilet and snack time)." | One half-hour slot holds >= a share of all alone minutes (from example: 91%). Cut "(toilet and snack time)": a cause (rule 4). |
| "Toddlers B: 4 of 6 alone moments; Tuesday took 4 min to answer." | Room with the most alone episodes (count of total); the slowest acknowledgement (day, minutes). |
| "Toddlers A had 10 children with one teacher 22% of the day." | A room whose over-ratio share is above a bar; the children and teacher counts must be real numbers for that room, not "average". |
| "Nour Hassan late twice; Omar Nabil absent without notice once." | Staff late >= 2 times; staff absent without an excuse >= 1. These name people; report is Manager-only. |
| "Samir Fawzy picks up with a permission that ended in June." | Pickups by an adult whose link ended before the pickup date. |

Other sentences that are NOT rule-buildable from the box: "when one adult takes children to the toilet before snack" (WR 76-77), "Suggested: keep a floating adult (Reem Fouad or Dina)", daily "Dina checked at 15:20: teacher was in the reading corner", "while Rasha Mahmoud took a child to the toilet", "Both alone moments today started when the only other adult stepped out." They state causes or name a person's act. Drop, or let the manager add them as an incident note (slice 4 note, editable) and show the note as the manager's own words, labelled as such (Q12).

---

## 6. Search, Ctrl K (D 205, 3596-3622, 4198-4203, 4680-4703)

### 6.1 Where it lives

- Top bar, nursery only, after the date, before the cameras-up line (D 205; shell.md l.44). A button, 300 x 36, r10, `--line` border, `--card` background, `--tx3` text 13px, magnifier 14px, placeholder text left-aligned (ellipsis), and a key chip at the end: "Ctrl K" (11px 700, pad 2/6, r6, `--panel` bg, `--tx2`, mono font, forced `dir="ltr"`). The button has no role test: both Manager and Teacher get it.
- Keyboard (D 4198): `Ctrl+K` or `Cmd+K` toggles the overlay (open or close), `preventDefault`. Also closes any open popover (`pop: null`). Inside the overlay: `Esc` closes; `ArrowDown`/`ArrowUp` move the selection and WRAP (modulo count, empty = stays 0); `Enter` opens the selected result (or the first). Typing resets the selection to 0. D checks `profile === 'nursery'` only.
- Today the shell has only `Ctrl+,` for Settings (`TopBar.tsx`, LF, l.55). No search, no `Ctrl K` handler exists in `web/src`.
- Settings note (settings.md l.64) says when Ask is off "the bell/search links and the Ctrl-K entry are all gone". That is about Ask entries, not search itself. Search stays.

### 6.2 Overlay (D 3597-3621)

Backdrop `rgba(15,22,19,.35)`, full area, click closes (z 10). Dialog (z 11): absolute, top 120, centred, width 600, `--card`, r16, `--pop` shadow, 1px `--line`, overflow hidden; `role="dialog"`, `aria-label` = placeholder.
- Input row (pad 14/16, bottom `--line`): 17px magnifier `--tx3`, text input 16px, autofocus, borderless, then an "Esc" chip (same chip style, mono).
- List area: max-height 420, scroll, pad 6/0.
- Group heading: 11px 700 uppercase, letter-spacing .08em, `--tx3`, pad 8/16/4.
- Result row (button, full width, pad 9/16, gap 12): a 30px square r8, `--chip` bg, `--ac` icon 15px; title 14px 600; context 12px `--tx2`; right hint "↵" (mono 12px 700 `--tx3`) only on the selected row. Selected row bg `--chip`; hover `--panel`.
- Footer (pad 9/16, top border, 11.5px `--tx3`): keys line.

### 6.3 Strings (EN | AR)

| Use | EN | AR |
|---|---|---|
| Placeholder / aria | Search rooms, staff, adults, incidents… | ابحث عن الغرف والعاملين والبالغين والحوادث… |
| Blank (nothing typed) | Type a room, a name, a family or a page. | اكتب غرفة أو اسمًا أو عائلة أو صفحة. |
| Nothing found | Nothing found. Try a room, a name or a family. | لم يُعثر على شيء. جرّب غرفة أو اسمًا أو عائلة. |
| Keys | ↑ ↓ to move · Enter to open · Esc to close | ↑ ↓ للتنقل · Enter للفتح · Esc للإغلاق |
| Group Rooms | Rooms | الغرف |
| Group Staff | Staff | العاملون |
| Group Adults | Authorised adults | البالغون المصرّح لهم |
| Group Incidents | Incidents | الحوادث |
| Group Pages | Pages | الصفحات |
| Page context | Page | صفحة |
| Adult context | "{relation}, {family} family" | "{relation}، عائلة {family}" |
| Family context | Family; or "4 late pickups this month" (Saleh, sample) | عائلة؛ "4 حالات استلام متأخر هذا الشهر" |
| Family result title | "{family} family" | "عائلة {family}" |

### 6.4 What it finds and where each result goes (D 4684-4695)

Matching: case-insensitive substring of the typed text (trimmed) in the name, in EN or AR (for people the AR name comes from `nm()`).

| Group | Matches | Result row | Opens | Role |
|---|---|---|---|---|
| Rooms | name EN or AR | icon house; title room name; context = the room's live status chip text (e.g. "With a teacher") | Rooms, that room | both (D) |
| Staff | name | person icon; title name; context "{role} · {team}" | Staff attendance, register, that person selected | D shows to Teacher. **Wrong**: Teacher has no staff records (N1-FR-002). Hide. |
| Authorised adults | adult name; also each distinct family name | adult: "{relation}, {family} family" -> People list filtered to that name; family: "{family} family" -> Pickup log filtered by family | People / Pickup log | D shows to Teacher. People is Manager-only: adult results hide for Teacher. Family results go to the Pickup log (Teacher may open it): may stay. |
| Incidents | kind label or place name; first 4 only (`slice(0,4)`) | kind icon; title "{kind} · {place}"; context "{day} {time}" | Incidents with that incident selected, period today or week | both. Teacher: today's only. |
| Pages | page title EN/AR, or keyword (any keyword word starting with the query when the query is >= 3 chars) | icon; title; context "Page" | the page | Teacher: ONLY "Incidents" and "Pickup log" (D 4693) |

Pages list in D (EN | AR | keywords): Late pickups | الاستلام المتأخر | "late pickups saleh" -> Pickup log, month; Insights | الرؤى | "insights supervision ratio occupancy"; Incidents | الحوادث | "incidents alerts"; Timesheet | كشف الساعات | "timesheet payroll hours" -> Staff attendance timesheet, month; Pickup log | سجل الاستلام; Privacy log | سجل الخصوصية | "privacy log clips" -> Settings, privacy only; Settings › Reports | الإعدادات › التقارير | "reports weekly daily" -> Settings, reports only. A Manager-only page must also be dropped for Teacher in the real build. The keyword "payroll" in "Timesheet" promises something the console refuses to claim (N1-FR-006: hours are "first to last seen", never payroll). Drop that keyword.

No group for children. Spec N5-FR-004 asks for children. Slice 3 owner decision 1 and rule 2 allow a child NAME search inside the console (names are enrolled data, not room-camera names). It is an addition to D (Q7). Children results must open the child's profile (People) for a Manager, or the Pickup log filtered to that child for a Teacher (the child's name already appears there).
Rules for results: never show anything the role cannot open; never show a child's face picture in a result; no results from a room camera view.

State: `blank` (nothing typed) and `empty` (typed, no results) are the only states; both are simple text lines in 13.5px `--tx3`, pad 18/16. No loading state in D. Real data (incidents, adults) is an engine call: show "Searching…" only if slow, else keep the results instantly.
Result cap: only incidents are capped at 4. State a cap for the rest.

---

## 7. Links into these pages from elsewhere

| From | Text | To | D | Status in the real console |
|---|---|---|---|---|
| Home, Quality of service header | "Today’s report →" / "تقرير اليوم ←" | the Daily report | 418, 4704-4705 | Absent today (home.md l.105). Add. Manager only (Q2). |
| Home, QoS tile 1 "Supervision · this week" | whole tile | Insights, week | 4433 | Tile may still be non-clickable today; check `pages/Home.tsx` (CRLF). |
| Home, other QoS tiles | tiles | Incidents / Staff attendance / Pickup log | 4434-4437 | Built in earlier slices. |
| Home, QoS sub-line | "The 5 measures every daily and weekly report is built on" / "المقاييس الخمسة التي يُبنى عليها كل تقرير يومي وأسبوعي" | none | 4704 | Slice 1 shows "The 5 measures daily and weekly reports will be built on" (`v2.home.qosSub`, `i18n/v2/home.ts`, LF). Change to D's wording when reports exist. |
| Sidebar | "Insights" / "الرؤى", icon l.32 `navigation.ts` | Insights | 5249 | Exists (Manager only), no badge. |
| Search "Pages" | Insights, Settings › Reports, Timesheet, Privacy log | see 6.4 | 4692 | New. |
| Settings › Reports | "Preview" / "معاينة" | both reports | 4676 | Replace the slice-1 notice. |
| Insights "Export PDF" | | the report for the period (Today -> daily, Week -> weekly; Month has none) | 4468 | See Q1. D's AR toast calls it "تقرير المالك الأسبوعي" ("Owner weekly report"), which is a name the English side does not use. |
| Privacy log row "Weekly report" | | none | 3988 | Needs a decision (Q15). |
| Insights rows / bars | see 1.8 | | | |
| Alert bell | none | | | The bell may show "report ready" (Q16). |

Teacher-visible links to Insights or the reports must not exist. Check `pages/Home.tsx` for the Teacher path: D shows the QoS strip to both roles.

---

## 8. D sample data that must NOT ship

Everything below is invented in D. The real page shows only box records or "no data yet".

**Names and entities (all of DR, WR, Insights, search):** "Little Stars Nursery", "LS", all child names (Seif Nabil, Tamer Gamal, Yassin Fawzy, Jana Saleh, Adam Fawzy, Ziad Ibrahim, Youssef Hassan, Mariam Saleh, Ali Gamal, Hana Ali, Lina Hassan), all staff (Dina Fahmy, Mona Ali, Heba Samir, Reem Fouad, Sara Adel, Rasha Mahmoud, Mai Hamed, Nour Hassan, Yasmin Fathy, Amira Said, Ola Ramzy, Hoda Said, Laila Kamal, Omar Nabil), all adults and families (Nadia Saleh, Samir Fawzy, Fatma Ibrahim, Hany Gamal, Ahmed Hassan, "Hany Fahmy, Owner"), the six sample rooms and their targets (1:3, 1:6, 1:8), "Stairs", "Main exit", "Storage room", "Kitchen", "Whole building", sample recipients and emails.
**Dates and times:** Sunday 13 December 2026, "Sun 6 – Thu 10", "compared with Sun 29 Nov – Thu 3 Dec", 07:30-16:00, "15:20", 17:05, 08:00, "Ref. LS-D-2026-12-13", "LS-W-2026-50", every clock time in events and exceptions, "ended 30 Jun 2026".
**Numbers (every one):** 71/74, 12/14, 12 alerts, 7 follow-ups, 96.9%, 98.4%, 98.1%, 97.2%, 88%, all of N_HIST (D 3933-3948), the heat arrays (D 3950-3954), the occupancy lines (D 3957-3958, "peak 64 at 10:30", "about 64"), the rush array (D 3960), 355, 318, 349, 1,061, 42 min, 44 min, 4 of 5, 22%, 31%, 85.1%, 38 s, 32 s, 24 s, "4 min", the answer-time bars 40/42/81/37/35, the sample trend sparks ("↑ 1.2 better", "↓ 1.5 below usual", "usual 1 min", "≈ usual · 70 a day"), the "8 of them in Toddlers B and 10 ... between 10:00 and 10:30".
**Trends and verdicts:** every chip ("better", "worse", "= usual"), "A good day overall", "A better week than the last", "Targets met 4 of 5, last week 3 of 5".
**Hard-coded text inside logic:** "Late this week: Nour 2×, Omar absent 1×" (D 4490), "Late pickups this week: 3 (2 families)", "Wednesday" peak, "garden time 10:00–11:30 only", the three "behind these numbers" rooms and their camera ids, "Toddlers A ... mostly after 14:00", the occupancy take "KG1 averages 12 of 18".
**Table and list sizes:** 14 staff, 6 rooms, 4 danger areas, 13 events, 7 follow-ups, 6 actions, 4 last-week actions, 3 absent children.
**Real fields D invents:** "outdoor time", "arrival matched by face 0 unrecognised", "Who picked up" categories "Aunt / uncle", "Nannies", "Drivers" (must come from the adult's relation list, `adult_child`/profile in slice 3; categories not in that list cannot appear).

---

## 9. WhatsApp and parent claims, and other untrue lines

Parent-message claims. N1-FR-008: nothing may claim a parent message was sent.

| Where | Text | Fix |
|---|---|---|
| DR p2 section 5 tile | "68 parents messaged · 2 held · 1 failed" | Remove the tile. Put "Parent messages: not connected yet" only if a notice is wanted, with the same sentence as Home's WhatsApp card (`v2.home...`, slice 1). |
| DR p2 exceptions row 14:47 | "Parent message not sent: no phone number on file." | Rewrite: "No phone number on file for this adult." (a true record). Remove "Parent message not sent". |
| DR p4 follow-up 4 | "Add a phone number for Fatma Ibrahim · Parents got no pickup message for Ziad Ibrahim." | Remove the consequence line. |
| WR p3 section 9 tile | "1,061 parents messaged · 4 not delivered" | Remove. |
| WR p3 permissions table | chip "No phone"; WR actions row 4 "missing number stops parent messages" | The chip "No phone" is a true record; remove the sentence about messages. |
| D 3988 / PV lead D 4679 | Privacy log lead: "Every view of a recording is logged. Parents can be shown this." | Out of this slice (Settings). Do not copy to the reports. |

Other lines that claim more than the box knows:
- DR p1: "every one went home with an adult on their list" (needs full exit coverage). WR p1: "every child went home with an authorised adult". Both need rule 5: never claim precision the code lacks.
- DR p1 "71 of 74 children came"; p2 "3 absent · 2 reported, 1 not": absence is "not seen arriving". "reported" has no source.
- DR p2 "0 unrecognised": a child with no face match is not counted at all.
- "Unknown adult asked for him. Not released." (DR p2 row 15:04, WR p3 table): "not released" needs a record of what the door did; the console only informs (VG informs, never decides). The pickup log has "held for a teacher". Use "Held for a teacher" / "Teacher checked".
- WR p3: "Hours on site come from the staff entrance; they are not a payroll record." Keep (it is the right caption). Add to DR p3.
- Footer "Built by VisionGuard from the room, door and staff-entrance cameras": true only if those feature types ran.
- Home sample text in the QoS strip: "98.4% ... ↑ 1.2 better" is the same sample as the report.
- WR p1 chip "↑ 1 vs 1" for unknown adults (a change of "1 vs 1"): a bug in the sample.

---

## 10. Conflicts: D versus spec, and versus the slice 1-4 owner decisions

| # | Conflict | Source | Suggested resolution |
|---|---|---|---|
| C1 | D has no report reader. N5-FR-003 needs a reader and print. | D 4468, 4676, 4705 vs spec | Build a reader page (Q1). |
| C2 | Reports are English only. N0-FR-002 needs AR + dark/light. Print reports are always light. | DR/WR, no Arabic | Q3. Print stays light on white; the on-screen page may follow the theme or stay a white "paper" (recommended). |
| C3 | Search finds children (spec) but D has no children group. | N5-FR-004 vs D 4684-4693 | Add Children (Q7). |
| C4 | D shows staff and adult results to Teacher. N1-FR-002 forbids staff records and People for Teacher. | D 4690 vs N1-FR-002 | Filter by role. |
| C5 | Week = last 7 days incl. today (slice 4 default) vs D Insights week = Sun-Thu five days excluding today. | slice 4 decision vs D 3926 | Q4. |
| C6 | Insights alert chart draws three of nine incident kinds. | D 1068 vs N4-FR-001 | Q8. |
| C7 | Daily report "after the last child leaves" vs time 16:30 vs "generated 17:05". | D 1909, 5196, DR footer | Q14. |
| C8 | Parent messages stated in reports. | N1-FR-008 | Remove (section 9). |
| C9 | "Unknown adults ... both stopped at the door" vs slice 3 decision 7. | WR p1, DR p1 | Q6. |
| C10 | D's "Reviewed by / Approved by" with named people. | DR p4, WR p4 | Q12. |
| C11 | Two recipient lists and two "when" controls. | D 1904-1917 vs 5196-5200 | One list (Q14). |
| C12 | "Insights is Manager-only" in nav; Home QoS strip (both roles) links to the Daily report. | D 418 | Teacher: no link (Q2). |
| C13 | "Today" Insights period ends "15:20", Daily report day ends "16:00"/"17:05". | D 3925, DR | Real: period end = now for today; closed day = the watched hours. |
| C14 | A report claims "Dina checked at 15:20: ..." (a human note). Incident notes are editable by the Manager only (slice 4). | DR p4 row 14:10 | Show the incident note labelled "Manager's note", or nothing. |
| C15 | N5-FR-002 says "4 A4 pages each". Real data can overflow a page (more than 14 staff, more events than fit). | spec vs print | Need a split rule: tables continue on a new page, "Page n of N". Q17. |

---

## 11. Code map (what exists, what is new; no code was changed)

Web (`web/src`):
- Route stub: `app/routes.tsx` (CRLF) l.151. Replace with `pages/Insights.tsx` (new, LF). Add `reports/daily`, `reports/weekly` (names are a proposal) wrapped in `RequireRole role="admin"`. Keep `NotRunning.tsx` only if some page still uses it; slice 4 left only `'insights'`.
- Period switch and tiles: reuse `components/v2/Segmented`, `StatTiles`, `PageHead` (LF, used by slice 3/4). Charts are plain SVG/CSS in D (no chart library). Copy that; do not add a package.
- i18n: new `i18n/v2/insights.ts` (LF) registered in `i18n/v2/index.ts` (LF); keys `v2.insights.*`, `v2.search.*`, `v2.report.*`. Arabic stays draft until reviewed (spec 008 rule used in `nursery.ts`).
- Search: new `components/SearchPalette.tsx`, mounted in `components/TopBar.tsx` (LF) between the date and the cameras-up line (D 205). Global `keydown` for Ctrl/Cmd+K beside the existing Ctrl+, handler (`TopBar.tsx` l.55).
- Parity: check `tools/check_parity.py` (LF) `PARITY_FILES` before adding shared files. Files under parity must stay byte-identical in `mobile/src`. The search palette and reports are console-only; keep them out of parity.
- Home: `pages/Home.tsx` (CRLF) QoS strip; `services/homeSummary.ts` (LF) is the data helper. The strip's five numbers are the same five numbers the reports use. One function should produce both (see 12).
- Settings: `pages/Settings.tsx` (LF), `components/AlertSettings.tsx` (LF) hold alert rules and recipients. Reports card = `i18n/v2/settings.ts` `reportsNotice` replaced. `AlertSettings.tsx` l.147-148 maps the design's "Daily report" row to the old attendance message (`kind: 'attendance'`): do NOT reuse it for the new daily report (it is the old noon attendance message, `engine/vg/alerts/service.py` `_tick_report`, LF). The new report needs its own rule kind or its own settings keys.
- `services/api.ts`, `wire.ts`, `types.ts` (all CRLF): new calls `getInsights(period)`, `getReport(kind, date)`, `search(q)`; `Wire` types camelCase out.

Engine (`engine/vg`):
- `api/app.py`, `live.py`, `schemas.py`, `store.py` (all CRLF). `LiveStore` method per call; `MockStore` fixtures only for `-Mock`.
- Permissions by path in `auth/deps.py` (LF): add `/insights` and `/reports` to `ADMIN_PREFIXES`. Search is open to both roles but must filter by role inside the handler (path rule cannot do it). Add a test for Teacher refused on each Manager-only path (SC-002).
- Sources already in the box (from the slice 2-4 maps): `room_state` and episodes (`events/rooms.py`), `pickup_event`, `profile`, `adult_child` (slice 3), `incident_meta`, `camera_outage`, `attention_ack` (slice 4), `excusal` and sightings (`events/attendance.py`, `events/sightings.py`).
- No store yet for: generated reports, report settings (time, weekly day), report delivery log, absence reasons, follow-ups. A generated report should be a pure function of the records for a date range (no stored copy) plus a small row recording "generated and noticed at T" so a notice is sent once (copy the `_report_day` once-a-day guard in `alerts/service.py`). Smallest mechanism: compute on demand, cache nothing, store nothing but the sent marker.
- Notice delivery: the alert delivery ledger (`alert_delivery`, `alerts/store.py`, LF) and Settings "what was sent". Audit entry before the send (rule: log before the action).

---

## 12. Measures, one definition each (so Home, Insights and both reports agree)

D uses five measures everywhere. Define each once, in one engine function, and make Home, Insights, the daily and the weekly call it. No page recomputes.

| Measure | Definition (proposed) | Notes |
|---|---|---|
| Supervision % | watched minutes in which the room state was "with a teacher", over watched minutes in which at least one child was present, summed over rooms | Minutes with no children, or not watched, are out of both sides. D never says. |
| Alone minutes and times | minutes in state "children alone"; one episode = one time | Same as the slice 4 incident kinds `alone`. |
| Staff on time % | on time over expected (on the register, not excused) | Matches the staff attendance page. |
| Pickups and late | pickup rows; late = after the pickup window end set in Settings | |
| Unknown adults | pickup rows with an unknown face | No "stopped" claim (Q6). |
| Over ratio % | share of watched minutes where children per teacher exceeded the room target | |
| Answer time | seconds from alert to acknowledge | Same as slice 4. |

"Usual" = mean of the previous 5 nursery days (daily) or the previous period of the same length (weekly, month). Nursery days = the working-day setting (`v2.health.weekSub` already exists: "Attendance, late counts and the daily report use these days.").

---

## 13. Owner questions (recommended answer first)

Q1. Where does a report open in the console, and what is "Export PDF"?
Recommend: a reader page per report (Manager only) that looks like D's pages (white A4 sheets on a grey backdrop) with a **Print** button using the browser's print (A4, `@page`, one sheet per page). Insights "Export PDF" opens the reader for the same period (Today = daily, Week = weekly) and tells the user to choose "Save as PDF" in the print window. Month has no report: the button says so. No server PDF in this slice (same as slice 4: no PDF).

Q2. Who may open the reports? Does Home's "Today's report" show for Teacher?
Recommend: Manager only. Hide the link for Teacher.

Q3. Arabic reports?
Recommend: yes, same layout, right-to-left, drafted Arabic marked draft until you review it (same rule as the rest). The report language follows the signed-in user's console language, not a stored choice. Recipients in Alerts already have a language each; the notice uses it.

Q4. What is "week" and "month" in Insights, and does the weekly report include today?
Recommend: Insights Week = the last 5 nursery days before today (as D shows) when today is a nursery day with only part of its data; show today separately in "Today". Incidents keeps its own "last 7 days with today". Say which in the period text ("Sun 6 – Thu 10 Dec, 5 nursery days"). The weekly report covers the 5 nursery days that ended before it was made, and nothing from the day it is made (remove "again on Sun 13").

Q5. Targets (98%, 0 min, 90%, <=3 late, all unknown stopped): fixed or a Setting?
Recommend: fixed constants in code, printed on the report as "Target ...", with the five thresholds also listed in one place in Settings > Reports as read-only text. A real setting waits for a customer who asks.

Q6. "Unknown adults": what do we count and say?
Recommend: count unknown faces at the pickup door and call it "Unknown faces at the pickup door". Drop "stopped at the door", "child not released", "handled in 2 min" until the adult-or-child model exists. Keep the "held for a teacher" fact only where a teacher check is recorded.

Q7. Search: add Children? Who sees what?
Recommend: yes, add Children (name only, opens the child's profile for a Manager; for a Teacher opens the Pickup log filtered to that child). Staff, adult and People pages hide from Teacher. Incidents: today only for Teacher. Keep the cap of 4 incidents; cap other groups at 5.

Q8. Insights alert chart: three kinds or nine?
Recommend: draw all nine kinds the incident list has, as stacked columns with a legend of the kinds that occurred (no legend entries for kinds with zero). If that is too much for this slice: keep D's three and add a line "Other incidents: {n}" linking to Incidents.

Q9. Report numbering and the name on the sheet.
Recommend: prefix = initials of the nursery name from the profile; daily `XX-D-YYYY-MM-DD`; weekly `XX-W-YYYY-Wnn` where nn is the ISO week of the last nursery day in the report. The sheet shows the real nursery name.

Q10. "Children came", "absent", "went home with an adult on their list".
Recommend: write "seen arriving" and "not seen arriving" (the console already says "not seen arriving today"). Only claim "every child went home with an adult on their list" when no pickup is not-authorised or still held. Staff "expected" = on the register minus excused.

Q11. Absence reasons ("Sick", "Family trip", "mother called 07:40").
Recommend: leave out. Show "Not seen arriving" only. A reason needs a place to type it; that is a later slice.

Q12. Follow-ups, last week's actions, "Reviewed by", "Approved by", owner and date.
Recommend: replace "Follow-ups" and "Actions for next week" with a rule-built "To check" list (one line each, from the same rules as "Needs attention", no owner, no date), with empty "Owner" and "By" columns for pen. Drop "Last week's actions". Signature strip: "Prepared by: VisionGuard, automatically" and blank lines "Reviewed by ____" "Approved by ____".

Q13. One colour scale for room supervision (Insights 99.5/97 vs report 99/97.5).
Recommend: use the report's (99 and 97.5) in both, and print the scale under every table, as D already does in the report.

Q14. When does the daily report go, and where is the one recipient list?
Recommend: one control, in Alerts: "Daily report" time, default 16:30 (D's Settings default), channels in-app + email. The report covers the day up to that time and says "to 16:30" on the sheet. The reader always shows today "so far" live. Weekly: Sunday 08:00 as D (the "When" select keeps only Sunday for now, but follows the working-day setting). Recipients: the Alerts list only.

Q15. Should opening or downloading a report appear in the Privacy log?
Recommend: yes, one row "{person} opened the Daily report / Weekly report" (D's own sample row says so), written before the page loads, because the report names children.

Q16. Should the bell show "report ready"?
Recommend: yes, one item per report for the Manager, no child's name, link to the reader (this is the "in-app" notice). No "acknowledge" button; it clears when opened.

Q17. What if the real data does not fit 4 pages?
Recommend: keep the 4 designed pages as the minimum; long tables (staff, events) continue on extra pages, and "Page n of N" counts them. State this on the page ("continued").

Q18. The "what went well / needs attention" thresholds.
Recommend: use D's examples as the fixed bars and list them in the note for the plan: a room is "fully covered" at >= 99.5% every day; an hour-slot "concentration" at >= 60% of alone minutes in one half hour (D's example is 91%); "over its ratio" at >= 15% of watched time; staff "late twice" at >= 2; "absent without notice" at >= 1. Print the bars on the report next to each line ("rule: ...") so a reader can see why a line is there. Say before building if you want different numbers.

Q19. Camera strip "The rooms behind these numbers, live" in Insights.
Recommend: keep, but show only the rooms that are not "with a teacher" right now (max 3); when none, hide the strip. Overlays use the room-camera rule (no child named).

Q20. Search overlay result for "Late pickups" (hard-coded Saleh sample).
Recommend: drop this entry. Late pickups are one filter chip in the Pickup log; the search page list keeps Insights, Incidents, Pickup log, Timesheet, Settings › Reports, Privacy log (Manager only except Incidents and Pickup log).
