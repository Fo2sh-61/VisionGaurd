"""Checks for takevspay.hands.

Two things are worth a test here, and they are the two that would be silent if
they were wrong.

**The frame offset.** MERL's labels are 1-based and inclusive; OpenCV seeks
0-based.  Being one frame out changes nothing visible -- the crop still looks
like a hand -- so nothing catches it except a test that reads the pixels back
and checks which frame they came from.

**The box scaling.** A box sized from shoulder width is the whole reason a crop
size means anything (research.md section 3).  If it stopped scaling, every crop
would still be produced and every number would still print; they would just be
measuring the camera instead of the item.
"""

from __future__ import annotations

import numpy as np
import pytest

from takevspay import hands
from takevspay.models import HeldItem

cv2 = pytest.importorskip("cv2")


def keypoints(shoulder_span: float, wrist_xy, centre_x=200.0, centre_y=200.0,
              elbow_xy=None):
    """A COCO-17 keypoint array with shoulders, one elbow and one wrist set."""
    person = np.zeros((17, 3), dtype=float)
    half = shoulder_span / 2.0
    person[hands.COCO_SHOULDERS[0]] = (centre_x - half, centre_y, 0.9)
    person[hands.COCO_SHOULDERS[1]] = (centre_x + half, centre_y, 0.9)
    person[hands.COCO_WRISTS[0]] = (*wrist_xy, 0.9)
    if elbow_xy is not None:
        person[hands.COCO_ELBOWS[0]] = (*elbow_xy, 0.9)
    return person


class StubPose:
    """A pose model that always finds the same person, and remembers what it
    was shown.  The remembering is what proves the seek."""

    def __init__(self, shoulder_span=60.0, wrist_xy=(300.0, 250.0),
                 elbow_xy=None):
        self.person = keypoints(shoulder_span, wrist_xy, elbow_xy=elbow_xy)
        self.seen: list = []

    def predict(self, image, conf=None, verbose=None):
        self.seen.append(image.copy())

        class _Keypoints:
            data = [self.person]

        class _Result:
            keypoints = _Keypoints()

        return [_Result()]


# --- the frame offset -------------------------------------------------------


def write_video(path, frame_count, size=(320, 240)):
    """A video whose every frame is a flat colour saying which frame it is.

    Frame n (1-based) is filled with blue = n * 20, so a frame read back can be
    identified from a single pixel.  Flat colour survives mp4 compression
    intact, which a pattern would not.
    """
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, size
    )
    for n in range(1, frame_count + 1):
        frame = np.zeros((size[1], size[0], 3), np.uint8)
        frame[:, :] = (n * 20, 0, 0)
        writer.write(frame)
    writer.release()
    return path


def frame_number_of(image) -> int:
    """Read the frame number back out of a flat-coloured frame."""
    return int(round(float(np.median(image[:, :, 0])) / 20.0))


def test_a_one_based_label_frame_is_read_as_that_frame(tmp_path):
    """The heart of it: ask for MERL frame 5, get the pixels of frame 5.

    A 0-based seek to 5 would hand back frame 6 and nothing downstream would
    notice.
    """
    video = write_video(tmp_path / "clip.mp4", 10)
    model = StubPose()

    item = hands.episode_at(model, video, "1_1", 5, 5)

    assert item is not None
    assert item.best_frame == 5
    assert len(model.seen) == 1
    assert frame_number_of(model.seen[0]) == 5


def test_every_frame_of_an_interval_is_the_one_asked_for(tmp_path):
    video = write_video(tmp_path / "clip.mp4", 12)
    model = StubPose()

    hands.episode_at(model, video, "1_1", 3, 7, frames_to_try=5)

    assert [frame_number_of(i) for i in model.seen] == [3, 4, 5, 6, 7]


def test_held_item_converts_to_a_zero_based_seek():
    item = HeldItem(
        video="1_1", first_frame=10, last_frame=20, hand="left",
        best_frame=10, crop_box=(0, 0, 30, 30), crop_px=30, shoulder_px=50.0,
    )
    assert item.seek_index == 9


def test_a_zero_first_frame_is_refused_as_already_converted():
    """A 0 here means somebody converted to a 0-based seek one layer too early.

    Better to fail loudly at the record than to be one frame out everywhere.
    """
    with pytest.raises(ValueError, match="1-based"):
        HeldItem(
            video="1_1", first_frame=0, last_frame=5, hand="left",
            best_frame=0, crop_box=(0, 0, 30, 30), crop_px=30,
            shoulder_px=50.0,
        )


def test_sampled_frames_stay_inside_the_interval_and_stay_one_based():
    got = hands.sample_frames(100, 200, count=5)
    assert got[0] == 100
    assert all(100 <= f <= 200 for f in got)
    assert len(got) == 5


def test_a_short_interval_yields_every_frame_once():
    assert hands.sample_frames(4, 6, count=9) == [4, 5, 6]


# --- the box scaling --------------------------------------------------------


def test_crop_width_scales_with_shoulder_width():
    """Twice the shoulders, twice the box.  This is what makes crop_px mean
    the item's size rather than the shopper's distance."""
    small = hands.crop_box((200.0, 200.0), 50.0, (680, 920))
    large = hands.crop_box((200.0, 200.0), 100.0, (680, 920))

    small_px = small[2] - small[0]
    large_px = large[2] - large[0]
    assert large_px == pytest.approx(small_px * 2, abs=2)


