"""Checks for takevspay.scoring.

Two of these are the ones the task list names, and both guard against the same
failure: a number that reads as more than it is.

**A combined accuracy across the five pieces fails the test.** They are five
different questions. One number across them would hide whichever piece is bad,
which is exactly what 001-FR-003 exists to stop.

**No rate prints without its sample size.** A rate with no count under it is
the shape of a claim the data may not support (Principle II).
"""

from __future__ import annotations

import pytest

from takevspay import scoring
from takevspay.models import Score
from takevspay.scoring import Answered

PRODUCTS = ("crisps", "nuts", "chocolate bar")


def answered(crop_px=50, model_kind="crisps", model_count=1,
             human_kind="crisps", human_count=1, box_from="item", sha="a"):
    return Answered(
        crop_sha=sha, crop_px=crop_px, box_from=box_from,
        model_kind=model_kind, model_count=model_count,
        human_kind=human_kind, human_count=human_count,
    )


# --- the refusal to average -------------------------------------------------


def test_asking_for_a_combined_accuracy_is_an_error():
    rows = [Score(piece="kind", found=5, sample=10, crop_px_bin=(40, 80))]
    with pytest.raises(scoring.CombinedScoreRefused):
        scoring.combined_accuracy(rows)


def test_the_rendered_table_never_prints_a_total_row():
    rows = scoring.shelf_rows() + scoring.score_kind(
        [answered(), answered(crop_px=30)], PRODUCTS)
    text = scoring.render(rows).lower()
    for banned in ("total", "overall", "average", "mean", "combined"):
        assert banned not in text, f"the table printed {banned!r}"


def test_every_piece_keeps_its_own_row():
    rows = (scoring.shelf_rows()
            + [scoring.score_item_in_hand([answered()], 1)]
            + scoring.score_kind([answered()], PRODUCTS)
            + scoring.score_count([answered()], PRODUCTS))
    pieces = {r.piece for r in rows}
    assert pieces == {"take", "put_back", "item_in_hand", "kind", "count"}


def test_a_score_refuses_a_piece_that_is_not_one_of_the_five():
    with pytest.raises(ValueError):
        Score(piece="everything")


# --- no rate without a sample ----------------------------------------------


def test_an_empty_sample_has_no_rate_rather_than_zero():
    """Zero and 'not measured' are different findings."""
    assert Score(piece="take").rate is None
    assert Score(piece="take").human_rate is None
    assert Score(piece="take").unknown_rate is None


def test_a_rate_appears_only_beside_its_count():
    rows = scoring.score_kind([answered(), answered(sha="b")], PRODUCTS)
    text = scoring.render(rows)
    for line in text.splitlines():
        if "%" not in line:
            continue
        # Every percentage on the line is preceded by the count it came from.
        assert any(ch.isdigit() for ch in line.split("%")[0])


def test_every_row_carries_its_sample():
    rows = scoring.score_kind([answered(), answered(sha="b")], PRODUCTS)
    assert all(hasattr(r, "sample") for r in rows)
    assert sum(r.sample for r in rows) == 2


def test_an_empty_bin_is_printed_not_dropped():
    """A bin that vanishes reads as a bin that had no problems."""
    rows = scoring.score_kind([answered(crop_px=50)], PRODUCTS)
    assert len(rows) == 3
    assert any(r.sample == 0 for r in rows)


# --- the tally --------------------------------------------------------------


def test_agreement_is_found_and_disagreement_is_wrong():
    rows = [
        answered(crop_px=50, model_kind="crisps", human_kind="crisps", sha="a"),
        answered(crop_px=50, model_kind="nuts", human_kind="crisps", sha="b"),
    ]
    bin_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    assert bin_row.found == 1
    assert bin_row.wrong == 1


def test_a_model_unknown_where_a_person_could_tell_is_a_miss():
    rows = [answered(crop_px=50, model_kind=None, human_kind="crisps")]
    bin_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    assert bin_row.unknown == 1
    assert bin_row.missed == 1
    assert bin_row.found == 0


def test_neither_could_tell_is_counted_but_is_not_a_miss():
    """The most useful thing a 25 px crop can say, and it stays in the
    denominator."""
    rows = [answered(crop_px=20, model_kind=None, human_kind=None)]
    bin_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    assert bin_row.sample == 1
    assert bin_row.unknown == 1
    assert bin_row.missed == 0
    assert bin_row.human_unknown == 1


def test_count_and_kind_are_scored_separately():
    """001-FR-006: being unsure of one is not being unsure of the other."""
    rows = [answered(crop_px=50, model_kind="crisps", model_count=None,
                     human_kind="crisps", human_count=2)]
    kind_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    count_row = [r for r in scoring.score_count(rows, PRODUCTS) if r.sample][0]
    assert kind_row.found == 1
    assert count_row.found == 0
    assert count_row.missed == 1


def test_a_free_text_kind_is_folded_before_it_is_scored():
    rows = [answered(crop_px=50, model_kind="a bag of crisps",
                     human_kind="crisps")]
    bin_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    assert bin_row.found == 1


def test_a_kind_that_will_not_fold_counts_as_unknown():
    rows = [answered(crop_px=50, model_kind="a spanner", human_kind="crisps")]
    bin_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    assert bin_row.unknown == 1
    assert bin_row.wrong == 0


def test_results_are_binned_by_crop_size():
    rows = [
        answered(crop_px=20, sha="a"),
        answered(crop_px=50, sha="b"),
        answered(crop_px=90, sha="c"),
    ]
    scored = scoring.score_kind(rows, PRODUCTS)
    assert [r.sample for r in scored] == [1, 1, 1]


# --- item_in_hand -----------------------------------------------------------


