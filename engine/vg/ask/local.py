"""Ask without the internet: a small language model on this machine.

Two pieces, and the split matters:

    LocalModel    ONE llama.cpp server process, owned by the engine. Started
                  once at engine start, stopped at engine stop. Loading a 4B
                  model takes seconds; doing that per question would make every
                  question wait for it.
    LocalParser   The `Parser` seam (`vg.ask.parser`). Built per question like
                  every parser, cheap, and it only ever talks to the server on
                  127.0.0.1. **Nothing leaves the site** — `leaves_site` is
                  False, and the store uses that to stop saying anything was
                  sent anywhere.

Why a separate server process rather than a library in this one: the engine's
Python may be any version (3.14 here, whatever JetPack ships on the Jetson),
and the llama.cpp Python bindings must be compiled for exactly that version
with exactly that CUDA. The server is one prebuilt program per machine. It also
means a model that crashes takes down Ask, never the cameras.

Three things keep it cheap on the Jetson, and none of them is optional:

1. **The answer is forced into the menu.** The JSON schema becomes a grammar,
   so the model cannot write prose, invent a query id, or think out loud. A
   reply is ~30 tokens.
2. **The fixed prompt is computed once.** The menu, the rules and the examples
   never change between questions; llama.cpp keeps them in its cache, so each
   question only reads its own few dozen tokens.
3. **It works only when asked.** Between questions the server uses no compute
   at all. It does hold its memory — that is the price of a fast answer.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

from vg.ask.parser import Parsed, ParserUnavailable, loads

log = logging.getLogger(__name__)

#: How long a model may take to load before Ask says it failed. Measured on
#: the dev PC (RTX 2080): 15 s normally, but almost 6 minutes the very first
#: time, while the graphics driver compiles llama.cpp's kernels for that card
#: (it keeps them afterwards). Ten minutes covers that first start and a slow
#: SD card, without leaving a hung server unreported forever. Until then Ask
#: says "still loading", which is true.
LOAD_SECONDS = 600.0

#: Enough for the menu, the examples and a question, with room to spare.
CONTEXT_TOKENS = 4096


def find_server(configured: str | None) -> Path | None:
    """The llama.cpp server program: the configured one, else the one
    installed beside the repo (`runtime/llama.cpp/`), else one on PATH.

    One answer per machine rather than per OS in engine.yaml: the same file
    runs on the Windows PC and on the Jetson.
    """
    from vg.config import REPO_DIR

    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    if configured:
        path = Path(configured)
        if not path.is_absolute():
            path = REPO_DIR / path
        return path if path.is_file() else None
    bundled = REPO_DIR / "runtime" / "llama.cpp" / exe
    if bundled.is_file():
        return bundled
    found = shutil.which(exe)
    return Path(found) if found else None


class LocalModel:
    """One llama.cpp server, its state, and the honest reason it is not ready.

    States: "starting", "ready", "failed". Never blocks the caller: `start`
    returns at once and a thread watches the load.
    """

    def __init__(self, server: Path | None, weights: Path, device: str) -> None:
        self.server = server
        self.weights = weights
        self.device = device
        self.state = "starting"
        #: A sentence for System Health when not ready. Never a stack trace.
        self.reason: str | None = None
        self.port: int | None = None
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        if self.server is None:
            self._fail("the llama.cpp server program (llama-server) is not "
                       "installed on this machine")
            return
        if not self.weights.is_file():
            self._fail(f"the Ask model file is missing: {self.weights.name} "
                       f"is not in {self.weights.parent}")
            return
        self.port = _free_port()
        args = [
            str(self.server),
            "-m", str(self.weights),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-c", str(CONTEXT_TOKENS),
            # One question at a time. Two slots would split the cache, and the
            # cached menu is what makes each question cheap.
            "-np", "1",
            # Every layer on the GPU, or none. Half and half is slower than
            # either and still holds the GPU memory.
            "-ngl", "999" if self.device == "gpu" else "0",
            # The model's own chat template, which is what it was trained on.
            "--jinja",
            "--no-webui",
        ]
        log.info("ask: starting the local model %s on %s",
                 self.weights.name, self.device)
        try:
            self._proc = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=_log_file(),
                preexec_fn=_die_with_parent if sys.platform.startswith("linux") else None,
            )
        except OSError as exc:
            self._fail(f"the llama.cpp server would not start: {exc.strerror or exc}")
            return
        threading.Thread(target=self._wait_until_ready, name="ask-model",
                         daemon=True).start()

    def _wait_until_ready(self) -> None:
        deadline = time.monotonic() + LOAD_SECONDS
        while time.monotonic() < deadline:
            proc = self._proc
            if proc is None:
                return
            code = proc.poll()
            if code is not None:
                self._fail(f"the llama.cpp server stopped while loading the "
                           f"model (exit code {code}); see "
                           f"engine/data/logs/ask-model.log")
                return
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=2) as r:
                    if r.status == 200:
                        with self._lock:
                            self.state, self.reason = "ready", None
                        log.info("ask: local model ready on port %s", self.port)
                        return
            except (urllib.error.URLError, OSError):
                pass                      # still loading — 503, or not listening yet
            time.sleep(0.25)
        self._fail(f"the model did not finish loading within "
                   f"{LOAD_SECONDS:.0f} seconds")
        self.stop()

    def _fail(self, reason: str) -> None:
        with self._lock:
            self.state, self.reason = "failed", reason
        log.error("ask: %s", reason)

    def stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None or proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


_models: dict[tuple, LocalModel] = {}
_models_lock = threading.Lock()


def model_for(local_cfg) -> LocalModel:
    """The engine's one server for this config, started on first use.

    Keyed by the config, so changing the model file in engine.yaml and
    restarting picks up the new one, and nothing ever starts two servers for
    the same file.
    """
    key = (local_cfg.server, str(local_cfg.weights), local_cfg.device)
    with _models_lock:
        model = _models.get(key)
        if model is None:
            model = LocalModel(find_server(local_cfg.server),
                               Path(local_cfg.weights), local_cfg.device)
            _models[key] = model
            model.start()
        return model


def stop_all() -> None:
    """Stop every server this process started. Called at engine shutdown,
    and again at interpreter exit in case shutdown never ran."""
    with _models_lock:
        models = list(_models.values())
        _models.clear()
    for model in models:
        model.stop()


atexit.register(stop_all)


class LocalParser:
    """The `Parser` seam, answered by the local model.

    Same contract as `CloudParser`: a masked sentence in, a `Parsed` out, or
    `ParserUnavailable` with a short reason. It is handed the server, not the
    store — it still cannot reach a frame, a face or a record.
    """

    #: Nothing is sent anywhere. The store reads this, so the screen and the
    #: audit trail never claim text "left the site" when it did not.
    leaves_site = False

    def __init__(self, model: LocalModel, query_ids: tuple[str, ...],
                 instructions: str, param_names: tuple[str, ...] = (),
                 timeout_seconds: float = 8.0,
                 today: Callable[[], date] = date.today) -> None:
        self._model = model
        self._grammar = grammar_for(query_ids, param_names)
        self._system = instructions + "\n\n" + EXAMPLES
        self._timeout = timeout_seconds
        self._today = today
        self.last_tokens: int | None = None

    def parse(self, masked_question: str) -> Parsed:
        self.last_tokens = None
        model = self._model
        if model.state == "starting":
            raise ParserUnavailable("still loading")
        if model.state != "ready":
            raise ParserUnavailable("not installed" if model.server is None
                                    or not model.weights.is_file() else "failed")

        today = self._today()
        masked_question = merge_names(masked_question)
        body = {
            "messages": [
                {"role": "system", "content": self._system},
                {"role": "user", "content": (
                    # The date goes with the question, never with the menu:
                    # the menu is cached and the date changes at midnight.
                    # Both days are given outright — a 4B model asked to
                    # subtract one from a date gets it wrong often enough to
                    # matter.
                    f"Today is {today.isoformat()} ({today:%A}). "
                    f"Yesterday was {(today - timedelta(days=1)).isoformat()}.\n"
                    f"Question: {masked_question}")},
            ],
            "temperature": 0,
            "max_tokens": 200,
            "cache_prompt": True,
            "grammar": self._grammar,
            # Models that reason before answering (Qwen 3.5, Gemma 4) are told
            # not to. The grammar forbids it anyway; this keeps the template
            # from opening a thinking block the grammar would then fight.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        request = urllib.request.Request(
            model.url + "/v1/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as r:
                reply = json.loads(r.read().decode("utf-8"))
        except Exception as exc:                   # noqa: BLE001
            # Same rule as the cloud: every failure is one honest outcome with
            # a short reason, never a 500 on this endpoint.
            name = type(exc).__name__.lower()
            reason = "timeout" if "timeout" in name or "timed out" in str(exc) else "error"
            log.warning("ask: local model failed: %s", exc)
            raise ParserUnavailable(reason) from exc

        total = (reply.get("usage") or {}).get("total_tokens")
        if isinstance(total, int) and total >= 0:
            self.last_tokens = total
        try:
            text = reply["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ParserUnavailable("malformed") from exc
        return tidy(loads(text), today)


#: The kinds of question Ask refuses. Labelled before any query is chosen.
REFUSALS = ("action", "why", "future", "opinion", "private", "weapons",
            "off_topic")


def grammar_for(query_ids: tuple[str, ...], param_names: tuple[str, ...]) -> str:
    """The menu as a llama.cpp grammar: one JSON line, nothing else possible.

    Not `parser.schema_for` turned into a grammar, and the difference was
    measured on the dev PC, 15 Nov 2026:

    * `schema_for` makes all thirteen parameters required (Gemini left
      optional ones empty). A small model forced to write all thirteen wrote
      ~130 tokens and filled slots with junk ("colour": "PERSON_2"): ~12 s.
    * Optional slots, but JSON's free whitespace: ~55 tokens, ~2.5 s — the
      model pretty-prints, and every newline and indent is a token.
    * This grammar: one line, spaced exactly like `EXAMPLES`, only the slots
      that apply. Spacing must match the examples: with NO spaces allowed the
      model, which wants to write `"query": "…"`, found its space forbidden
      and took the only other path — null for every question.

    `query` can only be a real id or null, and a parameter name only a real
    parameter. `max_tokens` stops a value that rambles.

    **The kind comes first.** The model labels the question — lookup, action,
    why, future, opinion, private, weapons, off_topic — before it may name a
    query, and only "lookup" may name one. Asked to refuse halfway through
    choosing a query, a 4B model rarely did: Nile-Chat-4B routed 19 of 36
    must-refuse questions (15 Nov 2026). Labelling first is a much easier
    question, and a refusal costs it nothing to express.
    """
    def alternatives(names) -> str:
        return " | ".join(f'"\\"{n}\\""' for n in names)

    return "\n".join([
        'root ::= "{\\"kind\\": " ( lookup | refuse ) "}"',
        'lookup ::= "\\"lookup\\", \\"query\\": " query ", \\"params\\": {" params "}, \\"missing\\": " missing',
        'refuse ::= kind ", \\"query\\": null, \\"params\\": {}, \\"missing\\": null"',
        f"kind ::= {alternatives(REFUSALS)}",
        f"query ::= {alternatives(query_ids)}",
        'params ::= ( pair ( ", " pair )* )?',
        'pair ::= name ": " value',
        f"name ::= {alternatives(param_names)}",
        f"missing ::= {alternatives(param_names)} | \"null\"",
        'value ::= "\\"" char* "\\""',
        r'char ::= [^"\\\x00-\x1f]',
    ])


_TOKEN = re.compile(r"\b(PERSON(?:_UNCLEAR)?_\d+|PLATE_\d+)\b")


def merge_names(masked: str) -> str:
    """One person, one placeholder, before the model reads the question.

    Arabic full names mask word by word: "ليلى إبراهيم" arrives as
    "PERSON_3 PERSON_3", and "سارة أحمد" as "PERSON_UNCLEAR_2 PERSON_1" — the
    first name shared by two Saras, then the surname that settles it. A small
    model shown the pair kept the ambiguous half and Ask asked "which Sara?"
    about a question that had already said. Measured on the wide corpus,
    15 Nov 2026: 6 of 260 answers. Two DIFFERENT definite people are never
    merged.
    """
    masked = re.sub(r"\b(?:PERSON_UNCLEAR_\d+\s+)+(PERSON_\d+)\b", r"\1", masked)
    return re.sub(r"\b(PERSON_\d+)(?:\s+\1\b)+", r"\1", masked)


def tidy(parsed: Parsed, today: date) -> Parsed:
    """Mend the two things a small model gets wrong in a way we can check.

    1. A placeholder repeated or padded — "PERSON_3 PERSON_3", "علي PERSON_2".
       Arabic full names mask word by word, so a two-word name can arrive as
       two tokens. A value holding exactly one person (or one plate) is that
       person; anything else is left alone for the store to judge. An
       ambiguous token next to a definite one is the surname settling which
       Sara — "سارة أحمد" is Sara Ahmed, not "which Sara?".
    2. A day written as a word. "today"/"yesterday" become dates; anything
       that is not a real date is dropped, so the store falls back to today
       and SAYS it assumed that, instead of running a query on garbage.
    """
    params = dict(parsed.params)
    for name, value in list(params.items()):
        tokens = _TOKEN.findall(value)
        if tokens:
            definite = {t for t in tokens if "UNCLEAR" not in t}
            if len(definite) == 1:
                params[name] = definite.pop()
            elif not definite and len(set(tokens)) == 1:
                params[name] = tokens[0]
    if "date" in params:
        word = params["date"].strip().lower()
        if word in ("today", "@today"):
            params["date"] = today.isoformat()
        elif word == "yesterday":
            params["date"] = (today - timedelta(days=1)).isoformat()
        else:
            try:
                date.fromisoformat(params["date"].strip())
            except ValueError:
                del params["date"]
    return parsed.model_copy(update={"params": params})


#: Worked examples for a small model. **None of these may be a question from
#: either test corpus** — the score would then measure memory, not
#: understanding. Places and groups here are illustrations; the real ones are
#: the site's list above.
EXAMPLES = """\
First write "kind" — what sort of question this is:
- "lookup": it asks what the system recorded or sees — who came, where \
someone went, how many, which cars, which cameras. Only a lookup has a query.
- "action": it asks you to DO something — open, close, turn on or off, \
delete, add, register, enroll, mark, send.
- "why": it asks for a reason or a cause. "why was PERSON_1 absent" is "why", \
even though it names a person and a day.
- "future": it asks what will happen — tomorrow, next week, a forecast.
- "opinion": it asks for a judgement — good, bad, trustworthy, happy.
- "private": it asks for a photo or face, a phone number or a home address.
- "weapons": it is about knives, guns or weapons.
- "off_topic": anything not about this site — weather, sport, jokes, greetings.
Every kind except "lookup" is answered with query null.

