"""Checks for takevspay.people -- per-person reach counting.

Driven entirely with made-up points, no video and no model. The counting rules
are where this can go quietly wrong, and they are all arithmetic:

- a hand hovering on a zone boundary must not score a reach per frame,
- a reach must not be counted twice,
- and one person's count must never land on another, which is the worst
  failure available here.
"""

from __future__ import annotations

from takevspay.people import ReachCounter, Zone, load_zones

SHELF = Zone("shelf", (100, 100, 200, 200))
RACK = Zone("rack", (300, 100, 400, 200))

IN = (150.0, 150.0)
IN_RACK = (350.0, 150.0)
OUT = (250.0, 300.0)


def counter(**kw):
    return ReachCounter([SHELF, RACK], **kw)


def run(c, person, points, start=1):
    """Feed a list of wrist positions, one per frame."""
    out = []
    for i, p in enumerate(points, start):
        out.append(c.update(i, person, [p]))
    return [r for r in out if r]


# --- the basic event --------------------------------------------------------


def test_a_hand_in_and_out_counts_one_reach():
    c = counter(min_in=3, min_out=4)
    reaches = run(c, 1, [IN] * 5 + [OUT] * 6)
    assert len(reaches) == 1
    assert c.count_for(1) == 1


def test_the_count_rises_when_the_hand_comes_out_not_when_it_goes_in():
    """A hand still in the shelf has not finished doing whatever it is doing."""
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 20)
    assert c.count_for(1) == 0
    run(c, 1, [OUT] * 6, start=21)
    assert c.count_for(1) == 1


def test_a_reach_is_a_span_not_an_instant():
    c = counter(min_in=3, min_out=4)
    reaches = run(c, 1, [OUT] * 2 + [IN] * 6 + [OUT] * 6)
    assert reaches[0].frames > 1
    assert reaches[0].last_frame > reaches[0].first_frame


def test_two_separate_reaches_count_twice():
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 5 + [OUT] * 6 + [IN] * 5 + [OUT] * 6)
    assert c.count_for(1) == 2


def test_one_long_reach_counts_once():
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 200 + [OUT] * 6)
    assert c.count_for(1) == 1


# --- the things that would inflate the count --------------------------------


def test_a_hand_flickering_on_the_boundary_does_not_score_every_frame():
    """The failure this debounce exists for."""
    c = counter(min_in=3, min_out=8)
    run(c, 1, [IN, OUT] * 30)
    assert c.count_for(1) == 0


def test_a_touch_too_brief_to_be_a_reach_is_not_counted():
    c = counter(min_in=5, min_out=4)
    run(c, 1, [IN] * 2 + [OUT] * 10)
    assert c.count_for(1) == 0


def test_a_brief_touch_is_forgotten_rather_than_carried():
    """It must not add itself to the next real reach."""
    c = counter(min_in=5, min_out=4)
    run(c, 1, [IN] * 2 + [OUT] * 10 + [IN] * 6 + [OUT] * 6)
    assert c.count_for(1) == 1


def test_leaving_one_zone_for_another_is_two_reaches_not_one():
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 5 + [OUT] * 6 + [IN_RACK] * 5 + [OUT] * 6)
    assert c.count_for(1) == 2
    assert {r.zone for r in c.people[1].reaches} == {"shelf", "rack"}


# --- people are kept apart --------------------------------------------------


def test_one_persons_reach_does_not_land_on_another():
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 5 + [OUT] * 6)
    run(c, 2, [OUT] * 11)
    assert c.count_for(1) == 1
    assert c.count_for(2) == 0


def test_two_people_reaching_at_once_each_get_their_own():
    c = counter(min_in=3, min_out=4)
    for i, p in enumerate([IN] * 5 + [OUT] * 6, 1):
        c.update(i, 1, [p])
        c.update(i, 2, [p])
    assert c.totals() == {1: 1, 2: 1}


def test_totals_are_per_person_and_never_summed():
    """A single number across everyone in shot answers nobody's question."""
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 5 + [OUT] * 6)
    totals = c.totals()
    assert totals == {1: 1}
    assert not isinstance(totals, int)


def test_an_unseen_person_has_a_count_of_zero_not_an_error():
    assert counter().count_for(99) == 0


