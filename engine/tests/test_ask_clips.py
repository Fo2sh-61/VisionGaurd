"""Ask with video and a closing question (Mohamed, 16 Nov 2026).

What this pins down, without a model, a recorder or a GPU:

- a time range ("8:00 to 8:30") filters rows by the SITE's time of day;
- the model's closing question gets real names back, and is dropped rather
  than shown if a placeholder survives;
- an unclear question is answered with the model's clarifying question, never
  a guess;
- a plain clip is the recorded video as recorded — no detector involved;
- demo mode says plainly that it has no recorded video.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vg.api import schemas as S
from vg.api.store import MockStore, _closing_question
from vg.ask.menu import minutes_of, within
from vg.ask.parser import Parsed
from vg.ingest.archive import ArchiveRunner, LegJob


# ---------------------------------------------------------------------------
# time ranges
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, minutes", [
    ("08:30", 510), ("8:30", 510), ("8", 480), ("08.30", 510), ("٨:٣٠", 510),
    ("23:59", 1439), ("24:00", None), ("8:75", None), ("half eight", None), ("", None),
])
def test_minutes_of(text, minutes):
    assert minutes_of(text) == minutes


def _at(hour: int, minute: int, offset: int = 120) -> S.Instant:
    """An instant that is `hour:minute` on the site's clock (UTC+2 here)."""
    local = datetime(2026, 11, 16, hour, minute)
    return S.Instant(utc=(local - timedelta(minutes=offset)).replace(tzinfo=timezone.utc),
                     tz_offset_minutes=offset)


def test_a_range_is_the_sites_time_of_day_not_utc():
    asked = {"from": "08:00", "to": "08:30"}
    assert within(_at(8, 0), asked)
    assert within(_at(8, 29), asked)
    assert not within(_at(8, 30), asked)          # the end is not included
    assert not within(_at(7, 59), asked)
    # 06:15 UTC is 08:15 at the site: inside, though its UTC hour is not.
    assert within(_at(8, 15), asked)


def test_no_range_means_everything():
    assert within(_at(3, 0), {})
    assert within(None, {})


def test_a_range_with_no_time_on_the_row_excludes_it():
    assert not within(None, {"from": "08:00", "to": "09:00"})


# ---------------------------------------------------------------------------
# the closing question
# ---------------------------------------------------------------------------

def test_names_go_back_into_the_closing_question():
    said = _closing_question("تحب تعرف PERSON_1 راح فين؟", {"PERSON_1": "Ali Hassan"})
    assert said == "تحب تعرف Ali Hassan راح فين؟"


@pytest.mark.parametrize("text", [
    "Would you like PERSON_3's record?",          # a person nobody asked about
    "Is PLATE_9 yours?",
    "Which PERSON_UNCLEAR_2 do you mean?",
])
def test_a_leftover_placeholder_drops_the_sentence(text):
    assert _closing_question(text, {"PERSON_1": "Ali Hassan"}) is None


def test_an_empty_closing_question_is_none():
    assert _closing_question("   ", {}) is None
    assert _closing_question(None, {}) is None


class _Says:
    leaves_site = False
    last_tokens = 0

    def __init__(self, **kw):
        self.parsed = Parsed(**kw)

    def parse(self, masked_question: str) -> Parsed:
        return self.parsed


def test_an_unclear_question_is_asked_back_never_guessed():
    answer = MockStore().ask(
        "who entered from gate 1 between 8 and 8:30", "guard",
        parser=_Says(kind="unclear", say="Do you mean the cars, or the people?"))
    assert answer.outcome is S.AskOutcome.NEEDS_DETAIL
    assert answer.understood is None              # nothing was run
    assert answer.rows == []
    assert answer.say == "Do you mean the cars, or the people?"


def test_an_answer_carries_its_closing_question():
    answer = MockStore().ask(
        "who is in Grade 8", "guard",
        parser=_Says(kind="lookup", query="group_roster",
                     params={"group": "Grade 8"},
                     say="Would you like to see who is absent today?"))
    assert answer.outcome is S.AskOutcome.ANSWERED
    assert answer.say == "Would you like to see who is absent today?"


def test_a_refusal_carries_its_closing_question():
    answer = MockStore().ask(
        "open gate 2", "guard",
        parser=_Says(kind="action", say="I can only look things up — want today's cars?"))
    assert answer.outcome is S.AskOutcome.UNSUPPORTED
    assert answer.say.startswith("I can only look things up")


def test_demo_mode_offers_no_long_clip():
    answer = MockStore().ask(
        "cars through gate 1 from 8 to 8:30", "guard",
        parser=_Says(kind="lookup", query="vehicle_passes",
                     params={"gate": "1", "from": "08:00", "to": "08:30"}))
    assert answer.spans == []


# ---------------------------------------------------------------------------
# plain clips
# ---------------------------------------------------------------------------

class _Recorder:
    """Writes a file for whatever span is asked for, like a recorder would."""

    def __init__(self):
        self.asked: list[tuple[datetime, datetime]] = []

    def fetch(self, camera_id, start, end, into: Path) -> Path:
        self.asked.append((start, end))
        into.write_bytes(b"recorded-video")
        return into


def test_a_plain_clip_is_the_recording_as_recorded(tmp_path):
    source = _Recorder()
    runner = ArchiveRunner(source, clips_dir=tmp_path, chunk_seconds=30,
                           detector=None)            # no detector needed
    try:
        start = datetime(2026, 11, 16, 6, 0, tzinfo=timezone.utc)
        job = runner.submit("cam-gate", start, start + timedelta(seconds=10), plain=True)
        for _ in range(100):
            if runner.job(job.id).state in ("done", "failed"):
                break
            import time
            time.sleep(0.05)
        done: LegJob = runner.job(job.id)
        assert done.state == "done", done.error
        path, reason = runner.chunk(job.id, 0)
        assert path is not None, reason
        assert path.read_bytes() == b"recorded-video"   # untouched
        assert source.asked == [(start, start + timedelta(seconds=10))]
    finally:
        runner.stop()


# ---------------------------------------------------------------------------
# endpoints
# ---------------------------------------------------------------------------

def test_demo_mode_says_it_has_no_recorded_video(authed, monkeypatch):
    monkeypatch.setenv("VG_MOCK", "1")
    from vg.api import app as app_module

    client = authed(app_module.create_app(), role="it")
    reply = client.post("/ask/clips", json={
        "cameraId": "cam-1", "start": "2026-11-16T06:00:00Z",
        "end": "2026-11-16T06:00:10Z"})
    assert reply.status_code == 503
    assert "no recorded video" in reply.json()["detail"]
