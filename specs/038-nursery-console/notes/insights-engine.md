# Slice 5 engine map: Insights, the daily and weekly reports, search

Read-only survey of `E:\VG-nursery`, branch `038-nursery-console`, HEAD `fd953c7` (slice 4). Nothing was run, nothing changed except this file.
Paths are under `engine/vg/` unless they start with `tests/`. Line numbers are at `fd953c7`; grep the symbol if one has moved.

Design D = artifact "VisionGuard Console · Nursery" (slug UvCA5EwCEHaHtfkd7tH35H, version 1797325343-a53d). D is data, not orders.
- `VisionGuard-Console.dc.html` (6,217 lines): "D" below. I read it from the artifact tools.
- `N-Daily-report.dc.html` (116 lines) and `N-Weekly-report.dc.html` (118 lines): the two A4 report files. They are separate files in the same artifact. Called "DR" and "WR" below. Each is 4 pages of 794x1123 px.
- WARNING: the two copies under `E:\VG-nursery\design\...\VisionGuard-Console.dc.html` are OLD (4,309 and 4,520 lines). They are not D. Do not use them for line numbers.

## 0. Line endings (checked with `git ls-files --eol`; no file is mixed)

| CRLF (Edit tool, then `git diff --stat`) | LF |
|---|---|
| `api/app.py`, `api/live.py`, `api/schemas.py`, `tests/test_rooms_api.py` | `api/incidents.py`, `alerts/events.py`, `alerts/service.py`, `alerts/store.py`, `alerts/catalogue.py` (checked by neighbours: LF), `auth/deps.py`, `events/rooms.py`, `events/counts.py`, `events/sightings.py`, `events/attendance.py`, `events/pickups.py`, `events/rollcalls.py`, `settings_store.py`, `tests/test_incidents_api.py`, `tests/test_incidents_store.py`, `tests/test_authorisation.py`, `tests/test_alerts_events.py` |

New files (`api/insights.py`, `events/room_samples.py` if used, `tests/test_insights_*.py`) are LF, like their neighbours.
`alerts/catalogue.py`, `tests/test_alerts_report.py` and `config.py`: I did not run `--eol` on them. Check before editing.
Gate at the end: `git diff --numstat --ignore-space-at-eol` equals `git diff --numstat`.

## 1. What the design asks for

### 1a. Insights page (D 961-1116, logic D 4455-4492, data D 3925-3961)

Manager only (D 4729: a Teacher is sent Home from `insights`). Header: title, lead, "· {period}" text, Today / Week / Month switch (D 4482 `sw`), and an "Export PDF" button (D 4482 `export` only flashes "Report ready: see Weekly report"; no PDF exists).

Five cards. Each card has a chart, a "See the numbers" table switch (`nums`), and a one-line "take" sentence.

| Card | D lines | Figures | Take sentence (D 4464-4491) |
|---|---|---|---|
| A. Supervision | 976-1041 | donut = overall supervised %, delta vs last period; one row per room: supervised %, "N min alone", daily bars (null = no data, hatched); live strip "the rooms behind these numbers" (3 cameras) | hard-coded text |
| A2. When alone (heat map) | 1031-1041 | room x 17 half-hour slots, alone minutes, hatched = not watched; total "N min alone" | hard-coded text |
| B. Ratio | 1042-1054 | per room: share of time below target ratio (bar) | hard-coded text |
| C. Occupancy | 1055-1067 | per room: average and peak children vs places; line "people in the building" by half hour with peak | hard-coded text |
| D. Alerts and response | 1068-1089 | stacked bars per day: alone / danger area / unknown adult; "average N s to acknowledge, slowest ..." tile | hard-coded text |
| E. Staff and pickups | 1090-1112 | on-time % per day; late staff names; pickups per 10 minutes 13:30-16:50; "late pickups this week: N (M families)" | hard-coded text |

Period cover texts D 3925-3929: "Today, Sun 13 Dec . 07:30-15:20", "Sun 6 - Thu 10 Dec, 5 nursery days", "Tue 1 - Sun 13 Dec, 9 nursery days". "Nursery days" = working days that were recorded.

The "take" sentences are all typed text in D. N5-FR-002 says every comment is built by fixed rules from the figures. So each one needs a pure rule function (section 5.3).

### 1b. Home's 5 measures (D 4430-4440, home.md section 3)

Supervision this week, alone today, staff on time, pickups today, unknown adults. Each has a number, a sub line, a sparkline of the last 5 nursery days, and a "better / worse / usual" chip. Slice 1 left tile 1 and 3 as "-" or partial. `/insights` is where these should come from, so Home and the reports cannot disagree (section 5.5).

### 1c. Daily report (DR, 4 pages)

Header: nursery name, long date, hours, "Ref. LS-D-2026-12-13", "Page n of 4" (DR 14-25). Footer: "Built by VisionGuard from the room, door and staff-entrance cameras . generated {time}, after the last child left" (DR 66).

| Page | Section | Content (DR line) |
|---|---|---|
| 1 | Summary of the day | comment paragraph + 4 mini tiles: children came N/M, staff came N/M, alerts all answered, follow-ups (DR 27-33) |
| 1 | 1 Quality of service | the 5 measures with target and "usual" chip (DR 34-61) |
| 1 | 2 Rooms | per room: teachers, children/places, target, supervised %, alone, over ratio %, status word (DR 63) |
| 1 | 3 The day at a glance | one timeline strip per room, 07:30-16:00 (DR 64) |
| 2 | 4 Children | came of enrolled; absent split "reported / not"; average and first arrival; arrivals by half hour; outdoor minutes; "matched at door / unrecognised"; per-room table; absent list with reasons (DR 76) |
| 2 | 5 Pickups | children home with N adults; matched by face vs checked by staff; busiest half hour; parents messaged; who picked up (mothers, fathers ...); pickups by half hour; exceptions table (child, what, outcome) (DR 77) |
| 3 | 6 Staff | per person: role, room, in, out, hours, status; totals; notes (DR 89) |
| 3 | 7 Danger areas | per area: entries and times (DR 90) |
| 4 | 8 Events log | every alert in order with time, place, text, answered by, seconds, status (DR 102) |
| 4 | 9 Follow-ups for tomorrow | numbered action, why, owner, by-date (DR 103) |
| 4 | Sign-off | "Prepared by VisionGuard, automatically", "Reviewed by: Dina Fahmy, Manager", Date (DR 104) |

### 1d. Weekly report (WR, 4 pages)

