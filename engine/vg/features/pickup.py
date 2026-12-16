"""Pickup and arrival: who brought each child, and who collected them.

Spec 038, slice 3 (contract `contracts/pickup-api.md`). A door camera marked
`arrival` or `pickup` looks for faces inside that door's time window, pairs a
child with the adult seen with them, and hands one decision per child to the
store. The rules are small top-level functions, each tested alone; the worker
only feeds them.

What this file must never do (AGENTS.md rules 1, 2, 4 and 5):

- **A face names a person and nothing else does.** Only the face pipeline and
  the gallery say who is at the door. No body, no clothing, no size.
- **No tracker id, and no name carried between checks as a binding.** A face
  that matched somebody is counted for *that person* (the match is the
  evidence, the same idea as `AnchorAccumulator`); a face nobody matched is
  followed to the next check only by its nearest position, and forgotten a
  moment after it leaves. Nothing is learned about it.
- **Children are recognised only here**, on a door camera marked arrival or
  pickup (N3-FR-003). A camera with no door kind recognises nobody.
- **Staff at the door are ignored.** A teacher handing a child over is not an
  unknown adult and not a second adult.
- **Nothing about a child is logged.** No name, no id, no score in any log
  line. The decision goes to the store and nowhere else.
- **An unknown face's picture is only the face**, padded a little, never the
  frame (other children may be in shot), and only for the one case the contract
  keeps one: an unknown face paired with a child.
- **No percentage is invented.** A score is a similarity, not a probability.
  The result says "sure" or "not sure", and why.

**Emergency roll call (slice 4).** While a roll call runs (`rollcall_on()`), every
door camera - arrival, pickup and the new `exit` kind - reads faces even
outside its window, and a *sure* face (the same line as above: `is_sure` and
`AnchorGates`) of an enrolled child or a staff member is reported once per
person per call through `on_exit_seen`. That is a face matched at a door at a
time, nothing carried forward (rule 2). Outside a window a door does that and
nothing else: no pairing, no pickup row, no alert. An `exit` door does no work
at all when no call runs (no model call), and never pairs. Unknown faces are
only counted (`on_unknown_seen`): no picture, no name. Authorised adults are
not roll-call members and are never reported.

There is no unknown-adult alarm here: the engine has no model that tells an
adult from a child, so a face nobody enrolled is "unknown face" and waits for a
teacher (owner decision 7, 15 Dec 2026). That alarm is a switched-off slot.

Time comes from `frame.captured_at`, never the wall clock, and the site's local
date and hour from the clock, so a decision's "today" and a window's edges are
the nursery's, whatever the server's zone. There is no threading here;
`FeatureWorker` owns it.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Callable, Mapping, Sequence

import numpy as np

from vg.areas import AreaError, parse_hhmm
from vg.config import AnchorGates
from vg.features.base import FeatureWorker
from vg.features.rooms import match_nearest
from vg.ingest.source import Frame

log = logging.getLogger(__name__)

# -- numbers the contract fixes ---------------------------------------------

#: A face counts only at least this wide and tall, in pixels (the same floor
#: the face pipeline puts on naming anybody).
MIN_FACE_PIXELS = 80

#: A face is "held" once seen this many separate times over this long, with at
#: least this much between two looks (frames closer than that are one look).
#: These are `AnchorGates` defaults; the worker reads the real ones from config.
LOOKS_NEEDED = 3
LOOKS_SPAN_SECONDS = 1.5
LOOK_GAP_SECONDS = 0.3

#: "Sure" is the app's one definition of sure: `AnchorGates`' score and margin.
SURE_SCORE = 0.60
SURE_MARGIN = 0.10

#: A child and an adult seen at the same door within this long are a pair
#: (owner decision 2, 15 Dec 2026). A child's row is decided once it has passed.
PAIR_SECONDS = 10.0

#: A face quiet this long is gone. A child who comes back later is a new visit
#: and a new row; one who steps out of view for a moment is the same visit.
FORGET_SECONDS = 30.0

#: An unknown face is the same one as last check when it is the nearest
#: unclaimed face within this (frame fractions) and was seen this recently.
UNKNOWN_DISTANCE = 0.15
UNKNOWN_GRACE_SECONDS = 1.5
# An unknown face this close (in face widths) to a held enrolled adult's last
# face is that adult's own face failing to match for a moment, not a person.
BESIDE_FACES = 1.5

#: Frames further apart than this mean the camera was not delivering.
STALL_SECONDS = 10.0

#: How long a window read from Settings is reused.
WINDOW_REUSE_SECONDS = 2.0

#: The face padding of a kept picture, as a fraction of the face box.
PICTURE_PAD = 0.25

#: Who can stand at a door and matter: children and adults are the pair, staff
#: are recognised only so they can be ignored.
DOOR_KINDS = frozenset({"Child", "Adult", "Staff"})

RESULTS = ("authorised", "notAuthorised", "notSure")
REASONS = ("permissionEnded", "notLinked", "noAdult", "twoAdults",
           "unknownFace", "lowScore")
DOORS = ("arrival", "pickup")
#: A door that reads only while an emergency roll call runs, and never pairs.
EXIT_DOOR = "exit"


# -- plain data --------------------------------------------------------------

@dataclass(frozen=True)
class ChildSeen:
    """A child held at the door. `first_at` is the first look of the visit."""

    child_id: str
    first_at: datetime
    last_at: datetime
    sure: bool
    score: float


@dataclass(frozen=True)
class AdultSeen:
    """An adult held at the door. `adult_id` is None for a face nobody
    enrolled (an unknown face), which is never "sure"."""

    adult_id: str | None
    first_at: datetime
    last_at: datetime
    sure: bool
    score: float | None = None


@dataclass(frozen=True)
class Verdict:
    """What the rules say about one child."""

    result: str                            # authorised | notAuthorised | notSure
    reason: str | None
    reason_date: date | None               # permissionEnded only
    sure: bool                             # both faces cleared the sure line
    adult_id: str | None                   # the one adult, when there was one
    adult_score: float | None = None
    keep_picture: bool = False             # unknownFace: keep the face crop


@dataclass(frozen=True)
class PickupDecision:
    """One decided row, for `PickupStore.record`. Names are snapshots: the row
    must still read right after the person is removed."""

    kind: str                              # arrival | pickup (the door)
    camera_id: str
    at: datetime                           # the child's first look
    local_date: str                        # the site's date, YYYY-MM-DD
    child_id: str
    child_name: str
    adult_id: str | None
    adult_name: str | None
    relation: str | None
    family: str | None
    result: str
    reason: str | None
    reason_date: date | None
    sure: bool
    child_score: float | None
    adult_score: float | None
    picture: bytes | None = None           # JPEG of an unknown face, or None


@dataclass(frozen=True)
class DoorBox:
    """One face on screen, for the overlay: geometry and a state. Never a
    name, never a kind of person."""

    x: float
    y: float
    w: float
    h: float
    state: str                             # sure | notSure | unknown


@dataclass(frozen=True)
class PickupReading:
    """What one door camera looked like on its last check."""

    watching: bool
    why: str | None = None                 # cameraOffline | doorNotSet |
    #                                        noWindow | outsideWindow |
    #                                        noRollCall (an exit door, idle)
    kind: str | None = None                # arrival | pickup | exit
    faces: int = 0                         # faces wide enough to count
    boxes: tuple[DoorBox, ...] = ()


# -- the pure rules ----------------------------------------------------------

class Looks:
    """Counts separate looks at one thing. The `AnchorAccumulator` idea with no
    person and no tracker: frames inside `gap` seconds of the look they fold
    into are the same look, and the face is *held* once there are `needed`
    looks spread over `span` seconds."""

    __slots__ = ("needed", "span", "gap", "count", "first_at", "last_at",
                 "_look_at")

    def __init__(self, needed: int = LOOKS_NEEDED,
                 span: float = LOOKS_SPAN_SECONDS,
                 gap: float = LOOK_GAP_SECONDS) -> None:
        self.needed, self.span, self.gap = needed, span, gap
        self.count = 0
        self.first_at: datetime | None = None
        self.last_at: datetime | None = None
        self._look_at: datetime | None = None

    def add(self, at: datetime) -> None:
        if self.first_at is None:
            self.first_at = self.last_at = self._look_at = at
            self.count = 1
            return
        self.last_at = at
        # The gap is measured from where the look began, never from the last
        # frame, or a continuous stream would fold forever (as in anchors).
        if (at - self._look_at).total_seconds() >= self.gap:
            self._look_at = at
            self.count += 1

    @property
    def held(self) -> bool:
        return (self.count >= self.needed and self.first_at is not None
                and (self.last_at - self.first_at).total_seconds() >= self.span)


def is_sure(score: float, runner_up: float,
            min_score: float = SURE_SCORE,
            min_margin: float = SURE_MARGIN) -> bool:
    """Does one look clear the sure line? A score and a margin to the
    runner-up: the best candidate being right behind the second means the two
    cannot be told apart."""
    # a hair of tolerance: 0.60 - 0.50 is 0.0999999... in floating point
    return (score + 1e-9 >= min_score
            and (score - runner_up) + 1e-9 >= min_margin)


def face_class(match) -> str:
    """What a gallery answer means at a door.

    `child` / `adult`: an enrolled person of that kind. `staff`: ignored.
    `unknown`: nobody enrolled looks like this face (below the threshold).
    `ambiguous`: it matched somebody but not clearly enough to say who (too
    close to call), or the gallery could not answer; counted as nothing, in
    either direction. Any other enrolled type (old `Student`, `Visitor`) is
    `other` and ignored too."""
    person = match.person
    if person is not None:
        return {"Child": "child", "Adult": "adult",
                "Staff": "staff"}.get(person.type, "other")
    if (match.reason or "").startswith("below threshold"):
        return "unknown"
    return "ambiguous"


def adults_within(child: ChildSeen, adults: Sequence[AdultSeen],
                  seconds: float = PAIR_SECONDS) -> list[AdultSeen]:
    """The adults seen within `seconds` of the child's first look.

    An adult counts when any of their time at the door overlaps the span from
    `seconds` before to `seconds` after that look: one who arrived a little
    before the child, one who came a few seconds after, and one who has been
    standing there all along."""
    start, end = child.first_at.timestamp() - seconds, \
        child.first_at.timestamp() + seconds
    return [a for a in adults
            if a.last_at.timestamp() >= start and a.first_at.timestamp() <= end]


def decide_pickup(child: ChildSeen, adults: Sequence[AdultSeen],
                  links: Mapping[str, date | None], today: date) -> Verdict:
    """The result for one child.

    `adults` are the adults at the same door within the pair window (use
    `adults_within`). `links` maps adult id to the last valid day (None: no end
    date) for the adults linked to THIS child; an adult missing from it is not
    linked. `today` is the site's local date.

    - none -> notSure / noAdult; two or more -> notSure / twoAdults (the
      adult is not named: the safe direction is a teacher's check);
    - one unknown face -> notSure / unknownFace, and its face crop is kept;
    - either face below the sure line -> notSure / lowScore, whatever the
      links say (never an alarm or a name claimed on weak evidence: rule 5);
    - one enrolled adult, not linked -> notAuthorised / notLinked;
    - linked but today is past the last valid day -> notAuthorised /
      permissionEnded and that day (the day itself still works);
    - linked and in date -> authorised.
    """
    if not adults:
        return Verdict("notSure", "noAdult", None, False, None)
    if len(adults) > 1:
        return Verdict("notSure", "twoAdults", None, False, None)
    adult = adults[0]
    both = child.sure and adult.sure
    if adult.adult_id is None:
        return Verdict("notSure", "unknownFace", None, False, None,
                       keep_picture=True)
    if not both:
        return Verdict("notSure", "lowScore", None, False, adult.adult_id,
                       adult.score)
    if adult.adult_id not in links:
        return Verdict("notAuthorised", "notLinked", None, both,
                       adult.adult_id, adult.score)
    until = links[adult.adult_id]
    if until is not None and today > until:
        return Verdict("notAuthorised", "permissionEnded", until, both,
                       adult.adult_id, adult.score)
    return Verdict("authorised", None, None, True, adult.adult_id, adult.score)


def in_window(local: datetime, start: str, end: str) -> bool:
    """Is the site's local time inside `HH:MM`..`HH:MM`? The end minute is
    included. A window that ends before it starts runs through midnight.
    `AreaError` for a time that is not `HH:MM`."""
    a, b = parse_hhmm(start), parse_hhmm(end)
    now = local.time().replace(second=0, microsecond=0)
    if a <= b:
        return a <= now <= b
    return now >= a or now <= b


def face_crop(image: np.ndarray, x: int, y: int, w: int, h: int,
              pad: float = PICTURE_PAD) -> np.ndarray:
    """Only the face, with a margin, clamped to the frame. Never the frame."""
    height, width = image.shape[:2]
    px, py = int(w * pad), int(h * pad)
    x1, y1 = max(0, x - px), max(0, y - py)
    x2, y2 = min(width, x + w + px), min(height, y + h + py)
    return image[y1:y2, x1:x2]


def encode_jpeg(picture: np.ndarray, quality: int = 90) -> bytes | None:
    """JPEG bytes, or None when it would not encode. Never raises."""
    try:
        import cv2
        if picture is None or picture.size == 0:
            return None
        ok, buffer = cv2.imencode(".jpg", picture,
                                  [cv2.IMWRITE_JPEG_QUALITY, quality])
        return buffer.tobytes() if ok else None
    except Exception:  # noqa: BLE001 - the row matters, the picture does not
        return None


# -- the worker --------------------------------------------------------------

@dataclass
class _Run:
    """One enrolled face held at a door: who it matched, and how often.
    Counts and times; no image, no vector."""

    kind: str                              # child | adult | staff (staff: roll call only)
    person_id: str
    seen: Looks
    sure_looks: Looks
    best: float = 0.0
    decided: bool = False
    # Where the face last was, as fractions of the frame: centre x, centre y,
    # width, height. Numbers only, so a stranger held right beside it can be
    # told apart from a second adult.
    last_box: tuple[float, float, float, float] | None = None

    @property
    def sure(self) -> bool:
        return self.sure_looks.held


@dataclass
class _Unknown:
    """A face nobody enrolled, followed to the next check by position only."""

    seen: Looks
    x: float
    y: float
    last_at: datetime
    area: int = 0
    crop: np.ndarray | None = None         # the largest face crop seen
    counted: bool = False                  # already counted in a roll call


def _beside(unknown: "_Unknown", boxes) -> bool:
    """True when an unknown face sits right against an enrolled adult's last
    face: a flickering match of the same person, not a second adult."""
    for cx, cy, w, h in boxes:
        if (abs(unknown.x - cx) <= BESIDE_FACES * w
                and abs(unknown.y - cy) <= BESIDE_FACES * h):
            return True
    return False


@dataclass
class _Door:
    runs: dict = field(default_factory=dict)      # person_id -> _Run
    unknowns: list = field(default_factory=list)
    kind: str | None = None
    last_at: datetime | None = None
    #: True: pickup pairing runs here. False: only a roll call is reading
    #: (outside the window, or an exit door) and no row is ever written.
    pair: bool = True


class PickupWorker(FeatureWorker[PickupReading]):
    """Watches door cameras and writes one decision per child.

    Callbacks and lookups (each may be None; a failing callback is logged
    without a word about who was involved):

    - `door_of(camera_id) -> "arrival" | "pickup" | None`: the door's kind.
      None: not set, so nothing is recognised there.
    - `window_of(kind) -> (from, to) | None`: `HH:MM` times of the site's day.
      None: no window, so the door is not watched. Outside it a frame returns
      before any model call.
    - `links` (`identity.links.PersonLinks`): who may collect whom, and the
      profile snapshots. `gallery` and `pipeline`: the face pipeline and the
      gallery, nothing else.
    - `on_pickup(PickupDecision)`: one child was decided.
    - `rollcall_on() -> bool`: is an emergency roll call running? Called on
      every frame, so it must be cheap (an in-memory flag). None: never.
    - `on_exit_seen(camera_id, person_id, at, score)`: a child or a staff
      member held a sure face at a door during a call; once per person per
      call. `on_unknown_seen(camera_id, at)`: an unknown face was held at a
      door during a call (a count, nothing more).
    """

    def __init__(
        self,
        bus,
        cameras: list[str],
        pipeline=None,
        gallery=None,
        links=None,
        rate_hz: float = 5.0,
        boost_hz: float = 12.0,
        clock=None,
        gates: AnchorGates | None = None,
        door_of: Callable[[str], str | None] | None = None,
        window_of: Callable[[str], tuple[str, str] | None] | None = None,
        on_pickup: Callable[[PickupDecision], None] | None = None,
        rollcall_on: Callable[[], bool] | None = None,
        on_exit_seen: Callable[[str, str, datetime, float], None] | None = None,
        on_unknown_seen: Callable[[str, datetime], None] | None = None,
    ) -> None:
        super().__init__("pickup", bus, cameras, rate_hz, boost_hz)
        self.pipeline = pipeline
        self.gallery = gallery
        self.links = links
        self._clock = clock
        self.gates = gates or AnchorGates()
        self.door_of = door_of
        self.window_of = window_of
        self.on_pickup = on_pickup
        self.rollcall_on = rollcall_on
        self.on_exit_seen = on_exit_seen
        self.on_unknown_seen = on_unknown_seen
        #: People already reported in the call that runs. Emptied whenever a
        #: frame arrives and no call runs, so the next call starts clean.
        self._reported: set[str] = set()
        self._reported_lock = threading.Lock()
        self.device = "cpu"
        self._doors: dict[str, _Door] = {}
        self._windows: dict[str, tuple[datetime, tuple[str, str] | None]] = {}

    # -- one frame ------------------------------------------------------------

    def analyse(self, frame: Frame) -> PickupReading:
        camera_id, now = frame.camera_id, frame.captured_at
        kind = self.door_of(camera_id) if self.door_of else None
        calling = self._calling()
        if not calling and self._reported:
            with self._reported_lock:
                self._reported.clear()
        why, pair = self._plan(frame, kind, calling)
        door = self._doors.get(camera_id)
        if why is not None:
            # BEFORE any model call: a door nobody watches costs nothing.
            if door is not None:
                self._flush(camera_id, door)
                del self._doors[camera_id]
            return PickupReading(False, why, kind)

        if door is None:
            door = self._doors[camera_id] = _Door()
        elif door.pair != pair:
            # Pairing started or stopped (the window opened or closed in the
            # middle of a call): decide what was held, and start clean.
            self._flush(camera_id, door)
            door = self._doors[camera_id] = _Door()
        if (door.last_at is not None
                and (now - door.last_at).total_seconds() > STALL_SECONDS):
            # The camera stopped delivering. Decide what was seen; whatever
            # arrives from now on is a new visit.
            self._flush(camera_id, door)
            door = self._doors[camera_id] = _Door()
        door.kind, door.last_at, door.pair = kind, now, pair

        boxes = self._look(frame, door, calling)
        self._expire(camera_id, door, now)
        if pair:
            self._decide_due(camera_id, door, now)
        if calling:
            self._report(camera_id, door, now)
        return PickupReading(True, None, kind, len(boxes), tuple(boxes))

    def _calling(self) -> bool:
        if self.rollcall_on is None:
            return False
        try:
            return bool(self.rollcall_on())
        except Exception:
            log.exception("the roll call switch could not be read")
            return False

    def _plan(self, frame: Frame, kind: str | None,
              calling: bool) -> tuple[str | None, bool]:
        """`(why not, pair)`: why this frame is not read at all (None: read it),
        and whether pickup pairing runs on it.

        A call opens every door kind, outside its window too, but outside the
        window it only reads (no pairing, no row). An exit door reads only
        during a call and never pairs."""
        if frame.is_stale:
            return "cameraOffline", False
        if kind == EXIT_DOOR:
            return (None, False) if calling else ("noRollCall", False)
        why = self._why_not(frame, kind)
        if why is None:
            return None, True
        if calling and kind in DOORS:
            return None, False
        return why, False

    def _why_not(self, frame: Frame, kind: str | None) -> str | None:
        if frame.is_stale:
            return "cameraOffline"
        if kind not in DOORS:
            return "doorNotSet"
        window = self._window(kind, frame.captured_at)
        if window is None:
            return "noWindow"
        local = (self._clock.local(frame.captured_at)
                 if self._clock is not None else frame.captured_at)
        try:
            inside = in_window(local, window[0], window[1])
        except AreaError:
            return "noWindow"
        return None if inside else "outsideWindow"

    def _window(self, kind: str, now: datetime):
        if self.window_of is None:
            return None
        cached = self._windows.get(kind)
        if (cached is not None
                and abs((now - cached[0]).total_seconds()) < WINDOW_REUSE_SECONDS):
            return cached[1]
        try:
            value = self.window_of(kind)
        except Exception:
            log.exception("a pickup window lookup failed")
            value = None
        self._windows[kind] = (now, value)
        return value

    # -- faces ------------------------------------------------------------------

    def _look(self, frame: Frame, door: _Door,
              calling: bool = False) -> list[DoorBox]:
        if self.pipeline is None or self.gallery is None:
            return []
        now = frame.captured_at
        width, height = frame.width, frame.height
        boxes: list[DoorBox] = []
        claimed: list[tuple[float, float, int, int, int, int]] = []
        for obs in self.pipeline.observe(frame.image):
            face = obs.face
            if (obs.embedding is None or face.w < MIN_FACE_PIXELS
                    or face.h < MIN_FACE_PIXELS):
                continue                      # too far to name: never matched
            match = self.gallery.match(obs.embedding, obs.model,
                                       kinds=DOOR_KINDS)
            what = face_class(match)
            geometry = (face.x / width, face.y / height,
                        face.w / width, face.h / height)
            if what in ("child", "adult"):
                sure = is_sure(match.score, match.runner_up,
                               self.gates.score, self.gates.margin)
                self._feed(door, what, match.person.id, now, sure, match.score)
                door.runs[match.person.id].last_box = (
                    geometry[0] + geometry[2] / 2,
                    geometry[1] + geometry[3] / 2, geometry[2], geometry[3])
                boxes.append(DoorBox(*geometry, "sure" if sure else "notSure"))
            elif what == "staff" and calling:
                # Staff are ignored at a door, except during a roll call:
                # then they are people to find, never a pair.
                sure = is_sure(match.score, match.runner_up,
                               self.gates.score, self.gates.margin)
                self._feed(door, "staff", match.person.id, now, sure, match.score)
                boxes.append(DoorBox(*geometry, "sure" if sure else "notSure"))
            elif what == "unknown":
                claimed.append((face.x + face.w / 2, face.y + face.h / 2,
                                face.x, face.y, face.w, face.h))
                boxes.append(DoorBox(*geometry, "unknown"))
        self._feed_unknown(door, frame, claimed, keep_crops=door.pair)
        return boxes

    def _gates_looks(self) -> Looks:
        g = self.gates
        return Looks(g.matches, g.seconds, g.gap_seconds)

    def _feed(self, door: _Door, kind: str, person_id: str, now: datetime,
              sure: bool, score: float) -> None:
        run = door.runs.get(person_id)
        if run is None:
            run = door.runs[person_id] = _Run(
                kind, person_id, self._gates_looks(), self._gates_looks())
        run.seen.add(now)
        if sure:
            run.sure_looks.add(now)
        run.best = max(run.best, score)

    def _feed_unknown(self, door: _Door, frame: Frame, faces,
                      keep_crops: bool = True) -> None:
        """Follow unknown faces between checks by their nearest centre."""
        now = frame.captured_at
        width, height = frame.width, frame.height
        live = [u for u in door.unknowns
                if (now - u.last_at).total_seconds() <= UNKNOWN_GRACE_SECONDS]
        matched = match_nearest(
            [(u.x, u.y) for u in live],
            [(cx / width, cy / height) for cx, cy, *_ in faces],
            UNKNOWN_DISTANCE)
        for (cx, cy, x, y, w, h), j in zip(faces, matched):
            if j is None:
                unknown = _Unknown(self._gates_looks(), 0.0, 0.0, now)
                door.unknowns.append(unknown)
            else:
                unknown = live[j]
            unknown.x, unknown.y, unknown.last_at = cx / width, cy / height, now
            unknown.seen.add(now)
            if keep_crops and w * h > unknown.area:
                crop = face_crop(frame.image, x, y, w, h)
                if crop.size:
                    unknown.area, unknown.crop = w * h, crop.copy()

    # -- time ---------------------------------------------------------------------

    def _expire(self, camera_id: str, door: _Door, now: datetime) -> None:
        """Forget faces quiet for `FORGET_SECONDS`; a held child not yet
        decided is decided first."""
        for pid in [p for p, r in door.runs.items()
                    if (now - r.seen.last_at).total_seconds() > FORGET_SECONDS]:
            run = door.runs[pid]
            if run.kind == "child" and run.seen.held and not run.decided:
                self._decide(camera_id, door, run, now)
            del door.runs[pid]
        door.unknowns = [u for u in door.unknowns
                         if (now - u.seen.last_at).total_seconds() <= FORGET_SECONDS
                         and (u.seen.held
                              or (now - u.last_at).total_seconds()
                              <= UNKNOWN_GRACE_SECONDS)]

    def _decide_due(self, camera_id: str, door: _Door, now: datetime) -> None:
        for run in list(door.runs.values()):
            if (run.kind == "child" and run.seen.held and not run.decided
                    and (now - run.seen.first_at).total_seconds() >= PAIR_SECONDS):
                self._decide(camera_id, door, run, now)

    def _flush(self, camera_id: str, door: _Door) -> None:
        """The door can no longer be watched: decide every held child on what
        was seen so far. Missing an adult who might have come in the next few
        seconds can only make a row "not sure", the safe direction."""
        at = door.last_at
        if at is None:
            return
        for run in list(door.runs.values()):
            if run.kind == "child" and run.seen.held and not run.decided:
                self._decide(camera_id, door, run, at)
        door.runs.clear()
        door.unknowns.clear()

    def _closing(self, camera_id: str) -> None:
        # On this camera's own thread, as it stops: decide what was seen.
        door = self._doors.pop(camera_id, None)
        if door is not None:
            self._flush(camera_id, door)
        super()._closing(camera_id)

    # -- the roll call ---------------------------------------------------------------

    def _report(self, camera_id: str, door: _Door, now: datetime) -> None:
        """Hand over who held a sure face at this door, once per person per
        call, and count unknown faces. Children and staff only: an adult is not
        on the roll. Nothing here is logged, and the callbacks get ids only."""
        if self.on_exit_seen is not None:
            for run in list(door.runs.values()):
                if run.kind not in ("child", "staff") or not run.sure:
                    continue
                with self._reported_lock:
                    if run.person_id in self._reported:
                        continue
                    self._reported.add(run.person_id)
                try:
                    self.on_exit_seen(camera_id, run.person_id, now, run.best)
                except Exception:
                    # Let the next frame try again; the hand mark is the fallback.
                    with self._reported_lock:
                        self._reported.discard(run.person_id)
                    log.warning("a roll call mark could not be written")
        if self.on_unknown_seen is not None:
            for unknown in door.unknowns:
                if unknown.seen.held and not unknown.counted:
                    unknown.counted = True
                    try:
                        self.on_unknown_seen(camera_id, now)
                    except Exception:
                        log.warning("a roll call count could not be written")

    # -- a decision ---------------------------------------------------------------

    def _decide(self, camera_id: str, door: _Door, run: _Run,
                now: datetime) -> None:
        run.decided = True
        if (self.gallery is None or self.links is None
                or door.kind not in DOORS or not door.pair):
            return
        child = self.gallery.person(run.person_id)
        if child is None:
            return                              # removed since: no one to name
        seen = ChildSeen(run.person_id, run.seen.first_at, run.seen.last_at,
                         run.sure, run.best)
        adults: list[AdultSeen] = []
        crops: list[np.ndarray | None] = []
        for other in door.runs.values():
            if other.kind == "adult" and other.seen.held \
                    and self.gallery.person(other.person_id) is not None:
                adults.append(AdultSeen(other.person_id, other.seen.first_at,
                                        other.seen.last_at, other.sure,
                                        other.best))
                crops.append(None)
        held_boxes = [r.last_box for r in door.runs.values()
                      if r.kind == "adult" and r.seen.held
                      and r.last_box is not None]
        for unknown in door.unknowns:
            if unknown.seen.held and not _beside(unknown, held_boxes):
                adults.append(AdultSeen(None, unknown.seen.first_at,
                                        unknown.seen.last_at, False))
                crops.append(unknown.crop)
        near = adults_within(seen, adults)
        crop_of = {id(a): c for a, c in zip(adults, crops)}

        today = self._today(now)
        try:
            verdict = decide_pickup(
                seen, near, self.links.links_for_child(run.person_id), today)
        except Exception:
            log.exception("a pickup decision failed")
            return

        adult = (self.gallery.person(verdict.adult_id)
                 if verdict.adult_id else None)
        extra = self.links.extra(verdict.adult_id) if verdict.adult_id else None
        picture = None
        if verdict.keep_picture and len(near) == 1:
            picture = encode_jpeg(crop_of.get(id(near[0])))
        decision = PickupDecision(
            kind=door.kind, camera_id=camera_id, at=run.seen.first_at,
            local_date=today.isoformat(), child_id=run.person_id,
            child_name=child.name,
            adult_id=adult.id if adult else None,
            adult_name=adult.name if adult else None,
            relation=extra.relation if extra else None,
            family=extra.family if extra else None,
            result=verdict.result, reason=verdict.reason,
            reason_date=verdict.reason_date, sure=verdict.sure,
            child_score=run.best, adult_score=verdict.adult_score,
            picture=picture)
        if self.on_pickup is not None:
            try:
                self.on_pickup(decision)
            except Exception:
                log.exception("a pickup callback failed")

    def _today(self, now: datetime) -> date:
        if self._clock is not None:
            return date.fromisoformat(self._clock.local_date(now))
        return now.date()

    # -- reading ---------------------------------------------------------------------

    def watching_cameras(self) -> int:
        """Door cameras inside their window on their last fresh check."""
        count = 0
        for camera_id in list(self.cameras):
            reading = self.payload(camera_id)
            if reading is not None and reading.watching:
                count += 1
        return count
