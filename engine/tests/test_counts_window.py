"""The "Last 7 days" chart must cover exactly seven calendar days, today included."""
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vg.events.counts import AreaCountStore


def test_by_day_seven_covers_seven_dates_and_averages():
    with tempfile.TemporaryDirectory() as tmp:
        store = AreaCountStore(Path(tmp) / "c.db")
        now = datetime.now(timezone.utc)
        for back in range(10):
            store.record({"Lobby": 4}, at=now - timedelta(days=back, minutes=1), force=True)
        store.record({"Lobby": 8}, at=now, force=True)
        days = store.by_day(7)
        assert len(days) == 7
        today = max(days)
        assert days[today][0].people == 6  # (4 + 8) / 2: an average, not the peak
        store.close()
