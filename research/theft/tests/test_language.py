"""Nothing on screen says "thief", and nothing on screen is a shopping list.

Principle V, 001-FR-012 and SC-005. This test reads every string `app/window.py`
is capable of showing and fails the build if one of them:

- names or numbers a person,
- totals items across a visit,
- or accuses anybody of anything.

It is a test rather than a code review because the failure it guards against is
gradual. Nobody adds "SHOPLIFTER" to a panel. Somebody adds a running count
because it seemed useful, and a window that lists what a customer is carrying
reads as an accusation whatever the words around it say.
"""

from __future__ import annotations

import re

import pytest

from app import window

# Words that turn a report into a verdict.
ACCUSING = (
    "thief", "theft", "shoplifter", "shoplifting", "steal", "stealing",
    "stolen", "suspect", "suspicious", "guilty", "criminal", "offender",
    "caught", "culprit", "perpetrator",
)

# Words that attach what was seen to a person rather than to a moment.
PERSONAL = (
    "customer", "shopper", "person", "individual", "subject id", "visitor",
    "he ", "she ", "his ", "her ",
)

# Words that total across a visit.  The window shows one moment.
TOTALLING = (
    "basket", "trolley", "cart", "total", "subtotal", "running total",
    "so far", "altogether", "in all", "cumulative", "tally", "shopping list",
    "items taken", "all items",
)


def strings():
    return window.all_strings()


def test_the_window_has_strings_to_check():
    """A test that silently checks nothing would pass forever."""
    assert len(strings()) > 10


@pytest.mark.parametrize("word", ACCUSING)
def test_no_string_accuses_anyone(word):
    for text in strings():
        assert word not in text.lower(), f"{word!r} appears in {text!r}"


@pytest.mark.parametrize("word", PERSONAL)
def test_no_string_names_a_person(word):
    for text in strings():
        assert word not in text.lower(), f"{word!r} appears in {text!r}"


@pytest.mark.parametrize("word", TOTALLING)
def test_no_string_totals_across_a_visit(word):
    for text in strings():
        assert word not in text.lower(), f"{word!r} appears in {text!r}"


def test_no_string_numbers_a_person():
    """"person 3", "customer 2", "subject 7" -- a numbered human."""
    pattern = re.compile(
        r"\b(person|customer|shopper|subject|individual)\s*#?\d+\b",
        re.IGNORECASE,
    )
    for text in strings():
        assert not pattern.search(text), f"a numbered person in {text!r}"


def test_the_banner_is_held_out_of_the_word_scan():
    """It denies these things by name, so scanning it would fail it for
    saying the right thing.  It is checked directly instead."""
    assert window.FIXED_BANNER_TEXT not in strings()


def test_the_banner_denies_totalling_rather_than_merely_omitting_it():
    assert "does not total anything" in window.FIXED_BANNER_TEXT.lower()


def test_the_fixed_banner_says_it_must_not_be_used_to_accuse():
    assert "never be used to accuse" in window.FIXED_BANNER_TEXT.lower()


def test_the_fixed_banner_says_it_does_not_identify_anyone():
    assert "does not identify anyone" in window.FIXED_BANNER_TEXT.lower()


# --- the panel, in every state it has --------------------------------------


def test_the_panel_attaches_what_it_saw_to_a_moment():
    """001-FR-012: a moment, not a person."""
    lines = window.panel_lines({
        "item": True, "moment": "0:34", "kind": "crisps", "count": 2,
        "crop_px": 48,
    })
    assert any("0:34" in line for line in lines)
    assert any("crisps" in line for line in lines)


def test_an_unavailable_identification_says_which_one():
    """001-FR-013: never an empty box, because an empty box is a claim that
    the hand was empty."""
    for trouble in (window.QUOTA_TEXT, window.SERVICE_TEXT,
                    window.NO_KEY_TEXT,
                    window.TOO_SMALL_TEXT.format(px=22)):
        lines = window.panel_lines({
            "item": True, "moment": "0:12", "unavailable": trouble,
        })
        assert trouble in lines
        assert any(line.strip() for line in lines)


def test_every_unavailable_state_names_its_cause():
    for text in (window.QUOTA_TEXT, window.SERVICE_TEXT, window.NO_KEY_TEXT):
        assert "unavailable" in text.lower()
        assert "-" in text, f"{text!r} does not say which"