| Page | Section | Content (WR line) |
|---|---|---|
| 1 | Summary of the week | paragraph, "4 of 5 last week" style tiles (WR 24-28) |
| 1 | 1 Quality of service | the 5 measures for the week against last week, bars Sun to Thu (WR 29-58) |
| 1 | 2 Day by day | table: children, supervised, alone, danger area, staff on time, pickups, late, unknown; week row (WR 60) |
| 1 | what went well / needs attention | 5 ticks and 5 exclamation lines (WR 62-63) |
| 1 | 3 Answer time, 4 Danger areas | per-day average seconds; entries per area (WR 64) |
| 2 | 5 Rooms | per room: avg/peak/places, target, week %, five daily %, alone, over ratio (WR 76) |
| 2 | 6 When children were left alone | heat map by room and half hour + a rule-style sentence + a "Suggested" action (WR 77) |
| 2 | 7 Children | enrolled, attendance %, days absent, average arrival, peak at once, outdoor minutes, per-day came, "children in the building" line, most-absent table with reason (WR 78) |
| 3 | 8 Staff history | per person: arrival time each day, hours, late count; legend; notes (WR 90) |
| 3 | 9 Pickups and the door | children home with N adults, matched vs checked, late pickups, unknown adults, parents messaged, late-pickup table, unknown-adult table, permissions to check, who picked up (WR 91) |
| 4 | 10 Events log | every alert of the week (WR 103) |
| 4 | 11 Last week's actions | action + Done / Open / In progress + outcome (WR 104) |
| 4 | 12 Actions for next week | action, why, owner, by-date (WR 105) |
| 4 | Sign-off | Prepared / Reviewed by Dina Fahmy / Approved by Hany Fahmy, Owner (WR 106) |

### 1e. Search (Ctrl K, D overlay 3597, logic D 4680-4705)

Client-side in D. Groups: Rooms, Staff, Authorised adults (+ families), Incidents (first 4), Pages. A Teacher gets only the pages "Incidents" and "Pickup log" (D 4698 filter) but, in D, still sees Staff, Adult and Room groups and clicking Staff goes to a page a Teacher cannot open. Children are NOT searched in D. N5-FR-004 adds children and says "that the signed-in role is allowed to see".

## 2. Figure by figure: where it comes from today

"Kept" = how long the rows live. "No data yet" = the rule the engine must apply instead of a figure.

