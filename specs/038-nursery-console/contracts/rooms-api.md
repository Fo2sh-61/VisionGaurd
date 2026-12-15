# Contract: Rooms (slice 2)

Wire types subclass `Wire` (snake_case in Python, camelCase on the wire, `extra="forbid"`).
Geometry is always fractions of the frame (rule 6). Times are `Instant` built with `_instant`.
Every write: `store.check(...)` → `self._log(actor, action, subject, detail)` → write → push to the
worker → return the wire object. Refusals: shape problems → 422 with a sentence; no rooms worker →
503 `SubsystemUnavailable`; unknown id → 404.

## Permissions (`auth/deps.py`, by path, never a decorator)

- `ADMIN_WRITE_PREFIXES` gets `/rooms`: every POST/PATCH/DELETE under `/rooms` is Manager only…
- …except `OPERATOR_WRITE_PATTERNS` gets `^/rooms/[^/]+/count/?$`: a Teacher may POST the
  teacher's number.
- Acknowledge uses the existing `POST /attention/{id}/ack` (both roles).
- GETs are open to both roles. No GET returns a child's name, face or picture of a face.

## Types (`api/schemas.py`)

```python
RoomState = Literal["withTeacher", "alone", "cantConfirm", "noOneSeen", "notWatched"]
RoomWhyNot = Literal["paused", "outsideHours", "cameraOffline", "featureOff", "detectorStopped", "starting"]
SizeClass = Literal["child", "adult", "unsure"]

class Range(Wire):            # inclusive, lo <= hi, both >= 0
    lo: int
    hi: int

class RulerMark(Wire):        # one standing person, as measured on the picture
    foot_y: Fraction          # feet row, fraction of frame height
    height: Fraction          # box height, fraction of frame height
    cm: int                   # that person's real height, 80..220

class Ruler(Wire):
    marks: list[RulerMark]    # exactly 2, foot rows at least 0.15 apart
    set_by: str
    set_at: Instant

class TeacherCount(Wire):     # source 1: the number a person typed
    children: int             # 0..200
    by: str
    at: Instant
    stale: bool               # true after 90 minutes

class RoomSources(Wire):
    teacher_said: TeacherCount | None          # null = nobody typed one today
    people_in_view: Range | None               # source 2; null = not measured now
    by_height: Range | None                    # source 3 (children only); null = no ruler or not measured
    by_height_note: Literal["noRuler", "rulerRefused", "fewWalking"] | None
    staff_by_face: int | None                  # source 4: staff matched in the last 60 s; null = not measured
    adults_unconfirmed: int | None             # adult-sized bodies with no staff face (never called teacher)
    agreement: Literal["agree", "differ", "oneSource", "none"]

class RoomSegment(Wire):
    state: RoomState
    start: Instant
    end: Instant | None                        # null = still open

class Room(Wire):
    id: str
    name: str
    camera_id: str
    polygon: list[Point] = Field(min_length=3)
    places: int                                 # 1..60
    target_ratio: int                           # children per teacher, 1..20
    watched: WatchedHours                       # mode working | custom
    alert_after_seconds: float                  # 0..600, default 30
    notify_in_app: bool
    notify_email: bool
    paused: bool
    pause_reason: str | None
    paused_by: str | None
    paused_at: Instant | None
    ruler: Ruler | None
    state: RoomState
    why_not: RoomWhyNot | None                  # only when state == notWatched
    since: Instant | None                       # when the current state began
    children: Range | None                      # the headline range (see "headline" below)
    sources: RoomSources
    below_target: bool                          # info only (owner, 15 Dec): room stays OK
    alone_untested: bool                        # true until the room passes SC-004 (always true in slice 2)
    open_alert_id: str | None                   # attention id while an alert is open and not acknowledged
    today: list[RoomSegment]                    # today's segments inside watched hours, oldest first
    supervised_today: float | None              # 0..1, withTeacher / (withTeacher + alone + cantConfirm); null if no such minutes

class RoomCreate(Wire):
    name: str
    camera_id: str
    polygon: list[RawPoint]
    places: int = 12
    target_ratio: int = 6
    watched: WatchedHours
    alert_after_seconds: float = 30
    notify_in_app: bool | None = None
    notify_email: bool | None = None

class RoomUpdate(Wire):        # every field optional
    name / camera_id / polygon / places / target_ratio / watched / alert_after_seconds /
    notify_in_app / notify_email: same types, | None = None

class RoomPause(Wire):
    reason: str                 # 1..200 chars, required

class RoomCountSet(Wire):
    children: int               # 0..200

class RulerSet(Wire):
    marks: list[RulerMark]      # 2 marks; [] clears the ruler

class RoomDay(Wire):            # one day of history for a room
    date: str                   # YYYY-MM-DD
    supervised: float | None
    alone_seconds: int
    alone_episodes: int
    cant_confirm_seconds: int
    not_watched_seconds: int

class RoomsSummary(Wire):       # Home
    rooms: int
    ok_now: int                 # state withTeacher (below_target still OK)
    attention_now: int          # alone or cantConfirm, not acknowledged
    alone_today_seconds: int
    alone_today_episodes: int
    alone_today_rooms: list[str]          # room names, for "both in Toddlers B"
    supervision_week: float | None        # average of the last 7 days' supervised, null if none
    supervision_days: list[RoomDay]       # building-wide, last 7 days, oldest first
```

## Endpoints (`api/app.py`, tag `rooms`)

