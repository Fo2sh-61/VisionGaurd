"""The five things this project writes down.

Dataclasses and nothing else -- no database, no ORM.  Each one exists because
`specs/001-shelf-events/data-model.md` says a number cannot be trusted without
it, and the rules in that file are enforced here rather than left to callers.

Two rules are worth stating at the top, because everything else follows them:

**Unknown is an answer, not a missing value.**  `count=None` and `kind=None`
mean "could not tell", and they are recorded, counted and reported.  On a 30 px
crop that is the most useful thing either a model or a person can say.

**`count` and `kind` are independent.**  "Two of something I cannot name" and
"crisps, I cannot tell how many" are both legal, and neither one drags the
other down with it (001-FR-006).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# The crop-size bins.  Accuracy is reported per bin so the result reads as a
# curve against crop size and the width where it collapses falls out of the
# data instead of being decreed (001-FR-008, SC-008).
CROP_BINS: tuple[tuple[int, int], ...] = ((0, 40), (40, 80), (80, 10_000))

PIECES: tuple[str, ...] = ("take", "put_back", "item_in_hand", "kind", "count")


def bin_of(crop_px: int) -> tuple[int, int]:
    """Which crop-size bin a pixel width falls in.  Lower bound inclusive."""
    for low, high in CROP_BINS:
        if low <= crop_px < high:
            return (low, high)
    return CROP_BINS[-1]


def bin_name(crop_bin: tuple[int, int] | None) -> str:
    """How a bin is printed.  `None` is for the two shelf pieces, which have
    no crop at all."""
    if crop_bin is None:
        return "-"
    low, high = crop_bin
    if low == 0:
        return f"<{high}px"
    if high >= 10_000:
        return f">{low}px"
    return f"{low}-{high}px"


@dataclass(frozen=True)
class HeldItem:
    """One run of frames where an item stays detected in the same hand.

    This is the unit the model is asked about, **once** -- not once per frame.
    At 30 fps a two-minute clip is 3,600 frames, and asking per frame would
    empty any free quota in seconds while asking the same question hundreds of
    times (research.md section 4).
    """

    video: str
    first_frame: int
    last_frame: int
    hand: str
    best_frame: int
    crop_box: tuple[int, int, int, int]
    crop_px: int
    shoulder_px: float
    # How the box was chosen: "item" when the object detector found something
    # in the hand and the crop was cut to it, "shoulder" when it did not and
    # the crop fell back to a box scaled from shoulder width.
    #
    # Recorded because `crop_px` means a different thing in each case -- the
    # item's measured width, or the width of a box that may or may not have an
    # item in it.  Binning the two together without saying so would make the
    # accuracy-against-size curve (001-FR-008) quietly meaningless.
    box_from: str = "shoulder"
    # What COCO called it.  Kept for reading, never scored: COCO has no "crisp
    # packet", so this is routinely "book" or "cell phone" for a real item.
    detected_as: str | None = None

    def __post_init__(self) -> None:
        if self.box_from not in ("item", "shoulder"):
            raise ValueError(
                f"box_from is {self.box_from!r}, not 'item' or 'shoulder'"
            )
        if self.hand not in ("left", "right"):
            raise ValueError(f"hand is {self.hand!r}, not 'left' or 'right'")
        # MERL's frames are 1-based and inclusive.  A 0 here means somebody has
        # already converted to OpenCV's 0-based seek one layer too early.
        if self.first_frame < 1:
            raise ValueError(
                f"first_frame is {self.first_frame}; MERL frames are 1-based. "
                "Convert to a 0-based seek at the call site, not in the record."
            )
        if self.last_frame < self.first_frame:
            raise ValueError(
                f"last_frame {self.last_frame} is before first_frame "
                f"{self.first_frame}"
            )
        if not self.first_frame <= self.best_frame <= self.last_frame:
            raise ValueError(
                f"best_frame {self.best_frame} is outside "
                f"{self.first_frame}..{self.last_frame}"
            )

    @property
    def frames(self) -> int:
        """Length of the episode, counting both ends."""
        return self.last_frame - self.first_frame + 1

    def fits_in(self, frame_count: int) -> bool:
        """Whether this episode lies inside a video that long.

        Separate from `__post_init__` because the frame count comes from
        OpenCV, not from the label file, and an episode is still a real record
        when nobody has opened the video to check.
        """
        return self.last_frame <= frame_count

    @property
    def seek_index(self) -> int:
        """`best_frame` as a 0-based index, which is what OpenCV wants.

        The single most common way to be one frame out on this dataset.  It
        lives here so it is converted once, in one place.
        """
        return self.best_frame - 1


@dataclass(frozen=True)
class Identification:
    """One answer from the model about one `HeldItem`.

    Two of these per item: with the shelf's product list and without it
    (001-FR-007).  They are cached separately and scored separately.
    """

    crop_sha: str
    with_list: bool
    count: int | None
    kind: str | None
    model: str
    prompt_version: str
    raw_path: Path

    @property
    def cache_key(self) -> str:
        """What makes one answer distinct from another.

        `with_list` is in here because the two prompts are scored apart
        (001-FR-007); without it they share an answer and the comparison
        between them becomes an artifact of the cache.

        Bumping `prompt_version` makes every older answer unreachable rather
        than silently mixing two wordings in one score.
        """
        prompt = "list" if self.with_list else "nolist"
        return f"{self.crop_sha}.{self.prompt_version}.{self.model}.{prompt}"

    @property
    def unknown_kind(self) -> bool:
        return self.kind is None

    @property
    def unknown_count(self) -> bool:
        return self.count is None


@dataclass(frozen=True)
class HumanLabel:
    """What a person saw in the same crop, by eye.

    The ceiling every model number is printed beside (001-FR-014).  There is no
    point knowing a model got 40% until you know whether a person got 45% or
    95% on the same pixels.
    """

    crop_sha: str
    count: int | None
    kind: str | None
    labeller: str
    at: datetime

    def __post_init__(self) -> None:
        if not self.labeller:
            raise ValueError(
                "a label with no labeller cannot be kept apart from another "
                "labeller's, and keeping them apart is the point"
            )


@dataclass(frozen=True)
class ShelfEvent:
    """An item left or returned to part of the shelf.  Gate 4."""

    video: str
    direction: str
    bracket: tuple[int, int]
    region: tuple[int, int, int, int]
    item: HeldItem | None = None

    def __post_init__(self) -> None:
        if self.direction not in ("take", "put_back"):
            raise ValueError(
                f"direction is {self.direction!r}, not 'take' or 'put_back'"
            )
        start, end = self.bracket
        if end < start:
            raise ValueError(f"bracket {self.bracket} ends before it starts")

    @property
    def is_instant(self) -> bool:
        """A bracket both of whose ends are the same frame.

        Allowed, but rare and worth noticing: a shelf is only observed when
        nobody is standing in front of it, so the two ends are usually seconds
        and sometimes fifty seconds apart (001-FR-002).
        """
        return self.bracket[0] == self.bracket[1]


@dataclass(frozen=True)
class Score:
    """One row of the result.  Five pieces, never a sixth that averages them.

    `tests/test_scoring.py` fails the build if anything tries to print a
    combined accuracy, because one number across five different questions is
    exactly the borrowed confidence this project exists to avoid (001-FR-003).
    """

    piece: str
    found: int = 0
    missed: int = 0
    wrong: int = 0
    unknown: int = 0
    sample: int = 0
    crop_px_bin: tuple[int, int] | None = None
    human_found: int = 0
    human_unknown: int = 0
    notes: str = field(default="")

    def __post_init__(self) -> None:
        if self.piece not in PIECES:
            raise ValueError(
                f"piece is {self.piece!r}; it must be one of {PIECES}"
            )
        if self.piece in ("take", "put_back") and self.crop_px_bin is not None:
            raise ValueError(
                "the shelf pieces have no crop, so they have no crop_px_bin"
            )

    @property
    def rate(self) -> float | None:
        """Catch rate, or `None` when there is nothing to divide by.

        Returns `None` rather than 0.0 on an empty sample.  A rate of zero and
        no sample at all are different findings, and printing the first when
        you mean the second is how a gap becomes a claim.
        """
        if self.sample == 0:
            return None
        return self.found / self.sample

    @property
    def human_rate(self) -> float | None:
        if self.sample == 0:
            return None
        return self.human_found / self.sample

    @property
    def unknown_rate(self) -> float | None:
        if self.sample == 0:
            return None
        return self.unknown / self.sample
