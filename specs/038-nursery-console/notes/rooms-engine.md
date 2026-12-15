# Rooms (slice 2): the engine code to reuse

Read-only map of `E:\VG-nursery\engine\vg` at `8a3b754`. Grep the symbol; line numbers drift.
Line endings (checked with `b"\r\n" in bytes`):

| CRLF (edit bytes, run `git diff --stat`) | LF |
|---|---|
| `api/live.py`, `api/app.py`, `api/schemas.py`, `api/store.py`, `config.py`, `events/zones.py` | `features/*.py`, `areas.py`, `identity/gallery.py`, `infer/*.py`, `events/stations.py`, `events/counts.py`, `alerts/*.py`, `auth/deps.py`, `licence/state.py`, `settings_store.py`, `db.py`, all tests named below |

New files: write them LF.

## 0. Problems found first

1. **There is no `rooms` feature id.** `config.FEATURES` (config.py ~209) has `pickup` as the only nursery stub. A room camera needs a new id (call it `rooms`). Every place that lists features must learn it (section 9).
2. **`stations.py` does NOT gate its face check every Nth frame.** It runs `pipeline.observe` on every body inside the area on every analysed frame (`_assignee_here`). R1's "every 5th check" is new code (section 3).
3. **`FaceGallery.match` has no "staff only".** It scores the whole gallery (`identity/gallery.py` `match`, ~l.230). Children enrolled in slice 3 would sit in the same gallery. Options in section 3.
4. **`_boxes()` falls through to FACE boxes, which carry NAMES** (`api/live.py` l.523-572, last line `return self._face_boxes`). A `rooms` camera overlay MUST get its own branch above that line, or a Teacher opening a room sees child names (N2-FR-004). Same trap the comments for weapons and lost bags record.
5. **Do not use `TrackingWorker` / `AppearanceTracker` in a room.** They write clothing "appearance" rows per body (`events/appearance.py`, 14 day prune) and anchors. That stores children. Rooms read `SharedDetection.detect(frame)` only, as `stations.py` and `zones.py` do.
6. **No floor calibration, homography or ruler code exists anywhere** (grepped `vg/` and `tools/`). Section 6 gives a design.
7. `DetectedPerson` (`infer/persons.py`) is `x, y, w, h, confidence` in frame fractions. **No track id, no keypoints.** "Is this body walking" has to come from feet displacement between frames (the `zones._entered_at` idea), not ids.

## 1. FeatureWorker (`features/base.py`, LF)

- `class FeatureWorker(ABC, Generic[R])`, `__init__(name, bus, cameras, rate_hz=2.0, boost_hz=12.0)`. Implement ONE method: `analyse(self, frame: Frame) -> R`. No threads in the feature.
- One thread per camera: `_run` does `bus.subscribe(camera_id, maxsize=1)`, drops frames until `_interval_for(camera_id)` has passed, calls `analyse`, stores `Result(camera_id, at=frame.captured_at, payload, ...)`.
- Reads: `payload(camera_id)` returns the last payload or **None when older than `RESULT_TTL_SECONDS = 3.0`**. None means "not measured", never zero. `result()`, `serves()`, `stats`.
- Rate: `set_rate(camera_id, hz)` (live, next frame), `note_interest(camera_id)` boosts to `boost_hz` for 2 s. `LiveStore._rated_workers()` (live.py ~l.414) is the tuple whose workers get a camera's `fps`; add the rooms worker there.
- Runtime assignment: `watch(camera_id)` / `unwatch(camera_id)`. `unwatch` only sets a flag; the camera's own thread runs `_closing(camera_id)` (override to close the open episode, like `StationsWorker._closing` l.426).
- Time: use `frame.captured_at`, never `time.monotonic()` (every worker docstring says it; tests choose their own clock).
- `self.device = "cpu"` for bookkeeping workers (stations/zones do this); the shared person pass is charged on its own row.
- Dead-thread / failing counters are inherited (`stats["died_on"]`, `["failing_on"]`); `_workers_stage` shows them. Nothing to write.

## 2. Zones (`features/zones.py`, LF) and areas (`areas.py`, LF)

