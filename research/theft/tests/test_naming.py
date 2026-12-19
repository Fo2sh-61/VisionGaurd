"""Checks for takevspay.naming, the one place this project calls a network.

Three of these are named in the task list, and each guards a way the project
could produce numbers that look fine and mean nothing.

**A warm cache makes zero network calls.** SC-007 says a full scoring run
repeated with the network off produces identical numbers. The client here is
an object that raises if it is touched at all, so a single stray call fails the
test rather than quietly costing a request.

**A bad reply becomes unknown, not a crash and not a retry.** Retrying until
the model says something usable is how a measurement becomes a wish.

**An existing key is never overwritten.** The first answer stands forever; that
is what makes a score rebuildable months later.
"""

from __future__ import annotations

import json

import pytest

from takevspay import naming


class Forbidden:
    """A client that fails the test if anything touches it."""

    def __getattr__(self, name):
        raise AssertionError(
            f"the network was touched ({name}) when the answer was cached"
        )


class FakeClient:
    """A client that returns a fixed reply and counts how often it is asked."""

    def __init__(self, reply="{}", error=None):
        self.reply = reply
        self.error = error
        self.asked = 0
        self.models = self

    def generate_content(self, **kwargs):
        self.asked += 1
        if self.error is not None:
            raise self.error

        class _Response:
            text = self.reply

        return _Response()


PNG = b"\x89PNG\r\n\x1a\n-not-really-a-png-but-bytes-are-bytes"


# --- the cache --------------------------------------------------------------


def test_a_warm_cache_makes_no_network_call(tmp_path):
    sha = naming.crop_sha(PNG)
    key = naming.cache_key(sha, naming.PROMPT_VERSION, "test-model", False)
    (tmp_path / f"{key}.json").write_text(
        json.dumps({"raw": '{"count": 2, "kind": "crisps"}'}), encoding="utf-8"
    )

    namer = naming.Namer(model="test-model", cache_dir=tmp_path,
                         client=Forbidden())
    answer = namer.identify(PNG, with_list=False)

    assert answer.count == 2
    assert answer.kind == "crisps"
    assert namer.calls_made == 0


def test_a_cold_cache_calls_once_and_a_second_ask_does_not(tmp_path):
    client = FakeClient('{"count": 1, "kind": "nuts"}')
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)

    first = namer.identify(PNG, with_list=False)
    second = namer.identify(PNG, with_list=False)

    assert client.asked == 1
    assert (first.count, first.kind) == (second.count, second.kind) == (1, "nuts")