| Method | Path | Body → Answer | Who |
|---|---|---|---|
| GET | `/rooms` | → `list[Room]` (paused and deleted-soft excluded only if deleted) | both |
| GET | `/rooms/summary` | → `RoomsSummary` | both |
| GET | `/rooms/{id}` | → `Room` | both |
| GET | `/rooms/{id}/history?days=7` | → `list[RoomDay]` (1..31 days) | both |
| GET | `/rooms/{id}/timeline?date=YYYY-MM-DD` | → `list[RoomSegment]` | both |
| POST | `/rooms` | `RoomCreate` → 201 `Room` | Manager |
| PATCH | `/rooms/{id}` | `RoomUpdate` → `Room` | Manager |
| DELETE | `/rooms/{id}` | → 204 (soft: history stays) | Manager |
| POST | `/rooms/{id}/pause` | `RoomPause` → `Room` | Manager |
| POST | `/rooms/{id}/resume` | → `Room` | Manager |
| POST | `/rooms/{id}/ruler` | `RulerSet` → `Room` (422 with a sentence if the two marks cannot make a ruler) | Manager |
| POST | `/rooms/{id}/ruler/mark` | → `RulerMark` from the camera NOW: exactly one whole standing body on the floor, else 409 with a sentence ("2 people in view", "feet not visible") | Manager |
| POST | `/rooms/{id}/count` | `RoomCountSet` → `Room` | Manager, Teacher |

The ruler's `cm` comes from the person typing it; `foot_y`/`height` from `ruler/mark`.

## Rules the engine computes (one small pure function each, each with a test)

- **Ruler** (`engine/vg/floor.py`): from 2 marks, box-height-per-cm is linear in `foot_y`. A body is
  measured only if its feet row lies within the marks' span widened by 0.10, its box is not cut by
  the frame (margin 0.01), and its aspect h/w ≥ 1.3. Refuse a ruler whose marks are < 0.15 apart or
  imply a negative or > 3x scale change.
- **Size class**: per short-lived body (nearest-feet matching between checks, never a tracker id,
  nothing kept after it leaves), use only checks where the feet moved ≥ 0.02 of the frame over ~2 s
  ("walking"). p90 of walking heights: < 125 cm child (needs ≥ 6 walking checks), ≥ 140 cm adult
  (needs ≥ 3), else unsure. Seated/still bodies are unsure.
- **People in view**: bodies with feet (or clipped centre) inside the floor; over the last 10 s,
  `Range(lo=median, hi=p90)` of per-check counts; null if fewer than 3 checks in the window.
- **By height (children)**: `lo = child`, `hi = child + unsure`, then subtract recognised staff that
  are not already among adult-sized bodies: `excess = max(0, staff - adult)`;
  `lo = max(0, lo - excess)`, `hi = max(lo, hi - excess)`.
- **Staff by face**: gated to every 5th check; faces ≥ 80 px wide inside a body box on the floor,
  matched against the whole gallery, accepted only if the match is `Staff` (any staff, owner
  15 Dec). Kept: the count of distinct staff ids seen in the last 60 s and "a staff face at time
  T". No name on any body, no crop, no embedding stored. A non-staff face is discarded at once.
- **Headline `children`**: by_height when present, else null. The page then says "children not
  measured yet" and still shows people in view and the teacher's number as their own tiles.
  Never the teacher's number (sources never correct each other), never people minus staff
  (an unrecognised adult would be counted as a child).
- **Agreement**: ranges (teacher's number as `lo=hi`, only when not stale) all overlap → `agree`;
  any pair does not overlap → `differ`; only one present → `oneSource`; none → `none`.
- **State** (R1, decided again each check, nothing carried on a body):
  `notWatched` (paused, outside watched hours, camera offline, feature off, detector stopped,
  starting) → `withTeacher` if a staff face was matched inside the floor in the last 60 s →
  `noOneSeen` if no body for 10 s → `alone` if ruler set AND ≥ 1 child-sized body AND no
  adult-sized or unsure body AND no staff face for 60 s, lasting `alert_after_seconds` → else
  `cantConfirm`.
- **Below target** (info only): `children.lo > target_ratio × max(staff_by_face, 1)` while
  `withTeacher`.
- **Alerts** (kind `room`, once per episode, audit before ack): `alone` raises a red item at once
  when the state becomes alone (the delay is in the state); `cantConfirm` lasting 5 minutes raises
  an amber item; `below_target` lasting 5 minutes raises an info item shown in the bell only. An
  episode ends after 10 s of the opposite state.
- **Segments**: every state change closes the open segment and opens a new one (`room_segment`
  table, never deleted). Engine start closes orphans at their last heartbeat.

## Overlay

`_boxes(camera_id, "rooms")` returns room boxes only: each body's box with its size class
(`child`/`adult`/`unsure`) and no `name` ever. It sits above the face-box fall-through in
`LiveStore._boxes`.

## Health

- Pipeline row `rooms`: real status from the worker (rule 8).
- Pipeline row `roomAgeEngine` ("Adult or child engine"): always `Off · no model supplied` in slice 2
  (N2-FR-010). INFO severity, never red.

## Alert kinds and attention items (shared by engine and console)

- Three alert kinds, one Settings row each: `roomAlone`, `roomUnconfirmed`, `roomRatio`
  (`alerts/events.KINDS`, `DEFAULT_RULES` in-app on / email off / push off, wire `AlertKind`,
  `DeliveryRow.kind`). The only room fact that may leave the box is the room's name.
- Attention items: `kind: "room"`, `id: "room:{roomId}:{alone|unconfirmed|ratio}:{episodeStartEpoch}"`,
  `title` = room name, `target: "rooms"`, `target_id` = room id, `note` code
  `attention.room.alone` (CRITICAL), `attention.room.unconfirmed` (WARN), `attention.room.ratio`
  (INFO). Home's list and the sidebar badge leave out `attention.room.ratio`; the bell shows all.
- Acknowledge: the existing `POST /attention/{id}/ack`; `Room.open_alert_id` is the open item's id.
