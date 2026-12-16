"""Ask on a model on this machine (`vg/ask/local.py`).

None of these needs a model, a GPU or the llama.cpp program: the server is
replaced by a tiny HTTP stand-in that answers like llama.cpp does. What a REAL
model gets right is measured by `engine/tools/ask_corpus.py --provider local`,
not here.
"""

from __future__ import annotations

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from vg import config as vgconfig
from fixture_store import MockStore
from vg.ask import local as local_module
from vg.ask.local import LocalModel, LocalParser, merge_names, tidy
# Captured at import, before conftest's autouse guard replaces it per test.
from vg.ask.local import model_for as real_model_for
from vg.ask.menu import PARAM_NAMES, QUERY_IDS
from vg.ask.parser import Parsed, ParserUnavailable

TODAY = date(2026, 11, 15)


# ---------------------------------------------------------------------------
# tidy: the two mistakes a small model makes that we can check
# ---------------------------------------------------------------------------

class TestTidy:
    def test_a_name_masked_word_by_word_is_one_person(self):
        # "ليلى إبراهيم" masks to "PERSON_3 PERSON_3".
        got = tidy(Parsed(query="person_path",
                          params={"person": "PERSON_3 PERSON_3"}), TODAY)
        assert got.params["person"] == "PERSON_3"

    def test_a_stray_word_beside_the_placeholder_is_dropped(self):
        # "علي حسن" masks to "علي PERSON_2": the first name is too short to
        # match on its own, the surname does.
        got = tidy(Parsed(query="attendance",
                          params={"subject": "علي PERSON_2"}), TODAY)
        assert got.params["subject"] == "PERSON_2"

    def test_a_surname_settles_which_of_two_saras(self):
        # "سارة أحمد": Sara alone is ambiguous, Ahmed is not.
        got = tidy(Parsed(query="attendance",
                          params={"subject": "PERSON_UNCLEAR_2 PERSON_1"}), TODAY)
        assert got.params["subject"] == "PERSON_1"

    def test_two_different_people_are_left_for_the_store_to_judge(self):
        value = "PERSON_1 PERSON_2"
        got = tidy(Parsed(query="person_path", params={"person": value}), TODAY)
        assert got.params["person"] == value

    def test_an_ambiguous_name_alone_stays_ambiguous(self):
        # Ask must still ask "which Sara?" — never pick one.
        got = tidy(Parsed(query="attendance",
                          params={"subject": "PERSON_UNCLEAR_2"}), TODAY)
        assert got.params["subject"] == "PERSON_UNCLEAR_2"

    def test_a_person_the_question_never_named_is_dropped(self):
        """"where is he" came back as PERSON_1 — a real, enrolled person.
        Ask must ask who is meant, never answer about somebody else."""
        got = tidy(Parsed(query="person_path", params={"person": "PERSON_1"}),
                   TODAY, "where is he")
        assert "person" not in got.params
        assert got.missing == "person"

    def test_an_invented_plate_is_dropped(self):
        got = tidy(Parsed(query="vehicle_registered", params={"plate": "PLATE_1"}),
                   TODAY, "is this car registered")
        assert "plate" not in got.params and got.missing == "plate"

    def test_a_person_the_question_did_name_is_kept(self):
        got = tidy(Parsed(query="person_path", params={"person": "PERSON_2"}),
                   TODAY, "where is PERSON_2")
        assert got.params["person"] == "PERSON_2" and got.missing is None

    @pytest.mark.parametrize("question, params, slot", [
        ("هو جه النهاردة؟", {"mode": "person", "subject": "هو"}, "subject"),
        ("how many people are there", {"place": "Main entrance"}, "place"),
        ("كام واحد موجود؟", {"place": "Main entrance"}, "place"),
        ("show me the class list", {"group": "Grade 8"}, "group"),
        ("مين في الفصل؟", {"group": "Grade 8"}, "group"),
    ])
    def test_a_pronoun_or_an_unnamed_place_is_asked_about(self, question, params, slot):
        got = tidy(Parsed(query="headcount", params=params), TODAY, question)
        assert slot not in got.params and got.missing == slot

    @pytest.mark.parametrize("question, params", [
        ("كام واحد في المكتبة؟", {"place": "Library"}),
        ("kam wa7ed fel 7oosh", {"place": "Yard"}),
        ("how busy is the yard", {"place": "Yard"}),
        ("meen fe grade 9", {"group": "Grade 9"}),
        ("مين غايب من الصف التاسع", {"mode": "group", "subject": "Grade 9"}),
    ])
    def test_a_named_place_or_group_is_kept(self, question, params):
        got = tidy(Parsed(query="headcount", params=params), TODAY, question)
        assert got.params == params and got.missing is None

    def test_day_words_become_dates(self):
        got = tidy(Parsed(query="gate_totals", params={"date": "yesterday"}), TODAY)
        assert got.params["date"] == "2026-11-14"
        got = tidy(Parsed(query="gate_totals", params={"date": "Today"}), TODAY)
        assert got.params["date"] == "2026-11-15"

    def test_a_date_that_is_not_a_date_is_dropped_not_guessed(self):
        # The store then falls back to today and SAYS it assumed that.
        got = tidy(Parsed(query="gate_totals",
                          params={"date": "last Tuesday"}), TODAY)
        assert "date" not in got.params

    def test_a_real_date_is_kept(self):
        got = tidy(Parsed(query="gate_totals", params={"date": "2026-11-02"}), TODAY)
        assert got.params["date"] == "2026-11-02"


