"""Interactive pieces under Ask's reply (spec 031, part 2): the model picks
them with SHOW/CHOICES/NEXT lines, code fills them, labels are checked."""

from __future__ import annotations

from vg import config as vgconfig
from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask.parser import Parsed
from vg.ask.writer import split_pieces


class Model:
    leaves_site = False

    def __init__(self, parsed: Parsed, reply: str) -> None:
        self.parsed, self.reply = parsed, reply
        self.last_tokens = 1
        self.sent: list[str] = []

    def parse(self, masked, history=None):
        return self.parsed

    def write(self, text):
        self.sent.append(text)
        return self.reply


def store() -> MockStore:
    s = MockStore()
    cfg = vgconfig.AskConfig(plan="unlimited")
    s._ask_config = lambda: cfg  # type: ignore[method-assign]
    return s


GRADE_7 = Parsed(kind="lookup", query="attendance",
                 params={"mode": "group", "subject": "Grade 7"})


def blocks_of(answer, kind):
    return [b for b in answer.blocks if b.kind == kind]


def test_the_lines_are_read_and_taken_out_of_the_reply():
    body, pieces = split_pieces(
        "6 were late today. Want the absent too?\n"
        "SHOW: table\nCHOICES: Yes | No thanks\nNEXT: who is absent? | who left early?")
    assert body == "6 were late today. Want the absent too?"
    assert pieces.show == {"table"}
    assert pieces.choices == ["Yes", "No thanks"]
    assert pieces.next == ["who is absent?", "who left early?"]


def test_a_line_written_inline_is_found_too():
    body, pieces = split_pieces("6 were late. Want more? SHOW: table")
    assert body == "6 were late. Want more?" and pieces.show == {"table"}


def test_a_table_is_built_from_the_lookups_own_rows():
    s = store()
    answer = s.ask("who came today in grade 7?", "admin", parser=Model(
        GRADE_7, "6 were late in Grade 7 today. Want the absent ones?\nSHOW: table"))
    [table] = blocks_of(answer, "table")
    assert table.columns[0] == "person"
    assert "status" in table.columns and "time" in table.columns
    assert len(table.rows) == len(answer.rows)
    assert [r.cells["person"] for r in table.rows] == [r.label for r in answer.rows]


def test_no_table_without_the_models_pick():
    answer = store().ask("who came today in grade 7?", "admin",
                         parser=Model(GRADE_7, "6 were late in Grade 7. Want more?"))
    assert answer.blocks == []


def test_choices_only_under_a_question_and_with_checked_labels():
    answer = store().ask("who came today in grade 7?", "admin", parser=Model(
        GRADE_7, "6 were late in Grade 7. Do you want today or yesterday?\n"
                 "CHOICES: Today | Yesterday | 99 more days"))
    [choices] = blocks_of(answer, "choices")
    # "99 more days" states a number the result never had: dropped alone.
    assert [o.label for o in choices.options] == ["Today", "Yesterday"]
    assert all(o.ask == o.label for o in choices.options)


def test_no_choices_under_a_reply_that_asks_nothing():
    answer = store().ask("who came today in grade 7?", "admin", parser=Model(
        GRADE_7, "6 were late in Grade 7 today.\nCHOICES: Yes | No"))
    assert not blocks_of(answer, "choices")


def test_next_questions_with_an_invented_person_are_dropped():
    answer = store().ask("who came today in grade 7?", "admin", parser=Model(
        GRADE_7, "6 were late in Grade 7. Want more?\n"
                 "NEXT: who is absent in Grade 7? | where did PERSON_77 go?"))
    [nxt] = blocks_of(answer, "suggestions")
    assert [o.label for o in nxt.options] == ["who is absent in Grade 7?"]


def test_the_writer_is_told_a_table_is_available():
    model = Model(GRADE_7, "6 were late in Grade 7. Want more?")
    store().ask("who came today in grade 7?", "admin", parser=model)
    assert "A table is available" in model.sent[0]


def test_no_pieces_when_the_reply_is_dropped():
    answer = store().ask("who came today in grade 7?", "admin", parser=Model(
        GRADE_7, "999 were late. Want more?\nSHOW: table\nCHOICES: Yes | No"))
    assert answer.reply is None and answer.blocks == []


