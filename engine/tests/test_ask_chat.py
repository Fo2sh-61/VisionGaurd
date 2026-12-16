"""Ask answers small talk like a person (owner, 16 Nov 2026).

"hello", "how are you", "thanks", "who are you": the local model labels them
"chat" and its own short reply IS the answer — no refusal note, no lookup, and
nothing taken from the Free plan's daily allowance (and nothing on screen says
so: that part is silent). A question that is not about the site at all
(weather, maths) is still declined, but in the model's one friendly line rather
than the long "I can't answer that…" note.
"""

from __future__ import annotations

from vg import config as vgconfig
from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask.local import grammar_for, CHAT
from vg.ask.parser import Parsed


class SmallTalk:
    leaves_site = False

    def __init__(self, kind: str, say: str | None, tokens: int = 3450) -> None:
        self.kind, self.say, self.tokens = kind, say, tokens
        self.last_tokens: int | None = None

    def parse(self, masked: str) -> Parsed:
        self.last_tokens = self.tokens
        return Parsed(kind=self.kind, query=None, say=self.say)


def store(plan: str = "limited") -> MockStore:
    s = MockStore()
    cfg = vgconfig.AskConfig(plan=plan, daily_tokens=50_000)
    s._ask_config = lambda: cfg  # type: ignore[method-assign]
    return s


def test_chat_is_a_label_the_local_model_can_write():
    assert CHAT == "chat"
    assert '"\\"chat\\""' in grammar_for(("attendance",), ("subject",))


def test_hello_is_answered_in_the_models_own_words():
    s = store()
    answer = s.ask("hello", "admin", parser=SmallTalk("chat", "Hi! Anything to check on the site?"))
    assert answer.outcome is S.AskOutcome.CHAT
    assert answer.say == "Hi! Anything to check on the site?"
    assert answer.note is None and answer.rows == [] and answer.understood is None


def test_small_talk_never_takes_from_the_allowance():
    s = store()
    before = s.ask_usage().used
    s.ask("how are you", "admin", parser=SmallTalk("chat", "All good, thanks!"))
    assert s.ask_usage().used == before


def test_small_talk_is_on_the_audit_trail_like_any_question():
    s = store()
    s.ask("thanks", "it", parser=SmallTalk("chat", "You're welcome!"), role="it")
    entry = s.audit(10)[0]
    assert entry.action == "ask" and "chat" in (entry.detail or "")


def test_off_topic_is_declined_in_one_friendly_line_not_the_long_note():
    s = store()
    answer = s.ask("what's the weather", "admin",
                   parser=SmallTalk("off_topic", "I only know this site — want today's attendance?"))
    assert answer.outcome is S.AskOutcome.UNSUPPORTED
    assert answer.note is None
    assert answer.say == "I only know this site — want today's attendance?"


def test_off_topic_still_counts_like_a_question():
    s = store()
    before = s.ask_usage().used
    s.ask("2+2", "admin", parser=SmallTalk("off_topic", "Not my thing — want the camera status?", 900))
    assert s.ask_usage().used == before + 900


def test_chat_with_no_words_falls_back_to_the_plain_note():
    """A model that labelled chat but wrote nothing must not leave a blank bubble."""
    s = store()
    answer = s.ask("hey", "admin", parser=SmallTalk("chat", None))
    assert answer.outcome is S.AskOutcome.UNSUPPORTED
    assert answer.note is not None