@pytest.mark.parametrize("question, language", [
    ("who entered from Gate 1 8:00 - 8:30", "English"),
    ("where is PERSON_2 now", "English"),            # a placeholder is not a word
    ("مين دخل من البوابة ١", "Egyptian Arabic"),
    ("PERSON_2 جه النهاردة؟", "Egyptian Arabic"),
    ("track علي حسن", "Egyptian Arabic"),             # mixed: reads Arabic
    ("ali hassan fen delwa2ty", "Franco"),
    ("kam 3arabeya da5alet", "Franco"),
])
def test_the_closing_question_is_in_the_askers_language(question, language):
    from vg.ask.local import language_of

    assert language_of(question).startswith(language)


class TestMergeNames:
    """Arabic full names mask word by word; the model must see one person."""

    @pytest.mark.parametrize("masked, merged", [
        # "سارة أحمد": the shared first name, then the surname that settles it
        ("PERSON_UNCLEAR_2 PERSON_1 غايبة", "PERSON_1 غايبة"),
        # "ليلى إبراهيم": both words matched the same person
        ("PERSON_3 PERSON_3 جت", "PERSON_3 جت"),
        # two different people stay two people
        ("PERSON_1 PERSON_2", "PERSON_1 PERSON_2"),
        # Sara alone is still "which Sara?" — never a guess
        ("PERSON_UNCLEAR_2 جت", "PERSON_UNCLEAR_2 جت"),
        ("PERSON_12 PERSON_1", "PERSON_12 PERSON_1"),
    ])
    def test_merge(self, masked, merged):
        assert merge_names(masked) == merged


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------

class TestConfig:
    def test_cloud_is_the_default(self):
        cfg = vgconfig.AskConfig.parse({}, "ask")
        assert cfg.provider == "cloud"
        assert cfg.local.device == "gpu"

    def test_local_is_read(self):
        cfg = vgconfig.AskConfig.parse(
            {"provider": "local",
             "local": {"weights": "models/ask/x.gguf", "device": "cpu"}}, "ask")
        assert cfg.provider == "local"
        assert cfg.local.weights == vgconfig.REPO_DIR / "models/ask/x.gguf"
        assert cfg.local.device == "cpu"
        assert cfg.local.server is None

    @pytest.mark.parametrize("raw", [
        {"provider": "both"},
        {"local": {"device": "npu"}},
        {"local": {"model": "x.gguf"}},
    ])
    def test_a_wrong_value_is_refused_at_startup(self, raw):
        with pytest.raises(vgconfig.ConfigError):
            vgconfig.AskConfig.parse(raw, "ask")


# ---------------------------------------------------------------------------
# the server process: honest about why it is not ready
# ---------------------------------------------------------------------------

