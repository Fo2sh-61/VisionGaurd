"""Spec 037: what Gemini says becomes a note only after it is checked.

A fake client stands in for `google-genai`; nothing here touches the network.
"""

import base64
import json
from types import SimpleNamespace

import numpy as np
import pytest

from vg.cloud import describe as D
from vg.cloud import mosaic as M

MAIN = "gemini-3.5-flash-lite"


class FakeGemini:
    """Records every call; answers with `reply` (dict, str or exception)."""

    def __init__(self, reply, tokens=700):
        self.reply = reply
        self.tokens = tokens
        self.calls = []
        self.interactions = self

    def __call__(self, api_key):                 # the client factory
        self.api_key = api_key
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return SimpleNamespace(output_text=text,
                               usage=SimpleNamespace(total_tokens=self.tokens))


def mosaic(offline=()):
    inputs = [M.TileInput(f"cam-{i}", f"Room {i}",
                          None if i in offline else np.zeros((72, 128, 3), np.uint8))
              for i in range(1, 4)]
    return M.build_mosaic(inputs)


def describer(fake, names=()):
    return D.Describer(MAIN, "key-not-real", names=lambda: names, client_factory=fake)


def test_sweep_call_shape_medium_resolution_json_schema_not_stored():
    fake = FakeGemini({"rooms": [{"tile": 1, "text": "Children seated at tables."}]})
    m = mosaic()
    describer(fake).sweep(m)
    call = fake.calls[0]
    assert call["model"] == MAIN
    assert call["store"] is False
    assert call["timeout"] == D.TIMEOUT_S
    assert call["response_format"]["schema"] == D.SWEEP_SCHEMA
    text, image = call["input"]
    assert "Never name anyone" in text["text"] and "age" in text["text"]
    assert image["resolution"] == "medium" and image["mime_type"] == "image/jpeg"
    assert base64.b64decode(image["data"]) == m.jpeg        # sent as it is: no blur


def test_sweep_answer_becomes_one_note_per_tile():
    fake = FakeGemini({"rooms": [
        {"tile": 1, "text": " Children   seated at tables, two adults. "},
        {"tile": 3, "text": ""},
        {"tile": 7, "text": "made up tile"},
    ]})
    answer = describer(fake).sweep(mosaic())
    assert answer.tokens == 700 and answer.model == MAIN
    assert [(n.camera_id, n.text, n.reason) for n in answer.notes] == [
        ("cam-1", "Children seated at tables, two adults.", None),
        ("cam-2", None, "no_answer"),
        ("cam-3", None, "no_answer"),
    ]


def test_offline_tile_never_described_whatever_the_model_says():
    fake = FakeGemini({"rooms": [{"tile": 2, "text": "Busy playroom."}]})
    answer = describer(fake).sweep(mosaic(offline=(2,)))
    assert answer.notes[1] == D.TileNote("cam-2", None, "camera_offline")
    assert "OFFLINE (2)" in fake.calls[0]["input"][0]["text"]


def test_named_person_dropped():
    fake = FakeGemini({"rooms": [
        {"tile": 1, "text": "sara is painting at the table"},
        {"tile": 2, "text": "Mr Fouad reads to a group."},
        {"tile": 3, "text": "Saraband music plays; children dance."},
    ]})
    answer = describer(fake, names=("Sara Ali", "Mohamed Fouad")).sweep(mosaic())
    assert [n.reason for n in answer.notes] == ["named_person", "named_person", None]


def test_names_unreadable_drops_rather_than_risks():
    def broken():
        raise RuntimeError("gallery down")
    fake = FakeGemini({"rooms": [{"tile": 1, "text": "Quiet room."}]})
    d = D.Describer(MAIN, "k", names=broken, client_factory=fake)
    assert d.sweep(mosaic()).notes[0].reason == "named_person"


def test_ages_and_essays_are_bad_answers():
    fake = FakeGemini({"rooms": [
        {"tile": 1, "text": "A 4-year-old child plays."},
        {"tile": 2, "text": "word " * 80},
        {"tile": 3, "text": 42},
    ]})
    assert [n.reason for n in describer(fake).sweep(mosaic()).notes] == \
        ["bad_answer", "bad_answer", "bad_answer"]


@pytest.mark.parametrize("reply", ["not json", {"something": "else"}, "[]"])
def test_nonsense_is_bad_answer_for_every_online_tile(reply):
    answer = describer(FakeGemini(reply)).sweep(mosaic(offline=(3,)))
    assert [n.reason for n in answer.notes] == ["bad_answer", "bad_answer", "camera_offline"]


@pytest.mark.parametrize("error,reason", [
    (TimeoutError("timed out"), "timeout"),
    (RuntimeError("429 RESOURCE_EXHAUSTED quota"), "busy"),
    (RuntimeError("403 permission denied"), "refused"),
    (ConnectionError("connection refused"), "offline"),
    (ValueError("??"), "error"),
])
def test_provider_failures_are_one_word(error, reason):
    with pytest.raises(D.DescribeFailed) as caught:
        describer(FakeGemini(error)).sweep(mosaic())
    assert caught.value.reason == reason
    assert "key" not in str(caught.value)


def test_alert_three_frames_high_main_model():
    fake = FakeGemini({"text": "An adult walks through the corridor towards the door."})
    d = describer(fake)
    answer = d.alert("cam-1", [b"\xff\xd8a", b"\xff\xd8b", b"\xff\xd8c", b"\xff\xd8d"])
    call = fake.calls[0]
    images = [p for p in call["input"] if p["type"] == "image"]
    assert len(images) == 3 and {p["resolution"] for p in images} == {"high"}
    assert call["model"] == MAIN
    assert call["response_format"]["schema"] == D.ALERT_SCHEMA
    assert answer.notes == [D.TileNote(
        "cam-1", "An adult walks through the corridor towards the door.", None)]


def test_alert_named_person_dropped():
    fake = FakeGemini({"text": "Sara opens the gate."})
    assert describer(fake, names=("Sara Ali",)).alert("c", [b"x"]).notes[0].reason == \
        "named_person"


def test_sweep_can_name_the_overflow_model():
    fake = FakeGemini({"rooms": [{"tile": 1, "text": "Empty room."}]})
    answer = describer(fake).sweep(mosaic(), model="gemma-4-26b-it")
    assert fake.calls[0]["model"] == "gemma-4-26b-it" and answer.model == "gemma-4-26b-it"
