"""Ask's reply in the model's own words (spec 031, Mohamed 22 Nov 2026).

The writer is faked: these tests are about what the store does with what a
model writes - show it, drop it, never let an invented fact through, never
call the model where it must not - not about how well a model writes.
"""

from __future__ import annotations

import re

from vg import config as vgconfig
from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask.parser import Parsed, ParserUnavailable


class Model:
    """A parser that can also write, like `LocalParser`."""

    leaves_site = False

    def __init__(self, parsed: Parsed, write) -> None:
        self.parsed, self._write = parsed, write
        self.last_tokens: int | None = 100
        self.written: list[str] = []

    def parse(self, masked: str, history=None) -> Parsed:
        return self.parsed

    def write(self, user_text: str) -> str | None:
        self.written.append(user_text)
        return self._write(user_text)


def store() -> MockStore:
    s = MockStore()
    cfg = vgconfig.AskConfig(plan="unlimited")
    s._ask_config = lambda: cfg  # type: ignore[method-assign]
    return s


ATTENDANCE = Parsed(kind="lookup", query="attendance",
                    params={"mode": "group", "subject": "Grade 7"})


def honest(user_text: str) -> str:
    """A reply built only from the facts block: the row count and the first
    person in it."""
    facts = user_text.split("Facts:\n", 1)[1]
    count = re.search(r"Found (\d+),", facts).group(1)
    person = re.search(r"PERSON_\d+", facts)
    who = f" The first is {person.group(0)}." if person else ""
    return f"I found {count} on the register today.{who} Want to see who came late?"


def test_a_checked_reply_is_shown_with_the_real_name_back():
    s = store()
    model = Model(ATTENDANCE, honest)
    answer = s.ask("who came today?", "admin", parser=model)
    assert answer.outcome is S.AskOutcome.ANSWERED
    assert answer.reply and answer.reply.endswith("?")
    assert "PERSON_" not in answer.reply
    assert answer.rows and answer.rows[0].label in answer.reply
    # The evidence still goes with it, and `say` steps aside.
    assert answer.say is None
    assert "reply ok" in s.audit(5)[0].detail


def test_names_never_reach_the_writer():
    s = store()
    model = Model(ATTENDANCE, honest)
    answer = s.ask("who came today?", "admin", parser=model)
    sent = model.written[0]
    for row in answer.rows:
        if row.label:
            assert row.label not in sent


def test_the_facts_never_mask_ordinary_words():
    """Regression, 22 Nov 2026: masking the whole facts text by sound turned
    the word "answer" into Tarek Nassar's placeholder, and the real model then
    named him in a reply about a zone nobody had linked him to."""
    from vg.ask import Dictionary
    from vg.ask.writer import facts_for

    dictionary = Dictionary.build(["Tarek Nassar", "Layla Ahmed"], [])
    rows = [S.AskRow(label="Chemistry lab")]
    text, used = facts_for("answered", "zone_breaches", {"window": "today"},
                           [], rows, None, dictionary, "2026-11-22")
    assert "PERSON_" not in text and used == {}
    assert "the answer is YES" in text


def test_people_in_the_result_are_hidden_from_the_writer():
    from vg.ask import Dictionary
    from vg.ask.writer import facts_for

    dictionary = Dictionary.build(["Layla Ahmed"], [])
    rows = [S.AskRow(label="Layla Ahmed", status="late"),
            S.AskRow(label="Someone Unenrolled", status="on_time")]
    text, used = facts_for("answered", "attendance",
                           {"mode": "person", "subject": "Layla Ahmed"},
                           [], rows, None, dictionary, "2026-11-22")
    assert "Layla" not in text and "Unenrolled" not in text
    assert set(used.values()) == {"Layla Ahmed", "Someone Unenrolled"}


def test_nothing_found_is_dropped_when_nothing_ran():
    """Regression, live 22 Nov 2026: "who came late today?" routed to a
    person called "everyone"; the reply said "Nothing was found regarding
    late arrivals" while 2 people were late. Nothing had been looked up."""
    s = store()
    model = Model(
        Parsed(kind="lookup", query="attendance",
               params={"mode": "person", "subject": "everyone"}),
        lambda _t: "Nothing was found regarding late arrivals for today. "
                   "Can I show you who is still absent?")
    answer = s.ask("who came late today?", "admin", parser=model)
    assert answer.outcome is not S.AskOutcome.ANSWERED
    assert answer.reply is None
    assert "nothing ran" in s.audit(5)[0].detail
    assert "NOTHING WAS LOOKED UP" in model.written[0]


def test_an_invented_number_drops_the_reply():
    s = store()
    model = Model(ATTENDANCE, lambda _t: "999 people came today. Anything else?")
    answer = s.ask("who came today?", "admin", parser=model)
    assert answer.reply is None
    assert answer.rows                      # the plain result is still there
    assert "reply dropped: 999" in s.audit(5)[0].detail


def test_an_invented_person_drops_the_reply():
    s = store()
    model = Model(ATTENDANCE, lambda _t: "PERSON_987 came first. Want more?")
    answer = s.ask("who came today?", "admin", parser=model)
    assert answer.reply is None


def test_the_writer_failing_falls_back_to_today():
    def down(_t):
        raise ParserUnavailable("model restarting")

    s = store()
    answer = s.ask("who came today?", "admin", parser=Model(ATTENDANCE, down))
    assert answer.outcome is S.AskOutcome.ANSWERED
    assert answer.reply is None and answer.rows
    assert "reply not written: model restarting" in s.audit(5)[0].detail


