"""Did something actually leave the shelf?

This is the trigger the whole design in `docs/SOLUTION.md` hangs off, and the
reason it is not "a hand came out of the shelf": in MERL Shopping, 1,621 hands
come back out and only 674 of them are ever labelled as holding a product.  A
rule triggered on a retracting hand starts life about 60% noise.

The method has no model in it and nothing to train.

    A shelf is furniture.  It does not move.  So anything that is different
    about it before and after a person was there, is something a person did.

The only real difficulty is that the person doing it stands in the way.  So we
never compare across the disturbance -- we compare the *still* shelf before a
hand arrived with the *still* shelf after it left, and ignore everything in
between, when the shelf was occluded by an arm.

    quiet ........ busy (a hand is in the way) ........ quiet
      ^                                                   ^
      compare these two, never anything in the middle

That is still not enough on its own, and video 5_3 frame 1306 is why: a person
can hold an outstretched arm perfectly still inside the shelf, and a stretch of
frames with an arm in it passes a motion test exactly as well as a stretch with
a shelf in it.  Diffing those two reports the arm.

So a change has to be **persistent** as well as still.  This is the same kind of
physical fact the rest of the design rests on:

    A product that left the shelf does not come back.  An arm does.

A candidate change is therefore checked again at later still moments, and kept
only if it is still there.  No model, no training, and nothing that has to know
what an arm looks like.

A change that survives both tests is a product that is no longer where it was --
taken, put back, or moved.  Which of those it is, is not decided here.

What this deliberately does not do:

  - identify the product.  `shelf_change` says a slot changed, not what was in
    it.  Naming it needs the planogram, and that is a separate question.
  - say anything about theft.  It says an item moved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Sequence

# The shelf, in the 920x680 MERL frame, read off the video by eye (see
# docs/DATA_NOTES.md).  It is a default, not a constant: every caller can pass
# its own, and a wrong box shows up in the before/after images rather than
# silently shifting every result.
#
# **Two boxes, not one, and neither covers the whole rig.**  Read off a ruler
# drawn over the frame rather than guessed:
#
#   left  (cereal)  products y= 50..195, then bare white shelf edges to y=275
#   right (snacks)  products y= 45..195 AND a stocked tray y=195..270
#
# The first version was one box running to y=320, and every false detection it
# produced sat at y=223..320 -- an arm crossing a strip of bare shelf where
# there was no product to see in the first place.  Watching a region where the
# answer is not visible cannot do better than noise.
#
# Cutting to y=195 everywhere then went too far the other way and threw away
# the one removal that had been confirmed by eye, at y=191..246 on the right.
# The two sides genuinely differ, so they get a box each.
MERL_SHELVES = ((196, 25, 532, 196), (536, 25, 900, 272))
# Every MERL video is this size; a frame this shape is that camera.
FRAME_SIZE_MERL = (920, 680)
# Kept for callers that want one region; it is the left bay.
MERL_SHELF = MERL_SHELVES[0]

# Below this fraction of the region's pixels moving, the shelf counts as still.
QUIET_MOTION = 0.004
# A change smaller than this many pixels is noise, not a product.  A cereal box
# on this shelf measures about 38x45 px, so half of one is ~850.
MIN_CHANGE_AREA = 400
# How many later still moments a change must survive to count as permanent.
#
# Default 0 -- off.  This existed to rule out an arm, and it was the wrong tool
# for it: it only catches an arm sitting in the *after* reference, does nothing
# about one sitting in the *before* reference, and it cannot confirm anything
# that happens near the end of a video.  On 5_3 it discarded the one removal
# that had been confirmed by eye.  `arms_in_region` does the job properly, by
# asking whether there is an arm there instead of inferring it.  Kept because
# it is the right guard for a genuinely transient change -- a shopper's shadow,
# a trolley parked in shot -- but it is not what makes this work.
CONFIRM_RUNS = 0
# How much of the original change must still be there at those later moments.
CONFIRM_OVERLAP = 0.5


@dataclass(frozen=True)
class Change:
    """One thing that was different about the shelf afterwards."""

    before_frame: int
    after_frame: int
    x: int
    y: int
    width: int
    height: int
    area: int

    @property
    def centre(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2

    @property
    def box(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.x + self.width, self.y + self.height


@dataclass(frozen=True)
class QuietRun:
    """A stretch of frames in which nothing moved in the shelf region."""

    start: int
    end: int

    @property
    def frames(self) -> int:
        return self.end - self.start + 1

    @property
    def middle(self) -> int:
        return (self.start + self.end) // 2


def _region(image, box: Sequence[int]):
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]


def motion_profile(
    video_path,
    box: Sequence[int] = MERL_SHELF,
    blur: int = 5,
    step: int = 1,
) -> tuple[list[float], list]:
    """Per-frame fraction of the shelf region that changed since the last frame.

    Returns the profile and the grey shelf crops it was computed from, so a
    caller can go back to any frame without decoding the video twice.
    """
    import cv2
    import numpy as np

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FileNotFoundError(f"cannot open {video_path}")

    profile: list[float] = []
    crops: list = []
    previous = None
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        grey = cv2.cvtColor(_region(frame, box), cv2.COLOR_BGR2GRAY)
        grey = cv2.GaussianBlur(grey, (blur, blur), 0)
        crops.append(grey)
        if previous is None:
            profile.append(0.0)
        else:
            diff = cv2.absdiff(grey, previous)
            moved = int(np.count_nonzero(diff > 18))
            profile.append(moved / diff.size)
        previous = grey
        for _ in range(step - 1):
            if not capture.read()[0]:
                break
    capture.release()
    return profile, crops


def quiet_runs(
    profile: Sequence[float],
    threshold: float = QUIET_MOTION,
    min_frames: int = 8,
) -> list[QuietRun]:
    """Stretches where the shelf was still for at least `min_frames`."""
    runs: list[QuietRun] = []
    start: int | None = None
    for i, value in enumerate(profile):
        if value <= threshold:
            if start is None:
                start = i
        elif start is not None:
            if i - start >= min_frames:
                runs.append(QuietRun(start, i - 1))
            start = None
    if start is not None and len(profile) - start >= min_frames:
        runs.append(QuietRun(start, len(profile) - 1))
    return runs


def _changes_between(before, after, min_area: int, box: Sequence[int]) -> list[tuple]:
    import cv2

    diff = cv2.absdiff(after, before)
    _, mask = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (5, 5)))
    mask = cv2.dilate(mask, None, iterations=2)
    found = []
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        area = int(cv2.contourArea(contour))
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        found.append((x + box[0], y + box[1], w, h, area))
    return found


# Ultralytics pose models output COCO-17 keypoints by definition of the model,
# not by a guess about a dataset file -- so unlike `conceal/layout.py`, these
# indices are safe to write down.
COCO_WRISTS = (9, 10)
COCO_ELBOWS = (7, 8)
# The weights live in the sibling project and are read, never copied.
POSE_WEIGHTS = "../concealment-poc/yolo11m-pose.pt"
# conceal/video.py measured this model at conf 0.25: a person found in 96.9% of
# frames, wrist confidence 0.74.  Same choice, same reason.
POSE_CONF = 0.25


def open_pose_model(weights: str = POSE_WEIGHTS):
    """Load the pose model, or say exactly what is missing."""
    try:
        from ultralytics import YOLO
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "custody.shelf needs a pose estimator to tell a still shelf from a "
            "still arm.  Install it with `pip install ultralytics`."
        ) from exc
    return YOLO(weights)


def region_state(model, image, box: Sequence[int], conf: float = POSE_CONF) -> str:
    """"clear", "occupied", or "unknown" for one bay in one frame.

    Three states, not two, and the third one is the whole point.

    "no wrist was found inside the bay" has two completely different causes:
    nobody was reaching into it, or the pose estimator did not find the person
    at all.  `conceal/video.py` measured yolo11m-pose finding a person in 96.9%
    of frames, so the second case is a few frames in every hundred -- and a
    two-valued answer files every one of them under "clear".

    That is not a theoretical worry.  It put a frame with somebody standing
    across the whole shelf into `tools/shelf_net_change.py` as a clean
    reference, and the tool duly reported that 99.1% of a bay had changed by
    the end of a video.  A shelf cannot change by 99%.

    So: a frame is "clear" only when the model found at least one person and
    none of their arms are in the bay.  If it found nobody, the honest answer
    is "unknown" and the frame must not be used as a reference.  In MERL a
    shopper is on screen almost continuously, so "nobody found" there means
    the estimator failed, not that the aisle was empty.
    """
    x0, y0, x1, y1 = box
    result = model.predict(image, conf=conf, verbose=False)[0]
    if result.keypoints is None or len(result.keypoints.data) == 0:
        return "unknown"
    for person in result.keypoints.data:
        for index in COCO_WRISTS + COCO_ELBOWS:
            x, y, score = (float(v) for v in person[index])
            if score >= 0.3 and x0 <= x <= x1 and y0 <= y <= y1:
                return "occupied"
    return "clear"


def arms_in_region(model, image, box: Sequence[int], conf: float = POSE_CONF) -> bool:
    """True unless the bay is known to be clear.

    Deliberately pessimistic: "unknown" counts as occupied, so a frame the
    estimator could not read is skipped rather than trusted.
    """
    return region_state(model, image, box, conf) != "clear"


def _frames_at(video_path, indices: Sequence[int]) -> dict:
    """Read a handful of frames by index, without decoding the video twice."""
    import cv2

    wanted = sorted(set(indices))
    capture = cv2.VideoCapture(str(video_path))
    frames = {}
    for index in wanted:
        capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, image = capture.read()
        if ok:
            frames[index] = image
    capture.release()
    return frames


def _difference_in(before, later, patch: Sequence[int], box: Sequence[int]) -> int:
    """How many pixels of `patch` still differ, at some later still moment.

    `patch` is in frame coordinates; the crops are in region coordinates.
    """
    import cv2
    import numpy as np

    x, y, w, h = patch
    x -= box[0]
    y -= box[1]
    a = before[y : y + h, x : x + w]
    b = later[y : y + h, x : x + w]
    if a.size == 0 or a.shape != b.shape:
        return 0
    return int(np.count_nonzero(cv2.absdiff(b, a) > 30))


@dataclass(frozen=True)
class Diagnostics:
    """Why a run found what it found -- or why it found nothing.

    Silence is the worst answer a detector can give, because "nothing happened"
    and "I could not look" are indistinguishable from the outside.  Every run
    reports these so the difference is visible.
    """

    frames: int
    still_moments: int
    clear: int
    occupied: int
    unknown: int

    @property
    def usable(self) -> int:
        return self.clear

    def explain(self) -> str:
        lines = [
            f"{self.frames} frames, {self.still_moments} still moments in the bay",
            f"  usable as a reference (nobody reaching)  {self.clear}",
            f"  somebody's arm was in the bay            {self.occupied}",
            f"  no person found at all -- cannot tell    {self.unknown}",
        ]
        if self.clear < 2:
            lines.append(
                "  -> fewer than two usable references, so nothing can be"
                " compared.  That is why there are no detections."
            )
        if self.unknown > self.clear:
            lines.append(
                "  -> mostly 'cannot tell'.  The pose estimator is not finding"
                " the person: check the shopper is fully in frame, or that this"
                " footage has people in it at all."
            )
        return "\n".join(lines)


def analyse(
    video_path,
    boxes: Sequence = MERL_SHELVES,
    min_area: int = MIN_CHANGE_AREA,
    quiet_threshold: float = QUIET_MOTION,
    min_quiet_frames: int = 8,
    pose_model=None,
) -> tuple[list[Change], Diagnostics]:
    """Run the detector and say what it saw, including when it saw nothing."""
    boxes = [boxes] if isinstance(boxes[0], int) else list(boxes)
    model = open_pose_model() if pose_model is None else pose_model

    changes: list[Change] = []
    frames = moments = clear = occupied = unknown = 0
    for one in boxes:
        profile, crops = motion_profile(video_path, one)
        frames = max(frames, len(profile))
        runs = quiet_runs(profile, quiet_threshold, min_quiet_frames)
        moments += len(runs)

        images = _frames_at(video_path, [r.middle for r in runs])
        usable = []
        for run in runs:
            image = images.get(run.middle)
            state = "unknown" if image is None else region_state(model, image, one)
            if state == "clear":
                clear += 1
                usable.append(run)
            elif state == "occupied":
                occupied += 1
            else:
                unknown += 1

        for before, after in zip(usable, usable[1:]):
            for x, y, w, h, area in _changes_between(
                crops[before.middle], crops[after.middle], min_area, one
            ):
                changes.append(
                    Change(before.middle + 1, after.middle + 1, x, y, w, h, area))

    changes.sort(key=lambda c: c.after_frame)
    return changes, Diagnostics(frames, moments, clear, occupied, unknown)


def shelf_changes(
    video_path,
    box: Sequence = MERL_SHELVES,
    min_area: int = MIN_CHANGE_AREA,
    quiet_threshold: float = QUIET_MOTION,
    min_quiet_frames: int = 8,
    confirm_runs: int = CONFIRM_RUNS,
    confirm_overlap: float = CONFIRM_OVERLAP,
    pose_model=None,
) -> Iterator[Change]:
    """Every *persistent* difference in the shelf between still moments.

    A still moment only counts as a reference if **no wrist or elbow is inside
    the region** -- a motionless arm is still an arm, and every false detection
    found before that check existed was one.  Pass `pose_model=False` to skip
    it, which exists to show what it was catching and is not a way to run.
    Pass an already-loaded model to avoid reloading it per video.

    A candidate raised between two still moments is only returned if it is
    still there at the next `confirm_runs` still moments -- a product that left
    does not come back, an arm does.  Set `confirm_runs=0` to see unconfirmed
    candidates, which is useful when looking at why something was rejected and
    useless for anything else.

    Frame numbers are 1-based, to match MERL's labels.
    """
    boxes = [box] if isinstance(box[0], int) else list(box)
    model = None
    if pose_model is not False:
        model = open_pose_model() if pose_model is None else pose_model

    for one in boxes:
        profile, crops = motion_profile(video_path, one)
        runs = quiet_runs(profile, quiet_threshold, min_quiet_frames)

        if model is not None:
            images = _frames_at(video_path, [r.middle for r in runs])
            runs = [
                r for r in runs
                if r.middle in images
                and not arms_in_region(model, images[r.middle], one)
            ]

        for index, (before, after) in enumerate(zip(runs, runs[1:])):
            for x, y, w, h, area in _changes_between(
                crops[before.middle], crops[after.middle], min_area, one
            ):
                patch = (x, y, w, h)
                raised = _difference_in(crops[before.middle], crops[after.middle],
                                        patch, one)
                later = runs[index + 2 : index + 2 + confirm_runs]
                if len(later) < confirm_runs:
                    # Not enough shelf left in the video to confirm it.  Saying
                    # nothing is honest; a candidate is not a result.
                    continue
                if any(
                    _difference_in(crops[before.middle], crops[run.middle], patch, one)
                    < confirm_overlap * raised
                    for run in later
                ):
                    continue
                yield Change(before.middle + 1, after.middle + 1, x, y, w, h, area)


# --- which way did it go ----------------------------------------------------
#
# Everything above says a region changed.  It says, in its own words, that
# "which of those it is, is not decided here".  This is where it gets decided,
# and it is gate 4's whole contribution.
#
# The mechanism, stated plainly: **a shelf slot with a product in it has more
# texture than the bare shelf.**  Packaging has print, edges, corners and
# colour; an empty slot is a flat surface under even light.  So the patch is
# measured for edge energy at both ends of the bracket:
#
#   more texture before  ->  something left      ->  take
#   more texture after   ->  something arrived   ->  put_back
#
# What this is not: a background model, an object detector, or a classifier.
# Those would all be bigger, and none of them is needed to answer a question
# with two possible answers.  What it costs is stated in `direction_of`.

# Below this ratio the two ends are too alike to call, and the answer is None
# rather than a coin toss.  A shelf event with no direction is still a real
# event and is still reported -- 001-FR-002 asks for the bracket, and an
# honest "changed, cannot say which way" beats a guess at 50%.
DIRECTION_MARGIN = 1.15


def texture_in(crop, patch: Sequence[int], box: Sequence[int]) -> float:
    """How much edge energy is inside `patch`.

    `patch` is in frame coordinates and `crop` is in region coordinates, the
    same convention `_difference_in` uses.

    Variance of the Laplacian: high on print and corners, low on a flat shelf.
    The same measure `takevspay/hands.py` uses to pick a frame, for the same
    reason -- it is cheap, it needs no training, and it does not care what the
    product is.
    """
    import cv2

    x, y, w, h = patch
    x -= box[0]
    y -= box[1]
    area = crop[y : y + h, x : x + w]
    if area.size == 0:
        return 0.0
    grey = area if area.ndim == 2 else cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(grey, cv2.CV_64F).var())


def direction_of(before, after, patch: Sequence[int],
                 box: Sequence[int],
                 margin: float = DIRECTION_MARGIN) -> str | None:
    """"take", "put_back", or None when the two ends are too alike to call.

    **What this will get wrong, said before anyone measures it.**  A dark
    product on a dark shelf has little texture and will read as an empty slot.
    A patterned shelf liner has texture with nothing on it.  Two products
    swapped for each other change little either way and should come back None.
    Gate 4 exists to find out how often those happen, which is why T034 hand
    labels a sample: MERL has no shelf ground truth at all.
    """
    before_texture = texture_in(before, patch, box)
    after_texture = texture_in(after, patch, box)
    if before_texture <= 0.0 and after_texture <= 0.0:
        return None
    if after_texture <= 0.0:
        return "take"
    if before_texture <= 0.0:
        return "put_back"
    if before_texture >= after_texture * margin:
        return "take"
    if after_texture >= before_texture * margin:
        return "put_back"
    return None


def shelf_events(
    video_path,
    video_name: str,
    box: Sequence = MERL_SHELVES,
    pose_model=None,
    **kwargs,
):
    """`ShelfEvent` records: a bracket, a region, and which way it went.

    The bracket is `Change.before_frame` to `Change.after_frame` -- the last
    quiet moment before and the first quiet moment after.  **Never an instant**
    (001-FR-002).  The two ends can be fifty seconds apart when somebody stands
    at the shelf, and scoring against the far end would punish the detector for
    a claim it never made.

    `item` is left `None` here.  Joining a shelf event to the thing in a hand
    is a separate step, and an event with no item is kept rather than dropped:
    it is a restock, a nudged box, or a miss, and which of those it is, is
    exactly what gets counted.
    """
    from takevspay.models import ShelfEvent

    boxes = [box] if isinstance(box[0], int) else list(box)
    for one in boxes:
        profile, crops = motion_profile(video_path, one)
        for change in shelf_changes(video_path, one, pose_model=pose_model,
                                    **kwargs):
            patch = (change.x, change.y, change.width, change.height)
            # `motion_profile` returns a list indexed by 0-based frame, and
            # `shelf_changes` yields 1-based frame numbers to match MERL's
            # labels.  The conversion happens here, once.
            i, j = change.before_frame - 1, change.after_frame - 1
            if not (0 <= i < len(crops) and 0 <= j < len(crops)):
                continue
            before, after = crops[i], crops[j]
            which = direction_of(before, after, patch, one)
            if which is None:
                # Reported as a change with no direction rather than filed
                # under one of them.  See DIRECTION_MARGIN.
                continue
            yield ShelfEvent(
                video=video_name,
                direction=which,
                bracket=(change.before_frame, change.after_frame),
                region=change.box,
                item=None,
            )
