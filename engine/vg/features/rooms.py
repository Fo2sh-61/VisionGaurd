"""Rooms: is a teacher with the children?

A room is a floor drawn on one camera. Every check decides one thing about it:
`withTeacher`, `alone`, `cantConfirm`, `noOneSeen` or `notWatched` (spec 038,
slice 2). The rules are small top-level functions below, each tested alone; the
worker only feeds them.

What this file must never do (AGENTS.md rules 1, 2 and 4):

- **Never name a child, and never keep one.** Only a *staff* face, found by the
  face pipeline, counts for anything. A face that matches anybody else is
  dropped on the spot: no crop, no vector, no name, no log line.
- **Never use a tracker id.** Bodies are followed between two checks by their
  nearest feet, and forgotten a moment after they leave. That is enough to say
  "this body walked" and nothing more.
- **Never confirm a teacher by size.** Body height can only STOP "children
  alone". `withTeacher` comes from a staff face, or from a *sure adult* read by
  the child/adult model (owner decision, 16 Dec 2026, which replaced
  N2-FR-008). There is no height or box-size rule for presence: far people
  look shorter.
- **A sure adult is never a name and never an id.** The model's reads sit on
  the followed body (nearest feet) and are forgotten with it.
- **Never show a number the code does not have.** A source that was not
  measured is None, not zero.

Like zones, a camera whose rooms are all not watched returns before any
detection call, and time comes from `frame.captured_at`, never the wall clock.
There is no threading here; `FeatureWorker` owns it.
"""

from __future__ import annotations

import logging
import math
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, Iterable, Sequence

from vg.areas import watching_at
from vg.config import HoursConfig
from vg.features.base import FeatureWorker
from vg.features.people import feet_point, point_in_polygon
from vg.features.recognition import person_crops
from vg.floor import (Mark, Ruler, RulerError, build_ruler, is_standing,
                      is_whole, measure_cm)
from vg.identity.gallery import STAFF_ONLY
from vg.infer.shared import SharedDetection
from vg.ingest.source import Frame

log = logging.getLogger(__name__)

# -- numbers the contract fixes -------------------------------------------

#: How long the people-in-view and by-height ranges look back, and how many
#: checks they need before they say anything.
VIEW_WINDOW_SECONDS = 10.0
VIEW_MIN_CHECKS = 3

#: Walking: feet moved at least this much (frame fractions) over about two
#: seconds. The reference sample must be at least `WALK_MIN_AGE` old, or a
#: little box jitter between two quick checks would read as a step.
WALK_DISTANCE = 0.02
WALK_WINDOW_SECONDS = 2.0
WALK_MIN_AGE = 0.5

#: Size class from the p90 of a body's walking heights, in cm.
CHILD_BELOW_CM = 125.0
ADULT_FROM_CM = 140.0
CHILD_MIN_WALKING = 6
ADULT_MIN_WALKING = 3

#: A body is the same one as last check when its feet are the nearest unclaimed
#: point within this (frame fractions); one unseen for the grace is forgotten.
MATCH_DISTANCE = 0.12
GRACE_SECONDS = 1.5

#: Staff face check: every Nth check, faces at least this wide (pixels).
FACE_EVERY = 5
FACE_MIN_PIXELS = 80

#: A staff face seen this recently means a teacher is here.
STAFF_HOLD_SECONDS = 60.0

#: No body for this long reads "no one seen".
EMPTY_SECONDS = 10.0

#: Frames more than this apart mean the camera was not delivering: the room
#: was not watched in between.
STALL_SECONDS = 10.0

#: A room is "starting" for this long after it began being watched.
STARTING_SECONDS = 3.0

#: An episode ends after this long in the opposite state; it is raised after
#: `ALERT_AFTER_SECONDS[kind]` of being active.
EPISODE_END_SECONDS = 10.0
#: "unconfirmed" (no teacher seen) raises after one minute: owner decision of
#: 16 Dec 2026 (it was 300 s).
ALERT_AFTER_SECONDS = {"alone": 0.0, "unconfirmed": 60.0, "ratio": 300.0}

#: A sure adult (the child/adult model, owner decision 16 Dec 2026): a body
#: with at least `ADULT_MIN_READS` reads in the last `ADULT_WINDOW_SECONDS`, at
#: least `ADULT_SHARE` of them under `ADULT_BELOW` (the chance of a child).
#: The room then counts as having a teacher for `ADULT_HOLD_SECONDS`.
ADULT_BELOW = 0.15
ADULT_MIN_READS = 3
ADULT_SHARE = 2 / 3
ADULT_WINDOW_SECONDS = 10.0
ADULT_HOLD_SECONDS = 20.0

#: The reading cap (owner, 17 Dec 2026), so the GPU holds many classrooms on
#: the Jetson. Each followed body is read at most once every
#: `ADULT_READ_EVERY_SECONDS` (three reads still fit the 10 s window), and no
#: body is read while a staff face was seen within `ADULT_PAUSE_FOR_FACE_SECONDS`
#: - the face already says "Teacher in class". Reading resumes 15 s before the
#: face's 60 s hold ends, so the model has its reads ready if the face is gone.
ADULT_READ_EVERY_SECONDS = 2.5
ADULT_PAUSE_FOR_FACE_SECONDS = 45.0

#: A room is sampled (children, adults, below ratio) at most this often.
SAMPLE_SECONDS = 60.0

