"""The seam: a masked question in, a menu choice out.

**This module is the privacy boundary, not just a tidiness boundary.** A parser
is handed a `str` and nothing else — not the store, not a camera, not a frame,
not the signed-in account. An implementation cannot reach data even if a future
one wanted to, and that is enforced by the signature rather than by a rule
somebody has to remember.

It is also the swap point (P12-FR-022). Two implementations ship today:

    UnavailableParser   no key configured. Says so. What every test and every
                        keyless developer runs against, so the honest path is
                        the well-trodden one rather than an afterthought.
    CloudParser         Google Gemini, constrained to a JSON schema.
    LocalParser         a model on this machine (`vg/ask/local.py`), the same
                        schema as a grammar. Works with no internet.

Note what this module does **not** import: `vg.ask.menu`, `vg.api.store`, or
anything else in the engine. The menu arrives as an argument.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol

from pydantic import BaseModel, Field

log = logging.getLogger(__name__)


class ParserUnavailable(RuntimeError):
    """The parser could not be reached, or refused.

    Carries a **reason**, because "Ask is temporarily unavailable" on its own
    tells an operator nothing about whether to try again in ten seconds or to
    go and find the page themselves.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Parsed(BaseModel):
    """Everything a parser is allowed to say. Nothing else is representable.

    This is the JSON schema handed to the model, so the shape here *is* the
    contract — there is no second definition to drift out of step with it.

    Three states, and they are mutually exclusive in practice:

        query set, missing None    a query to run
        query set, missing set     the right query, one parameter short
        query None                 not something Ask can answer

    A `query` outside the menu is treated as "unsupported" by the caller. That
    is not a retry: a model that named a query nobody has is guessing, and
    asking it again would only get a different guess.
    """

    query: str | None = Field(
        default=None,
        description=(
            "The id of the single supported query this question is asking for, "
            "exactly as spelled in the menu. Null if the question is not one of "
            "them."
        ),
    )
    params: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "The parameters for that query, copied from the question. Leave "
            "placeholders such as PERSON_1 or PLATE_1 exactly as they appear — "
            "they are resolved after you answer and must not be altered, "
            "translated or guessed at."
        ),
    )
    missing: str | None = Field(
        default=None,
        description=(
            "The name of the one parameter the query needs and the question "
            "does not give. Null when nothing is missing. Never invent a value "
            "for it."
        ),
    )
    #: What sort of question it is (the local parser labels it first):
    #: "lookup", "unclear", or a reason to refuse. Not in the cloud schema.
    kind: str | None = None
    #: One closing question in the asker's language, written by the local
    #: model (Mohamed, 16 Nov 2026). Placeholders, never real names.
    say: str | None = None


def schema_for(query_ids: tuple[str, ...],
               param_names: tuple[str, ...] = ()) -> dict[str, Any]:
    """`Parsed`'s JSON schema, with `query` narrowed to the real menu.

    One Pydantic class, one schema, and the menu injected at the point of use
    so `menu.py` stays the single place a query is declared. Constraining the
    enum server-side means an id that does not exist is rejected by the
    provider before it ever reaches us — cheaper than validating it here, and
    it means the model is told what its options are in the only place it
    cannot ignore.
    """
    schema = Parsed.model_json_schema()
    # Local-parser fields. The cloud contract is unchanged by them.
    for local_only in ("kind", "say"):
        schema.get("properties", {}).pop(local_only, None)
    node = schema.get("properties", {}).get("query", {})
    # Pydantic renders `str | None` as anyOf; replace the whole node rather
    # than trying to reach into one branch of it.
    node.pop("anyOf", None)
    node.update({"type": ["string", "null"], "enum": [*query_ids, None]})

    # Named slots for the parameters, not an open dictionary.
    #
    # `dict[str, str]` renders as `additionalProperties: {type: string}` — a
    # field with no visible shape, which a model fills only when it feels like
    # it. The same question returned `{}` and `{"place": "Library"}` on
    # consecutive calls. Declaring every parameter the menu uses, all optional,
    # turns "produce an object" into "fill in the ones that apply".
    if param_names:
        schema["properties"]["params"] = {
            "type": "object",
            "description": schema["properties"]["params"].get("description", ""),
            "properties": {
                name: {"type": ["string", "null"],
                       "description": f"the {name}, if the question gives one"}
                for name in param_names
            },
            # Every slot REQUIRED, and every slot nullable. This is the pair
            # that makes it work, and neither half does on its own.
            #
            # Pydantic marks a field with a default as optional, so `params`
            # was optional and the model simply left it out — the whole reply
            # to "how many people in the Library" was `{"query": "headcount"}`.
            # Named-but-optional slots are still slots nobody has to fill.
            # Required-and-nullable turns the question from "do you want to
            # provide parameters?" into "what is the place? — null if the
            # question does not say", which is a question a model answers.
            "required": list(param_names),
            "additionalProperties": False,
        }
    # Same reason at the top level: `params` and `missing` both have defaults,
    # so both were optional, so both were omitted.
    schema["required"] = ["query", "params", "missing"]
    return schema