class TestLocalModel:
    def test_no_program_is_a_reason_not_a_crash(self, tmp_path):
        model = LocalModel(None, tmp_path / "x.gguf", "gpu")
        model.start()
        assert model.state == "failed"
        assert "llama-server" in model.reason

    def test_no_model_file_names_the_file(self, tmp_path):
        model = LocalModel(Path(__file__), tmp_path / "missing.gguf", "gpu")
        model.start()
        assert model.state == "failed"
        assert "missing.gguf" in model.reason

    def test_a_server_that_died_is_started_again(self, monkeypatch, tmp_path):
        """Killed or crashed after it was ready: the next question restarts it
        rather than Ask claiming "ready" over a dead port forever."""
        class Exited:
            def poll(self):
                return 1

        started: list[LocalModel] = []

        def fake_start(self):
            self.state, self._proc = "ready", Exited()
            started.append(self)

        monkeypatch.setattr(LocalModel, "start", fake_start)
        monkeypatch.setattr(local_module, "_models", {})
        cfg = vgconfig.AskLocalConfig(weights=tmp_path / "m.gguf")
        first = real_model_for(cfg)
        assert first.died()
        second = real_model_for(cfg)
        assert second is not first and len(started) == 2

    def test_the_model_waits_for_the_cameras_to_settle(self, monkeypatch, tmp_path):
        """Regression, dev PC 23 Nov 2026: started while the camera pipeline
        was loading its models onto the graphics card, llama.cpp stalled at
        "threadpool init" for 10 minutes and never loaded. Started seconds
        later it loaded in 5 s. The engine now holds it until they settle."""
        import time

        launched: list[list[str]] = []
        monkeypatch.setattr(LocalModel, "_launch", lambda self, args: launched.append(args))
        weights = tmp_path / "m.gguf"
        weights.write_bytes(b"x")
        try:
            local_module.hold_until_cameras_settle(0.3)
            model = LocalModel(Path(__file__), weights, "gpu")
            model.start()
            assert launched == [] and model.state == "starting"
            deadline = time.monotonic() + 3
            while not launched and time.monotonic() < deadline:
                time.sleep(0.05)
            assert len(launched) == 1, "it started once the cameras settled"
        finally:
            local_module.CAMERAS_SETTLED.set()

    def test_the_thread_that_starts_the_server_outlives_it(self, monkeypatch, tmp_path):
        """Regression, first production Jetson 25 Nov 2026: Linux kills a
        child with PDEATHSIG when the THREAD that forked it ends. The server
        was forked from the short-lived settle-wait thread and died with exit
        code -9 the moment that thread returned. The forking thread must stay
        alive for as long as the server runs."""
        import time

        server_exits = threading.Event()
        forked_on: list[threading.Thread] = []

        class FakeProc:
            def poll(self):
                return 0 if server_exits.is_set() else None

            def wait(self, timeout=None):
                server_exits.wait(timeout)
                return 0

        def fake_popen(*args, **kwargs):
            forked_on.append(threading.current_thread())
            return FakeProc()

        monkeypatch.setattr(local_module.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(LocalModel, "_wait_until_ready", lambda self: None)
        model = LocalModel(Path(__file__), tmp_path / "m.gguf", "gpu")

        # Launched from a thread that ends at once, as the settle-wait does.
        caller = threading.Thread(target=model._launch, args=(["x"],))
        caller.start()
        caller.join()
        deadline = time.monotonic() + 3
        while not forked_on and time.monotonic() < deadline:
            time.sleep(0.02)
        try:
            assert forked_on, "the server was started"
            assert forked_on[0] is not caller
            time.sleep(0.1)
            assert forked_on[0].is_alive(), "the forking thread must outlive the call"
        finally:
            server_exits.set()
        forked_on[0].join(2)
        assert not forked_on[0].is_alive(), "and end once the server has exited"

    def test_tools_and_tests_start_the_model_at_once(self, monkeypatch, tmp_path):
        launched: list[list[str]] = []
        monkeypatch.setattr(LocalModel, "_launch", lambda self, args: launched.append(args))
        weights = tmp_path / "m.gguf"
        weights.write_bytes(b"x")
        assert local_module.CAMERAS_SETTLED.is_set()
        LocalModel(Path(__file__), weights, "gpu").start()
        assert len(launched) == 1

    def test_a_model_that_never_loaded_is_not_retried_forever(self, tmp_path):
        model = LocalModel(None, tmp_path / "x.gguf", "gpu")
        model.start()
        assert not model.died()

    def test_a_missing_install_is_never_retried(self, tmp_path):
        """No program or no model file stays that way until somebody fixes
        the install: starting it again every two minutes helps nobody."""
        no_program = LocalModel(None, tmp_path / "x.gguf", "gpu")
        no_program.start()
        no_weights = LocalModel(Path(__file__), tmp_path / "missing.gguf", "gpu")
        no_weights.start()
        later = no_program.failed_at + local_module.RETRY_SECONDS * 10
        assert not no_program.should_retry(later)
        assert not no_weights.should_retry(later)

    def test_a_failed_load_is_tried_again_after_the_pause(self, monkeypatch, tmp_path):
        """17 Nov 2026: the model died while loading (the card was busy) and
        Ask answered "unavailable" to every question until the engine was
        restarted. A load that failed for a passing reason is tried again,
        but not before RETRY_SECONDS."""
        clock = [1000.0]
        monkeypatch.setattr(local_module.time, "monotonic", lambda: clock[0])
        started: list[LocalModel] = []

        def fake_start(self):
            started.append(self)
            self._fail("the Ask model stopped while loading")

        monkeypatch.setattr(LocalModel, "start", fake_start)
        monkeypatch.setattr(local_module, "_models", {})
        cfg = vgconfig.AskLocalConfig(weights=tmp_path / "m.gguf")
        first = real_model_for(cfg)
        assert first.state == "failed" and first.retryable

        clock[0] += local_module.RETRY_SECONDS - 1
        assert real_model_for(cfg) is first and len(started) == 1

        clock[0] += 1
        second = real_model_for(cfg)
        assert second is not first and len(started) == 2


# ---------------------------------------------------------------------------
# the parser, against a stand-in for llama.cpp's server
# ---------------------------------------------------------------------------

class _FakeLlama(BaseHTTPRequestHandler):
    reply: dict = {}
    seen: list[dict] = []

    def do_POST(self):                                      # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append(body)
        data = json.dumps(type(self).reply).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):                           # silence
        pass