| Figure | Source and exact call | Kept | No-data rule |
|---|---|---|---|
| Supervised % per room per day | `RoomStore.figures(room_id, start, end, until)` `events/rooms.py:476`, returns `DayFigures` (`with_teacher`, `alone`, `cant_confirm`, `no_one`, `not_watched`, `alone_episodes`); `.supervised` = with / (with + alone + cantConfirm), None when the base is 0. Day bounds: `LiveStore._day_bounds(date)` `live.py:3495`. One day for all rooms already exists: `_room_days(ids, days)` `live.py:2354` and `_wire_day` `live.py:2368` (it is what Home's tile uses, `rooms_summary` `live.py:2386`) | Forever. `room_segment` has no DELETE anywhere (checked `events/rooms.py`). Time outside a room's watched hours writes no segment at all. | `supervised is None` for a room-day: a dash, hatched bar. Add a floor `MIN_MEASURED_SECONDS` (propose 600): under it the day is "not enough recorded", not 100 %. A day with no segment in any room is `notRecorded`, never "perfect". |
| Overall supervised % | sum `with_teacher` / sum (with + alone + cant) over rooms and days. NOT the mean of room percentages (D's `dayOverall` is a mean; a short room would weigh as much as a long one). | same | None when base 0. |
| Alone minutes, alone moments | `DayFigures.alone` (seconds, round to whole minutes at the edge) and `alone_episodes` | Forever | None-safe: 0 only when the room was measured. A room with no measured seconds says "not watched", not "0 min". |
| Can't confirm a teacher minutes | `DayFigures.cant_confirm` | Forever | same |
| Not watched / garden hours | `DayFigures.not_watched` and the room's own `watched` hours | Forever | the hatched cell in the heat map |
| Heat map: alone minutes per half hour | `RoomStore.segments(room_id, start, end)` `events/rooms.py:452`, clipped to 30-minute slots in one pure function `slot_minutes(segments, day_bounds, slots)` using `RoomStore.effective_end` `events/rooms.py:466` for open ones | Forever | slot where the room was not measured = hatched (not 0). Slots come from the nursery hours (`hours_on(d)` `live.py:6903`), not D's fixed 07:30-16:00. |
| Day timeline strip per room (DR section 3) | `LiveStore.room_timeline(room_id, day)` `live.py:2345` already returns the wire segments | Forever | gaps are "not measured" |
| Below target ratio % (D "over ratio") | **No time series exists.** `below_target()` `features/rooms.py:355` is a live boolean (`RoomStatus.low`). The only record is a `room_alert` row of kind `ratio`, written after the condition holds `ALERT_AFTER_SECONDS["ratio"]` = 300 s (`features/rooms.py:93`), with `started_at` and `ended_at`. | Alert rows: forever (`events/rooms.py:93`, no DELETE) | The honest figure is "time inside ratio episodes of 5 minutes or more" = sum(`ended_at` - `started_at`) of `ratio` rows, clamped to the day, divided by the room's measured seconds. Label it that way. D's plain "% below target" over-claims (rule 5). See problem 1 and Q3. |
| Children per room: average, peak, vs places | **Not kept.** `Room.children` is a live Range (`_wire_room` `live.py:2280-2301`, lo..hi). The only stored numbers are `room_count` (a teacher's typed number, `events/rooms.py:364`, rare) and `area_count` (people, not children, per camera area, `events/counts.py:25`). | `area_count`: forever in practice (`AreaCountStore.prune` `events/counts.py:~162` exists but nothing calls it; checked by grep) | Needs one small new write: `room_sample` (section 5.6). Until it has rows: "No data yet" with "history starts on {first sample date}". |
| "People in the building" line (D 4420, `N_OCC_LINE`) | Same new `room_sample`, summed across rooms per sample minute. Adults and children are not split except by the room's own size classes (only with a ruler). | new | Label it "children seen in rooms" with a "not the whole building" note. Counting across rooms is already rule 5 territory ("no de-duplication across cameras"); rooms do not overlap so the sum is fair, but doors, garden and the hall are outside it. |
| Alert counts per day and kind | `LiveStore.incidents(from, to)` `api/incidents.py:327`. Items carry `kind`, `raised_at`, `acknowledged.seconds`, `status`, `place_name`. Group in Python by `clock.local_date(raised_at)` and kind. D's chart has 3 kinds (alone, danger, unknown); the engine has 9 (`ALL_KINDS` `api/incidents.py:42`). Show all kinds that have a source; list `tiles.unavailable` (e.g. `unknownAdult`). | Forever for room, danger, pickup, outage, roll call rows (slice 4 notes). Camera outages exist only since the writer started. | A kind in `tiles.unavailable` is "not running", not 0. The D "unknown adult" series is permanently "not running" until the owner's model (owner decision 7). |
| Response time | `IncidentTiles.average_response_seconds` and `answered` (`api/incidents.py:310`); slowest = max of `acknowledged.seconds` over items (new, 3 lines). Roll calls excluded (already). | Forever (`attention_ack` never deleted) | None and "no data yet" when `answered` is 0. Show "avg of N". |
| Staff on time per day, late list | `LiveStore.timesheet(start, end, type, group)` `live.py:7227` (31 days max, staff only; cells `onTime/late/absent/excused/notRecorded`, `first_seen`, `last_seen`). Per day on time % = `onTime` / (`onTime` + `late` + `absent`), excused out, `notRecorded` out. Daily report: `_register(d)` `live.py:6960`. | Sightings: no retention (only `clear()` on reset, `events/sightings.py:535`). Registers are rebuilt from sightings plus `excusal`, `removed_person`, `hours_snapshot` (`events/attendance.py`), so a past day reads as it was. | `notRecorded` day: left out, never absent. If recognition is not live, `timesheet()` raises `SubsystemUnavailable` (503). Insights must catch it and mark just the staff part "not running" (rule 7, 9). |
| Staff names late | same timesheet people, `status == late` | same | Manager only (the whole page is). |
| Staff "came N of M" | `DailyRegister.present` / `.expected` `events/sightings.py:92-109` | same | same |
| Children came, absent, arrival times, per room | `PickupStore.list_range(from, to)` `events/pickups.py:297`, rows with `kind == "arrival"`: one per child per visit, `at`, `child_id`, `camera_id`, `result`. Came = distinct `child_id` per `local_date`. Enrolled that day = gallery children with `created_at <=` date plus ledger `removed_expected_on(date)` children (`events/attendance.py:183`; it stores `type`, so children are in it). Write one `_children_on(d)` beside `_roll_on` `live.py:6862` (it filters children OUT; the new one filters them IN). Room of a child: `PersonLinks`/group (check `identity/links.py`). | Rows forever ("Rows are never deleted", `events/pickups.py` docstring). A picture expires; the row stays. | If no door has `kind == "arrival"` (`PickupStore.doors()` `events/pickups.py:184`) the whole children section says "no arrival door is set, so arrivals are not measured". Never "absent". A child "absent" means enrolled, no arrival row, and an arrival door was running that day. |
| Pickups: count, matched vs checked, exceptions | same `list_range`, `kind == "pickup"`: `result` (authorised / notAuthorised / notSure), `sure`, `checked_by`, `reason`, `at`, `relation`. `PickupStore.summary(date)` `events/pickups.py:306` gives counts for one day. | forever | no pickup door = "pickups are not measured" |
| "Who picked up" (mothers, fathers, drivers) | `PickupEventRow.relation` (text from the adult-to-child link) | forever | rows with no relation counted as "not set" |
| Late pickup | **No rule exists.** The pickup door is only watched inside `pickup_window` (`settings_store.py:34`, `live.py:6411`); outside it "a door camera is not analysed at all" (`schemas.py:1918-1919`). A later face is never read. | n/a | Define late = pickup row `at` after the site closing time (`hours_on(d).end`). Only measurable when `pickup_window` ends after closing; otherwise write "late pickups cannot be seen: the pickup door stops watching at HH:MM". See problem 2. |
| Wrong adult | pickup rows `result == "notAuthorised"` | forever | |
| Unknown adults | switched-off slot (spec owner decision 7; `ALWAYS_UNAVAILABLE` `api/incidents.py:46`) | n/a | tile says "not running", never 0 |
| Danger area entries | `SceneStore.recent(since_days)` `events/zones.py:360` and `counts_since_by_zone` `events/zones.py:413`; rows have `zone_id`, `started_at`, `alerted`, `peak_people` (people, not children). Already inside `incidents()` as kind `danger`. | forever; clips: 3 per camera | counts per area name via incidents |
| Events log | `incidents(from, to)` items sorted by `raised_at`. Plus staff late arrivals (D lists them: DR 102 "Nour Hassan arrived 22 min late") from the timesheet. | forever | |
| Roll calls | `RollCallStore.list_calls(from, to)` (used by `_raws_in` `api/incidents.py:218`); rows are incidents of kind `rollCall` | forever | |
| Parents messaged (DR 77, WR 91) | **Nothing.** WhatsApp is out of scope (spec "Out of scope"). | n/a | Leave the line out. Do not print "0 messaged". |
| Absence reasons (sick, trip, no notice), "2 reported, 1 not" | **Nothing stores them.** Excusals exist for STAFF only (`excusal` table `events/attendance.py:~55`, reason text goes to the audit log only). | n/a | Leave the column out. "Absent" has no reason column. |
| Outdoor minutes (DR 76, WR 78) | Could come from the garden room's segments, but D's number mixes door and room data. | Forever | Out for slice 5, or "garden room: N min measured" only if a room is named garden. Do not guess. |
| Matched at door / unrecognised | `PickupEventRow.result`, `sure`; unknown adults are not alarmed | | per above |
| Last week's actions (WR 104) and "Owner / By" columns (DR 103, WR 105) | **Nothing.** No action or task store exists. | n/a | See Q4. |
| Names for sign-off, "Little Stars", "LS" mark | nursery name = site setting `name` (`school_profile().name` `live.py:6737`). Initials by rule. Reviewer and approver names are typed on paper. | | |

## 3. Retention: can a week or a month ever be impossible?

No store prunes what Insights needs. Checked by grep for `DELETE FROM` and `prune(`:
- `room_segment`, `room_alert`, `room_count`, `zone_scene`, `pickup_event`, `rollcall*`, `attention_ack`, `incident_note`, `camera_outage`, `sighting`: never deleted (except `sighting` on a full reset, `events/sightings.py:535`).
- `area_count` has a `prune(keep_days=90)` that no code calls.
- `alert_delivery` IS purged (`log_retention_days`, default 90, `config.py:1270`, `alerts/service.py` `_tick_retention`). Do not build any figure from it (slice 4 said the same).
- Pictures expire (30 days default); rows stay.

So a week or a month is limited only by **when recording began**, not by retention:
- Rooms history begins the day slice 2 was installed. A month view on day 5 has 5 days of data.
- Camera outages begin when the outage writer (slice 4) first ran.
- `room_sample` (new) begins the day slice 5 is installed.
- Registers on a day nothing was recorded (`sightings.has_day` false) are empty on purpose.

The "no data yet" rules (apply everywhere, one helper `enough(days_with_data, days_in_period)`):
1. A day is "recorded" when at least one room has `MIN_MEASURED_SECONDS` of measured time (rooms) or `sightings.has_day` (staff) or an arrival/pickup row (children).
2. A period figure uses only recorded days. The cover line says how many: "3 of 5 nursery days recorded".
3. Comparison ("vs last week", "usual"): needs at least 3 recorded days in the comparison window (propose `MIN_COMPARE_DAYS = 3`). Otherwise the chip says "no earlier week to compare" and the delta is None.
4. Zero and unknown are different (spec Edge cases): "0 min alone" only for a measured room; otherwise "not watched" or "no data yet".
5. A figure from a subsystem that is not running (recognition off, rooms worker absent, no arrival door) is `unavailable` with a reason string, and the rest of the page still loads (rule 7, 8, 9).

## 4. Things the design shows that no record can support

Not built, not faked (rule 4). The console shows nothing or a plain "not recorded" line:
- Parents messaged / not delivered (no WhatsApp).
- Absence reasons and "reported or not" for children.
- Outdoor minutes with D's mixed source.
- Follow-up owner and due date; last week's action status (Done / Open / In progress); "Tried Mon and Wed ... down from 29% to 22%".
- "toilet trips", "cover rule" sentences: these are a person's reading of the cause. A rule can say "10 of 11 alone minutes were between 10:00 and 10:30"; it cannot say why.
- "KG1: teacher was in the reading corner, out of view" (DR 102): a human note. Incident notes exist (slice 4): print the note text under the event if there is one, as the Manager typed it.
- Reviewer and approver names (Dina Fahmy, Hany Fahmy) and "LS" brand: sample data (N0-FR-003). Print empty signature lines.
- "Garden off from 09:12": real only as "garden camera: outage from HH:MM" from `camera_outage`.
- Unknown adults count: "not running".

## 5. Smallest mechanism

### 5.1 One module, read-only, no new store for the figures

`api/insights.py`: `class InsightsMixin`, mixed into `LiveStore` exactly like `IncidentsMixin` (`api/incidents.py:83`; mixin line in `live.py`'s class statement). It owns:
- `insights(from_date, to_date) -> S.Insights`
- `daily_report(date) -> S.DailyReport`
- `weekly_report(from_date) -> S.WeeklyReport`
- private builders `_room_block`, `_alert_block`, `_staff_block`, `_children_block`, `_pickup_block`, each returning a block with its own `state` (`live` / `unavailable` / `noData`) and `reason`.
- and nothing else. No threads, no tables for the figures. Everything is derived on read from stores that keep rows forever (section 3). A report is therefore reproducible, except where a person later changes the record (a note, an excusal, an acknowledgement); say "figures as of {generatedAt}" in the footer.

Pure rule functions go in `api/insights_rules.py` (no store, no clock; plain dataclasses in, strings keys out). Tests need no database.

### 5.2 Endpoints (Manager-only by path)

| Method path | Who | What |
|---|---|---|
| `GET /insights?from=&to=` | Manager | all six cards for the period. Dates are site dates `YYYY-MM-DD`. Cap 366 days (copy `_incident_range` `app.py:4137`). `from` after `to`: 422. The console maps Today / Week / Month to ranges; "Week" = last 7 days including today, "Month" = last 30 (same as incidents, owner default taken in slice 4). |
| `GET /reports/daily?date=` | Manager | one `DailyReport`. Future date: 422. Today before the close time: answers with `final: false`. |
| `GET /reports/weekly?from=` | Manager | one `WeeklyReport` for the 7 days starting `from`, with the previous 7 days as the comparison. |
| `GET /reports?kind=daily|weekly&limit=` | Manager | which dates have a report (dates with at least one recorded day), newest first, with `final` and the `noticeSent` state from the delivery log. Small; lets the Settings "Preview" and a list work without guessing dates. Optional for the first cut. |

Auth: add `"/insights"` and `"/reports"` to `ADMIN_PREFIXES` (`auth/deps.py:86`), all methods. No operator pattern. Add them to the Teacher refusal table in `tests/test_authorisation.py` (the `parametrize` at l.346 and l.375 are the tables to extend). The path decides, not a decorator.

Audit (AGENTS.md rule 11 spirit, and D's own Privacy log lists "Weekly report" views): each `GET /reports/...` writes `self._log(actor, "report.view", "daily 2026-12-13", "")` BEFORE the body is returned. Detail carries no name. `/insights` writes none (no names, only counts and room names).

Never a 5xx: a missing store turns its block into `unavailable` with a reason, status stays 200 (rule 7). `SubsystemUnavailable` -> 503 only when nothing at all can be read (no `room_store`, no `alerts_store`, no `sightings`).

### 5.3 The comments are rules, not text

`insights_rules.py` holds one function per comment. Each takes numbers and returns a small structure `Comment(key: str, params: dict)`, never an English sentence. `format.ts` (console) turns `key` + `params` into English or Arabic (AGENTS.md: "format.ts owns every rendered string; the engine sends numbers and enums"). The same keys feed the reports so a card and a report cannot disagree.

Thresholds are named constants at the top of the file, shown to the Manager as targets (D shows "Target 98%", DR 37; "Target 0 min", "Target 90%", "Target 0 wrong, <=1 late"; WR "Target <= 5 min", "<= 3 late"). Propose:

| Constant | Value (from D) | Used by |
|---|---|---|
| `TARGET_SUPERVISED` | 98 % | supervision chip, "went well / needs attention" |
| `TARGET_ALONE_DAY_MIN` / `TARGET_ALONE_WEEK_MIN` | 0 / 5 min | alone chip |
| `TARGET_STAFF_ON_TIME` | 90 % | staff chip |
| `TARGET_LATE_PICKUPS_DAY` / `_WEEK` | 1 / 3 | pickups chip |
| `TARGET_WRONG_ADULT` | 0 | pickups chip |
| `ROOM_LOW` | below 97 % supervised | amber room |
| `RATIO_EPISODE_BAD` | 10 % of measured time | "needs attention" |
| `HEAT_PEAK_SHARE` | 60 % of alone minutes in one 30-minute window, and total >= 5 min | the "most alone moments happen 10:00-10:30" sentence |
| `MIN_MEASURED_SECONDS` | 600 | a room-day counts |
| `MIN_COMPARE_DAYS` | 3 | "usual" and "vs last week" |

Rules (each returns `None` when its inputs are `None` or too thin, so the line is simply absent):
- `supervision_take(rooms, period)`: lowest room by supervised %, and the larger of its alone or cantConfirm minutes. Replaces D 4464's "KG1 is lowest because a teacher can't be confirmed since 14:10". Keys: `lowest`, `cantConfirmMost`, `allCovered`.
- `heat_take(slots, total_alone)`: the densest 30-minute window and its share. Needs total alone >= 5 min, else `noPattern` or None.
- `ratio_take(rooms)`: highest room by ratio-episode share if >= `RATIO_EPISODE_BAD`.
- `occupancy_take(rooms)`: fullest room (average / places) and the largest peak. Needs `room_sample` rows.
- `incident_take(counts, open_n)`: the most common kind and the open count.
- `response_take(answered, avg, slowest)`: needs `answered >= 1`.
- `staff_take(days)`: weakest day, and late count.
- `rush_take(buckets)`: the busiest 10 minutes of pickups.
- `quality_chip(measure, value, usual)`: `better` / `worse` / `usual` / `noEarlier` with the number, where "usual" = mean of the last 5 recorded days (daily) or last week (weekly); `noEarlier` below `MIN_COMPARE_DAYS`.
- `went_well(figures)` and `needs_attention(figures)`: tables of `(predicate, key, params)` evaluated in order; `needs_attention` capped at 5 lines, most severe first (severity order: wrong adult, alone, can't confirm, ratio, staff, late pickup, camera outage). A line is only emitted when its figure exists. This is the entire "Summary of the day" and the two lists in WR 62-63.
- `follow_ups(figures, incidents)`: SUGGESTED actions only, each `{key, params, why: [keys]}` with NO owner and NO date (sections 4, Q4). Examples that a rule can really justify: "Check the camera in {room}: no teacher confirmed for {min} min" (cantConfirm longest >= 30 min), "Look at {room}: alone {n} times", "Renew or remove {adult}'s permission" (a pickup row with `reason == permissionEnded` today: the row has `reason` and `reason_date`, `events/pickups.py` schema), "Fix {camera}: stopped at {time}" (open outage). Not allowed: any cause ("both started when the only other adult stepped out").
- `report_ref(initials, kind, date)`: `LS-D-2026-12-13`, `LS-W-2026-50` (ISO week number of the start date; D uses it for the weekly Ref only).

Every rule is unit-tested without a database (section 10).

### 5.4 Wire types (`api/schemas.py`, CRLF, subclass `Wire`)

Keep fractions 0..1 and clamp (`Fraction` / `Confidence` fail with a 500 otherwise, AGENTS.md idioms).

```python
Block state: Literal["live", "unavailable", "noData"]    # on every block, plus reason: str | None
class Measure(Wire):            # a figure that may not exist
    value: float | None          # None = no data, never 0
    unit: Literal["percent", "minutes", "count", "seconds"]
    n: int | None = None         # "average of n"
class Usual(Wire):
    state: Literal["better","worse","usual","noEarlier"]; diff: float | None; usual: float | None
class RoomInsight(Wire):
    id: str; name: str; places: int; target_ratio: int
    supervised: Fraction | None; alone_seconds: int | None; alone_episodes: int
    cant_confirm_seconds: int | None; ratio_episode_fraction: Fraction | None   # section 2, problem 1
    avg_children: Range | None; peak_children: int | None
    daily_supervised: list[Fraction | None]   # one per day of the period, null = no data
class Insights(Wire):
    from_: str; to: str; recorded_days: int; days_in_period: int
    days: list[str]                           # the dates, site dates
    supervised: Measure; supervised_vs_before: Usual
    rooms: list[RoomInsight]; slots: list[str]
    heat: dict[str, list[int | None]]         # room id -> minutes per slot, null = not watched
    occupancy_line: list[int | None]          # per half hour; null = no sample
    alerts_by_day: list[dict]                 # {date, byKind: {kind: n}}
    unavailable_kinds: list[IncidentKind]
    response: ...                             # avg, slowest, answered
    staff_by_day: list[Measure]; late_staff: list[LateStaff]   # LateStaff = name, count
    pickups_by_bucket: list[int | None]; late_pickups: Measure
    comments: dict[str, Comment | None]       # one per card
class Comment(Wire): key: str; params: dict[str, str | int | float]
class DailyReport(Wire):  # ref, date, final, generated_at, nursery_name, initials, summary: list[Comment], measures: list[...], rooms, children, pickups, staff, danger_areas, events, follow_ups, blocks
class WeeklyReport(Wire): # same shape plus "before" comparison and per-day tables
```

Names: staff and child names appear ONLY in report sections the Manager opens (children and pickups tables, staff tables), never in `Insights`, never in the notice. `Insights.late_staff` carries staff names (Manager-only page); no child name anywhere in it.

### 5.5 Home reuses it

Home's 5 tiles should read `GET /insights?from=&to=` once (or a thin `GET /insights/measures` returning only the 5), so the number on Home equals the number in the report. Today Home's tile 1 is from `rooms_summary` `live.py:2386`. Keep that for the Teacher (Home is both roles; `/insights` is Manager only, so a Teacher's tile 3 stays "Manager only" as slice 1 decided).

### 5.6 The one new write: `room_sample` (occupancy)

Why: occupancy per room and the building line cannot be built from anything stored (section 2). Smallest honest mechanism:
- Table in `events/rooms.py` SCHEMA: `room_sample(room_id TEXT, at TEXT, children_lo INTEGER, children_hi INTEGER, staff INTEGER)`, index `(room_id, at)`. 6 rooms x one row a minute x watched hours is about 3,000 rows a day. No child, no face, no body id: only two numbers and a room id (same promise as the module docstring).
- Written by a hook, not a new thread: `RoomsWorker` already computes `m.status.children` every check (`features/rooms.py:~740`). Add `on_sample(room_id, lo, hi, staff, at)`, called at most once per `SAMPLE_SECONDS = 60` per room, only when the state is not `notWatched` and the range exists. Wire at `api/app.py:1782-1798` next to `on_state`, `on_alert`. `RoomStore.add_sample()` is the target. A failing hook costs one sample (the worker's `_call` already swallows and logs, `features/rooms.py:~840`).
- Unknown is not 0: no row when the children range is None.
- Reading: `RoomStore.samples(room_id, start, end)`; average of (lo+hi)/2 labelled "about"; peak = max hi. Show "about N, between lo and hi".
- Alternative with no new write: show occupancy as "no data yet" and ship cards A, B(partial), D, E. Cheaper, but the card C and the building line stay empty for the whole first month. Recommended: build it (Q2).

### 5.7 Report "ready" and the notice

What exists today (read, not run):
- A **noon attendance report** notice: `AlertService._tick_report` `alerts/service.py:711`, fired from the 15-second tick (`TICK_SECONDS`, l.47), once a day in a 10-minute window (`REPORT_WINDOW` l.52), once because the delivery log has a row (`store.has_rows("attendance:{day}")` `alerts/store.py:626`), skip rows when the engine was down. Event: `events.attendance_report` `alerts/events.py:259`. Gate: `events.is_school_day` `alerts/events.py:328`. Time: `AlertsConfig.report_time` (`config.py:1260`, default 12:00, engine.yaml only; there is NO Settings field for it).
- Messages are plain text, never an attachment. Email = Gmail SMTP with an App Password (`alerts/providers.py:34`, `smtplib`). Push = a phone notification of `kind . camera . time` only (`events.PUSH_FACTS`, `catalogue.build_push` `alerts/catalogue.py:285`).
- Facts allowed in any message: `events.ALLOWED_FACTS` (`alerts/events.py:48`): no child name field exists; the noon report carries group counts only.
- Recipients: `alert_recipient` (channel email or push, address, name, language, enabled; `alerts/store.py:50`). The rule row `alert_rule` decides which channel a kind uses (`DEFAULT_RULES` `alerts/store.py:135`). Every enabled recipient of a ticked channel gets the kind. There is **no per-recipient "which kinds"**.
- **Off by default:** every rule is created with email 0 and push 0 and no recipients ("a fresh install sends nothing", `alerts/store.py:133-134`); email also needs the Gmail account and app password in `.env` (`providers.py`). `AlertsConfig.enabled` is True by default but without a provider the sender records "not sent: why" rows (what `AlertSettings` shows). So on a fresh box the notice is a logged skip with a reason, and the report itself is still in the console.

Proposal, the least that works (copy `attendance_report` end to end):
1. `alerts/events.py`: add kind `"report"` to `KINDS` (l.~30), and two constructors `daily_report_ready(day, at)` and `weekly_report_ready(week_start, at)` with `template="report.daily"` / `"report.weekly"`, `event_key = f"report:daily:{day}"` / `f"report:weekly:{week_start}"`, `groups=None`, **no facts** (not even a count). Nothing but the date goes out.
2. `alerts/catalogue.py`: `LABELS["report"]` ("Reports" / Arabic), `PAGES["report"] = "insights"` (the link the email carries: `{console_url}/insights`; the page lists the report), `TEMPLATES["report.daily"]` = "The daily report for {date} is ready." / Arabic, and `report.weekly`; `PUSH_TITLES["report.daily"|"report.weekly"]`. The date comes from `event.at`/key in `_fields`; add a `{date}` field there. No name, no picture, no number.
3. `alerts/store.py`: `("report", None, 0, 0, None, None, None)` in `DEFAULT_RULES` (in_app NULL = "not offered", as the report row today; D defaults the report to email: that is a Settings choice, not a seeded default, to keep "sends nothing until someone decides"). `INSERT OR IGNORE` adds it to existing databases (l.309).
4. `alerts/service.py`: `_tick_reports(now)` next to `_tick_report` (l.421 call site). Pure gate `events.report_ready(kind, day, now_local, close_time, term, working_days)` shared with the endpoint (so the console and the notice agree on "ready"). Same once-only rule: `has_rows(event_key)`. Window: not 10 minutes. A daily report notice that is 90 minutes late is still true and useful (unlike noon attendance). Propose: window until midnight site time, a logged skip `engine_down_at_close` after (Q6). Weekly: fires on the configured weekday at the configured time, same window rule.
5. Close time = the daily report time setting (default 16:30, D 1820-1834 row "Daily report"), not computed from "the last child leaves". D's own wording is "After the last child leaves" but the Settings row has a time input (`settings.md` item 2). Using "last pickup seen + N minutes" would need a quiet-period rule and fails when the pickup door is off. Recommend the fixed time. Weekly: `weekly_report_day` (default Sunday) and `weekly_report_time` (08:00).
6. `settings_store.py`: add keys `daily_report_time`, `weekly_report_day`, `weekly_report_time` to `KEYS` (l.30) and their checks beside `quiet_from` (l.~340). Wire `SchoolProfile` (`schemas.py:1892`), `school_profile()` (`live.py:6737`) and `save_site_settings()` (`live.py:6779`, audit first). The sender reads them like `hours()` is read (a callable passed in, as `AlertService.hours`, so a save applies on the next tick without a restart).
7. `AlertKind` literal (`schemas.py:1961`) gains `"report"`; the Settings Alerts card's "Daily report" row (D 1820-1834, `AlertSettings.tsx` `ALERT_ROWS`) becomes real (email chip + time) and a weekly row is added. Console work, listed for the engine wiring only.

Notice rules checked against the spec: carries no child name and no picture (N5-FR-003): only the template text and a date; the push is `kind . time`. A test asserts the rendered message for every language contains none of a list of seeded child names (copy the idea from `tests/test_alerts_events.py` that rejects unknown facts).

"Ready in the console" (acceptance 2): the report endpoints do not depend on the sender (rule 9). `final` = `report_ready(...)`: true once site time passes the report time on a school day, or the date is in the past. Before that the same endpoint answers with `final: false` and the console shows "so far, as at HH:MM" (Q5). The notice and the console therefore agree because both call `report_ready`.

Delivery state on the page: `GET /reports` can say "notice: sent / not sent: no recipients / sending is off" from `alerts_store` rows with key `report:daily:{date}` (`has_rows` and the delivery rows). This is what N1-FR-008's honest notice needs. Rows may be purged after `log_retention_days` (90): the state then reads "not recorded", never "sent".

## 6. Search: recommendation

**Do it in the console from lists that already exist; add no endpoint.** Reasons:
- Each source already enforces the role by path (`ADMIN_PREFIXES` / `ADMIN_WRITE_PREFIXES`, `auth/deps.py:86-141`): `/people` (children, adults, staff, admin only), `/rooms` (both roles), `/incidents` (both roles, Teacher today only, `_incident_range` `app.py:4137`), `/pickups` (both, Teacher today only). The server already decides; a second `/search` endpoint would be a second copy of those rules (the "one endpoint somebody forgets" risk, AGENTS.md).
- Data is tiny: tens of rooms, staff, children, adults; seven days of incidents.
- One fetch when the box first opens (cache for 60 s), then filtering is local and instant. No Jetson work per keystroke.

What each role searches:
- Manager: rooms (`GET /rooms`), staff, children, authorised adults and families (`GET /people`, `DirectoryPerson` has `type`), incidents of the last 7 days (`GET /incidents?from&to`, place name + kind + note text, no child names exist in it), and the pages list.
- Teacher: rooms, today's incidents, the pages "Incidents", "Pickup log", "Rooms", "Home". NOT staff, children or adults by name (`/people` is Manager only; a Teacher gets 403 there, and the console treats a 403 as "this group is not for you", not as an error). Children's names for a Teacher exist only inside today's Pickup log rows; do not search those (slice 3 decided Teachers read today's log, not the directory).
- A 403 or an empty group is silent; a 5xx on one source shows one line "could not search {group}" (rule 8), not an empty "nothing found".
- Results open existing pages with existing deep links (`?incident=`, `?room=`, People page `q`).

If the owner prefers one server answer (Q7), the `/search?q=` shape is: `GET /search?q=` -> `{groups: [{kind, items: [{id, title, ctx, link}]}], unavailable: [kind]}`; implemented as a mixin method that calls `self.rooms()`, `self.incidents(week)`, and (admin only) `self.directory()`; auth by looking at `user.is_admin`, NOT a new prefix. More code, no new capability. Not recommended.

## 7. Wiring checklist (engine)

1. `api/insights_rules.py` (new, pure): constants, `Comment`, rule functions, `enough()`, `slot_minutes()`, `report_ref()`.
2. `api/insights.py` (new): `InsightsMixin` with the builders. Reuse, do not rewrite: `_room_days` (`live.py:2354`), `incidents()` (`api/incidents.py:327`), `timesheet()` (`live.py:7227`), `_register()` (`live.py:6960`), `PickupStore.list_range` (`events/pickups.py:297`), `hours_on` (`live.py:6903`), `_day_bounds` (`live.py:3495`), `_instant`, `self._log`.
3. `api/live.py` (CRLF): add `InsightsMixin` to `class LiveStore(...)`; add `_children_on(d)` beside `_roll_on` (l.6862); add the three settings keys in `school_profile()` (l.6737) and `save_site_settings()` (l.6779); capability stage `insights` next to `pickup` (the stage list near `live.py:~6000`; slice 4 notes put it at 5995-6015).
4. `api/store.py` (CRLF): `MockStore` stubs `insights`, `daily_report`, `weekly_report` raising `SubsystemUnavailable` (and the Protocol line, as slice 4 did).
5. `api/schemas.py` (CRLF): the wire types of 5.4; `AlertKind` (l.1961) gains `report`; `SchoolProfile` (l.1892) gains the three report settings.
6. `api/app.py` (CRLF): `GET /insights`, `GET /reports/daily`, `GET /reports/weekly`, `GET /reports`; copy `_incident_range` (l.4137) for the date check. Audit `report.view` first. Put the block next to the incidents block (l.4119-4230).
7. `auth/deps.py` (LF): `"/insights"`, `"/reports"` in `ADMIN_PREFIXES` (l.86).
8. `events/rooms.py` (LF): `room_sample` table + `add_sample` + `samples`; `features/rooms.py`: `on_sample` hook with a 60 s throttle per room; `api/app.py:1767-1800`: wire it.
9. `alerts/events.py`, `alerts/catalogue.py`, `alerts/store.py`, `alerts/service.py`: the notice (5.7). `config.py`: nothing (settings live in `settings_store`).
10. `settings_store.py` (LF): three keys, their validation (time `HH:MM`, weekday 0..6).
11. Console (listed here only for the wire contract): `getInsights`, `getDailyReport`, `getWeeklyReport`, `format.ts` strings for every `Comment.key` in English and Arabic, print CSS for the A4 pages. Another note covers it.

## 8. Tests to copy

- Store with real rows built by hand, closing the gallery before the tempdir: `tests/test_incidents_api.py` fixture `parts` (l.64-104) and `app` (l.106). Copy it into `tests/test_insights_api.py`. It already has `RoomStore`, `SceneStore`, `PickupStore`, `RollCallStore`, `AlertStore`, `SightingStore`, `FaceGallery`, `LiveStore(...)` with the "worker is running" stand-ins.
- Segment helpers: `tests/test_rooms_api.py` (CRLF) for building `room_segment` rows and the supervised maths; `tests/test_incidents_store.py` for `RoomStore`/`AlertStore` rows (`at(seconds)` helper l.31).
- Pure rules: new `tests/test_insights_rules.py`, no database. Cases: a room with no measured seconds is `None` not 100; a period with 2 recorded days has no "usual"; the heat sentence needs total alone >= 5 min; `went_well`/`needs_attention` never emit a line whose figure is `None`; thresholds exactly at the line (97.0, 98.0).
- Role gate: `tests/test_authorisation.py` parametrize tables (l.346, l.375): Teacher GET `/insights`, `/reports/daily`, `/reports/weekly`, `/reports` is 403; Manager 200; a Teacher with a typed address still 403.
- Notice: `tests/test_alerts_report.py` (the noon report, once-a-day, skip when down, no names; its fixtures `CAIRO`, `TERM`, `TUESDAY`/`FRIDAY` l.35-45) is the model for `tests/test_alerts_daily_report.py`; plus a test that the rendered English and Arabic text and the push body contain none of the seeded child and adult names, and that `report_ready` is the single gate for both the endpoint and the sender.
- Wire: `tests/test_incidents_api.py` style `get_list` helpers; assert 200 with every subsystem absent (`bare_live_store` in `tests/conftest.py`), blocks `unavailable` with a reason.
- "No delete" guard: grep test over `events/rooms.py` that `room_sample` has no `DELETE` (copy slice 4's style).
- Audit-first: a test that `report.view` is in the audit list before the response is read, with no child name in its detail.
- The `fixture` `authed(app, role)` / `sign_in` are in `tests/conftest.py`.

## 9. Problems found

1. **"Below target ratio %" has no time series.** Only 5-minute-or-longer episodes are stored (`room_alert` kind `ratio`). Every D figure "over ratio 22% of the day" is therefore unmeasurable as drawn. Choices: (a) relabel to "time inside ratio episodes of 5 minutes or more" (smallest, honest); (b) add a segment kind or a per-minute `ratio_low` bit to `room_sample` so a true percentage exists from slice 5 on. (b) costs one boolean in the sample row that already exists. Recommend (b) plus (a) for days before. Q3.
2. **Late pickup is not detectable as designed.** The pickup door is not analysed outside `pickup_window`. A 16:42 pickup with a window ending 16:30 is never read. The page must say the window ends at HH:MM, and Settings should be told that a late-pickup count needs the window to run past closing. No "0 late" when the door was off (that would be false comfort).
3. **Occupancy is not recorded anywhere** (section 5.6). Without `room_sample`, cards B-partial and C and the building line stay empty.
4. **The two design copies in the repo are old** (4,309 and 4,520 lines); only the artifact is D. A line number from them is wrong.
5. **A past report can change** because acknowledgements, notes, excusals and a removed child are read live. Footer says "figures as of ...". Freezing a copy would store children's names a second time forever (Q8).
6. **`timesheet()` caps at 31 days and needs recognition live** (`live.py:7227`): a month view of 30 days is fine; any wider request must be split or refused (the endpoint already caps at 366 days: staff block must clamp to 31 and say so, or loop in chunks).
7. **Week and nursery days.** Default `working_days` is `{5,6,0,1,2,3}` = Saturday to Thursday (`config.py:733`); D shows five days Sunday to Thursday. Settings may already say Sunday to Thursday on the real box; the report must read `hours_on(d).working_days` per day (as `timesheet` does), not hard-code five. A weekly "week" = 7 calendar days from `from`; "5 nursery days" is the count of working days inside it.
8. **Staff roster includes cook, driver, nurse.** D's "staff on time" and "came 12 of 14" mean all staff types; `Insights` must say "staff" and not "teachers" (the supervision figure is a room measure, not a roster one).
9. **The noon-report window of 10 minutes is wrong for these** (a Manager reading at 17:00 expects it). Section 5.7 point 4.
10. **One recipient list for all kinds.** "Chosen recipients" (D Reports card recipients chips, `settings.md` item 6) cannot be per report with the current model. Q5.
11. **Weekly "usual" with a single prior week** is thin. `MIN_COMPARE_DAYS` makes the chip say "no earlier week" instead of inventing a trend.
12. **The Insights live strip** ("rooms behind these numbers, live", D 984-1000) is a live-state view that already exists (`rooms()`); it needs no engine work but must go dark when the box is down (the Edge-case rule).
13. **A new `area_count` consumer is NOT recommended**: it counts people per camera area, not rooms, and mixes adults and children; D's "children in the building" would be wrong.
14. **Privacy log** (D `PV`, `N_PRIV` rows incl. "Weekly report") is a Settings card that slice 1 left as a notice. `report.view` audit rows are the first honest feed for it. Not built here.

## 10. Jetson cost

- Reads only, on demand, one request per page open or period change. No polling, no new thread.
- Room figures: one indexed query per room per day (`idx_room_segment`). A month x 6 rooms = about 180 small queries, a few hundred segments each. Heat map slicing is Python over those rows. Expect well under a second; measure on the box (rule: a Jetson soak). Add a past-day cache keyed by date only if a measured month takes over 1 s (past days are immutable, except an engine that died: `close_orphans` runs at start only).
- Staff: `timesheet()` reuses the cached past registers (`_past_registers`); first open of a month computes at most 22 registers (SQL on `sighting`, indexed by `local_date`).
- Incidents for the range reuse `incidents()` (derived each call, `pickup_store.list_range` is one SELECT; `scenes.recent`, `alerts_store.outages` read all outage rows and filter in Python, tiny).
- Reports: the same builders for 1 day (daily) or 14 days (weekly: week + before). One audit write.
- New writes: `room_sample`, about 3,000 rows a day (a few hundred KB a month); one sqlite commit per sample per room per minute from the existing worker thread (the room writes `touch` every 10 s already). Negligible.
- Notice: the sender's 15 s tick adds a date/time comparison; building the message needs no figures. No store is read.
- No new model, no GPU. Nothing in AGENTS.md "no GPU path" territory is touched.

## 11. Owner questions (recommended answer first)

1. **What counts as "supervised"?** Recommended: keep the rooms rule already in the app (a teacher's face seen / total time a room had children or no teacher confirmed; empty and not-watched time excluded), and show "measured X of Y hours" on the report so a half-recorded day cannot look perfect.
2. **Record children per room every minute (a new small table)?** Recommended: yes, `room_sample`, two numbers per room per minute, no names, no pictures; occupancy and the building line start the day it is installed and say "no data yet" before. Alternative: leave Occupancy empty for now.
3. **"Over ratio %"**: the app only stores ratio problems of 5 minutes or more. Recommended: start recording a per-minute "below ratio" bit in the same sample row, and until a day has it, label the older figure "time in ratio problems of 5 minutes or more". Alternative: only that label.
4. **Follow-ups and last week's actions.** The app cannot know owners, due dates or whether an action was done. Recommended: the reports list suggested follow-ups chosen by fixed rules, with empty "owner" and "by" boxes to fill by hand on paper, and no "last week's actions" section until a real tracker is built later. Alternative: build a tiny action list (who, what, due, done) now.
5. **Who gets the notice, and when is the daily report "ready"?** Recommended: reuse the Settings email and phone recipients (everyone who ticked "Daily report"; no per-person choice), fixed time 16:30 (Settings), weekly Sunday 08:00, notice says only "the daily report for {date} is ready" with a link, sends nothing until a manager ticks email or push. Before 16:30 the page shows "so far, as at HH:MM". Alternative: add a per-person "reports" switch on each recipient.
6. **If the box was off at 16:30**, send the notice late (until midnight, then a logged skip) or never late like the noon attendance report? Recommended: until midnight.
7. **Search.** Recommended: in the console from lists the box already serves, Teacher searches rooms, today's incidents and pages only (no names of children, adults or staff). Alternative: a `/search` endpoint doing the same on the box.
8. **Freeze a finished report?** Recommended: no; build it fresh each time from the records, footer says "figures as of {time}", every open is written to the audit log. A frozen copy would keep children's names a second time forever.
9. **Targets** (98 % supervised, 0 min alone, 90 % staff on time, at most 1 late pickup a day, 3 a week, 0 wrong adults). Recommended: use D's numbers as fixed constants shown next to each figure, no Settings screen yet.
10. **Late pickup** = after the nursery closing time, but only when the pickup door is set to keep watching after closing. Recommended: yes; the page says plainly when the door stopped earlier. Alternative: also count a pickup after the pickup window's own end (impossible: not seen).
11. **Absence reason, parents messaged, outdoor minutes, "Owner" names** are left out. Recommended: confirm they are out of the reports for now (no source, no fake).
12. **PDF.** The design says "4-page PDF" and has an Export PDF button. Recommended: print from the console (browser Print to PDF) only, no PDF made by the box; remove the Export PDF button on Insights. Matches slice 4's "no PDF".
