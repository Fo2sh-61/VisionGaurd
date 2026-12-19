"""Checks for takevspay.shelf -- "did something leave the shelf?"

The pure parts (finding still moments, and diffing two still moments) are
tested on arrays, so they run on a machine that has never downloaded the 1.7 GB
of video.  The end-to-end run needs a real video and skips itself without one.

The thing these are guarding is the reason the detector compares *still*
moments at all: a person reaching into a shelf covers it with an arm, and
anything that diffs across that occlusion reports the arm, not the product.
"""

from __future__ import annotations

import numpy as np
import pytest

from takevspay import shelf

cv2 = pytest.importorskip("cv2")

# MERL is 3.5 GB and stays in the sibling project.  Read, never written; the
# tests that need it skip themselves when it is absent.
REAL = (
    __import__("pathlib").Path(__file__).resolve().parents[2]
    / "concealment-poc" / "data" / "merl_raw"
)


def a_shelf(width: int = 200, height: int = 120):
    """A grey shelf with three dark 'products' standing on it."""
    image = np.full((height, width), 200, dtype=np.uint8)
    for x in (20, 80, 140):
        image[30:90, x : x + 40] = 40
    return image


# --- finding the still moments ------------------------------------------


def test_quiet_runs_finds_the_still_stretches():
    profile = [0.0] * 10 + [0.5] * 5 + [0.0] * 10
    runs = shelf.quiet_runs(profile, threshold=0.01, min_frames=8)
    assert [(r.start, r.end) for r in runs] == [(0, 9), (15, 24)]


def test_a_brief_pause_is_not_a_still_moment():
    # Someone hesitating mid-reach must not be mistaken for the shelf settling,
    # or the detector diffs two frames that both contain an arm.
    profile = [0.5] * 5 + [0.0] * 3 + [0.5] * 5
    assert shelf.quiet_runs(profile, threshold=0.01, min_frames=8) == []


def test_a_video_that_never_settles_yields_nothing():
    assert shelf.quiet_runs([0.9] * 50, threshold=0.01) == []


def test_a_run_still_going_at_the_end_is_kept():
    runs = shelf.quiet_runs([0.5] * 5 + [0.0] * 20, threshold=0.01, min_frames=8)
    assert len(runs) == 1 and runs[0].end == 24


def test_quiet_run_geometry():
    run = shelf.QuietRun(10, 19)
    assert run.frames == 10
    assert run.middle == 14


# --- diffing two still moments ------------------------------------------


def test_a_product_that_vanished_is_found_where_it_was():
    before = a_shelf()
    after = before.copy()
    after[30:90, 80:120] = 200  # the middle product is gone
    found = shelf._changes_between(before, after, min_area=400, box=(0, 0, 0, 0))
    assert len(found) == 1
    x, y, w, h, area = found[0]
    assert 70 <= x <= 90 and 20 <= y <= 40
    assert area > 1500


def test_an_untouched_shelf_reports_nothing():
    image = a_shelf()
    assert shelf._changes_between(image, image.copy(), 400, (0, 0, 0, 0)) == []


def test_sensor_noise_is_not_a_product():
    before = a_shelf()
    rng = np.random.default_rng(0)
    after = np.clip(before.astype(int) + rng.integers(-8, 9, before.shape), 0, 255)
    assert shelf._changes_between(before, after.astype(np.uint8), 400,
                                  (0, 0, 0, 0)) == []


def test_a_change_smaller_than_a_product_is_ignored():
    before = a_shelf()
    after = before.copy()
    after[40:48, 90:98] = 200  # an 8x8 nick, far smaller than a 40x60 product
    assert shelf._changes_between(before, after, shelf.MIN_CHANGE_AREA,
                                  (0, 0, 0, 0)) == []


def test_the_box_offset_puts_the_change_back_in_frame_coordinates():
    before = a_shelf()
    after = before.copy()
    after[30:90, 80:120] = 200
    inside = shelf._changes_between(before, after, 400, (0, 0, 0, 0))[0]
    shifted = shelf._changes_between(before, after, 400, (196, 20, 900, 320))[0]
    assert shifted[0] == inside[0] + 196
    assert shifted[1] == inside[1] + 20


def test_change_reports_its_own_geometry():
    change = shelf.Change(before_frame=10, after_frame=40, x=100, y=50,
                          width=40, height=60, area=2000)
    assert change.centre == (120, 80)
    assert change.box == (100, 50, 140, 110)


# --- end to end ----------------------------------------------------------


def _a_real_video():
    from takevspay import merl

    try:
        videos = merl.load_labels(REAL)
    except FileNotFoundError:
        return None
    for video in videos:
        try:
            return video, video.video_path(REAL)
        except FileNotFoundError:
            return None
    return None


