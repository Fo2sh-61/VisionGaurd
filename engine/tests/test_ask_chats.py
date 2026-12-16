"""Chat memory and past chats (spec 031, part 3)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from vg import config as vgconfig
from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask.chats import KEEP_PER_ACCOUNT, AskChats, title_of
from vg.ask.parser import HISTORY_CHARS, history_block, memory_of


def me(text: str) -> dict:
    return {"id": 1, "who": "me", "text": text}


# ---------------------------------------------------------------------------
# memory percentage (P31-FR-024, SC-011)
# ---------------------------------------------------------------------------

class TestMemory:
    def test_an_empty_chat_is_empty(self):
        assert memory_of([]) == (0, False)

    def test_it_reaches_100_exactly_when_the_oldest_starts_to_be_left_out(self):
        """SC-011: grow a chat message by message; the percentage hits 100
        no later than the first exchange the model is no longer shown."""
        turns: list[tuple[str, str | None]] = []
        first_forgotten = None
        for n in range(1, 40):
            turns.append((f"question {n} " + "x" * 120, f"reply {n} " + "y" * 120))
            percent, forgetting = memory_of(turns[-10:])
            shown = history_block(turns[-10:]).count("Asked:")
            if shown < len(turns) and first_forgotten is None:
                first_forgotten = n
                assert percent == 100, f"forgetting at {n} but only {percent}%"
            assert 0 <= percent <= 100
        assert first_forgotten is not None

    def test_ten_exchanges_is_full_even_when_short(self):
        assert memory_of([("hi", "hello")] * 10)[0] == 100
        assert memory_of([("hi", "hello")] * 5)[0] == 50

    def test_long_exchanges_fill_it_by_characters(self):
        long_turn = ("a" * 200, "b" * 200)
        percent, forgetting = memory_of([long_turn] * 6)
        assert percent == 100 and forgetting
        assert HISTORY_CHARS == 1800

    def test_every_answer_says_how_full_the_memory_is(self):
        s = MockStore()
        cfg = vgconfig.AskConfig(plan="unlimited")
        s._ask_config = lambda: cfg  # type: ignore[method-assign]

        class Chat:
            leaves_site = False
            last_tokens = 1

            def parse(self, masked, history=None):
                from vg.ask.parser import Parsed
                return Parsed(kind="chat", say="Hi!")

        answer = s.ask("hello", "admin", parser=Chat(),
                       history=[S.AskTurn(asked="hi", said="Hello!")] * 3)
        # 3 earlier exchanges + this one = what the NEXT question carries.
        assert answer.memory.percent == 40 and not answer.memory.forgetting

    def test_the_tenth_exchange_says_the_next_question_forgets(self):
        s = MockStore()
        cfg = vgconfig.AskConfig(plan="unlimited")
        s._ask_config = lambda: cfg  # type: ignore[method-assign]

        class Chat:
            leaves_site = False
            last_tokens = 1

            def parse(self, masked, history=None):
                from vg.ask.parser import Parsed
                return Parsed(kind="chat", say="Hi!")

        full = s.ask("hello", "admin", parser=Chat(),
                     history=[S.AskTurn(asked="hi", said="Hello!")] * 9)
        assert full.memory.percent == 100 and not full.memory.forgetting
        over = s.ask("hello", "admin", parser=Chat(),
                     history=[S.AskTurn(asked="hi", said="Hello!")] * 10)
        assert over.memory.forgetting


# ---------------------------------------------------------------------------
# past chats (P31-FR-025..027, SC-012)
# ---------------------------------------------------------------------------

@pytest.fixture(params=["memory", "database"])
def chats(request):
    if request.param == "memory":
        yield AskChats()
        return
    with tempfile.TemporaryDirectory() as tmp:
        store = AskChats(Path(tmp) / "vg.db")
        yield store
        store.close_db()              # before the tempdir, or Windows fails it


class TestChats:
    def test_saved_then_listed_then_read_back(self, chats):
        chats.save("u1", "c1", [me("who came late today?")])
        [row] = chats.list("u1")
        assert row["id"] == "c1" and row["title"] == "who came late today?"
        assert chats.get("u1", "c1")["messages"] == [me("who came late today?")]

    def test_saving_again_replaces_the_chat(self, chats):
        chats.save("u1", "c1", [me("one")])
        chats.save("u1", "c1", [me("one"), me("two")])
        assert len(chats.list("u1")) == 1
        assert len(chats.get("u1", "c1")["messages"]) == 2

    def test_only_the_last_ten_per_account_are_kept(self, chats):
        import time

        for n in range(KEEP_PER_ACCOUNT + 3):
            chats.save("u1", f"c{n}", [me(f"q{n}")])
            time.sleep(0.002)          # distinct updated_at
        ids = [r["id"] for r in chats.list("u1")]
        assert len(ids) == KEEP_PER_ACCOUNT
        assert ids[0] == f"c{KEEP_PER_ACCOUNT + 2}" and "c0" not in ids

    def test_one_account_never_sees_anothers(self, chats):
        """SC-012."""
        chats.save("u1", "c1", [me("mine")])
        assert chats.list("u2") == []
        assert chats.get("u2", "c1") is None
        assert chats.delete("u2", "c1") is False
        assert chats.get("u1", "c1") is not None

    def test_the_same_id_in_two_accounts_is_two_chats(self, chats):
        chats.save("u1", "c1", [me("one")])
        chats.save("u2", "c1", [me("two")])
        assert chats.get("u1", "c1")["title"] == "one"
        assert chats.get("u2", "c1")["title"] == "two"

    def test_delete(self, chats):
        chats.save("u1", "c1", [me("x")])
        assert chats.delete("u1", "c1") is True
        assert chats.list("u1") == []

    def test_deleting_an_account_deletes_its_chats(self, chats):
        chats.save("u1", "c1", [me("x")])
        chats.save("u2", "c2", [me("y")])
        assert chats.delete_account("u1") == 1
        assert chats.list("u1") == [] and len(chats.list("u2")) == 1


def test_the_title_is_the_first_question_cut_short():
    assert title_of([{"who": "bot"}, me("  who   came\nlate?  ")]) == "who came late?"
    assert title_of([me("x" * 80)]).endswith("…")
    assert title_of([]) == ""


class TestRoutes:
    def _client(self, authed, role="admin"):
        from vg.api import app as app_module

        app_module.set_store(MockStore())
        return authed(app_module.create_app(), role)

    def test_save_list_read_delete(self, authed):
        c = self._client(authed)
        assert c.post("/ask/chats/c1", json={"messages": [me("hello")]}).status_code == 200
        assert [r["id"] for r in c.get("/ask/chats").json()] == ["c1"]
        assert c.get("/ask/chats/c1").json()["messages"] == [me("hello")]
        assert c.delete("/ask/chats/c1").status_code == 204
        assert c.get("/ask/chats/c1").status_code == 404

    def test_the_account_comes_from_the_session(self, authed, sign_in):
        from fastapi.testclient import TestClient

        from vg.api import app as app_module

        app_module.set_store(MockStore())
        app = app_module.create_app()
        admin = TestClient(app, headers={"Authorization": f"Bearer {sign_in(app, 'admin')}"})
        it = TestClient(app, headers={"Authorization": f"Bearer {sign_in(app, 'it')}"})
        admin.post("/ask/chats/c1", json={"messages": [me("admin's")]})
        assert it.get("/ask/chats").json() == []
        assert it.get("/ask/chats/c1").status_code == 404
        assert it.delete("/ask/chats/c1").status_code == 404