def test_item_in_hand_counts_a_detection_as_found():
    rows = [answered(box_from="item"), answered(box_from="shoulder", sha="b")]
    row = scoring.score_item_in_hand(rows, attempted=2)
    assert row.found == 1
    assert row.missed == 1
    assert row.sample == 2


def test_item_in_hand_says_why_it_has_no_wrong_rate():
    """A 0 in that column would read as 'never wrong'.  MERL has no
    empty-handed intervals to be wrong about."""
    row = scoring.score_item_in_hand([answered()], attempted=1)
    assert row.wrong == 0
    assert "no wrong rate" in row.notes


def test_the_shelf_pieces_have_no_crop_bin():
    for row in scoring.shelf_rows():
        assert row.crop_px_bin is None


def test_a_shelf_piece_with_a_crop_bin_is_refused():
    with pytest.raises(ValueError):
        Score(piece="take", crop_px_bin=(40, 80))


def test_the_two_shelf_rows_are_printed_even_though_they_are_empty():
    """SC-002 asks for ten numbers.  The two that do not exist yet have to be
    visible as missing, not simply absent."""
    text = scoring.render(scoring.shelf_rows())
    assert "take" in text
    assert "put_back" in text
    assert "gate 4" in text


# --- the unknown rate -------------------------------------------------------


def test_the_unknown_rate_is_reported_for_both_model_and_human():
    rows = [
        answered(crop_px=50, model_kind=None, human_kind="crisps", sha="a"),
        answered(crop_px=50, model_kind="nuts", human_kind=None, sha="b"),
    ]
    text = scoring.unknown_report(rows, PRODUCTS)
    assert "kind" in text and "count" in text
    assert "model" in text and "human" in text


def test_the_human_ceiling_rides_on_the_same_rows():
    """SC-004: no model score appears without the human's on the same clips."""
    rows = [answered(crop_px=50, human_kind="crisps")]
    bin_row = [r for r in scoring.score_kind(rows, PRODUCTS) if r.sample][0]
    assert bin_row.human_found == 1
    assert "human" in scoring.render([bin_row])


# --- gate 4 -----------------------------------------------------------------


class FakeEvent:
    def __init__(self, video, direction, bracket):
        self.video = video
        self.direction = direction
        self.bracket = bracket


def truth_row(video="1_1", direction="take", frame=100):
    return {"video": video, "direction": direction, "frame": frame}


def test_a_labelled_frame_inside_the_bracket_counts_as_found():
    events = [FakeEvent("1_1", "take", (50, 200))]
    row = scoring.score_shelf(events, [truth_row(frame=100)], "take")
    assert row.found == 1
    assert row.missed == 0


def test_a_labelled_frame_outside_the_bracket_is_missed():
    events = [FakeEvent("1_1", "take", (50, 80))]
    row = scoring.score_shelf(events, [truth_row(frame=100)], "take")
    assert row.found == 0
    assert row.missed == 1


def test_the_bracket_ends_are_inclusive():
    """The detector said 'somewhere in here', and the ends are in here."""
    for frame in (50, 200):
        events = [FakeEvent("1_1", "take", (50, 200))]
        row = scoring.score_shelf(events, [truth_row(frame=frame)], "take")
        assert row.found == 1, f"frame {frame} fell outside its own bracket"


def test_the_right_bracket_in_the_wrong_direction_is_not_a_catch():
    events = [FakeEvent("1_1", "put_back", (50, 200))]
    row = scoring.score_shelf(events, [truth_row(frame=100)], "take")
    assert row.found == 0


def test_a_bracket_in_another_video_is_not_a_catch():
    events = [FakeEvent("9_9", "take", (50, 200))]
    row = scoring.score_shelf(events, [truth_row(video="1_1", frame=100)],
                              "take")
    assert row.found == 0


def test_a_detection_with_nothing_in_it_is_wrong():
    """Unlike item_in_hand, this one can be wrong: the hand-labelled pass
    recorded where nothing happened too."""
    events = [FakeEvent("1_1", "take", (500, 600))]
    row = scoring.score_shelf(events, [truth_row(frame=100)], "take")
    assert row.wrong == 1


def test_shelf_rows_are_still_one_of_the_five_pieces():
    row = scoring.score_shelf([], [truth_row()], "take")
    assert row.piece == "take"
    assert row.crop_px_bin is None


def test_bracket_widths_are_printed_beside_the_rate():
    """A detector that brackets the whole clip catches everything and has
    said nothing.  This is the line that shows it."""
    events = [FakeEvent("1_1", "take", (0, 30)),
              FakeEvent("1_1", "take", (0, 300))]
    text = scoring.bracket_widths(events)
    assert "median" in text
    assert "1.0 s" in text or "10.0 s" in text


def test_bracket_widths_says_so_when_there_is_nothing():
    assert "no shelf events" in scoring.bracket_widths([])


def test_a_false_alarm_is_printed_even_when_nothing_was_labelled():
    """The case that hid two detections: a person read every moment as
    nothing, so sample is 0 -- but the detector still fired, and that is a
    fact with no denominator rather than an absence of one."""
    events = [FakeEvent("1_1", "take", (10, 20)),
              FakeEvent("1_1", "take", (30, 40))]
    row = scoring.score_shelf(events, [], "take")
    assert row.sample == 0
    assert row.wrong == 2
    text = scoring.render([row])
    line = [ln for ln in text.splitlines() if ln.startswith("take")][0]
    assert "2" in line
    assert "--" in line


def test_a_row_with_no_sample_and_no_detections_stays_a_dash():
    text = scoring.render([scoring.score_shelf([], [], "take")])
    # The header rule is a row of dashes, so check the data line itself.
    row = [ln for ln in text.splitlines() if ln.startswith("take")][0]
    assert "--" not in row
