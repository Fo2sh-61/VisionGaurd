"""The wire contract.

These mirror `web/src/types.ts`, but structured. The front end's types carry
rendered prose — `time: 'Today, 6:12am'`, `meta: '7 seconds - 2 people'`,
`heading: '1,679 of 1,742 arrived'` — which is fine for a fixture and wrong for
an API. Copy changes and Arabic would need a backend deploy, and the data would
be useless to anything but this one screen.

So the split is:

    engine  ->  numbers, ISO-8601 UTC instants, enums, ids
    api.ts  ->  the sentences the pages already expect (services/format.ts)

The pages still never change. Only the seam gets a formatting layer.

Three rules carried over from docs/INTEGRATION-PLAN.md §1.1 and enforced here:

  Geometry is normalised.  Boxes and polygons are fractions of the frame,
      origin top-left. Validated 0..1 — a pixel value is a bug, not a big number.

  Time is server-authoritative.  Every event carries `tsUtc` plus the camera's
      `tzOffsetMinutes`. The UI never computes "11 min ago" from its own clock.

  Severity is a backend decision.  The engine emits `severity`; the UI maps it
      to a colour. Thresholds stay server-side and auditable, and the UI keeps
      naming its own palette.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# A fraction of the frame or the floor-plan. Never pixels.
Fraction = Annotated[float, Field(ge=0.0, le=1.0)]
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]


class Wire(BaseModel):
    """Base: camelCase on the wire, snake_case in Python, extras rejected."""

    model_config = ConfigDict(
        alias_generator=lambda s: "".join(
            w if i == 0 else w.capitalize() for i, w in enumerate(s.split("_"))
        ),
        populate_by_name=True,
        extra="forbid",
    )


# ---------------------------------------------------------------------------
# enums
# ---------------------------------------------------------------------------

class Severity(str, Enum):
    """What the engine decides. `format.ts` maps this onto the UI's `Tone`.

    info -> neutral/good, warn -> warn, critical -> bad.
    """

    INFO = "info"
    WARN = "warn"
    CRITICAL = "critical"


class SourceStatus(str, Enum):
    """Matches `SourceStatus` in types.ts exactly."""

    OK = "ok"
    DOWN = "down"
    AUTH = "auth"


class SourceType(str, Enum):
    NVR = "NVR"
    DVR = "DVR"
    IP_CAMERA = "IP camera"
    RTSP = "RTSP"
    #: A USB camera on the box itself (`webcam:N`). Added later, so the
    #: console may still send "IP camera" for one; both are accepted.
    WEBCAM = "Webcam"


class PersonType(str, Enum):
    STUDENT = "Student"
    STAFF = "Staff"
    VISITOR = "Visitor"
    #: Slice 3 (spec 038): a child, and an authorised adult. `Student` and
    #: `Visitor` rows stay readable; enrolment no longer offers them.
    CHILD = "Child"
    ADULT = "Adult"


class Role(str, Enum):
    ADMIN = "admin"
    IT = "it"


class MatchKind(str, Enum):
    """How a person was identified.

    The UI already distinguishes these — green box for a face match, blue for
    appearance — so the distinction has to survive the wire.
    """

    FACE = "face"
    APPEARANCE = "appearance"
    NONE = "none"


class ReviewVerdict(str, Enum):
    """The weapons review state machine.

    `PENDING -> CONFIRMED | DISMISSED`, and dismissed rows are retained forever.
    Collapsing these would break the product's core safety claim: nothing fans
    out until a human decides.
    """

    PENDING = "pending"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"


class BreachStatus(str, Enum):
    OPEN = "open"
    AUTHORISED = "authorised"
    RESOLVED = "resolved"


class ScheduleMode(str, Enum):
    OUTSIDE = "outside"
    INSIDE = "inside"
    ALWAYS = "always"


class AttendanceStatus(str, Enum):
    ON_TIME = "on_time"
    LATE = "late"
    ABSENT = "absent"
    #: Did not come, and a person has accounted for it. Neither here nor absent.
    EXCUSED = "excused"
    #: No record: the day was not recorded, or they were not yet enrolled.
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# primitives
# ---------------------------------------------------------------------------

class Instant(Wire):
    """A moment in time, unambiguously.

    `utc` is the truth. `tz_offset_minutes` is the camera's local offset, so the
    UI can render "6:12am" as the site experienced it without guessing at the
    viewer's timezone — a phone in another country must not relabel an event.
    """

    utc: datetime
    tz_offset_minutes: int = 0


class Note(Wire):
    """An explanation the console can say in any language.

    The engine says *what happened*; the console says it *in a language*. The
    code is the contract, the wording is not - changing an English sentence
    must never need an engine deploy, and every wording lives in
    `web/src/i18n/`.

    `code` must be declared in `notes.py`; `note()` refuses anything else and
    `engine/tests/test_notes.py` catches an unregistered one without having to
    execute the branch that emits it.

    `args` are **facts** - a camera name, a count, a number of minutes. Never a
    phrase: an English phrase smuggled through `args` is untranslatable, and if
    something needs saying it needs its own code.

    Nothing on the wire carries this yet. The fields that should are listed in
    `specs/008-arabic-console/data-model.md`; converting them is one
    coordinated change across both stores and both front ends, and it is
    deliberately not half-done.
    """

    code: str
    args: dict[str, str | int | float] = Field(default_factory=dict)


class Box(Wire):
    """A detection box in fractions of the frame, origin top-left."""

    x: Fraction
    y: Fraction
    w: Fraction
    h: Fraction
    label: str | None = None
    confidence: Confidence | None = None
    #: What this box IS, which decides how the console colours it.
    #:
    #: `"plate"` was missing here until 27 Aug and gate tiles had never once
    #: drawn a box because of it: `_plate_boxes` built one, this literal
    #: refused it, and the whole detections response raised — so a plate in
    #: view took the overlay down rather than appearing on it. The console
    #: half had been right all along (`boxColor()` has had its plate branch
    #: since the feature shipped). Widen this only with a test that ends at a
    #: validated `CameraView`; see `tests/test_vehicle_overlay.py` for why the
    #: near end of the path is not enough.
    kind: Literal["person", "weapon", "object", "face", "match", "plate"] = "person"
    match: MatchKind = MatchKind.NONE
    severity: Severity = Severity.INFO
    # The appearance identity following this body, e.g. "p7". Survives leaving
    # and re-entering a frame, and moving between cameras, which is the whole
    # point of tracking — so it has to reach the screen, not stop at the
    # database. None when the camera is not being tracked.
    track_id: str | None = None
    #: How wide this plate is, in pixels of the source frame. Plate boxes only.
    #:
    #: Display information rather than geometry, which is why it sits beside
    #: the fractions instead of replacing them. The console needs it to tell
    #: an operator whether a plate is big enough to read, and a fraction
    #: cannot answer that without the capture resolution — which the console
    #: does not have and should not have to learn.
    plate_width_px: int | None = None
    #: Rooms overlay only: how big the engine measured this body. Never a name,
    #: never an age.
    size_class: Literal["child", "adult", "unsure"] | None = None
    #: The drawn areas this body is inside right now, for the feature asked:
    #: restricted zones (feet inside, only zones being watched at this moment:
    #: a paused zone, or one outside its hours, never appears) or work stations
    #: (the ids of the stations the body is inside on this frame). `None` means
    #: this overlay does not say; an empty list means the engine looked and the
    #: body is outside every area.
    zone_ids: list[str] | None = None
    #: Face boxes only: a face the camera found but that is too small to
    #: name (under 80 px, see infer/faces.py). The console says "too far to
    #: recognise" instead of "no match", because nobody was compared with it.
    #: `None` on every other box.
    too_far: bool | None = None
    #: When this body stepped into the first of those zones, on the frame's own
    #: clock - the same clock as `CameraDetections.at`, so the console can tell
    #: "just entered" from "still inside" without trusting the viewer's clock.
    entered_at: Instant | None = None


class Point(Wire):
    x: Fraction
    y: Fraction


class ZoneOverlay(Wire):
    """A zone drawn on a frame. Polygon, not a rectangle.

    types.ts calls `CameraZone` a polygon but models it as x/y/w/h. Real zones
    are rarely rectangles, so the wire carries points and `format.ts` collapses
    them to a bounding box for today's renderer. When the UI learns polygons,
    only that helper changes.
    """

    id: str
    label: str
    polygon: list[Point] = Field(min_length=3)
    enabled: bool = True


class CameraView(Wire):
    """A camera tile.

    `offline` is deliberately separate from "no detections". The UI is required
    to say NO SIGNAL rather than show a stale frame as if it were live, so the
    engine must distinguish 'stream down' from 'stream up, nothing found'.
    """

    id: str
    name: str
    #: The named place this camera watches. What the live grid partitions by,
    #: and the same string the counting page groups on.
    area: str = ""
    offline: bool = False
    captured_at: Instant | None = None
    # Set when serving the last good frame of a dropped stream. The UI shows
    # NO SIGNAL over it; it must never be presented as current.
    stale: bool = False
    people_count: int | None = None
    boxes: list[Box] = Field(default_factory=list)
    zone: ZoneOverlay | None = None
    # Vertical position of the counting line, as a fraction of frame height.
    count_line: Fraction | None = None
    snapshot_url: str | None = None
    stream_url: str | None = None
    #: Which recognition tier this camera is in. True means faces are the
    #: point here and it runs the recogniser at full rate; false is the patrol
    #: tier. Shown on Settings and System Health, not on the Track page.
    faces: bool = False
    #: Why it is offline, so the console can say more than NO SIGNAL.
    offline_reason: Literal["down", "auth", "disabled"] | None = None
    #: Beyond the Free plan's camera places (spec 028): the picture is up and
    #: captured, but no detection runs on it. Not an offline reason.
    over_limit: bool = False


#: Every overlay a camera tile can ask for.
#:
#: **One list, in one place, and the endpoint's validation is built from it.**
#: The `feature` query parameter used to carry its own hand-written regex, and
#: `vehicles` was added to `LiveStore._boxes` without being added there - so
#: every plate-box poll was refused with a 422 before it reached the engine
#: and no gate camera ever drew a box. A feature whose overlay is rejected by
#: the front door looks exactly like a feature that found nothing.
#:
#: Adding a branch to `_boxes` means adding its name here. `test_api.py`
#: checks that, by reading `_boxes` itself.
OVERLAY_FEATURES = (
    "attendance", "track", "counting", "intrusion", "weapons", "lost",
    "vehicles", "stations", "rooms", "pickup",
)

OVERLAY_FEATURE_PATTERN = f"^({'|'.join(OVERLAY_FEATURES)})$"


# -- the camera wall (spec 027) ---------------------------------------------
#
# One read for every camera: signal, picture age, features, one reading per
# feature and a ring. **No field here can hold a name, an attendance value or
# an identity-based count** - a test walks the model to keep it that way - so
# the read is safe for an IT account by construction.

WallFeature = Literal["attendance", "counting", "vehicles", "intrusion", "stations",
                      "pickup", "rooms"]
WallSignal = Literal["ok", "down", "off"]

#: What a camera does at a door (spec 038). `exit` doors read faces only while
#: an emergency roll call runs. A pickup ROW is never `exit` (`PickupKind`).
DoorKind = Literal["arrival", "pickup", "exit"]


class WallPlate(Wire):
    """The last plate a gate camera read today. No owner name."""

    plate_display: str
    at: Instant
    status: Literal["known", "unknown", "blacklist", "expired"]


class WallReading(Wire):
    """What one feature reads on one camera right now.

    `unavailable` always carries a coded `reason`; the console words it. A
    reading the engine cannot give is never a zero (rule 4).
    """

    feature: WallFeature
    kind: Literal["count", "plate", "zone", "station", "room", "unavailable"]
    #: kind == "count": bodies in frame now (the person detector).
    count: int | None = None
    plate: WallPlate | None = None
    #: kind == "zone": a person is inside a watched zone right now.
    zone_active: bool | None = None
    #: kind == "zone": how many bodies have their feet inside.
    in_zone: int | None = None
    station_state: Literal["on", "away", "absent", "notStarted", "closed"] | None = None
    #: kind == "room": the room's state now (the worst of the camera's watched
    #: rooms) and its children range. Never a name, never a last known state.
    room_state: Literal["withTeacher", "alone", "cantConfirm", "noOneSeen"] | None = None
    room_children: "Range | None" = None
    #: kind == "room" and room_state == "withTeacher": "face" only when every
    #: room with a teacher on this camera has a staff face; "model" when any
    #: of them rests on the child/adult check alone (the weaker claim wins).
    room_teacher_by: Literal["face", "model"] | None = None
    #: kind == "room" and room_state == "cantConfirm": since when, the longest
    #: wait among those rooms. The console counts up from it.
    room_since: Instant | None = None
    #: over_limit / not_in_plan / paused: the licence (spec 028) — over the
    #: Free plan's camera places, a Pro feature on Free, or a Pro feature
    #: whose licence ended.
    reason: Literal["camera_down", "subsystem_off", "not_measured",
                    "none_today", "not_watched", "over_limit", "not_in_plan",
                    "paused"] | None = None
    #: The subsystem's own start-up error, already plain text.
    detail: str | None = None


class WallRing(Wire):
    level: Literal["amber", "red"]
    cause: Literal["unknown_plate", "zone_breach", "station_away",
                   "station_absent"]
    since: Instant | None = None


class CameraWallEntry(Wire):
    id: str
    name: str
    area: str = ""
    features: list[WallFeature] = Field(default_factory=list)
    signal: WallSignal
    #: Seconds since the last picture arrived. None = never one (or switched off).
    age_seconds: float | None = None
    last_picture_at: Instant | None = None
    #: 1 / the camera's own picture rate, so a slow camera is not called Stale.
    picture_every_seconds: float
    readings: list[WallReading] = Field(default_factory=list)
    ring: WallRing | None = None
    #: Why a camera that should be up is not (auth, down), when the engine knows.
    offline_reason: Literal["down", "auth", "disabled"] | None = None
    #: Beyond the Free plan's camera places: up, but no detection (spec 028).
    over_limit: bool = False
    #: An arrival or pickup door, or None. Read by a Teacher too, so the
    #: console can tell which cameras do pickup work. Never a name.
    door_kind: DoorKind | None = None


class CameraWall(Wire):
    cameras: list[CameraWallEntry] = Field(default_factory=list)
    #: Entries with signal "ok".
    up: int = 0
    #: Enabled entries (signal is not "off"): the same total as the top bar.
    total: int = 0
    at: Instant | None = None


class CameraDetections(Wire):
    """Everything that changes frame to frame, in one small payload.

    The enlarged view polls this ~10x a second, so it carries the boxes AND
    the headcount together rather than making the client run two timers
    against two endpoints for data from the same inference pass. Splitting
    them would also let the count and the boxes disagree by a frame.
    """

    camera_id: str
    at: Instant | None = None
    boxes: list["Box"] = Field(default_factory=list)
    # None means nothing measured this camera — not zero.
    people_count: int | None = None
    inference_ms: float | None = None


class Metric(Wire):
    """One number on a stat tile.

    `value` is a number and `unit` says what it is, so the UI can format and
    localise. types.ts has `Stat.value: string`; format.ts renders this into it.
    """

    key: str
    label: str
    value: float | None = None
    unit: Literal["count", "percent", "seconds", "ratio", "text"] = "count"
    text: str | None = None
    total: float | None = None
    severity: Severity = Severity.INFO


class Clip(Wire):
    id: str
    url: str
    thumbnail_url: str | None = None
    duration_seconds: float
    starts_at: Instant


class Recording(Wire):
    """A recording of one camera, running or finished.

    Started and stopped by a person. It records from the moment the button is
    pressed and no earlier: nothing is buffered, so the seconds before the
    press do not exist. The UI has to say that where it matters — a weapon
    detection that has already happened is not in the video.
    """

    id: str
    camera_id: str
    camera_name: str | None = None
    state: Literal["recording", "saved", "failed"]
    started_at: Instant
    stopped_at: Instant | None = None
    seconds: float = 0.0
    frames: int = 0
    #: Where it landed, for an operator to go and open. None while running,
    #: and None when it failed - a path to a file that was never written is
    #: exactly the fake save rule 4 forbids.
    file: str | None = None
    #: Why it stopped by itself, or why it failed. None after a plain stop.
    reason: str | None = None
    #: The safety limit, so the UI can say "stops itself after 10 minutes"
    #: rather than surprising somebody.
    max_seconds: float = 600.0
    #: Held by a person: nothing is written until it carries on.
    paused: bool = False


class RecordingResult(Wire):
    """What happened when the console asked to start or stop.

    A refusal travels as `ok: false` with a reason, not as an error status.
    "Recording is not available because no cameras are running" is something
    the operator needs to read next to the button they just pressed.
    """

    ok: bool
    recording: Recording | None = None
    reason: str | None = None


class PersonRef(Wire):
    """Who someone is, when we know.

    `id` is opaque and stable. The front end currently keys people by display
    name and puts names in URLs, which breaks the moment two students share one.
    The wire carries both so the UI can migrate without a flag day.
    """

    id: str | None = None
    name: str | None = None
    type: PersonType | None = None
    match: MatchKind = MatchKind.NONE
    confidence: Confidence | None = None


# ---------------------------------------------------------------------------
# intrusion — the first slice
# ---------------------------------------------------------------------------

class Schedule(Wire):
    """When a zone is restricted. The UI renders this as a sentence."""

    mode: ScheduleMode
    days: list[str] = Field(default_factory=list)
    start: str | None = None  # "08:00"
    end: str | None = None  # "16:00"


#: Built from the worker's last result, never defaulted to `clear`.
ZoneStatus = Literal["personInZone", "clear", "paused", "outsideHours",
                     "cameraOffline", "detectorStopped"]


class WatchedHours(Wire):
    """When an area is watched. Zone: always | outsideWorking | custom.
    Station: working | custom. `from`/`to` are "HH:MM", only for custom."""

    mode: Literal["always", "outsideWorking", "working", "custom"]
    from_: str | None = Field(default=None, alias="from")
    to: str | None = None


class RawPoint(Wire):
    """A point as the client drew it. Unconstrained on purpose: the server
    refuses a point outside the frame with a sentence, not a schema error."""

    x: float
    y: float


class Zone(Wire):
    """One drawn zone. Everything after `breaches_today` is additive."""

    id: str
    name: str
    camera_id: str
    #: Retired: always `{mode: "always", days: []}`, kept so the phone parses.
    schedule: Schedule
    enabled: bool
    polygon: list[Point] = Field(min_length=3)
    # Disabled zones stay in every response. The UI promises a paused zone
    # remains visible, so filtering it out server-side would be a lie.
    breaches_today: int = 0
    status: ZoneStatus | None = None
    #: People with feet inside; null unless the status is personInZone/clear.
    in_zone_now: int | None = None
    watched: WatchedHours | None = None
    alert_after_seconds: float = 0.0
    notify_in_app: bool = True
    notify_email: bool = False
    paused_by: str | None = None
    paused_at: Instant | None = None
    #: What an old schedule could not say, in plain words.
    import_note: str | None = None
    deleted_at: Instant | None = None


class ZoneCreate(Wire):
    name: str
    camera_id: str
    polygon: list[RawPoint]
    watched: WatchedHours
    alert_after_seconds: float | None = None
    #: Left out: the Settings row's value for this kind.
    notify_in_app: bool | None = None
    notify_email: bool | None = None


class ZoneUpdate(Wire):
    """Every field optional. An old client sending only `enabled` still works:
    false pauses, true resumes."""

    enabled: bool | None = None
    name: str | None = None
    camera_id: str | None = None
    polygon: list[RawPoint] | None = None
    watched: WatchedHours | None = None
    alert_after_seconds: float | None = None
    notify_in_app: bool | None = None
    notify_email: bool | None = None


# -- work stations -----------------------------------------------------------

StationState = Literal["on", "away", "absent", "notStarted", "closed", "unknown"]


class TimelineSegment(Wire):
    state: Literal["on", "away", "absent", "notWatched"]
    from_: Instant = Field(alias="from")
    to: Instant


class StationAlertRef(Wire):
    event_id: str
    at: Instant


class Station(Wire):
    id: str
    name: str
    camera_id: str
    camera_name: str
    polygon: list[Point]
    watched: WatchedHours
    assignee_id: str | None = None
    #: Only for admins: IT reads people's names nowhere (spec 022).
    assignee_name: str | None = None
    #: An assignee is set but gone from the directory.
    assignee_missing: bool = False
    limit_minutes: int
    notify_in_app: bool = True
    notify_email: bool = False
    #: noPhoto: the assignee has no face photo, so anyone present counts.
    face_check: Literal["anyone", "face", "facesTooSmall", "noPhoto"] = "anyone"
    #: Widest face measured in the last minute, if any.
    face_px: float | None = None
    #: The station was just started and nothing is confirmed yet: say
    #: "Checking", not "Away". Live, never stored.
    confirming: bool = False
    #: Seconds the station has been in `state`, measured on the engine's clock
    #: when this answer was built. The console ticks on from it between polls,
    #: so a wrong clock on the viewer's computer cannot change it.
    state_seconds: float | None = None
    state: StationState
    state_since: Instant | None = None
    unknown_reason: Literal["cameraOffline", "detectorStopped", "notRunning"] | None = None
    #: Somebody is inside and nobody matched. Live, never stored.
    present_not_recognised: bool = False
    opens_at: str | None = None
    #: null when the station log is not there to measure, never 0.
    work_seconds: float | None = None
    absent_seconds: float | None = None
    not_watched_seconds: float | None = None
    #: null until some time has been watched.
    rate: float | None = None
    timeline: list[TimelineSegment] = Field(default_factory=list)
    unacknowledged_alert: StationAlertRef | None = None
    deleted_at: Instant | None = None


class StationEvent(Wire):
    id: str
    at: Instant
    kind: Literal["atStation", "leftStation", "absenceAlert", "acknowledged"]
    limit_minutes: int | None = None
    by_who: str | None = None


class StationDetail(Station):
    events: list[StationEvent] = Field(default_factory=list)


class StationCreate(Wire):
    name: str
    camera_id: str
    polygon: list[RawPoint]
    watched: WatchedHours
    assignee_id: str | None = None
    limit_minutes: int
    notify_in_app: bool | None = None
    notify_email: bool | None = None


class StationUpdate(Wire):
    """Every field optional; `assignee_id: null` clears the assignment."""

    name: str | None = None
    camera_id: str | None = None
    polygon: list[RawPoint] | None = None
    watched: WatchedHours | None = None
    assignee_id: str | None = None
    limit_minutes: int | None = None
    notify_in_app: bool | None = None
    notify_email: bool | None = None


class FaceReach(Wire):
    """One face-detector pass on a camera's last picture: a number, never a name."""

    face_px: float | None = None
    needed: int = 80


