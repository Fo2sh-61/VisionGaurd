# Slice 3 engine map: People and Pickup

Worktree `E:\VG-nursery`, branch `038-nursery-console`, at `685a449`. Read only; nothing was run.
Paths are under `engine/vg/` unless they start with `tests/`. "CRLF" or "LF" is checked with git
(`git ls-files --eol`) and by counting bytes. Line numbers are at `685a449`.

Baseline to beat: `python -m pytest engine` = **3681 passed, 7 skipped** at `685a449`. Two known
failures that are not slice 3: the flaky recording test (rerun alone first) and the model weights
that are missing in this worktree (anything needing `models/*.onnx` will fail here, see section 13).

## 0. Line endings (do this before the first edit)

| CRLF (edit bytes, or use Edit and check `git diff --stat`) | LF |
|---|---|
| `config.py`, `api/app.py`, `api/live.py`, `api/schemas.py`, `api/store.py`, `api/notes.py`, `events/vehicles.py`, `events/weapons.py`, `events/zones.py`, `identity/appearance.py`, `tests/test_rooms_api.py`, web `services/api.ts`, `services/wire.ts`, `types.ts` | `identity/gallery.py`, `identity/enrolment.py`, `events/sightings.py`, `events/rooms.py`, `events/attendance.py`, `events/anchors.py`, `features/recognition.py`, `features/rooms.py`, `features/base.py`, `infer/faces.py`, `alerts/*.py`, `auth/deps.py`, `api/developer.py`, `settings_store.py`, `licence/state.py`, `ingest/store.py`, `floor.py`, `tests/conftest.py`, `test_nursery_slice1.py`, `test_enrolment.py`, `test_groups.py`, `test_stations_endpoints.py`, `test_alerts_station_kind.py`, `test_authorisation.py`, `test_rooms_core.py` |

Trap: `config.py` shows as `-text` in `git ls-files --eol` (it is CRLF with a mix git cannot name). A bash
`grep -c $'\r'` gives 0 on it; count bytes in Python instead. New files: LF.
Gate at the end: `git diff --numstat --ignore-space-at-eol` must equal `git diff --numstat`.

## 1. People today (the gallery)

`identity/gallery.py` (LF, 353 lines). One SQLite file (`storage.database_url`), shared by every store.

- `SCHEMA` (l.50): `person(id, name, type TEXT DEFAULT 'Student', grp, detail, created_at)` and
  `face_embedding(id, person_id REFERENCES person ON DELETE CASCADE, model, dimensions, vector BLOB, quality, source, created_at)`.
  **The type is free text in the database.** Only the wire enum limits it (below).
- `Person` (l.92, frozen dataclass): `id, name, type, group, detail, photo_count, created_at`.
- `add_person(person_id, name, type, group, detail, created_at)` l.165: upsert; on conflict it updates
  name/type/grp/detail only. `add_embedding` l.189 refuses a model other than the gallery's.
- `remove_person` l.221: `DELETE FROM person`; the vectors go by cascade (every connection from `db.connect`
  sets `foreign_keys=ON`, `db.py`). Then `reload()` rebuilds the in-memory matrix, so the worker stops naming
  the person from the next frame.
- `match(embedding, model)` l.230 -> `Match(person, score, runner_up, reason)`. Takes each person's best vector,
  ranks, refuses below `threshold` ("below threshold") or when the top two are closer than `margin` 0.06
  ("too close to call"). **A refused `Match` has `person=None` and does not say who the best candidate was.**
  The margin does nothing with one person enrolled.
- Images are never stored; only 128-number SFace vectors (`gallery.py` docstring, `enrolment.py` docstring).

### What stores the "who is who" today, and what is missing

There is **no family, no link, no relation, no phone, no permission date** anywhere. `DirectoryPerson`
(`api/schemas.py` l.1567, CRLF) already has `guardian_name`, `guardian_relation`, `guardian_phone`, but
only the MockStore fills them (`api/store.py` l.1422); `LiveStore.people()` (`api/live.py` l.6121) never does.
Reuse those three fields' names for an adult's relation and phone, or drop them; do not add a fourth spelling.

### Person kinds: recommended decision

Keep the stored strings **`Student` (a child), `Staff`, and add `Adult` (an authorised adult)**. Do not rename
`Student` to `Child`: `rooms` matches `who.type == "Staff"` (`features/rooms.py` l.804), `tools/enroll.py` and 8
tests use `"Student"`, and existing rows keep working. The word "Child" is a label in `web/src/format.ts`.
Leave `Visitor` in the enum (the web `peopleView.ts` and `mobile/` use it); nursery pages simply never offer it.

Where the new string must be added (all will raise `ValueError` on an unknown type otherwise):
- `api/schemas.py` l.84 `PersonType` (CRLF): add `ADULT = "Adult"`.
- Every `S.PersonType(person.type)`: `api/live.py` l.6158 (`people()`), ~l.6647, ~l.7690 (`history()`), and
  `api/app.py` l.4875 (commit_enrolment return). One bad type would 500 `/people`, so test it.
- Web `types.ts`/`wire.ts` (CRLF) union and `mobile/` copies (parity script `tools/check_parity.py`).

## 2. Profile data: a sidecar store, not new gallery columns

