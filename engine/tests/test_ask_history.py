"""Ask reads a reply in the context of the conversation (owner, 18 Nov 2026).

Real failure: Ask offered "would you like to check today's attendance?", the
guard typed "yes", and Ask refused again, because the engine saw one question.
The chat now sends the last exchanges (what was asked, and Ask's own closing
question - never a result) as `history`; the engine keeps nothing.

Nothing here needs a model. What a real model makes of it is measured by
`engine/tools/ask_corpus.py --provider local --corpus conversations`.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask.local import LocalModel, LocalParser, merge_names
from vg.ask.menu import PARAM_NAMES, QUERY_IDS
from vg.ask.parser import (CloudParser, Parsed, UnavailableParser,
                           history_block)

TODAY = date(2026, 11, 18)


class Recorder:
    """A parser that records exactly what it was handed."""

    leaves_site = True

    def __init__(self, **kw) -> None:
        self.parsed = Parsed(**kw)
        self.calls: list[tuple[str, object]] = []
        self.last_tokens = None

    def parse(self, masked_question: str, history=None) -> Parsed:
        self.calls.append((masked_question, history))
        return self.parsed


class OneArgument:
    """A parser written before history existed."""

    leaves_site = True
    last_tokens = None

    def __init__(self) -> None:
        self.saw: list[str] = []

    def parse(self, masked_question: str) -> Parsed:
        self.saw.append(masked_question)
        return Parsed(query=None)


def turn(asked: str, said: str | None = None) -> S.AskTurn:
    return S.AskTurn(asked=asked, said=said)


# -- the route -------------------------------------------------------------

class TestRoute:
    def _post(self, authed, *bodies):
        from vg.api import app as app_module
        from vg.api.app import create_app

        app_module.set_store(MockStore())
        client = authed(create_app())
        replies = [client.post("/ask", json=b) for b in bodies]
        return replies[0] if len(replies) == 1 else replies

    def test_history_is_accepted(self, authed):
        r = self._post(authed, {"question": "yes", "history": [
            {"asked": "hello", "said": "Want today's attendance?"},
            {"asked": "thanks", "said": None}]})
        assert r.status_code == 200

    def test_history_is_optional(self, authed):
        for r in self._post(authed, {"question": "hello"},
                            {"question": "hello", "history": []}):
            assert r.status_code == 200

    def test_eleven_exchanges_are_refused(self, authed):
        history = [{"asked": f"q{i}", "said": None} for i in range(11)]
        r = self._post(authed, {"question": "yes", "history": history})
        assert r.status_code == 422

    def test_ten_exchanges_are_fine(self, authed):
        history = [{"asked": f"q{i}", "said": None} for i in range(10)]
        r = self._post(authed, {"question": "yes", "history": history})
        assert r.status_code == 200

    def test_an_oversized_string_is_refused(self, authed):
        for r in self._post(
                authed,
                {"question": "yes", "history": [
                    {"asked": "x" * 501, "said": None}]},
                {"question": "yes", "history": [
                    {"asked": "ok", "said": "y" * 401}]}):
            assert r.status_code == 422

    def test_the_route_hands_history_to_the_store(self, authed, monkeypatch):
        seen = {}

        def spy(self, question, actor, parser=None, role="admin", history=None):
            seen["history"] = history
            return S.AskAnswer(outcome=S.AskOutcome.UNSUPPORTED)

        monkeypatch.setattr(MockStore, "ask", spy)
        self._post(authed, {"question": "yes", "history": [
            {"asked": "hello", "said": "Want attendance?"}]})
        assert [(t.asked, t.said) for t in seen["history"]] == [
            ("hello", "Want attendance?")]


# -- masking ---------------------------------------------------------------

class TestMasking:
    def test_the_same_name_is_the_same_placeholder_in_every_turn(self):
        store = MockStore()
        parser = Recorder(kind="lookup", query="person_path",
                          params={"person": "PERSON_1"})
        store.ask("where did he go after?", "admin", parser=parser, history=[
            turn("did Layla Ahmed come in today",
                 "Would you like to see where Layla Ahmed went next?")])
        question, history = parser.calls[0]
        asked, said = history[0]
        # Whatever the placeholder is, it is one and the same everywhere.
        import re
        placeholder = re.search(r"PERSON_\d+", asked).group()
        assert placeholder in said
        assert "Layla" not in asked + " " + said

    def test_nothing_unmasked_reaches_the_parser(self):
        store = MockStore()
        parser = Recorder(query=None)
        store.ask("and Omar Khaled?", "admin", parser=parser, history=[
            turn("is Layla Ahmed here", "Do you want Layla Ahmed's path?"),
            turn("and Tarek Nassar", None)])
        everything = json.dumps(parser.calls, ensure_ascii=False)
        for name in ("Layla", "Ahmed", "Omar", "Khaled", "Tarek", "Nassar"):
            assert name not in everything

    def test_a_name_from_an_earlier_turn_is_put_back_in_the_answer(self):
        store = MockStore()
        first = store.ask("is Layla Ahmed here", "admin",
                          parser=Recorder(query=None))
        assert first is not None
        placeholder = Recorder(query=None)
        store.ask("x", "admin", parser=placeholder,
                  history=[turn("is Layla Ahmed here", None)])
        import re
        token = re.search(r"PERSON_\d+", placeholder.calls[0][1][0][0]).group()
        # The model names the person only by the placeholder it read in the
        # earlier turn; the store must still resolve it.
        parser = Recorder(kind="lookup", query="person_path",
                          params={"person": token})
        answer = store.ask("where did he go after?", "admin", parser=parser,
                           history=[turn("is Layla Ahmed here", None)])
        assert answer.understood is not None
        assert answer.understood.params["person"] == "Layla Ahmed"

    def test_the_parser_gets_the_history_oldest_first(self):
        store = MockStore()
        parser = Recorder(query=None)
        store.ask("yes", "admin", parser=parser, history=[
            turn("first question", "first reply?"),
            turn("second question", None),
            turn("third question", "third reply?")])
        _, history = parser.calls[0]
        assert [a for a, _ in history] == [
            "first question", "second question", "third question"]
        assert [s for _, s in history] == ["first reply?", None, "third reply?"]

    def test_a_stray_word_in_an_earlier_turn_is_reported(self):
        store = MockStore()
        parser = Recorder(kind="lookup", query="headcount",
                          params={"place": "Sports hall"})
        answer = store.ask("and the sports hall?", "admin", parser=parser,
                           history=[turn("did Zubaida come today", None)])
        assert answer.note is not None
        assert answer.note.code == "ask.words_left_site"
        assert "Zubaida" in answer.note.args["words"]


# -- the audit trail -------------------------------------------------------

class TestAudit:
    def test_the_row_says_how_many_earlier_exchanges_went(self):
        store = MockStore()
        store.ask("yes", "admin", parser=Recorder(query=None),
                  history=[turn("a", "b?"), turn("c", None)])
        detail = store.audit(1)[0].detail
        assert detail.startswith("sent: yes (+2 earlier exchanges)")

    def test_a_local_model_row_says_so_too(self):
        store = MockStore()
        parser = Recorder(query=None)
        parser.leaves_site = False
        store.ask("yes", "admin", parser=parser, history=[turn("a", None)])
        assert store.audit(1)[0].detail.startswith(
            "answered on site: yes (+1 earlier exchanges)")

    def test_no_history_leaves_the_row_as_it_was(self):
        store = MockStore()
        store.ask("yes", "admin", parser=Recorder(query=None))
        assert store.audit(1)[0].detail.startswith("sent: yes")
        assert "earlier" not in store.audit(1)[0].detail

    def test_the_answer_still_shows_only_the_question(self):
        store = MockStore()
        answer = store.ask("yes", "admin", parser=Recorder(query=None),
                           history=[turn("secret-ish earlier", None)])
        assert answer.sent_off_site == "yes"


# -- old parsers -----------------------------------------------------------

class TestOldParsers:
    def test_a_one_argument_parser_still_answers_a_first_question(self):
        store = MockStore()
        parser = OneArgument()
        store.ask("hello", "admin", parser=parser)
        store.ask("hello", "admin", parser=parser, history=[])
        assert parser.saw == ["hello", "hello"]

    def test_the_unavailable_parser_takes_history(self):
        from vg.ask.parser import ParserUnavailable
        with pytest.raises(ParserUnavailable):
            UnavailableParser("no key").parse("yes", history=[("a", None)])

    def test_history_with_the_unavailable_parser_is_still_a_payload(self):
        answer = MockStore().ask("yes", "admin",
                                 parser=UnavailableParser("no key"),
                                 history=[turn("a", "b?")])
        assert answer.outcome is S.AskOutcome.UNAVAILABLE


# -- the prompt ------------------------------------------------------------

def _local() -> LocalParser:
    model = LocalModel(None, None, "gpu")        # never started
    return LocalParser(model=model, query_ids=QUERY_IDS,
                       param_names=PARAM_NAMES, instructions="THE MENU",
                       today=lambda: TODAY)


def _old_local_text(question: str) -> str:
    """The text the local parser sent before history existed, written out."""
    from vg.ask.local import language_of
    from datetime import timedelta
    today = TODAY
    return (f"Today is {today.isoformat()} ({today:%A}). "
            f"Yesterday was {(today - timedelta(days=1)).isoformat()}. "
            f'Write "say" in {language_of(question)}.\n'
            f"Question: {question}")


class TestPrompt:
    @pytest.mark.parametrize("history", [None, []])
    @pytest.mark.parametrize("question", [
        "how many in the Library", "مين غاب النهاردة", "meen ghab embare7"])
    def test_local_text_without_history_is_what_it_always_was(self, question,
                                                                history):
        assert _local().user_text(question, TODAY, history) == \
            _old_local_text(question)

    @pytest.mark.parametrize("history", [None, []])
    def test_cloud_text_without_history_is_what_it_always_was(self, history):
        parser = CloudParser(model="m", api_key="k", query_ids=QUERY_IDS,
                             instructions="THE MENU")
        assert parser.input_for("how many in the Library", history) == \
            "THE MENU\n\nQuestion: how many in the Library"

    def test_local_history_comes_after_the_fixed_part_and_before_the_question(self):
        text = _local().user_text("yes", TODAY, [
            ("hello", "Want today's attendance?"), ("thanks", None)])
        assert "Conversation so far (oldest first):" in text
        assert text.index("Asked: hello") < text.index("Asked: thanks")
        assert "You replied: Want today's attendance?" in text
        assert text.count("You replied:") == 1           # null said is skipped
        assert text.endswith("Question: yes")
        assert text.index("Conversation so far") < text.index("Question: yes")
        assert "accepts your last offer" in text

    def test_the_fixed_instructions_never_change(self):
        # The cached part: system message is the menu and the examples only.
        parser = _local()
        assert "Conversation so far" not in parser._system
        assert "accepts your last offer" not in parser._system

    def test_cloud_history_is_rendered_before_the_question(self):
        parser = CloudParser(model="m", api_key="k", query_ids=QUERY_IDS,
                             instructions="THE MENU")
        text = parser.input_for("yes", [("hello", "Want attendance?")])
        assert text.startswith("THE MENU\n\n")
        assert text.endswith("Question: yes")
        assert "Asked: hello" in text

    def test_a_long_conversation_keeps_the_newest_within_the_budget(self):
        history = [(f"question number {i} " + "x" * 190, "r" * 190)
                   for i in range(10)]
        block = history_block(history)
        assert len(block) < 2400
        assert "question number 9" in block
        assert "question number 0" not in block

    def test_a_short_reply_answers_in_the_conversations_language(self):
        text = _local().user_text("yes", TODAY, [("مين غاب النهاردة", None)])
        assert 'Write "say" in Egyptian Arabic' in text
        # A new long English question stands on its own language.
        text = _local().user_text("how many people are in the Library now",
                                  TODAY, [("مين غاب النهاردة", None)])
        assert 'Write "say" in English' in text

    def test_a_person_named_only_earlier_is_still_grounded(self, monkeypatch):
        """tidy() drops a placeholder the question never named; the
        conversation counts as naming it."""
        import vg.ask.local as local_module

        model = LocalModel(None, None, "gpu")
        model.state = "ready"
        model.port = 1
        parser = LocalParser(model=model, query_ids=QUERY_IDS,
                             param_names=PARAM_NAMES, instructions="M",
                             today=lambda: TODAY)
        reply = {"choices": [{"message": {"content": json.dumps({
            "kind": "lookup", "query": "person_path", "missing": None,
            "params": {"person": "PERSON_1"}, "say": "x?"})}}],
            "usage": {"total_tokens": 5}}

        class Response:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps(reply).encode()

        monkeypatch.setattr(local_module.urllib.request, "urlopen",
                            lambda *a, **k: Response())
        with_history = parser.parse("where did he go after?",
                                    [("is PERSON_1 here", None)])
        assert with_history.params == {"person": "PERSON_1"}
        without = parser.parse("where did he go after?")
        assert "person" not in without.params          # invented -> dropped


def test_merge_names_still_exported():
    assert merge_names("PERSON_1 PERSON_1") == "PERSON_1"