class Breach(Wire):
    id: str
    zone_id: str
    zone_name: str
    camera_id: str
    camera_name: str
    at: Instant
    subject: PersonRef
    status: BreachStatus
    severity: Severity
    confidence: Confidence
    dwell_seconds: float
    clip: Clip | None = None
    model_version: str | None = None
    # The three below are additive with defaults, so an older client keeps
    # parsing this payload unchanged.
    #
    # Peak, not last: the final frame of every scene has nobody in it, so the
    # last count would report 0 people for every entry that has ended.
    people: int = 1
    #: none | recording | saved | replaced | failed. Only `saved` has a file,
    #: and `clip` is populated only then.
    clip_state: str = "none"
    #: Why there is no playable clip, in the operator's words. The UI shows it
    #: beside a disabled control — a button that does nothing is worse than no
    #: button, and a missing reason is how it becomes one.
    clip_reason: str | None = None
    #: Why the entry ended (`nobody`, `limit`, `switched_off`, `shutdown`,
    #: `hours`); null while it is still running. `limit` is "cut at the
    #: maximum clip length", which must not read like a person who left.
    end_reason: str | None = None


# ---------------------------------------------------------------------------
# weapons
# ---------------------------------------------------------------------------

class WeaponDetection(Wire):
    """A candidate, not a verdict.

    Nothing downstream fires on this alone — the review endpoint is the only
    thing that fans out. Dismissed rows are kept and still returned by history;
    there is deliberately no delete.
    """

    id: str
    at: Instant
    camera_id: str
    camera_name: str
    location: str
    item: str
    confidence: Confidence
    severity: Severity
    verdict: ReviewVerdict
    reviewed_by: str | None = None
    reviewed_at: Instant | None = None
    dismissal_reason: str | None = None
    box: Box | None = None
    clip: Clip | None = None
    model_version: str | None = None
    # None means the knife is still in view; the page says so rather than
    # printing a duration that is still growing as if it were final.
    ended_at: Instant | None = None
    seconds: float = 0.0
    clip_state: str = "none"
    # Why there is no video. Rendered next to the missing button, so it has
    # to be a sentence that explains itself with nothing around it.
    clip_reason: str | None = None
    end_reason: str | None = None


class WeaponReview(Wire):
    verdict: Literal[ReviewVerdict.CONFIRMED, ReviewVerdict.DISMISSED]
    # Optional because the live engine records the signed-in account and
    # ignores whatever the body claims — a caller cannot review as somebody
    # else. the old fixture store read it; it stays for older callers.
    actor: str | None = None
    reason: str | None = None


# ---------------------------------------------------------------------------
# attendance
# ---------------------------------------------------------------------------

class AttendanceRecord(Wire):
    person: PersonRef
    status: AttendanceStatus
    seen_at: Instant | None = None
    camera_id: str | None = None
    location: str | None = None
    minutes_late: int | None = None
    #: The specific group they are filed in, if any. Not "Everyone".
    group: str | None = None
    #: Their last sighting that day, which may be long after the arrival.
    last_seen_at: Instant | None = None


class ExcuseRequest(Wire):
    """Mark one person excused for one day. The actor is the session, not the body."""

    person_id: str
    date: str  # ISO date
    #: Optional, up to 200 characters. Goes into the audit entry; no table.
    reason: str | None = Field(default=None, max_length=200)


class AttendanceDay(Wire):
    """One past day for one person. The row `AttendanceRecord` is for a group.

    Carries `minutes_late` for the same reason the group row does: "Late" on
    its own is a different conversation with a parent than "Late by four
    minutes".
    """

    date: str  # ISO date, "2026-07-29"
    status: AttendanceStatus
    seen_at: Instant | None = None
    location: str | None = None
    minutes_late: int | None = None


class AttendanceResult(Wire):
    mode: Literal["group", "person"]
    date: str
    subject: str
    expected: int
    present: int
    late: int
    #: Did not come and nobody has accounted for it. Excludes `excused`.
    absent: int
    metrics: list[Metric] = Field(default_factory=list)
    records: list[AttendanceRecord] = Field(default_factory=list)
    days: list[AttendanceDay] = Field(default_factory=list)
    #: Group mode: the doorway cameras only, offline ones kept.
    cameras: list[CameraView] = Field(default_factory=list)
    #: `expected = present + absent + excused`.
    excused: int = 0
    #: False for a past day nothing was recorded on. Its zeroes are not figures.
    recorded: bool = True
    #: Cameras that identify people but are not doorways. They add arrivals the
    #: strip does not show, and the page says so.
    recognition_elsewhere: int = 0


class TimesheetDay(Wire):
    """One working day for one person on a timesheet.

    `not_recorded` is a day nothing was watching, or one the person was not yet
    on the register for. It is never read as absent (rule 4).
    """

    date: str
    status: Literal["onTime", "late", "absent", "excused", "notRecorded"]
    first_seen: Instant | None = None
    last_seen: Instant | None = None


class TimesheetPerson(Wire):
    person_id: str
    name: str
    group: str
    days: list[TimesheetDay] = Field(default_factory=list)
    #: First to last time the face was seen each day, summed, one decimal. Not
    #: hours worked.
    seen_hours: float = 0.0
    late: int = 0
    absent: int = 0
    excused: int = 0


class Timesheet(Wire):
    """`GET /attendance/timesheet`. Built from each working day's register."""

    # `from` is a keyword: the wire name is set by the alias.
    from_: str = Field(alias="from")
    to: str
    working_days: list[str] = Field(default_factory=list)
    people: list[TimesheetPerson] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# counting
# ---------------------------------------------------------------------------

class CountBarPart(Wire):
    """One area's share of a bar.

    The bar used to be a single number with nothing saying which place it
    counted, which made "320 at 9:00" unreadable on a site with six areas.
    """

    name: str
    value: int
    live: bool = False


class CountBar(Wire):
    """`value` is the count. The UI derives bar height itself.

    types.ts carries a precomputed `pct` relative to the tallest bar; that is a
    rendering concern and does not belong on the wire.
    """

    label: str
    value: int
    at: Instant | None = None
    # Per-area split of this bucket. Empty when nothing was recorded.
    parts: list[CountBarPart] = Field(default_factory=list)


class CountArea(Wire):
    """One area on the campus plan. Geometry normalised, like everything else."""

    id: str
    name: str
    count: int
    capacity: int
    x: Fraction
    y: Fraction
    w: Fraction
    h: Fraction
    severity: Severity
    # Whether a camera actually measured this, or it is a demo figure. DEV_PLAN
    # 4.6: a page mixing real and invented numbers with nothing to tell them
    # apart is the exact failure that made the console untrustworthy before.
    live: bool = False


class CountResult(Wire):
    place: str
    count: int
    capacity: int | None = None
    measured_at: Instant
    # Counting dedups across overlapping cameras. Saying so lets the UI keep its
    # "a person between two cameras is counted once" promise honestly.
    deduplicated: bool = True
    metrics: list[Metric] = Field(default_factory=list)
    bars: list[CountBar] = Field(default_factory=list)
    bars_title: str | None = None
    areas: list[CountArea] = Field(default_factory=list)
    cameras: list[CameraView] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# a job that runs and finishes
# ---------------------------------------------------------------------------

class SearchJob(Wire):
    """POST returns one of these; the console polls until it leaves `running`.

    `stopped` is a finished search that was cut short by hand or replaced by
    a newer one. It keeps its hits — stopping does not throw them away.
    """

    id: str
    state: Literal["queued", "running", "done", "stopped", "failed"]
    progress: Annotated[float, Field(ge=0.0, le=1.0)] = 0.0
    submitted_at: Instant
    clips_searched: int = 0
    clips_total: int = 0
    error: str | None = None


# ---------------------------------------------------------------------------
# track a person
# ---------------------------------------------------------------------------

class TrackQuery(Wire):
    person_id: str | None = None
    who: str | None = None
    date: str
    start: str | None = None  # "07:30"
    end: str | None = None


class TrackStop(Wire):
    at: Instant
    until: Instant | None = None
    camera_id: str
    camera_name: str
    place: str
    match: MatchKind
    confidence: Confidence
    clip: Clip | None = None


class NameSource(str, Enum):
    """Which cameras in this result were able to put a name on a body.

    A FACT, not a sentence - the console builds the wording, in whichever
    language it is showing. The engine only knows which cameras were running
    a recogniser.

    ALL       every enabled camera could name somebody: the identity tier at
              the doorways, and the patrol tier everywhere else.
    IDENTITY  only the `faces: true` / attendance cameras. Patrol is off, so
              a corridor sighting is a body without a name.

    This exists because switching patrol off makes a path quietly THINNER -
    the same person, fewer named stops - and a result that is quietly thinner
    is indistinguishable from a person who genuinely was not seen. Saying
    which is which is the difference between an honest answer and a wrong one.
    """

    ALL = "all"
    IDENTITY = "identity"


class TrackResult(Wire):
    subject: PersonRef
    date: str
    # The audit row is written BEFORE this result is returned. If the write
    # fails the search fails — the UI promises every search is recorded, and
    # that promise is only worth anything if it is ordered this way.
    audit_id: str
    sightings: int
    first_seen: Instant | None = None
    last_seen: Instant | None = None
    metrics: list[Metric] = Field(default_factory=list)
    path: list[TrackStop] = Field(default_factory=list)
    cameras: list[CameraView] = Field(default_factory=list)
    #: Which cameras could name somebody while this path was built. IDENTITY
    #: means patrol was off and corridor stops carry no name - the console
    #: must say so rather than let a thinner answer read as a fuller one.
    names_from: NameSource = NameSource.ALL


# ---------------------------------------------------------------------------
# system health
# ---------------------------------------------------------------------------

class Recorder(Wire):
    id: str
    name: str
    cameras: int
    online: bool
    ip: str | None = None


class WorkerLoad(Wire):
    """What one feature worker is actually costing, right now.

    Every number here is a counter that was already being kept and never
    shown. `frames_processed` and `last_inference_ms` come off the worker,
    the queue figures and `frames_dropped` off its frame-bus subscription.

    There is deliberately **no per-worker processor share**. Feature workers
    are threads inside one process and the operating system attributes CPU to
    the process, not the thread - so a per-worker percentage would be a
    number this engine made up. The process figure sits on `SystemHealth`
    instead, and what identifies the expensive worker here is its inference
    time, its queue and its drops, which are all real.
    """

    #: The worker's own name - "recognition", "people", "weapons".
    name: str
    cameras: int
    frames_processed: int
    last_inference_ms: float
    queue_depth: int
    queue_max: int
    #: Frames the bus discarded because this worker was still busy. Non-zero
    #: with a full queue is what "behind" means.
    frames_dropped: int
    #: Behind, not merely busy. Omitted rather than guessed when a counter
    #: cannot be read - false would read as "keeping up", which is a claim.
    behind: bool | None = None


