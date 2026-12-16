"""Spec 031, batch 1: the lookups Ask gained - work stations, zone status,
what needs attention, counts over time - and the whole-site rule."""

from __future__ import annotations

import pytest

from vg.api import schemas as S
from fixture_store import MockStore
from vg.ask import Dictionary, find
from vg.ask.writer import facts_for


@pytest.fixture
def store() -> MockStore:
    return MockStore()


@pytest.mark.parametrize("query", ["station_status", "zone_status",
                                   "attention_now", "count_trend"])
def test_each_new_lookup_answers_from_the_store(store, query):
    answer = find(query).run(store, {})
    assert answer.rows, f"{query} returned nothing on the demo site"
    assert answer.facts, f"{query} gave the writer no figures"


def test_a_station_named_that_does_not_exist_asks_which(store):
    with pytest.raises(ValueError):
        find("station_status").run(store, {"station": "No such desk"})


def test_a_zone_named_that_does_not_exist_asks_which(store):
    with pytest.raises(ValueError):
        find("zone_status").run(store, {"zone": "Atlantis"})


def test_a_paused_zone_says_who_paused_it_without_naming_them_to_the_model(store):
    zones = store.zones()
    paused = zones[0].model_copy(update={"enabled": False, "paused_by": "Layla Ahmed"})
    store.zones = lambda include_deleted=False: [paused, *zones[1:]]  # type: ignore[method-assign]
    answer = find("zone_status").run(store, {})
    text, used = facts_for("answered", "zone_status", {}, answer.headline,
                           answer.rows, None, Dictionary.build(["Layla Ahmed"], []),
                           "2026-11-22", extra=answer.facts)
    assert "paused by PERSON_" in text
    assert "Layla" not in text and "Layla Ahmed" in used.values()


def test_a_stations_assignee_is_hidden_from_the_writer(store):
    stations = store.stations()
    staffed = stations[0].model_copy(update={"assignee_name": "Omar Khaled"})
    store.stations = lambda include_deleted=False: [staffed]  # type: ignore[method-assign]
    answer = find("station_status").run(store, {})
    text, used = facts_for("answered", "station_status", {}, [], answer.rows,
                           None, Dictionary.build([], []), "2026-11-22",
                           extra=answer.facts)
    assert "Omar" not in text
    assert "Omar Khaled" in used.values()


def test_a_zone_the_question_never_named_is_dropped_not_answered():
    """Regression, real model 22 Nov 2026: "is the swimming pool zone
    paused?" came back as zone "Sports hall". Ask must ask which zone, never
    answer about another one."""
    from datetime import date

    from vg.ask.local import tidy
    from vg.ask.parser import Parsed

    q = "is the swimming pool zone paused?"
    wrong = tidy(Parsed(kind="lookup", query="zone_status",
                        params={"zone": "Sports hall"}), date(2026, 11, 22), q)
    # Dropped, and no "which zone?": with none named, every zone is shown
    # (real model, 22 Nov: "فيه حد في المنطقة الممنوعة؟" was asked which zone).
    assert "zone" not in wrong.params and wrong.missing is None
    right = tidy(Parsed(kind="lookup", query="zone_status",
                        params={"zone": "Swimming pool"}), date(2026, 11, 22), q)
    assert right.params["zone"] == "Swimming pool"


class TestTheAnswerCannotBeFlipped:
    """Real model, 22 Nov 2026: "مفيش حد في المنطقة الممنوعة" with one person
    inside the Chemistry lab, and "المحطات كلها حالياً في حالة التشغيل" with
    Lab bench 2 empty. No number in either, so the number check let them
    through."""

    def _ask(self, store, query, reply, question="فيه حد؟"):
        from vg.api import schemas as S
        from vg.ask.parser import Parsed

        class Model:
            leaves_site = False
            last_tokens = 1

            def parse(self, masked, history=None):
                return Parsed(kind="lookup", query=query)

            def write(self, _t):
                self.sent = _t
                return reply

        model = Model()
        answer = store.ask(question, "admin", parser=model)
        assert answer.outcome is S.AskOutcome.ANSWERED
        return answer, model.sent

    def test_nobody_in_the_zone_when_someone_is_inside_is_dropped(self, store):
        answer, sent = self._ask(store, "zone_status",
                                 "يا أهلاً، مفيش حد في المنطقة الممنوعة حالياً. تحب تشوف المختبر؟")
        assert answer.reply is None
        assert "THE ANSWER: Right now 1 inside Chemistry lab" in sent
        assert "there is something" in store.audit(1)[0].detail

    def test_all_stations_staffed_when_one_is_empty_is_dropped(self, store):
        answer, _ = self._ask(store, "station_status",
                              "يا هلا، المحطات كلها حالياً في حالة التشغيل. تحب التفاصيل؟")
        assert answer.reply is None

    def test_the_true_answer_goes_through(self, store):
        answer, _ = self._ask(store, "zone_status",
                              "Yes, 1 person is inside the Chemistry lab right now. Want the clip?",
                              question="is anyone in a restricted zone?")
        assert answer.reply and answer.reply.startswith("Yes, 1 person")


def test_attention_lists_only_what_is_not_acknowledged(store):
    items = store.attention()
    done = items[0].model_copy(update={"acknowledged": True})
    store.attention = lambda: [done, *items[1:]]  # type: ignore[method-assign]
    answer = find("attention_now").run(store, {})
    assert len(answer.rows) == len(items) - 1


def test_count_trend_names_the_busiest_time_and_says_it_is_an_upper_bound(store):
    answer = find("count_trend").run(store, {})
    assert any(f.startswith("Busiest:") for f in answer.facts)
    result = store.count("All", "Today by hour")
    if not result.deduplicated:
        assert any("upper bound" in f for f in answer.facts)


def test_the_new_lookups_are_open_to_every_role(store):
    """Stations, zones, attention and counts are read-open paths (rule:
    permissions by path), so IT can ask them too."""
    from vg.ask.parser import Parsed

    class Route:
        leaves_site = False
        last_tokens = 1

        def __init__(self, q):
            self.q = q

        def parse(self, masked, history=None):
            return Parsed(kind="lookup", query=self.q)

    for q in ("station_status", "zone_status", "attention_now"):
        answer = store.ask("x", "it", parser=Route(q), role="it")
        assert answer.outcome is S.AskOutcome.ANSWERED, q

    # Spec 038 D2: /count joined the manager-only paths, so a Teacher's Ask
    # refuses it as the page does.
    answer = store.ask("x", "it", parser=Route("count_trend"), role="it")
    assert answer.outcome is not S.AskOutcome.ANSWERED