#: One earlier exchange, already masked: what the guard asked, and Ask's own
#: closing question in reply (None when it had none). Never a result.
Turn = tuple[str, "str | None"]

#: How much of the conversation a model is shown. The caller sends up to ten
#: exchanges; the model sees the newest ones that fit this many characters
#: (about 900 tokens of Arabic), each line cut at `TURN_CHARS`. The local
#: model's context is 6,144 tokens and its fixed prompt takes ~3,800.
HISTORY_CHARS = 1800
TURN_CHARS = 200

#: The one rule that explains the conversation block. It rides with the
#: question, never in the fixed instructions: llama.cpp keeps those in its
#: cache, and rewording them would re-read the whole menu on every question.
HISTORY_RULE = (
    "Read the new question in the light of the conversation. A short reply "
    "such as \"yes\", \"aywa\" or \"أيوه\" accepts your last offer: answer the "
    "lookup you offered. A short reply to your clarifying question completes "
    "that question. A follow-up such as \"and yesterday?\" or \"what about "
    "gate 2?\" keeps everything else from the last lookup. \"No\" or \"no "
    "thanks\" declines your offer: that is small talk, not a lookup. A new, "
    "unrelated question stands alone."
)


def history_block(history: "list[Turn] | None") -> str:
    """The conversation, as text for a prompt. **Empty when there is none** —
    callers then build exactly the text they always did.

    Oldest first, newest kept: the oldest whole exchanges are dropped when the
    block would run past `HISTORY_CHARS`.
    """
    blocks, _used = _fit(history)
    if not blocks:
        return ""
    return "Conversation so far (oldest first):\n" + "\n".join(blocks) + "\n"


#: The most exchanges the chat ever sends (`askChat.ts` HISTORY_EXCHANGES).
HISTORY_EXCHANGES = 10


def _fit(history: "list[Turn] | None") -> tuple[list[str], int]:
    """The exchanges the model is shown, newest kept, and the characters
    they use. One place decides the cut, so the memory percentage below can
    never disagree with what the model actually sees."""
    def cut(text: str) -> str:
        text = " ".join(text.split())
        return text if len(text) <= TURN_CHARS else text[:TURN_CHARS].rstrip() + "…"

    blocks: list[str] = []
    used = 0
    for asked, said in reversed(history or []):
        lines = [f"Asked: {cut(asked)}"]
        if said:
            lines.append(f"You replied: {cut(said)}")
        block = "\n".join(lines)
        if blocks and used + len(block) > HISTORY_CHARS:
            break
        blocks.insert(0, block)
        used += len(block)
    return blocks, used


def memory_of(history: "list[Turn] | None") -> tuple[int, bool]:
    """How full Ask's memory of this chat is, 0-100, and whether an earlier
    exchange was already left out (spec 031, P31-FR-024).

    The larger of two limits: characters against `HISTORY_CHARS`, and
    exchanges against the 10 the chat sends. At 100 the next question pushes
    the oldest exchange out. `forgetting` is only what the engine itself
    dropped; the chat adds the exchanges it never sent (beyond 10).
    """
    turns = list(history or [])
    blocks, used = _fit(turns)
    forgetting = len(blocks) < len(turns)
    if forgetting:
        # Full, whatever the characters say: what fits is under the limit
        # precisely because the next exchange did not (a test caught 94%
        # while the oldest was already left out).
        return 100, True
    share = max(used / HISTORY_CHARS, len(turns) / HISTORY_EXCHANGES)
    return min(100, round(share * 100)), False


class Parser(Protocol):
    """Turn a masked question into a menu choice.

    `parse(masked_question, history=...)`: a parser MAY take the optional
    `history` (a list of `Turn`). The store passes it only when there is some,
    so a parser that takes one argument still works for a first question.

    Raise `ParserUnavailable` when the answer cannot be obtained at all. Do
    **not** decide how that is shown — the caller owns every sentence.

    A parser that spends tokens sets `last_tokens` after each `parse` to the
    number its model reported for that question — prompt and reply together.
    The daily allowance counts that number and nothing else, so changing the
    model (a cloud one today, a local one later) changes only the parser.
    A parser that cannot say leaves it `None`.
    """

    last_tokens: int | None

    def parse(self, masked_question: str,
              history: "list[Turn] | None" = None) -> Parsed: ...