#: How long the working hours read from Settings are reused (as zones).
HOURS_REUSE_SECONDS = 2.0

#: A feet point is nudged this far inside the frame before the polygon test.
EDGE_EPSILON = 1e-6
CLIPPED_AT_BOTTOM = 0.98


# -- plain data ------------------------------------------------------------

@dataclass(frozen=True)
class CountRange:
    """An inclusive range of people, `lo <= hi`, both at least 0."""

    lo: int
    hi: int


@dataclass(frozen=True)
class RoomBody:
    """One body on a room's floor, for the overlay. Never a name."""

    x: float
    y: float
    w: float
    h: float
    size: str                      # "child" | "adult" | "unsure"


@dataclass(frozen=True)
class RoomSources:
    """The child-count sources, kept apart. Shaped like the wire `RoomSources`
    minus the teacher's typed number, which only the store knows."""

    people_in_view: CountRange | None = None
    by_height: CountRange | None = None
    by_height_note: str | None = None      # noRuler | rulerRefused | fewWalking
    staff_by_face: int | None = None
    adults_unconfirmed: int | None = None
    adults_by_model: int | None = None     # sure adults now; None = check off
    agreement: str = "none"                # agree | differ | oneSource | none


@dataclass(frozen=True)
class RoomStatus:
    """What one room looked like on its last check."""

    room_id: str
    camera_id: str
    state: str
    since: datetime | None
    why_not: str | None
    children: CountRange | None
    sources: RoomSources
    below_target: bool
    bodies: tuple[RoomBody, ...] = ()
    frame_aspect: float = 1.0
    teacher_by: str | None = None          # "face" | "model" while withTeacher
    adult_check_off: str | None = None     # why the child/adult check is off
    teacher_by_since: datetime | None = None   # when teacher_by last changed


@dataclass(frozen=True)
class RoomReading:
    room_id: str
    state: str
    why_not: str | None = None
    bodies: tuple[RoomBody, ...] = ()


@dataclass(frozen=True)
class RoomsResult:
    """One frame's answer. `watching` is False when no room needed a look."""

    watching: bool = False
    rooms: tuple[RoomReading, ...] = ()


@dataclass
class RoomSpec:
    """What the worker needs to know about one room. Duck-typed for
    `areas.watching_at` (deleted, paused, hours_*). Fractions only."""

    id: str
    camera_id: str
    polygon: tuple[tuple[float, float], ...]
    hours_mode: str = "always"
    hours_from: str | None = None
    hours_to: str | None = None
    paused: bool = False
    deleted: bool = False
    alert_after_seconds: float = 30.0
    target_ratio: int = 6
    ruler: Ruler | None = None


def spec_from_row(row) -> RoomSpec:
    """A stored room (`events.rooms.RoomRow`) as the worker wants it. A ruler
    that no longer builds is left out: the room then says it has none."""
    ruler = None
    if row.ruler:
        try:
            ruler = build_ruler(Mark(y, h, cm) for y, h, cm in row.ruler)
        except RulerError:
            log.warning("room %s: the stored ruler is no longer valid", row.id[:8])
    return RoomSpec(
        id=row.id, camera_id=row.camera_id, polygon=tuple(row.polygon),
        hours_mode=row.hours_mode, hours_from=row.hours_from,
        hours_to=row.hours_to, paused=row.paused, deleted=row.deleted,
        alert_after_seconds=row.alert_after_seconds,
        target_ratio=row.target_ratio, ruler=ruler)


# -- the pure rules ----------------------------------------------------------