Smallest mechanism that also makes "removing a child erases face data and links" true: a new file
`identity/links.py` (LF) opening the same database, created **after** `FaceGallery` so `person` exists.

```sql
CREATE TABLE IF NOT EXISTS family (id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS profile (
    person_id   TEXT PRIMARY KEY REFERENCES person(id) ON DELETE CASCADE,
    family_id   TEXT REFERENCES family(id),
    relation    TEXT,            -- adult only: "mother", "driver" ...
    phone       TEXT,            -- adult only
    valid_until TEXT,            -- adult only, ISO date, NULL = no end
    updated_at  TEXT NOT NULL, updated_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS adult_child (
    adult_id TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    child_id TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    PRIMARY KEY (adult_id, child_id));
```

- Cascade does the erasure (profile row, links) on `FaceGallery.remove_person`, even from another connection.
  Copy the proof from `test_groups.py` style: throwaway DB in a `TemporaryDirectory`, **close the stores before
  `cleanup()`** (Windows).
- Staff keep using `group` = team and `detail` = role (slice 1, `notes/staffatt.md` section 3). A child's `group` =
  room name, family in `profile.family_id`. **Trap:** `groups()` (`live.py` l.7537) builds one bucket per `grp` for
  *every* person, so a child in "Babies" and a teacher in team "Babies" share a bucket. Filter by type there
  (section 9, problem 3).
- `valid_until` meaning, default: the **last valid day, inclusive** (the permission ended on 30 Jun means
  30 Jun still works, 1 Jul is "permission ended 30 Jun 2026"). Compare `Clock.local_date(now)` (`clock.py`) with
  the date, never UTC. Needs the owner's yes (problem 6).
- Reasons cross the wire as codes plus the date (`permissionEnded` + `2026-06-30`, `notLinked`, `noPermission`),
  and `format.ts` builds the sentence (AGENTS.md: engine sends numbers and enums).

## 3. Enrolment studio (reuse as is, add a profile)

`identity/enrolment.py` (LF) and endpoints in `api/app.py` (l.4724-4888, CRLF).

- `EnrolmentService.start(name, type, group, detail, person_id)` l.221 keeps the session in memory only.
  `commit()` l.432 refuses below `REQUIRED_PHOTOS = 5` (l.75), calls `gallery.add_person` then `add_embedding` per
  usable photo, then drops the session. A re-enrolment of the same `person_id` adds photos to that person.
- Photo checks (`_assess` l.345): face >= 80 px (`MIN_FACE_PIXELS`), confidence >= 0.75, one face only
  ("several_faces" blocks a child enrolled with a parent in shot), `TOO_SIMILAR` 0.92 rejects the same pose.
  These rules apply to a child with no change (owner decision 1: no consent step).
- Endpoints, all admin by path (`/enrolment` is in `ADMIN_PREFIXES`, `auth/deps.py`): `GET /enrolment/preview/{camera_id}`
  (geometry only, never a name), `POST /enrolment/sessions`, `GET .../{id}`, `POST .../photos`, `POST .../capture?camera_id=`,
  `DELETE .../photos/{photo_id}`, `POST .../commit`, `DELETE .../{id}`.
- Audit: `commit_enrolment` calls `store.note_enrolment(user.name, staged.name, staged.group, n)` **before**
  `service.commit` (`api/store.py` l.1462 -> `_log`). Copy the order for every new write.
- Add: `StartEnrolmentRequest` (`schemas.py` l.2512) gets `type: PersonType` including `Adult`, plus an optional
  `profile` object (`familyName`, `relation`, `phone`, `validUntil`, `childIds`). `EnrolmentSession` (l.158) carries
  it; `EnrolmentService.__init__(gallery, pipeline, links=None)` writes it right after `add_person` in `commit`. If the
  second write fails the person exists with no links, which reads "not authorised" (the safe direction).
- New endpoints (all under `/people`, so admin-only by existing prefix): `PATCH /people/{id}` (permission date,
  relation, phone, links, family; audit first), `GET /people/{id}` (profile + linked children), `GET /families`.
  `DELETE /people/{id}` already exists (`app.py` l.4895).
- `LiveStore.people()` (l.6121) must stop reporting `attendance_today` for children and adults (today it computes a
  register entry for everyone, so a child would read "absent"; rule 4). Set it only for `Staff`.

### Removal and erasure (N3-FR-002 as amended)