class UnavailableParser:
    """What you get with no key configured, or with Ask switched off.

    Deliberately not a silent no-op and deliberately not a guess. Ask says it
    is unavailable and says why, which is the honest state the spec asks for
    and the one a developer without a key exercises all day.
    """

    def __init__(self, reason: str) -> None:
        self._reason = reason
        #: Nothing is ever sent, so nothing is ever spent.
        self.last_tokens: int | None = 0

    def parse(self, masked_question: str,
              history: "list[Turn] | None" = None) -> Parsed:
        raise ParserUnavailable(self._reason)


def loads(raw: str) -> Parsed:
    """Validate a provider's JSON reply into a `Parsed`.

    Shared by every cloud implementation, and the reason a malformed reply is
    never a crash: a provider that returns prose, truncated JSON or a field we
    did not ask for fails validation here, and the caller turns that into
    "unsupported" rather than trying to salvage a sentence.
    """
    try:
        data = json.loads(raw)
        if isinstance(data.get("params"), dict):
            # Named slots mean the model returns every one, most of them null.
            # A null is "the question did not say", which is the same thing as
            # absent and must not reach a query as the string "None".
            data["params"] = {k: v for k, v in data["params"].items()
                              if isinstance(v, str) and v.strip()}
        return Parsed.model_validate(data)
    except Exception as exc:                       # noqa: BLE001 — see below
        # Broad on purpose: json raises ValueError, pydantic raises
        # ValidationError, and a provider returning None raises TypeError.
        # They all mean the same thing to us — the model did not answer in the
        # shape it was given — and they all lead to the same honest outcome.
        log.warning("ask: unparseable reply from the parser: %s", exc)
        raise ParserUnavailable("malformed") from exc


class CloudParser:
    """Google Gemini, constrained to a JSON schema.

    The model is given two things and nothing else: the menu, and one masked
    sentence. It answers with a `Parsed` or it fails — there is no path here
    that turns prose into a query, because a model that replied with prose did
    not understand the contract and its guess is worth nothing.

    **The schema is the menu.** `query` is an enum of the real ids, so an id
    nobody has is rejected by the provider before it reaches us.
    """

    #: The masked question goes to Google. The store says so on screen.
    leaves_site = True

    def __init__(self, model: str, api_key: str, query_ids: tuple[str, ...],
                 instructions: str, timeout_seconds: float = 8.0,
                 param_names: tuple[str, ...] = ()) -> None:
        self._model = model
        self._api_key = api_key
        self._schema = schema_for(query_ids, param_names)
        self._instructions = instructions
        self._timeout = timeout_seconds
        self.last_tokens: int | None = None

    def input_for(self, masked_question: str,
                  history: "list[Turn] | None" = None) -> str:
        """The exact text sent to the model. With no history it is the text
        this parser always sent, byte for byte."""
        block = history_block(history)
        if not block:
            return f"{self._instructions}\n\nQuestion: {masked_question}"
        return (f"{self._instructions}\n\n{HISTORY_RULE}\n\n{block}"
                f"Question: {masked_question}")

    def parse(self, masked_question: str,
              history: "list[Turn] | None" = None) -> Parsed:
        self.last_tokens = None
        # Imported here, not at module scope: a site with no key never installs
        # a reason to import it, and `vg.ask` is imported by the store on every
        # question whether or not Ask is switched on.
        try:
            from google import genai
        except ImportError as exc:                 # pragma: no cover
            raise ParserUnavailable("the Gemini SDK is not installed") from exc

        client = genai.Client(api_key=self._api_key)
        try:
            reply = client.interactions.create(
                model=self._model,
                input=self.input_for(masked_question, history),
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": self._schema,
                },
            )
        except Exception as exc:                   # noqa: BLE001
            # Every provider failure is the same answer to an operator — Ask
            # cannot read the question right now — and they differ only in the
            # reason, which travels through to the screen. Narrowing this to
            # the SDK's exception classes would let one unlisted class escape
            # as a 500, and a 500 on this endpoint is the one thing the
            # contract forbids.
            raise ParserUnavailable(_reason(exc)) from exc

        # The provider's own count, prompt and reply together. Absent means
        # absent: the allowance is not charged a number nobody measured.
        total = getattr(getattr(reply, "usage", None), "total_tokens", None)
        if isinstance(total, int) and total >= 0:
            self.last_tokens = total
        else:
            log.warning("ask: the provider reported no token usage")

        text = getattr(reply, "output_text", None) or str(reply)
        return loads(text)


def _reason(exc: Exception) -> str:
    """A short, honest word for what went wrong. Never the raw exception.

    The reason reaches a guard's screen through a note argument, so it must
    not carry a stack trace, a URL or an API key — and "429" means nothing to
    anybody standing at a gate.
    """
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "timeout" in name or "timeout" in text or "deadline" in text:
        return "timeout"
    if "429" in text or "quota" in text or "rate" in text:
        return "busy"
    if "401" in text or "403" in text or "api key" in text or "permission" in text:
        return "refused"
    if "connect" in name or "connection" in text or "network" in text:
        return "offline"
    return "error"