def test_an_existing_key_is_never_overwritten(tmp_path):
    sha = naming.crop_sha(PNG)
    key = naming.cache_key(sha, naming.PROMPT_VERSION, "test-model", False)
    path = tmp_path / f"{key}.json"
    path.write_text(json.dumps({"raw": '{"count": 7, "kind": "nuts"}'}),
                    encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    namer = naming.Namer(model="test-model", cache_dir=tmp_path,
                         client=FakeClient('{"count": 99, "kind": "sweets"}'))
    answer = namer.identify(PNG, with_list=False)

    assert path.read_text(encoding="utf-8") == before
    assert (answer.count, answer.kind) == (7, "nuts")


def test_the_raw_reply_is_on_disk_before_it_is_parsed(tmp_path):
    """A parse bug must never cost a second call, so the bytes land first."""
    namer = naming.Namer(model="test-model", cache_dir=tmp_path,
                         client=FakeClient("this is not json at all"))
    answer = namer.identify(PNG, with_list=False)

    assert answer.raw_path.exists()
    saved = json.loads(answer.raw_path.read_text(encoding="utf-8"))
    assert saved["raw"] == "this is not json at all"
    assert (answer.count, answer.kind) == (None, None)


def test_a_different_prompt_version_is_a_different_key(tmp_path):
    """Bumping the version makes old answers unreachable, rather than mixing
    two wordings silently into one score."""
    a = naming.cache_key("abc", "1", "m", False)
    b = naming.cache_key("abc", "2", "m", False)
    assert a != b


def test_a_different_model_is_a_different_key():
    assert (naming.cache_key("abc", "1", "m1", False)
            != naming.cache_key("abc", "1", "m2", False))


def test_the_two_prompts_do_not_share_a_key():
    """Caught on 22 Sep 2026: without this the second prompt read back the
    first one's answer and the report printed two identical tables, which
    reads as "the product list makes no difference" (001-FR-007)."""
    assert (naming.cache_key("abc", "1", "m", True)
            != naming.cache_key("abc", "1", "m", False))


def test_a_cached_answer_for_one_prompt_does_not_answer_the_other(tmp_path):
    client = FakeClient('{"count": 1, "kind": "nuts"}')
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    namer.identify(PNG, with_list=True)
    namer.identify(PNG, with_list=False)
    assert client.asked == 2, "the second prompt was served the first's answer"


def test_offline_refuses_rather_than_calling(tmp_path):
    namer = naming.Namer(model="test-model", cache_dir=tmp_path,
                         offline=True, client=Forbidden())
    with pytest.raises(naming.WouldCallNetwork):
        namer.identify(PNG, with_list=False)


def test_an_unreadable_cache_file_is_unknown_not_a_second_call(tmp_path):
    sha = naming.crop_sha(PNG)
    key = naming.cache_key(sha, naming.PROMPT_VERSION, "test-model", False)
    (tmp_path / f"{key}.json").write_text("{truncated", encoding="utf-8")

    namer = naming.Namer(model="test-model", cache_dir=tmp_path,
                         client=Forbidden())
    answer = namer.identify(PNG, with_list=False)

    assert (answer.count, answer.kind) == (None, None)
    assert namer.calls_made == 0


# --- bad replies ------------------------------------------------------------


@pytest.mark.parametrize("raw", [
    "",
    "   ",
    "I'm sorry, I can't help with that.",
    "{not json",
    "[1, 2, 3]",
    '"just a string"',
    '{"count": "two", "kind": 7}',
])
def test_a_reply_that_is_not_the_promised_shape_is_unknown(raw):
    assert naming.parse(raw) == (None, None)


def test_a_bad_reply_is_not_retried(tmp_path):
    client = FakeClient("not json")
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    namer.identify(PNG, with_list=False)
    assert client.asked == 1


def test_count_and_kind_are_independent():
    assert naming.parse('{"count": 2, "kind": null}') == (2, None)
    assert naming.parse('{"count": null, "kind": "crisps"}') == (None, "crisps")


def test_the_model_saying_unknown_in_words_is_the_same_as_null():
    assert naming.parse('{"count": 1, "kind": "unknown"}') == (1, None)
    assert naming.parse('{"count": 1, "kind": "?"}') == (1, None)


def test_a_boolean_is_not_a_count():
    assert naming.parse('{"count": true, "kind": "nuts"}') == (None, "nuts")


# --- quota ------------------------------------------------------------------


def test_a_quota_error_stops_cleanly_rather_than_crashing(tmp_path):
    client = FakeClient(error=RuntimeError("429 RESOURCE_EXHAUSTED: quota"))
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(naming.QuotaExhausted):
        namer.identify(PNG, with_list=False)


def test_a_real_fault_is_not_disguised_as_a_quota_stop(tmp_path):
    client = FakeClient(error=ValueError("malformed request"))
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(ValueError):
        namer.identify(PNG, with_list=False)


# --- the prompts ------------------------------------------------------------


def test_both_prompts_ask_the_two_questions():
    for text in (naming.prompt_for(False),
                 naming.prompt_for(True, ("crisps", "nuts"))):
        assert "what kind" in text.lower() or "which of these" in text.lower()
        assert "how many" in text.lower()


def test_the_prompt_says_the_two_answers_are_separate():
    """001-FR-006: either may be unknown on its own, and the model is told so."""
    for text in (naming.prompt_for(False),
                 naming.prompt_for(True, ("crisps",))):
        assert "separately" in text.lower()


def test_the_prompt_asks_about_the_item_in_the_hand():
    for text in (naming.prompt_for(False), naming.prompt_for(True, ("nuts",))):
        assert "in their hand" in text.lower() or "in the hand" in text.lower()


def test_only_the_list_prompt_carries_the_list():
    assert "crisps" in naming.prompt_for(True, ("crisps",))
    assert "crisps" not in naming.prompt_for(False)


# --- folding a free-text kind ----------------------------------------------


def test_a_free_text_kind_folds_to_the_list():
    products = ("crisps", "chocolate bar", "nuts")
    assert naming.fold_to_list("bag of crisps", products) == "crisps"
    assert naming.fold_to_list("Crisps", products) == "crisps"


def test_a_kind_that_will_not_fold_is_unknown():
    assert naming.fold_to_list("a wrench", ("crisps", "nuts")) is None


def test_an_unknown_kind_stays_unknown_when_folded():
    assert naming.fold_to_list(None, ("crisps",)) is None


# --- retrying, and not retrying ---------------------------------------------
#
# The distinction this file cares about most: a reply that arrived and is
# unusable is kept as unknown forever, while a reply that never arrived is
# asked for again.  Confusing the two either burns quota chasing a better
# answer, or reports "unknown" for a call that simply failed to connect.


class FlakyClient:
    """Fails with `error` for the first `failures` calls, then answers."""

    def __init__(self, error, failures, reply='{"count": 1, "kind": "nuts"}'):
        self.error = error
        self.failures = failures
        self.reply = reply
        self.asked = 0
        self.models = self

    def generate_content(self, **kwargs):
        self.asked += 1
        if self.asked <= self.failures:
            raise self.error

        class _Response:
            text = self.reply

        return _Response()


def test_a_busy_service_is_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(RuntimeError("503 UNAVAILABLE: high demand"), 2)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)

    answer = namer.identify(PNG, with_list=False)

    assert client.asked == 3
    assert (answer.count, answer.kind) == (1, "nuts")