@pytest.mark.skipif(_a_real_video() is None, reason="MERL videos not downloaded")
def test_a_missing_video_says_so_rather_than_returning_nothing():
    with pytest.raises(FileNotFoundError):
        list(shelf.shelf_changes("no/such/video.mp4"))


@pytest.mark.skipif(_a_real_video() is None, reason="MERL videos not downloaded")
def test_changes_land_inside_a_watched_bay_in_one_based_frames():
    video, path = _a_real_video()
    changes = list(shelf.shelf_changes(path))
    for change in changes:
        assert change.before_frame >= 1, "frames are 1-based, to match MERL's labels"
        assert change.before_frame < change.after_frame
        assert change.area >= shelf.MIN_CHANGE_AREA
        x0, y0, x1, y1 = change.box
        assert any(
            bay[0] <= x0 and x1 <= bay[2] + 1 and bay[1] <= y0 and y1 <= bay[3] + 1
            for bay in shelf.MERL_SHELVES
        ), f"{change.box} is outside every watched bay"
        assert change.after_frame <= video.last_frame + 60


def test_the_watched_bays_do_not_reach_into_the_bare_shelf_strip():
    """The left bay's lower shelves carry no visible stock from overhead.

    Every false detection this detector has produced came from watching a
    region where there was nothing to see, so the region is the guard.
    """
    left, right = shelf.MERL_SHELVES
    assert left[3] <= 200, "the left bay must stop at the bare white shelf edges"
    assert right[3] <= 275, "the right bay must stop above the lower rail"
    assert left[2] <= right[0], "the bays must not overlap"


def test_persistence_is_off_by_default_and_the_arm_check_is_on():
    # Both defaults are load-bearing and were changed for measured reasons; see
    # the comments on CONFIRM_RUNS.  A silent flip would undo that work.
    assert shelf.CONFIRM_RUNS == 0
    import inspect

    signature = inspect.signature(shelf.shelf_changes)
    assert signature.parameters["pose_model"].default is None, (
        "pose_model=None means 'load one'; False would silently disable the "
        "only check that distinguishes a still arm from a still shelf"
    )


# --- clear vs occupied vs unknown ---------------------------------------


class FakeKeypoints:
    def __init__(self, people):
        self.data = people


class FakeResult:
    def __init__(self, people):
        self.keypoints = None if people is None else FakeKeypoints(people)


class FakeModel:
    """Stands in for yolo11m-pose so these run without weights or a GPU."""

    def __init__(self, people):
        self._people = people

    def predict(self, image, conf=0.25, verbose=False):
        return [FakeResult(self._people)]


def a_person(wrist_xy, score=0.9):
    person = [[0.0, 0.0, 0.0] for _ in range(17)]
    person[9] = [wrist_xy[0], wrist_xy[1], score]
    return person


BAY = (196, 25, 532, 196)


def test_a_wrist_inside_the_bay_is_occupied():
    model = FakeModel([a_person((300, 100))])
    assert shelf.region_state(model, None, BAY) == "occupied"
    assert shelf.arms_in_region(model, None, BAY) is True


def test_a_person_with_their_arms_elsewhere_is_clear():
    model = FakeModel([a_person((300, 500))])  # hands down by their side
    assert shelf.region_state(model, None, BAY) == "clear"
    assert shelf.arms_in_region(model, None, BAY) is False


def test_finding_nobody_is_unknown_not_clear():
    """The bug that reported 99.1% of a shelf as changed.

    No wrist in the bay has two causes -- nobody reaching, or the estimator
    failing to find the person at all.  Calling the second one "clear" put a
    frame with somebody standing across the whole shelf in as a reference.
    """
    assert shelf.region_state(FakeModel([]), None, BAY) == "unknown"
    assert shelf.region_state(FakeModel(None), None, BAY) == "unknown"


def test_unknown_counts_as_occupied_so_the_frame_is_skipped():
    for people in ([], None):
        assert shelf.arms_in_region(FakeModel(people), None, BAY) is True


def test_a_low_confidence_keypoint_is_not_evidence_of_an_arm():
    # A wrist the model is unsure about should not block an otherwise usable
    # reference frame; it is guessing about a joint it cannot see.
    model = FakeModel([a_person((300, 100), score=0.05)])
    assert shelf.region_state(model, None, BAY) == "clear"


# --- saying why nothing was found ---------------------------------------


def test_diagnostics_spells_out_a_run_that_could_not_compare_anything():
    d = shelf.Diagnostics(frames=900, still_moments=3, clear=1, occupied=2, unknown=0)
    text = d.explain()
    assert "fewer than two usable references" in text
    assert "900 frames" in text


