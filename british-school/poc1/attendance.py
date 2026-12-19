"""
Attendance logger — writes recognized persons to SQLite with dedup.

Rules:
  - Only logs known persons (never "unknown")
  - Same person cannot be logged again within COOLDOWN seconds
  - Thread-safe: called from the recognition worker thread

Schema:
  attendance(id, name, confidence, timestamp)
"""

import sqlite3
import threading
import time
from pathlib import Path

DB_PATH  = Path(__file__).parent / "attendance.db"
COOLDOWN = 300   # seconds — 5 minutes between logs for the same person


class AttendanceLogger:

    def __init__(self, db_path: Path = DB_PATH, cooldown: int = COOLDOWN):
        self.db_path  = db_path
        self.cooldown = cooldown
        self._lock    = threading.Lock()
        self._last_logged: dict[str, float] = {}   # name -> last log timestamp
        self._init_db()

    # ------------------------------------------------------------------ setup

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS attendance (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    name      TEXT    NOT NULL,
                    confidence REAL   NOT NULL,
                    timestamp TEXT    NOT NULL
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    # ------------------------------------------------------------------ public

    def log(self, name: str, confidence: float) -> bool:
        """
        Attempt to log attendance for `name`.
        Returns True if logged, False if skipped (unknown or within cooldown).
        """
        if name == "unknown":
            return False

        now = time.time()

        with self._lock:
            last = self._last_logged.get(name, 0.0)
            if now - last < self.cooldown:
                return False   # within cooldown — skip

            self._last_logged[name] = now

        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO attendance (name, confidence, timestamp) VALUES (?, ?, ?)",
                (name, round(confidence, 4), ts),
            )

        return True

    def recent(self, limit: int = 20) -> list[dict]:
        """Return the most recent attendance records."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, confidence, timestamp "
                "FROM attendance ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"id": r[0], "name": r[1], "confidence": r[2], "timestamp": r[3]}
            for r in rows
        ]

    def count_today(self, name: str) -> int:
        """How many times was this person logged today."""
        today = time.strftime("%Y-%m-%d")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM attendance WHERE name=? AND timestamp LIKE ?",
                (name, f"{today}%"),
            ).fetchone()
        return row[0]
