"""Follow each person, and count what they reach for.

This is the half of the problem that does **not** need to see the item, which
is why it exists separately.  Measured on a real shop clip at 768x432:

    tracking a person        works   - IDs held 202/219 and 200/219 frames
    seeing what is in a hand fails   - 3%, because the item is ~16 px

So this module counts **reaches into a shelf**, not items.  A reach is a
geometric fact -- a wrist crossed into a marked region and came out again --
and geometry survives low resolution in a way that recognition does not.

What this is not
----------------
**It is not theft detection, and it must not become it.**  The sibling project
measured pose-based concealment honestly and got AUC 0.6373, falling to 0.5857
with a confidence interval containing 0.5 on footage it had not seen, and 0% of
thefts caught at any tolerable false-alert rate.  Its own summary: *pocketing
your own phone and concealing an unpaid item are the same seventeen joint
positions.*

Counting reaches is a description of what happened.  Deciding what a reach
meant is the thing that already failed, and nothing here does it.

Upgrading later
---------------
When footage arrives with enough pixels on the hand (shoulders >= 50 px, so the
item crop clears the 30 px floor measured in docs/DATA_NOTES.md), the event
that increments the count changes from "wrist entered a zone" to "an item
appeared in the hand" -- `takevspay/hands.py::item_in_hand`.  Nothing else in
this file changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# A wrist must be inside a zone this many processed frames before it counts as
# a reach.  One stray frame of a mis-placed keypoint is not a reach, and at
# 30 fps three frames is a tenth of a second -- shorter than any real one.
MIN_FRAMES_IN = 3

# And out for this many before the next reach can count.  Without it, a hand
# hovering on the boundary flickers and scores a reach per frame.
MIN_FRAMES_OUT = 8

# How long a person who has vanished keeps their number.
#
# The idea is borrowed from VisionGuard's `engine/vg/infer/tracking.py`, which
# states the trade-off exactly: long enough to survive someone passing behind
# a pillar, short enough that a different person arriving later does not
# inherit the number -- because inheriting a number would put one person's
# count onto another, which is the worst thing this file could do.
LOST_SECONDS = 6.0


@dataclass(frozen=True)
class Zone:
    """A named rectangle in frame coordinates: a shelf, a rack, a chiller."""

    name: str
    box: tuple[int, int, int, int]

    def holds(self, point: tuple[float, float]) -> bool:
        x0, y0, x1, y1 = self.box
        return x0 <= point[0] <= x1 and y0 <= point[1] <= y1


@dataclass
class Reach:
    """One completed reach: who, where, and the frames it spanned.

    A span rather than an instant, for the same reason shelf events carry
    brackets: the hand was in there for a stretch, and reporting the middle of
    it as "the moment" would be a precision the observation does not have.
    """

    person: int
    zone: str
    first_frame: int
    last_frame: int

    @property
    def frames(self) -> int:
        return self.last_frame - self.first_frame + 1


@dataclass
class PersonState:
    """What is known about one tracked person, so far."""

    person: int
    reaches: list[Reach] = field(default_factory=list)
    _zone: str | None = None
    _in_since: int | None = None
    _frames_in: int = 0
    _frames_out: int = 0
    _counted: bool = False
    last_seen: int = 0

    @property
    def count(self) -> int:
        return len(self.reaches)


class ReachCounter:
    """Turns a stream of (person, wrist positions) into per-person counts.

    Deliberately free of video, models and widgets: it takes points and frame
    numbers and returns records.  That is what makes it testable without a
    camera, and `tests/test_people.py` drives it entirely with made-up points.
    """

    def __init__(self, zones: list[Zone], min_in: int = MIN_FRAMES_IN,
                 min_out: int = MIN_FRAMES_OUT):
        self.zones = zones
        self.min_in = min_in
        self.min_out = min_out
        self.people: dict[int, PersonState] = {}

    def zone_for(self, points: list[tuple[float, float]]) -> str | None:
        """The first zone holding any of these wrists, or None."""
        for zone in self.zones:
            for point in points:
                if zone.holds(point):
                    return zone.name
        return None

    def update(self, frame: int, person: int,
               wrists: list[tuple[float, float]],
               extended: bool = True) -> Reach | None:
        """One person, one frame.  Returns a `Reach` on the frame it completes.

        The count rises when the hand comes **out**, not when it goes in.  A
        hand still inside the shelf has not finished doing whatever it is
        doing, and counting on the way in would count a single long reach as
        one event at the moment it is least certain.
        """
        state = self.people.setdefault(person, PersonState(person=person))
        state.last_seen = frame
        # A wrist inside the rectangle is not enough.  Seen from above, a
        # person standing beside a shelf has their wrists geometrically inside
        # it while doing nothing at all -- measured on the Getty clip as a
        # single "reach" lasting twelve seconds.  `extended` is the caller's
        # judgement that the arm is actually out, and both must hold.
        inside = self.zone_for(wrists) if extended else None

        if inside is not None:
            state._frames_out = 0
            if state._zone == inside:
                state._frames_in += 1
            else:
                state._zone = inside
                state._frames_in = 1
                state._in_since = frame
                state._counted = False
            return None

        # Outside every zone.
        state._frames_out += 1
        if (state._zone is not None and not state._counted
                and state._frames_in >= self.min_in
                and state._frames_out >= self.min_out):
            reach = Reach(person=person, zone=state._zone,
                          first_frame=state._in_since or frame,
                          last_frame=frame - state._frames_out)
            state.reaches.append(reach)
            state._counted = True
            state._zone = None
            state._frames_in = 0
            return reach

        if state._frames_out >= self.min_out:
            # A touch too brief to count.  Forgotten rather than carried.
            state._zone = None
            state._frames_in = 0
        return None

    def count_for(self, person: int) -> int:
        state = self.people.get(person)
        return state.count if state else 0

    def totals(self) -> dict[int, int]:
        """Per person, never summed.

        There is no grand total here on purpose.  A single number across
        everyone in shot answers no question anybody has, and it is one short
        step from reading as a scoreboard.
        """
        return {pid: s.count for pid, s in sorted(self.people.items())}

    def retire(self, frame: int, fps: float,
               lost_seconds: float = LOST_SECONDS) -> list[int]:
        """Forget people gone longer than the lost-track window.

        Their counts go with them.  Keeping a stale number alive risks the
        next arrival inheriting it, and a count on the wrong person is worse
        than no count at all.
        """
        limit = lost_seconds * (fps or 30.0)
        gone = [pid for pid, s in self.people.items()
                if frame - s.last_seen > limit]
        for pid in gone:
            del self.people[pid]
        return gone


def load_zones(records: list[dict]) -> list[Zone]:
    """Zones from a plain JSON list: `[{"name": ..., "box": [x0,y0,x1,y1]}]`.

    Drawn once by hand because the camera does not move.  A fixed camera is
    the one assumption this whole approach leans on, and it is worth saying
    out loud: point the camera somewhere else and the zones are wrong, with no
    error to announce it.
    """
    return [Zone(name=r["name"], box=tuple(r["box"])) for r in records]
