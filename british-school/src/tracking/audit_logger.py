"""
AuditLogger — append-only JSONL write-once audit trail.

Every session/query start+end writes exactly one line to
`data/audit/audit.jsonl`. Unauthorized attempts also produce an entry
with `access_denied=True`. Lines are never modified once written.

Schema per data-model.md § AuditLogEntry.
"""

from __future__ import annotations

import json
from pathlib import Path


DEFAULT_AUDIT_PATH = Path("data/audit/audit.jsonl")


class AuditLogger:
    """Append-only JSONL audit log writer."""

    def __init__(self, path: str | Path = DEFAULT_AUDIT_PATH):
        self.path = Path(path)

    def write(self, entry: dict) -> None:
        """
        Append one JSON line to the audit log. Creates parent directory and
        file on first call. Lines are flushed on write. Never modifies
        existing lines.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, ensure_ascii=False, default=str)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
