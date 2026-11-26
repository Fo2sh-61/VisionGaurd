"""The relay's 24-hour traffic count (spec 020, P10-FR-132)."""

from __future__ import annotations

from datetime import datetime, timezone

from vg.remote.budget import HOUR, TrafficBudget

T0 = 1_764_000_000 - (1_764_000_000 % HOUR)     # the start of an hour


def budget(tmp_path, clock, limit=1000):
    return TrafficBudget(tmp_path / "traffic.json", limit, clock=lambda: clock[0])


def test_counts_and_rolls_off_after_24_hours(tmp_path):
    clock = [T0]
    b = budget(tmp_path, clock)
    b.add(400)
    clock[0] = T0 + 5 * HOUR
    b.add(300)
    assert b.today() == 700 and not b.over()
    clock[0] = T0 + 24 * HOUR + 1           # the first hour has rolled off
    assert b.today() == 300


def test_over_budget_and_when_it_resets(tmp_path):
    clock = [T0]
    b = budget(tmp_path, clock)
    b.add(600)
    clock[0] = T0 + 2 * HOUR
    b.add(500)
    assert b.over()
    assert b.resets_at() == datetime.fromtimestamp(T0 + 24 * HOUR, tz=timezone.utc)
    clock[0] = T0 + 24 * HOUR
    assert not b.over() and b.resets_at() is None


def test_the_count_survives_a_restart(tmp_path):
    clock = [T0]
    b = budget(tmp_path, clock)
    b.add(250)
    b.save()
    assert budget(tmp_path, clock).today() == 250


def test_saved_when_the_hour_turns(tmp_path):
    clock = [T0]
    b = budget(tmp_path, clock)
    b.add(100)
    clock[0] = T0 + HOUR
    b.add(1)                  # crossing the hour saves what came before it
    assert budget(tmp_path, clock).today() == 100


def test_a_corrupt_file_starts_from_zero_and_says_so(tmp_path, caplog):
    (tmp_path / "traffic.json").write_bytes(b"{not json")
    b = budget(tmp_path, [T0])
    assert b.today() == 0
    assert "unreadable" in caplog.text
