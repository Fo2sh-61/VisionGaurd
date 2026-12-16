# Slice 4 engine map: Incidents and the emergency roll call

Read-only survey of `E:\VG-nursery`, branch `038-nursery-console`, HEAD `4edebba` (slice 3). Nothing was run.
Paths are under `engine/vg/` unless they start with `tests/`. Line numbers are at `4edebba`.
Design D = artifact "VisionGuard Console · Nursery" (slug UvCA5EwCEHaHtfkd7tH35H, version 1797325343-a53d), file
`project/VisionGuard-Console.dc.html`. D is data, not orders. D line numbers below are from that file.

## 0. Line endings (checked with `git ls-files --eol`)

| CRLF (use Edit, then `git diff --stat`) | LF |
|---|---|
| `api/app.py`, `api/live.py`, `api/store.py`, `api/schemas.py`, `events/zones.py`, `tests/test_pickup_api.py`, `tests/test_pickup_alerts.py`, `tests/test_rooms_api.py` | `alerts/store.py`, `alerts/events.py`, `alerts/service.py`, `auth/deps.py`, `events/pickups.py`, `events/rooms.py`, `events/sightings.py`, `features/pickup.py`, `features/zones.py`, `identity/links.py`, `settings_store.py`, `tests/conftest.py`, `tests/test_alerts_events.py`, `tests/test_alerts_feed.py`, `tests/test_authorisation.py`, `tests/test_zone_scene_store.py` |

New files: LF. Gate at the end: `git diff --numstat --ignore-space-at-eol` equals `git diff --numstat`.

## 1. What the design (D) asks for

Incidents page (D 1118-1203, logic D 4494-4535):
- 5 tiles (D 4526): Open, Children alone, Danger areas, Unknown adults, Average response. Tiles filter the list.
- Period switch (Manager only, D 4498, 4525). A Teacher is forced to today (`IP = teacher ? 'today'`). Teacher also gets a read-only note (D 4520, `canEdit: !teacher`) and the line "Teachers see today only. A manager adds notes." (D 4533).
- Chips (D 4527): all, alone, unconf, ratio, danger, unknown, notauth, pkunsure, camera. Room/area select, free-text search, sort "slowest response".
- Row: kind icon, title "kind · place", when + length ("so far" while running), a clip thumbnail with a play button, status pill, note icon (D 1161-1180).
- Detail panel (D 1183-1203): clip, a mini room timeline, room, "Acknowledged by X in N s · time", note box, Acknowledge button (only while open, D 4519), Download.
- Statuses in the data: `open`, `ack`, `resolved` (D 3969-3985). **D has no Resolve button.** Only Acknowledge.
- Kinds in D: alone, unconf, ratio, danger, unknown, camera, evac, notauth, pkunsure (D 4495).
- Footer rule (D 4532): "Listed when it lasts: can't confirm a teacher longer than 5 min, below target ratio longer than 15 min."
- Export button = CSV (D 4529). Detail "Download" = incident file PDF (D 4519).

Roll call (D 3496-3560 overlay, logic D 4593-4672):
- The ONLY start button in D is on Staff attendance, "Roll call" (D 1422, D 4568). It starts mode `roll` = staff only, saved "in the staff register" (D 4668).
- Mode `evac` = "Emergency evacuation": children and staff, a camera grid, "saved in Incidents" (D 4670). **D has no button that starts `evac`** (only a preset at D 4024).
- Shows: Still inside, Children out, Staff out, Check by hand (D 4651-4656); "Out safely" list with gate name and time; "Not out yet" grouped by room/place; a timer; "Started HH:MM:SS by <name>" (D 4645); End asks for confirmation and counts who is not out (D 4668-4669).
- Gates named in D (D 4609): Main exit, Pickup door, Staff entrance. All three "match by face".
- Everyone in D's list comes from invented data (D 4597-4604). Nothing says how "present today" is worked out.

## 2. What exists today (alerts and incidents)

### 2.1 There is no incident store. Home's list is derived on read.

`api/live.py:4528` `attention()` builds Home's list every time from the source stores, then removes ids in `attention_ack`. Its docstring says no second copy exists. `acknowledge()` (l.4720) re-reads `attention()` first, so **an item hidden by an In-app tick or already acknowledged cannot be acknowledged again (404)**. Writes the audit entry first (`self._log(actor, "attention.ack", ...)`, l.4736), then `alerts_store.ack`.

`alerts/store.py:90` `attention_ack(item_id PK, by_who, at)`; `ack()` l.821 is `INSERT OR IGNORE`, returns False if already there. `acked()` l.830. Nothing deletes it. **This already holds "who acknowledged and when" for every Home item.**

Home's id formats (reuse them, then Home's acks carry into Incidents):

| Kind today | Id | Source row | Raised time | Ended | Persists forever? | Clip |
|---|---|---|---|---|---|---|
| Children alone / can't confirm / ratio | `room:{room_id}:{kind}:{int(started_at.timestamp())}` (live.py l.4668-4690) | `room_alert` (events/rooms.py l.93-102: id, room_id, kind, started_at, raised_at, ended_at, alert_key) | `raised_at` | `ended_at` | Yes. No delete anywhere (check `alerts_since` l.534). | None |
| Danger area entry | `intrusion:{scene_id}` (l.4572) | `zone_scene` (events/zones.py l.49-60) | `started_at` (see problem 3) | `ended_at` | Yes. Rows never deleted (events/zones.py docstring l.11-19) | `clip_state='saved'` only. 3 clips per camera (`CLIPS_KEPT_PER_CAMERA` l.89), older ones become `replaced`. |
| Pickup not authorised / not sure | `pickup:{row_id}` (l.4706) | `pickup_event` (events/pickups.py l.40-60) | `at` = child's first look | `checked_at` | Yes. "Rows are never deleted" (l.13) | None |
| Camera offline | `camera:{camera_id}:{stamp}` (`events.camera_item_id`, alerts/events.py l.254) | **nothing**. Derived from live workers by `offline_cameras` (events.py l.279). | `since` | none | **No.** Gone when the camera returns. The delivery log row `camera:...:down:...` exists only when the sender is on, and `delete_older_than` (store.py l.803) purges it. | None |
| Unknown adult | none | none | | | | Switched-off slot (spec owner decision 7; `features/pickup.py` l.40-42) |
| Roll call | none | none (slice 4 builds it) | | | | |