def test_small_talk_is_written_too():
    s = store()
    model = Model(Parsed(kind="chat", say="Hi!"),
                  lambda _t: "Long day? The gates have been quiet. Want a look at who is still on site?")
    answer = s.ask("I'm so tired", "admin", parser=model)
    assert answer.outcome is S.AskOutcome.CHAT
    assert answer.reply.startswith("Long day?")
    assert answer.say is None
    assert "Facts:" in model.written[0] and "Small talk" in model.written[0]


def test_a_parser_that_cannot_write_changes_nothing():
    class RouteOnly:
        leaves_site = False
        last_tokens = 10

        def parse(self, masked, history=None):
            return ATTENDANCE

    answer = store().ask("who came today?", "admin", parser=RouteOnly())
    assert answer.reply is None and answer.rows


def test_no_model_call_when_the_allowance_is_used():
    s = MockStore()
    cfg = vgconfig.AskConfig(plan="limited", daily_tokens=10)
    s._ask_config = lambda: cfg  # type: ignore[method-assign]
    s._ask_ledger().spend(s._ask_today(), 10)
    model = Model(ATTENDANCE, honest)
    answer = s.ask("who came today?", "admin", parser=model)
    assert answer.outcome is S.AskOutcome.UNAVAILABLE
    assert model.written == []


class TestNoRepeats:
    """Mohamed, 22 Nov 2026: four replies running opened "I'm doing well,
    thanks for asking", and the last said its offer four times. The writer
    was copying its own earlier replies out of the conversation."""

    SAID = "I'm doing well, thanks for asking. Can I show you who has arrived so far?"

    def _chat(self, s, write, question="hi"):
        model = Model(Parsed(kind="chat", say="Hi"), write)
        answer = s.ask(question, "admin", parser=model,
                       history=[S.AskTurn(asked="how are you my man", said=self.SAID)])
        return model, answer

    def test_the_writer_sees_the_conversation_but_not_its_own_words(self):
        """Mohamed: "chat should have context to understand conversation,
        not question by question". The earlier messages go, marked as
        already answered; Ask's earlier replies go only as their closing
        question, so there is nothing to copy."""
        model, _ = self._chat(store(), lambda _t: "Hello there! What would you like to check?")
        sent = model.written[0]
        assert "They: how are you my man" in sent
        assert "ALREADY ANSWERED" in sent
        assert "I'm doing well" not in sent
        # Its last offer stays, so "yes" can be read as yes to it.
        assert "Can I show you who has arrived so far?" in sent
        # The new message comes last of all the conversation.
        assert sent.index("New message:") > sent.index("They: how are you")

    def test_a_sentence_from_an_earlier_reply_is_cut(self):
        _, answer = self._chat(
            store(), lambda _t: "I'm doing well, thanks for asking. "
                                "Hello again! Want the work stations?")
        assert "doing well" not in answer.reply
        assert answer.reply == "Hello again! Want the work stations?"

    def test_a_reply_that_only_repeats_is_written_again_then_dropped(self):
        s = store()
        model, answer = self._chat(s, lambda _t: self.SAID)
        assert len(model.written) == 2
        assert "Do not repeat" in model.written[1]
        assert answer.reply is None
        assert "only repeated" in s.audit(5)[0].detail

    def test_the_same_sentence_twice_in_one_reply_is_cut(self):
        from vg.ask.writer import repeated_sentences

        twice = ("I can show you who has arrived so far. Would you like that? "
                 "I can show you who has arrived so far.")
        assert repeated_sentences(twice, []) == ["I can show you who has arrived so far."]

    def test_small_talk_never_says_how_the_site_is(self):
        _, answer = self._chat(
            store(), lambda _t: "My shift has been going smoothly so far at the gates. "
                                "Want to see who is in?", question="how's your day")
        assert "smoothly" not in answer.reply
        assert answer.reply == "Want to see who is in?"


def test_an_answer_left_with_only_a_question_is_written_again():
    """Cutting repeats once left only "Would you like to see who is absent
    too?" under "who came late?" - the answer itself was gone."""
    replies = iter(["Would you like to see who is absent too?",
                    "6 people were late today. Want their week?"])
    s = store()
    model = Model(ATTENDANCE, lambda _t: next(replies))
    answer = s.ask("who came late?", "admin", parser=model)
    assert len(model.written) == 2
    assert answer.reply.startswith("6 people")


def test_a_reply_in_the_wrong_script_is_written_again():
    replies = iter(["مفيش عربيات دخلت. تحب تشوف حاجة تانية؟",
                    "mafeesh 3arabeyat da5alet. 3ayez teshoof 7aga tanya?"])
    s = store()
    model = Model(Parsed(kind="chat", say="Hi"), lambda _t: next(replies))
    answer = s.ask("ezayak ya basha 3amel eh", "admin", parser=model)
    assert len(model.written) == 2
    assert "Latin letters only" in model.written[1]
    assert answer.reply.startswith("mafeesh")


def test_the_writer_is_told_the_language_and_the_conversation():
    s = store()
    model = Model(ATTENDANCE, honest)
    s.ask("مين جه النهارده؟", "admin", parser=model,
          history=[S.AskTurn(asked="hi", said="Hello! Want today's attendance?")])
    sent = model.written[0]
    assert "Arabic" in sent
    # Only Ask's last question is passed on, never its whole earlier reply
    # (TestNoRepeats).
    assert "Your last question to them was: Want today's attendance?" in sent
    assert "Hello!" not in sent
