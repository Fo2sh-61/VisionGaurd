"""The box's developer tables (spec 032, data-model.md).

`developer_log` is written **before** each developer command runs, and its
outcome after; it is never shown to the site. `developer_nonce` remembers the
nonces of accepted commands for `NONCE_MEMORY_SECONDS`, on disk, so a restart
does not reopen the replay window. `developer_setting` holds what the panel
has applied (plan, features, tuning, ...), one JSON value per key; a key that
is absent means "as shipped".

One connection, one lock, like `settings_store.SiteSettingsStore`.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vg import db

#: Longer than twice the signing skew, so any nonce still inside its time
#: window is still remembered.
NONCE_MEMORY_SECONDS = 900

SCHEMA = """
CREATE TABLE IF NOT EXISTS developer_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,
    via     TEXT NOT NULL,
    action  TEXT NOT NULL,
    detail  TEXT,
    outcome TEXT
);
CREATE TABLE IF NOT EXISTS developer_nonce (
    nonce TEXT PRIMARY KEY,
    at    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS developer_setting (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DeveloperStore:
    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.RLock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close_db(self) -> None:
        with self._lock:
            self._conn.close()

    # -- the log -----------------------------------------------------------

    def log(self, via: str, action: str, detail: str | None = None,
            outcome: str | None = None) -> int:
        """Write one entry and commit it before returning. Returns its id."""
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO developer_log (at, via, action, detail, outcome) "
                "VALUES (?, ?, ?, ?, ?)", (_now(), via, action, detail, outcome))
            self._conn.commit()
            return int(cur.lastrowid)

    def finish(self, entry: int, outcome: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE developer_log SET outcome = ? WHERE id = ?",
                               (outcome, entry))
            self._conn.commit()

    def recent(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, at, via, action, detail, outcome FROM developer_log "
                "ORDER BY id DESC LIMIT ?", (max(1, min(int(limit), 1000)),)).fetchall()
        return [dict(zip(("id", "at", "via", "action", "detail", "outcome"), row))
                for row in rows]

    # -- nonces ------------------------------------------------------------

    def use_nonce(self, nonce: str, now: float) -> bool:
        """True the first time `nonce` is seen; False for a replay."""
        with self._lock:
            self._conn.execute("DELETE FROM developer_nonce WHERE at < ?",
                               (now - NONCE_MEMORY_SECONDS,))
            try:
                self._conn.execute("INSERT INTO developer_nonce (nonce, at) VALUES (?, ?)",
                                   (nonce, now))
            except Exception:  # sqlite3.IntegrityError: already used
                self._conn.rollback()
                return False
            self._conn.commit()
            return True

    # -- settings ----------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute("SELECT value FROM developer_setting WHERE key = ?",
                                     (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO developer_setting (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (key, json.dumps(value), _now()))
            self._conn.commit()

    def remove(self, key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM developer_setting WHERE key = ?", (key,))
            self._conn.commit()

    def all_settings(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM developer_setting").fetchall()
        return {key: json.loads(value) for key, value in rows}
