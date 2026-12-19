"""Checks for takevspay.merl, the MERL Shopping label reader.

These build their own .mat files rather than leaning on the 1.7 GB download,
so the parser is tested even on a machine that has never fetched the dataset.
The one test that does touch the real data skips itself when it is absent, and
checks the files against MERL's own ReadMe rather than trusting either one.

The rows really are out of order in 101 of the 106 released label files, which
is why sorting is the loader's job and not the caller's.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from takevspay import merl

scipy_io = pytest.importorskip("scipy.io")

# MERL itself is 3.5 GB and stays in the sibling project.  It is read,
# never written, and the one test that needs it skips when it is absent.
REAL_LABELS = (
    Path(__file__).resolve().parents[2] / "concealment-poc" / "data" / "merl_raw"
)


def write_labels(directory: Path, name: str, rows_per_action) -> Path:
    """Write a `tlabs` cell array the way MERL's own files store it."""
    import numpy as np

    cell = np.empty((5, 1), dtype=object)
    for i in range(5):
        rows = rows_per_action[i] if i < len(rows_per_action) else []
        cell[i, 0] = np.array(rows, dtype=np.int32).reshape(-1, 2)
    path = directory / name
    scipy_io.savemat(path, {"tlabs": cell})
    return path


def test_filename_gives_subject_session_and_video_name(tmp_path):
    write_labels(tmp_path, "7_2_label.mat", [[[10, 20]]])
    (video,) = merl.load_labels(tmp_path)
    assert (video.subject, video.session) == (7, 2)
    assert video.name == "7_2"
    assert video.video_filename == "7_2_crop.mp4"


def test_rows_are_sorted_and_the_disorder_is_reported(tmp_path):
    # Exactly the shape of the real files: later intervals listed first.
    write_labels(tmp_path, "1_1_label.mat", [[[606, 627], [257, 291], [980, 1008]]])
    (video,) = merl.load_labels(tmp_path)
    starts = [i.start for i in video.of(merl.REACH_TO_SHELF)]
    assert starts == sorted(starts)
    assert merl.REACH_TO_SHELF in video.unsorted_in_file


def test_already_ordered_file_is_not_flagged(tmp_path):
    write_labels(tmp_path, "1_1_label.mat", [[[10, 20], [30, 40]]])
    (video,) = merl.load_labels(tmp_path)
    assert video.unsorted_in_file == ()


def test_an_action_with_no_instances_is_empty_not_missing(tmp_path):
    write_labels(tmp_path, "1_1_label.mat", [[[10, 20]], [], [], [], []])
    (video,) = merl.load_labels(tmp_path)
    # Callers iterate all five actions; a missing key would raise on the ones
    # that simply never happened in that video.
    for action in merl.ACTION_NAMES:
        assert video.of(action) == () or action == merl.REACH_TO_SHELF
    assert video.of(merl.RETRACT_FROM_SHELF) == ()


def test_interval_length_counts_both_ends():
    assert merl.Interval(10, 10).frames == 1
    assert merl.Interval(10, 20).frames == 11


def test_last_frame_is_the_furthest_label_in_any_action(tmp_path):
    write_labels(tmp_path, "1_1_label.mat", [[[10, 20]], [[5, 900]], [], [], []])
    (video,) = merl.load_labels(tmp_path)
    assert video.last_frame == 900


@pytest.mark.parametrize(
    "subject, expected",
    [(1, "train"), (20, "train"), (21, "val"), (26, "val"), (27, "test"), (41, "test")],
)
def test_split_follows_merls_stated_subject_ranges(subject, expected):
    assert merl.split_of(subject) == expected


def test_a_subject_outside_every_range_is_not_silently_filed(tmp_path):
    # Better to say "unassigned" than to quietly drop a video into training.
    assert merl.split_of(99) == "unassigned"
    write_labels(tmp_path, "99_1_label.mat", [[[1, 2]]])
    (video,) = merl.load_labels(tmp_path)
    assert video.split == "unassigned"