class PipelineStage(Wire):
    """A running piece of the engine, plus honest degradation.

    A model being unloaded or a recorder refusing a password are states the UI
    already renders. They arrive as payload, never as an HTTP 500.
    """

    key: str
    name: str
    detail: str
    healthy: bool
    severity: Severity
    #: False on every stage: no endpoint restarts anything. When it was true,
    #: System Health drew a Restart button that did nothing.
    restartable: bool = False
    model_version: str | None = None
    #: Only the workers stage fills this. Empty everywhere else.
    workers: list[WorkerLoad] = Field(default_factory=list)


class DataState(str, Enum):
    """Where a page's data came from. There is no fourth answer.

    The distinction the UI has to draw is not "good/bad", it is "believe this
    or do not". LIVE is measured. UNAVAILABLE is an honest refusal and always
    carries a reason. There is no invented-data state: VG serves no fixtures.
    """

    LIVE = "live"
    UNAVAILABLE = "unavailable"


class Capability(Wire):
    """One thing the console can show, and whether it currently can.

    This is the list the screen checks before it renders a number. It exists
    because a page cannot tell an empty register from a broken one, and
    guessing wrong in either direction misleads an operator: invented rows
    read as fact, and a real empty day reads as a fault.
    """

    #: Matches the store method that serves it — "attendance", "track".
    key: str
    #: What an operator calls it, not what the code calls it.
    name: str
    state: DataState
    #: Why, in the operator's words. Required when UNAVAILABLE, and absent
    #: when LIVE — an explanation attached to a working feature reads as a
    #: fault report.
    reason: str | None = None


class CapacityRow(Wire):
    """What one running worker asks of the machine, every second.

    Arithmetic, not an observation: `frames_per_second` x `ms_per_frame`.
    Both halves are honest on their own - the rate is the one the loop
    actually uses, and the cost is what the last frame took on this machine -
    but their product is a projection and the page says so.

    `measured` is the whole point of this row existing rather than a constant
    somewhere. True means `ms_per_frame` was timed here, by this worker, on
    this hardware. False means it is a figure carried in from an earlier run
    because this worker has not analysed a frame yet, and a reader deciding
    whether to add a camera needs to know which of the two they are reading.
    """

    #: The worker's own name - "people", "recognition", "weapons".
    name: str
    #: Which pool this is charged to: "gpu", "cpu", or absent when the worker
    #: could not say. An unplaced worker is listed and left out of both
    #: totals rather than guessed into one of them.
    pool: str | None = None
    #: The raw string the model reported - "cuda:0", "cpu". Kept beside the
    #: pool so the page can show what it was actually told.
    device: str | None = None
    cameras: int
    #: Frames a second this worker is asked for: the SUM of its cameras' own
    #: rates, so two cameras at 2/sec beside one at 5 is 9, not 3.
    #: Absent for a worker whose rate nothing fixes - see `on_demand`.
    frames_per_second: float | None = None
    ms_per_frame: float
    measured: bool
    #: `frames_per_second` x `ms_per_frame`. Absent whenever either half is.
    ms_per_second: float | None = None
    #: Runs only while somebody is looking at the tile. Its idle cost is zero
    #: and its watched cost is not fixed by any setting, so it contributes
    #: nothing to the totals and is shown as the exception it is.
    on_demand: bool = False
    #: The one person detection that counting, intrusion, track and knife
    #: detection all read. It runs once per frame however many of them want
    #: it, so it is costed ONCE, here, and every worker's own row has it
    #: subtracted. Before this row existed each of those workers reported
    #: the pass as its own time - including the time spent waiting for
    #: another worker to finish it - and the page added them up.
    shared: bool = False
    #: MEASURED. Milliseconds this worker really spent, per second, over the
    #: last `Capacity.window_seconds` - and the frames it got through. This
    #: is the reading; `ms_per_second` above is the projection it is checked
    #: against. Zero here is a true statement: it did nothing in the window.
    busy_ms_per_second: float = 0.0
    analysed_per_second: float = 0.0


class Capacity(Wire):
    """How full this machine is, as arithmetic over what is configured.

    Two budgets, never one number. The GPU supplies 1000 ms of work every
    second and the processor supplies `cores` x 1000, and face recognition -
    which is OpenCV and has no CUDA path - genuinely does not compete with
    the person detector for the same milliseconds. Adding them would produce
    a percentage of nothing.

    This is a **projection**: what the current configuration asks for, not a
    reading of what the machine is doing. The measured figure for that is
    `SystemHealth.gpu_percent` beside it, and `WorkerLoad.behind` is what
    says the engine has actually fallen behind. A projection is what lets
    somebody see the wall before they hit it; it is not evidence they have.
    """

    gpu_ms_per_second: float
    #: One second of GPU per second of wall clock.
    gpu_budget_ms: float = 1000.0
    cpu_ms_per_second: float
    #: `cores` x 1000. An 8-core box supplies 8000 ms of work every second.
    cpu_budget_ms: float
    cores: int
    #: Milliseconds a second belonging to workers that did not say which pool
    #: they run on. Carried separately so it is never silently added to
    #: either budget, and so the page can name it.
    unplaced_ms_per_second: float = 0.0
    #: True when every row's cost was timed on this machine. False means at
    #: least one is carried in, and the page says which.
    all_measured: bool = True
    #: MEASURED totals: what this engine's workers really spent, per second,
    #: over the last `window_seconds`, per pool. The bars on the page are
    #: drawn from the driver's own utilisation figures (`SystemHealth.
    #: gpu_percent`, `cpu_machine_percent`); these say how much of that is
    #: this engine. `*_ms_per_second` above remain the projection.
    gpu_busy_ms_per_second: float = 0.0
    cpu_busy_ms_per_second: float = 0.0
    unplaced_busy_ms_per_second: float = 0.0
    window_seconds: float = 5.0
    rows: list[CapacityRow] = Field(default_factory=list)


class RemoteHealth(Wire):
    """Remote access through the relay, as System Health shows it (spec 020).

    `not_connected` always carries its reason; `checked_at` is when the
    engine last tried its own public address. Traffic is the relay's rolling
    24 hours against the site's budget, in bytes.
    """

    state: Literal["not_set_up", "connected", "not_connected"]
    reason: str | None = None
    checked_at: Instant | None = None
    bytes_today: int = 0
    budget_bytes: int = 0


class WebsiteLinkStatus(Wire):
    """The link to the website directory (spec 033): the "Website link" row of
    System Health and the answer of `/remote/website`. Never carries the secret.

    `connected` = the last report was accepted. `cannot_reach` = the network or
    the directory failed, with `since` and `reason`. `rejected` = the directory
    no longer accepts this link code. `not_set` = no code was ever pasted.
    """

    state: Literal["not_set", "connected", "cannot_reach", "rejected"]
    directory: str | None = None
    last_ok_at: Instant | None = None
    since: Instant | None = None
    reason: str | None = None


class WebsiteLinkRequest(Wire):
    code: str = Field(max_length=4096)


class WebsiteStartRequest(Wire):
    """`POST /auth/website/start` (spec 047): this tab's own id, and the page to come back to."""

    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    back: str = Field(max_length=200)


class WebsiteTicketRequest(Wire):
    #: A spec 033 ticket (`vgl1.` links) or a spec 035 access token (`vgs1.`
    #: links); the box picks the checker by the link it holds.
    ticket: str | None = Field(default=None, max_length=2048)
    token: str | None = Field(default=None, max_length=8192)

    @model_validator(mode="after")
    def _one_of(self):
        if (self.ticket is None) == (self.token is None):
            raise ValueError("send a ticket or a token, not both and not neither")
        return self


class SystemHealth(Wire):
    cameras_online: int
    #: Cameras that are switched ON. A camera an operator has disabled is
    #: not here and not offline: it is off, on purpose, and the page says so
    #: through `cameras_disabled` instead of counting it as a fault.
    cameras_total: int
    cameras_disabled: int = 0
    recorders_online: int
    recorders_total: int
    severity: Severity
    #: How busy the graphics card is right now, whole-device, from the
    #: driver (NVML). A measurement, not a projection - it is what the
    #: capacity card's GPU bar is checked against. None when there is no
    #: NVIDIA driver to ask; never 0, which would read as idle.
    gpu_percent: float | None = None
    #: Graphics memory in use / fitted, whole device, from the driver.
    gpu_memory_used_mb: float | None = None
    gpu_memory_total_mb: float | None = None
    #: The machine's memory in use / fitted, whole numbers of MB, from the
    #: operating system. On a board where the processor and the graphics
    #: chip share one memory (the Jetson) this is the only memory figure
    #: there is, and the page says it is shared. None when it cannot be read.
    memory_used_mb: int | None = None
    memory_total_mb: int | None = None
    #: This process's share of one second of processor time (can exceed
    #: 100 on a multi-core machine - it is a sum over cores).
    cpu_percent: float | None = None
    #: The whole machine, 0-100, every program. What the CPU bar draws.
    cpu_machine_percent: float | None = None
    storage_percent: float | None = None
    uptime_seconds: float | None = None
    metrics: list[Metric] = Field(default_factory=list)
    #: What the configuration asks of this machine. Absent rather than empty
    #: when nothing is running: "no workers" and "workers costing nothing"
    #: are different answers and zero would read as the second.
    capacity: Capacity | None = None
    recorders: list[Recorder] = Field(default_factory=list)
    pipeline: list[PipelineStage] = Field(default_factory=list)
    cameras: list[CameraView] = Field(default_factory=list)
    #: Remote access through the relay (spec 020). None on an engine whose
    #: store does not fill it; the route adds it.
    remote: RemoteHealth | None = None
    #: The link to the website directory (spec 033). None only when the route
    #: could not read it, which the console says rather than hides.
    website: WebsiteLinkStatus | None = None
    #: Where this engine runs: "jetson" or "pc". None only when it cannot be
    #: told - the console then says "not stated".
    engine_host: Literal["jetson", "pc"] | None = None


# ---------------------------------------------------------------------------
# camera onboarding
#
# `connectDvr()` and `testConnection()` currently take no arguments — the host
# and credentials the operator types never leave the component. These request
# bodies are the fix, and they are why those two signatures have to change.
# ---------------------------------------------------------------------------

class CameraSource(Wire):
    id: str
    name: str
    type: SourceType
    #: The source string with any password masked. **Never the raw one** —
    #: `CameraConfig.redacted_source()` is the only way this is built.
    ip: str
    channels: int
    status: SourceStatus
    area: str | None = None
    last_error: str | None = None
    #: What this camera is watched for, and the settings those features need.
    #: All of it used to be invisible to the console, so a camera could be
    #: listed without any way to see or change what it was actually doing.
    features: list[str] = Field(default_factory=list)
    faces: bool = False
    enabled: bool = True
    gate: int | None = None
    direction: str | None = None
    fps: float = 5.0
    rotate: int = 0
    #: Seeded by engine.yaml rather than added here. Derived, not stored: a
    #: camera is `from_config` when it has no row in the runtime roster. The
    #: console needs it to say what editing this camera means, because an edit
    #: writes a stored row that shadows the file from then on.
    from_config: bool = False
    #: Beyond the Free plan's camera places: up, but no detection (spec 028).
    over_limit: bool = False
    #: An arrival door or a pickup door (spec 038, slice 3); None when the
    #: camera has not been given one, and then it does no pickup work.
    door_kind: DoorKind | None = None
    #: Set only in the answer to adding a camera: which chosen features are not
    #: running, and why (empty start: the first camera on a new box). A listing
    #: sends an empty list.
    feature_notes: list[FeatureNote] = Field(default_factory=list)


class AddCameraRequest(Wire):
    """Add a camera from the console.

    `source` is the same vocabulary engine.yaml uses — `rtsp://…`, `webcam:0`,
    or a file path — so what an operator types is exactly what a config file
    would contain. No second dialect to learn or translate.
    """

    name: str = Field(min_length=1, max_length=120)
    source: str = Field(min_length=1)
    id: str | None = None
    kind: SourceType = SourceType.RTSP
    area: str = "Unassigned"
    fps: float = Field(default=5.0, gt=0, le=60)
    # What this camera is watched for. Each feature loads models, so an empty
    # list means the camera streams but nothing analyses it — a valid choice.
    features: list[str] = Field(default_factory=lambda: ["counting"])
    rotate: int = 0
    username: str | None = None
    password: str | None = None
    #: The identity tier: people pass close enough here to be recognised. A
    #: camera can carry `attendance` without this — that combination is legal
    #: and is what the patrol tier is for.
    faces: bool = False
    #: Which gate this camera watches and which way it looks. `CameraConfig`
    #: refuses both half-states (a gate with no `vehicles`, `vehicles` with no
    #: gate) and refuses `direction: both` outright.
    gate: int | None = None
    direction: str | None = None
    #: Where somebody can walk to from here. Only ever a hint for the archive.
    neighbours: list[str] = Field(default_factory=list)


class FeatureNote(Wire):
    """One chosen feature, and whether it is actually running.

    Rule 8 says a subsystem that fails to start must say so in the UI. This
    carries that to the moment of *assignment*, which is when an operator can
    still do something about it: a camera set to check for knives on an engine
    whose knife model did not load is added, and told.
    """

    feature: str
    running: bool
    #: The subsystem's own startup error. Absent when it is running.
    reason: str | None = None


class AddCameraOutcome(Wire):
    """What happened to one camera in a bulk add.

    A refused camera is payload, never a status code: sixteen channels where
    the fourth has a duplicate id must still add the other fifteen and say so.
    """

    #: Position in the submitted list, so the console can line outcomes up
    #: with the rows the operator ticked.
    index: int
    ok: bool
    id: str | None = None
    #: Redacted, like every other source string that crosses this boundary.
    source: str = ""
    error: str | None = None


class BulkAddRequest(Wire):
    cameras: list[AddCameraRequest] = Field(min_length=1, max_length=500)