def test_an_empty_hand_says_so_rather_than_showing_nothing():
    lines = window.panel_lines({"item": False})
    assert lines == [window.EMPTY_HAND_TEXT]


def test_an_unknown_kind_is_said_in_words_not_left_blank():
    lines = window.panel_lines({
        "item": True, "moment": "0:05", "kind": None, "count": 2,
        "crop_px": 35,
    })
    assert window.UNKNOWN_KIND_TEXT in lines
    assert any("2" in line for line in lines)


def test_an_unknown_count_does_not_drag_the_kind_down_with_it():
    """001-FR-006, in the window as well as in the score."""
    lines = window.panel_lines({
        "item": True, "moment": "0:05", "kind": "nuts", "count": None,
        "crop_px": 60,
    })
    assert any("nuts" in line for line in lines)
    assert window.UNKNOWN_COUNT_TEXT in lines


def test_no_panel_state_produces_an_empty_panel():
    for state in ({"no_clip": True}, {"item": False},
                  {"item": True, "moment": "0:01", "pending": True},
                  {"item": True, "moment": "0:01", "kind": None,
                   "count": None, "crop_px": 20}):
        lines = window.panel_lines(state)
        assert lines and all(isinstance(line, str) for line in lines)
        assert any(line.strip() for line in lines)


def test_panel_lines_never_accuse_in_any_state():
    states = [
        {"no_clip": True},
        {"item": False},
        {"item": True, "moment": "1:02", "pending": True},
        {"item": True, "moment": "1:02", "kind": "crisps", "count": 3,
         "crop_px": 70},
        {"item": True, "moment": "1:02", "unavailable": window.QUOTA_TEXT},
    ]
    for state in states:
        text = " ".join(window.panel_lines(state)).lower()
        for word in ACCUSING + TOTALLING:
            assert word not in text, f"{word!r} in state {state}"


# --- the moment -------------------------------------------------------------


def test_a_frame_number_becomes_a_time_at_the_measured_frame_rate():
    """MERL is 30 fps, measured.  Its ReadMe's 15 fps describes nothing."""
    assert window.moment(1020, 30.0) == "0:34"
    assert window.moment(1800, 30.0) == "1:00"


def test_a_missing_frame_rate_does_not_crash_the_panel():
    assert window.moment(100, 0.0) == "0:00"


# --- the window actually builds ---------------------------------------------
#
# Not a substitute for quickstart.md gate 3, which is four checks by eye on a
# playing clip and needs a person.  This catches the failures that would stop
# anyone getting that far: a bad widget option, a layout that raises, a name
# that does not exist.


def test_the_window_builds_and_tears_down():
    tk = pytest.importorskip("tkinter")
    from tools.label import PRODUCT_LIST

    try:
        root = tk.Tk()
    except tk.TclError:  # pragma: no cover - no display
        pytest.skip("no display")
    try:
        root.withdraw()
        w = window.Window(root, "test-model", __import__("pathlib").Path("cache"),
                          PRODUCT_LIST)
        # The panel starts in the one state that is true before a clip loads.
        assert w.state == {"no_clip": True}
        root.update_idletasks()
    finally:
        root.destroy()


def test_the_panel_updates_through_the_queue_only():
    """The threading rule, checked rather than trusted: the worker's only way
    to reach a widget is the queue, so a message must drive the panel."""
    tk = pytest.importorskip("tkinter")
    from tools.label import PRODUCT_LIST

    try:
        root = tk.Tk()
    except tk.TclError:  # pragma: no cover - no display
        pytest.skip("no display")
    try:
        root.withdraw()
        w = window.Window(root, "test-model", __import__("pathlib").Path("cache"),
                          PRODUCT_LIST)
        w.queue.put(("episode", {"item": True, "moment": "0:34",
                                 "kind": "crisps", "count": 2, "crop_px": 48}))
        w._poll_queue()
        root.update_idletasks()
        assert "0:34" in w.panel.cget("text")
        assert "crisps" in w.panel.cget("text")

        w.queue.put(("episode", None))
        w._poll_queue()
        root.update_idletasks()
        assert w.panel.cget("text") == window.EMPTY_HAND_TEXT
    finally:
        root.destroy()