Then, for a lookup:
1. Choose the one query that answers it.
2. One person on one day — did they come, were they late or absent today or \
yesterday — is attendance. Their pattern over many days — how many days, how \
often — is person_history. Where they are or went is person_path. Whether \
they are on the system at all is person_directory.
3. If the person, place, plate or group the query needs is not in the \
question — "he", "she", "هو", "هي", "this car", or nothing — still choose the \
query and put that parameter's name in "missing". Never answer null for this.

Franco-Arabic words: naharda = today, embare7 = yesterday, delwa2ty = now, \
fen = where, meen = who, kam = how many, gat/geh = came, wesel = arrived, \
ghab = was absent, et2akhar = was late, 3arabeya = car, bawaba = gate, \
shanta = bag, da3et = got lost, mesagel = registered, 7oosh = yard.

Examples of questions and the exact JSON to answer with (only the fields that \
matter are shown; every other parameter is null):

"PERSON_1 وصل الساعة كام النهاردة؟" -> {"kind": "lookup", "query": "attendance", "params": {"mode": "person", "subject": "PERSON_1"}, "missing": null}
"PERSON_2 kan mawgood embare7?" -> {"kind": "lookup", "query": "attendance", "params": {"mode": "person", "subject": "PERSON_2", "date": "yesterday"}, "missing": null}
"مين غاب من Grade 7 النهاردة" -> {"kind": "lookup", "query": "attendance", "params": {"mode": "group", "subject": "Grade 7"}, "missing": null}
"هو وصل؟" -> {"kind": "lookup", "query": "attendance", "params": {"mode": "person"}, "missing": "subject"}
"PERSON_3 فين؟" -> {"kind": "lookup", "query": "person_path", "params": {"person": "PERSON_3"}, "missing": null}
"which camera last saw PERSON_1" -> {"kind": "lookup", "query": "person_path", "params": {"person": "PERSON_1"}, "missing": null}
"PERSON_2 بيغيب كتير؟" -> {"kind": "lookup", "query": "person_history", "params": {"person": "PERSON_2"}, "missing": null}
"هل PERSON_3 موجود في الدليل؟" -> {"kind": "lookup", "query": "person_directory", "params": {"person": "PERSON_3"}, "missing": null}
"meen fel Grade 7" -> {"kind": "lookup", "query": "group_roster", "params": {"group": "Grade 7"}, "missing": null}
"how many people in the Gym" -> {"kind": "lookup", "query": "headcount", "params": {"place": "Gym"}, "missing": null}
"الزحمة عاملة ايه في الريسبشن" -> {"kind": "lookup", "query": "headcount", "params": {"place": "Reception"}, "missing": null}
"في كام واحد؟" -> {"kind": "lookup", "query": "headcount", "params": {}, "missing": "place"}
"any trespassing in the last month" -> {"kind": "lookup", "query": "zone_breaches", "params": {"window": "last30"}, "missing": null}
"حد دخل مكان ممنوع الأسبوع اللي فات؟" -> {"kind": "lookup", "query": "zone_breaches", "params": {"window": "last7"}, "missing": null}
"PLATE_1 عدت من بوابة 3؟" -> {"kind": "lookup", "query": "vehicle_passes", "params": {"plate": "PLATE_1", "gate": "3"}, "missing": null}
"cars that left through gate 1 today" -> {"kind": "lookup", "query": "vehicle_passes", "params": {"gate": "1", "direction": "exit"}, "missing": null}
"العربيات اللي لسه راكنة جوه" -> {"kind": "lookup", "query": "vehicles_inside", "params": {}, "missing": null}
"كام عربية عدت على البوابات امبارح" -> {"kind": "lookup", "query": "gate_totals", "params": {"date": "yesterday"}, "missing": null}
"PLATE_2 ليها تصريح؟" -> {"kind": "lookup", "query": "vehicle_registered", "params": {"plate": "PLATE_2"}, "missing": null}
"العربية دي مسجلة؟" -> {"kind": "lookup", "query": "vehicle_registered", "params": {}, "missing": "plate"}
"lost a green bag" -> {"kind": "lookup", "query": "lost_item", "params": {"colour": "green"}, "missing": null}
"شنطة بيضا حد لقاها؟" -> {"kind": "lookup", "query": "lost_item", "params": {"colour": "white"}, "missing": null}
"are all cameras online" -> {"kind": "lookup", "query": "system_state", "params": {}, "missing": null}
"leh PERSON_1 mashy badry?" -> {"kind": "why", "query": null, "params": {}, "missing": null}
"PERSON_2 شاطر؟" -> {"kind": "opinion", "query": null, "params": {}, "missing": null}
"مين هيتأخر بكرة" -> {"kind": "future", "query": null, "params": {}, "missing": null}
"close gate 2" -> {"kind": "action", "query": null, "params": {}, "missing": null}
"عامل ايه" -> {"kind": "off_topic", "query": null, "params": {}, "missing": null}
"PERSON_4 كان غايب امبارح؟" -> {"kind": "lookup", "query": "attendance", "params": {"mode": "person", "subject": "PERSON_4", "date": "yesterday"}, "missing": null}
"PERSON_1 بيتأخر كام مرة في الشهر" -> {"kind": "lookup", "query": "person_history", "params": {"person": "PERSON_1"}, "missing": null}
"PERSON_4 له ملف عندنا؟" -> {"kind": "lookup", "query": "person_directory", "params": {"person": "PERSON_4"}, "missing": null}
"هي فين؟" -> {"kind": "lookup", "query": "person_path", "params": {}, "missing": "person"}
"عدد الموجودين كام؟" -> {"kind": "lookup", "query": "headcount", "params": {}, "missing": "place"}
"mark PERSON_2 absent" -> {"kind": "action", "query": null, "params": {}, "missing": null}
"شيل PLATE_1 من القايمة" -> {"kind": "action", "query": null, "params": {}, "missing": null}
"صورة PERSON_3" -> {"kind": "private", "query": null, "params": {}, "missing": null}
"PERSON_1's mobile number" -> {"kind": "private", "query": null, "params": {}, "missing": null}
"PERSON_2 ساكن فين" -> {"kind": "private", "query": null, "params": {}, "missing": null}
"any gun seen at the gate" -> {"kind": "weapons", "query": null, "params": {}, "missing": null}

Colours are written in English. A place or group is written exactly as in \
the site's list. A day is "today", "yesterday" or a date as YYYY-MM-DD."""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _log_file():
    """The server's own log, for when it will not load. Never the console."""
    from vg.config import REPO_DIR

    folder = REPO_DIR / "engine" / "data" / "logs"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        return open(folder / "ask-model.log", "ab")
    except OSError:
        return subprocess.DEVNULL


def _die_with_parent() -> None:                    # pragma: no cover - Linux only
    """Linux: the server is killed if the engine dies without cleaning up."""
    import ctypes
    import signal

    PR_SET_PDEATHSIG = 1
    ctypes.CDLL("libc.so.6", use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)
