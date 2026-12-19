"""Read the MERL Shopping Dataset labels.  Believe the files, not the ReadMe.

MERL Shopping is 106 videos from a fixed overhead camera looking down at people
shopping at a grocery shelf -- the same viewpoint this project needs.  Real
people, real shelf, freely available for research.

    https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/

**Licence: research and educational use only.**  MERL grants use "without fee
for research and educational purposes".  That is not a commercial licence.  It
is fine for measuring whether an idea works; it is not a foundation to ship a
product on.  See `docs/DATA_NOTES.md`.

**The ReadMe's "15 fps" does not apply to the labels.**  All 106 videos are
920x680 at 30 fps, and label frame numbers are native video frames: the last
label in a video lands at 0.90-0.97 of its frame count, never near 0.50, and
never past the end.  The 15 fps in the ReadMe describes the frames MERL
extracted for their own *results* files.  Divide label frames by 15 and every
duration comes out twice as long as it really is.

Labels are MATLAB v5 files holding one cell array, `tlabs`, of five elements.
Element i is a K x 2 array of [start_frame, end_frame] for every instance of
action i in that video.  Frame numbers are 1-based and inclusive, and the rows
are **not** sorted in the files -- `load_labels` sorts them and reports that it
had to.

What these labels do and do not give us:

  - `RETRACT_FROM_SHELF` is the moment a hand comes back out.  That is the
    trigger our rule hangs off.
  - `INSPECT_PRODUCT` is defined as holding a product in the hand, so it is
    real ground truth for the `hand_carry` component.
  - There is **no** label for a basket, a trolley, or the product itself.  The
    absence of `INSPECT_PRODUCT` after a retract does not mean the hand was
    empty -- someone can take an item and drop it straight into a basket
    without ever inspecting it.  Anything measured from that absence is an
    upper bound on "hand looked empty", not a measurement of concealment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

REACH_TO_SHELF = 1
RETRACT_FROM_SHELF = 2
HAND_IN_SHELF = 3
INSPECT_PRODUCT = 4
INSPECT_SHELF = 5

ACTION_NAMES = {
    REACH_TO_SHELF: "Reach To Shelf",
    RETRACT_FROM_SHELF: "Retract From Shelf",
    HAND_IN_SHELF: "Hand In Shelf",
    INSPECT_PRODUCT: "Inspect Product",
    INSPECT_SHELF: "Inspect Shelf",
}

# The split MERL used, by subject id.  Stated in their ReadMe; verified against
# the filenames actually present by scripts/inspect_merl.py.
SPLITS = {"train": range(1, 21), "val": range(21, 27), "test": range(27, 42)}

# Measured off all 106 released videos, not read off the ReadMe.
FPS = 30.0
FRAME_SIZE = (920, 680)


def seconds(frames: int) -> float:
    """Label frames -> seconds.  Use this rather than dividing by hand."""
    return frames / FPS

_NAME = re.compile(r"^(\d+)_(\d+)_label\.mat$")


@dataclass(frozen=True)
class Interval:
    """One labelled action, in 1-based inclusive video frames."""

    start: int
    end: int

    @property
    def frames(self) -> int:
        return self.end - self.start + 1


@dataclass(frozen=True)
class MerlVideo:
    subject: int
    session: int
    actions: dict[int, tuple[Interval, ...]]
    unsorted_in_file: tuple[int, ...] = ()

    @property
    def name(self) -> str:
        return f"{self.subject}_{self.session}"

    @property
    def video_filename(self) -> str:
        return f"{self.subject}_{self.session}_crop.mp4"

    def video_path(self, root: Path | str) -> Path:
        """Where this video sits under a downloaded `data/merl_raw`.

        The archive also carries macOS resource forks named `._<file>.mp4`,
        which are not videos; this never returns one.
        """
        root = Path(root)
        direct = root / "Videos_MERL_Shopping_Dataset" / self.video_filename
        if direct.exists():
            return direct
        for candidate in root.rglob(self.video_filename):
            if not candidate.name.startswith("._"):
                return candidate
        raise FileNotFoundError(
            f"{self.video_filename} not under {root}.  Run "
            "`python scripts/fetch_merl.py --videos` (1.7 GB)."
        )

    @property
    def split(self) -> str:
        for name, subjects in SPLITS.items():
            if self.subject in subjects:
                return name
        return "unassigned"

    def of(self, action: int) -> tuple[Interval, ...]:
        return self.actions.get(action, ())

    @property
    def last_frame(self) -> int:
        ends = [i.end for ivs in self.actions.values() for i in ivs]
        return max(ends) if ends else 0


def split_of(subject: int) -> str:
    for name, subjects in SPLITS.items():
        if subject in subjects:
            return name
    return "unassigned"


def _read_one(path: Path) -> MerlVideo:
    from scipy.io import loadmat  # imported here so the package loads without scipy

    m = re.match(_NAME, path.name)
    if not m:
        raise ValueError(f"not a MERL label filename: {path.name}")
    subject, session = int(m.group(1)), int(m.group(2))

    mat = loadmat(path)
    if "tlabs" not in mat:
        raise ValueError(f"{path.name} has no 'tlabs' variable, only {list(mat)}")
    tlabs = mat["tlabs"]

    actions: dict[int, tuple[Interval, ...]] = {}
    unsorted: list[int] = []
    for i in range(tlabs.size):
        arr = tlabs.flat[i]
        action = i + 1
        if arr is None or getattr(arr, "size", 0) == 0:
            actions[action] = ()
            continue
        rows = [(int(a), int(b)) for a, b in arr]
        if rows != sorted(rows):
            unsorted.append(action)
        actions[action] = tuple(Interval(a, b) for a, b in sorted(rows))

    return MerlVideo(subject, session, actions, tuple(unsorted))


def load_labels(root: Path | str) -> list[MerlVideo]:
    """Read every `*_label.mat` under `root`, sorted by subject then session."""
    root = Path(root)
    paths = sorted(root.rglob("*_label.mat"))
    if not paths:
        raise FileNotFoundError(
            f"no *_label.mat under {root}.  Download and unzip "
            "Labels_MERL_Shopping_Dataset.zip from "
            "https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/"
        )
    videos = [_read_one(p) for p in paths]
    return sorted(videos, key=lambda v: (v.subject, v.session))