Home filters that Incidents must NOT copy:
- `shown(kind)` In-app rule (l.4551) and the room/zone `notify_in_app` tick (l.4569-4575, l.4683). A person who switched the bell off must still get an incident (N4-FR-001: "every alert").
- Only "today" (`_start_of_day`, l.4601, l.4686).
- Ratio alerts that ended are dropped (l.4685). Incidents keep them.
- Zone rule that IS right to copy: a scene with `alert_after_seconds > 0` is an incident only when `scene.alerted` (l.4579).
- Station, weapon, vehicle, attendance kinds: not in the nursery design. Leave them out of Incidents (they stay in Home's old code).

### 2.2 Delivery ledger (`alert_delivery`) is NOT an incident record

`alerts/store.py:71`. It is a send ledger: one row per recipient and channel. It is purged by retention (service.py `_tick_retention` l.755, default days from `config.alerts.log_retention_days`) and rows can be hidden (l.735). It exists only when `cfg.alerts.enabled` (app.py l.1336-1339: otherwise `service is None`). Building incidents from it would lose them after the retention and would be empty with sending off. **Do not use it.**

`AlertEvent` (alerts/events.py l.82) is the message, with a fixed vocabulary of facts (l.48). Nothing about incidents needs to go in it.

### 2.3 Acknowledge paths today (three, not one)

1. `POST /attention/{id}/ack` (app.py l.5735). Any signed-in user. Not under any admin prefix.
2. Station acks go to `acknowledge_station` (live.py l.2845). Not nursery.
3. Pickup `check` (`POST /pickups/{row_id}/check`, app.py l.4017; `OPERATOR_WRITE_PATTERNS` auth/deps.py l.189). A different human act ("I looked at this pickup") stored in `pickup_event.checked_by/checked_at`. Does NOT write `attention_ack`; Home hides a checked row because `waiting()` drops it (live.py l.4693-4697).

Auth model (auth/deps.py): admin = Manager. `requires_admin` (l.200) decides by path. `ADMIN_PREFIXES` l.86 (all methods), `ADMIN_WRITE_PREFIXES` l.124 (reads open), `OPERATOR_WRITE_PATTERNS` l.175 (narrow Teacher writes, POST/DELETE only, anchored). `/attention` is in none, so any signed-in user may ack.

## 3. Incidents: smallest mechanism

**Keep it derived, like Home. Add one small overlay table and one small outage table. No new store file, no copy of the alert rows.**

Reason: the room, zone and pickup rows are already kept forever, with the times. Copying them into an `incident` table would need hooks in four places and could drift. The three things really missing are: (a) camera outages are not kept, (b) a note, (c) a resolve step. (d) roll call, section 5.

### 3.1 Tables (all in `alerts/store.py` SCHEMA l.49; same database, `CREATE TABLE IF NOT EXISTS`, no migration)

```sql
-- note and resolve. One row per incident id, written on the first note or resolve.
CREATE TABLE IF NOT EXISTS incident_meta (
    item_id      TEXT PRIMARY KEY,         -- same id as attention_ack
    note         TEXT,
    note_by      TEXT, note_at TEXT,
    resolved_by  TEXT, resolved_at TEXT
);
-- a camera outage, kept after the camera comes back
CREATE TABLE IF NOT EXISTS camera_outage (
    item_id    TEXT PRIMARY KEY,           -- camera:{camera_id}:{stamp}
    camera_id  TEXT NOT NULL,
    since      TEXT NOT NULL,
    seen_at    TEXT NOT NULL,              -- when the engine first noticed it
    ended_at   TEXT
);
```

- `attention_ack` stays exactly as is: it gives acknowledged-by and acknowledged-at. Response time = `ack.at - raised_at`, worked out on read. No new column.
- `AlertStore` gets: `incident_meta(item_id)`, `set_note(item_id, text, by, at)` (UPSERT), `resolve(item_id, by, at)` (UPDATE ... WHERE resolved_at IS NULL, returns bool), `acks()` returning `{item_id: (by, at)}` (today's `acked()` returns ids only, l.830), and `outage_open/outage_close/outages(range)`.
- Never a `DELETE` on either new table. Add a test that greps `store.py` for `DELETE FROM incident_meta|camera_outage` (copy the "no delete" style used for weapons, rule 10 spirit).
- **Note audit:** `_log(actor, "incident.note", id, "<the new text, cut to 200 chars>")` BEFORE `set_note`. Earlier versions stay readable in the audit log, so no history table is needed. Same for `incident.ack`, `incident.resolve`.
- Note limit: 1000 characters, plain text (422 above it). No HTML.

### 3.2 Camera outage writer (the one new background job)

A small daemon thread started next to the pickup sweep (app.py l.1816-1830 is the pattern: `threading.Event` stop + `wait(...)` loop), every 30 s:
- `dark = offline_cameras(registry.workers, now, cfg.alerts.camera_offline_minutes, started_at)`.
- For each: `INSERT OR IGNORE` into `camera_outage` with key `camera_item_id(camera_id, since)`.
- For each open row whose camera is not in `dark` and whose worker `status == "ok"`: set `ended_at = now`.
- It must NOT depend on the alert sender (rule 9; sending can be off, app.py l.1336). The sender's `_tick_cameras` (service.py l.680) stays untouched.
- Existing key reuse means Home's camera item and the incident are the same id, so one Acknowledge answers both.
- Restart in the middle of an outage: `since` falls back to engine start (events.py l.294-297), a new id. Say so in a docstring; same as the sender today.
- Stop it in the app shutdown (app.py l.851 area, where `recorder.stop_all()` is, and l.895 closes stores).

### 3.3 Reading: `LiveStore.incidents(since, until, ...)` in `api/live.py` (CRLF)

Put it beside `attention()` (l.4528). One function builds `S.Incident` rows from:
- `room_store.alerts_since(start)` (rooms.py l.534; add an `until` argument, or filter in Python: month ranges are a few thousand rows).
- `scenes.recent(...)` filtered by zone rule (copy l.4560-4584 minus the in-app tick).
- `pickup_store.list(local_date=...)` per day, filtered to `result in (notAuthorised, notSure)`. **No `waiting_only`**: checked rows stay incidents. For a range, add `PickupStore.list_range(from, to)` (one SELECT on `local_date BETWEEN`; index `idx_pickup_date` exists).
- `alerts_store.outages(range)`.
- `rollcall` rows (section 5).
- Join `attention_ack` (`acks()`), `incident_meta`.

Use `_instant(when, clock)` (api/live.py) for every time. Room/camera/area names via the same helpers Home uses (`_roster_name`, `room.name` including deleted rooms, `include_deleted=True`, l.4552, l.4666).

Status rules (one function, tested alone):
- `open`: no acknowledgement and no resolve.
- `acknowledged`: ack row, OR (pickup kinds only) `checked_at` set. Who/when = the earlier of the two. **A pickup check counts as the acknowledgement**, so a teacher is not asked twice (D 4698-4710: the Pickup page already has its own button).
- `resolved`: `incident_meta.resolved_at` set. Roll call: resolved when ended (section 5).
- Resolve without ack is allowed? Recommended: no. 409 "acknowledge it first". Keeps response time meaningful.
- `responseSeconds = ack.at - raisedAt` (None while open). Never negative: clamp at 0.
- `endedAt` (room episode, scene, outage, pickup check is NOT an end) shows the "so far" text in the console: the engine sends the number, `format.ts` makes the sentence.

### 3.4 Wire types (`api/schemas.py`, CRLF, subclass `Wire`, camelCase out, `extra="forbid"`)

```python
IncidentKind = Literal["alone", "unconfirmed", "ratio", "danger", "camera",
                       "notAuthorised", "notSure", "unknownAdult", "rollCall"]
IncidentStatus = Literal["open", "acknowledged", "resolved"]

class IncidentAck(Wire):  by: str; at: Instant; seconds: int | None   # seconds from raised to ack
class IncidentNote(Wire): text: str; by: str; at: Instant
class Incident(Wire):
    id: str
    kind: IncidentKind
    status: IncidentStatus
    raised_at: Instant
    ended_at: Instant | None = None
    place_kind: Literal["room", "area", "camera", "door", "site"]
    place_id: str | None; place_name: str      # a room, danger area, camera or door; never a person
    acknowledged: IncidentAck | None = None
    resolved: IncidentAck | None = None         # by, at; seconds unused
    note: IncidentNote | None = None
    clip: Clip | None = None                    # ONLY when clip_state == "saved" and the file exists (section 3.6)
    pickup_id: str | None = None                # link to the Pickup row; the row page shows names
    rollcall_id: str | None = None
class IncidentTiles(Wire):
    open: int; by_kind: dict[IncidentKind, int]
    average_response_seconds: int | None; answered: int      # None when nothing was acknowledged. `answered` = how many it was averaged over.
    unavailable: list[IncidentKind]                          # kinds with no source running, e.g. ["unknownAdult"]
class IncidentList(Wire): items: list[Incident]; tiles: IncidentTiles; from_: ...; to: ...
class NoteSet(Wire): text: str = Field(max_length=1000)
```

Names: **no child or adult name in an Incident row** (Home does the same, live.py l.4698-4701: title is the door). The Pickup page shows names; the incident carries `pickup_id`. The D mock puts names in the note (D 3971), but that is typed text by a Manager, not engine data. Also keeps Teacher and CSV safe.

Rule 5 (no false precision): `averageResponseSeconds` is a mean of acknowledged ones only; the tile shows `answered` ("avg of 6") and "no data yet" when None. D shows a made-up 24/38/36 s (D 4526).
Rule 4: `unknownAdult` is a switched-off slot, so the tile says "not running" with the reason, not 0. It goes in `unavailable`. Also true for the chip: keep the chip but it will list nothing.

### 3.5 Endpoints (`api/app.py`, CRLF; copy the pickup block l.3983-4040 and `_pickup_day` l.3902)

| Method path | Who | What |
|---|---|---|
| `GET /incidents?from=&to=&kind=&roomId=&status=&q=` | both roles | list + tiles. Dates are site dates `YYYY-MM-DD`; default today. Teacher: 403 unless `from == to == store.site_today()` (copy `_pickup_day` l.3902-3914, "Teachers see today only."). 422 for a bad date or `to < from`; cap the range at 366 days. |
| `GET /incidents/{id}` | both; Teacher today only (the row's raised date) | one incident |
| `POST /incidents/{id}/ack` | both | audit first, then `attention_ack`. 409 if already acknowledged. Reply = the Incident. For `pickup:` ids, the same act: also nothing else; the check stays its own button. |
| `PUT /incidents/{id}/note` | Manager | `NoteSet`. Audit first. Works on any status, also resolved. |
| `POST /incidents/{id}/resolve` | Manager | needs acknowledged (409 otherwise). Audit first. |
| `GET /incidents/export?from=&to=` | Manager | CSV, audit entry written before the body returns (like `/pickups/export` l.4001), filename `incidents-{from}_{to}.csv`. Columns: id, kind, place, raised, ended, status, acknowledged by/at/seconds, resolved by/at, note. No names of children. |

Declare `/incidents/export` BEFORE `/incidents/{id}` (same trap the pickup block warns about, l.3992).

Auth (`auth/deps.py`):
- Add `"/incidents/export"` to `ADMIN_PREFIXES` (l.86), as `/pickups/export` is (l.96).
- Add `"/incidents"` to `ADMIN_WRITE_PREFIXES` (l.124): note and resolve are Manager-only by path.
- Add to `OPERATOR_WRITE_PATTERNS` (l.175): `re.compile(r"^/incidents/[^/]+/ack/?$")`, anchored. NOTE: ids contain colons and digits, never `/`; FastAPI path param must allow `:`. Test with a real id like `room:abc:alone:1765800000`.
- Add tests to `tests/test_authorisation.py` (table style): Teacher POST ack = allowed, Teacher PUT note = 403, Teacher POST resolve = 403, Teacher GET /incidents/export = 403, Manager all allowed.
- D agrees: Teacher "adds no note" (D 4520, 4533). Resolve is NOT in D (owner question 1).

Capabilities: add an `incidents` stage next to `pickup` (live.py l.5995-6015) so `useCapability` can say what is not running. The list needs `alerts_store` only (same as `_attention_state` l.4742). Rooms, pickup and zones being absent just removes those kinds from the list; `tiles.unavailable` names them. Never a 5xx for a missing store (rule 7); `SubsystemUnavailable` -> 503 only when `alerts_store` is None.

### 3.6 Where a clip can be linked honestly

Only these write clips: `features/zones.py` l.694-723 (danger areas; `SceneStore.attach_clip` l.261) and `features/weapons.py` l.474-504 (not nursery). Both use `Recorder.start/stop` (`ingest/recorder.py` l.153, l.191).

- Danger area incident: `clip` = the scene's clip when `scene.playable` (events/zones.py l.130: `clip_state == "saved"` and a path). Play URL = the existing `/breaches/{id}/clip` (app.py near l.4048; "same-origin on purpose" docstring). Reuse; do not add a clip endpoint. When `clip_state == 'replaced'` the incident says "No clip kept" with `clip_reason` (REPLACED_REASON text exists, zones.py l.93). Only 3 clips per camera, so older danger incidents will mostly have none. State this on the page; do not raise the cap in slice 4 (disk decision).
- Room alert, pickup, camera outage, roll call: **no clip exists** and none is recorded today. The design (D 1161-1180, D 1186-1190) draws a clip frame and play button for every non-camera row. That would be a lie (rule 4). Hide the frame; show "No clip" in the detail.
- Option, not recommended in slice 4: record a clip on a room alert via `Recorder.start/stop` like `features/zones.py`. It needs a place to save, a retention and a cap; new Jetson disk work. Owner question 5.
- D's mini timeline "The room around the moment" (D 1191-1196, D 4507-4509) can be real: `RoomStore.segments(room_id, start, end)` (rooms.py l.452) already gives it, rooms only. Optional for the console; no engine work beyond a new `GET /rooms/{id}/segments` if it does not exist. Check slice 2 notes `rooms-engine.md`.

### 3.7 Alerts that never became rows (checked)

Each of the nine spec kinds, and where its incident comes from:
- children alone, can't confirm, below ratio: `room_alert` (hook `RoomStore.raise_alert` l.499). Persisted even with sending off. OK.
- danger area: `zone_scene`. OK (alert time problem 3).
- unknown adult: no source. Slot off. Honest "not running".
- not authorised, not sure: `pickup_event`. OK.
- camera offline: needs the new `camera_outage` (3.2).
- roll call: section 5.

## 4. Roll call: who is "present today"

### 4.1 Staff

- Seen today: `SightingStore.people_seen_on(local_date)` (events/sightings.py l.418) intersected with gallery people of type `Staff`, minus `AttendanceLedger.excused_on(date)` (events/attendance.py l.141). Last seen time/camera: `last_seen()` (l.208) filtered to today.
- **Honest limit:** there is no "left the building" record anywhere. Staff seen at 08:00 who went home at 13:00 still count as "seen today". Do not call this "in the building". Say "arrived today" and show "last seen 13:02" so the person starting can see the doubt. A hand mark "not here" (section 4.4) clears it.
- Staff not yet arrived: not on the list (not present). They still appear in an end-of-call note "n staff expected, not arrived" only if the register says so; skip in slice 4 (owner question 7).

### 4.2 Children

- `pickup_event` rows of today with `kind == 'arrival'` and `child_id` not null (any result: even `notSure` with a child id means the child was read).
- Minus children with a `kind == 'pickup'` row today whose `result` is `authorised`. A `notAuthorised` or `notSure` pickup row: the child is **kept on the list** and flagged "left with an adult nobody checked" (the safe direction; a teacher can mark them by hand).
- **Honest limit:** a child never read at an arrival door (door not marked, face not matched, camera down) is not listed. The page must say "Children are listed only if the arrival door saw them today" and give the count of enrolled children for comparison (`gallery.people()` type Child, live.py l.6589). Add "Add a child" by hand (a list of enrolled children not on the roll yet), written as an event with who.
- Room per child: `PersonLinks.extra(child_id).room_id` (identity/links.py l.71, `person_extra`). Staff: `person.group` (team) is the best available; a staff member's room is not stored. Show team, not a room, for staff. (D groups "Not out yet" by room for everybody, D 4639.)
- A cross-check that costs nothing: the teacher's own room count (`RoomStore.latest_count`, rooms.py l.376) next to the roll count per room ("list 11, teacher said 13 at 10:40"). Optional.

### 4.3 What an "exit door" is

Recommended: **reuse the slice-3 door table with a third kind `exit`.**
- `pickup_door.kind` has no CHECK constraint (events/pickups.py l.66-71). Python guard `KINDS = ("arrival", "pickup")` (l.62) and `set_door` (l.159) refuse others. Add `"exit"`.
- Wire: `PickupKind = Literal["arrival","pickup"]` (schemas.py l.2619) is also the type of `PickupRow.kind` (l.2627). Do NOT widen it. Add `DoorKind = Literal["arrival","pickup","exit"]` and use it only in `DoorSet` / `DoorSetResult` (l.2664-2672). A pickup row can never be `exit`.
- `PUT /cameras/{id}/door` (app.py l.3970, Manager by `/cameras` write prefix) and `LiveStore.set_door` (live.py l.6677, which turns the `pickup` feature on, l.6686) work unchanged for the new value. No new feature name: N1-FR-007 offers four features and the exit door is "Pickup door (faces)" with a third kind. Rule 9 holds: this camera needs no other feature.
- `PickupWorker` today: `kind not in DOORS` returns `doorNotSet` before any model call (features/pickup.py l.478-492), so an `exit` door costs nothing until the worker is taught about it. That default is safe.
- D's three gates: "Pickup door" is already a door of kind `pickup` (or `arrival`). "Main exit" and "Staff entrance" are new `exit` doors, or a staff entrance already marked arrival. During a roll call, **every door kind counts as an exit** (arrival, pickup, exit). Owner question 3.

### 4.4 How a face moves a person to "out" without breaking rule 2 and N3-FR-003

Mechanism (smallest, no tracking, no binding):
1. `PickupWorker` gets one more callable, `on_exit_seen(camera_id, person_id, at, sure, score)`, and one more switch, `rollcall_on() -> bool` (both None by default, so every existing test is untouched).
2. In `analyse` (l.451), when `rollcall_on()` is true AND the door's kind is `exit` (or `arrival`/`pickup`, section 4.3): do the face read as today (`_look` l.511). `_look` currently ignores staff for pairing (`DOOR_KINDS` l.101 includes `Staff` only so they can be ignored). New: for an `exit` door skip the pickup pairing and `_decide` entirely, and for every other door kind keep pairing as is, plus call `on_exit_seen` for each **sure** child, adult or staff face.
3. **"Sure" is the same object slice 3 uses** (`is_sure`, `AnchorGates`: score 0.60, margin 0.10, 3 looks, 1.5 s, 0.3 s gap; features/pickup.py l.55-58, l.233, `_feed` l.547). Do not invent a second line. The run of looks for a person is the `_Run` already kept per person in `door.runs`; when a run becomes sure, fire the hook once per person per roll call.
4. The hook writes an **event row**: person id, camera id, time, score. It is the match itself (a face matched at a door at a time), not a stored name on a body. No tracker id, no clothing, no carry-forward. Rule 1 and rule 2 hold. The hook never logs a name.
5. Window: `window_of` (settings windows `arrival_window` / `pickup_window`, live.py l.6400) must NOT gate exit reads. A roll call can start at 03:00. In `_why_not` (l.478): `if rollcall_on() and kind in DOORS|{"exit"}: skip the window check`. Otherwise an emergency at 17:30 would see a closed pickup window and read nothing (`outsideWindow`). **This is a real trap.**
6. N3-FR-003 says children are recognised only by cameras "marked as arrival or pickup doors". An exit door is a marked door camera, but the spec text must change to "arrival, pickup or exit doors, and exit doors read faces only while a roll call runs". Owner question 3 asks him to confirm.
7. Unknown faces at an exit door: count only (`unknownSeen: int` on the roll call), no picture kept. N3-FR-007's picture rule covers pickup rows only; keeping pictures here would be new data about minors. Recommended: count, no picture.
8. A person marked out and later seen inside (door opened again, or a room camera): not handled. Out stays out until a teacher undoes it. Say so.

Manual mark: `POST /rollcalls/{id}/mark {personId, out: true|false}`. Writes an event (`how = 'hand'`, `by_who`, `at`). An undo is also an event. Wrong "out" taps are dangerous (a child shown safe while inside), so allow undo and make it visible in the final record.

Jetson cost: zero while no roll call (the early `doorNotSet`/`rollcall_on` return happens before `pipeline.observe`). While running: one `FacePipeline.observe` per frame at `rate_hz` (5 Hz idle, 12 Hz boost; app.py l.1846 uses `min(fps)`) for each marked door camera, up to ~3. That is the same work as slice 3's doors, for the length of the call only. The owner's 14 Dec capacity note says main-stream door faces were among the costliest items on the Jetson, so: prefer the camera's sub-stream if the face is still at least 80 px (`MIN_FACE_PIXELS` l.52), and measure with 3 exit doors before saying it is fine. I did not touch the Jetson. Nothing else runs differently.

### 4.5 What to show with no exit door

Honest, in the roll call itself:
- No door of any kind marked: "No door camera is set. Faces cannot move anyone to Out. Mark people by hand." Hand marking still works.
- Doors marked but `pickup_error`/`links_error` set or the worker is None (`_start_pickup` returns `None, store, error` l.1832-1840): say "Face reading at doors is not running: <reason>". Rule 8: a subsystem that failed says so in the UI.
- Door camera offline now: list it as "check by hand" (D 4656 does exactly this for the garden camera). Source: `registry.workers[cam].status`.
- Never show "Everyone is out" unless every member has an out event (face or hand). The word "AUTOMATIC" (D 4662) must not appear for a person marked by hand.

## 5. Roll call: tables, endpoints, audit

### 5.1 Store

Same database. New file `events/rollcalls.py` (LF), copy of `events/pickups.py` style (RLock, `db.connect`, `executescript`). Three tables:

```sql
CREATE TABLE IF NOT EXISTS rollcall (
    id          TEXT PRIMARY KEY,
    mode        TEXT NOT NULL,          -- all | staff
    local_date  TEXT NOT NULL,
    started_at  TEXT NOT NULL, started_by TEXT NOT NULL,
    ended_at    TEXT,         ended_by   TEXT,
    unknown_seen INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rollcall_one ON rollcall((1)) WHERE ended_at IS NULL;  -- one running at a time
CREATE TABLE IF NOT EXISTS rollcall_member (       -- fixed at start (+ hand-added)
    rollcall_id TEXT NOT NULL REFERENCES rollcall(id),
    person_id   TEXT NOT NULL,
    kind        TEXT NOT NULL,          -- staff | child
    name        TEXT NOT NULL,          -- snapshot, like pickup rows
    room_id     TEXT, team TEXT,
    source      TEXT NOT NULL,          -- arrived | seenToday | hand
    last_seen_at TEXT, flag TEXT,       -- e.g. "pickupNotChecked"
    added_by    TEXT,
    PRIMARY KEY (rollcall_id, person_id)
);
CREATE TABLE IF NOT EXISTS rollcall_event (        -- append only
    id TEXT PRIMARY KEY, rollcall_id TEXT NOT NULL, at TEXT NOT NULL,
    person_id TEXT NOT NULL,
    what TEXT NOT NULL,                  -- out | undo
    how  TEXT NOT NULL,                  -- face | hand
    camera_id TEXT, by_who TEXT, score REAL
);
```

- State (out or not) is the latest event per person. No UPDATE, no DELETE: the final list and who did what is the event log. `ended_at` is the one UPDATE (once).
- `idx_rollcall_one`: a second `start` while one runs returns the running one (409 with its id) so two teachers pressing at once get one call. SQLite partial index on a constant expression: check it works on the Jetson's SQLite version; fallback is a transaction with `SELECT ... WHERE ended_at IS NULL`.
- Removed person: names are snapshots, like pickup rows (`child_removed` flag, live.py l.6553). Slice 3's pickup note flags the same question (erase or keep name). Follow whatever slice 3 chose for pickup rows. Owner question 8.
- `FaceGallery` removal during a call: the person's out-events stay; the face stops matching (gallery reload). Say nothing special.

### 5.2 Endpoints

| Method path | Who | What |
|---|---|---|
| `GET /rollcalls/current` | both | the running call with members, out state, doors status, elapsed; `null` when none. Polled by the console shell (2-3 s) so every device shows the overlay. |
| `POST /rollcalls` `{mode: "all"|"staff"}` | both | start. Audit first (`rollcall.start`, subject mode). Builds the member list (section 4). 409 if one is running. |
| `POST /rollcalls/{id}/mark` `{personId, out}` | both | hand mark or undo; audit first (`rollcall.mark`, subject = rollcall id, detail = person id + out/undo; **id, not name**). |
| `POST /rollcalls/{id}/add` `{personId}` | both | add an enrolled child or staff member not on the list; audit first. |
| `POST /rollcalls/{id}/end` | both | audit first (`rollcall.end`); stores `ended_at/by`; returns the final list. Ending with people not out is allowed (D 4669 asks to confirm, the console does that). |
| `GET /rollcalls` and `GET /rollcalls/{id}` | Manager | history and final list. |

Auth: `/rollcalls` is in no admin prefix, so any signed-in Teacher or Manager may start, mark and end (N4-FR-003, and `OPERATOR_WRITE_PATTERNS` is not even needed). That is correct and simple, but history reads should be Manager only: add `"/rollcalls/history"`… simpler: keep one `GET /rollcalls` and enforce `user.is_admin` inside (403 for Teacher) like `_pickup_day`. Or put the history under `/incidents/{id}` (below). Teacher sees only the running call. Test: Teacher POST start = 200; Teacher GET `/rollcalls` = 403.

Audit rule: every write calls `self._log(actor, action, subject, detail)` BEFORE the store write (AGENTS idioms). `rollcall.start` before the member list is built from the store is not possible if the list needs reading first: write the audit line first with the mode only, then build.

### 5.3 The incident for a roll call

Derived, not copied: an `Incident` of kind `rollCall` per `rollcall` row: `id = rollcall:{id}`, `raisedAt = started_at`, `endedAt = ended_at`, `status` = `open` while running, `resolved` at `ended_at` with `resolved.by = ended_by` (ending it is the resolve), `acknowledged = null`, no `responseSeconds` (excluded from the average). Detail shows counts: members, out by face, out by hand, not out at end, elapsed time, and the final list for the Manager. Matches D 4670 ("saved in Incidents").
Staff-only call: D says it is saved in "the staff register" (D 4668), not Incidents. Recommend: save both modes in Incidents with `mode`, one record, no second place. Owner question 2.

### 5.4 Alert for a roll call

N4-FR-001 lists "roll call" among alerts. Smallest honest meaning: the incident row, plus every signed-in console shows the overlay (the `/rollcalls/current` poll). A phone push would need a new alert kind `rollCall` in `alerts/events.py` `KINDS` (l.33), `DEFAULT_RULES` (store.py l.114), `catalogue.py` templates (en and ar), Settings rules and tests (`test_alerts_events.py`). Recommended: not in slice 4. Owner question 4.

## 6. Wiring checklist (engine)

1. `alerts/store.py` (LF): SCHEMA l.49 adds `incident_meta`, `camera_outage`; methods per 3.1; `acks()` next to `acked()` l.830.
2. `events/rollcalls.py` (new, LF): `RollCallStore` per 5.1. Copy `events/pickups.py` shape (SCHEMA, frozen dataclass rows, `close()`).
3. `events/pickups.py` (LF): `KINDS` l.62 += `"exit"`; `list_range` for incidents. `door_kind` l.172 unchanged.
4. `features/pickup.py` (LF): `rollcall_on`, `on_exit_seen`; skip pairing for `exit`; skip window while a call runs (`_why_not` l.478); fire once per sure person per call. Keep `DOORS` l.106 as is, add `EXIT_DOORS`.
5. `api/app.py` (CRLF): start the outage thread near `_start_pickup` (l.1791) and stop it at shutdown (l.851, l.895); construct `RollCallStore` in the startup block next to pickup (l.545-555); pass `rollcall_store=` into `LiveStore(...)` (l.640-676) and `app.state.pickup.rollcall_on / on_exit_seen = store....` after the store exists (like `window_of` at l.688); routes per 3.5 and 5.2; close the store (l.895 pattern).
6. `api/live.py` (CRLF): `__init__` kwarg `rollcall_store` (l.255-285 list); `incidents()`, `incident()`, `ack_incident()`, `set_incident_note()`, `resolve_incident()`, `incidents_csv()`, roll-call methods, capabilities stage (l.5995 area); `set_door` l.6677 already accepts `exit` once the store does. `site_today()` l.6375 for the Teacher rule.
7. `api/store.py` (CRLF): Protocol l.332 and `MockStore` (l.1659): add the same methods; the mock must return `SubsystemUnavailable`-style empties, not invented rows (rule 4). `PickupRefused` (l.111) and `NothingThere` (l.121) cover 409/404.
8. `api/schemas.py` (CRLF): types in 3.4 and 5; `DoorKind`; add `incident` and `rollcall` to the capability key lists if it has a closed list.
9. `auth/deps.py` (LF): `ADMIN_PREFIXES` += `/incidents/export`; `ADMIN_WRITE_PREFIXES` += `/incidents`; `OPERATOR_WRITE_PATTERNS` += ack.
10. Notes registry: Home notes use literal codes (`note("attention....")`, live.py l.4564). Incidents carry kinds and numbers, no `Note`; no registry change unless the console wants sentences from the engine (it should not, `format.ts`).
11. Web (not this map): `types.ts`, `wire.ts`, `api.ts` are CRLF (slice 3 map). Parity script `tools/check_parity.py` if the mobile app copies types.

## 7. Tests to copy

| New test file | Copy from | Cases |
|---|---|---|
| `tests/test_incidents_store.py` | `test_zone_scene_store.py` (LF, throwaway DB) and `test_rooms_core.py` | note upsert; resolve once; no `DELETE` in source; outage open then close; outage survives purge (`delete_older_than`) |
| `tests/test_incidents_api.py` | `test_pickup_api.py` (CRLF; fixtures `parts`, `admin`, `teacher`, `today`; real stores in a `TemporaryDirectory`, close before cleanup) | list holds all 5 kinds with real times; Teacher range = 403, today = 200; Teacher note = 403; ack order (audit before write, copy `test_the_audit_entry_is_written_before_the_link` l.190); response seconds; 409 on a second ack; resolve before ack = 409; pickup check counts as ack; In-app tick off still lists; `unknownAdult` in `unavailable`; avg = None with nothing acked; export CSV Manager only and audited; clip only when playable, `replaced` says no clip |
| `tests/test_authorisation.py` additions | same file | the five path rules in 3.5 |
| `tests/test_rollcall_store.py` | `test_pickup_core.py` | one running; present list rules (arrival minus authorised pickup, `notAuthorised` stays); events append only; undo; end once |
| `tests/test_rollcall_api.py` | `test_pickup_api.py` | Teacher can start/mark/end; Teacher history 403; audit before each write; no door = honest field; `exit` door set and listed |
| `tests/test_rollcall_door.py` | `test_pickup_core.py` fakes (`windows`, fake pipeline, l.626 style) | exit door reads nothing without a call (`pipeline.observed == 0`, like l.810); reads outside any window during a call; staff, child, adult all mark out; one mark per person; a not-sure face marks nobody; no name in log lines (caplog) |
| `tests/test_alerts_feed.py` addition | same file | Home still hides an acked incident; an Incidents ack hides it on Home |

`tests/conftest.py` fixtures: `authed`, `sign_in`, `bare_live_store`, `live_ish_store` (l.64-215). Hand-built store like `test_groups.py`: close stores before the tempdir.

## 8. Problems found

1. **Design has no Resolve control, yet the spec names status `resolved`** (N4-FR-001; D data has `resolved` rows, D 3969-3985, but D 1198 shows only Acknowledge). Without a rule, `resolved` never appears. Recommended: Manager-only "Mark resolved" after acknowledge. Owner question 1.
2. **Design has no button to start the children evacuation** (D 4568 starts the staff-only roll call; `mode: 'evac'` appears only as a preset, D 4024). Spec N4-FR-003 wants children and staff. Needs a place (Home? Staff attendance? top bar?). Owner question 2.
3. **Danger-area alert time is not stored.** `SceneStore.alert()` (events/zones.py l.199) sets `alerted = 1` with no time. For a zone with alert-after-N seconds the response time would be measured from the entry, not the alert, so it reads too slow. Fix: add column `alerted_at` via the existing `_ADDED_COLUMNS` migration (events/zones.py l.~149). Small. Do it in slice 4, or state "from entry" on the tile.
4. **Rule text in D is wrong for ratio.** D 4532 says below ratio listed "longer than 15 min"; the engine raises it after 300 s (`ALERT_AFTER_SECONDS`, features/rooms.py l.93: alone 0, unconfirmed 300, ratio 300). Either change the engine constant (owner call, it also changes Home) or change the sentence to "5 min". Do not ship the 15 min sentence.
5. **Camera outages are not kept** (2.1). Without the new table, "camera offline" incidents vanish when the camera returns, and the nine kinds in N4-FR-001 are not all kept.
6. **`attention().acknowledge()` is not reusable** for incidents (it needs the item in Home's filtered list, l.4720-4725). A second ack path is needed, but it must write the same `attention_ack` table so the two pages agree. Do not copy the In-app filters.
7. **The pickup window would silence exit doors in an emergency** (4.4, point 5). `_why_not` (features/pickup.py l.478) returns `outsideWindow` or `noWindow`. Must be bypassed while a call runs.
8. **Presence has two holes** (section 4): no "left the building" for staff, and children never read at an arrival door are missing. Both must be said on the screen, with a hand add and hand "not here". A roll call that looks complete but is not is the worst failure here. Also faces that are small, turned away or carried in arms may never reach "sure" (3 looks over 1.5 s, 80 px). The manual mark is the only fallback. "Not out yet" must read as "not seen at a door", never "inside".
9. **PDF "Download incident file" (D 4519, D 4713)** has no engine source today. Reports (slice 5) are printed from the console. Recommend the console prints a styled page from `GET /incidents/{id}` plus the audit lines for that id; no engine PDF.
10. **Audit lines carry names today for people** (`person.remove` uses the name). For roll call write ids, not names, in audit detail (children).
11. **`/audit` is Manager-only** (`ADMIN_PREFIXES` l.86 `"/audit"`), so a Teacher cannot read the trail of an incident. Fine; the incident detail shows only ack/resolve/note summaries.
12. **`PickupKind` reused for the door** (schemas.py l.2619): widening it would let a pickup row claim `exit` (3.4/4.3). Use a separate `DoorKind`.
13. **N3-FR-003 text must be amended** (4.4 point 6) before the exit reader ships, or the code breaks a written rule.
14. **Retention interplay:** zone clips (3 per camera) and the pickup picture sweep delete files, never rows; the incident keeps the row, and `clip` goes null. No new sweep.

## 9. Owner questions (recommended answer first)

1. **Resolve.** Add a Manager-only "Mark resolved" (after acknowledge) so `resolved` exists? Recommended: yes. Alternative: resolved only for roll calls, everything else stays "acknowledged".
2. **Where does an emergency start, and is it one record?** D has only a staff-only Roll call on Staff attendance. Recommended: one "Emergency roll call" button, always visible to both roles (top bar, beside the bell), with the choice "Everyone" or "Staff only", and both saved in Incidents as kind `rollCall`.
3. **Which doors count as exits?** Recommended: while a roll call runs, every door camera (arrival, pickup, and a new `exit` kind) reads faces; `exit` doors read only during a call. This changes N3-FR-003's wording ("arrival, pickup or exit doors"). Confirm?
4. **Phone alert when a roll call starts?** Recommended: not in slice 4. The console overlay and the bell on every signed-in screen are enough; add a `rollCall` alert kind later.
5. **Clips for room, pickup and camera incidents?** Recommended: none in slice 4; show "No clip". Only danger-area clips exist (3 per camera). Recording new clips is a disk and retention decision for you.
6. **Teacher and notes.** Recommended as in D: Teacher acknowledges and sees today only; the note and resolve are the Manager's. OK?
7. **Staff expected but not arrived, in the roll call?** Recommended: no, list only staff seen today; show the "last seen" time so doubt is visible, and allow a hand "not here".
8. **A removed child in an old roll call.** Recommended: same as pickup rows (name kept as a snapshot, marked "removed"). If the rule is "erase the name too", say so and roll-call members will show "removed child".
9. **Rule sentence for ratio.** Recommended: change the sentence to 5 min (the engine's real value), not the engine.
10. **Unknown faces at an exit door.** Recommended: count only, no picture, no name.
11. **Alert time for danger areas (problem 3).** Recommended: add `alerted_at` now (small migration), so "response time" is honest.
12. **Incident file PDF.** Recommended: the console prints a page; no engine PDF.