class EditCameraRequest(Wire):
    """Change one camera. Every field is optional; absent means leave alone.

    `None` is therefore ambiguous for the two nullable fields — `gate` and
    `direction` — so clearing a gate is done by sending `features` without
    `vehicles`, which `CameraConfig.parse` already refuses to half-apply.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    source: str | None = None
    area: str | None = None
    fps: float | None = Field(default=None, gt=0, le=60)
    rotate: int | None = None
    features: list[str] | None = None
    faces: bool | None = None
    gate: int | None = None
    direction: str | None = None
    neighbours: list[str] | None = None
    enabled: bool | None = None
    username: str | None = None
    password: str | None = None


class EditCameraResult(Wire):
    camera: CameraSource
    #: This camera came from engine.yaml and now has a stored row shadowing
    #: it. The console turns this into the sentence about what happens the
    #: next time the config file changes.
    shadows_config: bool = False
    #: The stream was reopened. False for a features-or-name edit — reopening
    #: an RTSP stream to add a tickbox is a visible stutter for nothing.
    restarted: bool = False
    feature_notes: list[FeatureNote] = Field(default_factory=list)


class FoundDevice(Wire):
    name: str
    ip: str
    channels: int
    type: SourceType = SourceType.IP_CAMERA
    duplicate: bool = False
    added: bool = False


class DvrConnectRequest(Wire):
    """Ask a recorder which of its channels actually have a camera on them.

    `template` exists because every recorder spells its stream URLs
    differently, and `archive.playback_url` in engine.yaml already solves the
    same problem the same way. A template rather than code means a new brand
    is a form field, not a release.
    """

    host: str
    port: int = 554
    username: str
    password: str
    type: SourceType = SourceType.DVR
    name: str | None = None
    area: str | None = None
    #: Must contain `{channel}`. `{host}` and `{port}` are also substituted.
    template: str = Field(min_length=1)
    #: The channel ids to try. Not a count: recorders number channels in
    #: their own ways, and inventing `1..16` is how the fixture lied.
    channels: list[str] = Field(min_length=1, max_length=64)
    #: Seconds for the WHOLE probe, not per channel. Sixteen channels at an
    #: 8s open timeout would be over two minutes serially, so the probe runs
    #: several at a time and stops when this runs out.
    budget: float = Field(default=20.0, gt=0, le=120)

    @field_validator("template")
    @classmethod
    def _must_address_a_channel(cls, value: str) -> str:
        """Without `{channel}` every channel would probe the same URL.

        Refused here rather than in the store so it comes back as a 422 with
        the reason, next to the field the operator typed it into.
        """
        if "{channel}" not in value:
            raise ValueError(
                "template must contain {channel} - it is what tells one "
                "channel from another")
        return value


class DvrChannel(Wire):
    """One channel, and what actually happened when it was opened.

    Every field below is measured. Nothing here may be produced by the engine
    itself — that is exactly what the fixture did, and it reported sixteen
    channels at 704x576 from recorders that were switched off.
    """

    channel: str
    name: str
    enabled: bool = True
    #: Real, read off the frame that arrived. `None` when none did.
    resolution: str | None = None
    #: The URL this channel would use, **redacted**.
    source: str = ""
    #: False means the budget ran out before this one was tried. A different
    #: answer from "we asked and nothing came back", and the console must
    #: render it differently.
    checked: bool = True
    status: SourceStatus = SourceStatus.DOWN
    latency_ms: float | None = None
    #: The probe's own reason, exactly as `test_connection` returns it.
    error: str | None = None


class DvrConnectResult(Wire):
    #: Did anything at all answer. False with a reason is the honest result
    #: for a recorder that is switched off, and it carries no channels.
    reachable: bool = False
    reason: str | None = None
    #: How many channels were actually tried, against how many were asked for.
    checked: int = 0
    channels: list[DvrChannel] = Field(default_factory=list)
    status: SourceStatus = SourceStatus.DOWN
    #: Nullable: connecting is a probe and creates nothing. Cameras appear
    #: only through `POST /sources/bulk`.
    source_id: str | None = None


class ScanResult(Wire):
    """Whether the network can be searched at all, and what was found.

    `available: false` with a reason is "we cannot look". `available: true`
    with no devices is "we looked and found nothing". Returning a bare list
    made those the same answer, and the console rendered the second sentence
    for the first situation.
    """

    available: bool = False
    reason: str | None = None
    devices: list[FoundDevice] = Field(default_factory=list)


class TestConnectionRequest(Wire):
    source: str  # rtsp:// url, webcam:0, or an existing source id
    username: str | None = None
    password: str | None = None
    timeout_seconds: float = 8.0


class TestConnectionResult(Wire):
    ok: bool
    status: SourceStatus
    camera: CameraView | None = None
    # A failure is data, not an error status code — the UI renders it.
    error: str | None = None
    latency_ms: float | None = None


# ---------------------------------------------------------------------------
# people directory
# ---------------------------------------------------------------------------

class DirectoryPerson(Wire):
    id: str
    name: str
    type: PersonType
    group: str | None = None
    detail: str | None = None
    guardian_name: str | None = None
    guardian_relation: str | None = None
    guardian_phone: str | None = None
    # Drives the UI's honest "cannot be recognised without a photo" line.
    photo_on_file: bool = False
    attendance_today: AttendanceStatus | None = None
    #: How many faces are on file. `photo_on_file` says whether the system can
    #: recognise this person at all; this says how well, and the console turns
    #: it into a sentence rather than a badge nobody could interpret.
    photos: int = 0
    #: When they were added to the directory.
    enrolled_at: Instant | None = None
    #: Their most recent sighting anywhere, and the camera's display NAME.
    #: Null means never sighted — the console says "Not seen yet" in words. A
    #: placeholder here would travel as data and be indistinguishable from a
    #: real answer once it left this boundary.
    last_seen: Instant | None = None
    last_camera: str | None = None


class GroupSummary(Wire):
    """How many are in a group, and how many of them are here.

    `here` is None when nothing is recording attendance. Zero would say the
    group is empty today, which is a different and much louder claim than
    "nobody was watching".
    """

    name: str
    people: int
    classes: int | None = None
    here: int | None = None
    #: Arrived over expected (excused days left out), over the recorded working
    #: days of the last 30. None is "no data", never 0%.
    attendance_30d: Fraction | None = None
    #: How many recorded working days that figure rests on.
    recorded_days: int = 0


class GroupDetail(Wire):
    summary: GroupSummary
    roster: list[AttendanceRecord] = Field(default_factory=list)


class AttendanceTrend(Wire):
    """One day in a person's history chart.

    `present_ratio` is binary for one person on one day — they were here or
    they were not. `status` is what separates a late morning from an on-time
    one, which the ratio alone cannot say.
    """

    date: str
    label: str
    present_ratio: Annotated[float, Field(ge=0.0, le=1.0)]
    status: AttendanceStatus = AttendanceStatus.ON_TIME


class AttendanceFlag(Wire):
    date: str
    detail: str
    kind: str
    severity: Severity


class PersonHistory(Wire):
    person: DirectoryPerson
    period_label: str
    present_days: int
    total_days: int
    metrics: list[Metric] = Field(default_factory=list)
    trend: list[AttendanceTrend] = Field(default_factory=list)
    flags: list[AttendanceFlag] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# rooms (spec 038, slice 2) - contracts/rooms-api.md
#
# A room is a floor drawn on one camera. Nothing here can hold a child's name,
# face or picture: only staff are ever recognised, and only counted.
# ---------------------------------------------------------------------------

RoomState = Literal["withTeacher", "alone", "cantConfirm", "noOneSeen", "notWatched"]
RoomWhyNot = Literal["paused", "outsideHours", "cameraOffline", "featureOff",
                     "detectorStopped", "starting"]


class Range(Wire):
    """An inclusive count range, `lo <= hi`, both at least 0."""

    lo: int
    hi: int


class RulerMark(Wire):
    """One standing person, as measured on the picture."""

    foot_y: Fraction
    height: Fraction
    cm: int


class Ruler(Wire):
    marks: list[RulerMark]
    set_by: str
    set_at: Instant


class TeacherCount(Wire):
    """Source 1: the number a person typed."""

    children: int
    by: str
    at: Instant
    stale: bool


class RoomSources(Wire):
    teacher_said: TeacherCount | None = None
    people_in_view: Range | None = None
    by_height: Range | None = None
    by_height_note: Literal["noRuler", "rulerRefused", "fewWalking"] | None = None
    staff_by_face: int | None = None
    adults_unconfirmed: int | None = None
    #: Sure adults on the floor now, by the child/adult model. None when that
    #: check is off (see `Room.adult_check_off`): unknown is not 0.
    adults_by_model: int | None = None
    agreement: Literal["agree", "differ", "oneSource", "none"] = "none"


class RoomSegment(Wire):
    state: RoomState
    start: Instant
    end: Instant | None = None


class Room(Wire):
    id: str
    name: str
    camera_id: str
    polygon: list[Point] = Field(min_length=3)
    places: int
    target_ratio: int
    watched: WatchedHours
    alert_after_seconds: float
    notify_in_app: bool
    notify_email: bool
    paused: bool
    pause_reason: str | None = None
    paused_by: str | None = None
    paused_at: Instant | None = None
    ruler: Ruler | None = None
    state: RoomState
    why_not: RoomWhyNot | None = None
    since: Instant | None = None
    children: Range | None = None
    sources: RoomSources
    below_target: bool = False
    #: Why the room is `withTeacher`: a staff face wins over the child/adult
    #: model. None in every other state.
    teacher_by: Literal["face", "model"] | None = None
    #: When `teacher_by` last changed. `since` belongs to the whole state; this
    #: one restarts when a teacher's face gives way to an adult seen by the model.
    teacher_by_since: Instant | None = None
    #: A plain-English reason when the child/adult check is not running for
    #: this room (no GPU, model missing, still starting). None when it runs.
    adult_check_off: str | None = None
    #: True until the alone rule passes a real-room test (always, in slice 2).
    alone_untested: bool = True
    open_alert_id: str | None = None
    today: list[RoomSegment] = Field(default_factory=list)
    supervised_today: float | None = None


class RoomCreate(Wire):
    name: str
    camera_id: str
    polygon: list[RawPoint]
    places: int = 12
    #: Absent: the nursery's default ratio (Settings).
    target_ratio: int | None = None
    watched: WatchedHours
    alert_after_seconds: float = 30
    notify_in_app: bool | None = None
    notify_email: bool | None = None


class RoomUpdate(Wire):
    """Every field optional."""

    name: str | None = None
    camera_id: str | None = None
    polygon: list[RawPoint] | None = None
    places: int | None = None
    target_ratio: int | None = None
    watched: WatchedHours | None = None
    alert_after_seconds: float | None = None
    notify_in_app: bool | None = None
    notify_email: bool | None = None


class RoomPause(Wire):
    reason: str


class RoomCountSet(Wire):
    children: int


class RulerSet(Wire):
    """Two marks make a ruler; an empty list clears it."""

    marks: list[RulerMark]


class RoomDay(Wire):
    date: str
    supervised: float | None = None
    alone_seconds: int = 0
    alone_episodes: int = 0
    cant_confirm_seconds: int = 0
    not_watched_seconds: int = 0


class RoomsSummary(Wire):
    rooms: int = 0
    ok_now: int = 0
    attention_now: int = 0
    alone_today_seconds: int = 0
    alone_today_episodes: int = 0
    alone_today_rooms: list[str] = Field(default_factory=list)
    supervision_week: float | None = None
    supervision_days: list[RoomDay] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# attention feed — what the WebSocket pushes
# ---------------------------------------------------------------------------

class AttentionItem(Wire):
    """One open item on Home's "Needs your attention".

    On the live engine (spec 013) `title` is the subject - a camera's name or
    a plate as displayed - `detail` is empty, and `note` says what happened as
    a code the console words, so the list reads in the operator's language.
    """

    id: str
    kind: Literal["weapon", "intrusion", "vehicles", "camera", "attendance",
                  "station", "room", "pickup", "system"]
    at: Instant
    severity: Severity
    title: str
    detail: str
    target: str
    target_id: str | None = None
    acknowledged: bool = False
    clip: Clip | None = None
    note: Note | None = None


class LiveEvent(Wire):
    """One WebSocket frame.

    Home's "Needs your attention" list and the mobile push settings both assume
    these arrive unprompted rather than on a poll.
    """

    type: Literal[
        "weapon.detected",
        "weapon.reviewed",
        "intrusion.breach",
        "camera.status",
        "count.updated",
        "system.health",
    ]
    at: Instant
    attention: AttentionItem | None = None
    breach: Breach | None = None
    weapon: WeaponDetection | None = None
    camera: CameraView | None = None
    health: SystemHealth | None = None


# ---------------------------------------------------------------------------
# users, settings, audit
# ---------------------------------------------------------------------------

class User(Wire):
    id: str
    name: str
    email: str
    role: Role
    last_active: Instant | None = None


class UserCreate(Wire):
    """`POST /users`: a manager makes an account. The role is explicit."""

    name: str
    email: str
    role: Role
    password: str


class UserRoleUpdate(Wire):
    """`PATCH /users/{id}`: the new role. Nothing else about an account changes here."""

    role: Role


class TimeWindow(Wire):
    """A part of the day, "HH:MM" to "HH:MM"."""

    from_: str = Field(alias="from")
    to: str


class SchoolProfile(Wire):
    name: str
    hours_from: str
    hours_to: str
    term_from: str
    term_to: str
    late_cutoff: str
    timezone: str
    #: Python weekday numbers (Monday = 0), ascending. Saturday to Thursday by default.
    working_days: list[int]
    #: The time zones Settings offers, IANA names. `timezone` is always among them.
    timezone_choices: list[str] = Field(default_factory=list)
    #: How long alert clips and gate pictures are kept, and the choices.
    clip_retention_days: int = 30
    clip_retention_choices: list[int] = Field(default_factory=list)
    #: The disk the clips are written to. Absent when it could not be read -
    #: never 0, which would read as an empty disk.
    disk_used_bytes: int | None = None
    disk_total_bytes: int | None = None
    #: Alert emails: quiet hours (not for restricted zones or blacklisted
    #: cars), and the same alert from one camera at most once per window.
    quiet_on: bool = False
    quiet_from: str = "22:00"
    quiet_to: str = "06:00"
    repeat_minutes: int = 15
    repeat_choices: list[int] = Field(default_factory=list)
    #: When the door cameras watch for arrivals and pickups (spec 038 slice 3).
    #: Outside its window a door camera is not analysed at all.
    arrival_window: TimeWindow | None = None
    pickup_window: TimeWindow | None = None
    #: How long an unknown face's picture is kept, and the choices.
    unknown_picture_days: int = 30
    unknown_picture_choices: list[int] = Field(default_factory=list)
    #: When the daily report is final, and when the weekly report is (on the
    #: first working day after its week). "HH:MM" (spec 038 slice 5).
    daily_report_time: str = "16:30"
    weekly_report_time: str = "08:00"
    #: Children per teacher a new room starts with.
    default_target_ratio: int = 6
    #: Which messages to parents are on (Settings > Parents).
    parent_msg_arrived: bool = True
    parent_msg_picked_up: bool = True
    parent_msg_new_at_pickup: bool = True
    parent_msg_late_pickup: bool = True
    parent_msg_not_arrived: bool = False
    parent_msg_day_summary: bool = False


class SiteSettingsUpdate(Wire):
    """`PATCH /settings/site`: only what changed. Every field is optional.

    Times are "HH:MM", dates "YYYY-MM-DD" (or "" to clear a term date). The
    engine checks them together, against what is already saved, and answers
    422 with the reason when they cannot work.
    """

    name: str | None = None
    hours_from: str | None = None
    hours_to: str | None = None
    late_cutoff: str | None = None
    term_from: str | None = None
    term_to: str | None = None
    working_days: list[int] | None = None
    timezone: str | None = None
    clip_retention_days: int | None = None
    quiet_on: bool | None = None
    quiet_from: str | None = None
    quiet_to: str | None = None
    repeat_minutes: int | None = None
    arrival_window: TimeWindow | None = None
    pickup_window: TimeWindow | None = None
    unknown_picture_days: int | None = None
    daily_report_time: str | None = None
    weekly_report_time: str | None = None
    default_target_ratio: int | None = None
    parent_msg_arrived: bool | None = None
    parent_msg_picked_up: bool | None = None
    parent_msg_new_at_pickup: bool | None = None
    parent_msg_late_pickup: bool | None = None
    parent_msg_not_arrived: bool | None = None
    parent_msg_day_summary: bool | None = None


class ParentChild(Wire):
    name: str
    room: str | None = None
    room_id: str | None = None


class Parent(Wire):
    """A mother or father linked to at least one child, for Settings > Parents."""

    id: str
    name: str
    relation: Literal["mother", "father"]
    children: list[ParentChild]
    #: The WhatsApp number, "+" and digits. Absent for a parent without one.
    number: str | None = None
    language: Literal["en", "ar"] = "en"
    receiving: bool = True


class ParentList(Wire):
    #: Parents who have a number: the list on the page.
    parents: list[Parent]
    #: Parents without one: the choices in the Add number form.
    without_number: list[Parent]


class ParentPatch(Wire):
    language: Literal["en", "ar"] | None = None
    receiving: bool | None = None


class ParentNumber(Wire):
    number: str
    language: Literal["en", "ar"] = "en"


# ---------------------------------------------------------------------------
# alert delivery (spec 013) — who is told, how, and what happened
#
# Facts and enums only; the console words every state (P11). The one place
# the engine writes sentences for people is the message itself, because there
# is no console at the far end of an email — and that never crosses this API.
# ---------------------------------------------------------------------------

AlertKind = Literal["weapon", "intrusion", "vehicles", "camera", "attendance",
                    "station", "roomAlone", "roomUnconfirmed", "roomRatio",
                    "pickupNotAllowed", "pickupNotSure", "report"]
AlertChannel = Literal["email", "push"]
AlertLanguage = Literal["en", "ar"]
DeliveryOutcome = Literal["queued", "sent", "failed", "skipped"]
DeliveryReason = Literal[
    "no_recipients", "provider_missing", "recipient_off", "engine_down_at_noon",
    "attendance_unavailable", "queue_full", "engine_stopped", "provider_refused",
    "timeout", "unreachable", "repeat",
    # Spec 020, phone notifications: the push service forgot the phone (it
    # was removed), or the phone's account is disabled.
    "device_gone", "account_disabled",
    # A person turned this kind off for their own phones (My notifications).
    "recipient_muted",
    # Spec 038, reports: the sender started after the report's time.
    "reportMissed",
]


class AlertRule(Wire):
    """One kind of alert, and the channels it goes out on.

    `in_app` is None where Home has no item for the kind (the noon report),
    so no In-app switch is offered for it. The three `vehicle_*` switches exist
    only on the vehicles rule, and decide which gate alerts count at all - on
    every channel of the row, In-app included.
    """

    kind: AlertKind
    in_app: bool | None = None
    email: bool = False
    #: A notification on every registered phone that is switched on (spec 020).
    push: bool = False
    vehicle_blacklist: bool | None = None
    vehicle_unknown: bool | None = None
    vehicle_expired: bool | None = None


class AlertRuleUpdate(Wire):
    """A partial change. A flag left out is left as it is."""

    in_app: bool | None = None
    email: bool | None = None
    push: bool | None = None
    vehicle_blacklist: bool | None = None
    vehicle_unknown: bool | None = None
    vehicle_expired: bool | None = None


class PushKey(Wire):
    """`GET /push/key`: what a phone subscribes with, or why it cannot (spec 020)."""

    available: bool
    #: The site's VAPID public key (base64url): the browser's applicationServerKey.
    public_key: str | None = None
    reason: str | None = None


class PushSubscriptionKeys(Wire):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushSubscription(Wire):
    """`POST /push/devices`: this phone's subscription, as the browser gave it."""

    endpoint: str = Field(min_length=1, max_length=2048)
    keys: PushSubscriptionKeys
    #: What the phone is called in the list, by its owner: "Pixel 8".
    label: str = Field(default="Phone", max_length=40)