def test_a_dropped_name_lookup_is_tried_again(tmp_path, monkeypatch):
    """context.md section 3: the DNS on this machine drops intermittently."""
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(RuntimeError("getaddrinfo failed"), 1)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    namer.identify(PNG, with_list=False)
    assert client.asked == 2


def test_retrying_gives_up_rather_than_looping(tmp_path, monkeypatch):
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(RuntimeError("503 UNAVAILABLE"), 99)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(RuntimeError):
        namer.identify(PNG, with_list=False)
    assert client.asked == naming.RETRY_ATTEMPTS


def test_a_quota_stop_is_never_retried(tmp_path, monkeypatch):
    """Asking again cannot make quota reappear, and each attempt costs one."""
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(RuntimeError("429 RESOURCE_EXHAUSTED"), 99)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(naming.QuotaExhausted):
        namer.identify(PNG, with_list=False)
    assert client.asked == 1


def test_a_real_fault_is_not_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(ValueError("malformed request"), 99)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(ValueError):
        namer.identify(PNG, with_list=False)
    assert client.asked == 1


def test_an_unusable_reply_that_arrived_is_not_retried(tmp_path):
    """The line this whole section exists to hold."""
    client = FakeClient("I'm sorry, I can't help with that.")
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    answer = namer.identify(PNG, with_list=False)
    assert client.asked == 1
    assert (answer.count, answer.kind) == (None, None)


# --- a per-minute limit is a queue, not a wall ------------------------------
#
# Measured on this account: the free tier allows 5 requests a minute and says
# so in the error, with a retryDelay.  Treating that as "out of quota" would
# stop a run after four crops and report a limit that was never reached.

RATE_LIMIT_TEXT = (
    "429 RESOURCE_EXHAUSTED. Quota exceeded for metric: "
    "generativelanguage.googleapis.com/generate_content_free_tier_requests, "
    "limit: 5. Please retry in 27.9s. "
    "'quotaId': 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier', "
    "'retryDelay': '27s'"
)

DAILY_TEXT = (
    "429 RESOURCE_EXHAUSTED. Quota exceeded. "
    "'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier'"
)


def test_a_per_minute_limit_is_told_apart_from_a_spent_allowance():
    assert naming._is_rate_limit(RuntimeError(RATE_LIMIT_TEXT))
    assert not naming._is_rate_limit(RuntimeError(DAILY_TEXT))


def test_the_delay_the_api_asked_for_is_the_one_waited():
    assert naming._retry_after(RATE_LIMIT_TEXT) == 27.9
    assert naming._retry_after(DAILY_TEXT) is None


