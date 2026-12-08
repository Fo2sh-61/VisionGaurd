"""Scene descriptions from the free cloud trial, kept on the box (spec 037).

One row per camera per description: where, when, sweep or alert, which model
wrote it, and either the text or the reason there is none. "No description
yet", "camera offline" and "quiet room" are three different answers and only
the last one is a text.

**There is no person, track or face column, and there must never be one**
(constitution rules 1-2, P37-FR-006). A description says what is going on in
a room; it is not joined to who is in it. A test reads this table's columns
and fails if one appears.

`uploaded_at` is for plan phase 3, when notes are copied to the cloud store.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from vg import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS cloud_note (
    id          TEXT PRIMARY KEY,
    camera_id   TEXT NOT NULL,
    at          TEXT NOT NULL,
    source      TEXT NOT NULL,
    alert_id    TEXT,
    text        TEXT,
    reason      TEXT,
    model       TEXT,
    uploaded_at TEXT
);
CREATE INDEX IF NOT EXISTS cloud_note_camera ON cloud_note (camera_id, at);
"""

SOURCES = ("sweep", "alert")

#: Why a note has no text. Each one is a different sentence on screen.
REASONS = (
    "camera_offline",   # the tile was marked offline; nothing was described
    "named_person",     # the answer named an enrolled person and was dropped
    "no_answer",        # the model said nothing about this tile
    "bad_answer",       # the model answered something that is not a description
    "refused",          # the provider refused (key, permission, safety)
    "failed",           # the provider failed three times in a row; given up
)


@dataclass(frozen=True)
class CloudNote:
    camera_id: str
    at: datetime
    source: str
    model: str | None
    text: str | None = None
    reason: str | None = None
    alert_id: str | None = None
    id: str = ""
    uploaded_at: datetime | None = None


class CloudNoteStore:
    """The local copy of every note. One lock, like every store here."""

    def __init__(self, database: Path | str) -> None:
        self.path = Path(database)
        self._lock = threading.Lock()
        self._conn = db.connect(self.path)
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def add(self, note: CloudNote) -> CloudNote:
        if note.source not in SOURCES:
            raise ValueError(f"unknown note source {note.source!r}")
        if (note.text is None) == (note.reason is None):
            raise ValueError("a note carries either a text or a reason, exactly one")
        if note.reason is not None and note.reason not in REASONS:
            raise ValueError(f"unknown note reason {note.reason!r}")
        stored = CloudNote(note.camera_id, note.at, note.source, note.model, note.text,
                           note.reason, note.alert_id, note.id or uuid.uuid4().hex)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO cloud_note (id, camera_id, at, source, alert_id, text,"
                " reason, model) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (stored.id, stored.camera_id, stored.at.isoformat(), stored.source,
                 stored.alert_id, stored.text, stored.reason, stored.model))
        return stored

    @staticmethod
    def _note(row) -> CloudNote:
        return CloudNote(
            camera_id=row["camera_id"], at=datetime.fromisoformat(row["at"]),
            source=row["source"], model=row["model"], text=row["text"],
            reason=row["reason"], alert_id=row["alert_id"], id=row["id"],
            uploaded_at=(datetime.fromisoformat(row["uploaded_at"])
                         if row["uploaded_at"] else None))

    def latest(self, camera_id: str, limit: int = 20) -> list[CloudNote]:
        """Newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM cloud_note WHERE camera_id = ? ORDER BY at DESC, rowid DESC"
                " LIMIT ?", (camera_id, int(limit))).fetchall()
        return [self._note(r) for r in rows]

    def recent(self, limit: int = 20) -> list[CloudNote]:
        """Newest first, every camera."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM cloud_note ORDER BY at DESC, rowid DESC LIMIT ?",
                (int(limit),)).fetchall()
        return [self._note(r) for r in rows]

    def for_alert(self, alert_id: str) -> list[CloudNote]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM cloud_note WHERE alert_id = ? ORDER BY at", (alert_id,)
            ).fetchall()
        return [self._note(r) for r in rows]

    def not_uploaded(self, limit: int = 100) -> list[CloudNote]:
        """Oldest first: what phase 3 copies to the cloud store."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM cloud_note WHERE uploaded_at IS NULL ORDER BY at, rowid"
                " LIMIT ?", (int(limit),)).fetchall()
        return [self._note(r) for r in rows]

    def mark_uploaded(self, note_id: str, when: datetime) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE cloud_note SET uploaded_at = ? WHERE id = ?",
                               (when.isoformat(), note_id))

    def columns(self) -> list[str]:
        with self._lock:
            return [r["name"] for r in self._conn.execute("PRAGMA table_info(cloud_note)")]

    def close_db(self) -> None:
        with self._lock:
            self._conn.close()