**Polygon.** `Area.polygon: tuple[(x, y), ...]` fractions 0..1, origin top-left. `validate_polygon(points)` raises `AreaError` with a plain sentence (< 3 points, outside frame, self-crossing, area < `MIN_AREA_FRACTION = 0.002`). Reuse it as is for a room floor.

**Inside test.** `features/people.py`: `feet_point(person) = (x + w/2, y + h)`, `point_in_polygon(x, y, polygon)` (ray casting). `zones.py` nudges feet by `EDGE_EPSILON = 1e-6` (`_feet`). `stations.py::_inside` also accepts the box centre when `y + h >= CLIPPED_AT_BOTTOM (0.98)`. For a room use `stations._inside` (seated or cut-off bodies still count as "in the room"; it never claims anything about who).

**Hours.** `areas.watching_at(area, local, hours)` reads only `deleted, paused, hours_mode ('always'|'outside_working'|'working'|'custom'), hours_from, hours_to`. A `Room` dataclass with those five attributes can be passed straight in (duck typed). `local = clock.local(frame.captured_at)`; `hours = HoursConfig` from `LiveStore.hours()` / `hours=lambda: cfg.hours` passed to the worker; copy `_watching` and `_working_hours` (2 s cache, `HOURS_REUSE_SECONDS`) from `zones.py` ~l.345-365.

**Order of work inside `analyse` (copy it).** `zones.py::analyse` (l.369): `_retire_gone` → for each area decide watching or `_stand_down` → **`if not watching: return Result(restricted=False)` BEFORE any detection call** (a camera nobody needs costs nothing) → one `self.detector.detect(frame)` → per-area step. Rooms must do the same: a room outside its watched hours reads "not watched" and costs nothing.

**State machine and delay.** `_step(area, now, people)` + `_note_candidate` + `_maybe_alert` (l.460-560). Pattern to copy for "children alone after N seconds":
- candidate remembered with `first_at` (no row, no alert until it lasts `CONFIRM_SECONDS`);
- the alert delay is `area.alert_after_seconds`; `_maybe_alert` fires once when `(now - run_since) >= delay` and sets `state.alert_pending = False`; `_announced` is "an alert was raised in this run";
- a run ends only after `ALERT_AGAIN_AFTER_SECONDS = 60` of the opposite condition (`_end_run`, called before the mark moves). That is exactly "once per episode" (N2-FR-005). For rooms: the episode ends when a teacher is positively back for a few seconds (`RETURN_CONFIRM`), not on a blink.
- `GAP_SECONDS = 5.0` rides out a missed detection.

**Events.** `events/zones.py` (CRLF) `SceneStore`: `open(...)` writes the row then calls `on_open` (hook; exceptions swallowed and logged), `alert(scene_id)` is idempotent (`WHERE alerted = 0`), `close`, `close_orphans()` at start-up. `_migrate` adds columns with `PRAGMA table_info` + `ALTER TABLE`. Rows are never deleted.

**Alerts / attention path** (section 8).

**Editor endpoints** (`api/app.py` CRLF, "intrusion" block l.3387-3443):
`GET /zones`, `POST /zones` (201, `AreaError` -> 422, `SubsystemUnavailable` -> 503), `PATCH /zones/{id}` (also `{enabled}` = pause/resume; None -> 404), `DELETE /zones/{id}` (204, soft). Wire types `S.Zone`, `S.ZoneCreate`, `S.ZoneUpdate`, `S.WatchedHours`, `S.Point` in `api/schemas.py`.
`LiveStore` methods (live.py CRLF): `zones()` l.1795, `_zone_status` l.1812 (status words: paused / outsideHours / cameraOffline / detectorStopped / personInZone / clear), `_wire_zone`, `_need_areas`, `_check_camera`, `_rule_defaults(kind)`, `_ensure_feature(camera_id, feature, actor)` (adds the feature to the camera through `edit_camera`, audited), `create_zone`, `update_zone`, `delete_zone`, `_push_areas()` (hands the worker the new list with one assignment). Copy these as `rooms()`, `create_room`, `update_room`, `delete_room`, `_push_rooms`, `_room_status`.
Rules every write follows: `store.check(...)` first (a refusal writes and logs nothing) → `self._log(actor, "room.create", name, detail)` → write → `_push_*` → return the wire object.

