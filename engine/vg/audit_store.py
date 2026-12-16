"""The audit trail, kept in the engine's own database.

One row per entry, in the same SQLite file as everything else, so a restart
does not lose who did what. Nothing here deletes or edits a row: the trail is
append-only by construction (there is no method that could).
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from vg import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_entry (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    at        TEXT NOT NULL,
    tz_offset INTEGER NOT NULL,
    actor     TEXT NOT NULL,
    action    TEXT NOT NULL,
    subject   TEXT,
    detail    TEXT
);
"""


class AuditStore:
    """Append and read. One connection, one lock, like every store here."""

    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close_db(self) -> None:
        with self._lock:
            self._conn.close()

    def append(self, at: datetime, tz_offset: int, actor: str, action: str,
               subject: str | None, detail: str | None) -> int:
        """Write one entry and return its number. Raises `sqlite3.Error`."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO audit_entry (at, tz_offset, actor, action, subject,"
                " detail) VALUES (?, ?, ?, ?, ?, ?)",
                (at.astimezone(timezone.utc).isoformat(), tz_offset, actor,
                 action, subject, detail))
            return int(cur.lastrowid)

    def latest(self, limit: int) -> list[sqlite3.Row]:
        """The newest `limit` entries, newest first."""
        with self._lock:
            return self._conn.execute(
                "SELECT * FROM audit_entry ORDER BY id DESC LIMIT ?",
                (max(0, int(limit)),)).fetchall()