class TestCharts:
    """Charts (spec 031 part 2): the model picks one, code fills it from the
    lookup's own figures; an unmeasured area is a gap, never a zero."""

    COUNT = Parsed(kind="lookup", query="count_trend", params={"place": "All"})

    def test_a_chart_is_drawn_from_the_lookups_own_figures(self):
        s = store()
        answer = s.ask("busiest hour?", "admin", parser=Model(
            self.COUNT, "It peaked at 11:00 with 372. Want the week?\nSHOW: chart"))
        [chart] = blocks_of(answer, "chart")
        bars = s.count("All", "Today by hour").bars
        assert chart.style == "bar" and chart.measure == "people"
        assert [(p.label, p.value) for p in chart.points] == [
            (b.label, float(b.value)) for b in bars]

    def test_the_writer_is_told_a_chart_is_available(self):
        model = Model(self.COUNT, "It peaked at 11:00 with 372. Want more?")
        store().ask("busiest hour?", "admin", parser=model)
        assert "A chart is available" in model.sent[0]

    def test_no_chart_without_the_models_pick(self):
        answer = store().ask("busiest hour?", "admin", parser=Model(
            self.COUNT, "It peaked at 11:00 with 372. Want more?"))
        assert not blocks_of(answer, "chart")

    def test_asking_for_a_chart_gets_one_whatever_the_model_picked(self):
        """Live, 23 Nov 2026: "...show a chart" got a table."""
        for q, reply in (
                ("busiest hour? show me a chart", "It peaked at 11:00 with 372. Want more?"),
                ("اعرضهالي رسم بياني", "الذروة كانت الساعة 11:00 بـ 372. تحب تشوف الأسبوع؟"),
                ("warini graph lel sa3at", "el zar7ma kanet 11:00, 372. te7eb el esbo3?")):
            answer = store().ask(q, "admin", parser=Model(self.COUNT, reply + "\nSHOW: table"))
            assert blocks_of(answer, "chart"), q

    def test_an_area_nobody_measures_is_a_gap_not_a_zero(self):
        from vg.ask import find

        s = store()
        result = s.count("All", "Today by hour")
        answer = find("headcount").run(s, {"place": "All"})
        for area, (label, value) in zip(result.areas, answer.chart.points):
            assert label == area.name
            assert value == (float(area.count) if area.live else None)


class TestLive:
    def test_a_live_lookup_carries_a_live_piece(self):
        answer = store().ask("how many on site?", "admin", parser=Model(
            Parsed(kind="lookup", query="headcount", params={"place": "All"}),
            "There are 787 people on site. Want each area?"))
        [live] = blocks_of(answer, "live")
        assert live.query == "headcount" and live.params["place"] == "All"
        assert live.every == 10

    def test_a_lookup_that_is_not_live_has_none(self):
        answer = store().ask("who came today in grade 7?", "admin", parser=Model(
            GRADE_7, "6 were late in Grade 7. Want more?"))
        assert not blocks_of(answer, "live")

    def test_refresh_reads_again_without_the_model_or_the_audit(self):
        s = store()
        before = len(s.audit(500))
        fresh = s.ask_refresh(S.AskRefreshRequest(
            query="count_trend", params={"place": "All"}, kinds=["chart", "table"]))
        assert fresh.headline and fresh.at is not None
        assert {b.kind for b in fresh.blocks} == {"chart", "table"}
        assert len(s.audit(500)) == before

    def test_refresh_refuses_a_lookup_that_is_not_live(self):
        import pytest

        with pytest.raises(ValueError):
            store().ask_refresh(S.AskRefreshRequest(query="person_path",
                                                    params={"person": "Layla Ahmed"}))

    def test_refresh_keeps_the_role_rule(self, monkeypatch):
        import pytest

        from vg.ask import menu

        # A live lookup on an admin-only path is refused to IT, as on the page.
        query = menu.find("headcount")
        monkeypatch.setattr(menu, "QUERIES", tuple(
            q if q.id != "headcount" else
            type(q)(**{**q.__dict__, "reads": "/people"}) for q in menu.QUERIES))
        assert menu.find("headcount").reads == "/people" != query.reads
        with pytest.raises(PermissionError):
            store().ask_refresh(S.AskRefreshRequest(query="headcount"), role="it")

    def test_the_route(self, authed):
        from vg.api import app as app_module

        app_module.set_store(store())
        client = authed(app_module.create_app(), role="it")
        ok = client.post("/ask/refresh", json={"query": "attention_now"})
        assert ok.status_code == 200 and "at" in ok.json()
        # /count is manager-only (spec 038 D2), so a Teacher is refused.
        denied = client.post("/ask/refresh", json={"query": "headcount",
                                                   "params": {"place": "All"}})
        assert denied.status_code == 403
        bad = client.post("/ask/refresh", json={"query": "person_path"})
        assert bad.status_code == 400


def test_the_wire_shape():
    block = S.AskBlock(kind="table", columns=["person"],
                       rows=[S.AskTableRow(cells={"person": "Layla"})])
    wire = block.model_dump(by_alias=True)
    assert wire["kind"] == "table" and wire["rows"][0]["cells"] == {"person": "Layla"}
