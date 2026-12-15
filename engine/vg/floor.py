"""The floor ruler: how tall is the person standing there, in centimetres?

A room camera looks down a room, so a person near the camera is drawn bigger
than the same person far away. Two marks fix that: somebody of known height
stands on a near row and a far row, and the box heights measured there give the
picture's scale at both. Between them the scale is a straight line in the feet
row (`foot_y`), so any whole standing body can be turned into centimetres.

Everything here is fractions of the frame (rule 6), pure and plain. No camera,
no model, no I/O. Every refusal is a sentence a person can read.

This reads a *body*, never a person: it cannot say who, and a height is only
ever used to BLOCK "children alone", never to confirm a teacher (N2-FR-008).
"""

from __future__ import annotations

from dataclasses import dataclass

#: Real heights the ruler accepts, in cm.
MIN_CM = 80
MAX_CM = 220

#: The two marks must be at least this far apart on the picture (frame height).
MIN_MARK_GAP = 0.15

#: The scale may change at most this much (largest over smallest) between marks.
MAX_SCALE_CHANGE = 3.0

#: A body is measured only this far outside the marks' span (frame height).
SPAN_WIDEN = 0.10

#: A box this close to a frame edge is cut by the frame.
EDGE_MARGIN = 0.01

#: Box height over box width, in pixels, for "standing". Seated is wider.
MIN_ASPECT = 1.3


class RulerError(ValueError):
    """The marks cannot make a ruler. The message is the whole explanation."""


@dataclass(frozen=True)
class Mark:
    """One person of known height, as measured on the picture."""

    foot_y: float    # feet row, fraction of frame height
    height: float    # box height, fraction of frame height
    cm: int          # that person's real height


@dataclass(frozen=True)
class Measure:
    """What the ruler says about one body: centimetres, or why not."""

    cm: float | None
    why: str | None = None


@dataclass(frozen=True)
class Ruler:
    """Two marks, nearest feet row last. Build one with `build_ruler`."""

    marks: tuple[Mark, Mark]

    @property
    def span(self) -> tuple[float, float]:
        """The feet rows a body may stand on and still be measured."""
        return (self.marks[0].foot_y - SPAN_WIDEN,
                self.marks[1].foot_y + SPAN_WIDEN)

    def scale_at(self, foot_y: float) -> float:
        """Box height (fraction of the frame) that one centimetre takes up."""
        a, b = self.marks
        ka, kb = a.height / a.cm, b.height / b.cm
        t = (foot_y - a.foot_y) / (b.foot_y - a.foot_y)
        return ka + (kb - ka) * t


def build_ruler(marks) -> Ruler:
    """A ruler from exactly two marks, or `RulerError` with the reason."""
    marks = list(marks)
    if len(marks) != 2:
        raise RulerError("The floor ruler needs exactly two people measured.")
    for m in marks:
        if not MIN_CM <= m.cm <= MAX_CM:
            raise RulerError(
                f"A height of {m.cm} cm is not believable; "
                f"use a number from {MIN_CM} to {MAX_CM}.")
        if not (0.0 <= m.foot_y <= 1.0 and 0.0 < m.height <= 1.0):
            raise RulerError("A mark is outside the picture.")
    far, near = sorted(marks, key=lambda m: m.foot_y)
    if near.foot_y - far.foot_y < MIN_MARK_GAP:
        raise RulerError(
            "The two people stood too close together on the floor. "
            "Measure one near the camera and one far from it.")
    k_far, k_near = far.height / far.cm, near.height / near.cm
    if k_near < k_far:
        raise RulerError(
            "The person nearer the camera looks smaller than the one "
            "farther away, so the two marks do not fit one floor. "
            "Measure them again.")
    if k_near / k_far > MAX_SCALE_CHANGE:
        raise RulerError(
            "The picture changes size too much between the two marks "
            "to trust. Measure them again.")
    return Ruler((far, near))


def is_whole(x: float, y: float, w: float, h: float) -> bool:
    """True when the frame does not cut the box."""
    return (x >= EDGE_MARGIN and y >= EDGE_MARGIN
            and x + w <= 1.0 - EDGE_MARGIN and y + h <= 1.0 - EDGE_MARGIN)


def is_standing(w: float, h: float, frame_aspect: float = 1.0) -> bool:
    """True when the box is tall enough to be somebody on their feet.

    `frame_aspect` is frame width over frame height in pixels; boxes are
    fractions, so the shape has to be put back into pixels first.
    """
    if w <= 0:
        return False
    return (h / w) / frame_aspect >= MIN_ASPECT


def measure_cm(ruler: Ruler, x: float, y: float, w: float, h: float,
               frame_aspect: float = 1.0) -> Measure:
    """How tall this body is, or the reason it cannot be measured."""
    if not is_whole(x, y, w, h):
        return Measure(None, "The frame cuts this person off.")
    if not is_standing(w, h, frame_aspect):
        return Measure(None, "This person is not standing.")
    foot_y = y + h
    lo, hi = ruler.span
    if not lo <= foot_y <= hi:
        return Measure(None, "This person stands outside the part of the "
                             "floor the ruler was measured on.")
    scale = ruler.scale_at(foot_y)
    if scale <= 0:
        return Measure(None, "The ruler has no scale at this row.")
    return Measure(h / scale)
