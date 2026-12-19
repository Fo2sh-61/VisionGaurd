"""Five scored things, and never a sixth that averages them.

The five are `take`, `put_back`, `item_in_hand`, `kind` and `count`.  They are
five different questions and a single accuracy across them would be a number
about nothing (001-FR-003).  `tests/test_scoring.py` fails the build if
anything tries, which is why `combined_accuracy` exists only to raise.

`kind` and `count` are emitted **per crop-size bin**, so the result reads as a
curve against how many pixels the item had.  The width where an answer stops
being useful then falls out of the data rather than being decreed (001-FR-008,
SC-008).

Every row carries its own sample size, and `Score.rate` returns `None` rather
than 0.0 on an empty one.  A rate of zero and no sample at all are different
findings, and printing the first when you mean the second is how a gap becomes
a claim.

The human ceiling rides on the same rows.  There is no point knowing the model
got 40% of the kinds right until you know whether a person got 45% or 95% on
the same pixels (001-FR-014, SC-004).
"""

from __future__ import annotations

from dataclasses import dataclass

from takevspay.models import CROP_BINS, Score, bin_name, bin_of
from takevspay.naming import fold_to_list


class CombinedScoreRefused(RuntimeError):
    """Raised by anything that tries to average the five pieces together."""


def combined_accuracy(*_rows) -> float:
    """There is no such number, and asking for it is a bug.

    Kept as a function so the refusal is explicit and testable rather than
    merely absent.  A catch rate for takes and a catch rate for counts do not
    add up to anything; averaging them would hide whichever one is bad.
    """
    raise CombinedScoreRefused(
        "the five pieces are five different questions.  There is no combined "
        "accuracy, and 001-FR-003 forbids printing one.  Report the rows."
    )


@dataclass(frozen=True)
class Answered:
    """One crop, with what the model said and what the person said.

    Assembled by `tools/score.py` so this module never touches a file or a
    network and can be tested with plain values.
    """

    crop_sha: str
    crop_px: int
    box_from: str
    model_kind: str | None
    model_count: int | None
    human_kind: str | None
    human_count: int | None


def _tally(rows: list[Answered], model_value, human_value) -> tuple[int, ...]:
    """found, missed, wrong, unknown, human_found, human_unknown.

    The definitions, stated once because they decide every number below:

    - **unknown** -- the model declined.  On a 25 px crop that is the right
      answer, so it is counted, never dropped.
    - **missed**  -- the model declined *where a person could tell*.  This is
      the subset of unknown that actually costs something.
    - **wrong**   -- both answered and they differ.
    - **found**   -- both answered and they agree.

    A crop where neither the model nor the person could tell is in `sample` and
    in `unknown`, and in none of found, missed or wrong.  It is a real finding
    about the pixels and it belongs in the denominator.
    """
    found = missed = wrong = unknown = 0
    human_found = human_unknown = 0
    for row in rows:
        mine, theirs = model_value(row), human_value(row)
        if theirs is None:
            human_unknown += 1
        else:
            human_found += 1
        if mine is None:
            unknown += 1
            if theirs is not None:
                missed += 1
        elif theirs is None:
            # The model named something a person could not.  Not countable as
            # right or wrong -- there is nothing to check it against -- so it
            # sits in the sample and in neither column, and the write-up says
            # how many there were.
            pass
        elif mine == theirs:
            found += 1
        else:
            wrong += 1
    return found, missed, wrong, unknown, human_found, human_unknown


def _binned(rows: list[Answered], piece: str, model_value,
            human_value) -> list[Score]:
    """One `Score` per crop-size bin, in a fixed order."""
    out: list[Score] = []
    for low, high in CROP_BINS:
        in_bin = [r for r in rows if bin_of(r.crop_px) == (low, high)]
        if not in_bin:
            # An empty bin is still printed, with sample 0 and no rate.  A bin
            # that silently vanishes reads as a bin that had no problems.
            out.append(Score(piece=piece, crop_px_bin=(low, high)))
            continue
        found, missed, wrong, unknown, hf, hu = _tally(
            in_bin, model_value, human_value)
        out.append(Score(
            piece=piece,
            found=found, missed=missed, wrong=wrong, unknown=unknown,
            sample=len(in_bin),
            crop_px_bin=(low, high),
            human_found=hf, human_unknown=hu,
        ))
    return out


