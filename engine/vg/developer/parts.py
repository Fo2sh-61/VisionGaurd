"""Files in 4 MB parts (spec 032, research R7).

The relay seals each call in an envelope of at most 8 MB
(`remote/gateway.py::MAX_ENVELOPE`). A support bundle, a backup or an update
can be bigger, so every file the console downloads or uploads travels in
parts of `PART_BYTES`, each checked, and the whole checked again at the end.
The same calls work on the site network, just quicker.

Files live under `engine/data/developer/parts/<id>` with `<id>.json` beside
them (size, SHA-256, kind, when). Anything older than `KEEP_SECONDS` is
swept on the next use.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

PART_BYTES = 4 * 1024 * 1024
KEEP_SECONDS = 24 * 3600
MAX_UPLOAD_BYTES = 4 * 1024 ** 3
_ID = re.compile(r"^[0-9a-f]{32}$")


class PartError(ValueError):
    """A plain reason; the API answers it as a 400 or 404."""


class Parts:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._lock = threading.Lock()

    def _paths(self, file_id: str) -> tuple[Path, Path]:
        if not _ID.match(file_id or ""):
            raise PartError("no such file")
        return self.root / file_id, self.root / f"{file_id}.json"

    def _meta(self, file_id: str) -> dict[str, Any]:
        data, meta = self._paths(file_id)
        if not meta.is_file():
            raise PartError("no such file (it may have been swept after 24 hours)")
        return json.loads(meta.read_text(encoding="utf-8"))

    def _write_meta(self, file_id: str, meta: dict[str, Any]) -> None:
        _data, path = self._paths(file_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta), encoding="utf-8")
        os.replace(tmp, path)

    def sweep(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        if not self.root.exists():
            return
        for meta in self.root.glob("*.json"):
            try:
                made = json.loads(meta.read_text(encoding="utf-8")).get("made", 0)
            except (OSError, ValueError):
                made = 0
            if now - made > KEEP_SECONDS:
                meta.unlink(missing_ok=True)
                (self.root / meta.stem).unlink(missing_ok=True)

    # -- downloads -----------------------------------------------------------

    def offer(self, data: bytes, kind: str, name: str) -> dict[str, Any]:
        """Keep `data` for download and describe it."""
        self.sweep()
        self.root.mkdir(parents=True, exist_ok=True)
        file_id = uuid.uuid4().hex
        path, _meta = self._paths(file_id)
        path.write_bytes(data)
        meta = {"id": file_id, "kind": kind, "name": name, "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(), "made": time.time(),
                "complete": True}
        self._write_meta(file_id, meta)
        return describe(meta)

    def info(self, file_id: str) -> dict[str, Any]:
        meta = self._meta(file_id)
        if not meta.get("complete"):
            raise PartError("that file is still being uploaded")
        return describe(meta)

    def part(self, file_id: str, n: int) -> bytes:
        meta = self.info(file_id)
        if not 0 <= n < meta["parts"]:
            raise PartError(f"part {n} does not exist; the file has {meta['parts']}")
        path, _ = self._paths(file_id)
        with path.open("rb") as fh:
            fh.seek(n * PART_BYTES)
            return fh.read(PART_BYTES)

    # -- uploads -------------------------------------------------------------

    def begin(self, kind: str, size: int, sha256: str, name: str = "") -> dict[str, Any]:
        self.sweep()
        if not 0 < size <= MAX_UPLOAD_BYTES:
            raise PartError("the file is empty or larger than 4 GB")
        if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
            raise PartError("the file's SHA-256 is missing or malformed")
        self.root.mkdir(parents=True, exist_ok=True)
        file_id = uuid.uuid4().hex
        path, _ = self._paths(file_id)
        with path.open("wb") as fh:
            fh.truncate(size)
        meta = {"id": file_id, "kind": kind, "name": name, "size": size, "sha256": sha256,
                "made": time.time(), "complete": False, "received": []}
        self._write_meta(file_id, meta)
        return {"uploadId": file_id, "partSize": PART_BYTES,
                "parts": math.ceil(size / PART_BYTES)}

    def put(self, file_id: str, n: int, data: bytes) -> None:
        with self._lock:
            meta = self._meta(file_id)
            if meta.get("complete"):
                raise PartError("that upload is already finished")
            parts = math.ceil(meta["size"] / PART_BYTES)
            if not 0 <= n < parts:
                raise PartError(f"part {n} does not exist; the file has {parts}")
            expected = min(PART_BYTES, meta["size"] - n * PART_BYTES)
            if len(data) != expected:
                raise PartError(f"part {n} is {len(data)} bytes; it should be {expected}")
            path, _ = self._paths(file_id)
            with path.open("r+b") as fh:
                fh.seek(n * PART_BYTES)
                fh.write(data)
            if n not in meta["received"]:
                meta["received"].append(n)
            self._write_meta(file_id, meta)

    def finish(self, file_id: str) -> dict[str, Any]:
        with self._lock:
            meta = self._meta(file_id)
            parts = math.ceil(meta["size"] / PART_BYTES)
            missing = sorted(set(range(parts)) - set(meta.get("received", [])))
            if missing:
                raise PartError(f"parts still missing: {missing[:10]}")
            path, _ = self._paths(file_id)
            digest = hashlib.sha256()
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != meta["sha256"]:
                raise PartError("the file arrived changed: its SHA-256 does not match")
            meta["complete"] = True
            self._write_meta(file_id, meta)
            return describe(meta)

    def path_of(self, file_id: str, kind: str) -> Path:
        meta = self.info(file_id)
        if meta["kind"] != kind:
            raise PartError(f"that file was uploaded as a {meta['kind']}, not a {kind}")
        path, _ = self._paths(file_id)
        return path


def describe(meta: dict[str, Any]) -> dict[str, Any]:
    return {"fileId": meta["id"], "kind": meta["kind"], "name": meta.get("name", ""),
            "size": meta["size"], "sha256": meta["sha256"],
            "parts": max(1, math.ceil(meta["size"] / PART_BYTES)), "partSize": PART_BYTES}
