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
import random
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

from vg.ask.parser import (HISTORY_RULE, Parsed, ParserUnavailable, Turn,
                            history_block, loads)

log = logging.getLogger(__name__)

#: How long a model may take to load before Ask says it failed. Measured on
#: the dev PC (RTX 2080): 15 s normally, but almost 6 minutes the very first
#: time, while the graphics driver compiles llama.cpp's kernels for that card
#: (it keeps them afterwards). Ten minutes covers that first start and a slow
#: SD card, without leaving a hung server unreported forever. Until then Ask
#: says "still loading", which is true.
LOAD_SECONDS = 600.0

#: The prompt (~3,800 tokens with the examples), a long question and the
#: answer, with room to spare. 4,096 overflowed once the closing question and
#: its examples were added (16 Nov 2026); the extra cache on Gemma 4 E2B is
#: small next to the model itself.
CONTEXT_TOKENS = 6144

#: llama-server slots: 0 = choose the lookup, 1 = write the reply (spec 031).
SLOTS = 2
ROUTE_SLOT, WRITE_SLOT = 0, 1

#: The writer (spec 031). Warm, so the same question is worded differently
#: each time; ~60 tokens is a normal reply, the cap only stops rambling.
WRITE_TEMPERATURE = 0.8
#: Room for the SHOW/CHOICES/NEXT lines after the reply too (spec 031 part 2).
WRITE_TOKENS = 300

#: How long a model that failed to load waits before the next question or
#: health check tries it again. A load can fail for a passing reason - the
#: graphics card full while something else held it (17 Nov 2026: a test run
#: started beside the engine, and Ask then said "unavailable" to every
#: question, "hello" included, until somebody restarted the engine). A site
#: runs for months; Ask must come back on its own. Two minutes keeps a model
#: that cannot load from being started over and over.
RETRY_SECONDS = 120.0

#: Set once the engine's camera pipeline has had time to load its models onto
#: the graphics card; the Ask model waits for it before starting (23 Nov 2026:
#: started at the same moment, llama.cpp stalled for 10 minutes and never
#: loaded; started seconds later it loaded in 5 s). Set by default, so tools
#: and tests start at once; the engine clears it at startup (`app.py`).
CAMERAS_SETTLED = threading.Event()
CAMERAS_SETTLED.set()

#: How long the engine waits after starting the cameras, and the most the
#: Ask model ever waits for that signal.
SETTLE_SECONDS = 30.0
SETTLE_MAX_SECONDS = 120.0