class PushDevice(Wire):
    """One of my phones. `enabled` is the administrator's switch for it."""

    id: str
    label: str
    enabled: bool
    created_at: Instant
    last_sent_at: Instant | None = None
    last_error: str | None = None


class Recipient(Wire):
    """One person on one channel. They get every kind whose rule has it on."""

    id: str
    channel: AlertChannel
    destination: str
    name: str
    language: AlertLanguage
    enabled: bool
    created_at: Instant


class RecipientCreate(Wire):
    channel: AlertChannel
    destination: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=80)
    language: AlertLanguage = "en"
    enabled: bool = True


class RecipientUpdate(Wire):
    """The channel is fixed; a person moving to another channel is a new row."""

    destination: str | None = Field(default=None, min_length=1, max_length=120)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    language: AlertLanguage | None = None
    enabled: bool | None = None


class ChannelStatus(Wire):
    """Whether a channel can send, and if not, which .env names are missing.

    Names, never values: a secret must not cross this API in any form.
    """

    channel: AlertChannel
    configured: bool
    missing: list[str] = Field(default_factory=list)


class Unreached(Wire):
    """A rule has this channel on and nobody enabled receives on it."""

    kind: AlertKind
    channel: AlertChannel


class ReportStatus(Wire):
    """Why the noon report will or will not go out."""

    time: str                       # "12:00", site time
    state: Literal["scheduled", "no_term_dates", "before_term", "after_term"]
    term_from: str = ""
    term_to: str = ""


class AlertSettings(Wire):
    """Everything the Alerts part of Settings shows, in one read."""

    #: running | off (switched off in engine.yaml) | failed (did not start)
    sending: Literal["running", "off", "failed"]
    sending_error: str | None = None
    rules: list[AlertRule]
    recipients: list[Recipient]
    channels: list[ChannelStatus]
    unreached: list[Unreached] = Field(default_factory=list)
    report: ReportStatus
    #: How long a camera must show no picture before it is a message.
    camera_offline_minutes: float = 5.0
    console_url_set: bool = False
    #: False until a native speaker has read the Arabic wording; until then an
    #: Arabic recipient receives English.
    arabic_reviewed: bool = False


class DeliveryRow(Wire):
    """One attempt. `sent` means the courier accepted it - never "delivered"."""

    id: str
    at: Instant
    kind: Literal["weapon", "intrusion", "vehicles", "camera", "attendance",
                  "station", "roomAlone", "roomUnconfirmed", "roomRatio",
                  "pickupNotAllowed", "pickupNotSure", "report", "test"]
    channel: AlertChannel | None = None
    #: Which recipient, so the history can be filtered by person (spec 029).
    recipient_id: str | None = None
    recipient_name: str | None = None
    outcome: DeliveryOutcome
    reason: DeliveryReason | None = None
    #: The courier's own words, with every secret value removed.
    provider_reason: str | None = None
    provider_id: str | None = None
    attempts: int = 0


class DeliveryRecipientCount(Wire):
    id: str | None = None
    name: str | None = None
    count: int


class DeliveryLog(Wire):
    """The log, or why it cannot be read. Never a 5xx (AGENTS rule 7)."""

    available: bool
    reason: str | None = None
    rows: list[DeliveryRow] = Field(default_factory=list)
    #: Spec 029. Rows matching the filters, hidden rows excluded: the page's
    #: "N left" is this minus what it has shown, never the length of an array.
    total: int = 0
    #: For the recipient filter alone: every outcome with its count.
    outcomes: dict[str, int] = Field(default_factory=dict)
    #: For the outcome filter alone. `id` is None for rows with no recipient.
    recipients: list[DeliveryRecipientCount] = Field(default_factory=list)
    #: The engine's own retention, so the page never states a wrong number.
    keep_days: int | None = None


class DeliveryIds(Wire):
    """The ids to hide or bring back. Unknown ids are ignored, never an error."""

    ids: list[str] = Field(default_factory=list, max_length=500)


class DeliveriesDeleted(Wire):
    deleted: list[str] = Field(default_factory=list)


class DeliveriesRestored(Wire):
    restored: list[str] = Field(default_factory=list)


class AuditEntry(Wire):
    id: str
    at: Instant
    actor: str
    action: str
    subject: str | None = None
    detail: str | None = None


class RemoteLink(Wire):
    """The site link an administrator shares to pair an app (spec 020).

    `configured` false means there is nothing to share yet; `reason` says why
    in plain words. The links are not secret: without an account they open
    only the sign-in page.
    """

    configured: bool
    phone: str | None = None
    console: str | None = None
    fingerprint: str | None = None
    reason: str | None = None


class SiteInfo(Wire):
    """Everything the app chrome needs before any page loads.

    The school's name, what day it is *at the school*, and the live camera
    tally shown in the top bar. `today` is server-authoritative: a device with
    a wrong clock or in another timezone must not decide what "today" means for
    an attendance register.
    """

    name: str
    today: str  # ISO date, in the site's timezone
    timezone: str
    tz_offset_minutes: int
    cameras_online: int
    cameras_total: int
    places: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    # How long recorded clips are kept, from `storage.clip_retention_days`.
    # Site policy, so it belongs with the rest of the chrome: a page that
    # tells an operator "videos are kept for 30 days" must be reading the
    # number the engine actually deletes by, not one typed into the markup.
    clip_retention_days: int = 30


class Problem(Wire):
    """Error envelope for the cases that genuinely are errors.

    Degradation — a camera down, a model unloaded, a recorder refusing a
    password — is NOT this. Those are normal payload fields the UI renders.
    This is for malformed requests and real faults.
    """

    error: str
    detail: str | None = None
    retryable: bool = False


# ---------------------------------------------------------------------------
# enrolment
#
# The photo pixels never appear here in either direction. The browser holds its
# own thumbnails for display; the engine receives an image, embeds it, returns
# an assessment, and drops the pixels. The gallery stores vectors and never
# images — a vector cannot be turned back into a photograph, which is the
# property that limits what a leak of children's data actually exposes.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# live tracking
# ---------------------------------------------------------------------------

class TrackedIdentity(Wire):
    """One body the tracker is holding on to, right now."""

    stable_id: str
    camera_id: str
    camera_name: str
    at: Instant
    box: Box
    person_id: str | None = None
    name: str | None = None
    # FACE when a face match named this body, APPEARANCE when we are only
    # holding on to the clothing. Never merged.
    match: MatchKind = MatchKind.APPEARANCE


class LiveTracking(Wire):
    """Everything the tracker can currently see, across every tracked camera.

    One request rather than one per camera: the tracking page needs to know
    where an identity IS, and polling each camera separately would let the
    answers disagree with each other between frames.
    """

    running: bool = False
    # Why not, in the operator's words. Empty when it is running.
    reason: str | None = None
    cameras: list[str] = Field(default_factory=list)
    identities: list[TrackedIdentity] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# the path behind somebody — anchors
# ---------------------------------------------------------------------------

class PathAnchor(Wire):
    """A stop on a path, with the evidence that earned it.

    The evidence travels because the operator is entitled to ask "why do you
    believe this?" and get an answer in their own terms — "6 matches over 4
    seconds, best 0.71" — rather than being asked to trust a coloured dot.

    Deliberately no box geometry. An anchor is a place on a path, not
    something to draw over a frame.
    """

    camera_id: str
    camera_name: str
    place: str
    at: Instant
    until: Instant
    #: separate looks, not frames.
    matches: int
    score: Confidence
    face_px: int


class PathSkeleton(Wire):
    """Where somebody was, from the anchor table alone.

    Two layers, never merged, because they are answers to different questions:

      anchors     a face was recognised, well enough and often enough to
                  claim it. Evidence about IDENTITY.
      appearance  the same body was seen again. Evidence about CONTINUITY
                  only — clothing cannot tell you which person somebody is,
                  so nothing here is ever named.

    An empty `anchors` list is an answer, not a failure: it means nobody was
    identified in that window, which is different from the system being
    unable to look.
    """

    subject: PersonRef
    date: str
    # Written BEFORE this result is returned. If the write fails the search
    # fails — the promise that every search is recorded is only worth
    # anything if it is ordered this way.
    audit_id: str
    anchors: list[PathAnchor] = Field(default_factory=list)
    appearance: list[TrackStop] = Field(default_factory=list)
    #: Which cameras appear, for the tiles the page draws beside the path.
    cameras: list[CameraView] = Field(default_factory=list)
    #: Which cameras could name somebody while this path was built.
    #:
    #: IDENTITY means the patrol tier is off, so only the doorway cameras ran
    #: a recogniser and a corridor sighting is a body with no name. The page
    #: must say so: an anchor list that is short because nobody was looking
    #: reads exactly like one that is short because nobody was there.
    names_from: NameSource = NameSource.ALL

# ---------------------------------------------------------------------------
# the video behind a stop
# ---------------------------------------------------------------------------

class ChunkPoint(Wire):
    """A point inside a chunk that has already been built. Fractions, as ever."""

    job_id: str
    chunk: int
    x: Fraction
    y: Fraction


class LegRequest(Wire):
    """Fetch and process the recorded video for one stop.

    `start`/`end` rather than the `from`/`to` the operator types: `from` is a
    Python keyword, and `TrackQuery` already settled on these names.
    """

    camera_id: str
    start: datetime
    end: datetime
    #: Whose leg this is, when it came from an anchor. None for the footage
    #: browsing and stranger flows, where nobody has been identified.
    person_id: str | None = None
    #: A body clicked inside an existing chunk, for following a stranger. The
    #: result is APPEARANCE evidence and never carries a name.
    descriptor_of: ChunkPoint | None = None


class LegJob(Wire):
    """A leg being built, and the pieces of it that are ready.

    `chunk_urls` grows while the job runs. The page plays the first the moment
    it lands rather than waiting for the last, which is the difference between
    a ten-second wait and a two-minute one.
    """

    job: SearchJob
    camera_id: str
    camera_name: str
    place: str
    start: Instant
    seconds: float
    chunks_ready: int = 0
    chunks_total: int = 0
    #: Pieces of the stop the archive holds no video for. A stop starts when
    #: somebody was recognised and a recording starts when somebody pressed a
    #: button, so a gap at the front is ordinary rather than exceptional.
    chunks_missing: int = 0
    #: The archive's own words about the gap, naming what it does hold.
    gap_reason: str | None = None
    #: Same-origin, because `<video>` cannot send an Authorization header —
    #: exactly like breach clips and camera streams.
    chunk_urls: list[str] = Field(default_factory=list)
    #: The camera being warmed up for the next stop, if one is.
    next_prefetched: str | None = None
    #: How long this is expected to take, from what was measured on this
    #: machine. None when nobody has measured it — never a guess.
    estimate_seconds: float | None = None

class SweepRequest(Wire):
    """Look for somebody across several cameras and a stretch of time."""

    #: Empty for a stranger search, where nobody has a name to look for.
    person: str = ""
    start: datetime
    end: datetime
    #: Explicit cameras, or every camera in these areas. One or the other.
    camera_ids: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)


class StrangerRequest(Wire):
    """Follow the body somebody clicked in a chunk, onto other cameras.

    There is no `person` here and there cannot be one. Whatever this finds is
    evidence that the same body moved, never evidence about who it is.
    """

    point: ChunkPoint
    sweep: SweepRequest


class SweepEstimate(Wire):
    """The arithmetic, shown before anything runs.

    `allowed: false` always carries its reason in words, and the reason is
    either "that is more work than the budget" with the sum, or "nobody has
    measured this machine yet". Never a shrug, and never a number that was
    typed rather than measured.
    """

    seconds: float
    camera_hours: float
    cameras: int
    allowed: bool
    reason: str | None = None
    measured_at: Instant | None = None


class SweepHit(Wire):
    """Somebody found in recorded video, with the evidence that found them."""

    camera_id: str
    camera_name: str
    place: str
    at: Instant
    until: Instant
    matches: int
    score: Confidence
    face_px: int
    #: FACE when a face cleared the bar, APPEARANCE when only a body matched.
    #: Never merged: one says who, the other only says the same body.
    match: MatchKind = MatchKind.FACE


class SweepJob(Wire):
    job: SearchJob
    cameras: list[str] = Field(default_factory=list)
    hits: list[SweepHit] = Field(default_factory=list)
    segments_done: int = 0
    segments_total: int = 0
    #: How many of those pieces had no recorded video behind them. A sweep
    #: that examined nothing must never be read as having found nobody, so
    #: this travels and the page says it out loud.
    segments_missing: int = 0
    estimate_seconds: float | None = None

# ---------------------------------------------------------------------------
# following one person, live
# ---------------------------------------------------------------------------

class FollowRequest(Wire):
    """Where the operator clicked, in fractions of the frame.

    Fractions and never pixels: the console does not know the camera's
    resolution and must not have to guess it.
    """

    camera_id: str
    x: Fraction
    y: Fraction


class FollowRecordRequest(Wire):
    #: None means "until somebody presses stop". A number means the engine
    #: stops it itself, so a closed tab cannot leave a camera recording.
    timer_seconds: float | None = Field(default=None, ge=1.0, le=3600.0)


class TrailHop(Wire):
    """A camera the followed person crossed, and when."""

    camera_id: str
    camera_name: str
    place: str
    at: Instant


class FollowRecording(Wire):
    """The recording riding along with a follow.

    One segment per camera. Segments carry their own stop reason, because
    "the timer ran out" and "we lost them" are different things to an operator
    holding the file afterwards.
    """

    state: Literal["recording", "stopped"]
    reason: str | None = None
    #: Counts down while a timer is set. None when there is no timer, or once
    #: it has stopped.
    timer_seconds_left: float | None = None
    segments: list[Recording] = Field(default_factory=list)


class FollowView(Wire):
    """The followed body as it stands right now.

    `name` is present only after a face has been recognised well enough,
    several times, to claim it — and it is gone the moment the track is. It is
    an annotation on this body in these frames, never a binding that outlives
    them.
    """

    stable_id: str
    camera_id: str
    camera_name: str
    place: str
    since: Instant
    person_id: str | None = None
    name: str | None = None
    #: FACE once a name has been earned, APPEARANCE while the system is only
    #: holding on to the clothing. Never merged — the difference is the whole
    #: basis on which an operator decides how much to believe this.
    match: MatchKind = MatchKind.APPEARANCE
    trail: list[TrailHop] = Field(default_factory=list)
    recording: FollowRecording | None = None
    #: manual | timer | track lost. Set once, and the follow is over.
    ended_reason: str | None = None

    @property
    def ended(self) -> bool:
        return self.ended_reason is not None


# ---------------------------------------------------------------------------
# people profile and pickup (spec 038, slice 3) - contracts/pickup-api.md
#
# Facts and enums only: the console builds every sentence. A match is a yes or
# a no (`sure`), never a percent, and no message or row here carries anything
# the wire does not need about a child.
# ---------------------------------------------------------------------------

Relation = Literal["mother", "father", "grandparent", "aunt", "uncle",
                   "sibling", "nanny", "driver", "other"]


class ChildLink(Wire):
    """A child an adult may collect. `valid_until` is the last valid day,
    inclusive, as the site's own date (YYYY-MM-DD); None means no end."""

    child_id: str
    child_name: str
    valid_until: str | None = None


class AdultLink(Wire):
    adult_id: str
    adult_name: str
    relation: Relation | None = None
    valid_until: str | None = None