def test_a_rate_limited_call_waits_and_carries_on(tmp_path, monkeypatch):
    slept: list[float] = []
    monkeypatch.setattr(naming.time, "sleep", slept.append)
    client = FlakyClient(RuntimeError(RATE_LIMIT_TEXT), 2)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)

    answer = namer.identify(PNG, with_list=False)

    assert client.asked == 3
    assert (answer.count, answer.kind) == (1, "nuts")
    # The delay the API named, plus a second of margin.
    assert slept and all(s == pytest.approx(28.9) for s in slept)
    assert namer.waited_seconds == pytest.approx(57.8)


def test_a_spent_daily_allowance_still_stops_cleanly(tmp_path, monkeypatch):
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(RuntimeError(DAILY_TEXT), 99)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(naming.QuotaExhausted):
        namer.identify(PNG, with_list=False)
    assert client.asked == 1


def test_waiting_forever_eventually_becomes_a_clean_stop(tmp_path, monkeypatch):
    """A limit that never lifts is a spent allowance in every way that
    matters, so it ends the run rather than waiting all night."""
    monkeypatch.setattr(naming.time, "sleep", lambda _s: None)
    client = FlakyClient(RuntimeError(RATE_LIMIT_TEXT), 999)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)
    with pytest.raises(naming.QuotaExhausted):
        namer.identify(PNG, with_list=False)
    assert client.asked == naming.RATE_LIMIT_ATTEMPTS


DAILY_WITH_DELAY_TEXT = (
    "429 RESOURCE_EXHAUSTED. Quota exceeded for metric: "
    "generate_content_free_tier_requests, limit: 20, model: gemini-3.5-flash. "
    "Please retry in 58.5s. "
    "'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier', "
    "'quotaValue': '20', 'retryDelay': '58s'"
)


def test_a_per_day_cap_is_not_mistaken_for_a_per_minute_one():
    """Measured 22 Sep 2026: a per-day cap also carries a retryDelay, so the
    delay cannot tell them apart.  Waiting it out achieves nothing."""
    assert not naming._is_rate_limit(RuntimeError(DAILY_WITH_DELAY_TEXT))


def test_a_per_day_cap_stops_the_run_at_once(tmp_path, monkeypatch):
    slept: list[float] = []
    monkeypatch.setattr(naming.time, "sleep", slept.append)
    client = FlakyClient(RuntimeError(DAILY_WITH_DELAY_TEXT), 99)
    namer = naming.Namer(model="test-model", cache_dir=tmp_path, client=client)

    with pytest.raises(naming.QuotaExhausted):
        namer.identify(PNG, with_list=False)

    assert client.asked == 1, "it tried again on a cap that resets tomorrow"
    assert slept == [], "it waited on a cap that resets tomorrow"


# --- how much is sent -------------------------------------------------------
#
# Asked for directly on 22 Sep 2026: two pieces of information per image, and
# nothing spent on anything else.  A guard, because prompts grow -- somebody
# adds a clarifying sentence, then another, and every call pays for both
# forever.

def test_the_prompts_stay_short():
    assert len(naming.prompt_for(False)) < 250
    assert len(naming.prompt_for(True, ("crisps",) * 12)) < 600


def test_the_short_prompt_still_carries_everything_load_bearing():
    """Short is not the same as vague.  Each of these earns its place."""
    for text in (naming.prompt_for(False),
                 naming.prompt_for(True, ("crisps",))):
        lowered = text.lower()
        assert "in the hand" in lowered          # which thing is being asked
        assert "above" in lowered                # MERL looks down at the tops
        assert "separately" in lowered           # 001-FR-006
        assert "null" in lowered                 # unknown is a real answer
        assert "do not guess" in lowered         # and a guess is not a reading


def test_the_reply_is_capped_but_not_tightly():
    """A cap low enough to truncate would come back unparseable and be
    recorded as unknown -- a measurement error dressed as a finding."""
    assert naming.MAX_OUTPUT_TOKENS >= 64


def test_changing_the_wording_moved_the_version():
    """Old answers become unreachable rather than mixing two wordings into
    one score."""
    assert naming.PROMPT_VERSION == "2"