def hold_until_cameras_settle(seconds: float = SETTLE_SECONDS) -> None:
    """The engine's call at startup: the Ask model waits `seconds`."""
    CAMERAS_SETTLED.clear()
    timer = threading.Timer(seconds, CAMERAS_SETTLED.set)
    timer.daemon = True
    timer.start()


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
        #: When the load failed (monotonic), and whether trying again can help:
        #: a missing program or model file stays missing until somebody fixes
        #: the install, so those are never retried.
        self.failed_at: float | None = None
        self.retryable = True
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        if self.server is None:
            self.retryable = False
            self._fail("the llama.cpp server program (llama-server) is not "
                       "installed on this machine")
            return
        if not self.weights.is_file():
            self.retryable = False
            self._fail(f"the Ask model file is missing: {self.weights.name} "
                       f"is not in {self.weights.parent}")
            return
        self.port = _free_port()
        args = [
            str(self.server),
            "-m", str(self.weights),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            # Two slots, each with the full context (spec 031): slot 0 chooses
            # the lookup and keeps the long menu cached; slot 1 writes the
            # reply and keeps the writer's rules cached. With one slot each
            # call would push the other's prompt out of the cache and every
            # question would re-read the menu. The cost is the second slot's
            # cache - small next to the model.
            "-c", str(CONTEXT_TOKENS * SLOTS),
            "-np", str(SLOTS),
            # Every layer on the GPU, or none. Half and half is slower than
            # either and still holds the GPU memory.
            "-ngl", "999" if self.device == "gpu" else "0",
            # The model's own chat template, which is what it was trained on.
            "--jinja",
            "--no-webui",
        ]
        if not CAMERAS_SETTLED.is_set():
            # Not while the camera pipeline is putting its own models on the
            # graphics card: started at that same moment, llama.cpp stalled at
            # "threadpool init" and never loaded (dev PC, 23 Nov 2026), and a
            # stuck server then stalls every later one. Still "starting"
            # meanwhile, so a question gets the honest "still loading".
            def later() -> None:
                CAMERAS_SETTLED.wait(SETTLE_MAX_SECONDS)
                self._launch(args)
            threading.Thread(target=later, name="ask-model-wait", daemon=True).start()
            return
        self._launch(args)

    def _launch(self, args: list[str]) -> None:
        log.info("ask: starting the local model %s on %s",
                 self.weights.name, self.device)
        # The server is started from a thread of its own that lives exactly as
        # long as the server does. On Linux `_die_with_parent` kills the child
        # when the THREAD that forked it ends, not the process: started from
        # the short-lived `ask-model-wait` thread, the server was SIGKILLed the
        # instant that thread returned - "stopped while loading the model
        # (exit code -9)" with an empty log, on the first production Jetson.
        threading.Thread(target=self._own, args=(args,), name="ask-model",
                         daemon=True).start()

    def _own(self, args: list[str]) -> None:
        """Start the server, wait for it to load, then hold this thread until
        it exits - so the forking thread outlives the child (see `_launch`)."""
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
        proc = self._proc
        self._wait_until_ready()
        if proc is not None:
            proc.wait()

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

    def died(self) -> bool:
        """True when a server that WAS ready has since exited — crashed, or
        killed by somebody. Never true for a model that failed to load: that
        one stays failed with its reason rather than being retried forever."""
        proc = self._proc
        return self.state == "ready" and (proc is None or proc.poll() is not None)

    def should_retry(self, now: float | None = None) -> bool:
        """True for a load that failed for a reason that may pass, once
        `RETRY_SECONDS` have gone by. Never for a missing install."""
        if self.state != "failed" or not self.retryable or self.failed_at is None:
            return False
        return (time.monotonic() if now is None else now) - self.failed_at >= RETRY_SECONDS

    def _fail(self, reason: str) -> None:
        with self._lock:
            self.state, self.reason = "failed", reason
            self.failed_at = time.monotonic()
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
        if model is not None and model.died():
            # A site runs for months. A server that crashed comes back on the
            # next question or health check, which then says "still loading"
            # for the seconds that takes — instead of "ready" over a dead port.
            log.warning("ask: the local model server stopped; starting it again")
            model = None
        elif model is not None and model.should_retry():
            # A load that failed may have failed for a passing reason (the
            # card was full). Try once more, at most every RETRY_SECONDS.
            log.warning("ask: the local model failed to load (%s); trying again",
                        model.reason)
            model.stop()
            model = None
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

    def user_text(self, masked_question: str, today: date,
                  history: list[Turn] | None = None) -> str:
        """What follows the cached menu: the date, the question, and, when
        there is a conversation, the conversation. With no history this is
        the text this parser always sent, byte for byte."""
        block = history_block([(merge_names(a), s and merge_names(s))
                               for a, s in history or []])
        # A short reply ("yes", "و امبارح؟") has no language of its own: it
        # answers in the language the conversation is in.
        language_text = masked_question
        if block and len(masked_question.split()) <= 3:
            language_text = f"{history[-1][0]} {masked_question}"
        return (
            # The date goes with the question, never with the menu:
            # the menu is cached and the date changes at midnight.
            # Both days are given outright - a 4B model asked to
            # subtract one from a date gets it wrong often enough to
            # matter.
            f"Today is {today.isoformat()} ({today:%A}). "
            f"Yesterday was {(today - timedelta(days=1)).isoformat()}. "
            # Told, not left to the model: asked in English, it
            # answered "say" in Egyptian Arabic (16 Nov 2026).
            f'Write "say" in {language_of(language_text)}.\n'
            + (f"{HISTORY_RULE}\n{block}" if block else "")
            + f"Question: {masked_question}")

    def _ready(self) -> LocalModel:
        model = self._model
        if model.state == "starting":
            raise ParserUnavailable("still loading")
        if model.state != "ready":
            raise ParserUnavailable("not installed" if model.server is None
                                    or not model.weights.is_file() else "failed")
        return model

    def _complete(self, body: dict) -> tuple[str, int | None]:
        """One chat completion. Every failure is `ParserUnavailable` with a
        short reason, never a 500 on the Ask endpoint."""
        model = self._ready()
        request = urllib.request.Request(
            model.url + "/v1/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as r:
                reply = json.loads(r.read().decode("utf-8"))
        except Exception as exc:                   # noqa: BLE001
            name = type(exc).__name__.lower()
            reason = "timeout" if "timeout" in name or "timed out" in str(exc) else "error"
            log.warning("ask: local model failed: %s", exc)
            raise ParserUnavailable(reason) from exc
        total = (reply.get("usage") or {}).get("total_tokens")
        tokens = total if isinstance(total, int) and total >= 0 else None
        try:
            return reply["choices"][0]["message"]["content"], tokens
        except (KeyError, IndexError, TypeError) as exc:
            raise ParserUnavailable("malformed") from exc

    def write(self, user_text: str) -> str:
        """Ask's reply in the model's own words (spec 031).

        `user_text` is built by the store: language, conversation, masked
        question and masked facts. Free text, no grammar, and warm enough
        that the same question is worded differently each time - the facts
        are held by `vg.ask.truth`, not by the temperature.
        """
        from vg.ask.writer import WRITER_RULES

        text, tokens = self._complete({
            "messages": [
                {"role": "system", "content": WRITER_RULES},
                {"role": "user", "content": user_text},
            ],
            "temperature": WRITE_TEMPERATURE,
            "top_p": 0.95,
            # Within one reply: the model once said its offer four times in a
            # row (22 Nov 2026). Across replies, `writer._prune` cuts repeats.
            "repeat_penalty": 1.15,
            "repeat_last_n": 128,
            "seed": random.randrange(1 << 30),
            "max_tokens": WRITE_TOKENS,
            "cache_prompt": True,
            "id_slot": WRITE_SLOT,
            "chat_template_kwargs": {"enable_thinking": False},
        })
        if tokens:
            self.last_tokens = (self.last_tokens or 0) + tokens
        return text

    def parse(self, masked_question: str,
              history: list[Turn] | None = None) -> Parsed:
        self.last_tokens = None
        self._ready()
        today = self._today()
        masked_question = merge_names(masked_question)
        text, self.last_tokens = self._complete({
            "messages": [
                {"role": "system", "content": self._system},
                {"role": "user",
                 "content": self.user_text(masked_question, today, history)},
            ],
            "temperature": 0,
            # The route is ~30 tokens; the closing question up to ~60 more.
            "max_tokens": 260,
            "cache_prompt": True,
            "id_slot": ROUTE_SLOT,
            "grammar": self._grammar,
            # Models that reason before answering (Qwen 3.5, Gemma 4) are told
            # not to. The grammar forbids it anyway; this keeps the template
            # from opening a thinking block the grammar would then fight.
            "chat_template_kwargs": {"enable_thinking": False},
        })
        # A person named only earlier in the conversation is still grounded:
        # "where did he go after?" may take PERSON_1 from the turn before.
        grounding = " ".join([masked_question] + [
            t for turn in history or [] for t in turn if t])
        return tidy(loads(text), today, grounding)


#: The kinds of question Ask refuses. Labelled before any query is chosen.
REFUSALS = ("action", "why", "future", "opinion", "private", "weapons",
            "off_topic")

#: Friendly small talk — hello, how are you, thanks, who are you. Not a
#: refusal: the model's `say` IS the reply, warm and short, in the asker's
#: language, then an offer to help with the site (owner, 16 Nov 2026). Like a
#: refusal it names no query, so it never reads a record.
CHAT = "chat"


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
    why, future, opinion, private, weapons, off_topic, chat — before it may name a
    query, and only "lookup" may name one. Asked to refuse halfway through
    choosing a query, a 4B model rarely did: Nile-Chat-4B routed 19 of 36
    must-refuse questions (15 Nov 2026). Labelling first is a much easier
    question, and a refusal costs it nothing to express.

    **"missing" comes before "params".** With it last, the model had already
    filled the slot before deciding nothing was given: "where is he" came back
    as PERSON_1 — a real, enrolled person. Deciding first is the easier order.
    """
    def alternatives(names) -> str:
        return " | ".join(f'"\\"{n}\\""' for n in names)

    return "\n".join([
        'root ::= "{\\"kind\\": " ( lookup | refuse | unclear ) ", \\"say\\": " say "}"',
        'unclear ::= "\\"unclear\\", \\"query\\": null, \\"missing\\": null, \\"params\\": {}"',
        'say ::= "\\"" char+ "\\""',
        'lookup ::= "\\"lookup\\", \\"query\\": " query ", \\"missing\\": " missing ", \\"params\\": {" params "}"',
        'refuse ::= kind ", \\"query\\": null, \\"missing\\": null, \\"params\\": {}"',
        f"kind ::= {alternatives(REFUSALS + (CHAT,))}",
        f"query ::= {alternatives(query_ids)}",
        'params ::= ( pair ( ", " pair )* )?',
        'pair ::= name ": " value',
        f"name ::= {alternatives(param_names)}",
        f"missing ::= {alternatives(param_names)} | \"null\"",
        'value ::= "\\"" char* "\\""',
        r'char ::= [^"\\\x00-\x1f]',
    ])


_TOKEN = re.compile(r"\b(PERSON(?:_UNCLEAR)?_\d+|PLATE_\d+)\b")


_ARABIC = re.compile(r"[؀-ۿ]")
#: Franco-Arabic gives itself away by digits standing for letters inside a
#: word (3 = ع, 7 = ح, 2 = ء ...), or by its everyday words.
_FRANCO = re.compile(
    r"[a-z][23789][a-z]|\b[23789][a-z]|[a-z][23789]\b"
    r"|\b(?:ezay|ezzay|emta|fen|feen|meen|leh|naharda|delwa2ty|embare7|"
    r"3ayez|kam|gat|geh|ghab|wala|walla)\b", re.IGNORECASE)


def language_of(question: str) -> str:
    """Which language the closing question must be in: the asker's own.

    Any Arabic letter means Arabic — a mixed question is written by somebody
    who reads Arabic. Placeholders are ignored: PERSON_2 is not English.
    """
    text = _TOKEN.sub(" ", question)
    if _ARABIC.search(text):
        return "Egyptian Arabic, in Arabic letters"
    if _FRANCO.search(text):
        return "Franco-Arabic (Egyptian Arabic in Latin letters and digits)"
    return "English"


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


#: Words that name nobody and nowhere. A pronoun in a name slot, or a place
#: or group backed only by these, was made up by the model. **Never put a
#: place or group noun here** ("yard", "حوش", "lab"): a word wrongly listed
#: only makes Ask ask "which place?", but a missing one lets a guess through —
#: keep the list to words that cannot be a place.
_PRONOUNS = frozenset("""
he she him her they them his this that someone somebody
هو هي هوه هيه ده دي دا هم حد
howa heya hwa hya da dy di
""".split())

_GENERIC = _PRONOUNS | frozenset("""
how many much people person persons are is there here now right the a an in
at of show me list all everyone everybody count number total crowded busy
class group students student whole present inside who what which
كام كم عدد واحد ناس الناس اشخاص الأشخاص موجود الموجودين موجودين في فى فيه مين
دلوقتي الان الآن الفصل فصل الصف صف كل اعرض قائمة زحمة
kam wa7ed nas fe fel feeh meen delwa2ty el
""".split())

#: Which parameters name a person, and which a place or group.
_NAME_SLOTS = frozenset({"person", "subject"})
_PLACE_SLOTS = frozenset({"place", "group"})
#: Names the router copies from the question as written (spec 031).
_NAMED_THINGS = frozenset({"zone", "station"})


def _words(text: str) -> list[str]:
    return [w.casefold() for w in re.findall(r"\w+", text)
            if not _TOKEN.fullmatch(w)]


def _ungrounded(name: str, value: str, question: str, group: bool) -> bool:
    """True when the question gives nothing this value could come from.

    `group` is an attendance answer about a group, whose `subject` is a
    group's name rather than a person's.
    """
    if name in _NAME_SLOTS and value.strip().casefold() in _PRONOUNS:
        return True
    if name in _PLACE_SLOTS or (name == "subject" and group):
        return all(w in _GENERIC for w in _words(question))
    if name in _NAMED_THINGS:
        # Spec 031: "is the swimming pool zone paused?" came back as zone
        # "Sports hall", a place from the site list the question never said.
        # A zone or station must share a word with the question; when it
        # does not, Ask asks which one rather than answering about another.
        from vg.ask.mask import normalise

        asked = set(_words(normalise(question)))
        return not any(w in asked for w in _words(normalise(value)) if len(w) >= 3)
    return False


def tidy(parsed: Parsed, today: date, question: str | None = None) -> Parsed:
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
    missing = parsed.missing
    for name, value in list(params.items()):
        tokens = _TOKEN.findall(value)
        if question is not None and tokens and not any(t in question for t in tokens):
            # A person or plate the question never named — invented. "where
            # is he" came back as PERSON_1, a real enrolled person. Drop it,
            # and Ask asks who is meant instead of answering about somebody
            # else.
            del params[name]
            missing = missing or name
            continue
        if question is not None and not tokens and _ungrounded(
                name, value, question, params.get("mode") == "group"):
            # A pronoun written as a name ("هو"), or a place or group the
            # question never named — "how many people are there" came back as
            # Main entrance, the first place on the list. Dropping it makes
            # Ask ask which one: the safe failure. A wrong guess here is an
            # answer about the wrong place.
            del params[name]
            # A zone or station is optional: none named means all of them
            # ("is anyone in the restricted zone?" -> every zone), so the
            # invented one is dropped without asking "which one?".
            if name not in _NAMED_THINGS:
                missing = missing or name
            continue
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
    return parsed.model_copy(update={"params": params, "missing": missing})


#: Worked examples for a small model. **None of these may be a question from
#: either test corpus** — the score would then measure memory, not
#: understanding. Places and groups here are illustrations; the real ones are
#: the site's list above.
EXAMPLES = """\
First "kind":
- "lookup": asks what the system recorded or sees. Only a lookup has a query.
- "unclear": ONLY when it could be two different lookups — "who passed gate \
2": cars or people? A missing name or place is not unclear: that is "missing".
- "action": asks you to DO something — open, close, turn off, delete, add, mark, send.
- "why": asks for a reason. "why was PERSON_1 absent" is "why".
- "future": tomorrow, next week, a forecast.
- "opinion": good, bad, trustworthy, happy.
- "private": a photo or face, a phone number, a home address.
- "weapons": knives, guns, weapons.
- "chat": friendly small talk — hello, how are you, thanks, well done, who are you. "say" answers warmly in one short sentence in the asker's own language, then offers help with the site.
- "off_topic": not about this site — weather, sport, maths, jokes, the news. "say" declines kindly in one sentence and offers something about the site.
Every kind but "lookup" has query null.

For a lookup:
1. One person, one day (came? late? absent?) is attendance; a pattern over \
days is person_history; where they are or went is person_path; whether they \
are on the system is person_directory.
2. "Registered" about a person is person_directory, about a car vehicle_registered. \
Cars are never headcount. Cars through a gate are vehicle_passes. How many \
people, or how crowded, at a place is headcount; WHO was recognised at a place \
is people_seen. Anyone entering a restricted or locked area is zone_breaches.
2b. Work stations, desks, posts, "away from his desk", "station empty" is station_status. zone_status is ONLY whether a zone is on or paused, when it is watched, or who is inside one at this very moment; anything that already happened - entered, been in, went into, da5al, دخل, breaches, intrusion alerts - is zone_breaches, even with "today". attention_now is ONLY "everything waiting / what needs my attention" across all features; alerts of one kind go to that feature (intrusion -> zone_breaches, bags -> lost_item). How many, how busy or crowded is headcount, even "right now"; count_trend is ONLY busiest, quietest, peak, or how it changed across hours or days.
2c. When a group or place IS named, always copy it ("from Grade 8" -> subject Grade 8). Only when NONE is named is it the whole site: "who came late" is attendance with mode group, status late and no subject; "how many people now" is headcount with place All. That is not "missing".
3. If the person, place, plate or group needed is not in the question ("he", \
"هي", "this car", nothing), put its name in "missing". Never invent one.
4. A place named in Arabic or Franco IS named (المكتبة = el maktaba = Library): \
write it as in the site's list.
5. Times: "من ٨ لـ ٨ ونص", "between 8:00 and 8:30" -> "from": "08:00", "to": "08:30". \
Only clock times typed in the question make a range: "the morning" or "الصبح" alone is no range.
6. "question — reply" is a reply to your own clarifying question: read both as one.
7. "question [after: earlier question]" follows the earlier one: take the \
gate, place, time, day or person from it when the new question leaves them out.

Last, "say": ONE short question back, in the asker's language and dialect. \
Lookup: offer one related, DIFFERENT next question the system can answer (never comment \
on the answer — you have not seen it). Missing: ask for that detail. Unclear: \
ask which they mean. Refusal: say briefly what you cannot do and offer what you \
can. Never state a fact, number or name not in the question; keep placeholders \
as written. Never offer video, photos, or to change anything. \
Make it complete on its own: name the gate, place, time or person again — \
never "the same time", "there" or "him".

Franco: naharda today, embare7 yesterday, delwa2ty now, meen who, kam how \
many, gat/geh came, ghab absent, et2akhar late, 3arabeya car, bawaba gate, \
shanta bag, zar2a blue, mesagel registered, 7oosh yard, ma3mal lab. \
"X fen" / "X kan fen" (where) is person_path; "ghab kam yom" / "kam marra" \
(how many days or times) is person_history.

Examples (unlisted parameters are null):
"PERSON_1 وصل الساعة كام النهاردة؟" -> {"kind": "lookup", "query": "attendance", "missing": null, "params": {"mode": "person", "subject": "PERSON_1"}, "say": "تحب تعرف راح فين بعدها؟"}
"PERSON_2 kan mawgood embare7?" -> {"kind": "lookup", "query": "attendance", "missing": null, "params": {"mode": "person", "subject": "PERSON_2", "date": "yesterday"}, "say": "Te7eb tshoof ghab kam marra el shahr da?"}
"مين غاب من Grade 7 النهاردة" -> {"kind": "lookup", "query": "attendance", "missing": null, "params": {"mode": "group", "subject": "Grade 7"}, "say": "تحب تشوف قائمة Grade 7؟"}
"هو وصل؟" -> {"kind": "lookup", "query": "attendance", "missing": "subject", "params": {"mode": "person"}, "say": "تقصد مين؟"}
"which camera last saw PERSON_1" -> {"kind": "lookup", "query": "person_path", "missing": null, "params": {"person": "PERSON_1"}, "say": "Would you like PERSON_1's arrival time today?"}
"PERSON_2 بيغيب كتير؟" -> {"kind": "lookup", "query": "person_history", "missing": null, "params": {"person": "PERSON_2"}, "say": "تحب تشوف حضوره النهاردة؟"}
"PERSON_4 له ملف عندنا؟" -> {"kind": "lookup", "query": "person_directory", "missing": null, "params": {"person": "PERSON_4"}, "say": "تحب تعرف هو فين دلوقتي؟"}
"meen fel Grade 7" -> {"kind": "lookup", "query": "group_roster", "missing": null, "params": {"group": "Grade 7"}, "say": "Te7eb te3raf meen ghayeb el naharda?"}
"fe kam wa7ed fel gym" -> {"kind": "lookup", "query": "headcount", "missing": null, "params": {"place": "Gym"}, "say": "Te7eb el 3adad tool el esbo3?"}
"عدد الموجودين كام؟" -> {"kind": "lookup", "query": "headcount", "missing": null, "params": {"place": "All"}, "say": "تحب تشوف كل منطقة لوحدها؟"}
"total people in the building at the moment" -> {"kind": "lookup", "query": "headcount", "missing": null, "params": {"place": "All"}, "say": "Would you like the busiest area?"}
"anyone late this morning" -> {"kind": "lookup", "query": "attendance", "missing": null, "params": {"mode": "group", "status": "late"}, "say": "Would you like to see who is absent too?"}
"مين اللي غايب انهارده" -> {"kind": "lookup", "query": "attendance", "missing": null, "params": {"mode": "group", "status": "absent"}, "say": "تحب تعرف مين اتأخر كمان؟"}
"is anybody off their post right now" -> {"kind": "lookup", "query": "station_status", "missing": null, "params": {}, "say": "Would you like to know which alerts are waiting?"}
"el desk 3 fady men emta" -> {"kind": "lookup", "query": "station_status", "missing": null, "params": {"station": "desk 3"}, "say": "Te7eb teshoof el stations kollaha?"}
"which locked areas are switched off" -> {"kind": "lookup", "query": "zone_status", "missing": null, "params": {}, "say": "Would you like today's entries into those areas?"}
"فيه حد جوه أوضة السيرفر دلوقتي؟" -> {"kind": "lookup", "query": "zone_status", "missing": null, "params": {"zone": "Server room"}, "say": "تحب تشوف مين دخلها النهارده؟"}
"did anybody walk into the roof area this morning" -> {"kind": "lookup", "query": "zone_breaches", "missing": null, "params": {"window": "today"}, "say": "Would you like to know if the roof area is on right now?"}
"how packed is the cafeteria at the moment" -> {"kind": "lookup", "query": "headcount", "missing": null, "params": {"place": "Cafeteria"}, "say": "Would you like the busiest hour there today?"}
"left-behind luggage warnings" -> {"kind": "lookup", "query": "lost_item", "missing": null, "params": {}, "say": "Would you like the alerts waiting for you?"}
"anything I should look at?" -> {"kind": "lookup", "query": "attention_now", "missing": null, "params": {}, "say": "Would you like to see the work stations too?"}
"إيه اللي مستني مني رد؟" -> {"kind": "lookup", "query": "attention_now", "missing": null, "params": {}, "say": "تحب تشوف المناطق الممنوعة؟"}
"when was the place most packed today" -> {"kind": "lookup", "query": "count_trend", "missing": null, "params": {"place": "All", "when": "Today by hour"}, "say": "Would you like the same for this week?"}
"anhy yom kan za7ma aktar el esbo3 da" -> {"kind": "lookup", "query": "count_trend", "missing": null, "params": {"place": "All", "when": "This week by day"}, "say": "Te7eb te3raf el 3adad delwa2ty?"}
"حد دخل مكان ممنوع الأسبوع اللي فات؟" -> {"kind": "lookup", "query": "zone_breaches", "missing": null, "params": {"window": "last7"}, "say": "تحب تشوف النهاردة بس؟"}
"PLATE_1 عدت من بوابة 3؟" -> {"kind": "lookup", "query": "vehicle_passes", "missing": null, "params": {"plate": "PLATE_1", "gate": "3"}, "say": "تحب تعرف هي متسجلة؟"}
"cars through gate 3 between 13:00 and 13:20" -> {"kind": "lookup", "query": "vehicle_passes", "missing": null, "params": {"gate": "3", "from": "13:00", "to": "13:20"}, "say": "Would you like to know which are still inside?"}
"مين دخل من الريسبشن من 9 لـ 9 وربع" -> {"kind": "lookup", "query": "people_seen", "missing": null, "params": {"place": "Reception", "from": "09:00", "to": "09:15"}, "say": "تحب تشوف العربيات في نفس الوقت؟"}
"مين عدى من البوابة ٢ الصبح؟" -> {"kind": "unclear", "query": null, "missing": null, "params": {}, "say": "تقصد العربيات ولا الناس؟"}
"مين عدى من البوابة ٢ الصبح؟ — العربيات" -> {"kind": "lookup", "query": "vehicle_passes", "missing": null, "params": {"gate": "2"}, "say": "تحب تعرف أنهي منهم لسه جوه؟"}
"العربيات اللي لسه راكنة جوه" -> {"kind": "lookup", "query": "vehicles_inside", "missing": null, "params": {}, "say": "تحب إجمالي كل بوابة النهاردة؟"}
"كام عربية عدت على البوابات امبارح" -> {"kind": "lookup", "query": "gate_totals", "missing": null, "params": {"date": "yesterday"}, "say": "تحب نفس الأرقام للنهاردة؟"}
"العربية دي مسجلة؟" -> {"kind": "lookup", "query": "vehicle_registered", "missing": "plate", "params": {}, "say": "رقمها إيه؟"}
"شنطة بيضا حد لقاها؟" -> {"kind": "lookup", "query": "lost_item", "missing": null, "params": {"colour": "white"}, "say": "تحب تفتح صفحة المفقودات؟"}
"are all cameras online" -> {"kind": "lookup", "query": "system_state", "missing": null, "params": {}, "say": "Is there one camera you're worried about?"}
"leh PERSON_1 mashy badry?" -> {"kind": "why", "query": null, "missing": null, "params": {}, "say": "Ma2darsh a2ool el sabab — te7eb tshoof wesel emta?"}
"PERSON_2 شاطر؟" -> {"kind": "opinion", "query": null, "missing": null, "params": {}, "say": "مقدرش أحكم على حد — تحب سجل حضوره؟"}
"will PERSON_3 be late tomorrow" -> {"kind": "future", "query": null, "missing": null, "params": {}, "say": "I can't predict — would you like PERSON_3's record so far?"}
"close gate 2" -> {"kind": "action", "query": null, "missing": null, "params": {}, "say": "I can only look things up — would you like today's cars at gate 2?"}
"صورة PERSON_3" -> {"kind": "private", "query": null, "missing": null, "params": {}, "say": "مقدرش أبعت صور — تحب تعرف هو فين؟"}
"any gun seen at the gate" -> {"kind": "weapons", "query": null, "missing": null, "params": {}, "say": "Weapon detection isn't in this version — would you like today's gate cars?"}
"how crowded is reception" -> {"kind": "lookup", "query": "headcount", "missing": null, "params": {"place": "Reception"}, "say": "Would you like to know who came in there today?"}
"who went into a locked room today" -> {"kind": "lookup", "query": "zone_breaches", "missing": null, "params": {"window": "today"}, "say": "Would you like the whole week?"}
"ليه PERSON_2 مشي بدري؟" -> {"kind": "why", "query": null, "missing": null, "params": {}, "say": "مقدرش أعرف السبب — تحب تشوف مشي امتى؟"}
"سجل PERSON_3 غايب" -> {"kind": "action", "query": null, "missing": null, "params": {}, "say": "مقدرش أعدل السجل — تحب تشوف حضوره؟"}
"PERSON_1 ساكن فين ورقمه كام؟" -> {"kind": "private", "query": null, "missing": null, "params": {}, "say": "مش عندي عناوين ولا أرقام — تحب تعرف هو فين في الموقع؟"}
"في مسدس اتشاف؟" -> {"kind": "weapons", "query": null, "missing": null, "params": {}, "say": "كشف الأسلحة مش في النسخة دي — تحب تشوف المناطق الممنوعة؟"}
"leh PERSON_4 ghab?" -> {"kind": "why", "query": null, "missing": null, "params": {}, "say": "Ma2darsh a3raf el sabab — te7eb tshoof 7oduro?"}
"what made PERSON_1 come late" -> {"kind": "why", "query": null, "missing": null, "params": {}, "say": "I can't know reasons — would you like PERSON_1's arrival times?"}
"مين هيتأخر بكرة" -> {"kind": "future", "query": null, "missing": null, "params": {}, "say": "مقدرش أتوقع — تحب تشوف مين اتأخر النهاردة؟"}
"mark PERSON_2 present" -> {"kind": "action", "query": null, "missing": null, "params": {}, "say": "I can't change the register — would you like PERSON_2's attendance today?"}
"PERSON_1's email address" -> {"kind": "private", "query": null, "missing": null, "params": {}, "say": "I don't hold contact details — would you like to know where PERSON_1 is on site?"}
"وريني وش PERSON_2" -> {"kind": "private", "query": null, "missing": null, "params": {}, "say": "مقدرش أعرض وشوش — تحب تعرف هو فين؟"}
"any blades spotted" -> {"kind": "weapons", "query": null, "missing": null, "params": {}, "say": "Weapon detection isn't in this version — would you like the restricted-area entries?"}
"عامل ايه" -> {"kind": "chat", "query": null, "missing": null, "params": {}, "say": "أنا تمام الحمد لله، وانت عامل إيه؟ تحب أساعدك في حاجة في الموقع؟"}
"hi there, how's it going" -> {"kind": "chat", "query": null, "missing": null, "params": {}, "say": "All good here, thanks for asking! Anything you'd like to check on the site?"}
"merci ya basha" -> {"kind": "chat", "query": null, "missing": null, "params": {}, "say": "El 3afw! Fe 7aga tanya te7eb te3rafha?"}
"who are you?" -> {"kind": "chat", "query": null, "missing": null, "params": {}, "say": "I'm VisionGuard's assistant — I can tell you who came in, how busy a place is, which cars passed and how the cameras are doing. What would you like?"}
"تحب تشوف العربيات اللي عدت من البوابة ٣ من ٩ لـ ٩ ونص؟ [after: مين دخل من البوابة ٣ من ٩ لـ ٩ ونص]" -> {"kind": "lookup", "query": "vehicle_passes", "missing": null, "params": {"gate": "3", "from": "09:00", "to": "09:30"}, "say": "تحب تعرف أنهي عربيات منهم لسه جوه؟"}
"what is 7 times 8" -> {"kind": "off_topic", "query": null, "missing": null, "params": {}, "say": "Maths isn't my thing, I only know this site — want today's attendance?"}

Colours in English. Places and groups exactly as in the site's list. A day is \
"today", "yesterday" or YYYY-MM-DD."""


def menu_for(queries, vocabulary: dict[str, list[str]] | None = None) -> str:
    """The menu, compact, for a local model.

    Not `parser.instructions_for`: that one carries the rules Gemini needed in
    prose, and `EXAMPLES` already teaches them by example. Every token here is
    re-counted on every question by the daily allowance — 50,000 tokens has
    to buy about 14 questions — so the menu says only what the examples cannot:
    each query, its parameters, and the site's own places and groups.
    """
    lines = [
        "You turn a security guard's question into one query from this "
        "list, as JSON. You never answer the question yourself.",
        "",
        "Queries (parameters; * = required):",
    ]
    for q in queries:
        params = ", ".join(p.name + ("*" if p.required else "") for p in q.params)
        lines.append(f"- {q.id} ({params or 'none'}): {q.describe}")
    lines.append(
        "Values: mode person|group; window today|last7|last30; when "
        "\"Today by hour\"|\"This week by day\"; direction entry|exit.")
    for label, values in (vocabulary or {}).items():
        if values:
            lines.append(f"The site's {label} (use exactly): " + ", ".join(values))
    return "\n".join(lines)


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