class PersonProfile(Wire):
    id: str
    name: str
    type: PersonType
    family: str | None = None
    room_id: str | None = None
    relation: Relation | None = None
    #: Saved only. Nothing is sent to these numbers in slice 3.
    phones: list[str] = Field(default_factory=list)
    may_collect: list[ChildLink] = Field(default_factory=list)
    collected_by: list[AdultLink] = Field(default_factory=list)
    photos: int = 0
    enrolled_at: Instant | None = None


class PersonProfilePatch(Wire):
    """`PATCH /people/{id}/profile`: only what was sent changes; null clears."""

    family: str | None = None
    room_id: str | None = None
    relation: Relation | None = None
    phones: list[str] | None = None


class LinkSet(Wire):
    """`PUT /people/{adult}/children/{child}`."""

    valid_until: str | None = None


class EndingSoon(Wire):
    adult_id: str
    adult_name: str
    child_id: str
    child_name: str
    valid_until: str


class EnrolChild(Wire):
    child_id: str
    valid_until: str | None = None


class EnrolProfile(PersonProfilePatch):
    """The `profile` an enrolment session carries, saved with the person.
    `children` is for an adult: the children they may collect."""

    children: list[EnrolChild] | None = None


PickupKind = Literal["arrival", "pickup"]
PickupResult = Literal["authorised", "notAuthorised", "notSure"]
PickupReason = Literal["permissionEnded", "notLinked", "noAdult", "twoAdults",
                       "unknownFace", "lowScore"]


class PickupRow(Wire):
    id: str
    kind: PickupKind
    at: Instant
    camera_id: str
    child_id: str | None = None
    child_name: str
    child_removed: bool = False
    adult_id: str | None = None
    adult_name: str | None = None
    adult_removed: bool = False
    relation: Relation | None = None
    family: str | None = None
    result: PickupResult
    reason: PickupReason | None = None
    #: The permission's last day, when `reason` is `permissionEnded`.
    reason_date: str | None = None
    #: Both faces cleared the sure line. A yes or a no.
    sure: bool
    #: An unknown face's picture is kept and has not expired.
    has_picture: bool = False
    checked_by: str | None = None
    checked_at: Instant | None = None


class PickupSummary(Wire):
    """One site date, for Home and the page tiles."""

    date: str
    pickups: int = 0
    arrivals: int = 0
    authorised: int = 0
    not_authorised: int = 0
    not_sure: int = 0
    waiting_check: int = 0
    children_enrolled: int = 0
    children_collected: int = 0


class DoorSet(Wire):
    """`PUT /cameras/{id}/door`."""

    kind: DoorKind


class DoorSetResult(Wire):
    camera_id: str
    kind: DoorKind


# ---------------------------------------------------------------------------
# incidents and the emergency roll call (spec 038, slice 4)
# contracts/incidents-api.md. Facts and enums only; the console builds every
# sentence. No row here carries a person's name except a roll-call member.
# ---------------------------------------------------------------------------

IncidentKind = Literal["alone", "unconfirmed", "ratio", "danger", "camera",
                       "notAuthorised", "notSure", "unknownAdult", "rollCall"]
IncidentStatus = Literal["open", "acknowledged", "resolved"]


class IncidentAck(Wire):
    by: str
    at: Instant
    #: Raised to acknowledged, never negative.
    seconds: int


class IncidentNote(Wire):
    text: str
    by: str
    at: Instant


class Incident(Wire):
    #: The same id as Home's attention item.
    id: str
    kind: IncidentKind
    status: IncidentStatus
    raised_at: Instant
    #: None while the moment is still going.
    ended_at: Instant | None = None
    place_kind: Literal["room", "area", "camera", "door", "site"]
    place_id: str | None = None
    #: A room, an area, a camera or a door. Never a person's name.
    place_name: str
    acknowledged: IncidentAck | None = None
    note: IncidentNote | None = None
    #: Danger areas only, and only when saved and still on disk.
    clip: Clip | None = None
    clip_reason: str | None = None
    pickup_id: str | None = None
    rollcall_id: str | None = None


class IncidentTiles(Wire):
    open: int
    by_kind: dict[IncidentKind, int]
    #: None = nothing was acknowledged in the period.
    average_response_seconds: int | None = None
    #: How many acknowledged incidents the average is over.
    answered: int
    #: Kinds whose source is not running (always `unknownAdult` today).
    unavailable: list[IncidentKind] = Field(default_factory=list)


class IncidentList(Wire):
    items: list[Incident]
    tiles: IncidentTiles
    from_date: str
    to_date: str


class NoteSet(Wire):
    #: Plain text; "" clears the note.
    text: str = Field(max_length=1000)


class RollMember(Wire):
    person_id: str
    kind: Literal["child", "staff"]
    #: A snapshot, for the console only. Never in an audit line.
    name: str
    room_id: str | None = None
    room_name: str | None = None
    team: str | None = None
    seen_today: bool
    last_seen_at: Instant | None = None
    out: bool
    out_how: Literal["face", "hand", "pickedUp"] | None = None
    out_at: Instant | None = None
    #: Who marked by hand.
    out_by: str | None = None
    #: The camera's name, for a face mark.
    out_camera: str | None = None


class RollDoor(Wire):
    camera_id: str
    name: str
    kind: DoorKind
    online: bool


class RollCall(Wire):
    id: str
    started_at: Instant
    started_by: str
    ended_at: Instant | None = None
    ended_by: str | None = None
    members: list[RollMember]
    #: Empty = only hand marks work, and the console says so.
    doors: list[RollDoor]
    #: False = face reading at doors is not running (`reading_reason` says why).
    reading: bool
    reading_reason: str | None = None
    #: Set when staff seen today could not be read, so staff are not on the
    #: list and must be added by hand.
    staff_note: str | None = None
    #: Unknown faces held at a door during the call. A count, never a picture.
    unknown_seen: int
    #: Seconds since the start by the box's clock (to the end once ended), so
    #: the console's timer never depends on the viewer's own clock.
    elapsed_seconds: int = 0


class RollCandidate(Wire):
    """Somebody the roll call could still add: enrolled, not on the list."""
    person_id: str
    kind: Literal["child", "staff"]
    #: For the picker on screen only. Never in an audit line.
    name: str
    room_name: str | None = None
    team: str | None = None


class RollMark(Wire):
    person_id: str
    out: bool


class RollAdd(Wire):
    person_id: str


class StartEnrolmentRequest(Wire):
    name: str = Field(min_length=1, max_length=120)
    type: PersonType = PersonType.STUDENT
    group: str | None = None
    detail: str | None = None
    # Override the id derived from the name. Use it to add photos to someone
    # already enrolled rather than creating a near-duplicate record.
    person_id: str | None = None
    #: Spec 038 slice 3: family, room, relation, phones and, for an adult, the
    #: children they may collect. Saved with the person at commit.
    profile: EnrolProfile | None = None


class EnrolmentPhoto(Wire):
    """One assessed capture.

    Unusable photos are returned too, with `note` explaining why. A silently
    discarded upload reads as a broken button, and the operator cannot fix a
    problem nobody described to them.
    """

    id: str
    usable: bool
    # 0-100, from face size and detector confidence.
    score: float = Field(ge=0.0, le=100.0)
    face_pixels: int
    confidence: Confidence
    # Cosine similarity against this person's other staged photos. High is bad:
    # it means the same pose again, which adds nothing to recognition.
    similarity: float
    # Rough head turn. The sign distinguishes two angles; the magnitude says
    # how far from front-on.
    yaw: float
    note: str
    source: str = "upload"
    #: Why it was refused, as a code the console words. `note` stays for the phone.
    reason: Literal["no_face", "too_small", "several_faces", "unclear",
                    "cut_off", "too_similar"] | None = None
    #: Pixels (too_small), faces (several_faces), score (unclear), similarity (too_similar).
    reason_value: float | None = None


class PreviewFace(Wire):
    """One face in the enrolment camera's latest frame.

    Geometry only. There is deliberately no name, no person id and no match
    here: an enrolment preview must never claim to know who it is looking at,
    so there is nowhere for an identity to travel even if something sent one.
    """

    x: Fraction
    y: Fraction
    w: Fraction
    h: Fraction
    #: Right eye, left eye, nose, mouth corners — the order YuNet emits.
    points: list[Point] = Field(default_factory=list)
    confidence: Confidence = 0.0


class EnrolmentPreview(Wire):
    """What the enrolment page draws over the live view.

    `faces: []` with `offline: false` means the engine looked and nobody was
    there. `offline: true` means it could not look, and the page shows NO
    SIGNAL rather than an empty overlay pretending to have checked — those are
    different claims and only one of them is about the room.
    """

    camera_id: str
    #: When the analysed frame was captured. Null when there is no frame: the
    #: overlay is only ever as current as the picture it came from.
    at: Instant | None = None
    offline: bool = False
    faces: list[PreviewFace] = Field(default_factory=list)


class EnrolmentSessionView(Wire):
    """An enrolment in progress. Nothing here is in the gallery yet."""

    id: str
    name: str
    type: PersonType
    person_id: str
    group: str | None = None
    detail: str | None = None
    photos: list[EnrolmentPhoto] = Field(default_factory=list)
    usable_count: int = 0
    required_count: int = 3
    # Save is disabled until this is true. Committing a thin enrolment produces
    # unreliable recognition, which on a register looks like it is working.
    ready: bool = False
    # What to do next, in the operator's words.
    advice: str = ""

# ---------------------------------------------------------------------------
# auth
# ---------------------------------------------------------------------------

class LanguageRequest(Wire):
    """Change your own language.

    No `user_id`. A caller changes their own preference and nobody else's,
    which keeps this endpoint off the permission surface entirely; an
    administrator who wants to change a colleague's language asks them.
    `Wire` forbids extras, so a smuggled id is a 422 rather than a quiet
    write to somebody else's row.
    """

    language: Literal["en", "ar"]


class LoginRequest(Wire):
    """What the sign-in form sends.

    The password is here and nowhere else: never logged, never echoed, never
    stored. It exists between this model and argon2 and then it is gone.
    """

    email: str
    password: str
    #: "Remember me": the session lasts REMEMBER_HOURS (7 days) instead of
    #: SESSION_HOURS (12 hours). Older clients leave it out.
    remember: bool = False


class SetupState(Wire):
    """`GET /setup`: does this box still need its first administrator?

    `reason` is set only when the answer is "no, and nobody can be made right
    now" because accounts are not running.
    """

    needs_admin: bool
    reason: str | None = None
    #: Can Google / GitHub work here: this box is linked to the website (spec 047).
    website_sign_in: bool = False


class FirstAdminRequest(Wire):
    """`POST /setup/first-admin`: the one-time administrator."""

    name: str
    email: str
    password: str
    remember: bool = False


class ForgotRequest(Wire):
    """`POST /auth/forgot` (spec 043): the email to send a reset code to."""

    email: str


class ResetCheckRequest(Wire):
    """`POST /auth/reset/check` (spec 043): is this the emailed code."""

    email: str
    code: str


class ResetRequest(Wire):
    """`POST /auth/reset` (spec 043): the emailed code and the new password."""

    email: str
    code: str
    password: str


class Account(Wire):
    """The signed-in user, as the server sees them.

    No password hash, and no permissions list. The console asks the server
    what it may do rather than deciding from a role it holds locally.
    """

    id: str
    name: str
    email: str
    role: str
    initials: str
    #: Which language this person reads the console in. A preference, not a
    #: permission - `auth/deps.py` decides access by path and never reads this.
    language: Literal["en", "ar"] = "en"
    #: DEV-SIGNIN: temporary. True only for the built-in account that
    #: `VG_DEV_SIGNIN` signs in, so the console can say so on every page.
    dev_sign_in: bool = False
    #: Pages turned off for this account's role on this site (spec 032), by
    #: id: cameras, zones, stations, plates, health. The server refuses their
    #: data; this only lets the navigation leave them out.
    hidden_pages: list[str] = Field(default_factory=list)
    #: When this person last changed their own password; None when they never
    #: have (an account made before the date was kept, or a one-time password
    #: that was never changed is dated from when it was set).
    password_changed_at: Instant | None = None


class LoginResult(Wire):
    token: str
    expires_at: Instant
    user: Account


# ---------------------------------------------------------------------------
# my account: password, notifications, sessions (spec 038, Account page)
# ---------------------------------------------------------------------------
# Every one of these is about the signed-in person only. None takes a user id.

class PasswordChange(Wire):
    current: str
    new: str


class PasswordChanged(Wire):
    password_changed_at: Instant


class AccountNotification(Wire):
    """One alert kind in "My notifications".

    `allowed` is the Manager's phone switch for the kind in Settings; when it is
    off, `muted` cannot be turned off here. `muted` is this person's own choice.
    """

    kind: AlertKind
    allowed: bool
    muted: bool


class AccountNotifications(Wire):
    items: list[AccountNotification]


class AccountNotificationUpdate(Wire):
    muted: bool


class AccountSession(Wire):
    """One place this person is signed in. `current` is the one asking."""

    id: str
    label: str
    created_at: Instant
    last_seen_at: Instant | None = None
    current: bool = False


class AccountSessions(Wire):
    items: list[AccountSession]


# ---------------------------------------------------------------------------
# vehicle gate
# ---------------------------------------------------------------------------

class VehiclePass(Wire):
    """One car through one gate, once.

    `owner` is None when the plate is not on the register, and the console
    shows "Not in the register" rather than an empty cell — a blank reads as
    missing data, which this is not.
    """

    id: str
    at: Instant
    plate: str                      # canonical, for matching
    plate_display: str              # as it appears on the car, RTL Arabic
    gate: int
    gate_name: str
    direction: str                  # entry | exit
    status: str                     # known | unknown | blacklist | expired
    confidence: Confidence
    votes: int                      # how many frames agreed
    needs_review: bool
    owner: str | None = None
    unit: str | None = None
    has_snapshot: bool = False
    #: Who typed this plate in by hand, if anybody. None is the reader's own
    #: answer. Shown on the row so a corrected reading is visibly a person's
    #: judgement rather than the model's, and so nobody re-corrects it.
    corrected_by: str | None = None
    #: How wide the plate was in the photograph, in pixels: how good a look the
    #: reader had. None for a pass recorded before this was kept - never 0.
    plate_width: int | None = None
    #: What the reader itself read, shown only when a person corrected the
    #: plate to something different. None otherwise.
    read_plate_display: str | None = None


class RegisteredVehicle(Wire):
    """A car the school knows about."""

    id: str
    plate: str
    plate_display: str
    category: str                   # staff | visitor | vip | blacklist
    owner: str | None = None
    phone: str | None = None
    unit: str | None = None
    car_make: str | None = None
    car_colour: str | None = None
    valid_until: str | None = None  # ISO date; None = no expiry
    notes: str | None = None
    #: Computed at read time, never stored. A stored flag needs a nightly job
    #: to stay true and is wrong between midnight and whenever it runs.
    expired: bool = False
    last_seen: Instant | None = None


class PlateCorrection(Wire):
    """A plate somebody typed in after looking at the photograph."""

    plate: str


class PlateAlphabet(Wire):
    """What a plate may contain, and what the reader mixes up.

    Served rather than mirrored in TypeScript because the confusion table is
    **measured** — it lists the pairs the character model actually returns for
    one another, and it will change when the model does. A copy in the console
    would drift, and the drift would show up as a correction picker that fails
    to offer the one character the reader was likely to have got wrong.
    """

    #: Every letter the reader may output.
    letters: list[str] = Field(default_factory=list)
    #: The narrower set public sources agree is actually issued. Offered
    #: first in a picker; the rest stay reachable.
    common_letters: list[str] = Field(default_factory=list)
    digits: list[str] = Field(default_factory=list)
    #: character -> the characters it is genuinely confused with, commonest
    #: first. One tap fixes the overwhelmingly likely mistake.
    confusions: dict[str, list[str]] = Field(default_factory=dict)


class VehicleRegistration(Wire):
    """The write body. Only the plate is required; a gate log is filled in
    over weeks, and refusing a row for a missing phone number is how a
    register ends up half-entered on paper."""

    plate: str
    category: str = "visitor"
    owner: str | None = None
    phone: str | None = None
    unit: str | None = None
    car_make: str | None = None
    car_colour: str | None = None
    valid_until: str | None = None
    notes: str | None = None


class GateTotals(Wire):
    """One gate's day.

    `pairing_available` is false where no exit camera is configured, and
    `inside` and `left` are then **absent** rather than zero — with nothing
    to pair against and no camera watching the exit, "0 inside" and "0 left"
    would be numbers the engine cannot stand behind.
    """

    gate: int
    name: str
    entered: int
    left: int | None = None
    inside: int | None = None
    pairing_available: bool = False