def test_the_box_is_the_stated_multiple_of_the_shoulders():
    box = hands.crop_box((400.0, 300.0), 100.0, (680, 920))
    assert box[2] - box[0] == pytest.approx(100.0 * hands.BOX_TO_SHOULDER, abs=1)


def test_the_box_is_centred_on_the_point_it_is_given():
    box = hands.crop_box((400.0, 300.0), 100.0, (680, 920))
    assert (box[0] + box[2]) / 2 == pytest.approx(400.0, abs=1)
    assert (box[1] + box[3]) / 2 == pytest.approx(300.0, abs=1)


def test_a_box_at_the_frame_edge_is_cut_not_shifted():
    """Cut, so it stays centred on the hand.  A shifted box would still be a
    valid crop of the wrong thing."""
    box = hands.crop_box((5.0, 5.0), 100.0, (680, 920))
    assert box[0] == 0 and box[1] == 0
    assert box[2] - box[0] < 100.0 * hands.BOX_TO_SHOULDER


def test_crop_px_is_recorded_on_the_item(tmp_path):
    video = write_video(tmp_path / "clip.mp4", 4)
    model = StubPose(shoulder_span=80.0, wrist_xy=(160.0, 120.0))

    item = hands.episode_at(model, video, "2_2", 1, 4)

    assert item is not None
    assert item.crop_px == item.crop_box[2] - item.crop_box[0]
    assert item.shoulder_px == pytest.approx(80.0, abs=1)
    assert item.crop_px == pytest.approx(80.0 * hands.BOX_TO_SHOULDER, abs=2)


# --- which hand -------------------------------------------------------------


def test_the_outstretched_hand_is_the_one_chosen():
    pose = hands.Pose(
        shoulder_px=60.0,
        centre=(200.0, 200.0),
        wrists={"left": (205.0, 210.0), "right": (340.0, 190.0)},
        elbows={},
    )
    hand, _ = hands.reaching_hand(pose)
    assert hand == "right"


def test_one_visible_wrist_is_the_answer():
    pose = hands.Pose(
        shoulder_px=60.0, centre=(200.0, 200.0),
        wrists={"left": (205.0, 210.0)}, elbows={},
    )
    assert hands.reaching_hand(pose)[0] == "left"


def test_a_person_without_both_shoulders_is_dropped():
    """No shoulder width means nothing to scale the box from.  A guessed scale
    would become a guessed crop size, and crop size is the whole finding."""
    person = np.zeros((17, 3), dtype=float)
    person[hands.COCO_SHOULDERS[0]] = (170.0, 200.0, 0.9)
    person[hands.COCO_SHOULDERS[1]] = (230.0, 200.0, 0.05)  # too faint
    person[hands.COCO_WRISTS[0]] = (300.0, 250.0, 0.9)

    class _M:
        def predict(self, image, conf=None, verbose=None):
            class _K:
                data = [person]

            class _R:
                keypoints = _K()

            return [_R()]

    assert hands.poses_in(_M(), np.zeros((240, 320, 3), np.uint8)) == []


def test_no_wrist_found_means_no_item_rather_than_a_crash(tmp_path):
    video = write_video(tmp_path / "clip.mp4", 3)

    class _Empty:
        def predict(self, image, conf=None, verbose=None):
            class _R:
                keypoints = None

            return [_R()]

    assert hands.episode_at(_Empty(), video, "1_1", 1, 3) is None


# --- the crop sits on the hand, not the wrist -------------------------------
#
# The first gate-1 run centred the box on the wrist keypoint, and a large share
# of the 120 crops came back showing forearm with no product in them.  These
# are that bug's regression tests.


def test_the_hand_centre_is_past_the_wrist_along_the_forearm():
    pose = hands.Pose(
        shoulder_px=60.0, centre=(200.0, 200.0),
        wrists={"left": (300.0, 200.0)}, elbows={"left": (200.0, 200.0)},
    )
    x, y = pose.hand_centre("left")
    assert x == pytest.approx(300.0 + 100.0 * hands.HAND_PAST_WRIST)
    assert y == pytest.approx(200.0)


def test_the_hand_centre_moves_away_from_the_elbow_in_any_direction():
    pose = hands.Pose(
        shoulder_px=60.0, centre=(200.0, 200.0),
        wrists={"left": (200.0, 100.0)}, elbows={"left": (200.0, 200.0)},
    )
    x, y = pose.hand_centre("left")
    assert x == pytest.approx(200.0)
    assert y < 100.0


def test_without_an_elbow_the_wrist_is_used_unchanged():
    """An offset in an unknown direction is worse than no offset."""
    pose = hands.Pose(
        shoulder_px=60.0, centre=(200.0, 200.0),
        wrists={"left": (300.0, 200.0)}, elbows={},
    )
    assert pose.hand_centre("left") == (300.0, 200.0)


def test_the_crop_lands_on_the_hand_not_the_forearm(tmp_path):
    """End to end: the box an episode produces is past the wrist."""
    video = write_video(tmp_path / "clip.mp4", 3)
    model = StubPose(shoulder_span=80.0, wrist_xy=(200.0, 120.0),
                     elbow_xy=(140.0, 120.0))

    item = hands.episode_at(model, video, "1_1", 1, 3)

    assert item is not None
    box_centre_x = (item.crop_box[0] + item.crop_box[2]) / 2
    assert box_centre_x > 200.0, "the box is still centred on the wrist"
