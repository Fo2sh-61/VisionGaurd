"""How much the relay carried in the last 24 hours (spec 020, P10-FR-132).

zrok's free plan switches the site's address off once it has carried 5 GB in
a rolling 24 hours, and then alerts and clips stop too. So the site keeps its
own count, a little under that, and refuses new **live views** first - the
one thing that can use a lot - while alerts, pictures and clips keep working.

Hourly buckets, the last 24 kept, saved to a small JSON file when the hour
turns and on shutdown, so a restart does not forget the day. A file that
cannot be read starts the count from zero and says so in the log: the
relay's own limit is still there behind it.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

HOUR = 3600
WINDOW_HOURS = 24


class TrafficBudget:
    def __init__(self, path: Path, budget_bytes: int,
                 clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self.budget_bytes = budget_bytes
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[int, int] = self._load()
        self._hour = self._this_hour()

    def _this_hour(self) -> int:
        return int(self._clock() // HOUR)

    def _load(self) -> dict[int, int]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return {int(hour): int(n) for hour, n in raw.items() if int(n) >= 0}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, AttributeError, TypeError) as exc:
            log.warning("relay traffic count %s unreadable (%s); starting from zero",
                        self.path, type(exc).__name__)
            return {}

    def _prune(self, hour: int) -> None:
        for old in [h for h in self._buckets if h <= hour - WINDOW_HOURS]:
            del self._buckets[old]

    def add(self, n: int) -> None:
        with self._lock:
            hour = self._this_hour()
            if hour != self._hour:
                self._hour = hour
                self._prune(hour)
                self._save_locked()
            self._buckets[hour] = self._buckets.get(hour, 0) + n

    def today(self) -> int:
        """Bytes carried in the last 24 hours."""
        with self._lock:
            self._prune(self._this_hour())
            return sum(self._buckets.values())

    def over(self) -> bool:
        return self.today() >= self.budget_bytes

    def resets_at(self) -> datetime | None:
        """When enough of the window has rolled off to be back under budget.

        None when under budget already.
        """
        with self._lock:
            hour = self._this_hour()
            self._prune(hour)
            total = sum(self._buckets.values())
            for h in sorted(self._buckets):
                if total < self.budget_bytes:
                    break
                total -= self._buckets[h]
                frees_at = (h + WINDOW_HOURS) * HOUR
                if total < self.budget_bytes:
                    return datetime.fromtimestamp(frees_at, tz=timezone.utc)
            return None

    def save(self) -> None:
        with self._lock:
            self._save_locked()

    def _save_locked(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_bytes(json.dumps(
                {str(h): n for h, n in sorted(self._buckets.items())}).encode("utf-8"))
            os.replace(tmp, self.path)
        except OSError as exc:
            log.warning("relay traffic count could not be saved (%s)", type(exc).__name__)