class VehicleVisit(Wire):
    """An entry and the exit it was paired with, if there was one.

    `inferred` marks a visit closed because the car was seen entering again
    rather than because an exit was observed. Reported, never presented as
    observed.
    """

    plate: str
    plate_display: str
    entered: Instant
    entry_gate: int
    left_at: Instant | None = None
    exit_gate: int | None = None
    minutes: float | None = None
    owner: str | None = None
    unit: str | None = None
    category: str | None = None
    inferred: bool = False
    #: The passes this visit was derived from, so a row can show the
    #: photograph that proves it. The console links these straight at
    #: `/vehicles/passes/{id}/snapshot` rather than the images being copied
    #: anywhere - one store of pass images, one retention rule.
    #:
    #: The `has_snapshot` flags are separate from the ids because an image is
    #: deleted at thirty days while its pass row is kept for ever. False means
    #: "no picture to show", never "no such pass".
    entry_pass_id: str | None = None
    exit_pass_id: str | None = None
    entry_has_snapshot: bool = False
    exit_has_snapshot: bool = False
    #: Who ended this visit by hand ("this car is gone"). Three closings never
    #: share a label: observed exit, `inferred`, and this.
    ended_by: str | None = None


class GoneResult(Wire):
    """What pressing "Gone" did. `changed` is false when the visit was no
    longer open (the car left meanwhile): not an error, the page reloads."""

    ok: bool
    changed: bool


class VehicleImportResult(Wire):
    """What an import actually did. Every refusal is named.

    A silent partial import is the worst outcome: the office believes the list
    is loaded and finds out at the gate.
    """

    added: int
    updated: int
    skipped_duplicates: int
    problems: list[str] = []


class VehicleImportRun(Wire):
    """The most recent register import, for the "last import" line.

    The design draws "Last import: 2,140 rows · 6 skipped · 12 Aug". That is
    either a fact or the line is absent - so this endpoint returns 404 on a
    database nobody has ever imported into, and the console shows nothing
    rather than a row of zeros. "0 rows imported" reads as a failed import
    rather than as an import that never happened.
    """

    at: Instant
    added: int
    updated: int
    skipped: int
    rejected: int
    by_who: str = ""


class GateSummary(Wire):
    """The six Live tiles.

    **Every count is optional, and that is the point.** A tile with no number
    renders its reason instead — "no gate camera is configured", "plates are
    not being read". Zero is a measurement; absent is an admission. Sending 0
    for "we do not know" is exactly the untruth SC-010 exists to prevent.
    """

    entered: int | None = None
    left: int | None = None
    inside: int | None = None
    unknown: int | None = None
    blacklist: int | None = None
    needs_review: int | None = None
    gates: int = 0
    registered: int | None = None
    #: Why any of the above are absent. None when everything is measured.
    reason: str | None = None
    #: False where no exit camera exists, so `inside` cannot be computed.
    pairing_available: bool = False
    #: How many gate cameras are actually being read, of those configured.
    #:
    #: The tile this feeds replaced "Needs review", which retired with the
    #: pass list. `needs_review` above stays on the wire because the export
    #: still reports it - a weak read is still flagged, it just no longer has
    #: a tile. All three of these are absent, not zero, when plate reading is
    #: not running at all: `reason` already carries that case, and "0 of 0"
    #: would read as a measurement of a system that is not looking.
    cameras_reading: int | None = None
    cameras_total: int | None = None
    #: Which camera is not being read and why. None when all of them are.
    cameras_note: str | None = None


class ReaderAttempt(Wire):
    """One go at reading a plate, including the ones that came to nothing.

    **This is the diagnostic surface, so a failure has to be as visible as a
    success.** `display` empty means the reader found a plate and read no
    characters from it; the console renders that as words, never as a blank
    cell, because a blank reads as "we failed to load this row".

    `confidence` and `plausibility` are absent rather than zero on a read that
    produced nothing - there is no reading to be confident about.

    Not stored anywhere. This is a live window onto a worker that is running
    because somebody is watching it.
    """

    at: Instant
    camera_id: str
    camera_name: str
    #: The plate as it would appear on the car. Empty = read nothing.
    display: str = ""
    confidence: Confidence | None = None
    plausibility: Confidence | None = None
    #: How wide the plate was, in pixels of the source frame. The aiming aid.
    width_px: int = 0
    #: What this car's vote is currently leaning towards, and how far along.
    leader_display: str | None = None
    votes: int = 0
    votes_needed: int = 0


class GateReaderCamera(Wire):
    """Which models are actually reading at one gate camera, and how fast.

    **The names are what is loaded, never what was configured.** A model that
    fell back from its accelerated build to the supplied weights says so here,
    on the page where its work shows, rather than only on System Health.

    `read_ms` is None until the first read - a camera nobody has driven past
    has no timing, and 0 ms would claim one.
    """

    camera_id: str
    camera_name: str
    gate: int
    direction: str                  # entry | exit
    finder: str                     # the plate detector actually loaded
    reader: str                     # the character model actually loaded
    form: str                       # TensorRT | PyTorch CUDA
    read_ms: float | None = None
    #: The car in front of this camera right now, if there is one.
    #:
    #: `reading_display` is the settled answer the votes have converged on —
    #: **not** the last frame's raw read, which wobbles by a character and
    #: was only ever a diagnostic. `has_crop` says a photograph of that plate
    #: can be fetched; the console shows the picture beside the answer, so a
    #: person judges the two together rather than taking either on faith.
    reading_display: str | None = None
    #: The same reading in canonical form — letters, space, ASCII digits.
    #: The display form is spaced and carries Indic digits, which is right for
    #: reading off a screen and wrong for feeding an editor; parsing it back
    #: in the console would be a second implementation of `normalize`.
    reading_plate: str | None = None
    reading_votes: int = 0
    has_crop: bool = False
    #: The row this car was filed as, once it has been. None while the votes
    #: are still gathering. Carrying it is what lets somebody correct the
    #: reading from here — the same row the pass list would correct, never a
    #: second one.
    reading_pass_id: str | None = None


class GateReaderNow(Wire):
    """Everything the "what the reader is seeing now" card needs, in one poll.

    `reason` set means plate reading is not running, and the card renders that
    sentence instead of an empty table - the same wording the tiles use, from
    the same place, so the page never gives two accounts of one situation.
    """

    cameras: list[GateReaderCamera] = Field(default_factory=list)
    attempts: list[ReaderAttempt] = Field(default_factory=list)
    votes_needed: int = 0
    reason: str | None = None


class GateAlert(Wire):
    """A pass that is waiting for a person to deal with it.

    **Derived from the pass, never stored.** An alert exists while a
    qualifying pass of today has no dismissal against it; there is no alert
    lifecycle to drift out of step with the log.

    **The engine sends facts and the console writes the sentences** (rule:
    `format.ts` owns every rendered string). So there is no `message` field
    here - there are the things a message would need to be true.

    `near_match_*` is filled only when exactly one registered plate is within
    one edit of an unread-as-registered plate. Zero candidates or several and
    it stays empty, because a guess between two cars puts a wrong name against
    a stranger. The console must phrase it as a question; this is never a
    claim that the two are the same car, and nothing is merged or rewritten.
    """

    pass_id: str
    kind: str                       # unknown | blacklist | expired
    at: Instant
    plate: str                      # canonical, for matching
    plate_display: str              # as it appears on the car
    gate_name: str
    owner: str | None = None
    #: For `expired`: the ISO date the permit ran out.
    permit_expired_on: str | None = None
    near_match_display: str | None = None
    near_match_owner: str | None = None
    #: True only where pairing is available and the car has no exit yet, so
    #: "and is still inside" can be said without guessing.
    inside: bool = False
    dismissable: bool = True


class TrafficHour(Wire):
    """One hour of one day at the gates. In above the line, out below it."""

    hour: int                       # 0..23, site local
    entered: int
    left: int


# ---------------------------------------------------------------------------
# Ask — the natural-language query console (P12)
# ---------------------------------------------------------------------------

class AskOutcome(str, Enum):
    """Four outcomes, four different screens.

    They must never collapse into "no results". "I cannot answer that",
    "which one did you mean?", "the counting subsystem is off" and "here is
    the answer, and it is empty" are four different things to tell a guard,
    and the console already keeps empty/zero/unknown apart everywhere else.
    """

    ANSWERED = "answered"
    UNSUPPORTED = "unsupported"
    NEEDS_DETAIL = "needs_detail"
    UNAVAILABLE = "unavailable"
    #: Small talk — "hello", "how are you", "thanks". `say` is the whole
    #: reply, in the model's own words; nothing was looked up (owner, 16 Nov).
    CHAT = "chat"


class AskUnderstanding(Wire):
    """What Ask decided the question was — shown to the operator, always.

    This is the anti-fabrication device. Ask answers straight away rather than
    asking for confirmation first, so a confidently wrong route would otherwise
    produce a true answer to a question nobody asked. The operator's only
    defence is being able to see what was actually run on their behalf, which
    is why the console may never hide or abbreviate this line.
    """

    #: A menu id from `vg/ask/menu.py`. Never free text, never a sentence.
    query: str
    #: Resolved to real values — placeholders already put back, locally.
    params: dict[str, str] = {}
    #: Parameters Ask filled in itself rather than reading from the question,
    #: e.g. `date` when the question said "today" or said nothing at all. A
    #: wrong assumption has to be visible; a silent one is how a figure for
    #: the wrong day gets believed.
    assumed: list[str] = []


class AskRow(Wire):
    """One piece of evidence from the query's own result.

    `label` is a **value** the query returned — a name, a plate, a zone, a
    camera. Never a sentence: sentences are built by the console (P11).
    """

    label: str
    at: Instant | None = None
    camera: str | None = None
    #: The camera that saw it, when the system knows which. With `at`, this
    #: is what the chat's "10 s clip" button asks the recorder for.
    camera_id: str | None = None
    confidence: Confidence | None = None
    clip_url: str | None = None
    #: Per-row honesty, forwarded from the query: demo data, an estimated
    #: exit, a weak plate read. A row that is less certain than its
    #: neighbours must say so on the row, not in a footnote.
    note: Note | None = None
    #: The row's state as the query reports it - an enum value such as
    #: "late", "absent", "away" - so Ask's reply can say who was late, not
    #: only who was seen (spec 031). A value, never a sentence.
    status: str | None = None
    #: Minutes that go with `status`: minutes late, minutes empty.
    minutes: int | None = None


class AskUsage(Wire):
    """The site's Ask plan and what it has used today.

    `allowance` is None on the unlimited plan: there is no number to show,
    and a meter against an invented ceiling would be one. `used` is the
    tokens the parser reported today, whatever model it is.
    """

    plan: Literal["unlimited", "limited"]
    allowance: int | None = None
    used: int = 0
    #: The count lives in this process, not the database, so a restart
    #: starts it again from zero. The console says so beside the meter.
    counted_in_memory: bool = False


class LicenceFeature(Wire):
    #: A camera feature name (config.FEATURES): vehicles = car plates,
    #: stations = work stations, intrusion = restricted zones.
    feature: str
    #: included: runs. paused: was in a Pro licence that ended. not_in_plan:
    #: the Free plan does not have it.
    status: Literal["included", "paused", "not_in_plan"]
    #: True when the Free plan includes it too — so the console can say what
    #: an ending Pro licence would pause without keeping its own copy of the rule.
    free: bool = False


class Licence(Wire):
    """This box's plan (spec 028). Always answered, even when something is
    wrong — then `problem` says what, in plain words (rule 7)."""

    plan: Literal["free", "pro"]
    #: None on Free, which never expires.
    state: Literal["active", "expiring", "grace", "expired"] | None = None
    #: VG-XXXX-XXXX, read from the hardware. None when it could not be read.
    serial: str | None = None
    #: ISO dates, site calendar. The last day of the licence, and the day Pro
    #: features pause (5 days later).
    valid_until: str | None = None
    grace_until: str | None = None
    #: Days to valid_until (expiring) or to grace_until (grace); else None.
    days_left: int | None = None
    #: Switched-on cameras the plan allows; None = no licence limit.
    places_allowed: int | None = None
    places_in_use: int = 0
    #: Switched-on cameras beyond places_allowed: up, but no detection.
    places_over: int = 0
    #: Ask's daily token allowance when Ask is limited; None = no daily limit.
    ask_daily_tokens: int | None = None
    #: False only when the developer app has switched Ask off for this box
    #: (feature mode "ask" = "off"). The console hides every Ask entry point.
    ask_on: bool = True
    features: list[LicenceFeature] = Field(default_factory=list)
    problem: str | None = None


class ActivateLicenceRequest(Wire):
    key: str = Field(min_length=1, max_length=1000)


class LicenceActivation(Wire):
    """What a pasted key did. Every outcome is a normal answer, never an error."""

    outcome: Literal["activated", "unchanged", "damaged", "other_box",
                     "past_date", "does_not_fit", "no_serial"]
    kind: Literal["pro", "renew"] | None = None
    valid_until: str | None = None
    #: The serial the key was made for, when it is another box's.
    other_serial: str | None = None
    #: Plain words for damaged / does_not_fit / no_serial.
    reason: str | None = None
    licence: Licence


class AskSpan(Wire):
    """The whole stretch of video a question asked about — "Gate 1, 8:00 to
    8:30" — offered as one long clip, prepared only if the operator asks.

    `estimate_seconds` is how long preparing it is expected to take, from what
    was measured on this machine. None when nobody has measured it: the chat
    then says the wait is unknown, never a guess.
    """

    camera_id: str
    camera: str
    start: Instant
    end: Instant
    seconds: float
    estimate_seconds: float | None = None


class AskClipRequest(Wire):
    """Recorded video of one camera over one span, as it was recorded."""

    camera_id: str
    start: datetime
    end: datetime


class AskChatSummary(Wire):
    """One past chat in the sidebar list (spec 031 part 3)."""

    id: str
    #: The first question, cut to 60 characters.
    title: str
    created_at: str
    updated_at: str


class AskChat(AskChatSummary):
    """One past chat with its messages, exactly as the chat saved them."""

    messages: list[dict[str, Any]] = []


class AskChatSave(Wire):
    """The whole conversation as the screen holds it. Opaque to the engine:
    only the chat that saved it reads it back."""

    messages: list[dict[str, Any]] = Field(default_factory=list, max_length=400)


class AskMemory(Wire):
    """How full Ask's memory of this chat is (spec 031, P31-FR-024),
    computed from what the model was actually shown."""

    percent: int = Field(ge=0, le=100)
    #: An earlier exchange was already left out of what the model saw.
    forgetting: bool = False


class AskTableRow(Wire):
    """One row of a table piece. `cells` are values keyed by column: a name,
    an Instant, a number, an enum value. Never a sentence."""

    cells: dict[str, str | float | Instant | None]
    #: What the row is about (a person id, a pass id) for later actions.
    ref: str | None = None


class AskChoice(Wire):
    """A tappable answer or next question: `label` is shown, `ask` is sent as
    the guard's next message. Written by the model, checked like its reply."""

    label: str = Field(min_length=1, max_length=120)
    ask: str = Field(min_length=1, max_length=500)


class AskPoint(Wire):
    """One bar or point of a chart piece. `value` None = not measured, which
    the chart leaves as a gap rather than drawing a zero."""

    label: str
    value: float | None = None


class AskBlock(Wire):
    """An interactive piece under Ask's reply (spec 031, part 2).

    The model chooses WHICH pieces; every value inside one comes from the
    lookup's own result, filled by code. One shape for every kind, so the
    contract stays flat: a kind uses only its own fields.

        table        columns + rows  (sortable, exportable in the console)
        chart        style + measure + points
        choices      options         (answers to Ask's closing question)
        suggestions  options         (next questions the guard might ask)
        live         query + params + every: the console re-reads this
                     lookup every `every` seconds (POST /ask/refresh, no
                     model) and redraws the figures, table and chart
    """

    kind: Literal["table", "chart", "choices", "suggestions", "live"]
    #: Column keys, in order. The console words them (`v2.home.askCol.*`).
    columns: list[str] = []
    rows: list[AskTableRow] = []
    options: list[AskChoice] = []
    style: Literal["bar", "line"] | None = None
    #: What the chart counts (`v2.home.askMeasure.*`): people, cars, ...
    measure: str | None = None
    points: list[AskPoint] = []
    query: str | None = None
    params: dict[str, str] = {}
    every: int | None = None


