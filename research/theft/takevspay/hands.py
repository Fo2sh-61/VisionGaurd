"""Find the hand, and cut a crop of what is in it.

Two jobs, kept apart on purpose:

1. **Where is the wrist, and how big a box goes round it** -- this file's first
   half, and all gate 1 needs.  No product detector is involved, because gate 1
   asks whether a *person* can read the crop.

2. **Is anything actually in that hand** -- `item_in_hand`, added for gate 2.
   That one is scored against MERL's `INSPECT_PRODUCT` label, so it must never
   use that label as its input.  Scoring a detector against itself measures
   nothing (research.md section 2).

The box is sized from the person's shoulder width rather than fixed in pixels.
Shoulder width shrinks with distance exactly as a held item does, so one
multiple works at every depth; a fixed box would measure how far the shopper
stood from the camera (research.md section 3).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from takevspay.models import HeldItem

# Ultralytics pose models output COCO-17 keypoints by definition of the model,
# so these indices are safe to write down.  Copied from the sibling's
# `custody/shelf.py`, which says the same thing for the same reason.
COCO_SHOULDERS = (5, 6)
COCO_ELBOWS = (7, 8)
COCO_WRISTS = (9, 10)  # 9 is left, 10 is right

POSE_WEIGHTS = "../concealment-poc/yolo11m-pose.pt"
DETECT_WEIGHTS = "../concealment-poc/yolo11m.pt"

# `conceal/video.py` measured this model at conf 0.25: a person found in 96.9%
# of frames, wrist confidence 0.74.  Same choice, same reason.
POSE_CONF = 0.25
# A keypoint below this is not trusted.  The sibling uses the same figure.
KEYPOINT_CONF = 0.3

# How wide the crop is, as a multiple of shoulder width.
#
# A shoulder span is roughly 40 cm.  The products in question run from an 8 cm
# bottle to a 25 cm box, so an item is between 0.2 and 0.6 of a shoulder.  0.6
# therefore holds the largest of them whole and gives a small one some context
# to be recognised by.  Stated here rather than tuned, because tuning it
# against the answer is how a measurement becomes a wish.
BOX_TO_SHOULDER = 0.6

# How many frames of an episode to actually look at.  An `INSPECT_PRODUCT`
# interval can run for hundreds of frames and the pose model is the slow part.
# Nine evenly spaced frames is enough to pick a good one out of, and keeps
# gate 1 to an afternoon.
FRAMES_PER_EPISODE = 9


# How far past the wrist the centre of the held item sits, as a fraction of the
# forearm's length in that frame.
#
# **Measured, not guessed.**  The first gate-1 run centred the box on the wrist
# keypoint and a large share of the 120 crops came back showing forearm and
# shoulder with no product in them at all (docs/DATA_NOTES.md, "Where the crop
# box goes").  A wrist is not a hand: the palm and fingers continue past it,
# and that is where the item is.  Pushing the centre along the elbow-to-wrist
# line by 0.45 of the forearm puts it on the hand.
#
# 0.45 comes from human proportion, not from tuning against the answer: a hand
# is about 45% of forearm length, so its centre sits at roughly half that past
# the wrist plus the depth of the item itself.
HAND_PAST_WRIST = 0.45


@dataclass(frozen=True)
class Pose:
    """One person in one frame, reduced to the parts this file uses."""

    shoulder_px: float
    centre: tuple[float, float]
    wrists: dict[str, tuple[float, float]]
    elbows: dict[str, tuple[float, float]]

    def hand_centre(self, side: str) -> tuple[float, float]:
        """Where the held item is, rather than where the wrist joint is.

        Falls back to the wrist when the elbow was not found -- an offset in
        an unknown direction would be worse than no offset at all.
        """
        wrist = self.wrists[side]
        elbow = self.elbows.get(side)
        if elbow is None:
            return wrist
        return (
            wrist[0] + (wrist[0] - elbow[0]) * HAND_PAST_WRIST,
            wrist[1] + (wrist[1] - elbow[1]) * HAND_PAST_WRIST,
        )


def open_pose_model(weights: str = POSE_WEIGHTS):
    """Load the pose model, or say exactly what is missing."""
    try:
        from ultralytics import YOLO
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "takevspay.hands needs a pose estimator to find a wrist.  "
            "Install it with `pip install ultralytics`."
        ) from exc
    if not Path(weights).exists():
        raise FileNotFoundError(
            f"{weights} is not on disk.  The weights live in the sibling "
            "project and are read, never written."
        )
    return YOLO(weights)


def open_detect_model(weights: str = DETECT_WEIGHTS):
    """Load the stock object detector used by `item_in_hand`."""
    try:
        from ultralytics import YOLO
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "takevspay.hands needs an object detector for item_in_hand.  "
            "Install it with `pip install ultralytics`."
        ) from exc
    if not Path(weights).exists():
        raise FileNotFoundError(f"{weights} is not on disk.")
    return YOLO(weights)


def poses_in(model, image, conf: float = POSE_CONF) -> list[Pose]:
    """Every person the model found, as `Pose` records.

    A person whose shoulders are not both visible is dropped: without a
    shoulder width there is nothing to scale the box from, and a guessed scale
    would quietly become a guessed crop size -- the one number gate 1 turns on.
    """
    result = model.predict(image, conf=conf, verbose=False)[0]
    if result.keypoints is None or len(result.keypoints.data) == 0:
        return []

    found: list[Pose] = []
    for person in result.keypoints.data:
        points = [(float(x), float(y), float(s)) for x, y, s in person]
        left_sh, right_sh = (points[i] for i in COCO_SHOULDERS)
        if left_sh[2] < KEYPOINT_CONF or right_sh[2] < KEYPOINT_CONF:
            continue
        shoulder_px = float(np.hypot(left_sh[0] - right_sh[0],
                                     left_sh[1] - right_sh[1]))
        if shoulder_px <= 1.0:
            continue
        centre = ((left_sh[0] + right_sh[0]) / 2.0,
                  (left_sh[1] + right_sh[1]) / 2.0)
        wrists: dict[str, tuple[float, float]] = {}
        elbows: dict[str, tuple[float, float]] = {}
        for i, name in enumerate(("left", "right")):
            x, y, score = points[COCO_WRISTS[i]]
            if score >= KEYPOINT_CONF:
                wrists[name] = (x, y)
            ex, ey, escore = points[COCO_ELBOWS[i]]
            if escore >= KEYPOINT_CONF:
                elbows[name] = (ex, ey)
        if wrists:
            found.append(Pose(shoulder_px, centre, wrists, elbows))
    return found


def reaching_hand(pose: Pose) -> tuple[str, tuple[float, float]]:
    """Which wrist is holding something out, and where it is.

    The furthest wrist from the midpoint between the shoulders.  A product
    being inspected is held away from the body; the other hand is usually at
    the person's side.  When only one wrist was found, that is the answer.
    """
    def reach(item: tuple[str, tuple[float, float]]) -> float:
        (_, (x, y)) = item
        return float(np.hypot(x - pose.centre[0], y - pose.centre[1]))

    return max(pose.wrists.items(), key=reach)


def crop_box(
    centre: tuple[float, float],
    shoulder_px: float,
    frame_shape: tuple[int, ...],
    multiple: float = BOX_TO_SHOULDER,
) -> tuple[int, int, int, int]:
    """A square box centred on a point, sized from the shoulder width.

    The point is the hand centre, not the wrist joint -- see HAND_PAST_WRIST.

    Clamped to the frame.  The box keeps its requested size where it can; at
    the frame edge it is cut rather than shifted, because a shifted box would
    no longer be centred on the hand and the crop would quietly be of
    something else.
    """
    height, width = frame_shape[:2]
    side = max(2.0, shoulder_px * multiple)
    half = side / 2.0
    x0 = int(round(max(0.0, centre[0] - half)))
    y0 = int(round(max(0.0, centre[1] - half)))
    x1 = int(round(min(float(width), centre[0] + half)))
    y1 = int(round(min(float(height), centre[1] + half)))
    # A box entirely off-frame cannot happen from a keypoint inside the frame,
    # but a one-pixel box can, and an empty crop would crash the PNG writer.
    if x1 - x0 < 2:
        x0, x1 = max(0, min(x0, width - 2)), max(2, min(x1, width))
    if y1 - y0 < 2:
        y0, y1 = max(0, min(y0, height - 2)), max(2, min(y1, height))
    return (x0, y0, x1, y1)


def cut(image, box: Sequence[int]):
    """The pixels inside a box.  No resizing -- the crop is what it is."""
    x0, y0, x1, y1 = box
    return image[y0:y1, x0:x1]


# Confidence for the stock object detector.
#
# Low on purpose.  These items are 30-70 px in an overhead view and the model
# is untuned; at its usual 0.25 it finds almost nothing here.  The class it
# reports is *not* used -- only the box -- so a low-confidence "book" that is
# really a crisp packet still puts the crop in the right place.
DETECT_CONF = 0.10

# How far from the hand a detection may be and still be the held item, as a
# fraction of shoulder width.  Beyond this it is the shelf, not the hand.
#
# **Measured.**  At 0.9 the first detector run pulled in the shopping basket on
# the floor beside the shopper, and 40% of crops came back at 120 px or more --
# a held item cannot be three times a shoulder wide.  See docs/DATA_NOTES.md.
NEAR_HAND = 0.45

# The largest a thing held in one hand can be, as a fraction of shoulder width.
#
# A shoulder span is roughly 40 cm and the biggest product here is a 25 cm box,
# so 0.85 is generous already.  Everything above it in the first detector run
# was a basket, a torso or a chair -- all of them genuinely near the hand, and
# none of them the item.  This is the guard that made the difference.
MAX_ITEM_TO_SHOULDER = 0.85

# How much room is left round a detected item, as a fraction of its size.
# Some context helps a person and a model name a thing; none at all crops the
# edges off the packaging.
ITEM_PAD = 0.18

# COCO's person class.  A person is never the held item.
PERSON_CLASS = 0


def item_in_hand(
    detect_model,
    image,
    hand_centre: tuple[float, float],
    shoulder_px: float,
    conf: float = DETECT_CONF,
) -> tuple[tuple[int, int, int, int], str, float] | None:
    """The box of whatever object is in this hand, or `None`.

    Stock `yolo11m`, looking in a region around the hand rather than the whole
    frame -- a 40 px packet in a 920x680 overhead shot is nearly invisible to a
    detector given the entire image.

    **The class is returned but never scored.**  COCO has no "crisp packet", so
    the model calls these things books, cups and cell phones.  What is wanted
    is the box: where the item is and how big it is.  Naming it is the model's
    job in `takevspay/naming.py`, on the crop this produces.

    This is also the detector scored as `item_in_hand` in gate 2, and it never
    sees MERL's `INSPECT_PRODUCT` label.  A detector scored against the label
    that chose its input would be scored against itself (research.md
    section 2).
    """
    height, width = image.shape[:2]
    # Search a region about two and a half shoulders across, centred on the
    # hand.  Big enough to hold the largest product whole, small enough that
    # the detector is not looking at the whole aisle.
    reach = max(24.0, shoulder_px * 1.25)
    rx0 = int(max(0, hand_centre[0] - reach))
    ry0 = int(max(0, hand_centre[1] - reach))
    rx1 = int(min(width, hand_centre[0] + reach))
    ry1 = int(min(height, hand_centre[1] + reach))
    if rx1 - rx0 < 8 or ry1 - ry0 < 8:
        return None

    region = image[ry0:ry1, rx0:rx1]
    result = detect_model.predict(region, conf=conf, verbose=False)[0]
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return None

    names = getattr(result, "names", {}) or {}
    limit = shoulder_px * NEAR_HAND
    best = None
    for box in boxes:
        cls = int(box.cls[0])
        if cls == PERSON_CLASS:
            continue
        score = float(box.conf[0])
        x0, y0, x1, y1 = (float(v) for v in box.xyxy[0])
        # Back into full-frame coordinates.
        x0, x1 = x0 + rx0, x1 + rx0
        y0, y1 = y0 + ry0, y1 + ry0
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        away = float(np.hypot(cx - hand_centre[0], cy - hand_centre[1]))
        if away > limit:
            continue
        # Too big to be held in one hand: the basket, the torso, the chair.
        biggest = shoulder_px * MAX_ITEM_TO_SHOULDER
        if (x1 - x0) > biggest or (y1 - y0) > biggest:
            continue
        # Nearest to the hand wins; confidence breaks ties.  Nearest, not
        # most confident, because the most confident thing in view is often
        # the big object on the shelf behind.
        rank = (away, -score)
        if best is None or rank < best[0]:
            best = (rank, (x0, y0, x1, y1), names.get(cls, str(cls)), score)

    if best is None:
        return None
    _, (x0, y0, x1, y1), name, score = best
    pad_x = (x1 - x0) * ITEM_PAD
    pad_y = (y1 - y0) * ITEM_PAD
    box = (
        int(round(max(0.0, x0 - pad_x))),
        int(round(max(0.0, y0 - pad_y))),
        int(round(min(float(width), x1 + pad_x))),
        int(round(min(float(height), y1 + pad_y))),
    )
    if box[2] - box[0] < 4 or box[3] - box[1] < 4:
        return None
    return box, name, score


def sharpness(image) -> float:
    """Variance of the Laplacian: high on an in-focus edge, low on a blur.

    Used only to choose between frames of the same episode, never as a score.
    """
    if image is None or image.size == 0:
        return 0.0
    grey = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(grey, cv2.CV_64F).var())


def sample_frames(first: int, last: int, count: int = FRAMES_PER_EPISODE) -> list[int]:
    """Evenly spaced 1-based frame numbers across an inclusive interval."""
    span = last - first + 1
    if span <= count:
        return list(range(first, last + 1))
    step = span / count
    return [first + int(i * step) for i in range(count)]


def episode_at(
    pose_model,
    video_path: Path,
    video_name: str,
    first_frame: int,
    last_frame: int,
    frames_to_try: int = FRAMES_PER_EPISODE,
    detect_model=None,
) -> HeldItem | None:
    """One `HeldItem` for one labelled interval, or `None` if no wrist was found.

    `first_frame` and `last_frame` are MERL's: 1-based and inclusive.  The
    conversion to OpenCV's 0-based seek happens here, at the call site, exactly
    once -- `tools/cctv_frames.py::frame_at` takes a 0-based index and is left
    that way.
    """
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        return None

    best = None
    try:
        for frame_no in sample_frames(first_frame, last_frame, frames_to_try):
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_no - 1)  # 1-based -> 0-based
            ok, image = capture.read()
            if not ok:
                continue
            people = poses_in(pose_model, image)
            if not people:
                continue
            # The nearest person to the camera is the shopper at this shelf.
            person = max(people, key=lambda p: p.shoulder_px)
            hand, _ = reaching_hand(person)
            centre = person.hand_centre(hand)

            # Cut to the item itself when the detector finds one, so the crop
            # is of the product rather than of the area a product is probably
            # in.  Falls back to the shoulder-scaled box, which is what gate 1
            # measured before the detector was brought in.
            found = None
            if detect_model is not None:
                found = item_in_hand(detect_model, image, centre,
                                     person.shoulder_px)
            if found is not None:
                box, detected_as, _ = found
                box_from = "item"
            else:
                box = crop_box(centre, person.shoulder_px, image.shape)
                detected_as, box_from = None, "shoulder"

            patch = cut(image, box)
            # Largest and sharpest, as one number.  Size matters more than
            # focus here -- a bigger crop of a slightly soft item beats a crisp
            # one too small to read -- so width leads and sharpness breaks ties.
            score = (box[2] - box[0]) * (1.0 + sharpness(patch) / 1000.0)
            # A frame where the item was actually found always beats one where
            # it was not, however big the fallback box happens to be.
            rank = (1 if box_from == "item" else 0, score)
            if best is None or rank > best[0]:
                best = (rank, frame_no, hand, box, person.shoulder_px,
                        box_from, detected_as)
    finally:
        capture.release()

    if best is None:
        return None
    _, frame_no, hand, box, shoulder_px, box_from, detected_as = best
    return HeldItem(
        video=video_name,
        first_frame=first_frame,
        last_frame=last_frame,
        hand=hand,
        best_frame=frame_no,
        crop_box=box,
        crop_px=box[2] - box[0],
        shoulder_px=shoulder_px,
        box_from=box_from,
        detected_as=detected_as,
    )


def episodes(
    pose_model,
    video_path: Path,
    video_name: str,
    intervals: Sequence,
    frames_to_try: int = FRAMES_PER_EPISODE,
    detect_model=None,
) -> list[HeldItem]:
    """A `HeldItem` for every interval that had a findable wrist.

    Intervals that produced nothing are simply absent.  How many were lost is
    the caller's to report -- `tools/crops.py` prints it, because a crop count
    that silently omits its misses is a rate without a denominator.
    """
    out: list[HeldItem] = []
    for interval in intervals:
        item = episode_at(
            pose_model, video_path, video_name,
            interval.start, interval.end, frames_to_try, detect_model,
        )
        if item is not None:
            out.append(item)
    return out