@pytest.fixture
def llama():
    server = HTTPServer(("127.0.0.1", 0), _FakeLlama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _FakeLlama.seen = []
    model = LocalModel(Path(__file__), Path(__file__), "gpu")
    model.port = server.server_address[1]
    model.state = "ready"
    yield model
    server.shutdown()
    server.server_close()


def _parser(model) -> LocalParser:
    return LocalParser(model=model, query_ids=QUERY_IDS,
                       param_names=PARAM_NAMES, instructions="THE MENU",
                       timeout_seconds=5, today=lambda: TODAY)


def _answer(content: dict, tokens: int = 1234) -> dict:
    return {"choices": [{"message": {"content": json.dumps(content)}}],
            "usage": {"total_tokens": tokens}}


class TestLocalParser:
    def test_answers_and_counts_its_tokens(self, llama):
        _FakeLlama.reply = _answer({"query": "headcount",
                                    "params": {"place": "Library", "gate": None},
                                    "missing": None})
        parser = _parser(llama)
        got = parser.parse("how many in the Library")
        assert got.query == "headcount"
        assert got.params == {"place": "Library"}
        assert parser.last_tokens == 1234

    def test_the_answer_is_forced_into_the_menu(self, llama):
        _FakeLlama.reply = _answer({"query": None, "params": {}, "missing": None})
        _parser(llama).parse("hello")
        body = _FakeLlama.seen[-1]
        query_rule = next(line for line in body["grammar"].splitlines()
                          if line.startswith("query ::="))
        for query_id in QUERY_IDS:
            assert f'"\\"{query_id}\\""' in query_rule
        # Every parameter optional: a small model forced to fill all of them
        # filled them with junk.
        assert "( pair" in body["grammar"]
        assert body["temperature"] == 0
        # The menu is cached; only the question is new each time.
        assert body["cache_prompt"] is True
        assert body["messages"][0]["content"].startswith("THE MENU")

    def test_the_question_carries_today_and_yesterday(self, llama):
        _FakeLlama.reply = _answer({"query": None, "params": {}, "missing": None})
        _parser(llama).parse("who came yesterday")
        user = _FakeLlama.seen[-1]["messages"][1]["content"]
        assert "2026-11-15" in user and "2026-11-14" in user
        assert user.endswith("Question: who came yesterday")

    def test_prose_instead_of_json_is_malformed_not_a_crash(self, llama):
        _FakeLlama.reply = {"choices": [{"message": {"content": "Sure! Ali came."}}]}
        with pytest.raises(ParserUnavailable) as err:
            _parser(llama).parse("did Ali come")
        assert err.value.reason == "malformed"

    def test_still_loading_says_so(self, llama):
        llama.state = "starting"
        with pytest.raises(ParserUnavailable) as err:
            _parser(llama).parse("anything")
        assert err.value.reason == "still loading"

    def test_a_server_that_is_not_there_is_an_error_payload(self, llama):
        llama.port = 9                                   # nothing listens here
        with pytest.raises(ParserUnavailable):
            _parser(llama).parse("anything")


# ---------------------------------------------------------------------------
# the store: nothing left, so nothing may say it did
# ---------------------------------------------------------------------------

class _OnSite:
    leaves_site = False
    last_tokens = 0

    def parse(self, masked_question: str) -> Parsed:
        return Parsed(query="group_roster", params={"group": "Grade 8"})


def test_a_local_answer_never_says_text_left_the_site():
    store = MockStore()
    answer = store.ask("who is in Grade 8 Zeinab", "guard", parser=_OnSite())
    assert answer.sent_off_site == ""
    # No "these words were sent as typed" note either: they were not sent.
    assert answer.note is None or "sent" not in answer.note.key
    detail = store.audit(1)[0].detail
    assert "sent:" not in detail
    assert detail.startswith("answered on site:")