def build_parser(vocabulary: dict[str, list[str]] | None = None) -> Parser:
    """The parser this site can actually use right now.

    Reads the config and the environment on every call rather than caching:
    an operator who switches Ask off, or a key that is removed, must change
    the answer immediately. A cached parser would go on claiming to work.
    """
    try:
        from vg import config as vgconfig

        cfg = vgconfig.load()
    except Exception as exc:                       # noqa: BLE001
        # No readable engine.yaml — a bare test process, usually. Ask is not
        # the feature that should shout about it.
        log.debug("ask: no config, parser unavailable (%s)", exc)
        return UnavailableParser("no configuration")

    if not cfg.ask.enabled:
        return UnavailableParser("switched off")

    if cfg.ask.provider == "local":
        # A model on this machine. No key, no network, nothing leaves.
        from vg.ask.local import LocalParser, menu_for, model_for
        from vg.ask.menu import PARAM_NAMES, QUERIES, QUERY_IDS

        return LocalParser(
            model=model_for(cfg.ask.local),
            query_ids=QUERY_IDS,
            param_names=PARAM_NAMES,
            instructions=menu_for(QUERIES, vocabulary),
            timeout_seconds=cfg.ask.timeout_seconds,
        )

    import os

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return UnavailableParser("no key")

    from vg.ask.menu import PARAM_NAMES, QUERIES, QUERY_IDS

    return CloudParser(
        model=cfg.ask.model,
        api_key=key,
        query_ids=QUERY_IDS,
        param_names=PARAM_NAMES,
        instructions=instructions_for(QUERIES, vocabulary),
        timeout_seconds=cfg.ask.timeout_seconds,
    )


def instructions_for(queries, vocabulary: dict[str, list[str]] | None = None) -> str:
    """The menu, written out for the model. Stable across every question.

    Kept separate from the question so the two can be cached separately by any
    provider that supports it — the menu never changes, and the question
    always does.

    It says what to do and, more importantly, what not to: no prose, no
    inventing a value, and placeholders left exactly as they are. A model that
    "helpfully" expands PERSON_1 into a guessed name would defeat the masking
    entirely.
    """
    lines = [
        "You route a security operator's question to exactly one supported "
        "query. You never answer the question yourself and you never see any "
        "data — something else runs the query and shows the real result.",
        "",
        "The question may be in Arabic (Modern Standard or Egyptian dialect), "
        "Franco-Arabic written in Latin letters, English, or a mixture.",
        "",
        "Rules:",
        "- Choose exactly one query id from the list, or null if the question "
        "is not one of them. Never invent an id.",
        "- The system records WHAT happened, never WHY, and never what will "
        "happen. Answer null for any question asking for a reason, a cause, a "
        "motive, an opinion, a judgement or a prediction — 'why was she late', "
        "'is he a good student', 'what will happen tomorrow'. These look like "
        "supported questions because they name a person and a day, and "
        "answering one with the register would give a true answer to a "
        "question nobody asked.",
        "- If the question clearly means one of the queries but leaves out "
        "something it needs, still choose that query and name the missing "
        "parameter in `missing`. Do NOT answer null. 'How many?' with no place "
        "is a headcount missing its place, not an unsupported question.",
        "- Copy parameter values from the question. Never invent one, and "
        "never put a phrase from the question into a parameter that expects a "
        "name. 'the population of people' is not a place.",
        "- Tokens like PERSON_1 and PLATE_1 are placeholders for real names "
        "and plates. Copy them EXACTLY. Never translate, expand or guess what "
        "they stand for. **A PERSON_n token in the question IS the person the "
        "question is about** — put it in the person or subject parameter.",
        "- If the query needs a parameter the question does not give, name it "
        "in `missing` and leave it out of `params`.",
        "",
        "The queries:",
    ]
    for q in queries:
        params = ", ".join(
            f"{p.name} ({p.describe}){' [required]' if p.required else ''}"
            for p in q.params
        ) or "no parameters"
        lines.append(f"- {q.id}: {q.describe}\n    parameters: {params}")

    # The site's own vocabulary — the places and groups that actually exist.
    #
    # Without it the model cannot fill `place`, because it has no way to know
    # a "Library" is one. Asked "how many people in the Library" it returned
    # no place at all and Ask asked which place, about a place the operator
    # had just named. Listing them turns a guess into a choice from a list.
    #
    # **These are not personal data**, which is why they may go where a name
    # may not: an area is a room in a building and a group is a class, both of
    # them already in engine.yaml. No person, plate, face or record is here.
    for label, values in (vocabulary or {}).items():
        if values:
            lines.append(f"\nThe site's {label}, and the only valid values "
                         f"for that parameter:\n  " + "\n  ".join(values))
    return "\n".join(lines)
