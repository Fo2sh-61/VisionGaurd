"""Work waiting on the box for the cloud: oldest first, nothing lost.

Two kinds of item:

* `sweep` - one mosaic. Worth sending only while it is the latest look at
  those rooms: a sweep older than one sweep interval is deleted, never sent
  late (P37-FR-009). A description of 9:10 arriving at 10:05 would sit on the
  page as if it were the room now.
* `alert_frames` - up to three frames behind an alert the box raised. Kept
  until they are sent, however long the internet is down, and sent in the
  order the alerts happened.

Stored in the engine's SQLite file (pictures as blobs beside the row) so a
restart in the middle of an outage loses nothing. Without a database (tests,
the mock store) the same queue lives in memory.
"""

from __future__ import annotations

import itertools
import json
import logging
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

SWEEP, ALERT_FRAMES = "sweep", "alert_frames"
KINDS = (SWEEP, ALERT_FRAMES)

SCHEMA = """
CREATE TABLE IF NOT EXISTS cloud_outbox (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    attempts     INTEGER NOT NULL DEFAULT 0,
    last_error   TEXT
);
CREATE INDEX IF NOT EXISTS cloud_outbox_order ON cloud_outbox (created_at, id);
CREATE TABLE IF NOT EXISTS cloud_outbox_blob (
    item_id INTEGER NOT NULL REFERENCES cloud_outbox (id) ON DELETE CASCADE,
    n       INTEGER NOT NULL,
    jpeg    BLOB NOT NULL,
    PRIMARY KEY (item_id, n)
);
"""


@dataclass
class Item:
    id: int
    kind: str
    created_at: datetime
    payload: dict
    blobs: list[bytes] = field(default_factory=list)
    attempts: int = 0
    last_error: str | None = None


class Outbox:
    """The queue. One lock, like every store here."""

    def __init__(self, database: Path | str | None = None) -> None:
        self._lock = threading.Lock()
        self._memory: dict[int, Item] = {}
        self._ids = itertools.count(1)
        self._conn = None
        if database is not None:
            from vg import db

            self._conn = db.connect(Path(database))
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    @property
    def persistent(self) -> bool:
        return self._conn is not None

    # -- writing ----------------------------------------------------------

    def put(self, kind: str, payload: dict, blobs: list[bytes], now: datetime) -> int:
        if kind not in KINDS:
            raise ValueError(f"unknown outbox kind {kind!r}")
        text = json.dumps(payload, sort_keys=True)
        with self._lock:
            if self._conn is not None:
                with self._conn:
                    cur = self._conn.execute(
                        "INSERT INTO cloud_outbox (kind, created_at, payload_json)"
                        " VALUES (?, ?, ?)", (kind, now.isoformat(), text))
                    item_id = int(cur.lastrowid)
                    self._conn.executemany(
                        "INSERT INTO cloud_outbox_blob (item_id, n, jpeg) VALUES (?, ?, ?)",
                        [(item_id, n, sqlite3.Binary(b)) for n, b in enumerate(blobs)])
                return item_id
            item_id = next(self._ids)
            self._memory[item_id] = Item(item_id, kind, now, json.loads(text), list(blobs))
            return item_id

    def done(self, item_id: int) -> None:
        """Sent: forget it, pictures included."""
        with self._lock:
            if self._conn is not None:
                with self._conn:
                    self._conn.execute("DELETE FROM cloud_outbox_blob WHERE item_id = ?",
                                       (item_id,))
                    self._conn.execute("DELETE FROM cloud_outbox WHERE id = ?", (item_id,))
                return
            self._memory.pop(item_id, None)

    def failed(self, item_id: int, error: str) -> None:
        """Tried and not sent: it stays, with the reason."""
        with self._lock:
            if self._conn is not None:
                with self._conn:
                    self._conn.execute(
                        "UPDATE cloud_outbox SET attempts = attempts + 1, last_error = ?"
                        " WHERE id = ?", (error[:200], item_id))
                return
            item = self._memory.get(item_id)
            if item is not None:
                item.attempts += 1
                item.last_error = error[:200]

    def drop_stale_sweeps(self, now: datetime, max_age_s: float) -> int:
        """Delete sweeps older than `max_age_s`. Alert frames are never dropped."""
        ids = [i.id for i in self.items()
               if i.kind == SWEEP and (now - i.created_at).total_seconds() >= max_age_s]
        for item_id in ids:
            self.done(item_id)
        return len(ids)

    # -- reading ----------------------------------------------------------

    def _rows(self) -> list[Item]:
        rows = self._conn.execute(
            "SELECT id, kind, created_at, payload_json, attempts, last_error"
            " FROM cloud_outbox ORDER BY created_at, id").fetchall()
        return [Item(int(r["id"]), r["kind"], datetime.fromisoformat(r["created_at"]),
                     json.loads(r["payload_json"]), [], int(r["attempts"]), r["last_error"])
                for r in rows]

    def items(self) -> list[Item]:
        """Everything waiting, oldest first, without the pictures."""
        with self._lock:
            if self._conn is not None:
                return self._rows()
            return [Item(i.id, i.kind, i.created_at, dict(i.payload), [], i.attempts,
                         i.last_error)
                    for i in sorted(self._memory.values(), key=lambda i: (i.created_at, i.id))]

    def get(self, item_id: int) -> Item | None:
        """One item, pictures included."""
        with self._lock:
            if self._conn is not None:
                row = self._conn.execute(
                    "SELECT id, kind, created_at, payload_json, attempts, last_error"
                    " FROM cloud_outbox WHERE id = ?", (item_id,)).fetchone()
                if row is None:
                    return None
                blobs = [bytes(r["jpeg"]) for r in self._conn.execute(
                    "SELECT jpeg FROM cloud_outbox_blob WHERE item_id = ? ORDER BY n",
                    (item_id,))]
                return Item(int(row["id"]), row["kind"],
                            datetime.fromisoformat(row["created_at"]),
                            json.loads(row["payload_json"]), blobs, int(row["attempts"]),
                            row["last_error"])
            item = self._memory.get(item_id)
            if item is None:
                return None
            return Item(item.id, item.kind, item.created_at, dict(item.payload),
                        list(item.blobs), item.attempts, item.last_error)

    def oldest(self) -> Item | None:
        """The next thing to send, pictures included."""
        items = self.items()
        return self.get(items[0].id) if items else None

    def count(self, kind: str | None = None) -> int:
        return sum(1 for i in self.items() if kind is None or i.kind == kind)

    def close_db(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
