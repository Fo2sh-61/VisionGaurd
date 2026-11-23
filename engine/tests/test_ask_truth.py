"""The truth check (spec 031, P31-FR-002): a reply may state only facts it
was given. Pure function, no model."""

import pytest

from vg.ask.truth import check, facts_in

FACTS = (
    "Lookup: attendance, late arrivals, 2026-11-22.\n"
    "3 people late.\n"
    "PERSON_1 arrived 08:12 at Main gate, 12 minutes late.\n"
    "PERSON_2 arrived 08:40 at Main gate, 40 minutes late.\n"
    "PERSON_3 arrived 09:05 at Side gate, 65 minutes late.\n"
)
SITE = ["Main gate", "Side gate", "Car park", "Gate"]


@pytest.mark.parametrize("reply", [
    "Three people came late today: PERSON_1 at 8:12, PERSON_2 at 8:40 and "
    "PERSON_3 at 9:05. Want to see their week?",
    "3 were late — PERSON_3 the latest, 65 minutes after the start, through "
    "the Side gate.",
    "تلاتة اتأخروا النهارده: PERSON_1 الساعة ٨:١٢ و PERSON_2 الساعة ٨:٤٠. "
    "تحب تشوف مين لسه ماوصلش؟",
    "talata et2a5aro, PERSON_2 kan 40 de2i2a.",
    "Nobody else stood out. Is there anyone else you want me to check?",
    "PERSON_1 came in at 8 through the Main gate.",
])
def test_true_replies_pass(reply):
    assert check(reply, FACTS, SITE) == (True, None)


@pytest.mark.parametrize("reply, bad", [
    ("Four people came late today.", "4"),
    ("6 people were late.", "6"),
    ("اتأخر سبعه النهارده", "7"),
    ("PERSON_1 arrived at 08:15.", "8:15"),
    ("PERSON_4 was late too.", "PERSON_4"),
    ("PERSON_1 arrived at the Car park.", "Car park"),
    ("PERSON_1 was 20 minutes late.", "20"),
])
def test_invented_facts_are_caught(reply, bad):
    ok, what = check(reply, FACTS, SITE)
    assert not ok
    assert what == bad


def test_arabic_indic_digits_read_as_numbers():
    assert check("اتأخر ٤ النهارده", FACTS, SITE) == (False, "4")


def test_a_pronoun_one_is_not_a_count():
    # "no one", "this one" are not counts; "one person" is.
    assert check("No one else was late.", FACTS, SITE)[0]
    assert check("Only one person was late.", FACTS, SITE) == (False, "1")


def test_afternoon_time_in_twelve_hour_form():
    facts = "PERSON_1 left at 17:30."
    assert check("PERSON_1 left at 5:30 pm.", facts)[0]


def test_question_and_conversation_count_as_sources():
    # The guard said "gate 2" and "7 days" - repeating them is not inventing.
    allowed = FACTS + "Question: was anyone late at gate 2 in the last 7 days?"
    assert check("Nobody at gate 2 in the last 7 days.", allowed, SITE)[0]


def test_placeholders_are_not_read_as_numbers():
    assert facts_in("PERSON_12 and PLATE_3") == ({"PERSON_12", "PLATE_3"}, set(), set())


def test_shorter_site_name_inside_a_longer_one():
    # "Gate" alone is fine whenever "Main gate" is a source.
    assert check("Everyone used the gate.", FACTS, SITE)[0]