def score_kind(rows: list[Answered], products: tuple[str, ...]) -> list[Score]:
    """Did the model name the same thing the person did, per crop size.

    Both sides are folded to the shelf's product list first.  No free-text kind
    reaches a score: anything that will not fold counts as unknown, and how
    often that happens is reported (contracts/naming.md).
    """
    return _binned(
        rows, "kind",
        lambda r: fold_to_list(r.model_kind, products),
        lambda r: fold_to_list(r.human_kind, products),
    )


def score_count(rows: list[Answered],
                products: tuple[str, ...] = ()) -> list[Score]:
    """Did the model count the same number the person did, per crop size.

    `products` is accepted and unused, so that both scorers are called the
    same way from `tools/score.py`.  A count does not need folding.
    """
    return _binned(
        rows, "count",
        lambda r: r.model_count,
        lambda r: r.human_count,
    )


def score_item_in_hand(rows: list[Answered], attempted: int) -> Score:
    """Did the detector find an item where MERL says one was held.

    MERL's `INSPECT_PRODUCT` is defined as holding a product in the hand, so
    every interval here is a positive and this is a catch rate.

    **There is no wrong rate, and that is a gap, not a zero.**  Scoring false
    positives needs intervals where nothing was held, and MERL does not label
    those.  `wrong` stays 0 and `notes` says why, because a 0 in that column
    would otherwise read as "never wrong" (001-FR-017, Principle II).
    """
    found = sum(1 for r in rows if r.box_from == "item")
    return Score(
        piece="item_in_hand",
        found=found,
        missed=attempted - found,
        wrong=0,
        unknown=0,
        sample=attempted,
        crop_px_bin=None,
        human_found=attempted,   # the label says an item was held, every time
        human_unknown=0,
        notes="no wrong rate: MERL labels no empty-handed intervals to be "
              "wrong about",
    )


def shelf_rows() -> list[Score]:
    """`take` and `put_back`, empty until gate 4 fills them.

    Printed empty rather than omitted.  Two blank rows at the top of the table
    say "not measured yet"; two missing rows say nothing at all, and SC-002
    asks for ten numbers, so the two that do not exist have to be visible.
    """
    return [
        Score(piece="take", notes="gate 4"),
        Score(piece="put_back", notes="gate 4"),
    ]


def _cell(value: int, sample: int) -> str:
    """A count and its rate, or a dash.  Never a rate without its count."""
    if sample == 0:
        return "-"
    return f"{value:>3} {100.0 * value / sample:>5.1f}%"


def _wrong_cell(value: int, sample: int) -> str:
    """The wrong column, which prints its count even with no sample.

    A rate needs a denominator; a count does not.  When a person read every
    moment as nothing happening, `sample` is 0 and every other column is
    honestly a dash -- but "the detector fired twice anyway" is a fact, and
    blanking it would report silence where there were false alarms.
    """
    if sample == 0:
        return f"{value:>3}    --" if value else "-"
    return f"{value:>3} {100.0 * value / sample:>5.1f}%"


def render(rows: list[Score]) -> str:
    """The table from quickstart.md gate 2.

    Every rate has its sample size beside it, because a rate without the count
    under it does not get printed (data-model.md).
    """
    head = (f"{'piece':<14}{'bin':<10}{'found':>10}{'missed':>10}"
            f"{'wrong':>10}{'unknown':>10}{'sample':>8}{'human':>10}")
    lines = [head, "-" * len(head)]
    for row in rows:
        lines.append(
            f"{row.piece:<14}{bin_name(row.crop_px_bin):<10}"
            f"{_cell(row.found, row.sample):>10}"
            f"{_cell(row.missed, row.sample):>10}"
            f"{_wrong_cell(row.wrong, row.sample):>10}"
            f"{_cell(row.unknown, row.sample):>10}"
            f"{row.sample:>8}"
            f"{_cell(row.human_found, row.sample):>10}"
        )
    if any(r.sample == 0 and r.wrong for r in rows):
        lines.append("")
        lines.append("  `--` in wrong: the detector fired, and a person read "
                     "every moment as nothing")
        lines.append("  happening.  A count with no denominator is still a "
                     "count.")

    notes = [r for r in rows if r.notes]
    if notes:
        lines.append("")
        seen = set()
        for row in notes:
            if row.notes in seen:
                continue
            seen.add(row.notes)
            lines.append(f"  {row.piece}: {row.notes}")
    return "\n".join(lines)


