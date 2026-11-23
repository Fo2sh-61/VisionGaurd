# VisionGuard study for Ask

**Made 22 Nov 2026 from the app itself**: the engine's endpoints (`api/app.py`), its data types (`api/schemas.py`), the store (`api/store.py`), the console's screens and their on-screen text (`web/src/pages`, `web/src/i18n/v2`), and the permission table (`auth/deps.py`). No docs were used.

**v2 scope (10 Nov):** tracking, knife detection and lost bags are deferred, not removed. Ask says "not in this version" for them.

Legend: ✅ Ask answers today · 🟡 partly · ❌ not at all · 🔒 admin only

---

## 1. Features

### Attendance (gates, face recognition) 🔒
- **Keeps**: per person per day: status (present/late/absent/excused), first seen time and camera, minutes late, group, last seen. Week view per person. History with present days and a trend.
- **Settings**: working hours, late cutoff, working days, term dates (Settings › Site). Excusing someone (admin).
- **Customers ask**: who came late today / who's absent / when did X arrive / is X here now / X's week / how many days X was late this month / who left early / who's excused.
- **Ask today**: ✅ attendance, person_history, people_seen · 🟡 "left early" (last_seen exists, no lookup) · ❌ "who is excused", "X's week".

### People & groups 🔒
- **Keeps**: directory (name, type staff/visitor, group, enrolled date, photos, last seen and where, today's attendance), groups with roster.
- **Settings**: enrol (5 photos), remove person, groups.
- **Customers ask**: is X registered / how many staff / who's in group Y / who hasn't been seen for a week / who has too few photos.
- **Ask today**: ✅ person_directory, group_roster · ❌ "not seen for N days", "too few photos".

### People counting (population)
- **Keeps**: live count per area, capacity, today's hourly averages, last 7 days' averages; cameras per area. Not de-duplicated across cameras.
- **Settings**: areas come from cameras; capacity per area.
- **Customers ask**: how many people now in X / busiest hour today / busier than yesterday / is any area over capacity.
- **Ask today**: ✅ headcount (now) · ❌ busiest hour, past days, capacity.

### Restricted zones
- **Keeps**: zones (name, camera, schedule, on/paused + who paused it, alert-after seconds, notify, anyone inside now, breaches today). Breaches (zone, time, people, dwell seconds, severity, clip state).
- **Settings**: draw/edit/pause a zone, schedule (always / after hours / custom), alert after N seconds, email/in-app (admin to change; anyone reads).
- **Customers ask**: any breaches today / which zone most / is anyone in the store room now / which zones are paused and by whom / when is zone X watched.
- **Ask today**: ✅ zone_breaches · ❌ zone status (paused, inside now, schedule).

### Work stations (worker absence)
- **Keeps**: per station: assignee, state now (on/away/absent-alert/not watched) and since when, work/absent seconds today, on-station rate, timeline, events, unacknowledged alert, limit minutes.
- **Settings**: draw station, assignee, empty-limit minutes, face check, notify (admin); acknowledge an absence (anyone).
- **Customers ask**: is anyone away from their station / how long was station X empty today / who's been absent longest / rate today / which absence alerts are unanswered.
- **Ask today**: ❌ nothing. **Biggest gap for the compound customer.**

### Car plates (gates)
- **Keeps**: passes (plate, gate, in/out, time, read confidence, needs review, owner, unit), visits (entered → left, minutes, owner, category), cars inside now, per-gate totals, traffic per hour, alerts (blacklisted, unknown, expired permit, near-match), register (owner, unit, category, permit valid until), last import.
- **Settings**: register add/edit/import (admin), fix a misread plate, dismiss an alert, mark a car gone.
- **Customers ask**: did car X come in / how long did X stay / cars inside now / busiest hour at the gate / any blacklisted car today / whose permits expire this month / unregistered cars today / reads needing review.
- **Ask today**: ✅ vehicle_passes, vehicles_inside, gate_totals, vehicle_registered · ❌ visits/duration, traffic by hour, gate alerts, expiring permits, needs-review.

### Cameras & wall
- **Keeps**: each camera: name, area, online/offline/switched off, last error, features on it, fps, gate/direction, over the Free limit; recorders (DVR/NVR) online; wall up/total; recording state per camera.
- **Settings**: add camera/DVR, scan the network, stream path, rate (fps) per camera, features per camera, switch off (admin).
- **Customers ask**: which cameras are offline and why / since when / which cameras do plates / is camera X recording / how many cameras over the limit.
- **Ask today**: 🟡 system_state (counts) · ❌ per-camera reason, features, recording.

### Alerts & what was sent
- **Keeps**: rules per kind (in-app, email, which car alerts), recipients (name, channel, language, on/off), sending status and error, camera-offline minutes, daily report; sent log (newest first; "sent" = the courier accepted it). Home "attention" items (kind, severity, time, acknowledged).
- **Settings**: rules, recipients, test message (Settings › Alerts).
- **Customers ask**: what needs my attention now / was the manager emailed about the breach / who gets alerts / is email working / unacknowledged alerts.
- **Ask today**: ❌ nothing.

### System health
- **Keeps**: cameras/recorders online, GPU/CPU/memory/storage %, uptime, pipeline stages (name, healthy, detail, severity, restartable), capabilities per feature (state + reason).
- **Customers ask**: is everything working / why isn't plates working / is the disk full / how long has it been up.
- **Ask today**: 🟡 system_state · ❌ per-feature "why".

### Licence & plan 🔒(change)
- **Keeps**: Free/Pro, state, days left, cameras allowed/in use/over, features included/paused/not in plan, Ask allowance.
- **Customers ask**: when does the licence end / how many cameras can I add / why is plates paused.
- **Ask today**: ❌ (only the "not in plan" refusal).

### Accounts, audit, site 🔒
- **Keeps**: users (name, role, last active); audit (who did what, when); site (name, hours, timezone, clip retention days).
- **Customers ask**: who deleted car X / who paused zone Y / who logged in today / how long are clips kept / what are working hours.
- **Ask today**: ❌.

### Deferred in v2 (say "not in this version")
- **Tracking** (person path, sweep, follow). `person_path` exists and is admin-only; v2 hides tracking. Keep the lookup only if Mohamed wants it.
- **Knife detection**, **lost bags**.

---

## 2. Operating & support (how-to and "why isn't it working")

Built from the app, not docs:

- **How-to**: each screen already tells the operator how it works, in its own text (titles, leads, hints, "only an administrator can…", e.g. "Draw an area… At least 3 points", "0 = the moment someone steps in", "Five photos from different angles…", "Download the template, fill in a row per car…"). These ~150 English lines (Arabic beside them) become Ask's **how-it-works sheet**. Kept in step automatically, because it's read from the same text the screens show. The writer is given only the lines for the screen the question is about, plus where to find it (menu › page).
- **Why isn't it working**: answered from live data: capability `state + reason`, pipeline stage `detail`, camera `last_error`, sending error, licence `problem`. Those reasons are already written plainly for the screens.
- **Settings**: read-only lookups return current values (hours, cutoff, rules, recipients, zone schedules, station limits, camera rate/features). **Ask never changes a setting.** It tells you where to change it.

---

## 3. Lookups to add (14 today → 30)

| New lookup | Answers | Reads (permission) |
|---|---|---|
| `station_status` | who's away/absent now, empty minutes, rate, unacked alerts | `/stations` |
| `zone_status` | zones paused/on, schedule, anyone inside now | `/zones` |
| `attention_now` | what needs attention, unacknowledged | `/attention` |
| `count_trend` | busiest hour today, last 7 days, over capacity | `/count` |
| `vehicle_visits` | how long car X stayed, visits today | `/vehicles/visits` |
| `gate_traffic` | cars per hour, busiest hour | `/vehicles/traffic` |
| `gate_alerts` | blacklisted / unknown / expired today | `/vehicles/alerts` |
| `permits_expiring` | permits ending soon / expired | `/vehicles/register` |
| `camera_status` | each camera's state, reason, features, recording | `/cameras` |
| `alert_setup` | rules, recipients, sending working? | `/settings/alerts` |
| `alerts_sent` | was X sent, to whom, when | `/settings/alerts/deliveries` |
| `licence_state` | plan, days left, cameras allowed, paused features | `/licence` |
| `site_settings` | hours, cutoff, working days, clip days | `/settings/school` |
| `who_did` | audit: who changed/deleted what | `/audit` 🔒 |
| `how_to` | how to do X on screen Y (from the sheet) | none (no data) |
| `people_not_seen` | enrolled but not seen for N days | `/people` 🔒 |

`attendance` gains `left_early` and `excused` modes rather than new lookups.

**Router risk**: going from 14 to ~30 lookups makes the choosing prompt longer (~3,800 → ~5,500 tokens) and the choice harder for a small model. Plan: measure on wide + hold-out after each batch of lookups. If accuracy drops below 95%, split choosing into two steps (feature first, then lookup), still on E2B.