def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile, `q` in 0..1. Needs at least one value."""
    ordered = sorted(values)
    index = max(0, math.ceil(q * len(ordered)) - 1)
    return ordered[index]


def window_range(checks: Iterable[tuple[datetime, int, int]], now: datetime,
                 seconds: float = VIEW_WINDOW_SECONDS,
                 min_checks: int = VIEW_MIN_CHECKS) -> CountRange | None:
    """`(median of lo, p90 of hi)` over the last `seconds`; None if too few
    checks. A source that was not measured is None, never zero."""
    recent = [(lo, hi) for at, lo, hi in checks
              if 0 <= (now - at).total_seconds() <= seconds]
    if len(recent) < min_checks:
        return None
    lo = int(round(percentile([r[0] for r in recent], 0.5)))
    hi = int(round(percentile([r[1] for r in recent], 0.9)))
    return CountRange(lo, max(lo, hi))


def people_in_view_range(counts: Iterable[tuple[datetime, int]],
                         now: datetime) -> CountRange | None:
    """Source 2: bodies on the floor, per check, over the last 10 seconds."""
    return window_range(((at, n, n) for at, n in counts), now)


def size_class(walking_cm: Sequence[float]) -> str:
    """child / adult / unsure from the heights measured while walking.

    p90 under 125 cm (needs 6 walking checks) is a child; 140 cm or more
    (needs 3) is an adult; anything else, and a body that has not walked, is
    unsure. Seated or still bodies have no walking heights, so they are unsure.
    """
    if not walking_cm:
        return "unsure"
    p90 = percentile(walking_cm, 0.9)
    if p90 >= ADULT_FROM_CM and len(walking_cm) >= ADULT_MIN_WALKING:
        return "adult"
    if p90 < CHILD_BELOW_CM and len(walking_cm) >= CHILD_MIN_WALKING:
        return "child"
    return "unsure"


def is_walking(trail: Iterable[tuple[datetime, float, float]],
               now: datetime, x: float, y: float) -> bool:
    """Whether feet at (x, y) have moved at least 0.02 over the last ~2 s.

    `trail` holds this body's earlier feet samples. The oldest one inside the
    window (and at least `WALK_MIN_AGE` old) is the reference."""
    old = [(t, px, py) for t, px, py in trail
           if WALK_MIN_AGE <= (now - t).total_seconds() <= WALK_WINDOW_SECONDS]
    if not old:
        return False
    _t, px, py = min(old, key=lambda s: s[0])
    return math.hypot(x - px, y - py) >= WALK_DISTANCE


def match_nearest(previous: Sequence[tuple[float, float]],
                  current: Sequence[tuple[float, float]],
                  max_distance: float = MATCH_DISTANCE) -> list[int | None]:
    """For each current point, the index of its nearest unclaimed previous
    point within `max_distance`, or None. Position only (rule 2)."""
    pairs = sorted(
        (math.hypot(cx - px, cy - py), i, j)
        for i, (cx, cy) in enumerate(current)
        for j, (px, py) in enumerate(previous))
    answer: list[int | None] = [None] * len(current)
    used: set[int] = set()
    for distance, i, j in pairs:
        if distance >= max_distance:
            break
        if answer[i] is None and j not in used:
            answer[i] = j
            used.add(j)
    return answer


def by_height_range(sizes: Sequence[str], staff: int) -> CountRange:
    """Source 3: children by height. `lo` = child-sized bodies, `hi` adds the
    unsure ones, then recognised staff who are not already among the
    adult-sized bodies are taken off both ends."""
    child = sum(1 for s in sizes if s == "child")
    unsure = sum(1 for s in sizes if s == "unsure")
    adult = sum(1 for s in sizes if s == "adult")
    excess = max(0, staff - adult)
    lo = max(0, child - excess)
    hi = max(lo, child + unsure - excess)
    return CountRange(lo, hi)


def agreement(ranges: Sequence[CountRange]) -> str:
    """Do the sources that exist say the same thing?

    `ranges` are the ones present: the teacher's number (as lo = hi, only when
    not stale), people in view, by height. All overlap -> agree; any pair does
    not -> differ; one -> oneSource; none -> none."""
    if not ranges:
        return "none"
    if len(ranges) == 1:
        return "oneSource"
    for i, a in enumerate(ranges):
        for b in ranges[i + 1:]:
            if a.lo > b.hi or b.lo > a.hi:
                return "differ"
    return "agree"


def sources_agreement(teacher_said: int | None, sources: RoomSources) -> str:
    """`agreement` over a room's sources. Pass the teacher's number only when
    it is not stale."""
    ranges = [r for r in (
        None if teacher_said is None else CountRange(teacher_said, teacher_said),
        sources.people_in_view, sources.by_height) if r is not None]
    return agreement(ranges)


def staff_is_recent(last_staff_at: datetime | None, now: datetime) -> bool:
    return (last_staff_at is not None
            and (now - last_staff_at).total_seconds() < STAFF_HOLD_SECONDS)


def is_sure_adult(reads: Iterable[tuple[datetime, float]], now: datetime) -> bool:
    """One body's child/adult reads `(time, chance of a child)` over the last
    10 s: a sure adult when there are at least 3 and at least two thirds are
    under 0.15. Unsure, unread or too-small bodies have no reads, so they are
    never an adult. No size, no name, no id."""
    recent = [c for t, c in reads
              if 0 <= (now - t).total_seconds() <= ADULT_WINDOW_SECONDS]
    if len(recent) < ADULT_MIN_READS:
        return False
    under = sum(1 for c in recent if c < ADULT_BELOW)
    return under / len(recent) >= ADULT_SHARE - 1e-9


def adult_is_recent(last_adult_at: datetime | None, now: datetime) -> bool:
    """A sure adult was on the floor within the last 20 s."""
    return (last_adult_at is not None
            and (now - last_adult_at).total_seconds() < ADULT_HOLD_SECONDS)


def teacher_by(staff_recent: bool, adult_recent: bool) -> str | None:
    """Why the room has a teacher: `face` wins over `model`; None if neither."""
    if staff_recent:
        return "face"
    if adult_recent:
        return "model"
    return None


def is_alone_candidate(has_ruler: bool, children: int, others: int) -> bool:
    """The picture says children are alone: a ruler is set, at least one
    child-sized body, and no adult-sized or unsure body. (No staff face for
    60 s is checked first, by the state order.)"""
    return has_ruler and children >= 1 and others == 0


def decide_state(why_not: str | None, staff_recent: bool, no_body_for: float,
                 alone_candidate: bool, alone_for: float,
                 alert_after: float) -> str:
    """The room's state, decided afresh every check (R1).

    notWatched -> withTeacher (a staff face in the last minute, or a sure
    adult in the last 20 s: the caller passes the two together as
    `staff_recent`) -> noOneSeen
    (no body for 10 s) -> alone (candidate for `alert_after` seconds) ->
    cantConfirm. Nothing here is carried on a body."""
    if why_not is not None:
        return "notWatched"
    if staff_recent:
        return "withTeacher"
    if no_body_for >= EMPTY_SECONDS:
        return "noOneSeen"
    if alone_candidate and alone_for >= alert_after:
        return "alone"
    return "cantConfirm"


def below_target(children: CountRange | None, staff_by_face: int | None,
                 target_ratio: int, state: str) -> bool:
    """Info only: more children than the target allows for the staff seen.
    The room stays OK."""
    if state != "withTeacher" or children is None:
        return False
    return children.lo > target_ratio * max(staff_by_face or 0, 1)


def watch_reason(spec, local: datetime, hours: HoursConfig) -> str | None:
    """Why a room is not being watched from the room itself: `paused`,
    `outsideHours`, or None when it is."""
    if spec.deleted or spec.paused:
        return "paused"
    if not watching_at(spec, local, hours):
        return "outsideHours"
    return None


class EpisodeTracker:
    """One alert kind in one room: once per episode.

    `update(active, now)` returns `("raise", started)` the first time the
    condition has held for `after` seconds, `("end", started)` once it has been
    absent for `end_after` seconds after a raise, else `(None, None)`. A blink
    shorter than `end_after` stays inside the same episode; an episode that was
    never raised ends silently."""

    def __init__(self, after: float, end_after: float = EPISODE_END_SECONDS):
        self.after = after
        self.end_after = end_after
        self.started: datetime | None = None
        self.raised = False
        self._inactive_since: datetime | None = None

    def update(self, active: bool, now: datetime):
        if active:
            self._inactive_since = None
            if self.started is None:
                self.started = now
            if (not self.raised
                    and (now - self.started).total_seconds() >= self.after):
                self.raised = True
                return "raise", self.started
            return None, None
        if self.started is None:
            return None, None
        if self._inactive_since is None:
            self._inactive_since = now
        if (now - self._inactive_since).total_seconds() >= self.end_after:
            started, was_raised = self.started, self.raised
            self.started, self.raised, self._inactive_since = None, False, None
            if was_raised:
                return "end", started
        return None, None

    def end(self):
        """The condition can no longer be watched (the camera stalled, the
        room closed): end the episode now. `("end", started)` when it had
        been raised, else `(None, None)`. The next time it holds is a new
        episode with its own start."""
        started, was_raised = self.started, self.raised
        self.started, self.raised, self._inactive_since = None, False, None
        if was_raised and started is not None:
            return "end", started
        return None, None


#: What a Manager is told when the camera has nobody to measure because the
#: room is not being watched at all.
NOT_WATCHED_MARK = {
    "paused": "This room is paused, so nothing is looking at it. Resume it first.",
    "outsideHours": "This room is outside its watched hours, so nothing is "
                    "looking at it right now.",
    "cameraOffline": "The camera is not giving a picture right now.",
}


def ruler_mark(bodies: Sequence[RoomBody], frame_aspect: float = 1.0
               ) -> tuple[float, float] | str:
    """`(foot_y, height)` of the one whole standing body on the floor, or a
    plain sentence saying why there is not exactly one."""
    if not bodies:
        return "No one is in view. Ask one person to stand on the floor."
    if len(bodies) > 1:
        return (f"{len(bodies)} people in view. Only one person may stand "
                f"on the floor while measuring.")
    b = bodies[0]
    if not is_whole(b.x, b.y, b.w, b.h):
        return "Their feet are not visible. Ask them to stand where the whole body shows."
    if not is_standing(b.w, b.h, frame_aspect):
        return "They are not standing upright. Ask them to stand."
    return (b.y + b.h, b.h)


def _inside(person, polygon) -> bool:
    """Feet in the floor, or, when the box is cut by the bottom of the frame
    (seated close), its centre: it is still in the room. Says nothing of who."""
    x, y = feet_point(person)
    x = min(max(x, EDGE_EPSILON), 1.0 - EDGE_EPSILON)
    y = min(max(y, EDGE_EPSILON), 1.0 - EDGE_EPSILON)
    if point_in_polygon(x, y, polygon):
        return True
    if person.y + person.h >= CLIPPED_AT_BOTTOM:
        return point_in_polygon(person.x + person.w / 2,
                                person.y + person.h / 2, polygon)
    return False


# -- the worker -----------------------------------------------------------------

@dataclass
class _Follow:
    """One body followed between checks: feet, a short trail, walking heights.
    Position and numbers only. Forgotten `GRACE_SECONDS` after it leaves."""

    x: float
    y: float
    last_at: datetime
    trail: deque = field(default_factory=lambda: deque(maxlen=40))
    walking_cm: deque = field(default_factory=lambda: deque(maxlen=30))
    measured: bool = False
    #: `(time, chance of a child)` from the child/adult model, last 10 s.
    reads: deque = field(default_factory=lambda: deque(maxlen=60))
    #: When this body was last sent to the model (the reading cap).
    read_at: datetime | None = None


@dataclass
class _Machine:
    """One room's memory. Counts, times and states; never a person."""

    camera_id: str
    began: datetime | None = None
    last_check: datetime | None = None
    checks: int = 0
    state: str | None = None
    since: datetime | None = None
    why_not: str | None = None
    follows: list = field(default_factory=list)
    current: list = field(default_factory=list)    # this check's follows
    views: deque = field(default_factory=lambda: deque(maxlen=400))
    heights: deque = field(default_factory=lambda: deque(maxlen=400))
    staff: dict = field(default_factory=dict)      # staff id -> last seen
    last_staff_at: datetime | None = None
    last_adult_at: datetime | None = None
    faces_checked: bool = False
    empty_since: datetime | None = None
    alone_since: datetime | None = None
    trackers: dict = field(default_factory=dict)
    last_sample: datetime | None = None
    status: RoomStatus | None = None
    ruler: Ruler | None = None
    segment: str | None = None     # the state the store has open, None = none
    by: str | None = None          # teacher_by as of the last check
    by_since: datetime | None = None   # when `by` last changed