class AskRefreshRequest(Wire):
    """Re-read one live lookup (spec 031 part 2). Nothing is asked of the
    model and nothing is written: it is the same read the page polls."""

    query: str = Field(min_length=1, max_length=64)
    params: dict[str, str] = {}
    #: The pieces to rebuild: "table", "chart".
    kinds: list[str] = Field(default_factory=list, max_length=4)


class AskRefresh(Wire):
    """The lookup's figures as they are now, and when that was."""

    headline: list[Metric] = []
    rows: list[AskRow] = []
    blocks: list[AskBlock] = []
    at: Instant


class AskAnswer(Wire):
    """The answer to one question.

    `reply` (spec 031, Mohamed 22 Nov 2026) is the model's own reply,
    written AFTER the lookup from its real result, then checked: every number,
    time, person, plate and place in it must be in that result, or it is
    dropped and `reply` is None. When it is None the console builds the text
    itself from `note`, `understood`, `headline` and `rows`, as before, with
    `say` - the router's closing question, written before any result - under
    it. `headline` and `rows` are always sent: they are the evidence under the
    reply.
    """

    outcome: AskOutcome
    understood: AskUnderstanding | None = None
    #: The same figures the matching page shows.
    headline: list[Metric] = []
    rows: list[AskRow] = []
    #: The honest state, when there is one to explain.
    note: Note | None = None
    #: Where to go for the fuller view. Always *additional* — never the answer
    #: itself. A response with a deep link and no data has not answered.
    deep_link: str | None = None
    #: The exact text that left the site, byte for byte. Always present, even
    #: when nothing left (then it is empty) and even when the question failed.
    #: With unrecognised words sent as typed, this record is the only way to
    #: know what actually went.
    sent_off_site: str = ""
    #: The audit receipt. Proof the entry was written before this was built.
    audit_id: str = ""
    #: The plan and today's use after this question, so the meter under the
    #: chat follows the answer without a second request.
    usage: AskUsage | None = None
    #: The model's closing question, names already put back. None when the
    #: parser writes none (the cloud parser, or a failure).
    say: str | None = None
    #: The asked time range as long clips, one per camera, offered — never
    #: fetched until the operator asks.
    spans: list[AskSpan] = []
    #: The model's reply in its own words, checked and with names put back.
    #: Ends with one question. None when the model is down, wrote nothing, or
    #: the truth check dropped it; `say` is None whenever this is set.
    reply: str | None = None
    #: Interactive pieces under the reply, in order (spec 031 part 2). Empty
    #: when the model wrote no reply: then the bubble is today's.
    blocks: list[AskBlock] = []
    #: How full Ask's memory of the chat was for this question (part 3).
    memory: AskMemory | None = None


class AskTurn(Wire):
    """One earlier exchange the chat remembers (owner, 18 Nov 2026).

    Only what the model needs to read a short reply in context: what the guard
    asked, and Ask's own closing question. Never a result, a figure or a row.
    """

    #: As typed (or the brief's question the chat asked on their behalf).
    asked: str = Field(min_length=1, max_length=500)
    #: `AskAnswer.say` of the engine's answer to it; None when it had none.
    said: str | None = Field(default=None, max_length=400)


class AskRequest(Wire):
    """One question, as typed.

    No language field. The parser reads mixed script, and asking the console to
    guess a language in order to help it is a way to be wrong about a sentence
    that is half Arabic and half English — which is most of them here.

    `history` is the chat's own memory of the last exchanges, oldest first.
    The engine keeps none: absent or empty is exactly one question, as before.
    """

    question: str = Field(min_length=1, max_length=500)
    history: list[AskTurn] = Field(default_factory=list, max_length=10)


# ---------------------------------------------------------------------------
# insights and the daily and weekly reports (spec 038, slice 5)
# contracts/insights-api.md. Numbers, enums and keys only: no sentence crosses
# the API (the console's format.ts and i18n/v2/insights.ts word every line).
# `null` means "no data", never 0.
# ---------------------------------------------------------------------------

BlockState = Literal["live", "unavailable", "noData"]
BlockReason = Literal[
    "roomsOff", "noRooms", "restDay", "notEnoughRecorded", "samplesNotStarted",
    "recognitionOff", "noArrivalDoor", "noPickupDoor", "noArrivalsRecorded",
    "alertsOff", "zonesOff", "unknownAdultOff", "pickupWindowEndsEarly",
    "timesheetCapped",
]
ReportParams = dict[str, str | int | float]
InsightsPeriod = Literal["today", "week", "month"]
StatusWord = Literal["onTime", "late", "absent", "excused", "notRecorded"]


class Block(Wire):
    state: BlockState
    reason: BlockReason | None = None
    reason_params: ReportParams | None = None
    #: How many of the period's days this block had data for.
    recorded_days: int | None = None


class Measure(Wire):
    """A figure that may not exist. `value` None = no data, never 0."""

    value: float | None = None
    unit: Literal["fraction", "minutes", "count", "seconds"]
    n: int | None = None


class Usual(Wire):
    state: Literal["better", "worse", "usual", "higher", "lower", "noEarlier"]
    usual: float | None = None
    diff: float | None = None


class Target(Wire):
    op: Literal["atLeast", "atMost"]
    value: float
    #: None = no value, or no target for this period.
    met: bool | None = None


class Targets(Wire):
    """Fixed in VG (owner decision); sent so the console retypes no number."""

    supervised: float = 0.98
    alone_day_minutes: int = 0
    alone_week_minutes: int = 5
    staff_on_time: float = 0.90
    late_pickups_day: int = 1
    late_pickups_week: int = 3
    wrong_adult: int = 0
    room_good: float = 0.99
    room_low: float = 0.975


class Comment(Wire):
    """A rule's line: a key and numbers. The console words it."""

    key: str
    params: ReportParams = Field(default_factory=dict)


class RoomInsight(Wire):
    id: str
    name: str
    places: int
    target_ratio: int
    state: BlockState
    supervised: Fraction | None = None
    measured_seconds: int | None = None
    alone_seconds: int | None = None
    alone_episodes: int | None = None
    cant_confirm_seconds: int | None = None
    below_ratio: Fraction | None = None
    avg_children: float | None = None
    avg_lo: float | None = None
    avg_hi: float | None = None
    peak_children: int | None = None
    samples: int = 0
    daily_supervised: list[Fraction | None] = Field(default_factory=list)
    daily_alone_seconds: list[int | None] = Field(default_factory=list)
    camera_stopped_at: str | None = None
    status: Literal["good", "alone", "unconfirmed", "overRatio", "notWatched",
                    "noData"]


class SupervisionBlock(Block):
    overall: Measure
    vs_before: Usual
    measured_seconds: int | None = None
    rooms: list[RoomInsight] = Field(default_factory=list)
    comment: Comment | None = None


class HeatRow(Wire):
    room_id: str
    name: str
    #: Alone minutes per slot summed over recorded days; None = never measured.
    minutes: list[int | None]


class HeatBlock(Block):
    slots: list[str] = Field(default_factory=list)
    rows: list[HeatRow] = Field(default_factory=list)
    total_alone: Measure
    episodes: int | None = None
    comment: Comment | None = None


class RatioBlock(Block):
    comment: Comment | None = None


class OccupancyBlock(Block):
    scope: Literal["rooms"] = "rooms"
    samples_since: str | None = None
    slots: list[str] = Field(default_factory=list)
    building: list[float | None] = Field(default_factory=list)
    peak: int | None = None
    peak_at: str | None = None
    peak_day: str | None = None
    comment: Comment | None = None


class AlertDay(Wire):
    date: str
    by_kind: dict[IncidentKind, int]


class AlertResponse(Wire):
    average_seconds: int | None = None
    answered: int = 0
    slowest_seconds: int | None = None
    slowest_day: str | None = None
    slowest_place: str | None = None
    slowest_kind: IncidentKind | None = None
    total: int = 0
    open: int = 0


class AlertsBlock(Block):
    by_day: list[AlertDay] = Field(default_factory=list)
    kinds_present: list[IncidentKind] = Field(default_factory=list)
    unavailable_kinds: list[IncidentKind] = Field(default_factory=list)
    response: AlertResponse
    comment: Comment | None = None
    response_comment: Comment | None = None


class LateStaff(Wire):
    person_id: str
    name: str
    late: int
    absent: int


class StaffBlock(Block):
    on_time: list[Measure] = Field(default_factory=list)
    overall: Measure
    vs_before: Usual
    late_staff: list[LateStaff] = Field(default_factory=list)
    comment: Comment | None = None


class PickupsBlock(Block):
    bucket_starts: list[str] = Field(default_factory=list)
    counts: list[int | None] = Field(default_factory=list)
    total: Measure
    late: Measure
    late_reason: BlockReason | None = None
    wrong_adult: Measure
    window_end: str | None = None
    closing: str
    comment: Comment | None = None


class LiveRoom(Wire):
    room_id: str
    name: str
    why: Literal["alone", "unconfirmed", "ratio"]
    since: Instant | None = None


class LiveStrip(Block):
    rooms: list[LiveRoom] = Field(default_factory=list)


class ReportMeasure(Wire):
    key: Literal["supervision", "alone", "staffOnTime", "pickups",
                 "unknownAdults"]
    state: BlockState
    reason: BlockReason | None = None
    value: Measure
    usual: Usual
    target: Target | None = None
    series: list[float | None] = Field(default_factory=list)
    series_days: list[str] = Field(default_factory=list)
    sub: Comment | None = None
    #: Weekly report only: the week before.
    before: Measure | None = None


class Insights(Wire):
    period: InsightsPeriod
    from_date: str
    to_date: str
    generated_at: Instant
    hours_from: str
    hours_to: str
    days: list[str]
    targets: Targets
    measures: list[ReportMeasure]
    supervision: SupervisionBlock
    heat: HeatBlock
    ratio: RatioBlock
    occupancy: OccupancyBlock
    alerts: AlertsBlock
    staff: StaffBlock
    pickups: PickupsBlock
    live: LiveStrip


class FollowUp(Wire):
    action: Comment
    why: Comment | None = None


class ChildRoomRow(Wire):
    room_id: str | None = None
    room_name: str | None = None
    enrolled: int
    came: int
    absent: int
    first_in: str | None = None


class ChildRef(Wire):
    person_id: str
    name: str
    room_name: str | None = None


class MostAbsent(Wire):
    person_id: str
    name: str
    room_name: str | None = None
    days_absent: int
    of_days: int


class ChildrenSection(Block):
    enrolled: int | None = None
    came: int | None = None
    absent: int | None = None
    attendance: Fraction | None = None
    absent_days: int | None = None
    avg_arrival: str | None = None
    first_arrival: str | None = None
    arrival_slots: list[str] = Field(default_factory=list)
    arrivals: list[int] = Field(default_factory=list)
    came_by_day: list[int | None] = Field(default_factory=list)
    joined: int | None = None
    by_room: list[ChildRoomRow] = Field(default_factory=list)
    absent_list: list[ChildRef] = Field(default_factory=list)
    most_absent: list[MostAbsent] = Field(default_factory=list)
    more: int = 0
    occupancy: OccupancyBlock
    peak_at_once: int | None = None


class PickupException(Wire):
    id: str
    at: Instant
    day: str
    child_name: str
    room_name: str | None = None
    adult_name: str | None = None
    relation: str | None = None
    result: Literal["authorised", "notAuthorised", "notSure"]
    reason: str | None = None
    reason_date: str | None = None
    late: bool = False
    minutes_late: int | None = None
    checked_by: str | None = None
    checked_at: Instant | None = None


class RelationCount(Wire):
    relation: str | None = None
    count: int


class PickupsSection(Block):
    home: int | None = None
    adults: int | None = None
    by_face: int | None = None
    by_staff: int | None = None
    wrong_adult: Measure
    late: Measure
    late_reason: BlockReason | None = None
    busiest_slot: str | None = None
    busiest_count: int | None = None
    slot_starts: list[str] = Field(default_factory=list)
    by_slot: list[int] = Field(default_factory=list)
    by_relation: list[RelationCount] = Field(default_factory=list)
    exceptions: list[PickupException] = Field(default_factory=list)
    late_list: list[PickupException] = Field(default_factory=list)
    unknown_adults: Literal["off"] = "off"


class StaffRow(Wire):
    person_id: str
    name: str
    team: str | None = None
    first_in: str | None = None
    last_out: str | None = None
    hours_seconds: int | None = None
    status: StatusWord
    late_minutes: int | None = None


class StaffCell(Wire):
    day: str
    status: StatusWord
    first_in: str | None = None


class StaffWeekRow(Wire):
    person_id: str
    name: str
    team: str | None = None
    cells: list[StaffCell]
    hours_seconds: int | None = None
    late: int = 0
    absent: int = 0


class StaffSection(Block):
    came: int | None = None
    expected: int | None = None
    on_time: int | None = None
    late: int | None = None
    absent: int | None = None
    excused: int | None = None
    avg_in: str | None = None
    avg_out: str | None = None
    total_hours_seconds: int | None = None
    rows: list[StaffRow] = Field(default_factory=list)
    week_rows: list[StaffWeekRow] = Field(default_factory=list)
    days_expected: list[int | None] = Field(default_factory=list)


class DangerArea(Wire):
    zone_id: str
    name: str
    entries: int | None = None
    times: list[str] = Field(default_factory=list)
    by_day: list[int | None] = Field(default_factory=list)


class DangerSection(Block):
    areas: list[DangerArea] = Field(default_factory=list)


class ReportEvent(Wire):
    id: str
    at: Instant
    day: str
    kind: IncidentKind
    status: IncidentStatus
    place_name: str
    acknowledged_by: str | None = None
    seconds: int | None = None
    note: str | None = None


class EventsSection(Block):
    items: list[ReportEvent] = Field(default_factory=list)
    total: int = 0
    answered: int = 0
    open: int = 0
    average_seconds: int | None = None
    slowest_seconds: int | None = None
    by_day_average_seconds: list[int | None] = Field(default_factory=list)


class ReportBase(Wire):
    kind: Literal["daily", "weekly"]
    ref: str
    nursery_name: str
    initials: str
    date_from: str
    date_to: str
    compared_with: tuple[str, str] | None = None
    hours_from: str
    hours_to: str
    final: bool
    generated_at: Instant
    sources: list[Literal["rooms", "staff", "arrival", "pickup"]]
    days: list[str]
    targets: Targets
    measures: list[ReportMeasure]
    summary: list[Comment]
    rooms: list[RoomInsight]
    rooms_state: Block
    heat: HeatBlock | None = None
    children: ChildrenSection
    pickups: PickupsSection
    staff: StaffSection
    danger: DangerSection
    events: EventsSection
    follow_ups: list[FollowUp]


class DayRow(Wire):
    date: str | None = None
    children_came: int | None = None
    supervised: Fraction | None = None
    alone_minutes: int | None = None
    alone_episodes: int | None = None
    danger_entries: int | None = None
    staff_on_time: Fraction | None = None
    pickups: int | None = None
    late_pickups: int | None = None


class RoomTimeline(Wire):
    room_id: str
    name: str
    segments: list[RoomSegment]


class DailyReport(ReportBase):
    timeline_from: Instant
    timeline_to: Instant
    timelines: list[RoomTimeline]


class TargetsMet(Wire):
    met: int
    of: int
    before_met: int | None = None
    before_of: int | None = None


class WeeklyReport(ReportBase):
    targets_met: TargetsMet
    day_rows: list[DayRow]
    week_row: DayRow
    went_well: list[Comment]
    needs_attention: list[Comment]


NoticeState = Literal["sent", "failed", "skipped", "noRecipients", "sendingOff",
                      "notDue", "notRecorded"]


class ReportListItem(Wire):
    kind: Literal["daily", "weekly"]
    date_from: str
    date_to: str
    ref: str
    final: bool
    ready_at: Instant | None = None
    notice: NoticeState
    notice_at: Instant | None = None


class ReportList(Wire):
    items: list[ReportListItem]
    daily_time: str
    weekly_time: str


class RecordingStorage(Wire):
    """The disk recordings land on. Bytes, so the UI does the wording."""

    free_bytes: int
    total_bytes: int
    recordings_bytes: int
    #: Always left free: Record is refused below it.
    reserve_bytes: int


class SavedRecording(Wire):
    """One recording file on this box."""

    name: str
    camera_id: str
    camera_name: str | None = None
    started_at: Instant
    #: None for a file saved before lengths were written down.
    seconds: float | None = None
    bytes: int
    title: str | None = None
    note: str | None = None
    started_by: str | None = None


class RecordingList(Wire):
    ok: bool
    reason: str | None = None
    storage: RecordingStorage | None = None
    items: list[SavedRecording] = []


class RecordingEdit(Wire):
    title: str | None = None
    note: str | None = None
