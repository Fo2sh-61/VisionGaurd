"""Ask what the item is.  The one place this project touches a network.

Everything about it is written down in `specs/001-shelf-events/contracts/
naming.md`, because a result that cannot be re-created is not a result.  This
file implements that contract and nothing beyond it.

Two questions, asked about one crop, scored apart:

    how many of it are being held, and what kind of thing is it

Either may come back unknown on its own.  "Two of something I cannot name" and
"crisps, I cannot tell how many" are both legal answers and both get recorded
(001-FR-006).

The cache is the point
----------------------
    key = sha256(crop PNG bytes + prompt version + model id)

A key that exists is returned from disk and **no network call is made**.  A key
that does not exist is fetched, and the raw reply is written to disk *before*
it is parsed, so a parse bug never costs a second call.  A key is never
overwritten: the first answer stands, forever.

This is also the honest answer to Principle VI.  A language model is not
deterministic even at temperature 0, and claiming it is would be exactly the
borrowed confidence this project exists to avoid.  What is guaranteed is that a
reply is frozen on first ask and every later run reads the frozen copy.  The
cache makes the *result* repeatable; it does not make the model stable, and the
write-up says so (research.md section 6).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from takevspay.models import Identification

# Bumped whenever the wording below changes.  Bumping it makes every older
# answer unreachable rather than silently mixing two wordings in one score.
#
# 1 -> 2 on 22 Sep 2026: the prompts were cut to the bone (see below).  The
# twelve answers cached under version 1 are now unreachable, which is the
# point of the version -- they were produced by different words and mixing
# them into one score would be a measurement of nothing.
PROMPT_VERSION = "2"

# Chosen at implementation time from what the account actually has, and
# recorded next to every number (001-FR-018, research.md section 9).  Nothing
# about the design depends on which one it is.
# Read off this account on 22 Sep 2026, by trying them.  **Listed is not the
# same as usable**, and neither is recommended:
#   - `client.models.list()` returns 42 models supporting generateContent
#   - gemini-2.5-flash is in that listing and 404s on the first call:
#     "no longer available to new users ... use models/gemini-3.6-flash"
#   - gemini-3.6-flash, gemini-3.8-flash and gemini-flash-latest all answer
#     503 UNAVAILABLE, "currently experiencing high demand"
#   - gemini-3.5-flash answers
# So the default is the one that actually replied to a real crop, and the
# listing is not trusted on its own.  Recorded beside every number
# (001-FR-018, research.md section 9).
DEFAULT_MODEL = "gemini-3.5-flash"

# Transport failures worth trying again: the service being busy or the DNS on
# this machine dropping (context.md section 3 records that it does).
#
# **This is not a retry on a bad answer.**  A reply that arrives and cannot be
# parsed is kept as unknown and never re-asked -- retrying until the model says
# something usable is how a measurement becomes a wish (contracts/naming.md).
# A 503 is not an answer at all; nothing has been measured yet.
RETRY_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2.0

# A per-minute rate limit is **not** a spent quota, and the difference decides
# whether a run stops or waits.
#
# Measured on this account, 22 Sep 2026: the free tier allows **5 requests per
# minute** for gemini-3.5-flash, and says so in the error --
#   quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier
#   quotaValue: 5,  retryDelay: 27s
# That is a queue, not a wall: waiting the stated delay and carrying on is
# correct, and stopping would turn a slow run into a false "out of quota".
#
# A per-day cap has no retryDelay worth honouring inside one run, and that one
# still stops cleanly the way contracts/naming.md describes.
RATE_LIMIT_ATTEMPTS = 8
RATE_LIMIT_DEFAULT_WAIT = 30.0

CACHE_DIR = Path("cache")

# What comes back.  A schema rather than prose, so the reply is structured
# instead of parsed out of a sentence.  Both fields nullable, independently.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "nullable": True},
        "count": {"type": "integer", "nullable": True},
    },
}

# The prompts are deliberately tiny.
#
# **Two facts, kept straight, because they pull in different directions.**
#
# 1. What stopped the run on 22 Sep 2026 was a cap on *requests*, not tokens:
#    `GenerateRequestsPerDayPerProjectPerModel-FreeTier, quotaValue: 20`.
#    Twenty calls a day, per model, whatever they contain.  Shortening the
#    prompt does not buy a twenty-first call.
#
# 2. Short is still right.  Every call carries the prompt plus a PNG, and the
#    reply is two fields.  Anything beyond that is paid for on every call and
#    on any tier that does meter tokens, and it makes the run slower on all of
#    them.  Mohamed asked for exactly two pieces of information per image, so
#    that is what the wording asks for and nothing else.
#
# What survived the cut, and why each line is load-bearing:
#   - "in the hand"      the crop can catch shelf behind the hand; this says
#                        which thing is being asked about (001-FR-004)
#   - "from directly above"  MERL's camera looks down at the tops of packets,
#                        which is not how a product is usually photographed
#   - "separately"       001-FR-006: either answer may be unknown on its own
#   - "null ... do not guess"  an unknown is a real answer, and a guess that
#                        happens to be right is indistinguishable from a
#                        reading while quietly inflating the score
_WITHOUT_LIST = """Item in the hand, seen from directly above.
Answer separately: what kind it is (1-3 words), and how many are held.
Use null for either one you cannot tell. Do not guess."""

_WITH_LIST = """Item in the hand, seen from directly above.
Answer separately: which of these it is, and how many are held.
{products}
Use null for either one you cannot tell, including none of these. Do not guess."""


# A generous ceiling on the reply, not a tight one.  The answer is two fields
# and needs a handful of tokens, but a cap low enough to truncate would come
# back unparseable and be recorded as "unknown" -- a measurement error dressed
# as a finding.  This is a runaway guard, not an economy.
MAX_OUTPUT_TOKENS = 256


class QuotaExhausted(RuntimeError):
    """The free tier is spent.  A clean stop, not a crash.

    Everything already answered stays cached and the next run resumes from it
    rather than starting over (contracts/naming.md, "When the quota runs out").
    """


class RateLimited(RuntimeError):
    """Too many requests this minute.  Wait the stated delay and carry on.

    Separate from `QuotaExhausted` because they need opposite responses: this
    one is a queue and stopping on it would report a limit that was never hit.
    """

    def __init__(self, message: str, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after


class WouldCallNetwork(RuntimeError):
    """Raised in offline mode when an answer is not already cached.

    This is what makes SC-007 testable: a scoring run with the network off must
    produce identical numbers, and it can only do that from the cache.
    """


def prompt_for(with_list: bool, products: tuple[str, ...] = ()) -> str:
    """The exact words sent.  Changing them means bumping PROMPT_VERSION."""
    if not with_list:
        return _WITHOUT_LIST
    listed = "\n".join(f"   - {p}" for p in products)
    return _WITH_LIST.format(products=listed)


def crop_sha(crop_png: bytes) -> str:
    """sha256 of the PNG bytes.  The same value `tools/label.py` joins on."""
    return hashlib.sha256(crop_png).hexdigest()


def cache_key(sha: str, prompt_version: str, model: str,
              with_list: bool) -> str:
    """One key per crop, per wording, per model, **per prompt**.

    `with_list` is part of the key, and leaving it out was a real bug caught
    on 22 Sep 2026: with the two prompts sharing a key, the second one read
    back the first one's answer and the report printed two identical tables.
    That reads as "offering the product list makes no difference", which is a
    finding, and it would have been entirely an artifact of the cache.

    `contracts/naming.md` gave the key without it while also saying the two
    prompts are "both cached separately (001-FR-007)".  The contract was
    self-inconsistent; it has been corrected to match this.
    """
    prompt = "list" if with_list else "nolist"
    return hashlib.sha256(
        f"{sha}.{prompt_version}.{model}.{prompt}".encode("utf-8")
    ).hexdigest()


def _is_quota_error(exc: Exception) -> bool:
    """Whether this is the free tier running out rather than a real fault.

    Matched on the text because `google-genai` raises the same exception type
    for several conditions.  Deliberately broad: treating a real fault as a
    quota stop costs a clean message, whereas treating a quota stop as a fault
    costs a crash in the middle of a scoring run.
    """
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker in text for marker in (
        "resource_exhausted", "429", "quota", "rate limit", "rate_limit",
    ))


def _retry_after(text: str) -> float | None:
    """The delay the API itself asked for, in seconds, if it named one."""
    import re

    match = re.search(r"retry in ([0-9.]+)s", text)
    if match:
        return float(match.group(1))
    match = re.search(r"'retryDelay': '(\d+)s'", text)
    if match:
        return float(match.group(1))
    return None


def _is_rate_limit(exc: Exception) -> bool:
    """A per-minute limit rather than a spent allowance.

    **A per-day cap is checked first, and it wins.**  Both kinds arrive as 429
    and *both carry a retryDelay*, so the delay cannot be used to tell them
    apart -- a per-day cap on this account says "retry in 58s" when what it
    means is "come back tomorrow".  Measured 22 Sep 2026:

        quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier
        quotaValue: 20,  retryDelay: 58s

    Treating that as a rate limit made the run sit through eight waits before
    giving up, for nothing.  So the quotaId is what decides, and anything
    naming a day is a spent allowance.
    """
    text = f"{type(exc).__name__} {exc}"
    lowered = text.lower()
    if "perday" in lowered or "per day" in lowered:
        return False
    if "perminute" in lowered:
        return True
    return _is_quota_error(exc) and _retry_after(text) is not None


def _is_transient(exc: Exception) -> bool:
    """Whether nothing arrived, as opposed to something unusable arriving.

    Deliberately narrow.  Anything not on this list is raised, because
    swallowing a real fault into a retry loop hides it behind a delay.
    """
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker in text for marker in (
        "503", "unavailable", "500", "internal", "502", "504",
        "deadline", "timeout", "timed out", "getaddrinfo",
        "connection reset", "connection aborted", "temporarily",
    ))


@dataclass
class Namer:
    """Asks the model, or reads the answer it already gave.

    `client` is left as `None` until a call is actually needed, so a fully
    cached run never constructs one and never looks for an API key.
    """

    model: str = DEFAULT_MODEL
    cache_dir: Path = CACHE_DIR
    products: tuple[str, ...] = ()
    offline: bool = False
    client: object | None = None
    prompt_version: str = PROMPT_VERSION
    calls_made: int = 0
    # How long this run spent waiting out rate limits.  Reported, because a
    # run that took an hour because of a 5-per-minute cap is a fact about the
    # free tier and not about the method.
    waited_seconds: float = 0.0

    def _raw_path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def cached(self, key: str) -> dict | None:
        """The frozen reply, or None.  Never a network call."""
        path = self._raw_path(key)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            # A truncated cache file is a bad answer, not a reason to pay
            # again.  It parses to unknown like any other unreadable reply.
            return {"raw": "", "unreadable_cache": True}

    def _client(self):
        if self.client is not None:
            return self.client
        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(
                "takevspay.naming needs `google-genai`.  "
                "Install it with `pip install google-genai`."
            ) from exc
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set.  The key is never stored in this "
                "repository; it is read from the environment at run time."
            )
        self.client = genai.Client(api_key=api_key)
        return self.client

    def _ask(self, crop_png: bytes, prompt: str) -> str:
        """One answer.  Returns the raw text, whatever it is.

        Retries only when nothing arrived -- the service was busy, or the name
        did not resolve.  An answer that arrived and is unusable is returned as
        it is, and the caller records it as unknown.
        """
        last: Exception | None = None
        transient_left = RETRY_ATTEMPTS
        rate_left = RATE_LIMIT_ATTEMPTS
        while True:
            try:
                return self._ask_once(crop_png, prompt)
            except RateLimited as exc:
                rate_left -= 1
                if rate_left <= 0:
                    raise QuotaExhausted(
                        f"still rate limited after {RATE_LIMIT_ATTEMPTS} "
                        f"waits: {exc}"
                    ) from exc
                self.waited_seconds += exc.retry_after
                time.sleep(exc.retry_after)
            except QuotaExhausted:
                raise
            except Exception as exc:
                transient_left -= 1
                if not _is_transient(exc) or transient_left <= 0:
                    raise
                last = exc
                time.sleep(RETRY_BACKOFF_SECONDS
                           * (2 ** (RETRY_ATTEMPTS - transient_left - 1)))
            if last is not None and transient_left <= 0:
                raise last

    def _config(self, types):
        """The call settings, with reasoning turned off where it is offered.

        On the 3.x models most of the output tokens go on reasoning, and there
        is nothing here to reason about: it is one small picture and two
        fields.  `thinking_budget=0` removes that.

        Wrapped in a try because not every model in this family accepts the
        setting, and a config the SDK rejects would stop the run over an
        economy.  If it is refused, the call still goes out without it.
        """
        common = dict(
            # Not offered as determinism.  A narrower distribution is better
            # than a wider one; the cache is what makes the result repeatable
            # (research.md section 6).
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=RESPONSE_SCHEMA,
            max_output_tokens=MAX_OUTPUT_TOKENS,
        )
        try:
            return types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_budget=0),
                **common,
            )
        except (TypeError, ValueError, AttributeError):
            return types.GenerateContentConfig(**common)

    def _ask_once(self, crop_png: bytes, prompt: str) -> str:
        from google.genai import types

        client = self._client()
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(data=crop_png, mime_type="image/png"),
                    prompt,
                ],
                config=self._config(types),
            )
        except Exception as exc:
            if _is_rate_limit(exc):
                text = f"{type(exc).__name__} {exc}"
                wait = _retry_after(text) or RATE_LIMIT_DEFAULT_WAIT
                # A second of margin: the window is measured on their clock,
                # not ours, and coming back a moment early wastes an attempt.
                raise RateLimited(str(exc), wait + 1.0) from exc
            if _is_quota_error(exc):
                raise QuotaExhausted(str(exc)) from exc
            raise
        self.calls_made += 1
        return response.text or ""

    def identify(self, crop_png: bytes, with_list: bool) -> Identification:
        """The contract's whole surface: one crop, one wording, one answer.

        Never retries.  A retry until the model says something usable is how a
        measurement becomes a wish (contracts/naming.md, "What this contract
        will not do").
        """
        sha = crop_sha(crop_png)
        key = cache_key(sha, self.prompt_version, self.model, with_list)
        record = self.cached(key)

        if record is None:
            if self.offline:
                raise WouldCallNetwork(
                    f"{sha[:12]} is not cached and offline was asked for"
                )
            prompt = prompt_for(with_list, self.products)
            raw = self._ask(crop_png, prompt)
            # Written before it is parsed, so a parse bug never costs a second
            # call.  And never over an existing key: the first answer stands.
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path = self._raw_path(key)
            if not path.exists():
                path.write_text(
                    json.dumps({
                        "raw": raw,
                        "crop_sha": sha,
                        "with_list": with_list,
                        "model": self.model,
                        "prompt_version": self.prompt_version,
                    }, indent=2),
                    encoding="utf-8",
                )
            record = {"raw": raw}

        count, kind = parse(record.get("raw", ""))
        return Identification(
            crop_sha=sha,
            with_list=with_list,
            count=count,
            kind=kind,
            model=self.model,
            prompt_version=self.prompt_version,
            raw_path=self._raw_path(key),
        )


def parse(raw: str) -> tuple[int | None, str | None]:
    """A reply to a count and a kind.

    Anything that is not the shape the schema promised -- prose, a refusal,
    malformed JSON, a truncated reply -- becomes `(None, None)`.  It is not a
    crash and it is not a retry; the raw bytes are on disk and can be read
    later (contracts/naming.md, "What comes back").
    """
    if not raw or not raw.strip():
        return None, None
    try:
        data = json.loads(raw)
    except ValueError:
        return None, None
    if not isinstance(data, dict):
        return None, None

    count = data.get("count")
    if isinstance(count, bool) or not isinstance(count, int):
        # A float, a string, a null or a bool is not a count.
        count = None

    kind = data.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        kind = None
    else:
        kind = kind.strip().lower()
        # The model saying "unknown" in words is the same answer as a null.
        if kind in ("unknown", "null", "none", "n/a", "cannot tell", "?"):
            kind = None

    return count, kind


def fold_to_list(kind: str | None, products: tuple[str, ...]) -> str | None:
    """A free-text kind reduced to one of the shelf's products, or None.

    No free-text kind ever reaches a score.  Anything that will not fold counts
    as unknown, and how often that happens is itself reported (contracts/
    naming.md, "What this contract will not do").
    """
    if kind is None:
        return None
    text = kind.strip().lower()
    for product in products:
        if text == product:
            return product
    # A containment match, both ways: "bag of crisps" folds to "crisps", and
    # "crisps" folds to "crisps" when the list entry is longer.
    for product in products:
        if product in text or text in product:
            return product
    return None
