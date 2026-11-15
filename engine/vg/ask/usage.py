"""How many tokens Ask has used today — the limited plan's allowance.

One row per day in the engine's own SQLite file, so a restart does not hand
the day's allowance back. Without a database (a test, the mock store) the
same counter lives in memory.

The ledger counts whatever number the parser reports (`Parser.last_tokens`).
It does not know which model answered, and must not: the model is going to
change, and the allowance should not change with it.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from pathlib import Path

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS ask_usage (
    day    TEXT PRIMARY KEY,
    tokens INTEGER NOT NULL
);
"""


class AskUsageLedger:
    """Tokens used per site day. One lock, like every store here."""

    def __init__(self, database: Path | str | None = None) -> None:
        self._lock = threading.Lock()
        self._memory: dict[str, int] = {}
        self._conn = None
        if database is not None:
            from vg import db

            self._conn = db.connect(Path(database))
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    @property
    def persistent(self) -> bool:
        """True while the count is kept in the database. False means it lives
        in this process and starts again from zero when the engine restarts —
        which the console says, rather than passing it off as the day's count."""
        return self._conn is not None

    def _fall_back(self, exc: Exception) -> None:
        """The database stopped answering: count in memory from here on.

        Asking matters more than the meter surviving a restart, so a broken
        file must never turn a question into a 500. The count starts again
        from what this process has seen, and `persistent` turns False so the
        console says the figure is not the whole day's."""
        log.exception("ask usage: the database failed, counting in memory (%s)", exc)
        conn, self._conn = self._conn, None
        try:
            if conn is not None:
                conn.close()
        except sqlite3.Error:
            pass

    def used(self, day: str) -> int:
        with self._lock:
            if self._conn is not None:
                try:
                    row = self._conn.execute(
                        "SELECT tokens FROM ask_usage WHERE day = ?", (day,)).fetchone()
                    return int(row["tokens"]) if row else 0
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            return self._memory.get(day, 0)

    def spend(self, day: str, tokens: int) -> int:
        """Add `tokens` to `day` and return the day's new total."""
        tokens = max(0, int(tokens))
        with self._lock:
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO ask_usage (day, tokens) VALUES (?, ?)"
                            " ON CONFLICT(day) DO UPDATE SET tokens = tokens + excluded.tokens",
                            (day, tokens))
                        row = self._conn.execute(
                            "SELECT tokens FROM ask_usage WHERE day = ?", (day,)).fetchone()
                    return int(row["tokens"])
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            self._memory[day] = self._memory.get(day, 0) + tokens
            return self._memory[day]

    def close_db(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