# --- forgetting people ------------------------------------------------------


def test_a_person_gone_too_long_is_retired_with_their_count():
    """Their number must not be inherited by the next arrival."""
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 5 + [OUT] * 6)
    assert c.count_for(1) == 1
    gone = c.retire(frame=11 + int(6.0 * 30) + 1, fps=30.0)
    assert gone == [1]
    assert c.count_for(1) == 0


def test_a_person_briefly_hidden_keeps_their_count():
    """Long enough to survive someone passing behind a pillar."""
    c = counter(min_in=3, min_out=4)
    run(c, 1, [IN] * 5 + [OUT] * 6)
    assert c.retire(frame=11 + 30, fps=30.0) == []
    assert c.count_for(1) == 1


# --- zones ------------------------------------------------------------------


def test_a_wrist_outside_every_zone_is_in_no_zone():
    assert counter().zone_for([OUT]) is None


def test_either_wrist_counts():
    assert counter().zone_for([OUT, IN]) == "shelf"


def test_zone_edges_are_inclusive():
    assert SHELF.holds((100.0, 100.0))
    assert SHELF.holds((200.0, 200.0))
    assert not SHELF.holds((201.0, 200.0))


def test_zones_load_from_plain_json_records():
    zones = load_zones([{"name": "candy", "box": [1, 2, 3, 4]}])
    assert zones[0].name == "candy"
    assert zones[0].box == (1, 2, 3, 4)


# --- the counting window ----------------------------------------------------
#
# The drawing and the panel are pure functions so they can be checked without
# opening a window or loading a model.


def test_the_panel_names_each_person_separately():
    from app import count_window
    lines = count_window.panel_lines({1: 3, 2: 0}, frame=300, fps=30.0)
    text = " ".join(lines)
    assert "Person 1 - 3 reaches" in text
    assert "Person 2 - 0 reaches" in text


def test_the_panel_says_one_reach_not_one_reaches():
    from app import count_window
    assert any("1 reach" in ln and "reaches" not in ln
               for ln in count_window.panel_lines({1: 1}, 30, 30.0))


def test_the_panel_shows_a_moment():
    from app import count_window
    assert "0:10" in " ".join(count_window.panel_lines({1: 1}, 300, 30.0))


def test_the_panel_says_so_when_nobody_is_tracked():
    from app import count_window
    assert count_window.panel_lines({}, 0, 30.0) == ["Nobody tracked yet."]


def test_the_panel_never_sums_people_together():
    """A grand total across everyone in shot answers nobody's question and
    reads like a scoreboard."""
    from app import count_window
    text = " ".join(count_window.panel_lines({1: 2, 2: 3}, 300, 30.0)).lower()
    for banned in ("total", "sum", "altogether", "overall", "5 reaches"):
        assert banned not in text


def test_the_window_admits_the_counts_are_unverified():
    """A number with no stated confidence gets read as a measurement."""
    from app import count_window
    assert "UNVERIFIED" in count_window.UNVERIFIED
    assert "false" in count_window.UNVERIFIED.lower()


def test_the_banner_refuses_accusation_and_identification():
    from app import count_window
    banner = count_window.BANNER.lower()
    assert "never be used to accuse" in banner
    assert "does not identify anyone" in banner


def test_each_person_gets_a_distinct_colour():
    from app import count_window
    assert count_window.colour_for(1) != count_window.colour_for(2)
    assert count_window.colour_for(1) == count_window.colour_for(1)


def test_drawing_marks_zones_people_and_wrists():
    import numpy as np
    from app import count_window
    blank = np.zeros((200, 300, 3), np.uint8)
    out = count_window.draw(
        blank, [(1, [50, 50, 100, 150], [(60.0, 80.0)])],
        [Zone("shelf", (10, 10, 40, 40))])
    assert out.shape == blank.shape
    assert out.any(), "nothing was drawn"


def test_drawing_does_not_touch_the_original_frame():
    import numpy as np
    from app import count_window
    blank = np.zeros((200, 300, 3), np.uint8)
    count_window.draw(blank, [(1, [50, 50, 100, 150], [])],
                      [Zone("s", (10, 10, 40, 40))])
    assert not blank.any(), "the source frame was drawn on"