class RoomsWorker(FeatureWorker[RoomsResult]):
    """Watches drawn room floors and keeps each room's state.

    Callbacks (each may be None; exceptions are swallowed and logged):

    - `on_state(room_id, old, new, at)`: the state changed. `old` is None the
      first time. `new` is None when the room left its watched hours: close
      the open segment and write none.
    - `on_alert(room_id, kind, started_at, at)`: an episode was raised once.
      `kind` is `alone`, `unconfirmed` or `ratio`.
    - `on_alert_end(room_id, kind, started_at, at)`: that episode is over.
    - `teacher_said(room_id) -> int | None`: the teacher's number, None when
      nobody typed one today or it is stale.
    - `on_beat(room_id, at)`: the room was checked just now; the store keeps
      the open segment confirmed with it.
    - `on_sample(room_id, lo, hi, staff, low, at)`: at most once per
      `SAMPLE_SECONDS` per room, only while the room is watched and its
      children range exists (unknown is not 0). `staff` is None when no face
      check ran. A failing hook costs that one sample.

    `reader` (optional) is the child/adult model. Without it, or while it is
    not ready, presence is by staff face only and every room says why
    (`adult_check_off`).
    """

    def __init__(
        self,
        bus,
        detector: SharedDetection,
        cameras: list[str],
        rooms: Iterable[RoomSpec] | None = None,
        pipeline=None,
        gallery=None,
        rate_hz: float = 2.0,
        boost_hz: float = 12.0,
        clock=None,
        hours: Callable[[], HoursConfig] | None = None,
        on_state: Callable | None = None,
        on_alert: Callable | None = None,
        on_alert_end: Callable | None = None,
        teacher_said: Callable[[str], int | None] | None = None,
        on_beat: Callable | None = None,
        on_sample: Callable | None = None,
        reader=None,
    ) -> None:
        super().__init__("rooms", bus, cameras, rate_hz, boost_hz)
        # The SAME SharedDetection every body feature holds: one pass a frame.
        self.detector = detector
        self.device = "cpu"
        self.pipeline = pipeline
        self.gallery = gallery
        self._clock = clock
        self._hours = hours
        self._hours_cache: tuple[datetime, HoursConfig] | None = None
        self.on_state = on_state
        self.on_alert = on_alert
        self.on_alert_end = on_alert_end
        self.teacher_said = teacher_said
        self.on_beat = on_beat
        self.on_sample = on_sample
        #: The `ChildAdultReader`, or None. Not ready reads as None per crop.
        self.reader = reader
        #: Why there is no reader at all (it could not be built), if known.
        self.reader_error: str | None = None
        self._rooms: dict[str, tuple[RoomSpec, ...]] = {}
        self._machines: dict[str, _Machine] = {}
        self.set_rooms(rooms or ())

    # -- the rooms ------------------------------------------------------------

    def set_rooms(self, rooms: Iterable[RoomSpec]) -> None:
        """Which rooms exist. One assignment and nothing else: a room gone or
        moved is closed by its camera's own thread on its next frame."""
        grouped: dict[str, list[RoomSpec]] = {}
        for room in rooms:
            if not room.deleted:
                grouped.setdefault(room.camera_id, []).append(room)
        self._rooms = {cid: tuple(g) for cid, g in grouped.items()}

    def set_hours(self, hours: Callable[[], HoursConfig]) -> None:
        self._hours = hours
        self._hours_cache = None

    def status(self, room_id: str) -> RoomStatus | None:
        """The room's last check, with the agreement filled in against the
        teacher's number now. None if it was never checked. The caller decides
        whether it is fresh: use `payload(camera_id)` for that."""
        m = self._machines.get(room_id)
        snap = None if m is None else m.status
        if snap is None:
            return None
        said = self.teacher_said(room_id) if self.teacher_said else None
        sources = replace(snap.sources,
                          agreement=sources_agreement(said, snap.sources))
        return replace(snap, sources=sources)

    def mark_for(self, room_id: str) -> tuple[float, float] | str:
        """The ruler mark from the camera right now: `(foot_y, height)`, or a
        sentence."""
        snap = self.status(room_id)
        if snap is None or self.payload(snap.camera_id) is None:
            return "The camera is not giving a picture right now."
        # "starting" still sees bodies: a new room is measured at once.
        if snap.state == "notWatched" and snap.why_not in NOT_WATCHED_MARK:
            return NOT_WATCHED_MARK[snap.why_not]
        return ruler_mark(snap.bodies, snap.frame_aspect)

    # -- one frame ------------------------------------------------------------

    def analyse(self, frame: Frame) -> RoomsResult:
        camera_id, now = frame.camera_id, frame.captured_at
        specs = self._rooms.get(camera_id, ())
        self._retire_gone(camera_id, {s.id for s in specs}, now)

        local = self._clock.local(now) if self._clock is not None else now
        hours = self._working_hours(now, any(
            s.hours_mode in ("outside_working", "working") for s in specs))
        watching: list[RoomSpec] = []
        resting: list[RoomReading] = []
        for spec in specs:
            reason = watch_reason(spec, local, hours)
            if reason is None and frame.is_stale:
                reason = "cameraOffline"
            if reason is None:
                watching.append(spec)
            else:
                resting.append(self._rest(spec, now, reason))

        if not watching:
            # BEFORE any detection call: a room nobody watches costs nothing.
            return RoomsResult(watching=False, rooms=tuple(resting))

        detected = list(self.detector.detect(frame))
        readings = [self._step(spec, frame, detected) for spec in watching]
        return RoomsResult(watching=True, rooms=tuple(readings + resting))

    def _working_hours(self, now: datetime, needed: bool) -> HoursConfig:
        if not needed or self._hours is None:
            return HoursConfig()
        cached = self._hours_cache
        if (cached is not None
                and abs((now - cached[0]).total_seconds()) < HOURS_REUSE_SECONDS):
            return cached[1]
        hours = self._hours()
        self._hours_cache = (now, hours)
        return hours

    def _machine(self, spec: RoomSpec) -> _Machine:
        m = self._machines.get(spec.id)
        if m is None:
            m = self._machines[spec.id] = _Machine(camera_id=spec.camera_id)
            m.trackers = {k: EpisodeTracker(a)
                          for k, a in ALERT_AFTER_SECONDS.items()}
            m.ruler = spec.ruler
        elif m.camera_id != spec.camera_id or m.ruler != spec.ruler:
            # Heights measured with the old ruler or on the old camera say
            # nothing about the new one: measure again from nothing.
            m.follows = []
            m.current = []
            m.heights.clear()
            m.alone_since = None
            m.ruler = spec.ruler
        m.camera_id = spec.camera_id
        return m

    def _rest(self, spec: RoomSpec, now: datetime, reason: str) -> RoomReading:
        """A room that is not being watched this frame."""
        m = self._machine(spec)
        self._forget(m)
        m.last_check = now
        self._call(self.on_beat, spec.id, now)
        self._move(spec.id, m, "notWatched", reason, now)
        self._episodes(spec.id, m, "notWatched", False, now)
        m.status = RoomStatus(spec.id, spec.camera_id, "notWatched", m.since,
                              reason, None, RoomSources(), False)
        return RoomReading(spec.id, "notWatched", reason)

    def _step(self, spec: RoomSpec, frame: Frame, detected) -> RoomReading:
        now = frame.captured_at
        m = self._machine(spec)
        if (m.last_check is not None
                and (now - m.last_check).total_seconds() > STALL_SECONDS):
            # The camera stopped delivering: that time was not watched, and it
            # must not look like the room stayed in its last state.
            self._move(spec.id, m, "notWatched", "cameraOffline", m.last_check)
            self._end_episodes(spec.id, m, m.last_check)
            self._forget(m)
        if m.began is None:
            m.began = now
        m.last_check = now
        m.checks += 1
        self._call(self.on_beat, spec.id, now)
        aspect = frame.width / frame.height

        inside = [p for p in detected if _inside(p, spec.polygon)]
        sizes, any_measurable = self._follow(m, inside, now, spec.ruler, aspect)
        self._look_for_staff(m, frame, inside)
        sure_adults = self._read_adults(m, frame, inside, now)
        if sure_adults:
            m.last_adult_at = now
        adult_check_off = self.adult_check_off()
        for sid in [s for s, t in m.staff.items()
                    if (now - t).total_seconds() >= STAFF_HOLD_SECONDS]:
            del m.staff[sid]
        staff_n = len(m.staff) if m.faces_checked else None

        m.views.append((now, len(inside)))
        in_view = people_in_view_range(m.views, now)
        by_height, note = None, "noRuler"
        if spec.ruler is not None:
            lo_hi = by_height_range(sizes, staff_n or 0)
            m.heights.append((now, lo_hi.lo, lo_hi.hi))
            by_height, note = window_range(m.heights, now), None
            if sizes and all(s == "unsure" for s in sizes):
                note = "fewWalking" if any_measurable else "rulerRefused"
        else:
            m.heights.clear()

        children = sizes.count("child")
        adults = sizes.count("adult")
        others = len(sizes) - children        # adult-sized and unsure
        if inside:
            m.empty_since = None
        elif m.empty_since is None:
            m.empty_since = now
        no_body_for = (now - m.empty_since).total_seconds() if m.empty_since else 0.0
        staff_recent = staff_is_recent(m.last_staff_at, now)
        # A check that has stopped must not keep claiming an adult.
        adult_recent = (adult_check_off is None
                        and adult_is_recent(m.last_adult_at, now))
        # A sure adult stops "alone" like an adult-sized body does.
        candidate = (is_alone_candidate(spec.ruler is not None, children, others)
                     and not staff_recent and not sure_adults)
        if not candidate:
            m.alone_since = None
        elif m.alone_since is None:
            m.alone_since = now
        alone_for = (now - m.alone_since).total_seconds() if m.alone_since else 0.0

        why = ("starting"
               if (now - m.began).total_seconds() < STARTING_SECONDS else None)
        state = decide_state(why, staff_recent or adult_recent,
                             no_body_for, candidate, alone_for,
                             spec.alert_after_seconds)
        self._move(spec.id, m, state, why, now)
        low = below_target(by_height, staff_n, spec.target_ratio, state)
        self._episodes(spec.id, m, state, low, now)

        bodies = tuple(RoomBody(p.x, p.y, p.w, p.h, s)
                       for p, s in zip(inside, sizes))
        unconfirmed = (None if spec.ruler is None
                       else max(0, adults - (staff_n or 0)))
        by_model = sure_adults if adult_check_off is None else None
        sources = RoomSources(in_view, by_height, note, staff_n, unconfirmed,
                              by_model)
        by = teacher_by(staff_recent, adult_recent) if state == "withTeacher" else None
        if by != m.by:
            m.by, m.by_since = by, (now if by is not None else None)
        m.status = RoomStatus(spec.id, spec.camera_id, state, m.since, why,
                              by_height, sources, low, bodies, aspect,
                              by, adult_check_off, m.by_since)
        self._sample(spec.id, m, state, by_height, staff_n, low, now)
        return RoomReading(spec.id, state, why, bodies)

    def _sample(self, room_id: str, m: _Machine, state: str,
                children: CountRange | None, staff_n: int | None, low: bool,
                now: datetime) -> None:
        """One row a minute for the occupancy figures. Nothing while the room
        is not watched or the children range is unknown."""
        if self.on_sample is None or state == "notWatched" or children is None:
            return
        if (m.last_sample is not None
                and 0 <= (now - m.last_sample).total_seconds() < SAMPLE_SECONDS):
            return
        m.last_sample = now
        self._call(self.on_sample, room_id, children.lo, children.hi,
                   staff_n, low, now)

    # -- bodies and faces -----------------------------------------------------------

    def _follow(self, m: _Machine, inside, now: datetime, ruler: Ruler | None,
                aspect: float) -> tuple[list[str], bool]:
        """Match this check's bodies to last check's by nearest feet, measure
        the walking ones, and give each a size class. Returns the classes in
        `inside` order and whether any body could be measured at all."""
        m.follows = [f for f in m.follows
                     if (now - f.last_at).total_seconds() <= GRACE_SECONDS]
        feet = [feet_point(p) for p in inside]
        matched = match_nearest([(f.x, f.y) for f in m.follows], feet)
        kept: list[_Follow] = []
        sizes: list[str] = []
        any_measurable = False
        used: set[int] = set()
        for person, (fx, fy), j in zip(inside, feet, matched):
            if j is None:
                f = _Follow(fx, fy, now)
            else:
                f = m.follows[j]
                used.add(j)
            walking = is_walking(f.trail, now, fx, fy)
            f.trail.append((now, fx, fy))
            while f.trail and (now - f.trail[0][0]).total_seconds() > 3.0:
                f.trail.popleft()
            f.x, f.y, f.last_at = fx, fy, now
            size = "unsure"
            if ruler is not None:
                measure = measure_cm(ruler, person.x, person.y, person.w,
                                     person.h, aspect)
                if measure.cm is not None:
                    any_measurable = f.measured = True
                    if walking:
                        f.walking_cm.append(measure.cm)
                    size = size_class(f.walking_cm)
            sizes.append(size)
            kept.append(f)
        m.current = list(kept)              # this check's bodies, `inside` order
        # Bodies not seen this check ride out the grace, then are forgotten.
        kept += [f for j, f in enumerate(m.follows) if j not in used]
        m.follows = kept
        return sizes, any_measurable

    def _look_for_staff(self, m: _Machine, frame: Frame, inside) -> None:
        """Staff faces among the bodies on the floor. Gated: the first check
        and every `FACE_EVERY`th, and every check while the room reads as
        alone-in-waiting, because that is a check that could clear a false
        alarm. Only `Staff` is kept (an id and a time); anyone else is dropped
        at once, uncounted, unlogged."""
        if self.pipeline is None or self.gallery is None:
            return
        due = (m.checks - 1) % FACE_EVERY == 0 or m.alone_since is not None
        if not due:
            return
        m.faces_checked = True
        now = frame.captured_at
        for person in inside:
            crops = person_crops(frame.image,
                                 [(person.x, person.y, person.w, person.h)])
            if not crops:
                continue
            try:
                observations = self.pipeline.observe(crops[0][0])
            except Exception:
                log.debug("room face check failed", exc_info=True)
                continue
            for obs in observations:
                if obs.embedding is None or obs.face.w < FACE_MIN_PIXELS:
                    continue
                match = self.gallery.match(obs.embedding, obs.model,
                                           kinds=STAFF_ONLY)
                who = match.person
                if who is not None and who.type == "Staff":
                    m.staff[who.id] = now
                    m.last_staff_at = now

    def adult_check_off(self) -> str | None:
        """Why the child/adult check is not running, in plain words, or None."""
        reader = self.reader
        if reader is None:
            return self.reader_error or "no child/adult model is set up"
        if reader.ready:
            return None
        return reader.reason or "starting"

    def _read_adults(self, m: _Machine, frame: Frame, inside, now: datetime
                     ) -> int | None:
        """Read the bodies that are due, in ONE batched call, and return how
        many bodies on the floor are sure adults now (None while reading is
        paused for a staff face: not measured, never a zero). The reads stay
        on the followed body only. A body that is too small, or a reader that
        is not ready, gives no read."""
        reader = self.reader
        if reader is None or not reader.ready or not inside:
            return 0
        if (m.last_staff_at is not None and (now - m.last_staff_at).total_seconds()
                < ADULT_PAUSE_FOR_FACE_SECONDS):
            return None
        current = m.current
        due = [i for i, f in enumerate(current)
               if f.read_at is None
               or (now - f.read_at).total_seconds() >= ADULT_READ_EVERY_SECONDS]
        chances: list = []
        if due:
            crops = []
            for i in due:
                person = inside[i]
                # The box exactly as it is: the model was measured on unpadded
                # crops, and a pad pulls in the body standing next to it.
                cut = person_crops(frame.image,
                                   [(person.x, person.y, person.w, person.h)],
                                   pad=0.0)
                crops.append(cut[0][0] if cut else None)
            try:
                chances = reader.chances(crops)
            except Exception:
                log.exception("the child/adult check failed")
                chances = [None] * len(due)     # unread: treated as below
        read_now = dict(zip(due, chances))
        sure = 0
        for i, f in enumerate(current):
            while f.reads and (now - f.reads[0][0]).total_seconds() > ADULT_WINDOW_SECONDS:
                f.reads.popleft()
            if i in read_now:
                f.read_at = now
                chance = read_now[i]
                if chance is None:
                    # Due and not readable (too small, no crop, a failed
                    # read): older reads must not keep it an adult.
                    f.reads.clear()
                else:
                    f.reads.append((now, float(chance)))
            # The newest TWO reads must themselves say adult: a body that has
            # just changed (a child stepping onto an adult's spot within the
            # grace time) must not inherit the adult's older reads, and one
            # stray low read from the child must not be enough.
            # ... and the newest must be recent: no older than one cap
            # interval and a check, so a body is never an adult on old reads.
            fresh = (f.reads and (now - f.reads[-1][0]).total_seconds()
                     <= ADULT_READ_EVERY_SECONDS + 1.0)
            if (fresh and len(f.reads) >= 2 and f.reads[-1][1] < ADULT_BELOW
                    and f.reads[-2][1] < ADULT_BELOW
                    and is_sure_adult(f.reads, now)):
                sure += 1
        return sure

    # -- states and episodes --------------------------------------------------------

    @staticmethod
    def _forget(m: _Machine) -> None:
        """Drop everything measured: the room was not watched in between."""
        m.began = None
        m.follows = []
        m.views.clear()
        m.heights.clear()
        m.staff.clear()
        m.last_staff_at = None
        m.last_adult_at = None
        m.by = None
        m.by_since = None
        m.current = []
        m.faces_checked = False
        m.empty_since = None
        m.alone_since = None

    def _move(self, room_id: str, m: _Machine, state: str, why: str | None,
              at: datetime) -> None:
        """Set the state; tell the store only when the state really changes."""
        m.why_not = why if state == "notWatched" else None
        if m.state != state:
            m.state, m.since = state, at
        # Time outside the room's watched hours is not a segment at all: the
        # store's open one is closed and nothing is opened (the day's figures
        # are about the watched hours, and a camera that went dark during them
        # must not be mixed up with closing time).
        segment = None if (state == "notWatched"
                           and why == "outsideHours") else state
        if m.segment == segment:
            return
        old, m.segment = m.segment, segment
        self._call(self.on_state, room_id, old, segment, at)

    def _episodes(self, room_id: str, m: _Machine, state: str, low: bool,
                  now: datetime) -> None:
        active = {"alone": state == "alone",
                  "unconfirmed": state == "cantConfirm", "ratio": low}
        for kind, tracker in m.trackers.items():
            event, started = tracker.update(active[kind], now)
            if event == "raise":
                self._call(self.on_alert, room_id, kind, started, now)
            elif event == "end":
                self._call(self.on_alert_end, room_id, kind, started, now)

    def _end_episodes(self, room_id: str, m: _Machine, at: datetime) -> None:
        """The room can no longer be watched: every raised episode ends."""
        for kind, tracker in m.trackers.items():
            event, started = tracker.end()
            if event == "end":
                self._call(self.on_alert_end, room_id, kind, started, at)

    @staticmethod
    def _call(callback, *args) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            log.exception("a rooms callback failed")

    # -- leaving ---------------------------------------------------------------

    def _retire_gone(self, camera_id: str, live_ids: set[str],
                     now: datetime) -> None:
        for rid in [r for r, m in self._machines.items()
                    if m.camera_id == camera_id and r not in live_ids]:
            self._close(rid)

    def _close(self, room_id: str) -> None:
        """Close one room's open state at its last check and forget it."""
        m = self._machines.pop(room_id, None)
        if m is None:
            return
        if m.last_check is not None:
            if m.segment not in (None, "notWatched"):
                self._call(self.on_state, room_id, m.segment, "notWatched",
                           m.last_check)
            self._end_episodes(room_id, m, m.last_check)

    def _closing(self, camera_id: str) -> None:
        for rid in [r for r, m in self._machines.items()
                    if m.camera_id == camera_id]:
            self._close(rid)
        super()._closing(camera_id)

    def close_all(self) -> None:
        """Only when no worker thread is live."""
        for rid in list(self._machines):
            self._close(rid)

    def stop(self) -> None:
        # Threads first, then the states: the other order would close one
        # underneath the thread still writing to it.
        super().stop()
        self.close_all()
