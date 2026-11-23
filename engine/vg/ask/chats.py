"""Past Ask chats, kept on the box per account (spec 031, P31-FR-025..027).

Mohamed, 22 Nov 2026: past chats on the box under each person's account, the
same list on the console and the phone, only each account's last 10.

The chat saves itself after every answer (`POST /ask/chats/{id}`): the whole
conversation as the screen holds it, names included - which is why it is kept
per account, read only by its owner, and limited to 10. The account always
comes from the signed-in session, never from the request.

One table in the engine's own SQLite file; in memory without one (tests, the
demo store), like `usage.py`.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

#: Only each account's newest chats are kept (Mohamed, 22 Nov 2026).
KEEP_PER_ACCOUNT = 10

#: A chat's title is its first question, cut to this many characters.
TITLE_CHARS = 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS ask_chats (
    id         TEXT NOT NULL,
    account    TEXT NOT NULL,
    title      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    messages   TEXT NOT NULL,
    PRIMARY KEY (account, id)
);
CREATE INDEX IF NOT EXISTS ask_chats_by_account ON ask_chats (account, updated_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def title_of(messages: list[dict]) -> str:
    """The first thing the person typed, one line, cut short."""
    for m in messages:
        if m.get("who") == "me" and str(m.get("text", "")).strip():
            text = " ".join(str(m["text"]).split())
            return text if len(text) <= TITLE_CHARS else text[:TITLE_CHARS].rstrip() + "…"
    return ""


class AskChats:
    """Saved chats. One lock, like every store here."""

    def __init__(self, database: Path | str | None = None) -> None:
        self._lock = threading.Lock()
        #: account -> id -> row, when there is no database.
        self._memory: dict[str, dict[str, dict]] = {}
        self._conn = None
        if database is not None:
            from vg import db

            self._conn = db.connect(Path(database))
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def _fall_back(self, exc: Exception) -> None:
        log.exception("ask chats: the database failed, keeping chats in memory (%s)", exc)
        conn, self._conn = self._conn, None
        try:
            if conn is not None:
                conn.close()
        except sqlite3.Error:
            pass

    # -- reads ----------------------------------------------------------

    def list(self, account: str) -> list[dict]:
        """The account's chats, newest first, without their messages."""
        with self._lock:
            if self._conn is not None:
                try:
                    rows = self._conn.execute(
                        "SELECT id, title, created_at, updated_at FROM ask_chats"
                        " WHERE account = ? ORDER BY updated_at DESC", (account,)).fetchall()
                    return [dict(r) for r in rows]
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            mine = self._memory.get(account, {})
            return sorted(({k: v for k, v in r.items() if k != "messages"}
                           for r in mine.values()),
                          key=lambda r: r["updated_at"], reverse=True)

    def get(self, account: str, chat_id: str) -> dict | None:
        """One chat with its messages, or None - including another account's."""
        with self._lock:
            if self._conn is not None:
                try:
                    row = self._conn.execute(
                        "SELECT id, title, created_at, updated_at, messages FROM ask_chats"
                        " WHERE account = ? AND id = ?", (account, chat_id)).fetchone()
                    if row is None:
                        return None
                    out = dict(row)
                    out["messages"] = json.loads(out["messages"])
                    return out
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            row = self._memory.get(account, {}).get(chat_id)
            return dict(row) if row else None

    # -- writes ---------------------------------------------------------

    def save(self, account: str, chat_id: str, messages: list[dict]) -> dict:
        """Create or replace one chat, then keep only the account's newest
        `KEEP_PER_ACCOUNT`. Returns the chat without its messages."""
        now = _now()
        title = title_of(messages)
        with self._lock:
            if self._conn is not None:
                try:
                    with self._conn:
                        self._conn.execute(
                            "INSERT INTO ask_chats (id, account, title, created_at, updated_at, messages)"
                            " VALUES (?, ?, ?, ?, ?, ?)"
                            " ON CONFLICT(account, id) DO UPDATE SET title = excluded.title,"
                            " updated_at = excluded.updated_at, messages = excluded.messages",
                            (chat_id, account, title, now, now, json.dumps(messages)))
                        self._conn.execute(
                            "DELETE FROM ask_chats WHERE account = ? AND id NOT IN ("
                            " SELECT id FROM ask_chats WHERE account = ?"
                            " ORDER BY updated_at DESC LIMIT ?)",
                            (account, account, KEEP_PER_ACCOUNT))
                        row = self._conn.execute(
                            "SELECT id, title, created_at, updated_at FROM ask_chats"
                            " WHERE account = ? AND id = ?", (account, chat_id)).fetchone()
                    return dict(row)
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            mine = self._memory.setdefault(account, {})
            created = mine.get(chat_id, {}).get("created_at", now)
            mine[chat_id] = {"id": chat_id, "title": title, "created_at": created,
                             "updated_at": now, "messages": messages}
            for old in sorted(mine.values(), key=lambda r: r["updated_at"],
                              reverse=True)[KEEP_PER_ACCOUNT:]:
                del mine[old["id"]]
            return {k: v for k, v in mine[chat_id].items() if k != "messages"}

    def delete(self, account: str, chat_id: str) -> bool:
        """Delete one of the account's chats. False when it is not theirs."""
        with self._lock:
            if self._conn is not None:
                try:
                    with self._conn:
                        cur = self._conn.execute(
                            "DELETE FROM ask_chats WHERE account = ? AND id = ?",
                            (account, chat_id))
                    return cur.rowcount > 0
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            return self._memory.get(account, {}).pop(chat_id, None) is not None

    def delete_account(self, account: str) -> int:
        """Every chat of an account that is being removed (P31-FR-027)."""
        with self._lock:
            if self._conn is not None:
                try:
                    with self._conn:
                        cur = self._conn.execute(
                            "DELETE FROM ask_chats WHERE account = ?", (account,))
                    return cur.rowcount
                except sqlite3.Error as exc:
                    self._fall_back(exc)
            return len(self._memory.pop(account, {}))

    def close_db(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