def unknown_report(rows: list[Answered], products: tuple[str, ...]) -> str:
    """The unknown rate for kind and for count, as its own statement.

    001-FR-009 asks for it separately, and the quickstart says that if unknown
    covers most of the sample it is the headline and not a footnote.
    """
    if not rows:
        return "no answers to report"
    n = len(rows)
    model_kind_unknown = sum(
        1 for r in rows if fold_to_list(r.model_kind, products) is None)
    model_count_unknown = sum(1 for r in rows if r.model_count is None)
    human_kind_unknown = sum(
        1 for r in rows if fold_to_list(r.human_kind, products) is None)
    human_count_unknown = sum(1 for r in rows if r.human_count is None)
    return "\n".join([
        "unknown rate                model      human",
        "----------------------------------------------",
        f"  kind    {model_kind_unknown:>4}/{n:<4} "
        f"{100.0 * model_kind_unknown / n:>6.1f}%   "
        f"{100.0 * human_kind_unknown / n:>6.1f}%",
        f"  count   {model_count_unknown:>4}/{n:<4} "
        f"{100.0 * model_count_unknown / n:>6.1f}%   "
        f"{100.0 * human_count_unknown / n:>6.1f}%",
    ])


# --- gate 4: the two rows at the top ----------------------------------------


def score_shelf(events, truth, direction: str) -> Score:
    """Takes or put-backs, scored **against brackets, never instants**.

    A detected event is a claim about a *window*: the last quiet moment before
    and the first quiet moment after.  A hand label is a frame -- the moment a
    person watching the clip saw the item move.  So a detection counts as
    finding that event when the labelled frame falls **inside** its bracket
    and the direction agrees.

    Scoring against either end of the bracket instead would punish the
    detector for a claim it never made: the two ends can be fifty seconds
    apart when somebody stands in front of the shelf, and the detector only
    ever said "somewhere in here" (001-FR-002).

    `wrong` counts detections of this direction that contain no labelled event
    at all.  Unlike `item_in_hand`, this one **can** be wrong, because the
    hand-labelled pass recorded where nothing happened as well as where
    something did.
    """
    wanted = [t for t in truth if t["direction"] == direction]
    mine = [e for e in events if e.direction == direction]

    found = 0
    for label in wanted:
        if any(e.video == label["video"]
               and e.bracket[0] <= int(label["frame"]) <= e.bracket[1]
               for e in mine):
            found += 1

    wrong = 0
    for event in mine:
        if not any(t["video"] == event.video
                   and event.bracket[0] <= int(t["frame"]) <= event.bracket[1]
                   for t in wanted):
            wrong += 1

    return Score(
        piece=direction,
        found=found,
        missed=len(wanted) - found,
        wrong=wrong,
        unknown=0,
        sample=len(wanted),
        crop_px_bin=None,
        human_found=len(wanted),   # every labelled event, by definition
        human_unknown=0,
        notes="scored against the bracket, not either of its ends",
    )


def bracket_widths(events) -> str:
    """How wide the brackets actually are, in frames and in seconds.

    Printed because a catch rate against a bracket means nothing without it.
    A detector that brackets the whole video catches everything and has said
    nothing; this is the line that would show that.
    """
    if not events:
        return "no shelf events to measure"
    widths = sorted(e.bracket[1] - e.bracket[0] for e in events)
    middle = widths[len(widths) // 2]
    return "\n".join([
        f"bracket width over {len(widths)} events, at 30 fps",
        f"  narrowest {widths[0]:>5} frames  ({widths[0] / 30.0:>6.1f} s)",
        f"  median    {middle:>5} frames  ({middle / 30.0:>6.1f} s)",
        f"  widest    {widths[-1]:>5} frames  ({widths[-1] / 30.0:>6.1f} s)",
        "  A wide bracket is an easier catch.  Read the rate against this.",
    ])