def test_a_file_without_tlabs_says_so(tmp_path):
    import numpy as np

    scipy_io.savemat(tmp_path / "1_1_label.mat", {"something_else": np.zeros((2, 2))})
    with pytest.raises(ValueError, match="tlabs"):
        merl.load_labels(tmp_path)


def test_an_empty_directory_names_the_download(tmp_path):
    with pytest.raises(FileNotFoundError, match="merl.com"):
        merl.load_labels(tmp_path)


@pytest.mark.skipif(
    not list(REAL_LABELS.rglob("*_label.mat")),
    reason="MERL labels not downloaded; see docs/SOLUTION.md",
)
def test_the_real_dataset_matches_merls_own_readme():
    videos = merl.load_labels(REAL_LABELS)
    assert len(videos) == 106, "the ReadMe says 106 videos"
    subjects = {v.subject for v in videos}
    assert subjects == set(range(1, 42)), "the ReadMe says 41 subjects"
    counts = {"train": 60, "val": 18, "test": 28}
    for split, expected in counts.items():
        got = sum(1 for v in videos if v.split == split)
        assert got == expected, f"{split}: ReadMe says {expected}, files give {got}"
    # A hand goes into the shelf far more often than a product comes out with
    # it -- the reason the rule in docs/SOLUTION.md triggers on the shelf
    # changing, not on a hand retracting.
    retracts = sum(len(v.of(merl.RETRACT_FROM_SHELF)) for v in videos)
    inspects = sum(len(v.of(merl.INSPECT_PRODUCT)) for v in videos)
    assert retracts > inspects


REAL_VIDEOS = REAL_LABELS / "Videos_MERL_Shopping_Dataset"


def _real_videos_present() -> bool:
    return any(
        p for p in REAL_VIDEOS.glob("*_crop.mp4") if not p.name.startswith("._")
    )


def test_seconds_uses_the_measured_frame_rate():
    # MERL's ReadMe mentions 15 fps, which describes the frames they extracted
    # for their own results files -- not these labels.  Using 15 here would
    # make every duration in every report twice as long as it really is.
    assert merl.FPS == 30.0
    assert merl.seconds(90) == pytest.approx(3.0)
    assert merl.seconds(33) == pytest.approx(1.1)


@pytest.mark.skipif(not _real_videos_present(), reason="MERL videos not downloaded")
def test_labels_are_video_frames_not_fifteen_fps_frames():
    """The check that settles it, run against the real videos.

    If labels were counted at 15 fps while the videos run at 30, the last
    label in each video would land near half its frame count.  It lands at
    0.90-0.97, and never past the end.
    """
    cv2 = pytest.importorskip("cv2")
    videos = merl.load_labels(REAL_LABELS)
    ratios = []
    for video in videos:
        capture = cv2.VideoCapture(str(video.video_path(REAL_LABELS)))
        fps = capture.get(cv2.CAP_PROP_FPS)
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        capture.release()
        assert fps == pytest.approx(merl.FPS), f"{video.name} runs at {fps} fps"
        assert (width, height) == merl.FRAME_SIZE, f"{video.name} is {width}x{height}"
        assert video.last_frame <= frames, (
            f"{video.name}: label at frame {video.last_frame} but the video is "
            f"only {frames} frames long"
        )
        ratios.append(video.last_frame / frames)
    assert min(ratios) > 0.80, (
        "the last label should sit near the end of its video; a ratio near 0.50 "
        "would mean the labels are counted at half the video frame rate"
    )


@pytest.mark.skipif(not _real_videos_present(), reason="MERL videos not downloaded")
def test_video_path_never_returns_a_macos_resource_fork():
    # The released archive carries a `._<name>.mp4` beside every real video.
    # Handing one of those to a decoder gives zero frames and no error.
    videos = merl.load_labels(REAL_LABELS)
    for video in videos[:5]:
        assert not video.video_path(REAL_LABELS).name.startswith("._")


def test_video_path_says_what_to_run_when_the_videos_are_missing(tmp_path):
    write_labels(tmp_path, "3_1_label.mat", [[[1, 2]]])
    (video,) = merl.load_labels(tmp_path)
    with pytest.raises(FileNotFoundError, match="fetch_merl.py"):
        video.video_path(tmp_path)