def test_diagnostics_points_at_the_pose_estimator_when_it_is_the_problem():
    # The failure mode on new footage: the shopper is half out of frame, the
    # estimator finds nobody, and every reference becomes "cannot tell".
    d = shelf.Diagnostics(frames=900, still_moments=10, clear=2, occupied=1, unknown=7)
    assert "pose estimator is not finding" in d.explain()


def test_a_healthy_run_is_not_given_a_warning():
    d = shelf.Diagnostics(frames=900, still_moments=10, clear=7, occupied=3, unknown=0)
    text = d.explain()
    assert "fewer than two" not in text
    assert "not finding" not in text


def test_diagnostics_counts_add_up_to_the_still_moments():
    d = shelf.Diagnostics(frames=900, still_moments=10, clear=7, occupied=2, unknown=1)
    assert d.clear + d.occupied + d.unknown == d.still_moments
    assert d.usable == 7


@pytest.mark.skipif(_a_real_video() is None, reason="MERL videos not downloaded")
def test_analyse_returns_changes_and_a_reason_together():
    _, path = _a_real_video()
    changes, diagnostics = shelf.analyse(path)
    assert isinstance(changes, list)
    assert diagnostics.frames > 0
    assert diagnostics.clear + diagnostics.occupied + diagnostics.unknown == (
        diagnostics.still_moments
    )
    # Whatever it found, it must be able to say why -- a detector that returns
    # an empty list and no explanation is indistinguishable from a broken one.
    assert diagnostics.explain()
    assert [c.after_frame for c in changes] == sorted(c.after_frame for c in changes)


# --- which way did it go ----------------------------------------------------
#
# The part shelf.py did not decide, and gate 4's whole contribution.  These
# build their own patches rather than leaning on the 3.5 GB download, so the
# mechanism is tested on a machine that has never fetched MERL.

from takevspay.shelf import DIRECTION_MARGIN, direction_of, texture_in  # noqa: E402

BOX = (0, 0, 100, 100)
PATCH = (10, 10, 40, 40)


def flat(value=128):
    """A bare shelf: one tone, no edges."""
    return np.full((100, 100), value, np.uint8)


def textured(seed=0):
    """A slot with a product in it: print, corners, colour."""
    rng = np.random.default_rng(seed)
    image = flat()
    image[10:50, 10:50] = rng.integers(0, 255, (40, 40), dtype=np.uint8)
    return image


def test_texture_is_higher_where_a_product_is():
    assert texture_in(textured(), PATCH, BOX) > texture_in(flat(), PATCH, BOX)


def test_a_slot_that_emptied_reads_as_a_take():
    assert direction_of(textured(), flat(), PATCH, BOX) == "take"


def test_a_slot_that_filled_reads_as_a_put_back():
    assert direction_of(flat(), textured(), PATCH, BOX) == "put_back"


def test_two_ends_too_alike_to_call_return_none_rather_than_a_guess():
    """A shelf event with no direction is still a real event.  Half of a
    two-way choice is not a measurement."""
    assert direction_of(textured(1), textured(1), PATCH, BOX) is None


def test_a_difference_under_the_margin_is_not_called():
    before = flat()
    after = flat()
    # A difference far smaller than the margin asks for.
    before[10:50, 10:50] = 130
    after[10:50, 10:50] = 131
    assert direction_of(before, after, PATCH, BOX) is None


def test_the_margin_is_what_decides_a_close_call():
    """Stated as a constant so it can be argued with, not buried."""
    assert DIRECTION_MARGIN > 1.0


def test_an_empty_patch_does_not_crash():
    assert direction_of(flat(), flat(), (500, 500, 10, 10), BOX) is None


def test_patch_coordinates_are_frame_based_like_the_rest_of_the_file():
    """`_difference_in` subtracts the box origin; so must this, or the two
    disagree about where the patch is."""
    shifted_box = (10, 10, 110, 110)
    image = flat()
    image[0:40, 0:40] = 200  # region coords 0,0 == frame coords 10,10
    assert texture_in(image, (10, 10, 40, 40), shifted_box) == pytest.approx(
        texture_in(image, (0, 0, 40, 40), (0, 0, 100, 100))
    )


def test_a_shelf_event_carries_a_bracket_and_never_an_instant():
    """001-FR-002.  The two ends can be fifty seconds apart."""
    from takevspay.models import ShelfEvent

    event = ShelfEvent(video="1_1", direction="take", bracket=(120, 1620),
                       region=(10, 10, 50, 50))
    assert event.bracket[1] > event.bracket[0]
    assert not event.is_instant


def test_a_shelf_event_with_no_item_is_legal_and_kept():
    """A restock, a nudged box, or a miss -- and which it is, is the count."""
    from takevspay.models import ShelfEvent

    event = ShelfEvent(video="1_1", direction="put_back", bracket=(5, 9),
                       region=(0, 0, 10, 10), item=None)
    assert event.item is None
