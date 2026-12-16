"""Ask's plan and daily token allowance (console v2, Home chat panel).

The rules: the limited plan stops at its allowance and says so, nothing is
sent once it is spent, the count is whatever the parser reported (never a
number this side invented), and the unlimited plan has no allowance to show.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from vg import config as vgconfig
from vg.api import notes
from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask.parser import Parsed, ParserUnavailable
from vg.ask.usage import AskUsageLedger


class CountingParser:
    """Answers one query and reports a token cost, like a real parser."""

    def __init__(self, tokens: int | None) -> None:
        self.tokens = tokens
        self.last_tokens: int | None = None
        self.calls = 0

    def parse(self, masked_question: str) -> Parsed:
        self.calls += 1
        self.last_tokens = self.tokens
        return Parsed(query="vehicles_inside")


class FailingParser:
    """The model read the question and then failed: tokens were still used."""

    last_tokens: int | None = None

    def parse(self, masked_question: str) -> Parsed:
        self.last_tokens = 300
        raise ParserUnavailable("timeout")


def _store(plan: str, daily: int = 1_000) -> MockStore:
    store = MockStore()
    cfg = vgconfig.AskConfig(plan=plan, daily_tokens=daily)
    store._ask_config = lambda: cfg  # type: ignore[method-assign]
    return store


def test_unlimited_has_no_allowance_and_still_counts():
    store = _store("unlimited")
    store.ask("which cars are inside", "tester", parser=CountingParser(700))
    usage = store.ask_usage()
    assert usage.plan == "unlimited"
    assert usage.allowance is None
    assert usage.used == 700


def test_limited_counts_what_the_parser_reported():
    store = _store("limited", 1_000)
    answer = store.ask("which cars are inside", "tester", parser=CountingParser(400))
    # The mock store has no database, so its count is honestly in memory.
    assert answer.usage == S.AskUsage(plan="limited", allowance=1_000, used=400,
                                      counted_in_memory=True)


def test_spent_allowance_refuses_and_sends_nothing():
    store = _store("limited", 1_000)
    parser = CountingParser(1_000)
    store.ask("which cars are inside", "tester", parser=parser)
    assert parser.calls == 1

    answer = store.ask("which cars are inside", "tester", parser=parser)
    assert parser.calls == 1, "a spent allowance must not reach the model"
    assert answer.outcome is S.AskOutcome.UNAVAILABLE
    assert answer.note is not None and answer.note.code == "ask.quota_spent"
    assert answer.note.args["allowance"] == 1_000
    assert answer.sent_off_site == ""
    # Still audited, and the audit row says it was refused.
    assert store.audit(1)[0].detail == "refused: allowance used"


def test_a_failed_parse_still_counts_its_tokens():
    store = _store("limited", 1_000)
    answer = store.ask("which cars are inside", "tester", parser=FailingParser())
    assert answer.outcome is S.AskOutcome.UNAVAILABLE
    assert answer.usage is not None and answer.usage.used == 300


def test_unreported_tokens_are_not_invented():
    store = _store("limited", 1_000)
    store.ask("which cars are inside", "tester", parser=CountingParser(None))
    assert store.ask_usage().used == 0


def test_quota_note_is_declared():
    assert "ask.quota_spent" in notes.CODES


def test_ledger_survives_a_restart():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "vg.db"
        first = AskUsageLedger(path)
        first.spend("2026-11-15", 250)
        first.spend("2026-11-15", 50)
        first.close_db()
        again = AskUsageLedger(path)
        try:
            assert again.used("2026-11-15") == 300
            assert again.used("2026-11-16") == 0, "a new day starts at zero"
        finally:
            again.close_db()


def test_a_broken_database_counts_in_memory_and_says_so():
    """A failing ledger must never turn a question into a 500."""
    with tempfile.TemporaryDirectory() as tmp:
        store = _store("limited", 1_000)
        today = store._ask_today()                 # the store's own day, never a written date:
        ledger = AskUsageLedger(Path(tmp) / "vg.db")  # a fixed one broke the day after it was written
        assert ledger.persistent
        ledger._conn.close()                       # the file stops answering
        assert ledger.spend(today, 120) == 120
        assert ledger.used(today) == 120
        assert not ledger.persistent

        store.ask_ledger = ledger
        answer = store.ask("which cars are inside", "tester", parser=CountingParser(80))
        assert answer.outcome is S.AskOutcome.ANSWERED
        assert answer.usage.used == 200
        assert answer.usage.counted_in_memory


def test_a_database_count_is_not_flagged_as_memory():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store("limited", 1_000)
        store.ask_ledger = AskUsageLedger(Path(tmp) / "vg.db")
        try:
            assert store.ask_usage().counted_in_memory is False
        finally:
            store.ask_ledger.close_db()


@pytest.mark.parametrize("raw, problem", [
    ({"plan": "gold"}, "plan"),
    ({"daily_tokens": 0}, "daily_tokens"),
    ({"daily_tokens": "lots"}, "daily_tokens"),
])
def test_config_refuses_nonsense(raw, problem):
    with pytest.raises(vgconfig.ConfigError, match=problem):
        vgconfig.AskConfig.parse(raw, "ask")


def test_usage_endpoint_answers_every_role(authed):
    from vg.api import app as app_module

    client = authed(app_module.create_app(), role="it")
    reply = client.get("/ask/usage")
    assert reply.status_code == 200
    assert reply.json()["plan"] in ("unlimited", "limited")