`LiveStore.remove_person` (l.6172): audit line first (`person.remove`, subject = **the person's name**), then
`ledger.note_removed(person, ...)` (`events/attendance.py` l.153, writes name/type/group into `removed_person` in the
sightings file), then `gallery.remove_person`. Three things outlive the delete:
1. the audit entry with the child's name (audit is never deleted by design);
2. the `removed_person` row with the child's name and room (kept so past registers can read by name);
3. sightings rows by `person_id` (no name, but a stable id).
For a child (and an adult) "erase face data and links" is satisfied by the cascade alone. Whether the name in the audit
and tombstone must also go is an owner question (problem 5). If yes: skip `note_removed` for non-Staff and write the
audit subject as the id, not the name.

## 4. Recognition, thresholds, the "sure line", and the gate by camera

`features/recognition.py` (LF), `infer/faces.py` (LF), `events/anchors.py` (LF), `config.py` `AnchorGates` l.853.

- Pipeline: `FacePipeline.observe(image, far_min_size=FAR_FACE_PIXELS)` (`faces.py` l.298): YuNet detect, SFace embed.
  `MIN_FACE_PIXELS = 80` (below that a face is returned without an embedding), `FAR_FACE_PIXELS = 50` (drawn "too far",
  never matched), `SFACE_COSINE_THRESHOLD = 0.363` (the gallery threshold, `pipeline.threshold`).
- **Two lines.** (a) `gallery.match` clears 0.363 and the 0.06 margin: "this frame looks like X". (b) The **sure line** is
  `AnchorGates` in `engine.yaml` `tracking.identity`: score 0.60, margin 0.10, 3 separate looks, spread over >= 1.5 s,
  looks >= 0.3 s apart, face >= 80 px. It lives in `cfg.tracking.identity` and is enforced by
  `AnchorAccumulator.offer(camera_id, FaceMatch(...))` (`anchors.py` l.144), which returns an `Anchor` only once the run is
  sure. `RecognitionWorker._weigh` (`recognition.py` l.274) is the copy. Use the same object for pickup so the app has one
  definition of "sure"; do not invent a second number. Measured genuine scores 0.725-0.812; a real corridor look is ~0.44
  (config comment), so "not sure" will be common off-axis. Re-measure at the door with `tools/calibrate_faces.py`.
- `RecognitionWorker.analyse` (l.228) names **anyone in the gallery** on any camera it serves (cameras with `attendance` or
  `faces: true`; `_start_recognition` app.py l.1010; `identity = config.faces or "attendance" in wanted` live.py l.1156).
  It writes a sighting (`_record` l.357), feeds tracking (`_name_the_body`) and draws the name in the face overlay
  (`_face_boxes`, live.py l.864). **Once children and adults are in the gallery this worker would name a child on the
  staff entrance camera.** That breaks N3-FR-003 and rule 1. Fix (smallest): give `FaceGallery.match` a `kinds` argument
  and let the recogniser pass `{"Staff"}`:

```python
# identity/gallery.py, match(): filter the matrix rows by owner type before ranking.
def match(self, embedding, model=None, kinds: frozenset[str] | None = None) -> Match:
    ...
    for owner, score in zip(owners, scores):
        if kinds is not None and self._people[owner].type not in kinds:
            continue
    ...
    # and carry the best candidate even when refused, so "not sure" can say who it might be:
    return Match(None, top_score, runner_up, "...", candidate=self._people.get(top_id))
# Match gets a trailing optional field `candidate: Person | None = None` (Match is built positionally in a few
# places; a trailing default does not break them).
```

  `RecognitionWorker.analyse` l.248: `self.gallery.match(observation.embedding, observation.model, kinds=STAFF)`.
  The rooms worker already keeps only `Staff` (`rooms.py` l.804) and drops the rest; leave it, or pass `kinds` there too.
  Side effect to state: the margin is now computed inside the kind, so a child who looks like a teacher no longer widens
  or narrows a teacher's margin. That is correct, but it changes numbers for tests that put a child and a teacher in one
  gallery (`test_rooms_api.py` `parts` fixture, `test_nursery_slice1.py::_staff_store`): run them.
- Gate by camera: pickup must **not** need `attendance` or `faces: true` (rule 9). A pickup camera has only `pickup`, so
  `identity` is false and the recogniser never watches it. Build a separate worker (section 5) that matches children and
  adults, and let the recogniser (staff only) keep serving staff cameras.

## 5. The pickup worker (new, four-file rule)

| Step | File | What |
|---|---|---|
| 1 | none new | the face model is `infer/faces.py` `FacePipeline` (shared; do not build a second one) |
| 2 | `features/pickup.py` (LF) | `PickupWorker(FeatureWorker[PickupResult])`; pure rules as small top-level functions (copy `features/rooms.py`) |
| 3 | `events/pickup.py` (LF) | `PickupStore`: tables below; copy `events/rooms.py` shape (`SCHEMA`, `RLock`, `db.connect`, `close_orphans`, `on_alert` hook, `close_db`) |
| 4 | `api/live.py` | pickup methods on `LiveStore` (rows, check, doors, settings) |

Copy `_start_rooms` (app.py l.1670) as `_start_pickup(cfg, registry, roster, face)`; it needs the face pipeline and gallery
only, **not** the person detector (so `pickup` stays out of `PERSON_FEATURES` and `BODY_FEATURES`, app.py l.895). Gate
on `_feature_cameras(roster, "pickup")` (l.907).

`analyse(frame)` outline:
1. `pipeline.observe(frame.image, far_min_size=FAR_FACE_PIXELS)`; whole frame (same call `RecognitionWorker._look` makes
   ungated). Faces without an embedding (`too_far`) are dropped, never matched.
2. For each face with an embedding: `gallery.match(emb, model, kinds={"Student"})` and `match(..., kinds={"Adult"})`;
   a `Staff` match (third call, or one call with all kinds) is ignored (teachers pass the door; not an "unknown adult").
   Take the higher kind. Both kinds clearing the gallery threshold with a small gap = ambiguous = not sure.
3. Feed `AnchorAccumulator(cfg.tracking.identity).offer(camera_id, FaceMatch(...))` per matched person. An `Anchor` =
   **sure**. A person matched at the gallery level (>= 0.363) who never reaches an `Anchor` before the visit closes =
   **not sure** (also covers "too close to call", using `Match.candidate`).
4. A face with no match at all (best score below the threshold, `reason` starts "below threshold"), >= 80 px, seen for
   >= 3 looks over >= 1.5 s (same evidence rule so one bad frame is not an alarm) = **unknown face**. Keep it as a nearest-face
   visit between consecutive checks (copy `match_nearest` and `_Follow` in `features/rooms.py` l.730-770): no tracker id,
   nothing carried (rule 2).
5. The pair (owner decision 2): per camera keep `sure_children: {child_id: first_sure_at}` and `sure_adults`/`unknown` events.
   A child's row is decided when (a) 10 s have passed since the child's first sure look, or (b) the child has not been seen
   for ~3 s, whichever first. Candidates = adults sure within 10 s of the child's first sure look on the **same camera**.
   - exactly one adult: result by the rules in section 7;
   - none or two or more: `notSure`, held for a teacher;
   - siblings: every child gets their own row with the same adult (spec edge case l.132);
   - one dedupe key per (camera, child) per visit hold (e.g. 120 s) so a child standing at the door is one row.
   The 10 s window is a number the owner fixed; put it as a module constant `PAIR_SECONDS = 10.0` with the decision in the
   docstring, like rooms' constants.
6. Time comes from `frame.captured_at`, never the wall clock (rooms docstring rule). The door's kind (arrival or pickup) is
   added by the store when it writes, from `pickup_door`.

Rates: the camera's own `fps` sets the rate (`LiveStore._set_rate`, live.py l.1143); 3 looks over 1.5 s needs >= 2.5 checks a
second. Give door cameras `fps` >= 5 (`notes/cameras.md` data source says `fps 5`). Say so in the feature note when it is lower.

## 6. The existing `pickup` stub (what to replace)

`pickup` is already a feature id everywhere (slice 1 D6). Every place that says "not running yet":

| Place | Now | Slice 3 |
|---|---|---|
| `config.py` l.219 `FEATURES`, l.209 comment "no worker yet" | `"pickup"` | keep; fix the comment |
| `licence/state.py` l.36 `FREE_FEATURES`, `api/developer.py` l.148 | present | none |
| `api/schemas.py` l.323 `WallFeature` | present | none |
| `api/live.py` l.1192 `_apply_features` tuple | `("pickup", None, "pickup" in wanted, "Pickup door recognition is not running yet.")` | `("pickup", self.pickup_worker, "pickup" in wanted, self.pickup_error)` and add `self.pickup_worker` to `_unwatch_everywhere` (l.1220) and `_rated_workers` (l.424) |
| `api/live.py` l.1690 `_wall_readings` | always `unavailable subsystem_off` | worker None: `subsystem_off` + `pickup_error`; running: a reading with no name (`kind="faces"`-style, "Faces checked") - see `notes/cameras.md` MUST NOT FAKE; no per-camera number |
| `api/live.py` l.5881 `_pickup_stage` | always INFO "Not running yet..." | copy `_rooms_stage` (l.5843): `licensed_out`, `pickup_error` -> CRITICAL "Failed to start - ...", worker None -> WARN, `_stats_of` + `_stopped_stage`, else INFO "N door camera(s) watching". Key stays `"pickup"` |
| `api/live.py` l.1258 `FEATURE_NAMES` | present | none |
| `api/live.py` `_boxes` l.532 | no `pickup` branch (falls to `_face_boxes`, which draws recogniser names) | add `if feature == "pickup": return self._pickup_boxes(camera_id)` **above** the face default (rule 3); boxes are geometry plus a state (`sure`, `notSure`, `unknown`), never a name. The slice 2 `_room_boxes` (l.676) is the template |
| `tests/test_nursery_slice1.py` l.204 and l.225 | pins "not running yet" text and `pickup` health row | change in the same commit |
| `tests/test_developer_settings.py` l.136 | feature list | no change |

Camera "door kind" and windows: the camera table (`ingest/store.py` l.32, LF) has one column per feature setting
(`gate`, `direction`, `face_wake`...) and `CameraConfig.parse` (`config.py`) validates them. Do **not** widen it. Put it in
`PickupStore`:

```sql
CREATE TABLE IF NOT EXISTS pickup_door (
    camera_id  TEXT PRIMARY KEY,
    kind       TEXT NOT NULL,        -- 'pickup' | 'arrival'
    changed_by TEXT NOT NULL, changed_at TEXT NOT NULL);
```

A `pickup` camera with no row reads "door type not set" and the worker does **not** recognise children on it (N3-FR-003:
only cameras marked arrival or pickup). `PUT /pickup/doors/{camera_id}` is Manager-only (add `/pickup` writes to
`ADMIN_WRITE_PREFIXES`; the check is the one narrow `OPERATOR_WRITE_PATTERNS` entry). The windows (design: 13:30-16:30 and
07:30-09:00) are **display and a label only** in the design ("Earlier arrivals are still listed"): do not gate recognition
by them (a pickup at 17:00 must still be caught). If they are wanted, add them as settings keys `pickup_from`, `pickup_to`,
`arrival_from`, `arrival_to` in `settings_store.py` (`KEYS` l.30, `checked_changes` l.225, times via `_parse_time`, `HH:MM`), exactly
like `late_cutoff`/`quiet_from`. They have no key today (`notes/settings.md` l.57).

## 7. What a pickup row holds, and the rule that sets its result

`events/pickup.py` tables (all new, LF, in the same database file):

```sql
CREATE TABLE IF NOT EXISTS pickup_event (
    id          TEXT PRIMARY KEY,
    at          TEXT NOT NULL,              -- the child's first sure look (UTC iso)
    local_date  TEXT NOT NULL,              -- the SITE's date (Teacher "today only" filters on this)
    camera_id   TEXT NOT NULL,
    direction   TEXT NOT NULL,              -- 'arrival' | 'pickup', from pickup_door.kind
    child_id    TEXT,                       -- NULL for an unknown adult with no child
    adult_id    TEXT,                       -- NULL for unknown adult or not sure with no adult
    result      TEXT NOT NULL,              -- authorised | notAuthorised | unknownAdult | notSure
    reason      TEXT,                       -- code: permissionEnded | notLinked | noLinks ...
    reason_date TEXT,                       -- the permission end date, when reason = permissionEnded
    child_score REAL, adult_score REAL,     -- the best scores, for the "why"
    picture     TEXT,                       -- path of the kept crop, NULL when none / expired
    checked_by  TEXT, checked_at TEXT, checked_result TEXT, checked_adult_id TEXT  -- teacher's check
);
CREATE INDEX IF NOT EXISTS idx_pickup_date ON pickup_event(local_date, at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pickup_key ON pickup_event(child_id, camera_id, at);
```

Rules (put them as one pure function, tested alone): one sure child + one adult candidate:
- adult `Staff`: skip the row (a teacher handing over is not a pickup) - owner to confirm.
- adult not linked to this child: `notAuthorised`, reason `notLinked`.
- adult linked, `valid_until` set and the site date is after it: `notAuthorised`, reason `permissionEnded` + date.
- adult linked and in date: `authorised`.
- adult face unknown (unknown-face visit paired with a sure child): `unknownAdult`, child set.
- no adult / two adults / child only sure-ish: `notSure`, `adult_id` NULL.
- an unknown face with no child in 10 s: `unknownAdult` with `child_id` NULL (scenario 2). **See problem 1 for why this
  alarms on an unenrolled child or sibling too.**

The teacher's check (N3-FR-005): `POST /pickup/{id}/check` body `{result: authorised|notAuthorised|unknownAdult, adultId?}`,
open to both roles through one `OPERATOR_WRITE_PATTERNS` entry (`^/pickup/[^/]+/check/?$`, anchored; copy the
`/stations/{id}/acknowledge` line, `auth/deps.py` l.140ff). `self._log(actor, "pickup.check", <child id>, ...)` **before**
the update. Only `notSure` rows accept a check (409 otherwise). The original `result` stays; the check is separate columns,
so the log shows both (never delete or overwrite history).

Teacher "today only" (N3-FR-006) must be enforced in the engine, not the page: `GET /pickup?date=` takes the role from the
session (`auth/deps.py` `CurrentUser`); for role `it`, ignore or 403 any `date` other than the site's today
(`LiveStore._today_str()` l.6359). Add a test in `test_authorisation.py` style.

## 8. Alerts, attention items, acknowledge (copy slice 2's three-kind decision)

Settings has three separate pickup rows (`notes/settings.md` l.28-31), so use three kinds like slice 2 did for rooms.

- `alerts/events.py` (LF) l.32 `KINDS`: add `pickupUnknown`, `pickupNotAllowed`, `pickupNotSure`. Add
  `pickup_alert(kind, event_id, camera_id, at, channels=None)` copying `room_alert` (l.188): `event_key=f"pickup:{event_id}:{kind}"`,
  **no facts**: `ALLOWED_FACTS` (l.40) must not gain a child's or an adult's name (docstring: "nothing about a minor leaves the
  building"). The camera's name is already filled by the sender (`camera_name`). An email reads "A child was collected by an
  adult who is not allowed, at {camera}, {time}"; the child's name appears only inside the console.
- `alerts/catalogue.py` (LF): `PAGES` l.40 (`"pickupUnknown": "pickup"` ...), `LABELS` l.54, `TEMPLATES` (en and ar, ar is a draft until
  `ARABIC_REVIEWED`), `PUSH_TITLES` l.175, `_fields` l.237 (needs `{camera}`, `{time}` only).
- `alerts/store.py` l.114 `DEFAULT_RULES`: three rows `(kind, 1, 0, 0, None, None, None)` (in-app on, email and push off). Copy the "existing
  database gets the rule" proof from `test_alerts_station_kind.py`.
- `alerts/service.py`: `on_pickup_alert(...)` beside `on_room_alert` (l.308); `_urgent` (l.579) must include `pickupUnknown` and
  `pickupNotAllowed` (never held for quiet hours, never cut by the repeat window: "alert at once"). `_repeat_key` l.586 is skipped for urgent.
- `api/schemas.py` (CRLF): `AlertKind` l.1930, `AttentionItem.kind` Literal l.1802 (add `"pickup"`).
- `api/notes.py` (CRLF) l.124: add `attention.pickup.unknown`, `.notAllowed`, `.notSure`.
- `LiveStore.attention()` (l.4456; the `room_store` block is near l.4586; `acknowledge` is l.4618): add a block over
  `pickup_store.open_events(since=self._start_of_day())`. Item id `pickup:{event id}:{kind}`; severity CRITICAL for not allowed and
  unknown, INFO for not sure; `target="pickup"`, `title` = a camera or room name only (Home and the bell are visible to both roles;
  the child's name belongs on the Pickup page). Held items stay until a teacher's check resolves them. The generic
  `acknowledge` path works (`alerts_store.ack`), no special branch.
- Wiring: copy `_room_alert_hook` (app.py l.1727) and the `rooms_store.on_alert = ...` lines at l.659-661.
- Parent messages (WhatsApp): not connected. Do **not** add any send path in slice 3. Settings and the row say "parent messages are not connected yet"
  (spec scenario 5). `notes/settings.md` l.35 has the design text; the "connected" strip must be drawn only if a real channel exists.

## 9. Unknown adult: where it comes from, and the picture

Origin: a face that is >= 80 px (has an embedding, not `too_far`) whose best score against every enrolled kind is below the gallery
threshold (`Match.reason` starts "below threshold") and that holds up as 3 looks over 1.5 s. It is **not** "an adult": the engine has
no age model (slice 2 D11 "Adult or child engine: Off, no model supplied"). Say it in the page, or limit the alarm to a face paired
with a sure child (problem 1).

Keeping a crop safely (copy `events/vehicles.py` `save_pass_images` l.1215 and the gate-image retention, app.py l.1958 and l.2061):
1. `config.py` `StorageConfig` (l.790): new property `pickup_images_dir` = `clips_dir / "pickup"` (same reason as `gate_images_dir`: the sweep
   deletes by age inside one folder and never touches files an operator put there).
2. Crop only the face box (padded ~0.25 like `box.crop(image, pad=0.25)`), **never the whole frame** (other children may be in shot).
3. Encode with `cv2.imencode` and write with `Path.write_bytes` (not `cv2.imwrite`, which fails silently on a non-ASCII Windows path). File name ASCII:
   `{camera}-{yyyymmdd-hhmmss}-{short uuid}.jpg`, never a name.
4. **Never raise**: a full disk costs the picture, never the row.
5. Store the path in `pickup_event.picture`. No embedding of an unknown face is kept.
6. Serve: `GET /pickup/{id}/picture` (both roles, bearer session; Teacher only today's rows; check the path is inside `pickup_images_dir`;
   404 text "The picture has passed its retention and been deleted. The row is kept."), `FileResponse(..., headers={"Cache-Control": "no-store"})`.
   Copy `vehicle_snapshot` (app.py l.5209).
7. Retention: `PickupStore.expire(older_than)` unlinks files, sets `picture = NULL`, **keeps rows** (same as `VehicleStore.expire` l.1088). Run it at start
   (like app.py l.1958), hourly from a `last_sweep` timer in the worker's save callback (app.py l.2061), and on a list read (like `_expire_weapon_clips`
   live.py l.3168). The number of days is a Settings key: `unknown_picture_days` in `settings_store.KEYS` (l.30), choices `(7, 14, 30, 60, 90)`
   (a new tuple like `CLIP_DAYS`, l.43), default 30, a module global read by the sweep like `clip_days()` (l.104-109) so a save takes effect without a
   restart. Surface it on `SchoolProfile`/`SiteSettingsPatch` next to `clip_retention_days` (`schemas.py` l.1884, l.1915; `live.py` l.6273-6317).
   Do **not** reuse `clip_retention_days` (also 30 by default but a different promise; the spec says "retention set in Settings").
8. Existing prune pattern for rows (not used here): `AppearanceStore.prune(keep_days=14)` (`events/appearance.py` l.246) deletes rows by `local_date`.
   `grep prune(` finds **no caller** for it in the engine, so it is a method, not a running sweep: do not assume appearance rows are pruned.

## 10. Where recognitions are stored today, and the "last seen" interplay

- `events/sightings.py`: `Sighting(person_id, camera_id, seen_at, confidence, match_kind, model, runner_up)`. `SightingStore.record(sighting, force)` debounces
  60 s per (person, camera). It feeds the register, `last_seen()` (People "last seen") and `history`. The recogniser writes it; the pickup worker should **not**
  write sightings for children or adults (they are not attendance, and N3-FR-003 limits where a child is read). Pickup rows are the record.
- Consequence: People's "last seen / Today" columns for children and adults would stay empty. Either show "Last pickup" from `pickup_event`, or leave the
  columns out for them. Do not synthesise a sighting.
- `LiveStore._roll_on` (l.6362) puts every enrolled person with a photo on the register as "expected" (Staff, Student and Adult alike).
  `attendance(type=...)` already filters by type (l.6597) but `groups()` (l.7537), `_attendance_counts` (l.4964, counts every group from `groups()`) and
  `_thirty_days` (l.7586) do not. Filter `_roll_on` to `Staff` for these, or the noon report and the Teams view will count children and parents as absent.

## 11. Cameras: where the per-camera setting lives (summary)

| Setting | Where | Why |
|---|---|---|
| door is `pickup` or `arrival` | `pickup_door` table in `events/pickup.py` | cameras table is not widened; one row per camera; "unset" is a real state |
| pickup/arrival time windows | `settings_store.KEYS` (optional) | nursery-wide, display and "early" label only |
| face rate | the camera's `fps` (`CameraConfig.fps`) | existing `_set_rate` |
| feature on/off | `features` list, saved by `_apply_features` | exists |
| clip link | none in slice 3 | there is no clip for a pickup; `zone_clips_dir`/`ZoneScenes` clips are zone-only. N4-FR-002 says show a clip only where one was saved: leave the "Clip" column out (spec wording), do not draw a dead link |

## 12. Wiring checklist (every place, in order)

Engine, copy `_start_rooms` and the rooms wiring (`app.py` l.342-344 defaults, l.523-530 start + `_licence_trim(..., "pickup")`, l.644-661 LiveStore args and
hooks, l.833-859 shutdown close):
1. `events/pickup.py` + `features/pickup.py` + `identity/links.py` (new, LF).
2. `identity/gallery.py`: `kinds` filter on `match`, `Match.candidate`.
3. `features/recognition.py`: pass `kinds=STAFF`.
4. `config.py` (CRLF): `pickup_images_dir`; fix the FEATURES comment.
5. `api/app.py` (CRLF): `_start_pickup`, `app.state.pickup*`, `_start_enrolment` builds `links` and passes it to `EnrolmentService`, endpoints section `# pickup` after rooms (l.3632-3760 is the rooms block), `PATCH /people/{id}`, `GET /families`, expiry at start, shutdown close.
6. `api/live.py` (CRLF): `__init__` args `pickup=`, `pickup_store=`, `links=`; the rows in section 6; `people()` (profile fields, no fake attendance); `remove_person` (section 3).
7. `api/schemas.py` (CRLF): `PersonType.ADULT`, profile on `DirectoryPerson`, `StartEnrolmentRequest.profile`, `PickupRow`, `PickupDay`, `PickupDoor`, `PickupCheck`, alert kinds, attention kind.
8. `api/store.py` (CRLF): `MockStore` stubs raising `SubsystemUnavailable` for the new methods (rule 4: no fixtures on the live path) + Protocol lines (l.205-262).
9. `auth/deps.py` (LF): `"/pickup"` in `ADMIN_WRITE_PREFIXES` (reads open to both roles); `OPERATOR_WRITE_PATTERNS` entry for `/pickup/{id}/check`. `/people` and `/enrolment` stay admin.
10. `settings_store.py`, `alerts/*` as in sections 8 and 9.
11. `api/developer.py`, `licence/state.py`: nothing (`pickup` already there).
12. Web: not in this note; the wire types are `types.ts`/`wire.ts` (CRLF), `mobile/` parity.

## 13. Tests to copy, and what to name

Fixtures (`tests/conftest.py`, LF): `authed(app, role="admin")`, `sign_in`, `user_store`, `bare_live_store`, `live_ish_store`.
A store with real data is built by hand: copy the `parts` + `app` fixtures in `tests/test_rooms_api.py` (CRLF; l.96-130) or `test_stations_endpoints.py` (LF): throwaway
`FaceGallery`, `CameraStore`, `AlertStore`, `PickupStore`, `LinksStore`, `CameraRegistry([CameraConfig.parse(...)])`, `LiveStore(config=vgconfig.load(), ...)`;
close every database before `tmp.cleanup()`. Vectors are fake: `np.ones(128)/11.3` or a seeded unit vector (`test_groups.py` `unit(seed)`), so **no real face is needed for
any test** (owner decision 4 keeps public faces out of the repo; use them only on the bench by hand).

| File to create | Copy | Tests (names) |
|---|---|---|
| `tests/test_pickup_rules.py` | `test_rooms_core.py` (pure functions + `NoBus`, `Detector`, `Pipeline` fakes) | `test_one_adult_in_date_is_authorised`, `test_an_adult_not_linked_is_not_authorised`, `test_permission_ended_names_the_date_and_the_day_itself_is_still_valid`, `test_two_adults_for_one_child_is_not_sure`, `test_a_child_with_no_adult_is_not_sure`, `test_siblings_each_get_a_row`, `test_pairing_window_is_ten_seconds_on_one_camera`, `test_staff_at_the_door_is_not_an_adult`, `test_below_the_sure_line_is_not_sure` |
| `tests/test_pickup_worker.py` | `test_stations.py` (`FakePipeline` l.390, `frame(sec)`, `run`) and `test_face_wake.py` (a `RecognitionWorker` with fakes) | `test_unmatched_face_for_three_looks_is_an_unknown_adult`, `test_one_bad_frame_is_not_an_unknown_adult`, `test_a_child_is_only_recognised_on_a_marked_door`, `test_door_with_no_kind_recognises_no_child`, `test_no_tracker_id_and_no_name_carried_between_checks`, `test_pickup_needs_no_other_feature`, `test_faces_too_far_are_never_matched` |
| `tests/test_gallery_kinds.py` | `test_faces.py` (gallery `TestMatch`, l.173 `test_two_close_candidates_produce_no_answer`) | `test_match_only_looks_inside_the_kinds_given`, `test_a_refused_match_still_names_its_best_candidate`, `test_the_staff_recogniser_never_names_a_child` |
| `tests/test_people_links.py` | `test_groups.py` `store` fixture (close the gallery before the tempdir) | `test_removing_a_child_erases_vectors_profile_and_links`, `test_removing_an_adult_leaves_the_child_with_no_adults`, `test_a_family_links_children_and_adults`, `test_valid_until_is_a_date_not_an_instant` |
| `tests/test_pickup_api.py` | `test_rooms_api.py` (`admin`/`teacher` fixtures, `audit(store)` helper) | `test_a_teacher_reads_only_today`, `test_a_manager_reads_any_date`, `test_the_check_is_audited_before_it_is_saved`, `test_only_a_not_sure_row_takes_a_check`, `test_unknown_adult_picture_is_served_then_gone_after_retention_but_the_row_stays`, `test_no_child_name_in_an_alert_message`, `test_pickup_with_no_worker_is_503_not_5xx_elsewhere`, `test_parent_message_channel_is_not_connected_and_nothing_says_sent` |
| `tests/test_pickup_alerts.py` | `test_alerts_station_kind.py` (`Courier`, `AlertService`, `drain`, `TestKind`) | `test_the_three_pickup_kinds_exist_and_default_in_app_only`, `test_an_existing_database_gets_the_rules`, `test_unknown_and_not_allowed_are_urgent`, `test_a_message_carries_no_name_and_no_picture` |
| `tests/test_enrolment.py` (add) | its `gallery`/`client` fixtures | `test_a_child_enrols_with_no_consent_step`, `test_an_adult_profile_is_saved_with_the_person`, `test_an_unknown_person_type_is_refused_with_422` |

Existing tests that **will change** with this slice (change them in the same commit): `test_nursery_slice1.py` l.204-230 (pickup note and health row);
the `parts`/`_staff_store` fixtures that put a child and a teacher in one gallery if `match(kinds=...)` changes a margin; `test_authorisation.py` (new paths);
`test_rooms_api.py` (the "child's name never appears" test stays valid). `tools/check_parity.py` for `PersonType`.

Model weights: this worktree has no `models/*.onnx`, so a test that builds a real `FacePipeline()` fails here for that reason (the second known failure), not because of
slice 3. Every test above uses fakes; keep it that way.

## 14. Problems found (needs an owner answer or a decision before building)

1. **"Unknown adult" cannot tell an adult from a child.** There is no age model. A sibling, a friend's child or a delivery person's child at the pickup door is an
   unmatched face and will alarm as "unknown adult" (spec scenario 2 has no child in it). Options: (a) alarm only when an unmatched face is paired with a sure
   child within 10 s (recommended; also gives the log a child); (b) alarm on any unmatched face (noisy, and the kept crop may be a minor's picture).
2. **A teacher needs a picture to check "not sure".** N3-FR-007 keeps a picture only for an unknown adult. A "not sure" row has no picture, so the teacher decides blind.
   If a crop is kept for not-sure rows too, it can be a child's face (30 days). Owner to choose.
3. **Children and adults in the gallery pollute attendance and Teams** unless filtered (section 10): `groups()`, the noon `_attendance_counts` and
   `_thirty_days` count every type, and `people()` computes `attendance_today` for everyone. Real regression risk, not cosmetic.
4. **The existing recogniser would name a child on the staff-entrance camera** (section 4). The `kinds` filter fixes it; it changes margin maths inside the staff
   kind, so run the slice 1 and 2 tests.
5. **"Removing a child erases face data and links" vs "audit is never deleted" and "Nothing is deleted from incident history"** (spec l.311 and N4). The audit line and the
   `removed_person` tombstone keep the child's name; the pickup rows keep a deleted child's id. Decide: keep the name (and say so), or write ids only for non-staff.
   Pickup rows: keep with a "removed child" label, or delete? (Current text of N3-FR-002 and the incident rule disagree.)
6. **Permission end date is inclusive or not?** Recommended: last valid day inclusive, compared in the site's local date (`clock.py`).
7. **Spec text is stale after decision 1:** `spec.md` l.312 ("children's faces are enrolled only with recorded consent") and acceptance scenario 4 still say consent. Fix the text.
8. **"Quiet note to the room teacher only"** (design, `not sure`): there is no teacher-to-room link in the engine, and "room teacher" has no data. In slice 3 every Teacher
   sees it. Say so in Settings.
9. **A teacher or staff member is not an "unknown adult"** (enrolled Staff are ignored at the door); an enrolled adult with no linked children is "not authorised" for any child.
10. **Latency of "alert at once"** vs the 10 s pairing window: a row is decided at <= 10 s (or when the child leaves); say the alert follows the decision. A second adult
    arriving within the window turns "authorised" into "not sure" before it is decided, which is the safe direction.
11. **Face rate:** the sure line needs 3 looks over 1.5 s; at the default 2 checks a second it needs 2.5 s in view. Door cameras need `fps >= 5` and the worker should be boosted
    while a face is in view; otherwise most passes read "not sure" and SC-005 (95 of 100) fails.
12. **`config.py` and 5 other engine files are CRLF** and `config.py` shows `-text`; edit bytes.
13. **No clip exists for a pickup**; the design's Clip column must be omitted in slice 3 (N4-FR-002).
14. **Calibrate the sure line at the real door** (`tools/calibrate_faces.py`); 0.60/0.10 were measured on enrolment stills.