**Where settings live.** Areas are rows in the `area` table of the engine database (`areas.AreaStore`, `db.connect(path)`); `cameras` and `site_setting` have their own tables. `engine.yaml` is only the seed (AGENTS.md). Rooms: new `room` table, new store; do not add `kind="room"` to `areas.KINDS` (`AreaStore.check` forces zone-or-station fields and `list(kind=...)` is used by two workers and `import_legacy`).

## 3. Teacher in room: the closest code is `features/stations.py` (LF)

- `_counts` / `_assignee_here` (l.449-502): for each body inside the area, `crops = person_crops(frame.image, [(x, y, w, h)])` (one body at a time, so an empty crop cannot shift the index); `observations = pipeline.observe(crop)`; for each `obs`: `gallery.match(obs.embedding, obs.model)`; `match.person is not None and match.person.id == assignee` counts. All locals; nothing kept. **Copy this shape.**
- `FACE_HOLD_SECONDS = 10.0` (l.83): once a face was matched, a body still inside keeps it "on" for 10 s with no face. Stored as one datetime (`m.last_face`), not who. For rooms this is R1's N (default 60 s per research; the hold is "a staff face was matched at time T"). **Known danger:** a teacher who walks out keeps "present" for N. Rooms should require the match to be INSIDE the room floor polygon (face centre or its body's feet inside), not on the door line.
- Face sizes: `infer/faces.py` `MIN_FACE_PIXELS = 80` (embedded and named), `FAR_FACE_PIXELS = 50` (found, `embedding=None`, `obs.too_far`). `pipeline.observe(crop)` default drops < 80 px; `observe(crop, far_min_size=FAR_FACE_PIXELS)` also returns the 50-79 px ones with `too_far=True`. R1: any face 50-79 px means "can't confirm a teacher" (reason: too far). `stations._measure` runs `pipeline.detector.detect(crop, min_size=20)` (YuNet only, no embedding) to count small faces; copy it for a "faces too small" reason.
- `StationsConfig.min_face_px = 80`, and `_face_check` returns `anyone | face | facesTooSmall | noPhoto`. Rooms need the same plain reasons: `noStaffPhoto` (no enrolled staff = can't ever confirm), `facesTooSmall`, `noPicture`.
- **Gating every Nth check (new).** Add `self._tick: dict[str, int]`; run the face step when `tick % 5 == 0` or when a body just entered or the room reads "alone" (never skip a check that could clear a false alarm). Between checks the held time `last_staff_face_at` is the only fact. `features/wake.py::MotionWake` is the existing "skip when nothing moved" helper (`should_look`, `keep_awake`), usable as a second gate.
- **Staff only.** Staff vs child is `Person.type` (`"Student"` default, `"Staff"`, see `api/schemas.py` l.85). `gallery.match` returns the best person over all types after threshold and margin. Safest: match against the WHOLE gallery (so a child is a competitor and blocks a near-tie), then accept only `match.person.type == "Staff"` and, when the room names its teachers, `match.person.group in room.teacher_groups` or `id in room.teacher_ids`. Do not add a staff-only matrix: it would let a child who looks a bit like a teacher cross threshold with nobody to compete. If slice 3 needs a faster staff-only path, add `only_type: str | None = None` to `FaceGallery.match` (LF, tests in `tests/test_faces.py` / `test_groups.py`).
- Rule 2 / N2-FR-004: the worker must not call `RecognitionWorker`, `tracking.note_face`, `anchors`, `sightings`, `_record`, `_weigh` (all write names or bodies). Hold only datetimes and ints per room. Never log or return `match.person.name` in a room payload; return `teachers_seen: int` and `last_staff_face_at` only. A child's face is never embedded into storage: `observe` returns the vector in memory and it dies with the loop variable. Check that no `log.info`/`debug` prints a name or score with an id.
- Person-in-area logic is `_inside(person, polygon)` (l.569). `StationReading.inside` is indexes into `StationsResult.bodies`; copy that so the overlay can mark which bodies are in the room.

## 4. Counting sources

- **People in view:** `features/people.py::PeopleWorker.analyse` = `self.detector.detect(frame)` -> `PeopleResult.people`; `count_on(camera_id)` is the raw count or None. **There is no smoothing anywhere** (measured in R2: raw count changes on 35-45% of checks; 5 s window cuts it to ~6%). New: per room, `deque[(captured_at, count)]` (see `stations._reach` deque + `_window` for the pattern: prune by age, read a window). Range = (median, ~90th percentile) over ~10 s of the bodies inside the room polygon, minus staff recognised (source 4), clipped to >= 0. Give each source its own number; none corrects another.
- **Teacher's number:** new table, `room_tap(id, room_id, number, tapped_at, by)`. Write path: `self._log(actor, "room.tap", room.name, str(n))` BEFORE the insert (rule: audit first). Read: latest row and its age; "greys after ~90 min" is a wire flag computed from `_instant(...)`, not stored. Teacher write exception: add `re.compile(r"^/rooms/[^/]+/count/?$")` to `OPERATOR_WRITE_PATTERNS` in `auth/deps.py` (LF) because `/rooms` goes into `ADMIN_WRITE_PREFIXES`.
- **Staff recognised:** `staff_in_room_last_minute` = count of distinct staff matches seen in 60 s. Without ids, count it as `max` over the last minute of "staff faces matched in this one check" (a number per check, never who). Room-level only.
- **Height while walking:** section 6.
- **Adult-or-child engine slot:** a field in the room payload `engine: {state: "off", reason: "no model supplied"}`. Never write a loader (AGENTS.md: the owner supplies all models). Wire it as a constant `off` with a test that it never contributes to the range.
- **Persons per room, not per camera.** A camera can show two rooms; the room polygon decides. Several cameras for one room: sum is forbidden (rule 5, no de-duplication); take one primary camera per room (column `camera_id`) and say so.

## 5. Person detection and tracking facts

- `infer/persons.py::PersonDetector` (YOLO COCO class 0, `models/yolov8s.pt`), wrapped once in `infer/shared.py::SharedDetection` (cache key `(camera_id, frame.sequence)`, `detect(frame, min_area=0.0) -> list[DetectedPerson]`). Every worker gets the same instance via `getattr(people, "detector", None)` in `api/app.py`. A rooms worker gets it the same way.
- Boxes are available per check (fractions). Feet = bottom-centre. Frame pixel size: `frame.width`, `frame.height` (needed for any pixel/cm conversion; `Frame` in `ingest/source.py`).
- ByteTrack: `infer/tracking.py` `PersonTracker.update(boxes, image) -> list[Track]`, ids are per camera and reset when lost for `LOST_TRACK_SECONDS = 6`; R2 measured one walking adult split into 4 ids in 13 s. **Do not rely on ids.** Rooms do not use it.
- Frame-to-frame body matching without ids: `zones._entered_at` (l.418) matches by nearest feet within `PRESENCE_MATCH_DISTANCE = 0.12`, holds a vanished body `PRESENCE_GRACE_SECONDS = 1.5`. Reuse that for "this body moved since last check".

## 6. Floor ruler (new; no existing code)

Where it lives: new LF module `engine/vg/floor.py` (pure functions + a frozen dataclass, no I/O), tested in `engine/tests/test_floor_ruler.py`. The ruler is stored on the room row (`ruler` JSON column on the new `room` table, fractions only, rule 6) so each room camera has its own.

Design (my proposal; no source for it exists):
- Two marks. Each mark = `{y: foot_row_fraction, h: box_height_fraction, cm: known_height}` captured by the manager standing a person of known height (or a pole) at a near and a far row of the floor polygon, with the live box measured on the same frame. `scale_at(y) = linear interpolation of cm_per_height_fraction = cm / h` between the two marks, **refused outside `[y_near - 0.05, y_far + 0.05]`** (`None` -> "unsure").
- `estimate_cm(box) = box.h * scale_at(box.y + box.h)`.
- Classify only a **whole, walking** body: not clipped (`y + h < CLIPPED_AT_BOTTOM`, `x > 0.01`, `x + w < 0.99`, `y > 0.01`), box aspect `w / h < 0.6` (not sitting, not kneeling), and feet moved more than a threshold since the last check (nearest-feet match as in section 5). Under 125 cm -> child-sized, from 140 cm -> adult-sized, else unsure. Anyone seated or cut by the frame -> unsure. Never ask the model to name a role from it (R1: it can only BLOCK "children alone", never confirm a teacher).
- Wire: `ruler: {set: bool, marks: [{y, h, cm}]}`. Before it is set: `heightState = "notMeasured"` and the page says children are not measured yet (N2-FR-009).
- Endpoints (admin write, `/rooms/{id}/ruler` under the `/rooms` ADMIN_WRITE prefix): `PUT` with two marks; `DELETE` to clear. Audit first.
- Easy test: a synthetic `DetectedPerson` list at known rows; no model needed (copy `Detector` stub from `tests/test_stations.py`).

## 7. Stores, events, retention (pattern)

- Copy `events/stations.py` (LF) for the file shape: module docstring, `SCHEMA` with `CREATE TABLE IF NOT EXISTS`, `_lock = threading.RLock()`, `self._conn = db.connect(path)` (`vg/db.py`: WAL, busy_timeout 5000, foreign_keys on), `executescript(SCHEMA)`, `_migrate()` via `PRAGMA table_info`, `_iso(when)` / `_parse(value)` helpers, `close_orphans()`, `on_alert` hook attribute, `close_db()`.
- Tables to add (one `events/rooms.py`, LF): `room_state(id, room_id, state, started_at, ended_at, low, high, reason)` written on state change only (timeline, N2-FR-006); `room_episode(id, room_id, kind alone|ratio, started_at, ended_at, alerted, acked_by, acked_at)`; `room_tap`. Open rows are closed by `close_orphans("shutdown")` at start-up.
- **Not watched** is a stored state: the worker closes the segment at the last frame on stall (`stall_seconds`, see `stations._step` l.289-296: "time nobody measured is not time") and the next frame starts fresh. When the camera is offline `_room_status` must return `notWatched` without reading the last payload (acceptance 4: never the last known state). `payload()` already returns None after 3 s; do not cache around it.
- Retention: zones/stations rows are never deleted. `AreaCountStore.prune(keep_days=90)` is the only prune pattern (`events/counts.py`). Rooms store counts, not people, so a 90-day prune of `room_state` is reasonable; state it, do not invent it silently.
- Timestamps on the wire: `_instant(when, self.clock)` in live.py only.
- Settings that are not per room (the "untested" note switch, the default alone delay): `settings_store.py` `KEYS` + `checked_changes` boolean normalisation like `quiet_on` (l.253). Per-room values (delay, ratio, teacher groups, alerts on) are columns on the room row.

## 9. Everywhere a new feature id has to be added

Engine (verify each by grep for `"pickup"` or `"stations"`):
1. `config.py` (CRLF) `FEATURES` l.209; `PERSON_FEATURES` l.198 only if the room should make the shared person pass start (it must run on room cameras: yes).
2. `api/app.py` (CRLF) `BODY_FEATURES = {"counting", "intrusion", "track"}` l.866: add `"rooms"`, else `_start_people` will not watch room cameras. Add `_start_rooms(...)` copying `_start_stations` (l.1597) and call it after stations in the lifespan (~l.508); `_licence_trim(app.state.licence, roster, app.state.rooms, "rooms")`; `app.state.rooms = None` default near l.339; `store.rooms_error = ...`; pass `rooms=` into `LiveStore(...)` (l.~605); `app.state.rooms.set_hours(store.hours)`; add to the shutdown tuple (~l.806) before `zones`.
3. `api/live.py` (CRLF): `LiveStore.__init__` (l.~284 `self.stations_worker = stations`); `_rated_workers` l.414; `FEATURE_NAMES` l.1217 (`"rooms": "Rooms"`); `_apply_features` tuple l.1137-1160 (replace nothing; add `("rooms", self.rooms_worker, "rooms" in wanted, self.rooms_error)`); `_unwatch_everywhere` l.1185; `WALL_FEATURES` l.1488 and `_wall_readings` (add a `rooms` branch; a room has no per-camera wall number so `unavailable` with `not_watched` / the real state is fine); the shared-pass reader list ~l.5166 (so the pass cost is counted); `_boxes` (section 0.4).
4. `licence/state.py` (LF) `FREE_FEATURES` l.36: add `"rooms"` (pickup is there). Pro-only would make rooms "paused" on Free.
5. `api/schemas.py` (CRLF) `WallFeature` l.320; `Zone`-like `Room*` wire types (`Wire` base, camelCase out, `extra="forbid"`; `Fraction`/`Confidence` validated 0..1, clamp first).
6. `api/developer.py` l.148 has the developer feature table `("pickup", "Pickup door", True)`: add a row. `tests/test_developer_settings.py` l.136 lists the names and will fail until updated.
7. Web (not in scope here): `CameraSources.tsx` `FEATURES`.
8. Tests that pin the old list: `test_nursery_slice1.py` (`test_a_pickup_camera_saves_and_its_wall_reading_says_why_not`, `test_health_has_the_four_nursery_rows_and_stays_200` asserts the `rooms` health row is "Not running yet"; change in the same commit), `test_licence_gating.py`, `test_camera_wall.py`, `test_feature_assignment.py`.

## 8. Attention, bell, alerts

**Home / bell.** `LiveStore.attention()` (live.py l.3958) derives items on every read from the stores. Block per kind: loop the store, check the kind's rule (`shown(kind)` = Settings' in-app tick) or the object's own `notify_in_app`, build `S.AttentionItem(id=f"<kind>:<row id>", kind=..., at=_instant(...), severity=S.Severity.WARN|CRITICAL, title=<room name>, detail="", target="rooms", target_id=<room id>, note=note("attention.room.alone"))`. After the loop: `items = [i for i in items if i.id not in acked]`, sorted newest first. Add the rooms block above that filter. Item `kind` is a `Literal` in `api/schemas.py` l.1655 (`AttentionItem.kind`): add `"room"`. `note(code, **fields)` codes live in `api/notes.py` (list at l.113-132: add `attention.room.alone`, `attention.room.ratio`, `attention.room.cantConfirm`); the console maps `kind` to a page in `useAttention.ts` (`TARGET`). Severity: children alone = CRITICAL, below ratio = WARN, can't confirm = INFO/WARN (spec only requires alone and ratio to alert; can't confirm is a room state, optional alert).
**Acknowledge.** `POST /attention/{item_id}/ack` (app.py l.5216) is open to Teacher and writes `alerts_store.ack(item_id, actor, now)` after the audit line `attention.ack`. `LiveStore.acknowledge` (l.4093) has a special branch only for `station:`; a `room:` id works through the generic path, no new code. A new episode is a new id, so it comes back after "ack, still alone, new episode".
**Alert delivery** (spec 013). The only thing the sender reads is an `AlertEvent` (`alerts/events.py`, LF). To add the room kind (copy `tests/test_alerts_station_kind.py`):
- `events.KINDS` l.29 add `"room"`; `ALLOWED_FACTS` add `"room"` (the room's name; a room is not a person). **No count of children and no name beyond the room name goes in a message.** Add `events.room_alone(room_id, camera_id, at, since, room, channels=None)` with `event_key=f"room:{room_id}:alone:{stamp(since)}"` (one key per episode; a repeat attempt sends nothing); same for `room_ratio`.
- `alerts/catalogue.py`: `PAGES["room"]="rooms"`, `LABELS["room"]`, `TEMPLATES["room.alone"]`, `["room.ratio"]` (en + ar; Arabic is a draft until `ARABIC_REVIEWED`), `PUSH_TITLES`, and `_fields` (l.~205) for `{room}`. **The "children alone" text must say the rule is not yet checked on a real room video (N2-FR-011).**
- `alerts/store.py` l.114 `DEFAULT_RULES`: `("room", 1, 0, 0, None, None, None)` (in-app on, email and push off). Existing databases get the rule via the same path the station kind used; the station test `test_an_existing_database_gets_the_rule` shows how to prove it.
- `alerts/service.py`: add `on_room_alert(...)` beside `on_station_absent` (l.299), and wire it as `app.state.rooms_store.on_alert = app.state.alerts.on_room_alert` like `stations_store.on_alert` (app.py l.514-515). `AlertSettings` listing: `alert_settings()` (live.py ~l.4180) builds from `store.rules()`; a `room` row appears automatically; wire literals `AlertKind`, `DeliveryRow.kind` (schemas.py l.1777, 1936) must include `"room"`.
- Per-room channels: the zone/station pattern. The row has `notify_in_app` / `notify_email`; `LiveStore.zone_channels(zone_id)` (l.2007) returns `frozenset({"email"})` or `frozenset()`; copy as `room_channels`.
- Settings page rows for "below ratio" and "can't confirm": the alert rule is per kind. If three separate switches are wanted, use three kinds (`room_alone`, `room_ratio`, `room_cant`) instead of one `room` kind. Decide in the plan; one kind with templates is the smaller change.

## 10. Health row (rule 8)

`LiveStore._rooms_stage()` (live.py l.~5317) is a stub saying "Not running yet". Replace with the `_intrusion_stage` shape (l.~5333): `self.rooms_error` -> CRITICAL "Failed to start - ..."; worker None -> WARN "Not running - ..."; `self._stats_of(worker)` + `self._stopped_stage("rooms", "Rooms", stats, "...")` for dead/failing threads; else INFO "N camera(s) watching". Stage `key="rooms"` stays (the console and `test_nursery_slice1` look for it).

## 11. Test fixtures and files to copy

`engine/tests/conftest.py` (LF): `authed(app, role="admin")` TestClient with a session, `sign_in(app, role)`, `user_store`, `bare_live_store` (LiveStore, no subsystems), `live_ish_store` (cameras configured), `@pytest.mark.camera` skipped without `--camera`. Role strings are `"admin"` (Manager) and `"it"` (Teacher); `authed(app, "it")`.
- **Worker state machine:** copy `tests/test_stations.py` (stub `Detector.detect` returning `DetectedPerson` lists, `frame(sec, n)` with `T0 + sec`, a fake pipeline/gallery, `NoBus`, `run(w, d, script)`). Chosen timestamps make "teacher out for 90 s then alone" a millisecond test. Zone counterpart: `tests/test_zones.py`, `test_zone_bodies.py`.
- **Store with real data over the API:** copy `tests/test_stations_endpoints.py` fixture `parts` (tempdir, `FaceGallery`, `CameraStore`, `AreaStore`, `StationStore`, `AlertStore`, `CameraRegistry`, `LiveStore(...)`; close every DB before `tmp.cleanup()`, Windows) and `app` fixture (`app_module.set_store(parts[0])`, `create_app()`, `set_store(MockStore())` at teardown); `audit(store)` helper checks "audit written before the write". Staff vs child gallery: add `gallery.add_person("p-t", "Teacher", type="Staff")` and `type="Student"` (see `add_person(person_id, name, type=..., group=...)`).
- **Slice-1 pattern for health/wall/feature notes:** `tests/test_nursery_slice1.py` (`live`, `teacher`, `manager` fixtures).
- **Alert kind:** `tests/test_alerts_station_kind.py` (store, `Courier`, `AlertService(AlertsConfig(), store, None, FixedClock(offset_minutes=180), senders=...)`, `drain`).
- **Authorisation of the new paths:** `tests/test_authorisation.py` pins the path rules; add `/rooms` GET open to Teacher, POST/PATCH/DELETE 403, `/rooms/{id}/count` POST 200 for Teacher.
- **Acceptance-style proofs to write:** (1) teacher leaves, after the delay the state is `alone`, one alert, one attention item, timeline row; (2) adult-sized body with no face -> `cantConfirm`, never `withTeacher`; (3) child face never matched to a name and no `log` record contains a name (caplog); (4) camera offline -> `notWatched` even with a fresh-looking last payload; (5) no ruler -> `heightState == "notMeasured"`; (6) a room worker with `rooms` alone on a camera works with counting/attendance off (rule 9).
- Regression footage: `engine/data/footage/walk-through_cam-laptop_20260805-121705.mp4` + `.json` (21 labelled points, adults only, no children, no classroom): fine for the pipeline, not evidence for SC-004.

## 12. Pytest baseline (context.md section 4 and the slice-1 commit)

At `38e3f73`: `python -m pytest engine` = **3524 passed, 14 skipped** (9 min 44 s). After slice 1 (`8a3b754` commit message): **3,534 passed, 14 skipped**, one known flaky recording test passed when run alone (`test_recording` forgotten-recording, `test_lost_bag` interest-lapse; rerun alone first). Run plain `python -m pytest engine` (pytest.ini already has `-q`). Also: `cd web; npx tsc -b --force`, `python -m pyflakes engine/vg engine/tools engine/tests`. Slice 2 must not drop the count; state the arithmetic (3,534 + new tests).
